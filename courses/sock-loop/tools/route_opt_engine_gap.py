#!/usr/bin/env python3
"""Record the current engine validation gap for S Z 0.

This is a Route-A external probe: it imports the read-only engine compiler and
does not modify engine/**.  The expected Blender behaviour is separately recorded
by route_opt_probe.py (native resize accepts zero).
"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "build" / "route-opt" / "engine-gap.json"
COURSE_DIR = ROOT / "build" / "route-opt" / "engine-gap"


def main():
    COURSE_DIR.mkdir(parents=True, exist_ok=True)
    course_path = COURSE_DIR / "sz0-course.json"
    course = {
        "title": "route-a-s-z-zero-gap",
        "chapters": [{
            "title": "zero z scale",
            "steps": [
                {"cmd": "CIRC", "title": "circle", "vertices": 16},
                {"cmd": "TAB", "title": "edit"},
                {"cmd": "S Z 0", "title": "flatten ring"},
            ],
        }],
    }
    course_path.write_text(json.dumps(course, ensure_ascii=False, indent=2), encoding="utf-8")

    sys.argv = [str(ROOT / "engine" / "scene.py"), "--", str(course_path)]
    spec = importlib.util.spec_from_file_location("route_a_scene", ROOT / "engine" / "scene.py")
    module = importlib.util.module_from_spec(spec)
    error = None
    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # expected: compiler rejects zero
        error = {
            "type": type(exc).__name__,
            "message": str(exc),
            "expected_native_behavior": "For a planar/non-planar selected ring, Blender resize with z=0 collapses all selected Z coordinates to the transform median; route_opt_probe.py measured all_z_equal=true for a planar circle.",
            "expected_course_workflow_if_engine_fixed": "Select whole ring -> S Z 0 (flatten) -> G Z to target height. Current route instead selects rear/front groups and performs separate G Z moves.",
            "source_location": "engine/scene.py numeric validation rejects val == 0 with 'invalid command or arguments'; S scale values are checked as truthy.",
        }

    result = {
        "course": str(course_path.relative_to(ROOT)),
        "command": "S Z 0",
        "compiler_accepted": error is None,
        "error": error,
        "note": "No engine file was changed by Route A. Engine repair belongs to Route C.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUT)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if error is None:
        raise SystemExit("unexpected: S Z 0 was accepted")


if __name__ == "__main__":
    main()
