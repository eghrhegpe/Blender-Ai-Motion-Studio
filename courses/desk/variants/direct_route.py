"""Desk entry point for the shared direct-dimension cabinet route.

The shared implementation lives in ``courses/_furniture_route.py`` so the
nightstand variant can reuse the same cabinet, drawer, top-panel and support
generation without copying another route.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from courses._furniture_route import (FurnitureSpec as DeskSpec, _step as _s,
                                      build_route, desk_spec)

SOURCE = Path(__file__).resolve().parents[1] / "desk.json"


def direct_route(spec: DeskSpec | None = None):
    return build_route(spec or desk_spec())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--cabinet-width", type=float, default=None,
                    help="optional structural variant; drawer width is derived automatically")
    args = ap.parse_args()
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    spec = desk_spec() if args.cabinet_width is None else DeskSpec(cabinet_w=args.cabinet_width)
    lesson = direct_route(spec)
    lesson["title"] = "抽屉办公桌 · 真实尺寸直建"
    for key in ("number", "view", "hero", "color", "material"):
        lesson[key] = copy.deepcopy(source[key])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()