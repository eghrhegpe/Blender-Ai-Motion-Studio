"""Build an editable first-pass kitchen scene from reusable BAMS course assets.

Run from the repository root with:
    blender -b --factory-startup --python workbench/kitchen/build_scene.py

The resulting .blend contains three scenes that share one editable asset
collection: a clay blockout, a warm daytime material pass, and a night pass.
"""
from __future__ import annotations

import math
from pathlib import Path

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "workbench" / "kitchen"
ASSET_DIR = OUT / "assets"
RENDER_DIR = OUT / "renders"
TAP_FILE = ASSET_DIR / "tap-from-course.blend"
CUP_FILE = ASSET_DIR / "cup-from-course.blend"
BLEND_FILE = OUT / "kitchen-first-pass.blend"


def reset():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.cameras, bpy.data.lights,
                       bpy.data.materials, bpy.data.collections, bpy.data.worlds):
        for datablock in list(datablocks):
            if datablock.users == 0:
                datablocks.remove(datablock)


def collection(name, parent=None):
    coll = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(coll)
    return coll


def move_to(obj, coll):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


def material(name, color, roughness=.55, metallic=0.0, *, transmission=0.0, emission=None):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bs = mat.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*color, 1.0)
    bs.inputs["Roughness"].default_value = roughness
    bs.inputs["Metallic"].default_value = metallic
    bs.inputs["Transmission Weight"].default_value = transmission
    if emission:
        bs.inputs["Emission Color"].default_value = (*emission, 1.0)
        bs.inputs["Emission Strength"].default_value = .5
    return mat


def set_mat(obj, mat):
    if mat:
        obj.data.materials.clear()
        obj.data.materials.append(mat)
    return obj


def bevel(obj, width=.006, segments=3, angle=.5):
    if width <= 0:
        return obj
    mod = obj.modifiers.new("Small eased edges", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = angle
    mod.harden_normals = True
    obj.modifiers.new("Weighted corner normals", "WEIGHTED_NORMAL")
    return obj


def cube(name, loc, dims, mat, coll, edge=.006, segments=3):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    move_to(obj, coll)
    set_mat(obj, mat)
    bevel(obj, edge, segments)
    return obj


def cylinder(name, loc, radius, depth, mat, coll, vertices=48, rot=None, edge=.0015):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth,
                                        location=loc, rotation=rot or (0, 0, 0))
    obj = bpy.context.object
    obj.name = name
    move_to(obj, coll)
    set_mat(obj, mat)
    bevel(obj, edge, 3)
    for p in obj.data.polygons:
        if len(p.vertices) <= 4:
            p.use_smooth = True
    return obj


def torus(name, loc, major, minor, mat, coll, rot=None):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor,
                                     major_segments=64, minor_segments=12,
                                     location=loc, rotation=rot or (0, 0, 0))
    obj = bpy.context.object
    obj.name = name
    move_to(obj, coll)
    set_mat(obj, mat)
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def rounded_rect_ray(theta, hx, hy, corner):
    """Exact radial intersection with a rounded rectangle, centered at origin."""
    dx, dy = math.cos(theta), math.sin(theta)
    lo, hi = 0.0, max(hx, hy) * 2.0
    a, b, r = hx - corner, hy - corner, corner
    for _ in range(40):
        m = (lo + hi) * .5
        qx = max(abs(dx * m) - a, 0.0)
        qy = max(abs(dy * m) - b, 0.0)
        if qx * qx + qy * qy <= r * r:
            lo = m
        else:
            hi = m
    return Vector((dx * lo, dy * lo))


def rr_loop(cx, cy, z, width, depth, corner, count=64):
    pts = []
    for i in range(count):
        theta = (2 * math.pi * i / count)
        q = rounded_rect_ray(theta, width * .5, depth * .5,
                              min(corner, width * .5, depth * .5))
        pts.append((cx + q.x, cy + q.y, z))
    return pts


def sink_asset(coll, steel, dark):
    """Create a 560×450 mm thin-walled sink with a progressive quad drain transition."""
    cx, cy, top_z = 2.35, 3.30, .90
    n = 64
    loops = [rr_loop(cx, cy, top_z, .560, .450, .030, n),
             rr_loop(cx, cy, .895, .520, .410, .025, n),
             rr_loop(cx, cy, .855, .488, .378, .045, n),
             rr_loop(cx, cy, .812, .425, .322, .072, n),
             rr_loop(cx, cy, .770, .350, .258, .083, n)]
    # Keep every cross-section at 64 vertices. The last three rings smoothly morph
    # the rounded rectangle toward the circular 90 mm drain while retaining quads.
    for z, amount, radius in ((.744, .24, .078), (.726, .50, .061),
                              (.714, .77, .049), (.710, 1.0, .045)):
        base = rr_loop(cx, cy, z, .302, .212, .075, n)
        out = []
        for i, p in enumerate(base):
            th = 2 * math.pi * i / n
            circ = Vector((cx + radius * math.cos(th), cy + radius * math.sin(th)))
            rect = Vector((p[0], p[1]))
            v = rect.lerp(circ, amount)
            out.append((v.x, v.y, z))
        loops.append(out)

    verts = [v for ring in loops for v in ring]
    faces = []
    # Top deck annulus, upward-facing.
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    # Bowl wall, normals toward the usable interior.
    for r in range(1, len(loops) - 1):
        a0, b0 = r * n, (r + 1) * n
        for i in range(n):
            j = (i + 1) % n
            faces.append((a0 + i, a0 + j, b0 + j, b0 + i))
    mesh = bpy.data.meshes.new("Sink shell · 64 point matched rings")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new("Sink · 1.2 mm stainless basin", mesh)
    coll.objects.link(obj)
    obj["outer_size_m"] = [0.560, 0.450]
    obj["bowl_depth_m"] = 0.190
    obj["wall_thickness_m"] = 0.0012
    obj["drain_diameter_m"] = 0.090
    set_mat(obj, steel)
    for poly in mesh.polygons:
        poly.use_smooth = True
    solid = obj.modifiers.new("1.2 mm formed stainless wall", "SOLIDIFY")
    solid.thickness = .0012
    solid.offset = -1.0
    solid.use_rim = True
    edge = obj.modifiers.new("Soft rim highlight", "BEVEL")
    edge.width = .0015
    edge.segments = 3
    edge.limit_method = "ANGLE"
    edge.angle_limit = math.radians(35)
    obj.modifiers.new("Bowl normals", "WEIGHTED_NORMAL")
    # Distinct visible drain bezel and dark aperture below the last open ring.
    torus("Drain · brushed steel bezel", (cx, cy, .710), .044, .004, steel, coll)
    cylinder("Drain · dark open throat", (cx, cy, .713), .043, .004, dark, coll,
             vertices=64, edge=.0005)
    return obj


def append_collection_objects(filepath, collection_name, target, names=None):
    filepath = Path(filepath)
    if not filepath.is_file():
        raise FileNotFoundError(filepath)
    with bpy.data.libraries.load(str(filepath), link=False) as (src, dst):
        allowed = [name for name in src.objects if names is None or name in names]
        dst.objects = allowed
    objs = [obj for obj in dst.objects if obj]
    for obj in objs:
        target.objects.link(obj)
        obj.name = f"{collection_name} · {obj.name}"
    return objs


def add_handle(name, x, y, z, length, mat, coll, axis="X"):
    rotation = (0, math.pi / 2, 0) if axis == "X" else (math.pi / 2, 0, 0)
    return cylinder(name, (x, y, z), .006, length, mat, coll,
                    vertices=24, rot=rotation, edge=.001)


def cabinet_front(name, x0, width, yfront, z0, height, mat, hardware, coll, *, drawers=0):
    gap = .009
    if drawers:
        h = (height - gap * (drawers + 1)) / drawers
        for i in range(drawers):
            z = z0 + gap + h / 2 + i * (h + gap)
            cube(f"{name} · Drawer {i+1}", (x0 + width / 2, yfront, z),
                 (width - .025, .024, h), mat, coll, .004)
            add_handle(f"{name} · Drawer pull {i+1}", x0 + width / 2,
                       yfront - .016, z + h * .22, min(.16, width * .42), hardware, coll)
    else:
        gapw = .008
        doorw = (width - 3 * gapw) / 2
        for i in range(2):
            x = x0 + gapw + doorw / 2 + i * (doorw + gapw)
            cube(f"{name} · Door {i+1}", (x, yfront, z0 + height / 2),
                 (doorw, .024, height - .02), mat, coll, .004)
            add_handle(f"{name} · Pull {i+1}", x + (doorw * .34 if i == 0 else -doorw * .34),
                       yfront - .017, z0 + height * .74, .12, hardware, coll)


def add_room_and_cabinets(coll, mats):
    floor, wall, oak, oak_light, ivory, stone, hardware, sage, dark = mats
    cube("Room floor · 4.2 × 3.6 m", (2.1, 1.8, -.055), (4.2, 3.6, .11), floor, coll, .012)
    # North wall is split around the picture window; south/east stay open for cutaway.
    cube("North wall · west pier", (.72, 3.66, 1.35), (1.44, .12, 2.70), wall, coll, .008)
    cube("North wall · east pier", (3.72, 3.66, 1.35), (.96, .12, 2.70), wall, coll, .008)
    cube("North wall · below window", (2.25, 3.66, .54), (1.62, .12, 1.08), wall, coll, .006)
    cube("North wall · window lintel", (2.25, 3.66, 2.50), (1.62, .12, .40), wall, coll, .006)
    cube("West wall · cutaway return", (.06, 2.65, 1.35), (.12, 1.90, 2.70), wall, coll, .008)
    # Window, aligned above sink; no external brand or location implied.
    glass = material("Window · warm daylight glass", (.43, .69, .75), .17, .08, transmission=.48)
    cube("Window · glazed opening", (2.25, 3.705, 1.78), (1.55, .025, 1.02), glass, coll, .002)
    for x in (1.47, 3.03):
        cube("Window · vertical timber frame", (x, 3.675, 1.78), (.035, .10, 1.10), oak_light, coll, .004)
    for z in (1.23, 2.33):
        cube("Window · horizontal timber frame", (2.25, 3.675, z), (1.59, .10, .035), oak_light, coll, .004)
    cube("Window · center mullion", (2.25, 3.675, 1.78), (.025, .09, 1.05), oak_light, coll, .003)
    cube("Window · sill", (2.25, 3.55, 1.19), (1.68, .20, .055), stone, coll, .012)
    # Base cabinetry along the north wall, with independent fronts and hardware.
    back_modules = [(.55, .60, "01 Cook base", False), (1.15, .75, "02 Prep drawers", True),
                    (1.90, .90, "03 Sink base", False), (2.80, .60, "04 Dishwasher bay", False)]
    for x0, w, name, drawers in back_modules:
        cx, cy = x0 + w / 2, 3.30
        cube(name + " · carcass", (cx, cy, .485), (w - .012, .56, .69), oak, coll, .004)
        cube(name + " · recessed plinth", (cx, cy - .015, .085), (w - .06, .48, .14), dark, coll, .003)
        if name.startswith("04"):
            cube("Dishwasher · stainless door", (cx, 2.994, .47), (w - .035, .035, .61), hardware, coll, .006)
            cube("Dishwasher · dark control strip", (cx, 2.972, .775), (w - .06, .012, .035), dark, coll, .003)
            for i in range(3):
                cylinder("Dishwasher · status lamp", (cx - .16 + .035 * i, 2.963, .775), .004, .005,
                         sage if i == 0 else hardware, coll, vertices=16)
        else:
            cabinet_front(name, x0, w, 2.991, .15, .65, oak_light if drawers else oak,
                          hardware, coll, drawers=2 if drawers else 0)
    # One western return module creates the L without consuming the central walkway.
    cube("West return · carcass", (.30, 2.40, .485), (.56, 1.18, .69), oak, coll, .004)
    cube("West return · plinth", (.30, 2.40, .085), (.50, 1.10, .14), dark, coll, .003)
    cube("West return · front door", (.598, 2.40, .49), (.024, 1.12, .65), oak_light, coll, .004)
    add_handle("West return · pull", .618, 2.40, .75, .12, hardware, coll, axis="Z")
    # Counter slabs: the main slab gets a true rounded-rectangle Boolean opening.
    top = cube("Countertop · rear run with sink opening", (1.925, 3.30, .875),
               (2.75, .60, .05), stone, coll, edge=0)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(2.35, 3.30, .875))
    cutter = bpy.context.object
    cutter.name = "TEMP · sink cutout cutter"
    cutter.dimensions = (.532, .422, .16)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    cutbevel = cutter.modifiers.new("Rounded cutout corners", "BEVEL")
    cutbevel.width = .018
    cutbevel.segments = 8
    bpy.context.view_layer.objects.active = cutter
    bpy.ops.object.modifier_apply(modifier=cutbevel.name)
    boolean = top.modifiers.new("Cut sink opening", "BOOLEAN")
    boolean.operation = "DIFFERENCE"
    boolean.solver = "EXACT"
    boolean.object = cutter
    bpy.context.view_layer.objects.active = top
    bpy.ops.object.modifier_apply(modifier=boolean.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    bevel(top, .004, 3)
    cube("Countertop · west return", (.30, 2.40, .875), (.60, 1.20, .05), stone, coll, .004)
    # Back splash and a subtle vertical feature panel in sage gray.
    cube("Backsplash · pale mineral", (1.92, 3.565, 1.055), (2.72, .035, .26), ivory, coll, .003)
    cube("Backsplash · return", (.565, 2.40, 1.055), (.035, 1.18, .26), ivory, coll, .003)
    # Upper wall storage only on the west return, clear of the window.
    cube("Upper cabinet · west carcass", (.30, 2.38, 1.83), (.54, 1.05, .62), oak, coll, .004)
    cube("Upper cabinet · west front", (.588, 2.38, 1.83), (.025, 1.01, .59), oak_light, coll, .004)
    for y in (2.14, 2.62):
        cylinder("Upper cabinet · short pull", (.608, y, 1.83), .005, .105,
                 hardware, coll, vertices=20, rot=(0, math.pi / 2, 0), edge=.001)
    cube("Open shelf · oak", (1.00, 3.44, 1.47), (.68, .24, .035), oak_light, coll, .006)
    return top


def add_appliances(coll, mats):
    _, _, oak, oak_light, ivory, stone, steel, sage, dark = mats
    # Minimal geometry now; detailed electric hobs/microwave remain follow-up assets.
    cube("Induction hob · black glass plate", (.85, 3.29, .916), (.54, .49, .018), dark, coll, .012)
    for x in (.70, 1.00):
        for y in (3.16, 3.42):
            torus("Induction hob · etched heating zone", (x, y, .927), .073, .0018,
                  material("Hob graphics · graphite gray", (.26, .30, .32), .38, .22), coll)
    for i in range(3):
        cylinder("Induction hob · touch control", (.76 + .055 * i, 3.055, .928), .006, .004,
                 steel, coll, vertices=16, edge=.0005)
    # A neutral, box-first refrigerator with readable, separate door panels.
    fridge_x, fridge_y = 3.72, 3.20
    cube("Refrigerator · cabinet", (fridge_x, fridge_y, .98), (.82, .70, 1.86), dark, coll, .012)
    cube("Refrigerator · upper door", (fridge_x, 2.838, 1.40), (.78, .045, .95),
         material("Appliance · graphite enamel", (.16, .19, .20), .24, .38), coll, .008)
    cube("Refrigerator · lower freezer door", (fridge_x, 2.838, .675), (.78, .045, .48),
         material("Appliance · lower graphite enamel", (.13, .16, .17), .24, .42), coll, .008)
    cube("Refrigerator · door seam", (fridge_x, 2.807, .905), (.72, .006, .009), steel, coll, .002)
    for z in (1.40, .68):
        cube("Refrigerator · vertical handle", (fridge_x + .32, 2.800, z), (.024, .028, .22),
             steel, coll, .008)
    # Simple hood mass establishes scale and workflow; refinement is a later milestone.
    cube("Range hood · canopy", (.85, 3.35, 1.67), (.74, .40, .10), steel, coll, .018)
    cube("Range hood · chimney", (.85, 3.51, 1.92), (.34, .20, .44), steel, coll, .014)
    cube("Range hood · underside dark panel", (.85, 3.35, 1.615), (.55, .30, .018), dark, coll, .005)


def add_tap(coll):
    source_names = {"底座", "阀体", "出水管", "控制轴", "拨杆", "起泡器"}
    imported = append_collection_objects(TAP_FILE, "Tap course source", coll, source_names)
    # The existing lesson is modeled at the origin with its spout along +X.
    # Rotate toward -Y and seat it immediately behind the basin on the back counter.
    turn = -math.pi / 2
    for obj in imported:
        old_xy = Vector((obj.location.x, obj.location.y))
        obj.rotation_euler.z = turn
        obj.location.x = 2.35 + old_xy.y
        obj.location.y = 3.54 - old_xy.x
        obj.location.z += .90
        obj["source_course"] = "tap"
    return imported


def add_dining(coll, mats):
    floor, wall, oak, oak_light, ivory, stone, steel, sage, dark = mats
    table = cube("Dining table · oak top", (2.55, 1.10, .755), (1.24, .78, .045), oak_light, coll, .014)
    # Four tapered legs are independent meshes, slightly raked like a compact café set.
    for x in (2.08, 3.02):
        for y in (.84, 1.36):
            leg = cube("Dining table · leg", (x, y, .375), (.055, .055, .72), oak, coll, .008)
            leg.rotation_euler.y = math.radians(4 if x < 2.5 else -4)
    chair_mat = material("Dining · muted sage textile", (.40, .50, .43), .82, .0)
    for idx, y in enumerate((.47, 1.73), start=1):
        cy = y
        cube(f"Dining chair {idx} · seat", (2.55, cy, .47), (.47, .45, .055), chair_mat, coll, .018)
        # Chair back is placed on the outside edge; first-pass profile stays low and light.
        back_y = cy + (-.21 if y < 1.0 else .21)
        cube(f"Dining chair {idx} · back", (2.55, back_y, .82), (.47, .055, .66), chair_mat, coll, .018)
        for x in (2.38, 2.72):
            for yy in (cy - .15, cy + .15):
                cube(f"Dining chair {idx} · leg", (x, yy, .23), (.035, .035, .46), oak, coll, .005)


def add_decor(coll, mats):
    _, _, oak, oak_light, ivory, stone, steel, sage, dark = mats
    # Quiet tabletop and shelf accents give the initial render a residential scale.
    cylinder("Table setting · ceramic bowl", (2.55, 1.10, .795), .115, .055, ivory, coll, 48, edge=.008)
    torus("Table setting · bowl lip", (2.55, 1.10, .824), .104, .004, ivory, coll)
    plantpot = material("Planter · soft gray green", (.49, .57, .49), .7, .0)
    cylinder("Shelf plant · pot", (.98, 3.43, 1.53), .075, .10, plantpot, coll, 32, edge=.006)
    for i, (dx, dy, dz, scale) in enumerate(((-.06, 0, .14, .07), (-.01, .01, .18, .075),
                                             (.045, .00, .14, .064), (.00, -.01, .24, .06))):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12,
                                             location=(.98 + dx, 3.43 + dy, 1.53 + dz))
        leaf = bpy.context.object
        leaf.name = f"Shelf plant · leaf {i+1}"
        leaf.scale = (scale * .55, .022, scale)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        move_to(leaf, coll)
        set_mat(leaf, sage)
        for p in leaf.data.polygons:
            p.use_smooth = True
    cylinder("Counter · small utensil crock", (.50, 3.32, 1.00), .055, .16, ivory, coll, 32)
    for i in range(3):
        cylinder("Counter · utensil handle", (.48 + i * .018, 3.32, 1.14), .004, .24,
                 steel, coll, 12, rot=(0, math.radians(-12 + i * 12), 0), edge=.0005)


def add_cup_from_course(coll, mug_mat):
    """Reuse the cup and handle meshes built by BAMS's existing cup course."""
    imported = append_collection_objects(CUP_FILE, "Cup course reuse", coll, {"杯身", "杯把"})
    target = Vector((1.56, 3.36, .85))
    source_handle_offset = Vector((1.48, 0, 0))
    for obj in imported:
        old = Vector(obj.location)
        obj.scale = (.07, .07, .07)
        obj.location = target + (source_handle_offset * .07 if obj.name.endswith("杯把") else Vector())
        obj.name = "Coffee cup · " + ("handle" if obj.name.endswith("杯把") else "body")
        set_mat(obj, mug_mat)
        obj["source_course"] = "cup"
    return imported


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def make_camera(name, coll, position, target, ortho=None, lens=50):
    data = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name, data)
    coll.objects.link(cam)
    cam.location = position
    aim(cam, target)
    cam.data.lens = lens
    if ortho:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = ortho
    return cam


def area_light(name, coll, position, target, power, color, size, shape="DISK", size_y=None):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.color = color
    data.shape = shape
    data.size = size
    if shape == "RECTANGLE":
        data.size_y = size_y or size
    obj = bpy.data.objects.new(name, data)
    coll.objects.link(obj)
    obj.location = position
    aim(obj, target)
    return obj


def scene_with_common(name, common, lights, camera, world_color, world_strength, override=None):
    sc = bpy.data.scenes.new(name)
    sc.collection.children.link(common)
    sc.collection.children.link(lights)
    sc.camera = camera
    sc.world = bpy.data.worlds.new(name + " · world")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (*world_color, 1)
    bg.inputs["Strength"].default_value = world_strength
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 32
    # This cloud Blender build omits OpenImageDenoise; use a low-noise sample count.
    sc.cycles.use_denoising = False
    sc.render.resolution_x = 1200
    sc.render.resolution_y = 900
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.camera.data.lens = camera.data.lens
    if override:
        sc.view_layers[0].material_override = override
    return sc


def main():
    for required in (TAP_FILE, CUP_FILE):
        if not required.is_file():
            raise FileNotFoundError(f"Missing reusable BAMS course asset {required}; rebuild its course preview first.")
    reset()
    root = bpy.context.scene.collection
    common = collection("KITCHEN · shared editable assets", root)
    arch = collection("01 · architecture and room shell", common)
    cabinet = collection("02 · modular cabinetry and counters", common)
    sink = collection("03 · sink and tap assembly", common)
    appliances = collection("04 · appliances · first pass", common)
    dining = collection("05 · dining furniture", common)
    decor = collection("06 · small lifestyle props", common)

    mats = [
        material("Floor · light warm oak", (.47, .32, .19), .62),
        material("Wall · warm plaster", (.84, .82, .76), .88),
        material("Cabinet · pale oak carcass", (.51, .34, .20), .68),
        material("Cabinet · light oak fronts", (.68, .49, .29), .58),
        material("Backsplash · warm white", (.86, .83, .76), .28),
        material("Counter · warm white quartz", (.79, .78, .71), .24),
        material("Hardware · brushed stainless", (.46, .52, .55), .24, .78),
        material("Accent · gray green", (.34, .43, .37), .72),
        material("Graphite · dark appliance", (.045, .055, .060), .25, .42),
    ]
    floor_mat, wall_mat, oak, oak_light, ivory, stone, steel, sage, dark = mats
    add_room_and_cabinets(arch, [floor_mat, wall_mat, oak, oak_light, ivory, stone, steel, sage, dark])
    sink_asset(sink, steel, dark)
    add_tap(sink)
    add_appliances(appliances, [floor_mat, wall_mat, oak, oak_light, ivory, stone, steel, sage, dark])
    add_dining(dining, [floor_mat, wall_mat, oak, oak_light, ivory, stone, steel, sage, dark])
    add_decor(decor, [floor_mat, wall_mat, oak, oak_light, ivory, stone, steel, sage, dark])
    add_cup_from_course(decor, material("Cup · muted sage glaze", (.38, .50, .43), .22, .05))

    # Two cameras are stored on each look: axonometric overall and human-height.
    day = collection("Lighting · warm daylight", root)
    iso = make_camera("Camera · axonometric overview", day, (7.4, -5.2, 5.4),
                      (2.1, 1.85, 1.10), ortho=7.75)
    eye = make_camera("Camera · human eye at dining edge", day, (3.15, .28, 1.63),
                      (2.05, 3.24, 1.20), lens=39)
    detail = make_camera("Camera · sink and worktop detail", day, (3.72, 2.35, 1.72),
                         (2.34, 3.30, .91), lens=54)
    area_light("Day · broad ceiling key", day, (2.1, 1.5, 3.55), (2.2, 2.2, .2), 180,
               (1.0, .85, .68), 3.3)
    area_light("Day · window softbox", day, (2.2, 3.45, 2.00), (2.2, 1.8, 1.0), 120,
               (.72, .84, 1.0), 1.8, "RECTANGLE", 1.2)
    area_light("Day · camera-side fill", day, (3.7, -.7, 2.6), (2.0, 2.6, 1.0), 65,
               (1.0, .91, .80), 2.6)
    block = collection("Lighting · blockout studio", root)
    block_cam = make_camera("Camera · blockout axonometric", block, (7.4, -5.2, 5.4),
                            (2.1, 1.85, 1.10), ortho=7.75)
    area_light("Blockout · soft key", block, (2.1, 1.2, 3.5), (2.0, 2.0, .0), 380,
               (1.0, 1.0, 1.0), 3.8)
    night = collection("Lighting · warm evening", root)
    night_iso = make_camera("Camera · night axonometric", night, (7.4, -5.2, 5.4),
                            (2.1, 1.85, 1.10), ortho=7.75)
    area_light("Night · ceiling pendant", night, (2.55, 1.15, 2.62), (2.5, 1.1, .25), 210,
               (1.0, .61, .34), 1.15)
    area_light("Night · under cabinet strip", night, (1.15, 3.13, 1.62), (1.15, 3.45, .95), 62,
               (1.0, .53, .26), 1.8, "RECTANGLE", .075)
    area_light("Night · dining bounce", night, (2.35, .85, 2.35), (2.6, 1.2, .75), 92,
               (1.0, .76, .55), 1.3)

    clay = material("Blockout · warm neutral clay", (.62, .65, .65), .63)
    sc_block = scene_with_common("01 · White blockout", common, block, block_cam,
                                 (.32, .36, .41), .45, override=clay)
    sc_day = scene_with_common("02 · Japanese modern · daylight", common, day, iso,
                               (.40, .48, .56), .42)
    sc_night = scene_with_common("03 · Japanese modern · evening", common, night, night_iso,
                                 (.055, .075, .12), .16)
    sc_block.view_settings.exposure = -.45
    sc_day.view_settings.exposure = -1.0
    sc_night.view_settings.exposure = -.15
    for sc in (sc_block, sc_day, sc_night):
        sc["room_dimensions_m"] = [4.2, 3.6, 2.7]
        sc["design_status"] = "Concept A01 · not a construction drawing"
        sc["scene_axes"] = "Origin southwest floor corner; X east, Y north, Z up"

    # Preserve useful alternate cameras in the day scene as selectable objects.
    # Users can choose an eye-level or close-up view without reorganizing assets.
    sc_day.camera = iso
    sc_day.render.filepath = str(RENDER_DIR / "kitchen-day.png")
    sc_block.render.filepath = str(RENDER_DIR / "kitchen-blockout.png")
    sc_night.render.filepath = str(RENDER_DIR / "kitchen-night.png")
    for sc in (sc_block, sc_day, sc_night):
        sc.render.resolution_percentage = 100
        sc.render.image_settings.file_format = "PNG"
        sc.render.film_transparent = False
        sc.render.use_file_extension = True
        sc.render.image_settings.color_mode = "RGBA"
    # The day scene can be switched between the overall and human views from the UI.
    iso["view_purpose"] = "Full room axonometric"
    eye["view_purpose"] = "Human eye-height interior composition"
    detail["view_purpose"] = "Sink topology, rim and faucet close-up"
    sc_day.camera = iso
    bpy.context.window.scene = sc_day
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_FILE))
    print(f"Saved editable kitchen scene: {BLEND_FILE}")
    print("Scenes: White blockout / daylight materials / evening lighting")
    print("Shared collections: architecture, modular cabinetry, sink, course faucet, dining, props")
    # Render all three deliverable passes into workbench/kitchen/renders.
    for sc, filename, cam in ((sc_block, "kitchen-blockout.png", block_cam),
                              (sc_day, "kitchen-day.png", iso),
                              (sc_day, "kitchen-eye.png", eye),
                              (sc_day, "sink-detail.png", detail),
                              (sc_night, "kitchen-night.png", night_iso)):
        sc.render.filepath = str(RENDER_DIR / filename)
        sc.camera = cam
        bpy.context.window.scene = sc
        bpy.ops.render.render(write_still=True, scene=sc.name)
        print(f"Rendered {filename}")
    sc_day.camera = iso
    bpy.context.window.scene = sc_day
    for base_scene in list(bpy.data.scenes):
        if base_scene not in (sc_block, sc_day, sc_night):
            bpy.data.scenes.remove(base_scene)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_FILE))


if __name__ == "__main__":
    main()
