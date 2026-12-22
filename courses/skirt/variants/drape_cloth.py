"""Native Blender cloth reference on fitted skirt and fixed proxy, not a rig."""
import math

import bpy

from fit_geometry import _points, _rings
from fit_pose_probe import HIP, LEG, _frustum

END_SETTLE = 14
PEAK = 32
END_HOLD = 38
RETURN = 56
FRAME_END = 68
FPS = 24
SAMPLES = (1, 14, 20, 25, 32, 38, 45, 50, 56, 68)
_scene = None
_last_frame = None
_simulation = None
_active_pose = None


def _smooth(t):
    t = min(1., max(0., t))
    return t*t*(3.-2.*t)


def _pose(frame):
    if frame <= END_SETTLE:
        theta = 0.
    elif frame <= PEAK:
        theta = 50. * _smooth((frame-END_SETTLE) / (PEAK-END_SETTLE))
    elif frame <= END_HOLD:
        theta = 50.
    elif frame <= RETURN:
        theta = 50. * (1. - _smooth((frame-END_HOLD) / (RETURN-END_HOLD)))
    else:
        theta = 0.
    return theta, -.28 * theta


def pose_at(frame, motion="left"):
    """The frozen stride and matched time controls on the same proxy."""
    left, right = _pose(frame)
    if motion == "left":
        return left, right
    if motion == "right":
        return right, left
    if motion == "standing":
        return 0., 0.
    raise ValueError("unknown experimental motion")


def _collider(name, profile, offset, lane, enabled, scene, motion):
    # Mesh triangles are the exact planar hull used by the read-only detector.
    _, tris, _, _ = _frustum(profile)
    points, indices, faces = [], {}, []
    for tri in tris:
        face = []
        for q in tri:
            p = tuple(float(x) for x in q)
            if p not in indices:
                indices[p] = len(points)
                points.append(p)
            face.append(indices[p])
        faces.append(face)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.location = offset
    obj.hide_render = True
    obj.display_type = "WIRE"
    if lane is not None:
        for frame in range(1, FRAME_END+1):
            obj.rotation_euler.x = math.radians(pose_at(frame, motion)[lane])
            obj.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)
        for fcurve in obj.animation_data.action.fcurves:
            for key in fcurve.keyframe_points:
                key.interpolation = "LINEAR"
    if enabled:
        obj.modifiers.new("Synthetic collision", "COLLISION")
        obj.collision.thickness_outer = .003
        obj.collision.thickness_inner = .001
        obj.collision.cloth_friction = 4.
    return obj


def install(collision=True, *, motion="left"):
    """Prepare a fresh fitted .blend before advancing any simulation frames."""
    global _last_frame, _scene, _simulation, _active_pose
    pose_at(1, motion)  # validate before creating objects
    scene = bpy.context.scene
    obj = scene.objects["Skirt_Main"]
    if ("Drape low-cage simulation" in scene.objects or
            any(m.type in {"CLOTH", "ARMATURE"} for m in obj.modifiers) or obj.data.shape_keys):
        raise ValueError("open the unchanged standing fitted .blend before each run")
    points = _points(obj)
    if len(points) != 288:
        raise ValueError("expected the frozen 288-vertex fitted skirt")
    _, top = _rings(obj, points)
    sim = bpy.data.objects.new("Drape low-cage simulation", obj.data.copy())
    scene.collection.objects.link(sim)
    sim.matrix_world = obj.matrix_world.copy()
    sim.display_type = "WIRE"
    sim.hide_render = True
    pin = sim.vertex_groups.new(name="DrapePin32")
    pin.add(list(top["vertex_list"]), 1., "REPLACE")
    for name, profile, offset, lane in (
        ("DrapeHip", HIP, (0,0,0), None),
        ("DrapeThigh.L", LEG, (-.083,0,-.10), 0),
        ("DrapeThigh.R", LEG, (.083,0,-.10), 1),
    ):
        _collider(name, profile, offset, lane, collision, scene, motion)
    scene.render.fps = FPS
    scene.render.fps_base = 1.
    scene.frame_start = 1
    scene.frame_end = FRAME_END
    cloth = sim.modifiers.new("Native low-cage Cloth", "CLOTH")
    cloth.settings.vertex_group_mass = pin.name
    settings = dict(quality=16, mass=.12, air_damping=2., pin_stiffness=50.,
                    tension_stiffness=25., compression_stiffness=20.,
                    shear_stiffness=12., bending_stiffness=.25)
    for key, val in settings.items():
        setattr(cloth.settings, key, val)
    cs = cloth.collision_settings
    coll = dict(use_collision=bool(collision), use_self_collision=True,
                collision_quality=6, distance_min=.002, self_distance_min=.001,
                friction=4., self_friction=4.)
    for key, val in coll.items():
        setattr(cs, key, val)
    pc = cloth.point_cache
    pc.frame_start, pc.frame_end = 1, FRAME_END
    pc.use_disk_cache = False
    _last_frame = 0
    _scene = scene
    _simulation = sim
    _active_pose = motion
    return {"motion": motion, "fps": FPS, "frame_end": FRAME_END, "sample_frames": SAMPLES,
            "stages": {"settle_end": END_SETTLE, "peak": PEAK,
                       "hold_end": END_HOLD, "return": RETURN},
            "pin_vertices": len(top["vertex_list"]), "cage_vertices": len(points),
            "settings": {k: getattr(cloth.settings, k) for k in settings},
            "collision": {k: getattr(cs, k) for k in coll},
            "collider_outer_m": .003 if collision else None,
            "cache": "in-memory sequential evaluation on separate cloth-only cage; not baked",
            "display": "per-frame native cage coordinates copied, with untouched final modifiers"}


def advance(frame):
    """Advance exactly one frame; evaluate before returning."""
    global _last_frame
    if bpy.context.scene != _scene or _last_frame is None:
        raise RuntimeError("install fresh Cloth first")
    if frame != _last_frame+1 or frame > FRAME_END:
        raise ValueError("advance must evaluate frames 1..FRAME_END in order")
    _scene.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    ev = _simulation.evaluated_get(dg)
    mesh = ev.to_mesh()
    target = _scene.objects["Skirt_Main"].data
    try:
        if len(mesh.vertices) != len(target.vertices):
            raise RuntimeError("cloth-only cage changed vertex correspondence")
        flat = [0.] * (3 * len(mesh.vertices))
        mesh.vertices.foreach_get("co", flat)
        if not all(math.isfinite(x) for x in flat):
            raise RuntimeError("cloth returned a nonfinite position")
        target.vertices.foreach_set("co", flat)
    finally:
        ev.to_mesh_clear()
    target.update()
    bpy.context.view_layer.update()
    _last_frame = frame
    return pose_at(frame, _active_pose)
