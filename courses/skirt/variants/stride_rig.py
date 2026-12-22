"""Native armature baseline for the synthetic stride experiment, not a course rig."""
import math
import bpy
from mathutils import Matrix

RIG_NAME = "Skirt_Stride_Rig"
HIP = "Hip"
THIGHS = (("Thigh_L", -.083), ("Thigh_R", .083))
JOINT_Z = -.10
PIN_DEPTH = .035
FULL_DEPTH = .31
SIDE_FADE = .08
MAX_THIGH_WEIGHT = .70


def _smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def install(*, max_thigh_weight=MAX_THIGH_WEIGHT, side_fade=SIDE_FADE):
    """Build the editable rig in a fresh fitted scene."""
    if not (math.isfinite(max_thigh_weight) and 0 <= max_thigh_weight <= 1
            and math.isfinite(side_fade) and side_fade > 0):
        raise ValueError("invalid experimental weight envelope")
    context = bpy.context
    scene = context.scene
    if context.mode != "OBJECT" or bpy.data.objects.get(RIG_NAME):
        raise ValueError("Open a fresh fitted skirt scene in Object Mode")
    objects = [scene.objects.get(name) for name in ("Skirt_Main", "Skirt_Waistband")]
    for obj in objects:
        if obj is None or obj.type != "MESH" or not obj.data.vertices:
            raise ValueError("Fitted skirt control meshes are required")
        if any(mod.type == "ARMATURE" for mod in obj.modifiers) or obj.vertex_groups:
            raise ValueError("Expected an unbound fitted skirt")
    body, band = objects
    selected = list(context.selected_objects)
    old_active = context.view_layer.objects.active
    armature = bpy.data.armatures.new(RIG_NAME)
    rig = bpy.data.objects.new(RIG_NAME, armature)
    scene.collection.objects.link(rig)
    for obj in selected:
        obj.select_set(False)
    rig.select_set(True)
    context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        hip = armature.edit_bones.new(HIP)
        hip.head = (0, 0, -.04)
        hip.tail = (0, 0, .08)
        for name, x in THIGHS:
            bone = armature.edit_bones.new(name)
            bone.head = (x, 0, JOINT_Z)
            bone.tail = (x, 0, JOINT_Z - .28)
            bone.parent = hip
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        rig.select_set(False)
        for obj in selected:
            obj.select_set(True)
        context.view_layer.objects.active = old_active
    rig.show_in_front = True
    for obj in objects:
        hip_group = obj.vertex_groups.new(name=HIP)
        thigh_groups = [obj.vertex_groups.new(name=name) for name, _ in THIGHS]
        for vertex in obj.data.vertices:
            p = obj.matrix_world @ vertex.co
            w = 0.0
            if obj == body:
                w = (max_thigh_weight
                     * _smooth((-p.z - PIN_DEPTH) / (FULL_DEPTH - PIN_DEPTH))
                     * _smooth(abs(p.x) / side_fade))
                if w:
                    thigh_groups[int(p.x > 0)].add([vertex.index], w, "REPLACE")
            hip_group.add([vertex.index], 1.0 - w, "REPLACE")
        deform = obj.modifiers.new(RIG_NAME, "ARMATURE")
        deform.object = rig
        deform.use_vertex_groups = True
        deform.use_bone_envelopes = False
        obj.modifiers.move(len(obj.modifiers) - 1, 0)
    context.view_layer.update()
    return {"bones": [HIP, *(name for name, _ in THIGHS)],
            "max_thigh_weight": max_thigh_weight, "pin_depth_m": PIN_DEPTH,
            "full_weight_depth_m": FULL_DEPTH, "side_fade_m": side_fade}


def set_pose(left, right):
    """Set absolute X rotations at the same pivots as the synthetic proxy."""
    if not all(math.isfinite(degrees) for degrees in (left, right)):
        raise ValueError("Pose angles must be finite")
    rig = bpy.context.scene.objects.get(RIG_NAME)
    if rig is None or rig.type != "ARMATURE":
        raise ValueError("Install the native skirt rig before posing")
    rig.pose.bones[HIP].matrix_basis = Matrix.Identity(4)
    for (name, _), angle in zip(THIGHS, (left, right)):
        pbone = rig.pose.bones[name]
        rest = pbone.bone.matrix_local.to_3x3()
        rotation = rest.inverted() @ Matrix.Rotation(math.radians(angle), 3, "X") @ rest
        pbone.matrix_basis = rotation.to_4x4()
    bpy.context.view_layer.update()
