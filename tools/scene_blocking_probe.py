"""Record the box/plane blocking of a workbench script without rendering it.

Runs the script with ``bed_common`` patched (the script's own ``import`` picks up
the patched module), so loops, constants and helper calls resolve exactly as they
do in production -- no AST guessing.  ``shoot`` / ``save_as_mainfile`` are no-ops.

The patched module must expose ``box(name, size, loc, ...)`` and ``plane(mesh, size, loc, mat)``
and ``shoot(...)``; anything else is left untouched.  ``--module`` defaults to the bedroom's
``bed_common`` so the original two-argument call still works.

Usage:
  blender -b --factory-startup --python-exit-code 1 -t 4 \
    --python tools/scene_blocking_probe.py -- <script.py> <blocking.json> [<script out dir>] \
    [--module workbench/bedroom/bed_common.py]
"""
import importlib.util
import json
import runpy
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
ARGS = [a for a in sys.argv[sys.argv.index("--") + 1:]]
MODULE = ROOT / "workbench" / "bedroom" / "bed_common.py"
if "--module" in ARGS:
    at = ARGS.index("--module")
    MODULE = Path(ARGS[at + 1]).resolve()
    del ARGS[at:at + 2]
SCRIPT = Path(ARGS[0]).resolve()
DEST = Path(ARGS[1]).resolve()
# the workbench script reads its own argv[-1] as the output dir: never let it see DEST
SCRIPT_OUT = Path(ARGS[2]).resolve() if len(ARGS) > 2 else (ROOT / "workbench" / "bedroom" / "out")

sys.path.insert(0, str(MODULE.parent))
_spec = importlib.util.spec_from_file_location(MODULE.stem, MODULE)
C = importlib.util.module_from_spec(_spec)
sys.modules[MODULE.stem] = C          # the script's "import <stem> as C" reuses this object
_spec.loader.exec_module(C)

blocks = []
_box, _plane = C.box, C.plane


def box(name, size, loc, *a, **k):
    blocks.append({"kind": "box", "name": name,
                   "size": [round(float(v), 4) for v in size],
                   "loc": [round(float(v), 4) for v in loc],
                   "finish": {"bevel": round(float(k.get("bevel", 0.0)), 5),
                              "segments": int(k.get("segments", 2)),
                              "subsurf": int(k.get("subsurf", 0))}})
    return _box(name, size, loc, *a, **k)


def plane(me, size, loc, material):
    blocks.append({"kind": "plane", "name": me.name,
                   "size": [round(float(size), 4)] * 2,
                   "loc": [round(float(v), 4) for v in loc]})
    return _plane(me, size, loc, material)


C.box, C.plane = box, plane
C.shoot = lambda *a, **k: None
bpy.ops.wm.save_as_mainfile = lambda *a, **k: {"FINISHED"}

sys.path.insert(0, str(SCRIPT.parent))
sys.argv = [str(SCRIPT), str(SCRIPT_OUT)]
runpy.run_path(str(SCRIPT), run_name="__main__")

DEST.parent.mkdir(parents=True, exist_ok=True)
DEST.write_text(json.dumps({"script": str(SCRIPT.relative_to(ROOT)),
                            "module": str(MODULE.relative_to(ROOT)), "parts": blocks}, indent=1),
                encoding="utf-8")
print(json.dumps({"recorded": len(blocks), "dest": str(DEST)}))