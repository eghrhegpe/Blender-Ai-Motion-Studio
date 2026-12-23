"""X3 shared render / section / probe helpers (Blender side)."""
import math
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector


def new_scene(res=640, samples=16, bg=0.72):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"; scn.cycles.device = "CPU"; scn.cycles.samples = samples; scn.cycles.use_denoising = True
    scn.render.resolution_x = res; scn.render.resolution_y = res
    world = bpy.data.worlds.new("W"); scn.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.86, 0.88, 0.92, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = bg
    try: scn.view_settings.view_transform = "AgX"
    except Exception: pass
    return scn


def mat(name, rgb, rough=0.6, metal=0.0, emission=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*rgb, 1.0); b.inputs["Roughness"].default_value = rough
    if "Metallic" in b.inputs: b.inputs["Metallic"].default_value = metal
    if emission > 0:
        b.inputs["Emission Color"].default_value = (*rgb, 1.0); b.inputs["Emission Strength"].default_value = emission
    return m


def add_lights(ctr):
    sd = bpy.data.lights.new("Sun", "SUN"); sd.energy = 2.4; sd.angle = math.radians(12)
    so = bpy.data.objects.new("Sun", sd); bpy.context.scene.collection.objects.link(so); so.rotation_euler = (math.radians(48), 0, math.radians(35))
    for loc, e, sz in (((-1.6, -1.6, 0.4), 110, 1.8), ((1.6, 0.8, 0.1), 45, 1.5)):
        ld = bpy.data.lights.new("AreaX", "AREA"); ld.energy = e; ld.size = sz
        lo = bpy.data.objects.new("AreaX", ld); bpy.context.scene.collection.objects.link(lo); lo.location = loc
        lo.rotation_euler = (Vector(tuple(ctr)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def add_cam():
    cd = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cd); bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam; cd.type = "ORTHO"
    return cam


def shoot(cam, ctr, direction, scale, path, res=None):
    scn = bpy.context.scene
    d = np.asarray(direction, dtype=float); d = d / np.linalg.norm(d)
    cam.data.ortho_scale = scale
    cam.location = Vector(tuple(np.asarray(ctr) + d * 4.0))
    cam.rotation_euler = (Vector(tuple(ctr)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    if res: scn.render.resolution_x = res[0]; scn.render.resolution_y = res[1]
    scn.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def wire_copy(ob, thickness=0.0007):
    d = ob.copy(); d.data = ob.data.copy(); d.name = ob.name + "_wire"
    bpy.context.scene.collection.objects.link(d)
    for m in list(d.modifiers): d.modifiers.remove(m)
    wm = d.modifiers.new("Wire", "WIREFRAME"); wm.thickness = thickness; wm.use_even_offset = True; wm.use_replace = True
    d.data.materials.clear(); d.data.materials.append(mat(ob.name + "_wireMat", (0.01, 0.01, 0.012), 0.6, emission=0.6))
    return d


def evaluated_mesh_object(ob, name):
    dg = bpy.context.evaluated_depsgraph_get(); eo = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(eo); no = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(no)
    return no


def section_copy(ob, name, plane_co, plane_no, clear_outer=False, mat_override=None):
    """Evaluated copy with everything on one side of the plane removed (shows the real interior / cavity)."""
    c = evaluated_mesh_object(ob, name)
    bm = bmesh.new(); bm.from_mesh(c.data)
    res = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=Vector(tuple(plane_co)), plane_no=Vector(tuple(plane_no)),
                                 clear_inner=not clear_outer, clear_outer=clear_outer)
    bm.to_mesh(c.data); bm.free(); c.data.update()
    if mat_override is not None:
        c.data.materials.clear(); c.data.materials.append(mat_override)
    return c


def mesh_stats(ob):
    """Topology + boundary stats of the *base* mesh (cheap, deterministic)."""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    nx = sum(1 for e in bm.edges if len(e.link_faces) == 1); nman = sum(1 for e in bm.edges if len(e.link_faces) > 2)
    r = {"verts": len(bm.verts), "faces": len(bm.faces), "edges": len(bm.edges), "boundary_edges": nx, "nonmanifold_edges": nman}
    bm.free()
    return r