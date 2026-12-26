"""Fetch original 6.2 Astra submission from public upstream and verify exact pinned bytes."""
import argparse
import base64
import concurrent.futures
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parent
manifest = json.loads((ROOT / "source-manifest.json").read_text())
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--verify-only", action="store_true")
args = parser.parse_args()
original = ROOT / "original"
original.mkdir(exist_ok=True)

def valid(data, row):
    git_id = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    return len(data) == row["bytes"] and hashlib.sha256(data).hexdigest() == row["sha256"] and git_id == row["gitBlob"]

def fetch(row):
    path = original / row["file"]
    if path.exists():
        if not valid(path.read_bytes(), row):
            raise SystemExit(f"Refusing to replace a file that differs from upstream: {path.name}")
        return path.name
    if args.verify_only:
        raise SystemExit(f"Missing {path.name}")
    requests = [row["sourceURL"], f"https://api.github.com/repos/{manifest['repo']}/git/blobs/{row['gitBlob']}"]
    failures = []
    for ix, url in enumerate(requests):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "faithful-submission-replay"})
            with urllib.request.urlopen(request, timeout=60) as response:
                data = response.read()
            if ix:
                data = base64.b64decode(json.loads(data)["content"])
            if not valid(data, row):
                raise ValueError("Pinned size or digest mismatch")
            path.write_bytes(data)
            return path.name
        except (OSError, KeyError, ValueError) as e:
            failures.append(str(e))
    raise SystemExit(f"Unable to obtain {path.name}: {'; '.join(failures)}")

with concurrent.futures.ThreadPoolExecutor(max_workers=9) as pool:
    files = list(pool.map(fetch, manifest["files"]))
print("Verified upstream blobs:", ", ".join(files))
