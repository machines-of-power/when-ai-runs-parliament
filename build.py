"""Build the self-contained HTML research notebook."""

import argparse
from pathlib import Path

from src.book import render

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Check the HTML notebook without writing"
    )
    args = parser.parse_args()
    stale = []
    for filename, content in render(ROOT).items():
        path = ROOT / filename
        data = content.encode("utf-8")
        if path.is_file() and path.read_bytes() == data:
            print(f"Current  {filename}")
        elif args.check:
            stale.append(filename)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(path)
            print(f"Wrote    {filename}")
    if stale:
        raise SystemExit("Rebuild with python3 build.py: " + ", ".join(stale))


if __name__ == "__main__":
    main()
