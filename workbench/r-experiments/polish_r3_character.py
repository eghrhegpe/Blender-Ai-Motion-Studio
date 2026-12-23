# -*- coding: utf-8 -*-
"""R6 visual polish on top of build/round5/jk-girl-unified.blend (baseline kept).

Three independent local improvements:
* Hair_Strand_L: replace the single brown tube with 3 tapered flattened locks
  using the original black MToon hair material + its UV texture region.
* Boot_Design: keep V02 boot shells as uppers, add layered outsole/welt/heel,
  toe cap, cuff band, two straps + brass buckles and front laces; same weights
  copied from nearest base boot vertex.
* Over-knee socks: rebuild clean texture from the original packed 2048px image
  over the full leg UV footprint (2x supersampled mask + 4px dilation) to
  remove unpainted texel cracks / old sock hem line.

Run:
  blender -b build/round5/jk-girl-unified.blend --python-exit-code 1 \
    -P workbench/r-experiments/polish_r3_character.py -- \
    --out build/round6/jk-girl-polished.blend --report build/round6/r2a-polish.json
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import convex_hull_2d
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v01_sock_texture import face_mask, image_pixels


# --------------------------- socks ---------------------------------------
def clean_socks(body):
    t0 = time.perf_counter()
    mat = body.material_slots[0].material
    orig = bpy.data.images["F00_001_01_Body_00"]
    px = image_pixels(orig); h, w, _ = px.shape
    uv = body.data.uv_layers.active.data
    wz = [(body.matrix_world @ v.co) for v in body.data.vertices]
    target = []; other = []
    for p in body.data.polygons:
        if p.material_index != 0:
            continue
        pts = [wz[i] for i in p.vertices]
        if max(q.z for q in pts) < 0.705 and max(abs(q.x) for q in pts) < 0.20:
            target.append(p)
        else:
            other.append(p)
    S = 2
    m_t2 = face_mask(uv, target, w * S, h * S)
    mask_t = m_t2.reshape(h, S, w, S).any((1, 3))
    mask_o = face_mask(uv, other, w, h)

    def dilate(m, it):
        out = m.copy()
        for _ in range(it):
            p = np.pad(out, 1, mode="constant")
            out = (p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:] |
                   p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:])
        return out

    permitted = dilate(mask_t, 4) & ~mask_o & (px[:, :, 3] > 0.5)
    sock_rgb = np.array([0.115, 0.105, 0.135], dtype=np.float32)
    out = px.copy()
    outline = dilate(permitted, 2) & ~permitted & ~mask_o & (px[:, :, 3] > 0.5)
    out[permitted, :3] = sock_rgb
    # anti-alias only the outer 2px rim toward original pixel colour
    if outline.any():
        out[outline, :3] = 0.55 * out[outline, :3] + 0.45 * sock_rgb[None, :]
    out[:, :, 3] = px[:, :, 3]
    assert np.array_equal(out[~permitted & ~outline], px[~permitted & ~outline])
    im = bpy.data.images.new("F00_001_01_Body_00_overknee_clean", width=w, height=h, alpha=True, float_buffer=False)
    im.colorspace_settings.name = orig.colorspace_settings.name
    im.alpha_mode = orig.alpha_mode
    im.pixels.foreach_set(out.ravel()); im.update(); im.pack()
    # replace on both nodes that sample the body colour texture
    replaced = []
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image and n.image.name.startswith("F00_001_01_Body_00_overknee"):
            n.image = im; replaced.append(n.name)
    # R6 root-cause fix #3: the VRM MToon material carries Matcap_Rim with factor 1;
    # on the dark sock its sphere-map glints show up as white speckles on the irregular
    # knee / shin normals (proved by P0..P4 diagnostic renders). Disable it for Body.
    matcap_disabled = False
    out_grp = next((n for n in mat.node_tree.nodes if n.type == "GROUP" and any(i.name == "MatCap Texture" for i in n.inputs)), None)
    if out_grp is not None:
        for l in list(mat.node_tree.links):
            if l.to_node == out_grp and l.to_socket.name == "MatCap Texture":
                mat.node_tree.links.remove(l); matcap_disabled = True
        out_grp.inputs["MatCap Factor"].default_value = (0.0, 0.0, 0.0, 1.0)
        matcap_disabled = True
    mat.name = "R6 Skin (clean over-knee sock)"
    body.material_slots[0].material = mat
    body.update_tag(); bpy.context.view_layer.update()
    return {"image": im.name, "image_size": [w, h], "target_faces": len(target), "other_faces": len(other),
            "mask_texels": int(mask_t.sum()), "painted_texels": int(permitted.sum()),
            "outline_texels": int(outline.sum()), "shared_uv_texels_protected": int((mask_t & mask_o).sum()),
            "nodes_replaced": replaced, "sock_rgb": [float(x) for x in sock_rgb],
            "alpha_unchanged": True, "outside_mask_unchanged": True, "matcap_factor_zeroed": matcap_disabled, "seconds": round(time.perf_counter() - t0, 3)}


# --------------------------- hair ----------------------------------------
def rebuild_hair(hair, arm):
    old = bpy.data.objects.get("Hair_Strand_L")
    if old:
        bpy.data.objects.remove(old, do_unlink=True)
    # pick a dark left-side hair polygon as UV source for the actual hair material
    me = hair.data; uv = me.uv_layers.active.data
    best = None
    for p in me.polygons:
        pts = [hair.matrix_world @ me.vertices[i].co for i in p.vertices]
        c = sum(pts, Vector()) / len(pts)
        if 1.27 < c.z < 1.50 and c.x > 0.045:
            area = p.area
            if best is None or area > best[0]:
                best = (area, p, pts)
    if best is None:
        raise RuntimeError("no left hair polygon for UV sample")
    _, p, pts = best
    uvs = [tuple(uv[li].uv) for li in p.loop_indices]
    umin = min(u for u, v in uvs); umax = max(u for u, v in uvs)
    vmin = min(v for u, v in uvs); vmax = max(v for u, v in uvs)
    if umax - umin < 0.01 or vmax - vmin < 0.01:
        # fall back to a tiny known hair region around centroid
        u0 = sum(u for u, v in uvs) / len(uvs); v0 = sum(v for u, v in uvs) / len(uvs)
        umin, umax, vmin, vmax = u0 - .05, u0 + .05, v0 - .10, v0 + .10
    locks = [
        # main long lock: curls outward from temple then falls along cheek
        [(0.092, -0.030, 1.584, 0.012, 0.005), (0.105, -0.055, 1.572, 0.015, 0.0055),
         (0.118, -0.080, 1.535, 0.016, 0.0055), (0.128, -0.092, 1.475, 0.0145, 0.005),
         (0.124, -0.091, 1.410, 0.013, 0.0045), (0.118, -0.083, 1.345, 0.0105, 0.004),
         (0.123, -0.076, 1.285, 0.0065, 0.003), (0.135, -0.071, 1.240, 0.0012, 0.001)],
        # medium side lock tucked closer to the cheek
        [(0.108, -0.018, 1.568, 0.009, 0.004), (0.119, -0.043, 1.548, 0.011, 0.004),
         (0.125, -0.067, 1.505, 0.011, 0.0038), (0.126, -0.076, 1.455, 0.0095, 0.0035),
         (0.121, -0.072, 1.405, 0.008, 0.003), (0.119, -0.066, 1.358, 0.005, 0.002),
         (0.124, -0.062, 1.322, 0.0012, 0.0008)],
        # thin flyaway
        [(0.084, -0.060, 1.562, 0.006, 0.0026), (0.102, -0.089, 1.535, 0.0075, 0.0028),
         (0.124, -0.106, 1.485, 0.007, 0.0025), (0.137, -0.104, 1.435, 0.005, 0.002),
         (0.140, -0.097, 1.385, 0.0012, 0.0008)],
    ]
    rings = 8
    verts = []; faces = []; uvs_out = []
    for lock in locks:
        base = len(verts)
        for i, (x, y, z, rw, rt) in enumerate(lock):
            for j in range(rings):
                a = 2 * math.pi * j / rings
                verts.append((x + rw * math.cos(a), y + rt * math.sin(a), z))
                u = umin + (umax - umin) * (0.5 + 0.45 * math.cos(a))
                v = vmin + (vmax - vmin) * (i / (len(lock) - 1))
                uvs_out.append((u, v))
        for i in range(len(lock) - 1):
            for j in range(rings):
                a = base + i * rings + j; b = base + i * rings + (j + 1) % rings
                c = base + (i + 1) * rings + (j + 1) % rings; d = base + (i + 1) * rings + j
                faces.append((a, b, c, d))
        faces.append(tuple(reversed(range(base, base + rings))))
        faces.append(tuple(range(base + (len(lock) - 1) * rings, base + len(lock) * rings)))
    nm = bpy.data.meshes.new("Hair_Strand_L"); nm.from_pydata(verts, [], faces); nm.update()
    uv_layer = nm.uv_layers.new(name="UVMap")
    for poly in nm.polygons:
        for li in poly.loop_indices:
            vi = nm.loops[li].vertex_index
            uv_layer.data[li].uv = uvs_out[vi]
        poly.use_smooth = True
    nm.materials.append(hair.material_slots[0].material)
    ob = bpy.data.objects.new("Hair_Strand_L", nm); bpy.context.scene.collection.objects.link(ob)
    vg = ob.vertex_groups.new(name="J_Bip_C_Head"); vg.add(list(range(len(verts))), 1.0, "REPLACE")
    ob.parent = arm; ob.parent_type = "OBJECT"; ob.matrix_parent_inverse = arm.matrix_world.inverted()
    mod = ob.modifiers.new("Armature", "ARMATURE"); mod.object = arm
    ob["provenance"] = "R6 3-lock flattened hair cards with original MToon hair material/UV"
    return ob, {"locks": 3, "verts": len(verts), "faces": len(faces),
                "uv_patch": [round(umin, 4), round(umax, 4), round(vmin, 4), round(vmax, 4)],
                "material": hair.material_slots[0].material.name,
                "bbox_world": [[round(min(v[i] for v in verts), 4) for i in range(3)],
                               [round(max(v[i] for v in verts), 4) for i in range(3)]]}


# --------------------------- boots ---------------------------------------
def make_mat(name, color, rough, metal=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    m.diffuse_color = (*color, 1.0)
    return m


def ring_hull(pts_xy, z, band, expand, min_n=6):
    sel = [(p[0], p[1]) for p in pts_xy if abs(p[2] - z) < band]
    if len(sel) < 3:
        raise RuntimeError(f"not enough verts for hull at z={z}")
    hull = convex_hull_2d([Vector(q) for q in sel])
    h = np.array([[sel[i][0], sel[i][1]] for i in hull], dtype=float)
    c = h.mean(0)
    # outward from centroid + fixed margin
    v = h - c
    n = np.linalg.norm(v, axis=1, keepdims=True)
    v = v / np.maximum(n, 1e-8)
    return h + v * expand


def add_band(verts, faces, mats, mat_idx, ring_a, za, ring_b, zb, cap_bottom=True, cap_top=True):
    n = len(ring_a); base = len(verts)
    for q in ring_a:
        verts.append((float(q[0]), float(q[1]), float(za)))
    for q in ring_b:
        verts.append((float(q[0]), float(q[1]), float(zb)))
    for i in range(n):
        j = (i + 1) % n
        faces.append((base + i, base + j, base + n + j, base + n + i)); mats.append(mat_idx)
    if cap_bottom:
        faces.append(tuple(reversed(range(base, base + n)))); mats.append(mat_idx)
    if cap_top:
        faces.append(tuple(range(base + n, base + 2 * n))); mats.append(mat_idx)


def add_cylinder_x(verts, faces, mats, mat_idx, x0, x1, y, z, r, seg=8):
    base = len(verts)
    for x in (x0, x1):
        for i in range(seg):
            a = 2 * math.pi * i / seg
            verts.append((x, y + r * math.sin(a), z + r * math.cos(a)))
    for i in range(seg):
        j = (i + 1) % seg
        faces.append((base + i, base + j, base + seg + j, base + seg + i)); mats.append(mat_idx)
    faces.append(tuple(reversed(range(base, base + seg)))); mats.append(mat_idx)
    faces.append(tuple(range(base + seg, base + 2 * seg))); mats.append(mat_idx)


def add_box(verts, faces, mats, mat_idx, cx, cy, cz, sx, sy, sz):
    base = len(verts)
    for dx in (-1, 1):
        for dy in (-1, 1):
            for dz in (-1, 1):
                verts.append((cx + dx * sx / 2, cy + dy * sy / 2, cz + dz * sz / 2))
    q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    for f in q:
        faces.append(tuple(base + k for k in f)); mats.append(mat_idx)


def build_boot_details(boot, arm, leather_dark, trim, metal, lace, boot_name):
    dg = bpy.context.evaluated_depsgraph_get()
    eo = boot.evaluated_get(dg); me = eo.to_mesh()
    wpts = [np.array(tuple(eo.matrix_world @ v.co)) for v in me.vertices]
    # base faces for toe cap
    base_faces = [tuple(p.vertices) for p in me.polygons]
    eo.to_mesh_clear()
    side = 1 if wpts[0][0] > 0 else -1
    verts = []; faces = []; mats = []; mat_list = [leather_dark, trim, metal, lace]
    # sole footprint polygon via hull of all verts under z .07
    hull_all = ring_hull([tuple(p) for p in wpts], 0.028, 0.12, 0.003)
    # slightly expand footprint around bbox centre to read as chunky sole
    cxy = hull_all.mean(0)
    hull_sole = cxy + (hull_all - cxy) * 1.05
    add_band(verts, faces, mats, 0, hull_sole, 0.002, hull_sole, 0.017, True, True)  # outsole
    hull_welt = cxy + (hull_sole - cxy) * 1.04
    add_band(verts, faces, mats, 1, hull_welt, 0.017, hull_welt, 0.026, False, True)  # welt
    # heel block: rear part of sole (heel is +Y for character facing -Y)
    rear = np.array([q for q in hull_all if q[1] > (min(p[1] for p in hull_all) + np.ptp([p[1] for p in hull_all]) * .48)])
    if len(rear) >= 3:
        rh = convex_hull_2d([Vector(q) for q in rear])
        rh = np.array([rear[i] for i in rh]); rc = rh.mean(0); rh = rc + (rh - rc) * 1.06
        add_band(verts, faces, mats, 1, rh, 0.000, rh, 0.018, True, True)
    # shaft bands: cuff + two straps
    def slice_pts(z0, z1):
        return [tuple(p) for p in wpts if z0 <= p[2] <= z1]
    for mat_i, zc, hh, exp in ((1, 0.196, 0.030, 0.0035), (0, 0.094, 0.014, 0.0030), (0, 0.146, 0.014, 0.0030)):
        sel = slice_pts(zc - 0.018, zc + 0.018)
        if len(sel) < 6:
            continue
        hp = ring_hull([tuple(p) for p in sel], zc, 0.04, exp)
        add_band(verts, faces, mats, mat_i, hp, zc - hh / 2, hp, zc + hh / 2, False, False)
    # buckles on outer side of both straps
    outer_x = max(p[0] for p in wpts) if side > 0 else min(p[0] for p in wpts)
    outer_x += side * 0.003
    mid_y = float(np.median([p[1] for p in wpts if p[2] > 0.08]))
    for zc in (0.094, 0.146):
        add_box(verts, faces, mats, 2, outer_x, mid_y, zc, 0.005, 0.012, 0.016)
    # toe cap: duplicate front boot faces, offset outward a little
    front_sel = []
    for f in base_faces:
        pts = [wpts[i] for i in f]
        if max(p[1] for p in pts) < float(np.percentile([p[1] for p in wpts], 16)):
            front_sel.append(f)
    if front_sel:
        vs = sorted({i for f in front_sel for i in f})
        idxmap = {old: len(verts) + k for k, old in enumerate(vs)}
        cfront = np.mean([wpts[i] for i in vs], axis=0)
        for old in vs:
            p = wpts[old]
            q = cfront + (p - cfront) * 1.035
            verts.append((float(q[0]), float(q[1]), float(q[2])))
        for f in front_sel:
            faces.append(tuple(idxmap[i] for i in f)); mats.append(0)
    # laces on front centre
    for zc in (0.118, 0.142, 0.166):
        sel = [p for p in wpts if abs(p[2] - zc) < 0.012]
        if not sel:
            continue
        ymin = min(p[1] for p in sel); xmin = min(p[0] for p in sel); xmax = max(p[0] for p in sel)
        xc = (xmin + xmax) / 2; half = min(0.022, (xmax - xmin) * 0.30)
        add_cylinder_x(verts, faces, mats, 3, xc - half, xc + half, ymin - 0.0025, zc, 0.0018, 6)
    nm = bpy.data.meshes.new(f"{boot_name}_Trim"); nm.from_pydata(verts, [], faces); nm.update()
    # simple planar UV so the mesh is export-friendly
    uv = nm.uv_layers.new(name="UVMap")
    for poly in nm.polygons:
        for li in poly.loop_indices:
            co = nm.vertices[nm.loops[li].vertex_index].co
            uv.data[li].uv = (co.x * 3.0 + 0.5, co.z * 3.0)
        poly.use_smooth = False
    for m in mat_list:
        nm.materials.append(m)
    for poly, mi in zip(nm.polygons, mats):
        poly.material_index = mi
    ob = bpy.data.objects.new(f"{boot_name}_Trim", nm); bpy.context.scene.collection.objects.link(ob)
    # copy weights from nearest base boot vertex
    kd = KDTree(len(wpts))
    for i, p in enumerate(wpts):
        kd.insert(Vector(p), i)
    kd.balance()
    names = [g.name for g in boot.vertex_groups]
    bweights = [{names[g.group]: g.weight for g in v.groups if g.weight > 0} for v in boot.data.vertices]
    vgs = {}
    for vi, p in enumerate(verts):
        _, idx, _ = kd.find(Vector(p))
        for k, wgt in bweights[idx].items():
            g = vgs.get(k) or ob.vertex_groups.new(name=k); vgs[k] = g
            g.add([vi], wgt, "REPLACE")
    ob.parent = arm; ob.parent_type = "OBJECT"; ob.matrix_parent_inverse = arm.matrix_world.inverted()
    mod = ob.modifiers.new("Armature", "ARMATURE"); mod.object = arm
    return ob, {"verts": len(verts), "faces": len(faces),
                "bbox_world": [[round(min(v[i] for v in verts), 4) for i in range(3)],
                               [round(max(v[i] for v in verts), 4) for i in range(3)]]}


def improve_boots(arm):
    leather = make_mat("R6 Boot Leather", (0.028, 0.018, 0.016), 0.36)
    sole = make_mat("R6 Boot Sole Rubber", (0.010, 0.010, 0.012), 0.78)
    trim = make_mat("R6 Boot Trim", (0.045, 0.030, 0.026), 0.48)
    metal = make_mat("R6 Boot Brass Buckle", (0.46, 0.31, 0.10), 0.32, 1.0)
    lace = make_mat("R6 Boot Laces", (0.55, 0.50, 0.43), 0.7)
    info = {}
    for name in ("Boot_L", "Boot_R"):
        b = bpy.data.objects[name]
        # recolour V02 materials in place (no topo change)
        for slot in b.material_slots:
            if slot.material and "Leather" in slot.material.name:
                bs = slot.material.node_tree.nodes.get("Principled BSDF")
                bs.inputs["Base Color"].default_value = (0.028, 0.018, 0.016, 1); bs.inputs["Roughness"].default_value = 0.36
            elif slot.material and "Sole" in slot.material.name:
                bs = slot.material.node_tree.nodes.get("Principled BSDF")
                bs.inputs["Base Color"].default_value = (0.010, 0.010, 0.012, 1); bs.inputs["Roughness"].default_value = 0.78
            elif slot.material and "Cuff" in slot.material.name:
                bs = slot.material.node_tree.nodes.get("Principled BSDF")
                bs.inputs["Base Color"].default_value = (0.045, 0.030, 0.026, 1); bs.inputs["Roughness"].default_value = 0.48
        ob, st = build_boot_details(b, arm, leather, trim, metal, lace, name)
        info[name] = st
    return info


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="build/round6/jk-girl-polished.blend")
    ap.add_argument("--report", default="build/round6/r2a-polish.json")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    # measure in rest pose
    saved = arm.animation_data.action if arm.animation_data else None
    arm.animation_data_clear()
    for p in arm.pose.bones:
        p.rotation_mode = "QUATERNION"; p.rotation_quaternion = (1, 0, 0, 0); p.location = (0, 0, 0)
    bpy.context.view_layer.update()
    body = bpy.data.objects["Body"]; hair = bpy.data.objects["Hair"]
    sock = clean_socks(body)
    hob, hair_info = rebuild_hair(hair, arm)
    boots = improve_boots(arm)
    # restore walk action
    if saved:
        arm.animation_data_create().action = saved
    bpy.context.scene.frame_set(1); bpy.context.view_layer.update()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out))
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.out))
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    report = {
        "schema": "r2a-polish/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "baseline": "build/round5/jk-girl-unified.blend", "blender": bpy.app.version_string,
        "socks": sock, "hair": hair_info, "boots": boots,
        "reopen_meshes": sorted(o.name for o in bpy.data.objects if o.type == "MESH" and not o.hide_render),
        "reopen_action": rig.animation_data.action.name if rig.animation_data and rig.animation_data.action else None,
        "bytes": os.path.getsize(os.path.abspath(a.out)),
        "total_s": round(time.perf_counter() - t0, 3),
    }
    with open(a.report, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print("POLISH_OK", a.out, report["reopen_meshes"], report["bytes"], report["total_s"])


if __name__ == "__main__":
    main()