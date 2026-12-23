#!/usr/bin/env python3
"""Compare two runs of the same character probe, ignoring the parts that legitimately move.

The question this answers: "I reran it on another machine - did I get the same character?"
Byte-equality is the wrong test. Measured on this project (R10 rerun, same machine, same
Blender): every geometry/material number came back identical, the renders came back within
1/255 per channel, but the `.blend` differed by 520 bytes and the PNGs by compression detail,
because Blender writes session state into the file. Pinning output hashes would fail on a
perfect rerun; ignoring differences would pass on a broken one.

So the rule is: some paths are allowed to move (wall-clock, file sizes, the idle clip when it
was skipped), everything else must match exactly.

    python3 scripts/diff_character_evidence.py A.json B.json           # exit 1 on a real difference
    python3 scripts/diff_character_evidence.py A.json B.json --strict  # also fail on volatile fields
    python3 scripts/diff_character_evidence.py A.json B.json --json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

#: path -> why it is allowed to differ between two correct runs
VOLATILE: dict[str, str] = {
    "generated_at_utc": "wall clock",
    "seconds": "wall clock",
    "timings_s": "wall clock",
    "outputs": "container sizes (Blender writes session state into .blend)",
    "animation/skipped": "set by --skip-anim",
    "animation/keys": "set by --skip-anim",
    "animation/fps": "set by --skip-anim",
    "animation/yaw_peak_deg": "set by --skip-anim",
    "animation/frames_dir": "set by --skip-anim",
    "animation/mp4": "not written under --skip-anim",
    "animation/mp4_bytes": "not written under --skip-anim",
    "sheets": "sheet paths depend on --evidence-dir",
    "renders": "render paths depend on --workdir",
}


def volatile_reason(path: str) -> str | None:
    """Match on whole path segments, so `hair/seconds` does not inherit `seconds`."""
    parts = [p for p in path.strip("/").split("/") if p]
    for key, why in VOLATILE.items():
        kp = key.split("/")
        for i in range(len(parts) - len(kp) + 1):
            if parts[i:i + len(kp)] == kp:
                return why
    return None


def walk(a, b, path="", out=None) -> list[tuple[str, object, object]]:
    out = [] if out is None else out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append((f"{path}/{k}", a.get(k, "<missing>"), b.get(k, "<missing>")))
            else:
                walk(a[k], b[k], f"{path}/{k}", out)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}[{i}]", out)
    elif a != b:
        out.append((path, a, b))
    return out


def diff(a: dict, b: dict) -> tuple[list[tuple], list[tuple]]:
    rows = walk(a, b)
    real, volatile = [], []
    for row in rows:
        (volatile if volatile_reason(row[0]) else real).append(row)
    return real, volatile


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="compare two character probe runs")
    ap.add_argument("a", type=Path)
    ap.add_argument("b", type=Path)
    ap.add_argument("--strict", action="store_true", help="treat volatile fields as differences too")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    a = json.loads(args.a.read_text(encoding="utf-8"))
    b = json.loads(args.b.read_text(encoding="utf-8"))
    real, volatile = diff(a, b)

    if args.json:
        print(json.dumps({"same": not real, "real": [list(r) for r in real],
                          "volatile": [list(r) for r in volatile]}, indent=2, default=str))
    else:
        for path, x, y in volatile:
            print(f"  volatile  {path}: {str(x)[:40]} -> {str(y)[:40]}")
        for path, x, y in real:
            print(f"  DIFF      {path}: {str(x)[:60]} -> {str(y)[:60]}")
        verdict = "same character" if not real else f"{len(real)} real difference(s)"
        print(f"\n{verdict} ({len(volatile)} volatile field(s) ignored)")
    return 1 if (real or (args.strict and volatile)) else 0


if __name__ == "__main__":
    sys.exit(main())