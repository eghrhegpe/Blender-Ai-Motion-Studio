"""Time fresh validated chapter plans on catalog archives, without rendering."""
import argparse
import json
from pathlib import Path
import platform
import statistics
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import arachne_preview as preview


def measure(work, repeats):
    scene = work["id"]
    chapters = range(1, work["chapters"] + 1)
    timings = []
    digests = set()
    for _ in range(repeats):
        with tempfile.TemporaryDirectory(prefix="arachne-plan-bench-") as tmp:
            start = time.perf_counter()
            plans = preview.derive_plans(ROOT, scene, Path(tmp) / "verified", chapters=chapters)
            timings.append((time.perf_counter() - start) * 1000)
            digests.add(preview.full.sha(preview.full.json_bytes(plans)))
    if len(digests) != 1:
        raise ValueError(f"{scene}: non-deterministic chapter plans")
    return {"scene": scene, "parts": work["parts"], "nativeChapters": len(chapters),
            "plansSha256": digests.pop(), "medianMs": round(statistics.median(timings), 2),
            "samplesMs": [round(t, 2) for t in timings]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    catalog = (ROOT / preview.full.BASE / "catalog.json").read_bytes()
    print(json.dumps({"python": platform.python_version(), "system": platform.system(),
                      "catalogSha256": preview.full.sha(catalog),
                      "results": [measure(w, args.repeats) for w in json.loads(catalog)["works"]]},
                     indent=2))


if __name__ == "__main__":
    main()
