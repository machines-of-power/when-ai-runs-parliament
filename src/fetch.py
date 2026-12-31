"""Fetch the pinned Qwen4 files on the temporary GPU host, verifying each one."""
import hashlib
import json
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.parse import quote

if __package__:
    from .serve import MODEL, RELEASES, REVISIONS
else:  # The remote snapshot places both scripts in the same directory.
    from serve import MODEL, RELEASES, REVISIONS


def ranges(url, partial, size, chunk=1 << 30):
    """Download a large shard in parallel and reassemble the pieces in order."""
    def part(start):
        length = min(chunk, size - start)
        path = partial.with_suffix(f".slice-{start}")
        subprocess.run(["curl", "-fsSL", "--proto", "=https", "--retry", "3",
                        "--connect-timeout", "15", "--max-time", "150",
                        "--range", f"{start}-{start+length-1}", "--max-filesize", str(length),
                        "-o", str(path), url], check=True)
        if path.stat().st_size != length:
            raise ValueError("Server did not honor the requested range")
        return path

    start = partial.stat().st_size if partial.exists() else 0
    with ThreadPoolExecutor(12) as pool, partial.open("ab") as out:
        for piece in pool.map(part, range(start, size, chunk)):
            with piece.open("rb") as data:
                shutil.copyfileobj(data, out, 4 << 20)
            piece.unlink()


def fetch(file):
    name = file["rfilename"]
    if PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts:
        raise ValueError("Unexpected filename")
    path = Path("weights") / MODEL / name
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".partial")
    url = f"https://huggingface.co/{RELEASES[MODEL]}/resolve/{REVISIONS[MODEL]}/{quote(name)}?download=true"

    def verified(p):
        if not p.is_file() or p.stat().st_size != file["size"]:
            return False
        if "lfs" in file:
            digest, target = hashlib.sha256(), file["lfs"]["sha256"]
        else:
            digest, target = hashlib.sha1(f"blob {file['size']}\0".encode()), file["blobId"]
        with p.open("rb") as f:
            while block := f.read(8 << 20):
                digest.update(block)
        return digest.hexdigest() == target

    if verified(path):
        return
    if file["size"] > 16 << 30:
        try:
            ranges(url, partial, file["size"])
            if verified(partial):
                partial.replace(path)
                print("Verified", MODEL, name, file["size"], flush=True)
                return
            partial.unlink(missing_ok=True)
        except (ValueError, subprocess.CalledProcessError):
            # A host may not serve ranges. Resume or fall back to a normal download.
            pass
    for attempt in range(4):
        rc = subprocess.call(["curl", "-fsSL", "--proto", "=https", "--connect-timeout", "15",
                              "--speed-time", "55", "--speed-limit", "100000",
                              "--max-time", "700", "-C", "-", "-o", str(partial), url])
        if rc == 0 and verified(partial):
            partial.replace(path)
            print("Verified", MODEL, name, file["size"], flush=True)
            return
        if rc in (0, 33, 36):
            partial.unlink(missing_ok=True)
        print("Retry", rc, MODEL, name, flush=True)
        time.sleep(2 ** attempt)
    raise RuntimeError(f"Could not verify {name}")


if __name__ == "__main__":
    releases = json.loads(Path("files.json").read_text())
    if (set(releases) != {MODEL} or releases[MODEL]["id"] != RELEASES[MODEL]
            or releases[MODEL]["sha"] != REVISIONS[MODEL]):
        raise ValueError("Expected the pinned Qwen4 release")
    tasks = sorted(releases[MODEL]["siblings"], key=lambda file: -file["size"])
    with ThreadPoolExecutor(24) as pool:
        list(pool.map(fetch, tasks))
    print("Verified files", len(tasks))
