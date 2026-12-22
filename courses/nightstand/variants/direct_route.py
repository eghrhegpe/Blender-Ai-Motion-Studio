"""Nightstand entry point for the shared direct-dimension cabinet route."""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from courses._furniture_route import build_route, nightstand_spec

SOURCE = Path(__file__).resolve().parents[1] / "nightstand.json"


def direct_route(spec=None, **overrides):
    return build_route(spec or nightstand_spec(**overrides))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--cabinet-width", type=float, default=None)
    ap.add_argument("--cabinet-height", type=float, default=None)
    ap.add_argument("--drawer-count", type=int, default=None)
    args = ap.parse_args()
    overrides = {k: v for k, v in {
        "cabinet_w": args.cabinet_width,
        "cabinet_h": args.cabinet_height,
        "drawer_count": args.drawer_count,
    }.items() if v is not None}
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    spec = nightstand_spec(**overrides)
    lesson = direct_route(spec)
    lesson["title"] = f"{spec.drawer_count}抽床头柜 · 真实尺寸直建"
    for key in ("number", "view", "hero", "color", "material"):
        lesson[key] = copy.deepcopy(source[key])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()