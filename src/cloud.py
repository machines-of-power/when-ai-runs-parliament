"""One H100 experiment host. Adapted from Balance of Power Dyads, lambda_cloud.py. See https://docs.lambda.com/api/cloud.

Use one writer per journal, a unique name per run, and an atomic save callback.
Always call terminate in a finally block, including when acquire was interrupted.
"""

import json
import random
import time
from http.client import HTTPException
from ipaddress import IPv4Address
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

API = "https://cloud.lambda.com/api/v1"
INSTANCE_TYPE = "gpu_1x_h100_sxm5"
LIMITS = {INSTANCE_TYPE: 489, "gpu_1x_h100_pcie": 379}
LAUNCH = "/instance-operations/launch"
TERMINATE = "/instance-operations/terminate"
CAPACITY = "instance-operations/launch/insufficient-capacity"


class CloudError(RuntimeError):
    """A failure requiring attention. Never include raw provider messages or keys."""


class TransientError(CloudError):
    """Read operations may be retried. A launch may have succeeded."""


class _Rejected(CloudError):
    def __init__(self, status, code):
        """Translate the HTTP status without exposing the provider response."""
        self.status = status
        self.capacity = status == 400 and code == CAPACITY
        reason = {
            400: "check parameters or quota",
            401: "check API key",
            403: "check account access",
            404: "resource unavailable",
        }.get(status, "request rejected")
        super().__init__(f"Lambda HTTP {status} ({reason})")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        # Never forward an Authorization header or replay a launch.
        """Reject redirects so a bearer token cannot be forwarded to another host."""
        return


class LambdaCloud:
    def __init__(
        self,
        api_key,
        *,
        sku=INSTANCE_TYPE,
        max_cents=None,
        opener=None,
        sleep=time.sleep,
        clock=time.monotonic,
        jitter=random.uniform,
    ):
        """Validate the GPU price ceiling and initialize an authenticated Lambda client."""
        if not api_key or not api_key.isascii() or not all(33 <= ord(c) <= 126 for c in api_key):
            raise CloudError("Invalid Lambda API key format")
        if sku not in LIMITS:
            raise CloudError("Unsupported Lambda instance type")
        self.sku = sku
        self.max_cents = LIMITS[sku] if max_cents is None else max_cents
        if type(self.max_cents) is not int or not 0 < self.max_cents <= LIMITS[sku]:
            raise CloudError("Invalid hourly price ceiling for this instance type")
        self._price_limit = self.max_cents
        self._key = api_key
        self._open = opener or build_opener(_NoRedirect()).open
        self._sleep, self._clock, self._jitter = sleep, clock, jitter
        self._next_call = self._next_launch = 0

    def _pause(self, attempt):
        """Apply bounded exponential backoff with jitter after transient API failures."""
        self._sleep(self._jitter(0.8, 1.2) * min(60, 3 * 2 ** min(attempt, 5)))

    def _wait_slot(self, path):
        # Lambda allows one request per second and five launches per minute.
        """Space API calls and enforce the separate launch rate limit."""
        earliest = max(self._next_call, self._next_launch if path == LAUNCH else 0)
        delay = earliest - self._clock()
        if delay > 0:
            self._sleep(delay)

    def _request(self, path, payload=None):
        """Send a single Lambda API request without following redirects or retrying a launch."""
        self._wait_slot(path)
        self._next_call = self._clock() + 1.05
        if path == LAUNCH:
            self._next_launch = self._clock() + 12.05
        headers = {
            "Authorization": "Bearer " + self._key,
            "Accept": "application/json",
            "User-Agent": "MachinesOfPower-Experiment/1.0",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
        body = None if payload is None else json.dumps(payload).encode()
        try:
            with self._open(Request(API + path, body, headers), timeout=20) as response:
                result = json.load(response)
        except HTTPError as exc:
            status = exc.code
            try:
                with exc:
                    code = json.loads(exc.read(65536))["error"]["code"]
            except (ValueError, TypeError, KeyError, HTTPException, OSError):
                code = None
            if status == 429 or (status == 400 and code == CAPACITY):
                raise _Rejected(status, code) from None
            if status in (408, 425) or status >= 500 or 300 <= status < 400:
                raise TransientError(f"Lambda HTTP {status}") from None
            raise _Rejected(status, code) from None
        except (OSError, HTTPException, ValueError):
            raise TransientError("Lambda connection failed or response unreadable") from None
        if not isinstance(result, dict) or "data" not in result or result.get("page_token"):
            raise TransientError("Incomplete Lambda response")
        return result["data"]

    def _get(self, path):
        """Retry a read-only Lambda request on transient failures."""
        for attempt in range(6):
            try:
                return self._request(path)
            except _Rejected as exc:
                if exc.status != 429:
                    raise
            except TransientError:
                pass
            self._pause(attempt)
        raise TransientError("Could not read Lambda inventory after retries")

    def verify_key(self, ssh_key: str, public_key: str):
        """Compare OpenSSH key type and material, ignoring the comment."""
        registered = self._get("/ssh-keys")
        expected = public_key.split()[:2]
        matches = [k for k in registered if k.get("name") == ssh_key]
        if (
            len(expected) != 2
            or len(matches) != 1
            or matches[0].get("public_key", "").split()[:2] != expected
        ):
            raise CloudError("Registered Lambda SSH key is missing, ambiguous or mismatched")

    def _inventory(self):
        # Omitting both page parameters requests the entire inventory.
        """Fetch the complete instance list and reject malformed inventory records."""
        rows = self._get("/instances")
        if not isinstance(rows, list) or any(
            not isinstance(row, dict) or not row.get("id") or not row.get("status") for row in rows
        ):
            raise CloudError("Invalid Lambda inventory")
        return rows

    def _owned(self, instance_id, name, sku):
        """Verify the recorded instance ID, name and GPU type before taking action."""
        matches = [row for row in self._inventory() if row["id"] == instance_id]
        if not matches:
            return None
        row = matches[0]
        if (
            len(matches) != 1
            or row.get("name") != name
            or sku not in LIMITS
            or row.get("instance_type", {}).get("name") != sku
        ):
            raise CloudError("Lambda instance identity mismatch, refusing to act")
        return row

    @staticmethod
    def _remember(instance_id, state, save):
        """Persist the instance ID as soon as Lambda acknowledges a launch."""
        state.update(instance_id=instance_id, launch_pending=False)
        save()
        return instance_id

    def _reconcile(self, name, state, save):
        # The API has no documented idempotency key. An empty inventory after
        # a lost POST is not evidence that it is safe to launch a second time.
        """Resolve an uncertain launch by name before permitting another launch attempt."""
        for attempt in range(7):
            matches = [row for row in self._inventory() if row.get("name") == name]
            if matches:
                row = matches[0]
                if (
                    len(matches) != 1
                    or state.get("cloud_sku") not in LIMITS
                    or row.get("instance_type", {}).get("name") != state["cloud_sku"]
                    or row.get("region", {}).get("name") != state["cloud_region"]
                    or row.get("ssh_key_names") != [state["cloud_key"]]
                ):
                    raise CloudError("Ambiguous Lambda ownership, inspect the run in the dashboard")
                return self._remember(row["id"], state, save)
            self._pause(attempt)
        raise CloudError("Launch unresolved. Check the Lambda dashboard before restarting this run")

    def acquire(self, name: str, ssh_key: str, state: dict, save, *, wait_seconds=0) -> str:
        """Wait for capacity in any region. Resume the journal after a restart."""
        if not name or len(name) > 64 or not ssh_key:
            raise CloudError("Missing or invalid Lambda instance name or SSH key name")
        if state.get("instance_id") or state.get("launch_pending"):
            if (
                state.get("cloud_name") != name
                or state.get("cloud_key") != ssh_key
                or state.get("cloud_sku") != self.sku
            ):
                raise CloudError("Run name or SSH key differs from the Lambda journal")
            return state.get("instance_id") or self._reconcile(name, state, save)

        defaults = [w["id"] for w in self._get("/workspaces") if w.get("is_default") is True]
        if len(defaults) != 1 or not defaults[0]:
            raise CloudError("No unique default Lambda workspace")
        # The 64-bit random run name is fixed for this entire search. Check
        # for a collision before polling so a scarce offer can be accepted
        # on the very next permitted API request.
        if any(row.get("name") == name for row in self._inventory()):
            raise CloudError("Lambda instance name already exists outside this journal")
        until = self._clock() + wait_seconds
        for attempt in range(1 + wait_seconds if wait_seconds else 4):
            offers = self._get("/instance-types")
            if wait_seconds:
                if self._clock() >= until:
                    break
                # Only the two single-H100 SKUs qualify. Never substitute a bundle.
                for sku, max_cents in LIMITS.items():
                    if offers.get(sku, {}).get("regions_with_capacity_available"):
                        self.sku, self.max_cents = sku, min(max_cents, self._price_limit)
                        break
            offer = offers.get(self.sku)
            if offer is not None:
                hardware = offer["instance_type"]
                if (
                    hardware["name"] != self.sku
                    or hardware["specs"]["gpus"] != 1
                    or hardware.get("architecture") != "x86_64"
                ):
                    raise CloudError("Lambda returned unexpected hardware")
                price = hardware.get("price_cents_per_hour")
                if type(price) is not int or not 0 < price <= self.max_cents:
                    raise CloudError("Hourly price missing or above the configured ceiling")
                for region in offer["regions_with_capacity_available"]:
                    payload = {
                        "name": name,
                        "instance_type_name": self.sku,
                        "workspace_id": defaults[0],
                        "image": {"family": "lambda-stack-24-04"},
                        "region_name": region["name"],
                        "ssh_key_names": [ssh_key],
                    }
                    self._wait_slot(LAUNCH)
                    if wait_seconds and self._clock() >= until:
                        break
                    state.update(
                        cloud_name=name,
                        cloud_key=ssh_key,
                        cloud_region=region["name"],
                        cloud_sku=self.sku,
                        cloud_price_cents=price,
                        launch_pending=True,
                        launch_timestamp=time.time(),
                    )
                    save()
                    try:
                        data = self._request(LAUNCH, payload)
                    except _Rejected as exc:
                        state["launch_pending"] = False
                        save()
                        if exc.capacity:
                            continue
                        if exc.status == 429:
                            break
                        raise
                    except TransientError:
                        return self._reconcile(name, state, save)
                    ids = data.get("instance_ids") if isinstance(data, dict) else None
                    if (
                        isinstance(ids, list)
                        and len(ids) == 1
                        and isinstance(ids[0], str)
                        and ids[0]
                    ):
                        return self._remember(ids[0], state, save)
                    return self._reconcile(name, state, save)
            if wait_seconds:
                # _request also enforces at least 1.05 seconds between API calls.
                self._sleep(min(1.1, max(0, until - self._clock())))
            else:
                self._pause(attempt)
        raise CloudError("No capacity, no rental started")

    def wait_ready(self, instance_id, name) -> str:
        """Wait for the owned instance to become active and return its validated IPv4 address."""
        for _ in range(90):
            row = self._owned(instance_id, name, self.sku)
            if row:
                if row["status"] == "active" and row.get("ip"):
                    try:
                        return str(IPv4Address(row["ip"]))
                    except ValueError:
                        raise CloudError("Unexpected Lambda IPv4 address") from None
                if row["status"] not in ("booting", "active"):
                    raise CloudError("Lambda instance failed to become active")
            self._sleep(10)
        raise CloudError("Timed out waiting for Lambda instance")

    def terminate(self, name, state, save) -> None:
        """Only touch the recorded ID. Confirm disappearance before closing the journal."""
        instance_id = state.get("instance_id")
        if not instance_id and not state.get("launch_pending"):
            return
        if not name or state.get("cloud_name") != name:
            raise CloudError("Lambda journal belongs to a different run")
        if not instance_id:
            instance_id = self._reconcile(name, state, save)
        absent = 0
        for attempt in range(60):
            row = self._owned(instance_id, name, state.get("cloud_sku"))
            if row is None:
                absent += 1
            else:
                absent = 0
            if absent >= 3 or (row and row["status"] == "terminated"):
                state.update(
                    cloud_terminated_id=instance_id, instance_id=None, launch_pending=False
                )
                save()
                return
            if row and row["status"] != "terminating":
                try:
                    self._request(TERMINATE, {"instance_ids": [instance_id]})
                except _Rejected as exc:
                    if exc.status not in (404, 409, 429):
                        raise
                except TransientError:
                    pass  # Recheck ownership and status before any retry.
            self._pause(min(attempt, 2))
        raise CloudError("Termination unconfirmed. Check the Lambda dashboard and retry cleanup")
