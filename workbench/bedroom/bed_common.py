"""Bedroom series shared helpers (Blender side).

Real-world metres everywhere: the bedroom has to share a floor with the existing
nightstand (0.48 x 0.44, top 0.54) and desk (1.60 x 0.76, top 0.76) courses.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector


def new_scene(res=900, samples=32, bg=0.55, floor=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"; scn.cycles.device = "CPU"; scn.cycles.samples = samples
    scn.cycles.use_denoising = True
    scn.render.resolution_x = res; scn.render.resolution_y = res
    scn.view_settings.view_transform = "AgX"
    scn.view_settings.look = "AgX - Medium High Contrast"
    world = bpy.data.worlds.new("W"); scn.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.90, 0.91, 0.93, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = bg
    if floor:
        plane(bpy.data.meshes.new("Floor"), 6.0, (0, 0, 0), mat("Floor", (0.52, 0.50, 0.47), 0.72))
    return scn


def mat(name, rgb, rough=0.6, metal=0.0, emission=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1.0); b.inputs["Roughness"].default_value = rough
    if "Metallic" in b.inputs: b.inputs["Metallic"].default_value = metal
    if emission:
        b.inputs["Emission Color"].default_value = (*rgb, 1.0)
        b.inputs["Emission Strength"].default_value = emission
    return m


def plane(me, size, loc, material):
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=size / 2)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(me.name, me); bpy.context.scene.collection.objects.link(ob)
    ob.location = loc; me.materials.append(material)
    return ob


def box(name, size, loc, material=None, bevel=0.0, segments=2, subsurf=0, shade_smooth=False):
    """Axis-aligned box centred at ``loc``; bevel/subsurf stay live modifiers (editable)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]; v.co.y *= size[1]; v.co.z *= size[2]
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    if material: me.materials.append(material)
    if bevel:
        m = ob.modifiers.new("Bevel", "BEVEL"); m.width = bevel; m.segments = segments
        m.limit_method = "ANGLE"; m.angle_limit = math.radians(40)
    if subsurf:
        s = ob.modifiers.new("Subsurf", "SUBSURF"); s.levels = subsurf; s.render_levels = subsurf
    if shade_smooth:
        for p in me.polygons: p.use_smooth = True
    return ob


def add_lights(ctr, energy=1.0, sun=2.0):
    sd = bpy.data.lights.new("Sun", "SUN"); sd.energy = sun; sd.angle = math.radians(8)
    so = bpy.data.objects.new("Sun", sd); bpy.context.scene.collection.objects.link(so)
    so.rotation_euler = (math.radians(52), 0, math.radians(38))
    for loc, e, sz in (((-2.2, -1.8, 1.1), 90 * energy, 2.4), ((2.0, 1.4, 1.0), 38 * energy, 1.8)):
        ld = bpy.data.lights.new("Area", "AREA"); ld.energy = e; ld.size = sz
        lo = bpy.data.objects.new("Area", ld); bpy.context.scene.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (Vector(tuple(ctr)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def add_cam():
    cd = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cd)
    bpy.context.scene.collection.objects.link(cam); bpy.context.scene.camera = cam
    cd.type = "ORTHO"
    return cam


def shoot(cam, ctr, direction, scale, path, res=None):
    scn = bpy.context.scene
    d = np.asarray(direction, dtype=float); d = d / np.linalg.norm(d)
    cam.data.ortho_scale = scale
    cam.location = Vector(tuple(np.asarray(ctr) + d * 6.0))
    cam.rotation_euler = (Vector(tuple(ctr)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    if res: scn.render.resolution_x, scn.render.resolution_y = res
    scn.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def wire_copy(ob, thickness=0.0015):
    d = ob.copy(); d.data = ob.data.copy(); d.name = ob.name + "_wire"
    bpy.context.scene.collection.objects.link(d)
    for m in list(d.modifiers): d.modifiers.remove(m)
    wm = d.modifiers.new("Wire", "WIREFRAME"); wm.thickness = thickness
    wm.use_even_offset = True; wm.use_replace = True
    d.data.materials.clear(); d.data.materials.append(mat(ob.name + "_wireMat", (0.02, 0.02, 0.025), 0.6, emission=0.35))
    return d


def eval_mesh(ob):
    """Evaluated mesh datablock only. Never links an object: temp objects left at the origin
    pollute renders and saved .blend files (learned the hard way)."""
    dg = bpy.context.evaluated_depsgraph_get(); eo = ob.evaluated_get(dg)
    return bpy.data.meshes.new_from_object(eo)


def evaluated(ob, name):
    no = bpy.data.objects.new(name, eval_mesh(ob))
    bpy.context.scene.collection.objects.link(no)
    return no


def section_copy(ob, name, plane_co, plane_no, material=None):
    c = evaluated(ob, name)
    c.matrix_world = ob.matrix_world.copy()
    bm = bmesh.new(); bm.from_mesh(c.data)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                           plane_co=Vector(tuple(plane_co)), plane_no=Vector(tuple(plane_no)),
                           clear_inner=True, clear_outer=False)
    bm.to_mesh(c.data); bm.free(); c.data.update()
    if material is not None:
        c.data.materials.clear(); c.data.materials.append(material)
    return c


def stats(ob, evaluated_mesh=True):
    """Surface stats of the evaluated mesh: topology, open edges, self-intersection count."""
    src = eval_mesh(ob) if evaluated_mesh else ob.data
    bm = bmesh.new(); bm.from_mesh(src)
    boundary = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    nonman = sum(1 for e in bm.edges if len(e.link_faces) > 2)
    verts = len(bm.verts); faces = len(bm.faces)
    bm.free()
    if evaluated_mesh: bpy.data.meshes.remove(src)
    return {"verts": verts, "faces": faces, "boundary_edges": boundary, "nonmanifold_edges": nonman}


def bbox(objs):
    lo = np.array([1e9] * 3); hi = np.array([-1e9] * 3)
    for ob in objs:
        me = eval_mesh(ob)
        for v in me.vertices:
            p = np.array(ob.matrix_world @ v.co)
            lo = np.minimum(lo, p); hi = np.maximum(hi, p)
        bpy.data.meshes.remove(me)
    return lo, hi


def hide(objs):
    for o in objs:
        o.hide_render = True


def show(objs):
    for o in objs:
        o.hide_render = False