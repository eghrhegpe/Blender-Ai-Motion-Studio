"""Independent skirt-bone candidate for the fitted synthetic fixture only."""
import math

import bpy
from mathutils import Matrix, Vector

RIG = "Skirt_Sector_Rig"
BASE = "SkirtWaist"
PIN_DEPTH_M = .040
FULL_DEPTH_M = .255
PIVOT = (.135, .125, -.015)
TILT_DEG = 10.
SLIDE_M = .040
CANDIDATES = [{"sectors": sectors, "kind": kind}
              for sectors in (4, 8) for kind in ("tilt", "slide")]


def _smooth(t):
    t = min(1., max(0., t))
    return t * t * (3. - 2. * t)


def _angle(index, sectors):
    return math.tau * (index + .5) / sectors


def _name(index):
    return f"Sector_{index:02d}"


def install(sectors=4, kind="slide"):
    """Insert one waist bone and four or eight independent skirt-sector bones."""
    if sectors not in (4, 8) or kind not in ("tilt", "slide"):
        raise ValueError("Choose 4/8 sectors and tilt/slide")
    ctx = bpy.context
    if ctx.mode != "OBJECT" or bpy.data.objects.get(RIG):
        raise ValueError("Open a fresh fitted skirt in Object Mode")
    body, waist = (ctx.scene.objects.get(n) for n in ("Skirt_Main", "Skirt_Waistband"))
    for obj in (body, waist):
        if (obj is None or obj.type != "MESH" or not obj.data.vertices or obj.vertex_groups
                or obj.data.shape_keys or any(m.type == "ARMATURE" for m in obj.modifiers)):
            raise ValueError("Expected the fresh unbound fitted control cages")
    active = ctx.view_layer.objects.active
    selected = list(ctx.selected_objects)
    armature = bpy.data.armatures.new(RIG)
    rig = bpy.data.objects.new(RIG, armature)
    ctx.scene.collection.objects.link(rig)
    rig["sectors"], rig["kind"] = sectors, kind
    for obj in selected:
        obj.select_set(False)
    rig.select_set(True)
    ctx.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        base = armature.edit_bones.new(BASE)
        base.head, base.tail = (0, 0, 0), (0, 0, .06)
        for i in range(sectors):
            theta = _angle(i, sectors)
            x, y = PIVOT[0] * math.cos(theta), PIVOT[1] * math.sin(theta)
            bone = armature.edit_bones.new(_name(i))
            bone.head = (x, y, PIVOT[2])
            bone.tail = (x, y, PIVOT[2] - .25)
            bone.parent = base
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        rig.select_set(False)
        for obj in selected:
            obj.select_set(True)
        ctx.view_layer.objects.active = active
    rig.show_in_front = True
    counts = {}
    for obj in (body, waist):
        fixed = obj.vertex_groups.new(name=BASE)
        bins = [obj.vertex_groups.new(name=_name(i)) for i in range(sectors)]
        assigned = 0
        for v in obj.data.vertices:
            x, y, z = obj.matrix_world @ v.co
            t = _smooth((-z - PIN_DEPTH_M) / (FULL_DEPTH_M - PIN_DEPTH_M)) if obj == body else 0.
            if t:
                u = math.atan2(y, x) * sectors / math.tau - .5
                start = math.floor(u)
                fraction = _smooth(u - start)
                for index, weight in ((start, t * (1-fraction)), (start+1, t*fraction)):
                    if weight > 0:
                        bins[index % sectors].add([v.index], weight, "REPLACE")
                assigned += 1
            if t < 1:
                fixed.add([v.index], 1-t, "REPLACE")
        counts[obj.name] = assigned
        mod = obj.modifiers.new(RIG, "ARMATURE")
        mod.object = rig
        mod.use_vertex_groups = True
        mod.use_bone_envelopes = False
        obj.modifiers.move(len(obj.modifiers)-1, 0)
    ctx.view_layer.update()
    return {"kind": kind, "sectors": sectors, "active_vertices": counts,
            "pin_depth_m": PIN_DEPTH_M, "full_depth_m": FULL_DEPTH_M,
            "pivot": list(PIVOT), "max_tilt_deg": TILT_DEG, "max_slide_m": SLIDE_M}


def set_pose(left, right):
    """Set absolute sector controls using a fixed thigh-angle envelope."""
    if not all(math.isfinite(a) for a in (left, right)):
        raise ValueError("Pose angles must be finite")
    rig = bpy.context.scene.objects.get(RIG)
    if rig is None:
        raise ValueError("Install the independent skirt rig first")
    sectors = rig["sectors"]
    peak = max(abs(math.sin(_angle(i, sectors))) for i in range(sectors))
    strengths = []
    rig.pose.bones[BASE].matrix_basis = Matrix.Identity(4)
    for i in range(sectors):
        theta = _angle(i, sectors)
        x, y = math.cos(theta), math.sin(theta)
        angle = left if x < 0 else right
        # Flexion addresses the front sector; extension addresses the rear.
        facing = max(0., math.copysign(1., angle) * y / peak)
        strength = facing*facing * _smooth((abs(angle)-10.)/40.)
        pbone = rig.pose.bones[_name(i)]
        rest = pbone.bone.matrix_local.to_3x3()
        if rig["kind"] == "tilt":
            tangent = Vector((y, -x, 0.))
            world = Matrix.Rotation(math.radians(TILT_DEG * strength), 3, tangent)
            basis = (rest.inverted() @ world @ rest).to_4x4()
        else:
            basis = Matrix.Translation(rest.inverted() @ Vector((x, y, 0.))* (SLIDE_M*strength))
        pbone.matrix_basis = basis
        strengths.append(strength)
    bpy.context.view_layer.update()
    return strengths
