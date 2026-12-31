"""One independent legislature study. Only launch and resume can request a host."""
import argparse
import fcntl
import json
import os
import re
import secrets
import signal
import subprocess as sp
import sys
import tarfile
import tempfile
import time
from hashlib import sha256
from io import BytesIO
from ipaddress import IPv4Address
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile

from .cloud import INSTANCE_TYPE, LIMITS, LambdaCloud
from .collect import TRIES, collect, verify
from .plan import SEED, schedule
from .serve import MODEL, RELEASES, REVISIONS, THINKING, TOKEN_LIMITS, valid_limits

ROOT = Path(__file__).resolve().parents[1]


# The timer starts before a launch request. Reserve four minutes for shutdown.
def runtime_seconds(max_dollars):
    if type(max_dollars) is not int or not 1 <= max_dollars <= 30:
        raise ValueError("Set the authorized experiment limit explicitly")
    return max_dollars * 360000 // LIMITS[INSTANCE_TYPE] - 240


SOURCES = ("experiment.py", "cloud.py", "bootstrap.sh", "fetch.py", "serve.py",
           "play.py", "plan.py", "collect.py", "worker.py", "batches.py", "analyze.py", "human.py")
UPLOAD = ("bootstrap.sh", "fetch.py", "serve.py", "worker.py")


def write(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(value, f, sort_keys=True, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def read(path):
    return json.loads(path.read_text())


def hashes():
    return {name: sha256((ROOT / "src" / name).read_bytes()).hexdigest() for name in SOURCES}


def release_files():
    """Pin Qwen4's weight digests before requesting hardware."""
    repo, revision = RELEASES[MODEL], REVISIONS[MODEL]
    url = f"https://huggingface.co/api/models/{repo}/revision/{revision}?blobs=true"
    with urlopen(url, timeout=25) as r:
        doc = json.load(r)
    if doc["id"] != repo or doc["sha"] != revision:
        raise ValueError("Unexpected release")
    blobs = [s for s in doc["siblings"] if s["rfilename"].endswith(
        (".json", ".py", ".jinja", ".safetensors", ".model", ".txt"))]
    if not any("lfs" in s for s in blobs):
        raise ValueError("Missing weight hashes")
    return {MODEL: {"id": repo, "sha": revision, "siblings": blobs}}


def prepare(directory):
    """Freeze the schedule, code and Qwen4 release without renting a host."""
    if directory.exists():
        raise FileExistsError("Use a new run directory")
    games = schedule()
    source = hashes()
    files = release_files()
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    write(directory / "files.json", files)
    with ZipFile(directory / "source.zip", "x", ZIP_DEFLATED) as archive:
        for name in SOURCES:
            archive.write(ROOT / "src" / name, f"src/{name}")
    write(directory / "manifest.json", dict(
        hardware=INSTANCE_TYPE, allowed_hardware=list(LIMITS), **TOKEN_LIMITS,
        run_id="scored-" + secrets.token_hex(8), stage="scored", games=games, seed=SEED,
        revisions=REVISIONS, thinking=THINKING,
        source=source, python=sys.version,
        archive_hash=sha256((directory / "source.zip").read_bytes()).hexdigest(),
        files_hash=sha256((directory / "files.json").read_bytes()).hexdigest(), max_attempts=TRIES))
    print("Prepared", len(games), "games for", MODEL + ". No instance launched.")


def _deployment(directory, manifest):
    """Check the exact bytes to deploy. No prompts or decision logs go in the tar."""
    snapshot = (directory/"source.zip").read_bytes()
    files = (directory/"files.json").read_bytes()
    if (sha256(snapshot).hexdigest() != manifest.get("archive_hash")
            or sha256(files).hexdigest() != manifest.get("files_hash")):
        raise ValueError("Run snapshot changed")
    expected = {"src/" + name: digest for name, digest in manifest["source"].items()}
    pins = json.loads(files)
    if (set(pins) != set(manifest["revisions"])
            or any(pin["id"] != RELEASES[m] or pin["sha"] != REVISIONS[m]
                   for m, pin in pins.items())):
        raise ValueError("Unexpected deployment models")
    payload = {"files.json": files}
    with ZipFile(BytesIO(snapshot)) as archive:
        if sorted(archive.namelist()) != sorted(expected):
            raise ValueError("Unexpected run snapshot contents")
        for path, digest in expected.items():
            body = archive.read(path)
            if sha256(body).hexdigest() != digest:
                raise ValueError("Run snapshot disagrees with recorded source")
            if path.startswith("src/") and path[4:] in UPLOAD:
                payload[path[4:]] = body
    return payload


def validate(directory, manifest, *, require_pending=True):
    games = schedule()
    if (manifest.get("stage") != "scored" or
            not re.fullmatch("scored-[0-9a-f]{16}", manifest.get("run_id", ""))):
        raise ValueError("Unknown or mismatched stage")
    raw = (directory / "manifest.json").read_bytes()
    if (manifest != json.loads(raw)
            or manifest["source"] != hashes()
            or manifest["hardware"] != INSTANCE_TYPE
            or manifest["allowed_hardware"] != list(LIMITS) or not valid_limits(manifest)
            or manifest["revisions"] != REVISIONS
            or manifest["thinking"] != THINKING
            or manifest["seed"] != SEED or manifest["games"] != games
            or manifest.get("max_attempts") != TRIES):
        raise ValueError("Run snapshot changed")
    _deployment(directory, manifest)
    counts = verify(directory)
    if require_pending and counts["completed"] + counts["stalled"] >= counts["scheduled"]:
        raise ValueError("No pending games. Inspect any unresolved decisions offline.")
    return counts


def cloud():
    return LambdaCloud(Path(os.environ["LAMBDA_KEY_FILE"]).expanduser().read_text().strip())


def stop(directory, lease_id=None):
    # The normal exit and the independent watchdog share one termination lock.
    with (directory / "stop.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = directory / "lease.json"
        state = read(path)
        if lease_id is not None and state.get("lease_id") != lease_id:
            return
        if state.get("verified_terminated"):
            return
        if not state.get("instance_id") and not state.get("launch_pending"):
            # A stop during capacity polling must also prevent a later POST.
            if state.get("cloud_terminated_id"):
                state["verified_terminated"] = time.time()
            else:
                state["cancelled"] = True
            write(path, state)
            return
        name = state["cloud_name"]
        state.setdefault("stop_requested", time.time())
        write(path, state)
        cloud().terminate(name, state, lambda: write(path, state))
        state["verified_terminated"] = time.time()
        write(path, state)
        elapsed = state["verified_terminated"] - state["launch_timestamp"]
        print(f"Termination verified. Launch to confirmation {elapsed:.0f}s, "
              f"estimated upper cost ${elapsed * state['cloud_price_cents'] / 360000:.2f}", flush=True)


def watch(directory, parent, lease_id=None):
    while True:
        state = read(directory / "lease.json")
        if state.get("lease_id") != lease_id:
            return
        if state.get("verified_terminated") or state.get("cancelled"):
            return
        try:
            os.kill(parent, 0)
            alive = True
        except ProcessLookupError:
            alive = False
        if not alive or (time.time() >= state["deadline"] and
                         (state.get("instance_id") or state.get("launch_pending"))):
            try:
                stop(directory, lease_id)
                return
            except Exception as exc:  # noqa: BLE001 - retry termination after any provider or I/O failure
                print("Watchdog retry", type(exc).__name__, flush=True)
                time.sleep(3)
        time.sleep(1)


def ssh(directory):
    host = str(IPv4Address(read(directory / "lease.json")["ip"]))
    return ["ssh", "-i", str(Path(os.environ["LAMBDA_IDENTITY"]).expanduser()),
            "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "ForwardAgent=no",
            "-o", "ExitOnForwardFailure=yes", "-o", "StrictHostKeyChecking=accept-new",
            "-o", f"UserKnownHostsFile={directory / 'known_hosts'}", "-o", "ConnectTimeout=6",
            "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
            "ubuntu@" + host]


def upload(directory, manifest):
    with tempfile.TemporaryFile() as buf:
        with tarfile.open(fileobj=buf, mode="w") as tar:
            for name, data in _deployment(directory, manifest).items():
                info = tarfile.TarInfo(name)
                info.size, info.mode = len(data), 0o600
                tar.addfile(info, BytesIO(data))
        buf.seek(0)
        command = ("umask 077 && mkdir -p experiment && cd experiment && tar xf - && "
                   "bash bootstrap.sh >setup.log 2>&1 && cat packages.txt")
        with (directory / "packages.txt").open("wb") as packages:
            sp.run(ssh(directory) + [command], stdin=buf, stdout=packages,
                   timeout=max(1, read(directory / "lease.json")["deadline"] - time.time()), check=True)


def run_on_host(directory, deadline):
    from .batches import Resident
    with Resident(directory, ssh(directory)) as infer:
        result = collect(directory, infer, deadline, progress=lambda event: print(event, flush=True))
    print(result, flush=True)
    return result


def launch(directory, max_dollars, wait_minutes=0, *, runner=run_on_host, resume=False):
    # Load all local transport dependencies before we can incur a charge.
    from . import batches  # noqa: F401
    manifest = read(directory / "manifest.json")
    validate(directory, manifest)
    if not 0 <= wait_minutes <= 60:
        raise ValueError("Bad capacity wait")
    duration = runtime_seconds(max_dollars)
    path = directory / "lease.json"
    if path.exists():
        old = read(path)
        if not resume or not (old.get("verified_terminated") or old.get("cancelled")):
            raise ValueError("Confirm prior termination before using the explicit resume command")
    name = manifest["run_id"]
    api = cloud()
    key = os.environ["LAMBDA_SSH_KEY"]
    identity = Path(os.environ["LAMBDA_IDENTITY"]).expanduser()
    if not identity.is_file():
        raise FileNotFoundError("Missing SSH identity")
    api.verify_key(key, Path(str(identity) + ".pub").read_text())
    lease_id = secrets.token_hex(8)
    state = {"lease_id": lease_id, "deadline": time.time() + duration + wait_minutes * 60,
             "max_credit_cents": 100 * max_dollars}
    # Serialize resume with termination. A second launcher must never archive a
    # live lease or let an old watchdog take ownership of a replacement host.
    with (directory / "stop.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path.exists():
            current = read(path)
            if not resume or not (current.get("verified_terminated") or current.get("cancelled")):
                raise ValueError("Cannot replace a live lease")
            write(directory / ("lease-" + secrets.token_hex(8) + ".json"), current)
        write(path, state)

    def save():
        # The pre-launch capacity search costs nothing. The first POST starts
        # the clock, even when the reply is interrupted or capacity just vanished.
        if state.get("launch_pending"):
            state["deadline"] = state["launch_timestamp"] + duration
        with (directory / "stop.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            current = read(path)
            if (current.get("lease_id") != lease_id or current.get("cancelled")
                    or current.get("stop_requested") or current.get("verified_terminated")):
                if state.get("cancelled"):
                    return
                raise RuntimeError("Lease cancelled or replaced")
            write(path, state)
    try:
        with (directory / "watchdog.log").open("ab") as log:
            watcher = sp.Popen([sys.executable, "-B", "-m", "src.experiment", "watch", str(directory),
                                "--parent", str(os.getpid()), "--lease-id", lease_id],
                               cwd=ROOT, start_new_session=True, stdin=sp.DEVNULL, stdout=log, stderr=log)
        time.sleep(0.5)
        if watcher.poll() is not None:
            raise RuntimeError("Watchdog failed to start")
        instance = api.acquire(name, key, state, save, wait_seconds=wait_minutes * 60)
        print("Acquired", state["cloud_sku"], state["cloud_region"], flush=True)
        state["ip"] = api.wait_ready(instance, name)
        state["ready"] = time.time()
        save()
        for _ in range(24):
            if sp.run(ssh(directory) + ["true"], timeout=12, check=False).returncode == 0:
                break
            time.sleep(3)
        else:
            raise RuntimeError("SSH not ready")
        # Re-check the schedule and sources after any wait for capacity.
        validate(directory, manifest)
        print("Installing pinned runtime and checking model weights", flush=True)
        try:
            upload(directory, manifest)
        except sp.CalledProcessError:
            with (directory / "setup.log").open("wb") as log:
                sp.run(
                    ssh(directory) + ["cd experiment && tail -100 setup.log fetch.log"],
                    stdout=log,
                    timeout=15,
                    check=False,
                )
            raise
        if manifest != read(directory / "manifest.json"):
            raise ValueError("Manifest changed during installation")
        runner(directory, state["deadline"] - 25)
    finally:
        if state.get("instance_id") or state.get("launch_pending"):
            stop(directory, lease_id)
        else:
            state["cancelled"] = True
            save()


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "launch", "resume",
                                           "watch", "stop", "check"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--parent", type=int)
    parser.add_argument("--lease-id")
    parser.add_argument("--max-dollars", type=int)
    parser.add_argument("--wait-minutes", type=int, default=0)
    args = parser.parse_args()
    path = args.directory.resolve()
    if path.parent != ROOT / "experiment-data":
        parser.error("Use a directory directly under experiment-data/")
    if args.action == "prepare":
        prepare(path)
    elif args.action in ("launch", "resume"):
        if args.max_dollars is None:
            parser.error("Set an explicit authorized --max-dollars limit")
        def interrupt(*args):
            raise KeyboardInterrupt
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, interrupt)
        launch(path, args.max_dollars, args.wait_minutes, resume=args.action == "resume")
    elif args.action == "watch" and args.parent and args.parent > 1:
        watch(path, args.parent, args.lease_id)
    elif args.action == "stop":
        stop(path)
    elif args.action == "check":
        print(validate(path, read(path / "manifest.json"), require_pending=False))
    else:
        parser.error("Watch requires the controller PID")


if __name__ == "__main__":
    main()
