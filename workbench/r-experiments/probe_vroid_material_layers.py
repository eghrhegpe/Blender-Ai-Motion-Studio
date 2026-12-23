"""Read-only material/topology audit of a VRoid base, before attempting clothing separation.

Uses Blender's bundled glTF importer (VRM is a GLB container); does not weld,
split, edit or re-export the source. Coincident positions are only a diagnostic
for UV/normal-split seams, not proof of a sewn or closed garment.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np


def inspect_faces(vertices, faces, material_ids, names, *, tolerance=1e-6):
    """Group same-material faces by geometric edge connectivity; compare raw indices."""
    keys = np.rint(np.asarray(vertices) / tolerance).astype(np.int64)
    _, welded = np.unique(keys, axis=0, return_inverse=True)
    groups = defaultdict(list)
    global_edges = defaultdict(set)
    raw_edges = defaultdict(set)
    for fi, face in enumerate(faces):
        mat = int(material_ids[fi])
        groups[mat].append(fi)
        for a, b in zip(face, face[1:] + face[:1]):
            raw_edges[tuple(sorted((a, b)))].add(mat)
            global_edges[tuple(sorted((int(welded[a]), int(welded[b]))))].add(mat)

    result = {}
    for mat, indices in sorted(groups.items()):
        edge_faces = defaultdict(list)
        raw_counts = Counter()
        for fi in indices:
            face = faces[fi]
            for a, b in zip(face, face[1:] + face[:1]):
                raw_counts[tuple(sorted((a, b)))] += 1
                edge_faces[tuple(sorted((int(welded[a]), int(welded[b]))))].append(fi)
        parents = {i: i for i in indices}

        def find(i):
            while parents[i] != i:
                parents[i] = parents[parents[i]]
                i = parents[i]
            return i

        for fs in edge_faces.values():
            for fi in fs[1:]:
                parents[find(fi)] = find(fs[0])
        components = defaultdict(list)
        for fi in indices:
            components[find(fi)].append(fi)
        records = []
        for fs in components.values():
            used = sorted({i for fi in fs for i in faces[fi]})
            v = vertices[used]
            cnt = Counter(tuple(sorted((int(welded[a]), int(welded[b]))))
                          for fi in fs for a, b in zip(faces[fi], faces[fi][1:] + faces[fi][:1]))
            records.append({"faces": len(fs), "vertex_indices": len(used),
                            "positional_boundary_edges": sum(n == 1 for n in cnt.values()),
                            "positional_edges_gt_2": sum(n > 2 for n in cnt.values()),
                            "bbox_min_m": v.min(0).round(5).tolist(),
                            "bbox_max_m": v.max(0).round(5).tolist()})
        result[names[mat]] = {"faces": len(indices),
                              "raw_boundary_edges": sum(n == 1 for n in raw_counts.values()),
                              "coincident_components": sorted(records, key=lambda r: -r["faces"])}
    intersections = lambda ed: { " | ".join(names[i] for i in pair): n
        for pair, n in sorted(Counter(tuple(sorted(m)) for m in ed.values() if len(m)>1).items()) }
    return {"materials": result, "shared_raw_edges": intersections(raw_edges),
            "shared_positional_edges": intersections(global_edges)}


def self_test():
    # Two duplicate-index triangles touch along an edge; positional grouping joins only same material.
    v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], float)
    f = [[0,1,2], [3,4,5]]
    a = inspect_faces(v, f, [0,0], ["skin"])
    assert len(a["materials"]["skin"]["coincident_components"]) == 1
    assert a["materials"]["skin"]["raw_boundary_edges"] == 6
    assert a["materials"]["skin"]["coincident_components"][0]["positional_boundary_edges"] == 4
    b = inspect_faces(v, f, [0,1], ["skin","cloth"])
    assert b["shared_raw_edges"] == {}
    assert b["shared_positional_edges"] == {"skin | cloth": 1}
    assert all(len(row["coincident_components"]) == 1 for row in b["materials"].values())
    print("material layer synthetic controls PASS")


def skin_texture_samples(body, vertices, names):
    """Sample the skin texture at existing face UV centroids by leg height.

    This is not a segmentation algorithm or rendered color measurement.
    """
    skin_slots = [i for i, name in enumerate(names) if name.endswith("_SKIN")]
    if len(skin_slots) != 1 or body.data.uv_layers.active is None:
        return None
    slot = skin_slots[0]
    mat = body.data.materials[slot]
    images = [node.image for node in mat.node_tree.nodes
              if node.type == "TEX_IMAGE" and node.image] if mat.node_tree else []
    if len(images) != 1:
        return None
    image = images[0]
    w, h = image.size
    if not w or not h:
        return None
    pixels = np.empty(w*h*4, np.float32)
    image.pixels.foreach_get(pixels)
    pixels = pixels.reshape(h,w,4)
    uv = body.data.uv_layers.active.data
    samples = []
    for face in body.data.polygons:
        if face.material_index != slot:
            continue
        z = float(vertices[list(face.vertices),2].mean())
        u, v = np.mean([tuple(uv[i].uv) for i in face.loop_indices], axis=0)
        if not (0 <= u <= 1 and 0 <= v <= 1):
            continue
        samples.append((z, pixels[min(h-1,int(v*h)), min(w-1,int(u*w))]))
    bands = []
    for lo,hi in [(0.10,.25),(.25,.40),(.40,.55),(.55,.65),(.65,.72),(.72,.85)]:
        rows = np.asarray([rgba for z,rgba in samples if lo <= z < hi])
        bands.append({"z_range_m": [lo,hi], "face_centroids": len(rows),
                      "median_image_rgba": np.round(np.median(rows,0).astype(float),3).tolist() if len(rows) else None,
                      "all_rgb_lt_0_25": int(np.sum(rows[:,:3].max(1)<.25)) if len(rows) else 0,
                      "alpha_gt_0_95": int(np.sum(rows[:,3]>.95)) if len(rows) else 0})
    return {"image": image.name, "size": [w,h], "bands": bands}


def run(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with TemporaryDirectory(prefix="vroid-layer-") as d:
        # Built-in importer dispatches by .glb extension. Preserve source bytes.
        glb = Path(d) / "input.glb"
        shutil.copyfile(path, glb)
        bpy.ops.import_scene.gltf(filepath=str(glb))
    body = bpy.data.objects.get("Body")
    if body is None or body.type != "MESH":
        raise ValueError("expected VRoid Body mesh")
    v = np.array([tuple(body.matrix_world @ p.co) for p in body.data.vertices])
    faces = [list(p.vertices) for p in body.data.polygons]
    mids = [p.material_index for p in body.data.polygons]
    names = [m.name if m else f"slot-{i}" for i,m in enumerate(body.data.materials)]
    report = inspect_faces(v, faces, mids, names)
    # At each world Z plane count crossing skin triangles. A zero means the mesh
    # has no skin surface at that height, not merely a hidden/rendered skin.
    skin = [f for f,m in zip(faces,mids) if names[m].endswith("_SKIN")]
    if not skin:
        raise ValueError("no expected VRoid skin material")
    zs = np.array([v[f,2] for f in skin])
    planes = np.arange(.025, 1.601, .025)
    counts = [int(np.sum((zs.min(1) < z) & (zs.max(1) > z))) for z in planes]
    report.update({"source_sha256": digest, "blender": bpy.app.version_string,
                   "mesh": body.name, "vertex_count": len(v), "face_count": len(faces),
                   "positional_grid_m": 1e-6,
                   "skin_texture_face_centroids": skin_texture_samples(body, v, names),
                   "skin_crossing_triangles_by_z_m": {f"{z:.3f}": n for z,n in zip(planes,counts)},
                   "scope": "read-only base-pose topology, not collision or clothing segmentation"})
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vrm", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if args.self_test:
        self_test()
    else:
        if args.vrm is None or args.out is None:
            p.error("--vrm and --out are required")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(run(args.vrm), indent=2) + "\n")
