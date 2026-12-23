"""X3 lane C renders: CC0 Artist-made shoe (AvatarSample_E / VRoid, via lochara raw GLB, material slot F00_002_01_Shoes_01_CLOTH)
Right shoe only: clay 3-views + wireframe + sagittal section + original-texture view (same camera/light setup as lanes A/B).

Run: blender -b -t 4 --factory-startup --python-exit-code 1 -P workbench/body-gt/x3_lane_c_render.py -- \
        --blend workbench/body-gt/out/e6/x3/C/c_shoes.blend --out workbench/body-gt/out/e6/x3/C [--samples 16] [--res 640]
"""
import argparse, sys
from pathlib import Path
import bmesh, bpy, numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from x3_common import mat, add_lights, add_cam, shoot, wire_copy, section_copy  # noqa: E402


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    ap = argparse.ArgumentParser(); ap.add_argument("--blend", type=Path, required=True); ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--samples", type=int, default=16); ap.add_argument("--res", type=int, default=640)
    args = ap.parse_args(argv); args.out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(args.blend))
    ob = bpy.data.objects["C_shoes"]
    # keep right shoe only (x >= 0)
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.x < 0.004], context="VERTS")
    bm.to_mesh(ob.data); bm.free(); ob.data.update()
    P = np.array([tuple(ob.matrix_world @ v.co) for v in ob.data.vertices])
    ctr = tuple(((P.min(0) + P.max(0)) / 2).tolist())
    size = (P.max(0) - P.min(0)); scale = float(max(size[1], size[2]) * 1.35)
    # textured copy (original artist material + UV)
    tex = ob.copy(); tex.data = ob.data.copy(); bpy.context.scene.collection.objects.link(tex); tex.name = "C_right_tex"
    # clay copy
    clay = ob.copy(); clay.data = ob.data.copy(); bpy.context.scene.collection.objects.link(clay); clay.name = "C_right_clay"
    clay.data.materials.clear(); clay.data.materials.append(mat("Clay", (0.62, 0.60, 0.57), 0.45))
    bpy.data.objects.remove(ob, do_unlink=True)
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"; scn.cycles.device = "CPU"; scn.cycles.samples = args.samples; scn.cycles.use_denoising = True
    scn.render.resolution_x = args.res; scn.render.resolution_y = args.res
    world = bpy.data.worlds.new("W"); scn.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.86, 0.88, 0.92, 1.0); world.node_tree.nodes["Background"].inputs[1].default_value = 0.72
    try: scn.view_settings.view_transform = "AgX"
    except Exception: pass
    add_lights(ctr); cam = add_cam()
    shots = []
    tex.hide_render = True
    for vn, d in (("34", (1.55, -1.25, 0.55)), ("side", (2.0, -0.05, 0.12)), ("front", (0.75, -1.85, 0.22))):
        fn = f"c_shoe_{vn}.png"; shoot(cam, ctr, d, scale, args.out / fn); shots.append(fn)
    w = wire_copy(clay, thickness=0.0005); clay.hide_render = True
    fn = "c_shoe_wire.png"; shoot(cam, ctr, (1.55, -1.25, 0.55), scale, args.out / fn); shots.append(fn)
    clay.hide_render = False; bpy.data.objects.remove(w, do_unlink=True)
    sec = section_copy(clay, "c_sec", (ctr[0], 0, 0), (1, 0, 0), clear_outer=True); clay.hide_render = True
    fn = "c_shoe_section.png"; shoot(cam, ctr, (1.0, 0.0, 0.06), scale, args.out / fn); shots.append(fn)
    bpy.data.objects.remove(sec, do_unlink=True); clay.hide_render = True
    tex.hide_render = False
    fn = "c_shoe_34_textured.png"; shoot(cam, ctr, (1.55, -1.25, 0.55), scale, args.out / fn); shots.append(fn)
    print("[C-render] shots:", shots, "ctr", [round(c, 4) for c in ctr], "scale", round(scale, 3), flush=True)


if __name__ == "__main__":
    main()