"""Rebuild the three quarry prototype parts as the course script documents them.

The recorder that produced the published film is not in this repo, so the reference
is rebuilt from the three bmesh calls the course script itself spells out:

  rock (quarry-procedural_build.py:44-53)   create_cube(size=1.0) + bevel(0.02, 2) + inset(0.16, -0.05)
  tower (:55-68)                            create_cone(9, r, r*0.72, depth) + bevel(0.008, 2) + inset
  slab (:70-82)                             create_cube(size=1.0) + bevel(0.02, 2) + inset

`nb.part(bm, ..., scale=(...))` puts the size on the *object*, so edits run on the
1 m cube and the scale is applied afterwards.  World coordinates below are
local * scale, which is what the film shows.

  blender -b --factory-startup -P workbench/quarry-detail-cmd/ref_rebuild.py -- /tmp/ref.json
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inset_rule import tower_inset  # noqa: E402

MODE = "absolute"
PARTS = {
    "rock01": dict(kind="cube", scale=(0.2664, 0.2361, 0.1918), bevel=0.02),
    "tower01": dict(kind="cone", segments=9, radius=0.0786, depth=0.3206,
                    shrink=0.72, scale=(1.0, 1.0, 1.0), bevel=0.008),
    "slab01": dict(kind="cube", scale=(0.1709, 0.2572, 0.024), bevel=0.02),
}
BEVEL_SEGMENTS = 2
INSET = 0.16
INSET_DEPTH = -0.05


def bevel_all(bm, offset, segments=BEVEL_SEGMENTS):
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=offset, offset_type="OFFSET",
                    segments=segments, profile=0.5, affect="EDGES", clamp_overlap=True)


def inset_top(bm, thickness=INSET, depth=INSET_DEPTH):
    top = max((f for f in bm.faces if f.normal.z > 0.9),
              key=lambda f: f.calc_center_median().z)
    bmesh.ops.inset_region(bm, faces=[top], thickness=thickness, depth=depth,
                           use_even_offset=True)


def build(spec):
    bm = bmesh.new()
    if spec["kind"] == "cube":
        bmesh.ops.create_cube(bm, size=1.0)
    else:
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False,
                              segments=spec["segments"], radius1=spec["radius"],
                              radius2=spec["radius"] * spec["shrink"],
                              depth=spec["depth"])
    bevel_all(bm, spec["bevel"])
    if MODE == "relative" and spec["kind"] == "cone":
        thickness, depth = tower_inset(spec["radius"], spec["segments"],
                                       spec["shrink"], spec["bevel"])
        inset_top(bm, thickness, -depth)
    else:
        inset_top(bm)
    sx, sy, sz = spec["scale"]
    scale = Vector((sx, sy, sz))
    verts = [tuple(v.co * scale) for v in bm.verts]
    edges = [tuple(sorted((e.verts[0].index, e.verts[1].index))) for e in bm.edges]
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    return dict(verts=verts, edges=edges, faces=faces,
                local_verts=[tuple(v.co) for v in bm.verts])


def main():
    global MODE
    ap = argparse.ArgumentParser()
    ap.add_argument("--tower-inset", choices=("absolute", "relative"), default="absolute")
    ap.add_argument("out")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    args = ap.parse_args(argv)
    MODE = args.tower_inset
    out = Path(args.out)
    payload = {}
    for name, spec in PARTS.items():
        payload[name] = build(spec)
    out.write_text(json.dumps(payload))
    for name, part in payload.items():
        print(name, "verts", len(part["verts"]), "edges", len(part["edges"]),
              "faces", len(part["faces"]))


main()