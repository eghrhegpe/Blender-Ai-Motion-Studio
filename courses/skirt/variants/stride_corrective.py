"""Experimental, editable pose keys for the fixed skirt proxy (not a rig)."""
import math

import bpy

MAIN = "Skirt_Main"
LEFT = "StrideCorrective.L"
RIGHT = "StrideCorrective.R"
# Deterministic descriptive envelope in the fitted course's metres/axes.
# θ is measured from the side towards +Y; depth is measured down from waist.
ANGLE = (15.0, 45.0, 75.0, 90.0)
FORWARD_ANGLE = (-20.0, 25.0, 72.0, 90.0)
DEPTH = (0.045, 0.15, 0.345, 0.42)
TRAIN_ANGLE = 50.0
ACTIVATE_ANGLE = 10.0
AMPLITUDE = 0.075


def _smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def _window(x, edges):
    a, b, c, d = edges
    return _smooth((x - a) / (b - a)) * _smooth((d - x) / (d - c))


def _correct(q, side, amplitude, direction):
    x, y, z = q
    theta = math.degrees(math.atan2(y, side * x))
    r = math.hypot(x, y)
    if side * x <= 0.0 or r <= 1e-9:
        return (x, y, z)
    angle = ANGLE if direction == "radial" else FORWARD_ANGLE
    weight = _window(theta, angle) * _window(-z, DEPTH)
    if direction == "forward":
        return (x, y + weight * amplitude, z)
    factor = 1.0 + weight * amplitude / r
    return (x * factor, y * factor, z)


def install(*, amplitude=AMPLITUDE, direction="radial"):
    """Install one left and one right relative key, initially both zero."""
    if direction not in {"radial", "forward"}:
        raise ValueError("invalid corrective direction")
    if not math.isfinite(amplitude) or amplitude < 0:
        raise ValueError("invalid corrective amplitude")
    obj = bpy.context.scene.objects[MAIN]
    if obj.type != "MESH" or obj.data.shape_keys is not None:
        raise ValueError("expected fitted skirt mesh with no existing shape keys")
    if any(abs(obj.matrix_world[i][j] - (i == j)) > 1e-6
           for i in range(4) for j in range(4)):
        raise ValueError("proxy corrective requires the fitted course's world XYZ frame")
    original = [tuple(v.co) for v in obj.data.vertices]
    if not original or not all(math.isfinite(x) for p in original for x in p):
        raise ValueError("empty or nonfinite skirt cage")
    candidate = {LEFT: [_correct(p, -1, amplitude, direction) for p in original],
                 RIGHT: [_correct(p, 1, amplitude, direction) for p in original]}
    obj.shape_key_add(name="Basis", from_mix=False)
    report = {}
    for name, points in candidate.items():
        key = obj.shape_key_add(name=name, from_mix=False)
        deltas = [math.dist(p, q) for p, q in zip(original, points, strict=True)]
        for point, value in zip(key.data, points, strict=True):
            point.co = value
        key.value = 0.0
        report[name] = {"affected_cage_vertices": sum(d > 1e-8 for d in deltas),
                        "max_cage_move_m": max(deltas)}
    bpy.context.view_layer.update()
    return {"key_parameters": {"amplitude_m": amplitude, "direction": direction,
                               "angular_window_deg": ANGLE if direction == "radial" else FORWARD_ANGLE,
                               "depth_window_m": DEPTH, "activation_start_deg": ACTIVATE_ANGLE,
                               "training_pose_deg": TRAIN_ANGLE},
            "keys": report}


def _strength(angle):
    if not math.isfinite(angle):
        raise ValueError("pose angle must be finite")
    return _smooth((angle - ACTIVATE_ANGLE) / (TRAIN_ANGLE - ACTIVATE_ANGLE))


def set_pose(left, right):
    """Set absolute weights, never apply cumulatively. No rig drivers installed."""
    l, r = _strength(left), _strength(right)
    keys = bpy.context.scene.objects[MAIN].data.shape_keys.key_blocks
    keys[LEFT].value, keys[RIGHT].value = l, r
    bpy.context.view_layer.update()
    return {LEFT: l, RIGHT: r}
