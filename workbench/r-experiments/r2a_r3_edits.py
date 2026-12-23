# -*- coding: utf-8 -*-
"""R3 creative edits on the unified R2a+V02 character:
1) add one new left-side hair lock as real geometry (Hair_Strand_L, Head-weighted);
2) turn the existing knee-high sock texture into over-knee socks by extending the
   V01 texture-mask approach to the thigh band (no mesh change; packed image).

Run:
  blender -b build/round5/jk-girl-unified.blend --python-exit-code 1 \
    -P workbench/r-experiments/r2a_r3_edits.py -- \
    --out build/round5/jk-girl-unified.blend --report build/round5/r2a-r3-edits.json
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v01_sock_texture import face_mask, image_pixels


def add_hair_lock(arm, hair_obj, mat):
    # 7-station tapered elliptic tube on the character's left temple (+X, front -Y)
    centres = [
        (0.098, -0.058, 1.578, 0.013, 0.006),
        (0.116, -0.086, 1.552, 0.014, 0.006),
        (0.130, -0.101, 1.490, 0.013, 0.0055),
        (0.129, -0.106, 1.415, 0.012, 0.005),
        (0.122, -0.097, 1.340, 0.010, 0.0045),
        (0.130, -0.086, 1.275, 0.007, 0.003),
        (0.147, -0.078, 1.228, 0.0025, 0.0012),
    ]
    rings = 6
    verts = []; faces = []
    for i, (x, y, z, rx, ry) in enumerate(centres):
        for j in range(rings):
            a = 2 * math.pi * j / rings
            # flatten in Y (card-like thickness), widen in X
            verts.append((x + rx * math.cos(a), y + ry * math.sin(a), z))
    for i in range(len(centres) - 1):
        for j in range(rings):
            a = i * rings + j; b = i * rings + (j + 1) % rings
            c = (i + 1) * rings + (j + 1) % rings; d = (i + 1) * rings + j
            faces.append((a, b, c, d))
    # caps
    faces.append(tuple(reversed(range(0, rings))))
    faces.append(tuple(range((len(centres) - 1) * rings, len(centres) * rings)))
    me = bpy.data.meshes.new("Hair_Strand_L")
    me.from_pydata(verts, [], faces); me.update()
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            ring = vi // rings; j = vi % rings
            uv.data[li].uv = (j / rings, ring / (len(centres) - 1))
        poly.use_smooth = True
    ob = bpy.data.objects.new("Hair_Strand_L", me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mat)
    vg = ob.vertex_groups.new(name="J_Bip_C_Head")
    vg.add(list(range(len(verts))), 1.0, "REPLACE")
    ob.parent = arm; ob.parent_type = "OBJECT"; ob.matrix_parent_inverse = arm.matrix_world.inverted()
    mod = ob.modifiers.new("Armature", "ARMATURE"); mod.object = arm
    ob["provenance"] = "R3 procedural local hair lock (7 stations x 6 ring, Head-weighted)"
    return ob, {"verts": len(verts), "faces": len(faces), "parent": arm.name,
                "vertex_group": "J_Bip_C_Head", "bbox_world": [
                    [min(v[i] for v in verts) for i in range(3)],
                    [max(v[i] for v in verts) for i in range(3)]]}


def extend_socks(arm, body):
    t0 = time.perf_counter()
    idx = next(i for i, m in enumerate(body.data.materials) if m and m.name.endswith("_SKIN"))
    mat = body.data.materials[idx].copy(); mat.name = "R3 Skin (over-knee sock)"
    body.data.materials[idx] = mat
    nodes = mat.node_tree.nodes
    base = next(n for n in nodes if n.type == "TEX_IMAGE" and n.image and n.name == "Mtoon1BaseColorTexture.Image")
    orig_im = base.image
    px = image_pixels(orig_im); h, w, _ = px.shape
    # copy image so the original stays intact in the file
    im = orig_im.copy(); im.name = "F00_001_01_Body_00_overknee"
    uv = body.data.uv_layers.active.data
    world_z = [ (body.matrix_world @ v.co).z for v in body.data.vertices ]
    target = []; protected = []
    Z_LO, Z_HI = 0.435, 0.665
    for p in body.data.polygons:
        if p.material_index != idx:
            continue
        zs = [world_z[i] for i in p.vertices]
        if min(zs) >= Z_LO and max(zs) <= Z_HI:
            target.append(p)
        else:
            protected.append(p)
    mask_t = face_mask(uv, target, w, h)
    mask_o = face_mask(uv, protected, w, h)
    permitted = mask_t & ~mask_o
    # reference dark sock colour from original texels at calf height (z<0.35)
    lower = [p for p in body.data.polygons if p.material_index == idx and max(world_z[i] for i in p.vertices) < 0.35]
    mask_l = face_mask(uv, lower, w, h)
    dark = (px[:, :, :3].max(2) < 0.22) & (px[:, :, 3] > 0.95) & mask_l
    sock_rgb = np.median(px[dark][:, :3], axis=0).astype(np.float32) if dark.any() else np.array([0.035, 0.038, 0.055], np.float32)
    # preserve a little of the original shading luminance so folds still read
    lum = px[:, :, :3].max(2)
    out = px.copy()
    # multiply original luminance relative to its band median; clamp to 0.75..1.15
    med = float(np.median(lum[permitted])) if permitted.any() else 0.5
    scale = np.clip(lum[permitted] / max(med, 1e-4), 0.75, 1.15)[:, None]
    out[permitted, :3] = np.clip(sock_rgb[None, :] * scale, 0, 1)
    out[permitted, 3] = px[permitted, 3]
    assert np.array_equal(out[~permitted], px[~permitted])
    im.pixels.foreach_set(out.ravel()); im.update(); im.pack()
    # swap image on every node that referenced the original base image (BaseColor + ShadeMultiply)
    swapped = []
    for n in nodes:
        if n.type == "TEX_IMAGE" and n.image == orig_im:
            n.image = im; swapped.append(n.name)
    body["OverKneeSocks"] = True
    body.update_tag(); bpy.context.view_layer.update()
    return {
        "material": mat.name, "image": im.name, "image_size": [w, h],
        "z_band_m": [Z_LO, Z_HI], "target_faces": len(target), "protected_faces": len(protected),
        "masked_texels": int(permitted.sum()), "shared_uv_texels_protected": int((mask_t & mask_o).sum()),
        "changed_texels": int(np.count_nonzero(np.any(out != px, axis=2))),
        "sock_rgb_reference": [round(float(x), 4) for x in sock_rgb],
        "nodes_swapped": swapped, "alpha_unchanged": True, "outside_mask_unchanged": True,
        "seconds": round(time.perf_counter() - t0, 3),
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="build/round5/jk-girl-unified.blend")
    ap.add_argument("--report", default="build/round5/r2a-r3-edits.json")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    body = bpy.data.objects["Body"]; hair = bpy.data.objects["Hair"]
    # material for the lock: copy the first hair material and give it a flat brown base colour
    hm = hair.material_slots[0].material
    newmat = hm.copy(); newmat.name = "R3 Hair Strand Brown"
    for n in newmat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            n.inputs["Base Color"].default_value = (0.23, 0.115, 0.075, 1.0)
            n.inputs["Roughness"].default_value = 0.55
    # MToon node group ignores Principled; make a plain Principled material instead
    newmat = bpy.data.materials.new("R3 Hair Strand Brown"); newmat.use_nodes = True
    bs = newmat.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (0.23, 0.115, 0.075, 1.0)
    bs.inputs["Roughness"].default_value = 0.55
    hair_ob, hair_info = add_hair_lock(arm, hair, newmat)
    sock_info = extend_socks(arm, body)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out))
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.out))
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    report = {
        "schema": "r2a-r3-edits/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "blender": bpy.app.version_string,
        "hair_strand": hair_info, "over_knee_socks": sock_info,
        "reopen_meshes": sorted(o.name for o in bpy.data.objects if o.type == "MESH" and not o.hide_render),
        "reopen_action": rig.animation_data.action.name if rig.animation_data and rig.animation_data.action else None,
        "bytes": os.path.getsize(os.path.abspath(a.out)),
        "total_s": round(time.perf_counter() - t0, 3),
    }
    with open(a.report, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print("R3_EDITS_OK", a.out, report["reopen_meshes"], report["bytes"], report["total_s"])


if __name__ == "__main__":
    main()