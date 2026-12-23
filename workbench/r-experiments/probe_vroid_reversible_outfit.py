"""Native, reversible split of an audited VRoid Body into skirt and two shoes.

Input: existing R2a .blend or original audited .vrm/.glb. Never overwrites it.
Preserves source face/corner/point identities, UVs, weights, normals and native
Armature modifiers. Does not weld, synthesize skin or split a texture-only sock.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v01_sock_texture import image_pixels, install_tint, verify_tint

IDS = {"POINT": "v01_source_vertex", "FACE": "v01_source_face", "CORNER": "v01_source_loop"}
POSES = {
    "rest": {},
    "hip": {"J_Bip_L_UpperLeg": 25},
    "knee": {"J_Bip_L_LowerLeg": -45},
    "combo": {"J_Bip_L_UpperLeg": 25, "J_Bip_L_LowerLeg": -45, "J_Bip_L_Foot": 15},
    "skirt": {"J_Sec_L_SkirtFront": 15, "J_Sec_R_SkirtSide": -12},
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_source(path):
    if path.suffix.lower() == ".blend":
        bpy.ops.wm.open_mainfile(filepath=str(path))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        with TemporaryDirectory(prefix="v01-source-") as tmp:
            glb = Path(tmp) / "source.glb"
            shutil.copyfile(path, glb)
            bpy.ops.import_scene.gltf(filepath=str(glb))
    body = bpy.data.objects.get("Body")
    if body is None or body.type != "MESH" or body.data.shape_keys:
        raise ValueError("expected audited Body mesh without shape keys")
    mods = list(body.modifiers)
    if len(mods) != 1 or mods[0].type != "ARMATURE" or mods[0].object is None:
        raise ValueError("expected one native Armature modifier; other stacks unverified")
    return body, mods[0].object


def weights(obj):
    return [{obj.vertex_groups[g.group].name: g.weight for g in v.groups}
            for v in obj.data.vertices]


def indices(mesh, domain):
    return np.array([d.value for d in mesh.attributes[IDS[domain]].data], dtype=np.int64)


def add_ids(mesh):
    for domain, name in IDS.items():
        if name in mesh.attributes:
            raise ValueError(f"reserved provenance attribute {name}")
        attr = mesh.attributes.new(name, "INT", domain)
        attr.data.foreach_set("value", np.arange(len(attr.data), dtype=np.int32))


def evaluated(obj):
    eo = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = eo.to_mesh()
    try:
        return np.array([tuple(eo.matrix_world @ v.co) for v in mesh.vertices]), np.array(
            [tuple(n.vector) for n in mesh.corner_normals])
    finally:
        eo.to_mesh_clear()


def set_pose(rig, pose, rest):
    for name, basis in rest.items():
        rig.pose.bones[name].matrix_basis = basis
    for name, deg in pose.items():
        if name not in rig.pose.bones:
            raise ValueError(f"required source bone missing: {name}")
        b = rig.pose.bones[name]
        b.rotation_mode = "QUATERNION"
        b.rotation_quaternion = Quaternion((1, 0, 0), np.deg2rad(deg))
    bpy.context.view_layer.update()


def split_selected(body, face_ids, name):
    mesh = body.data
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    bpy.context.view_layer.objects.active = body
    body.select_set(True)
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    for v in mesh.vertices:
        v.select = False
    for e in mesh.edges:
        e.select = False
    for face, src in zip(mesh.polygons, indices(mesh, "FACE")):
        face.select = int(src) in face_ids
    before = set(bpy.data.objects)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.separate(type="SELECTED")
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    new = set(bpy.data.objects) - before
    if len(new) != 1:
        raise RuntimeError(f"expected one separated object, got {len(new)}")
    part = new.pop()
    part.name = name
    if set(indices(part.data, "FACE")) != face_ids:
        raise RuntimeError(f"{name}: separated unexpected source faces")
    return part


def face_partition(source):
    # Audited material slots + physical side, never infer socks from Bottoms.
    groups = {name: set() for name in ("Skirt", "Shoe.negX", "Shoe.posX")}
    for face in source.data.polygons:
        name = source.data.materials[face.material_index].name
        if "_Bottoms_" in name:
            groups["Skirt"].add(face.index)
        elif "_Shoes_" in name:
            xs = [(source.matrix_world @ source.data.vertices[v].co).x for v in face.vertices]
            if min(xs) > 0:
                groups["Shoe.posX"].add(face.index)
            elif max(xs) < 0:
                groups["Shoe.negX"].add(face.index)
            else:
                raise ValueError("shoe face crosses centre plane")
    if {k: len(v) for k, v in groups.items()} != {"Skirt": 700, "Shoe.negX": 270, "Shoe.posX": 270}:
        raise ValueError("material partition differs from audited Base_Female; inspect manually")
    return groups


def verify_static(source, parts, source_weights, groups):
    sm = source.data
    all_faces, all_loops = [], []
    result = {}
    sn = np.array([tuple(n.vector) for n in sm.corner_normals])
    p3 = np.array([tuple(v.co) for v in sm.vertices])
    for part in parts:
        mesh = part.data
        vi, fi, li = (indices(mesh, d) for d in ("POINT", "FACE", "CORNER"))
        all_faces.extend(fi.tolist()); all_loops.extend(li.tolist())
        np.testing.assert_allclose(np.array([tuple(v.co) for v in mesh.vertices]), p3[vi], atol=0, rtol=0)
        assert all(w == source_weights[i] for w, i in zip(weights(part), vi)), part.name
        assert [u.name for u in mesh.uv_layers] == [u.name for u in sm.uv_layers]
        for layer in mesh.uv_layers:
            src_uv = np.array([tuple(u.uv) for u in sm.uv_layers[layer.name].data])
            np.testing.assert_array_equal(np.array([tuple(u.uv) for u in layer.data]), src_uv[li])
        for poly, fidx in zip(mesh.polygons, fi):
            orig = sm.polygons[fidx]
            assert tuple(vi[list(poly.vertices)]) == tuple(orig.vertices), part.name
            assert tuple(li[list(poly.loop_indices)]) == tuple(orig.loop_indices), part.name
            actual, expected = mesh.materials[poly.material_index], sm.materials[orig.material_index]
            assert actual == expected or actual.get("v01_source_material") == expected.name, part.name
        assert len(part.modifiers) == 1 and part.modifiers[0].object == source.modifiers[0].object
        normals = np.array([tuple(n.vector) for n in mesh.corner_normals])
        normal_err = float(np.max(np.linalg.norm(normals-sn[li], axis=1)))
        # Native Separate must not silently destroy authored corner normals.
        assert normal_err < .002, (part.name, normal_err)
        if part.name in groups:
            assert set(fi) == groups[part.name]
        result[part.name] = {"vertices": len(vi), "faces": len(fi), "loops": len(li),
                             "corner_normal_max_vector_error": normal_err,
                             "uv_exact": True, "weights_exact": True, "face_mapping_exact": True}
    assert Counter(all_faces) == Counter(range(len(sm.polygons)))
    assert Counter(all_loops) == Counter(range(len(sm.loops)))
    return result


def compare_pose(parts, reference):
    out = {}
    for part in parts:
        ref = reference[0][indices(part.data, "POINT")]
        target, normals = evaluated(part)
        np.testing.assert_allclose(normals, reference[1][indices(part.data, "CORNER")], atol=.002, rtol=0)
        err = float(np.linalg.norm(target-ref, axis=1).max()*1000)
        assert err < .01, (part.name, err)
        out[part.name] = err
    return out


def render_pair(outdir, body, skirt):
    """Optional same-camera Cycles proof; Workbench would not evaluate the mix driver."""
    outdir.mkdir(parents=True, exist_ok=True)
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"; scn.cycles.device = "CPU"; scn.cycles.samples = 8; scn.cycles.use_denoising = False
    scn.render.resolution_x = 480; scn.render.resolution_y = 640
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    cam = bpy.data.objects.new("V01 Preview", bpy.data.cameras.new("V01 Preview"))
    scn.collection.objects.link(cam); scn.camera = cam
    cam.data.type = "ORTHO"; cam.data.ortho_scale = 1.30
    cam.location = (1.0, 3.0, .64)
    cam.rotation_euler = (Vector((0,0,.64))-cam.location).to_track_quat("-Z","Y").to_euler()
    if scn.world is None:
        scn.world = bpy.data.worlds.new("V01 Preview World")
    scn.world.use_nodes = True
    scn.world.node_tree.nodes["Background"].inputs[0].default_value = (.32,.36,.42,1)
    scn.world.node_tree.nodes["Background"].inputs[1].default_value = .7
    key = skirt.data.shape_keys.key_blocks["Hem +35mm"]
    backup = bpy.data.collections["V01 Original (excluded)"]
    layer = bpy.context.view_layer.layer_collection.children[backup.name]
    parts = [body, skirt, bpy.data.objects["Shoe.negX"], bpy.data.objects["Shoe.posX"]]
    layer.exclude = False; backup.hide_render = False
    for obj in parts:
        obj.hide_render = True
    bpy.context.view_layer.update()
    scn.render.filepath = str(outdir / "source.png")
    bpy.ops.render.render(write_still=True)
    for obj in parts:
        obj.hide_render = False
    backup.hide_render = True; layer.exclude = True
    for value,label in ((0.0,"original"),(1.0,"edited")):
        body["SockTint"]=value; body.update_tag(); key.value=value
        bpy.context.view_layer.update()
        scn.render.filepath = str(outdir / f"{label}.png")
        bpy.ops.render.render(write_still=True)
    body["SockTint"]=0; body.update_tag(); key.value=0
    bpy.context.view_layer.update()
    frames = {}
    for label in ("source", "original", "edited"):
        im = bpy.data.images.load(str(outdir / f"{label}.png"), check_existing=False)
        try: frames[label] = image_pixels(im)
        finally: bpy.data.images.remove(im)
    def delta(a,b):
        diff=np.abs(frames[a]-frames[b])
        return {"changed_pixels":int(np.any(diff!=0,axis=2).sum()),"max_channel_delta":float(diff.max())}
    return {"resolution":[480,640],"source_vs_partition":delta("source","original"),
            "partition_vs_edit":delta("original","edited")}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--blend", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--preview-dir", type=Path)
    args = p.parse_args(sys.argv[sys.argv.index("--")+1:])
    source_path, out = args.source.resolve(), args.blend.resolve()
    if out.suffix != ".blend" or out.exists() or out == source_path:
        raise ValueError("new .blend output required")
    source_sha = digest(source_path)
    source, rig = load_source(source_path)
    root = bpy.context.scene.collection
    groups = face_partition(source)
    source_weights = weights(source)
    rest = {b.name: b.matrix_basis.copy() for b in rig.pose.bones}
    reference = {}
    for label, pose in POSES.items():
        set_pose(rig, pose, rest)
        reference[label] = evaluated(source)
    motion = {label:float(np.max(np.linalg.norm(r[0]-reference["rest"][0],axis=1))*1000) for label,r in reference.items()}
    assert all(motion[label]>1 for label in POSES if label!="rest"), motion
    set_pose(rig, {}, rest)
    source.name = "Original.Body"
    edit = source.copy(); edit.data = source.data.copy(); edit.name = "Body"
    root.objects.link(edit)
    add_ids(edit.data)
    # Original remains in the file but excluded from normal viewport/render.
    backup = bpy.data.collections.new("V01 Original (excluded)")
    root.children.link(backup)
    for col in list(source.users_collection):
        col.objects.unlink(source)
    backup.objects.link(source)
    backup.hide_render = True
    bpy.context.view_layer.layer_collection.children[backup.name].exclude = True
    parts = [edit] + [split_selected(edit, ids, name) for name, ids in groups.items()]
    static = verify_static(source, parts, source_weights, groups)
    results = {}
    for label, pose in POSES.items():
        set_pose(rig, pose, rest)
        results[label] = compare_pose(parts, reference[label])
    set_pose(rig, {}, rest)
    # Original materials remain shared read-only at this stage; no texture editing.
    # Make the visible pieces individually editable, with independent meshes.
    for obj in parts:
        assert obj.data.users == 1
    # Independent artwork control: skirt hem lowers 35 mm, waistband fixed.
    skirt = bpy.data.objects["Skirt"]
    basis = skirt.shape_key_add(name="Basis")
    length = skirt.shape_key_add(name="Hem +35mm")
    coords = np.array([tuple(skirt.matrix_world @ v.co) for v in skirt.data.vertices])
    lo, hi = coords[:,2].min(), coords[:,2].max()
    t = np.clip((hi - coords[:,2]) / ((hi-lo)*.7),0,1)
    t = t*t*(3-2*t)
    t[coords[:,2] >= hi - .03] = 0
    move = skirt.matrix_world.to_3x3().inverted() @ Vector((0,0,-.035))
    for i, k in enumerate(length.data):
        k.co = basis.data[i].co + move*float(t[i])
    length.value = 0.0
    tint, allowed_texels, original_pixels = install_tint(edit)
    bpy.data.materials[tint["edited_material"]]["v01_source_material"] = tint["original_material"]
    # Save and reopen before accepting: raw reference arrays stay in memory.
    out.parent.mkdir(parents=True, exist_ok=True)
    names, rig_name, backup_name = [obj.name for obj in parts], rig.name, backup.name
    bpy.ops.wm.save_as_mainfile(filepath=str(out))
    bpy.ops.wm.open_mainfile(filepath=str(out))
    source, rig = bpy.data.objects["Original.Body"], bpy.data.objects[rig_name]
    parts = [bpy.data.objects[n] for n in names]
    assert bpy.context.view_layer.layer_collection.children[backup_name].exclude
    assert bpy.data.collections[backup_name].hide_render
    reopened = verify_static(source, parts, source_weights, groups)
    assert reopened == static
    reopened_poses = {}
    for label in ("combo", "skirt", "rest"):
        set_pose(rig, POSES[label], rest)
        reopened_poses[label] = compare_pose(parts, reference[label])
    verify_tint(bpy.data.objects["Body"], tint, allowed_texels, original_pixels)
    skirt = bpy.data.objects["Skirt"]
    rest_skirt = evaluated(skirt)[0]
    key = skirt.data.shape_keys.key_blocks["Hem +35mm"]
    key.value = 1
    bpy.context.view_layer.update()
    longer = evaluated(skirt)[0]
    displacement = np.linalg.norm(longer-rest_skirt,axis=1)*1000
    assert displacement.max() > 34.99 and displacement.max() < 35.01
    assert np.max(displacement[coords[:,2]>=hi-.03])<.01
    others = [part for part in parts if part != skirt]
    compare_pose(others, reference["rest"])
    key.value=0; bpy.context.view_layer.update()
    compare_pose(parts, reference["rest"])
    # Toggle original/edited collections, no new import or rebind required.
    layer = bpy.context.view_layer.layer_collection.children[backup_name]
    layer.exclude = False
    bpy.data.collections[backup_name].hide_render = False
    for obj in parts:
        obj.hide_set(True)
        obj.hide_render = True
    restored, _ = evaluated(source)
    np.testing.assert_allclose(restored, reference["rest"][0], atol=1e-7, rtol=0)
    for obj in parts:
        obj.hide_set(False)
        obj.hide_render = False
    bpy.data.collections[backup_name].hide_render = True
    layer.exclude = True
    assert digest(source_path) == source_sha
    report = {"source_sha256": source_sha, "source_kind": source_path.suffix,
              "blender": bpy.app.version_string, "bones": len(rig.data.bones),
              "skirt_bones": [b.name for b in rig.data.bones if "Skirt" in b.name],
              "parts": static, "source_pose_motion_max_mm":motion,"evaluated_max_mm": results,
              "reopened_evaluated_max_mm": reopened_poses,
              "original_restored": True, "source_unchanged": True,
              "skirt_edit":{"max_displacement_mm":float(displacement.max()),"waist_upper_30mm_max_mm":float(np.max(displacement[coords[:,2]>=hi-.03])),
                            "other_parts_unchanged":True,"return_to_original":True},
              "sock_tint":tint,
              "scope": "partition, native evaluated equivalence and reversible design edits; no dynamic collision check"}
    if args.preview_dir:
        report["render_comparison"] = render_pair(args.preview_dir, bpy.data.objects["Body"], skirt)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2)+"\n")
    print("V01 reversible split PASS", json.dumps(report))


if __name__ == "__main__":
    main()
