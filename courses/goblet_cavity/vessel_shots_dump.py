"""Dump evaluated mesh, cavity partition and cage for evidence screenshots.

Run inside Blender:
  blender -b <model.blend> --python courses/goblet_cavity/vessel_shots_dump.py -- out.json

Uses the shared engine.vessel_geometry ruler (same classification and wall /
cavity measurement as the probe), not the old course-local helpers.
"""
import json
import sys
from pathlib import Path

import bmesh
import bpy

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine import vessel_geometry as vg  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
import vessel_probe as vp  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:]
out_path = Path(args[0])
obj, bm = vp.evaluated_object()
bm.verts.ensure_lookup_table()
bm.edges.ensure_lookup_table()
bm.faces.ensure_lookup_table()
coords = [tuple(v.co) for v in bm.verts]
poly = [[v.index for v in f.verts] for f in bm.faces]
zmin = min(c[2] for c in coords)
zmax = max(c[2] for c in coords)
rmax = max((c[0] ** 2 + c[1] ** 2) ** 0.5 for c in coords)
part = vg.classify_vessel(coords, poly, mouth_dir=(0.0, 0.0, 1.0),
                          ray_origin=(0.0, 0.0, zmax + (zmax - zmin) + 0.5))
inner, outer, rim = part["inner"], part["outer"], part["rim"]
faces = []
for f in bm.faces:
    p = "inner" if f.index in inner else ("rim" if f.index in rim else "outer")
    faces.append({"part": p, "v": [[round(c, 4) for c in v.co] for v in f.verts]})
loops = vp.control_loops(obj)
mesh = obj.data
mw = obj.matrix_world
cage_v = [[round(c, 4) for c in (mw @ v.co)] for v in mesh.vertices]
cage_e = [list(e.vertices) for e in mesh.edges]
inner_ids, outer_ids = sorted(inner), sorted(outer)
loops_info = vg.boundary_loop_info(coords, poly, inner_ids) if inner_ids else {}
wall = None
cav = {}
if inner_ids and outer_ids:
    wall = vg.wall_metrics(coords, poly, inner_ids, outer_ids)
    wall["classification"] = {
        "inner_faces": len(inner_ids), "outer_faces": len(outer_ids),
        "rim_faces": len(rim), "boundary_loops": loops_info.get("loop_count"),
        "boundary_edges": loops_info.get("boundary_edges"),
        "method": part.get("method"), "fallback_from": part.get("fallback_from"),
    }
    cav = vg.cavity_metrics(coords, poly, inner_ids,
                            grid_sizes=(32, 64, 96, 192), primary_grid=96)
data = {
    "faces": faces,
    "cage_vertices": cage_v,
    "cage_edges": cage_e,
    "control_loops": loops,
    "bounds": {"z_min": zmin, "z_max": zmax, "max_radius": rmax},
    "wall": wall,
    "cavity": cav,
    "classification": wall["classification"] if wall else {},
}
out_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
bm.free()
print("SHOTS_DUMP", out_path)
