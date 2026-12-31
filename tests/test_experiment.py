"""Spend and privacy guardrails. Never read credentials or make network requests."""
import json
import tarfile
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

from src import cloud, experiment, fetch


class SnapshotGuards(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.directory = self.root / "games"
        self.stack.enter_context(redirect_stdout(StringIO()))
        def metadata(url, timeout):
            model = next(m for m, repo in experiment.RELEASES.items() if repo in url)
            return StringIO(
                json.dumps(
                    {
                        "id": experiment.RELEASES[model],
                        "sha": experiment.REVISIONS[model],
                        "siblings": [{"rfilename": "weights.safetensors", "lfs": {}}],
                    }
                )
            )

        self.lookup = self.stack.enter_context(patch.object(experiment, "urlopen", side_effect=metadata))
        self.cloud = self.stack.enter_context(patch.object(experiment, "cloud"))
        self.remote = self.stack.enter_context(patch.object(experiment.sp, "run"))
        self.watcher = self.stack.enter_context(patch.object(experiment.sp, "Popen"))
        experiment.prepare(self.directory)
        self.path = self.directory / "manifest.json"
        self.manifest = experiment.read(self.path)
        experiment.validate(self.directory, self.manifest)

    def test_only_scheduled_releases_are_pinned(self):
        games = self.manifest["games"]
        expected = {"Qwen4"}
        self.assertEqual(games, experiment.schedule())
        self.assertEqual(set(self.manifest["revisions"]), expected)
        self.assertEqual(set(self.manifest["thinking"]), expected)
        self.assertEqual(set(experiment.read(self.directory / "files.json")), expected)
        self.assertEqual(self.lookup.call_count, len(expected))
        self.assertEqual(self.manifest["stage"], "scored")
        self.cloud.assert_not_called()
        with self.assertRaises(FileExistsError):
            experiment.prepare(self.directory)

    def test_check_can_read_finished_run_but_launch_refuses(self):
        counts = {"completed": 1, "stalled": 1, "scheduled": 2}
        with patch.object(experiment, "verify", return_value=counts):
            self.assertEqual(experiment.validate(self.directory, self.manifest, require_pending=False), counts)
            with self.assertRaisesRegex(ValueError, "No pending games"):
                experiment.launch(self.directory, 1)
        self.cloud.assert_not_called()

    def test_replay_checks_source(self):
        with patch.object(experiment, "hashes", return_value={}):
            with self.assertRaisesRegex(ValueError, "snapshot"):
                experiment.validate(self.directory, self.manifest, require_pending=False)
        self.cloud.assert_not_called()

    def test_invalid_launch_inputs_block_cloud_access(self):
        self.assertIsNone(self.manifest["max_tokens"])
        self.assertIsNone(self.manifest["thinking_token_budget"])
        for change in (
            {"max_tokens": 100},
            {"thinking_token_budget": 100},
            {"stage": "other"},
            {"seed": self.manifest["seed"] + 1},
            {"max_attempts": 0},
            {"games": []},
            {"revisions": {}},
            {"run_id": "other"},
        ):
            experiment.write(self.path, {**self.manifest, **change})
            with self.assertRaises(ValueError):
                experiment.launch(self.directory, 1)
        experiment.write(self.path, self.manifest)
        for file in ("source.zip", "files.json"):
            path = self.directory / file
            saved = path.read_bytes()
            path.write_bytes(saved + b" ")
            with self.assertRaises(ValueError):
                experiment.launch(self.directory, 1)
            path.write_bytes(saved)
        self.cloud.assert_not_called()
        self.watcher.assert_not_called()

    def test_inner_digests_match_prepared_source(self):
        path = self.directory / "source.zip"
        with ZipFile(path) as original:
            saved = {name: original.read(name) for name in original.namelist()}
        saved["src/worker.py"] += b"\n"
        with ZipFile(path, "w") as modified:
            for name, data in saved.items():
                modified.writestr(name, data)
        experiment.write(self.path, dict(self.manifest, archive_hash=sha256(path.read_bytes()).hexdigest()))
        with self.assertRaisesRegex(ValueError, "recorded source"):
            experiment.launch(self.directory, 1)
        self.cloud.assert_not_called()

    def test_upload_only_verified_worker_bytes(self):
        experiment.write(self.directory / "lease.json", {"deadline": 10**11, "ip": "192.0.2.1"})

        def inspect(command, *, stdin, **kwargs):
            with tarfile.open(fileobj=stdin) as archive:
                self.assertEqual(sorted(archive.getnames()), sorted([*experiment.UPLOAD, "files.json"]))
                for item in archive:
                    self.assertTrue(item.isfile())
                    body = archive.extractfile(item).read()
                    expected = (self.manifest["files_hash"] if item.name == "files.json"
                                else self.manifest["source"][item.name])
                    self.assertEqual(sha256(body).hexdigest(), expected)
        self.remote.side_effect = inspect
        with patch.object(experiment, "ROOT", self.root), patch.object(experiment, "ssh", return_value=[]):
            experiment.upload(self.directory, self.manifest)
            (self.directory / "files.json").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                experiment.upload(self.directory, self.manifest)
        self.remote.assert_called_once()

    def test_stop_during_capacity_search_prevents_launch(self):
        key = self.root / "fixture"
        key.touch()
        key.with_suffix(".pub").write_text("test")
        self.stack.enter_context(patch.dict(experiment.os.environ, LAMBDA_IDENTITY=str(key), LAMBDA_SSH_KEY="fixture"))
        self.stack.enter_context(patch.object(experiment.time, "sleep"))
        self.watcher.return_value.poll.return_value = None

        def acquire(name, key, state, save, wait_seconds):
            experiment.stop(self.directory)
            state.update(launch_pending=True, launch_timestamp=experiment.time.time())
            save()
            self.fail("A cancelled lease must not reach the rental request")

        api = self.cloud.return_value
        api.acquire.side_effect = acquire
        with self.assertRaisesRegex(RuntimeError, "Lease cancelled"):
            experiment.launch(self.directory, 1, wait_minutes=10)
        self.assertTrue(experiment.read(self.directory / "lease.json")["cancelled"])
        api.wait_ready.assert_not_called()
        api.terminate.assert_not_called()

    def test_change_during_capacity_wait_stops_original_lease(self):
        key = self.root / "fixture"
        key.touch()
        key.with_suffix(".pub").write_text("test")
        self.stack.enter_context(patch.dict(experiment.os.environ, LAMBDA_IDENTITY=str(key), LAMBDA_SSH_KEY="fixture"))
        self.stack.enter_context(patch.object(experiment.time, "sleep"))
        self.watcher.return_value.poll.return_value = None
        self.remote.return_value.returncode = 0
        def acquire(name, key, state, save, wait_seconds):
            state.update(cloud_name=name, instance_id="mine", cloud_sku=cloud.INSTANCE_TYPE,
                         cloud_region="region", launch_timestamp=experiment.time.time(), cloud_price_cents=489)
            save()
            experiment.write(self.path, dict(self.manifest, run_id="other"))
            return "mine"
        api = self.cloud.return_value
        api.acquire.side_effect = acquire
        api.wait_ready.return_value = "192.0.2.1"
        runner = Mock()
        with patch.object(experiment, "upload") as upload, self.assertRaisesRegex(ValueError, "snapshot"):
            experiment.launch(self.directory, 1, wait_minutes=10, runner=runner)
        upload.assert_not_called()
        runner.assert_not_called()
        api.terminate.assert_called_once()
        self.assertEqual(api.terminate.call_args.args[0], self.manifest["run_id"])
        self.assertTrue(experiment.read(self.directory / "lease.json")["verified_terminated"])


class RunGuardTests(unittest.TestCase):
    def setUp(self):
        self.api = cloud.LambdaCloud("test", sleep=lambda _: None)
        self.api._pause = Mock()
        self.api._wait_slot = Mock()
        self.host = {
            "name": "my-experiment",
            "id": "mine",
            "status": "active",
            "instance_type": {"name": cloud.INSTANCE_TYPE},
        }
        self.price = {
            "name": cloud.INSTANCE_TYPE,
            "specs": {"gpus": 1},
            "architecture": "x86_64",
            "price_cents_per_hour": 489,
        }
        offers = {
            cloud.INSTANCE_TYPE: {
                "instance_type": self.price,
                "regions_with_capacity_available": [{"name": "region"}],
            }
        }
        self.api._get = {
            "/workspaces": [{"is_default": True, "id": "workspace"}],
            "/instance-types": offers,
        }.__getitem__
        self.api._inventory = Mock(return_value=[])
        self.api._request = Mock(return_value={"instance_ids": ["mine"]})

    def test_large_download_resumes_and_reassembles_in_order(self):
        data = b"original model file content"
        def serve_range(args, check):
            lo, hi = map(int, args[args.index("--range") + 1].split("-"))
            self.assertGreaterEqual(lo, 3)
            Path(args[args.index("-o") + 1]).write_bytes(data[lo:hi+1])
        with tempfile.TemporaryDirectory() as tmp, patch("src.fetch.subprocess.run", side_effect=serve_range):
            path = Path(tmp) / "weights.partial"
            path.write_bytes(data[:3])
            fetch.ranges("unused", path, len(data), chunk=5)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(list(Path(tmp).iterdir()), [path])

    def test_launch_uses_selected_host_and_records_intent_before_post(self):
        self.assertLess((experiment.runtime_seconds(10) + 240) * cloud.LIMITS[cloud.INSTANCE_TYPE] / 3600, 1000)
        state, saves = {}, []
        self.api.acquire("my-experiment", "key", state, lambda: saves.append(state.copy()))
        self.assertTrue(saves[0]["launch_pending"])
        self.assertEqual(saves[-1]["instance_id"], "mine")
        self.assertEqual(self.api._request.call_count, 1)
        url, payload = self.api._request.call_args.args
        self.assertEqual(url, cloud.LAUNCH)
        self.assertEqual(payload["instance_type_name"], "gpu_1x_h100_sxm5")
        self.assertEqual(payload["ssh_key_names"], ["key"])
        self.assertNotIn("file_system_names", payload)

    def test_wrong_price_or_wrong_gpu_count_cannot_launch(self):
        for price, count in [(490, 1), (489, 4), (0, 1)]:
            self.price.update(price_cents_per_hour=price, specs={"gpus": count})
            with self.assertRaises(cloud.CloudError):
                self.api.acquire("my-experiment", "key", {}, lambda: None)
        self.api._request.assert_not_called()

    def test_wait_preserves_lower_price_ceiling(self):
        api = cloud.LambdaCloud("test", max_cents=375)
        api._get, api._inventory, api._request = self.api._get, self.api._inventory, self.api._request
        with self.assertRaisesRegex(cloud.CloudError, "price"):
            api.acquire("my-experiment", "key", {}, lambda: None, wait_seconds=10)
        api._request.assert_not_called()

    def test_launch_throttle_cannot_run_past_capacity_window(self):
        self.api._clock = Mock(side_effect=[0, 1, 11, 11, 11])
        with self.assertRaisesRegex(cloud.CloudError, "No capacity"):
            self.api.acquire("my-experiment", "key", {}, lambda: None, wait_seconds=10)
        self.api._request.assert_not_called()

    def test_dropped_launch_response_reconciles_without_second_rental(self):
        found = dict(self.host, region={"name": "region"}, ssh_key_names=["key"])
        self.api._inventory.side_effect = [[], [found]]
        self.api._request.side_effect = cloud.TransientError()
        self.assertEqual(self.api.acquire("my-experiment", "key", {}, lambda: None), "mine")
        self.api._request.assert_called_once()

    def test_stop_only_recorded_host_and_verify_disappearance(self):
        other = dict(self.host, id="other", name="other")
        state = {"cloud_name": "my-experiment", "cloud_sku": cloud.INSTANCE_TYPE, "instance_id": "mine"}
        self.api._inventory.side_effect = [[other, self.host], [other], [other], [other]]
        self.api.terminate("my-experiment", state, lambda: None)
        self.api._request.assert_called_once_with(cloud.TERMINATE, {"instance_ids": ["mine"]})
        self.assertEqual(state["cloud_terminated_id"], "mine")
        self.assertIsNone(state["instance_id"])

    def test_unrelated_instance_untouched(self):
        self.api._inventory.return_value = [dict(self.host, name="unrelated")]
        state = {"cloud_name": "my-experiment", "cloud_sku": cloud.INSTANCE_TYPE, "instance_id": "mine"}
        with self.assertRaises(cloud.CloudError):
            self.api.terminate("my-experiment", state, lambda: None)
        self.api._request.assert_not_called()

    def test_watchdog_moves_to_cleanup_on_expiry_and_parent_exit(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(experiment, "stop") as stop:
            directory = Path(tmp)
            experiment.write(directory / "lease.json", {"deadline": 0, "instance_id": "mine", "lease_id": "first"})
            with patch.object(experiment.os, "kill"):
                experiment.watch(directory, 123, "first")
            stop.assert_called_once_with(directory, "first")
            stop.reset_mock()
            experiment.write(directory / "lease.json", {"deadline": 1e11, "lease_id": "second"})
            with patch.object(experiment.os, "kill", side_effect=ProcessLookupError()):
                experiment.watch(directory, 123, "first")
                stop.assert_not_called()
                experiment.watch(directory, 123, "second")
            stop.assert_called_once_with(directory, "second")

    def test_old_watchdog_cannot_stop_replacement_lease(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(experiment, "cloud") as provider:
            folder = Path(tmp)
            path = folder / "lease.json"
            state = {"lease_id": "second", "instance_id": "new", "cloud_name": "experiment"}
            experiment.write(path, state)
            experiment.stop(folder, "first")
            provider.assert_not_called()
            self.assertEqual(experiment.read(path), state)

    def test_only_one_h100_can_be_selected(self):
        for sku in ("gpu_2x_h100_sxm5", "gpu_4x_h100_sxm5", "gpu_8x_h100_sxm5"):
            with self.assertRaises(cloud.CloudError):
                cloud.LambdaCloud("unused", sku=sku)
        for cap in range(1, 31):
            self.assertLessEqual((experiment.runtime_seconds(cap)+240) * 489 / 3600, cap * 100)
        with self.assertRaises(ValueError):
            experiment.runtime_seconds(0)
        with self.assertRaises(ValueError):
            experiment.runtime_seconds(31)

    def test_wait_for_one_h100_ignores_bundles(self):
        sku = "gpu_1x_h100_pcie"
        offer = {
            "instance_type": dict(self.price, name=sku, price_cents_per_hour=379),
            "regions_with_capacity_available": [{"name": "region"}],
        }
        offers = {"gpu_4x_h100_sxm5": offer}
        self.api._get = Mock(
            side_effect=[[{"is_default": True, "id": "workspace"}], offers, {**offers, sku: offer}]
        )
        state = {}
        self.api.acquire("my-experiment", "key", state, lambda: None, wait_seconds=12)
        self.assertEqual(state["cloud_sku"], sku)
        self.assertEqual(state["cloud_price_cents"], 379)
        self.api._request.assert_called_once()
