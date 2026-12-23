"""Audit static skirt clearance under fixed versus native body tessellation."""
import argparse
from copy import copy
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from real_body_clearance import BodyClearance
from fit_pose_probe import _evaluated_surfaces
from run_real_skirt_drive import setup, sha
from blender_anny_binding import pose
from engine.geometry_math import triangles_intersect


def native_snapshot(body, faces):
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        if [tuple(f.vertices) for f in mesh.polygons] != [tuple(f) for f in faces]:
            raise ValueError("evaluated body quad topology or ordering changed")
        mesh.calc_loop_triangles()
        vertices = np.asarray([tuple(ev.matrix_world @ v.co) for v in mesh.vertices])
        rows = [(t.polygon_index, tuple(t.vertices)) for t in mesh.loop_triangles]
        return vertices, rows
    finally:
        ev.to_mesh_clear()


def native_oracle(vertices, faces, rows, *, waist_z, leg_z):
    fixed = BodyClearance(vertices, faces, waist_z=waist_z, leg_z=leg_z)
    ids = {i for t in fixed.tris for i in t}
    groups = {}
    for p, tri in rows:
        if all(i in ids for i in faces[p]):
            groups.setdefault(p, []).append(tri)
    if len(groups) != fixed.summary["selected_quads"]:
        raise ValueError("native triangle selection differs from body component")
    flips = 0
    native_tris = []
    for p, ts in groups.items():
        f = faces[p]
        if (len(ts) != 2 or any(len(set(t)) != 3 for t in ts)
                or set(ts[0]) | set(ts[1]) != set(f)):
            raise ValueError("native quad did not tessellate into two covering triangles")
        flips += (set(ts[0]) & set(ts[1])) != {f[0], f[2]}
        native_tris.extend(ts)
    coords = vertices[np.asarray(native_tris)]
    if np.any(np.linalg.norm(np.cross(coords[:,1]-coords[:,0], coords[:,2]-coords[:,0]),axis=1) < 1e-14):
        raise ValueError("native body has degenerate triangles")
    native = copy(fixed)
    native.tris = native_tris
    native.tree = BVHTree.FromPolygons(vertices.tolist(), native_tris, all_triangles=True)
    native.triangle_array = coords
    native.triangle_coords = [tuple(map(tuple, t)) for t in coords]
    native.fallback_count = 0
    return fixed, native, flips


def self_pairs(oracle):
    """Nonadjacent intersections only; adjacent-face overlap is not checked."""
    seen = [set(t) for t in oracle.tris]
    hits = [(i,j) for i,j in oracle.tree.overlap(oracle.tree)
            if i < j and seen[i].isdisjoint(seen[j]) and
            triangles_intersect(oracle.triangle_coords[i], oracle.triangle_coords[j])]
    if not hits:
        return {"pairs": 0, "z_range_m": None}
    p = oracle.triangle_array[np.asarray(hits)]
    return {"pairs": len(hits), "z_range_m": [float(p[:,:,:,2].min()),float(p[:,:,:,2].max())]}


def control():
    faces = [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    v = [(-.1,-.1,-.1),(.1,-.1,-.1),(.1,.1,-.1),(-.1,.1,-.1),
         (-.1,-.1,.1),(.03,.04,.15),(.1,.1,.1),(-.1,.1,.1)]
    m=bpy.data.meshes.new("Synthetic oracle counterexample")
    try:
        m.from_pydata(v, [], faces)
        m.calc_loop_triangles()
        rows=[(t.polygon_index, tuple(t.vertices)) for t in m.loop_triangles]
        fixed,native,flips=native_oracle(np.asarray(v),faces,rows,waist_z=.1,leg_z=-.1)
        p=(-.08,-.075,.105)
        labels=(fixed.point(p)[0],native.point(p)[0])
        if not flips or labels!=("outside","inside") or self_pairs(native)["pairs"]:
            raise ValueError(("diagonal counterexample failed",flips,labels))
        angle = np.deg2rad(181.)
        c,s = np.cos(angle), np.sin(angle)
        crossed = [*v[:4], *((x*c-y*s,x*s+y*c,.1) for x,y,_ in v[:4])]
        m.clear_geometry()
        m.from_pydata(crossed, [], faces)
        m.calc_loop_triangles()
        rows = [(t.polygon_index, tuple(t.vertices)) for t in m.loop_triangles]
        _,native,_=native_oracle(np.asarray(crossed),faces,rows,waist_z=.1,leg_z=-.1)
        if self_pairs(native)["pairs"]<=0:
            raise ValueError("crossed body went unnoticed")
    finally:
        bpy.data.meshes.remove(m)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path)
    p.add_argument("--baseline",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    control()
    if a.reference is None and a.baseline is None:
        print("native diagonal negative controls passed")
        return
    if a.reference is None or a.baseline is None:
        p.error("reference receipt and baseline required")
    ref_sha,base_sha=sha(a.reference),sha(a.baseline)
    if json.loads((a.reference.parent/"report.json").read_text())["reference_sha256"]!=ref_sha:
        p.error("reference receipt mismatch")
    receipt=json.loads((a.baseline.parent/"replay.json").read_text())
    sources={name:HERE.parents[2]/"engine"/name for name in ("scene.py","mesh_ops.py","snapshot_rows.py","export.py")}
    sources["skirt.json"]=HERE.parent/"skirt.json"
    if receipt.get("course")!="skirt" or receipt.get("blender")!=bpy.app.version_string or receipt.get("inputs_sha256")!={k:sha(v) for k,v in sources.items()}:
        p.error("baseline replay receipt mismatch")
    results=[]
    with np.load(a.reference,allow_pickle=False) as data:
        labels=data["pose_labels"].tolist()
        names=data["bone_labels"].tolist()
        parents=data["bone_parents"].tolist()
        faces=[tuple(f) for f in data["faces"]]
        for shape in ("neutral","weight_med"):
            body,rig,waist,_=setup(a,data,shape)
            surfaces=_evaluated_surfaces()
            for i,(label,target) in enumerate(zip(labels,data[f"{shape}_pose_bone_poses"],strict=True)):
                pose(rig,names,parents,data[f"{shape}_rest_bone_poses"],target)
                vertices,rows=native_snapshot(body,faces)
                if np.linalg.norm(vertices-data[f"{shape}_pose_vertices"][i],axis=1).max()>1e-5:
                    raise ValueError("native evaluated posed body differs from frozen vertices")
                fixed,native,flips=native_oracle(vertices,faces,rows,waist_z=waist,leg_z=waist-.2)
                row={"shape":shape,"pose":label,"diagonals_changed":flips,
                     "selected_quads":fixed.summary["selected_quads"]}
                for kind,oracle in (("fixed",fixed),("native",native)):
                    row[kind]={"nonadjacent_self":self_pairs(oracle),"static_skirt":{name:oracle.measure(s) for name,s in surfaces.items()}}
                results.append(row)
                print("ORACLE_RESULT",json.dumps(row,allow_nan=False),flush=True)
    if (ref_sha,base_sha)!=(sha(a.reference),sha(a.baseline)):
        raise ValueError("source changed")
    if a.out:
        a.out.write_text(json.dumps({"blender":bpy.app.version_string,"reference_sha256":ref_sha,"baseline_sha256":base_sha,"cases":results},indent=2,allow_nan=False)+"\n")
    print("ORACLE_COMPLETE",len(results),flush=True)


if __name__=="__main__":
    main()
