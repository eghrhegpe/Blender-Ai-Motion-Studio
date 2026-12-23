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
import re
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

# ---------------------------------------------------------------- coverage
# Anything the script built without going through C.box/C.plane is invisible to us:
# bmesh primitives, curves, cloth, imported beds.  Say how much of the scene that is,
# so a draft can never look complete while teaching half a bed.
def _verts(ob):
    """Evaluated vertex count: the base mesh of a bevelled box is still 8 verts, and
    comparing that against a finished 56-vert leg would understate what we captured."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    if ob.type == "MESH":
        me = ev.to_mesh()
        n = len(me.vertices)
        ev.to_mesh_clear()
        return n
    if ob.type == "CURVE":
        return sum(len(s.bezier_points) + len(s.points) for s in ob.data.splines)
    return 0


def _is_plain_box(ob):
    """8 verts, 6 quads, every vert on a bbox corner == what ADD+S+G can rebuild exactly.
    Such an object outside C.box means its module is not patched (or it came from another
    course's .blend), which is a fixable coverage hole - unlike bmesh/cloth work."""
    if ob.type != "MESH":
        return False
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        if len(me.vertices) != 8 or len(me.polygons) != 6:
            return False
        if not all(len(p.vertices) == 4 for p in me.polygons):
            return False
        xs = [v.co.x for v in me.vertices]
        ys = [v.co.y for v in me.vertices]
        zs = [v.co.z for v in me.vertices]
        corners = {(x, y, z) for x in (min(xs), max(xs)) for y in (min(ys), max(ys))
                   for z in (min(zs), max(zs))}
        got = {(round(v.co.x, 6), round(v.co.y, 6), round(v.co.z, 6)) for v in me.vertices}
        return got == {(round(x, 6), round(y, 6), round(z, 6)) for x, y, z in corners}
    finally:
        ev.to_mesh_clear()


def _kind(ob):
    if re.search(r"_(section|sec)$", ob.name):
        return "helper"
    if _is_plain_box(ob):
        return "box_shaped"
    return "procedural"


recorded = {b["name"] for b in blocks}
scene = []
for ob in sorted(bpy.data.objects, key=lambda o: o.name):
    if ob.type not in {"MESH", "CURVE"}:
        continue                      # lights, camera, empties are not geometry
    scene.append({"name": ob.name, "type": ob.type, "verts": _verts(ob),
                  "recorded": ob.name in recorded})
total_v = sum(s["verts"] for s in scene)
kept_v = sum(s["verts"] for s in scene if s["recorded"])
coverage = {
    "objects": len(scene),
    "captured_objects": sum(1 for s in scene if s["recorded"]),
    "scene_verts": total_v,
    "captured_verts": kept_v,
    "uncovered": [{"name": s["name"], "type": s["type"], "verts": s["verts"],
                   "kind": None if s["recorded"] else _kind(bpy.data.objects[s["name"]])}
                  for s in scene if not s["recorded"]],
}

DEST.parent.mkdir(parents=True, exist_ok=True)
DEST.write_text(json.dumps({"script": str(SCRIPT.relative_to(ROOT)),
                            "module": str(MODULE.relative_to(ROOT)),
                            "coverage": coverage, "parts": blocks}, indent=1),
                encoding="utf-8")
print(json.dumps({"recorded": len(blocks), "dest": str(DEST),
                  "coverage": f"{coverage['captured_objects']}/{coverage['objects']} objects, "
                              f"{kept_v}/{total_v} verts"}))