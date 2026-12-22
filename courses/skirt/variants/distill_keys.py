"""Experimental shape keys from matched-time native Cloth residuals."""
import bpy
import numpy as np

from distill_common import mirror_indices, validated_teacher
from fit_geometry import _points, _rings
from stride_corrective import MAIN, _strength

LEFT, RIGHT = "ClothResidual.L", "ClothResidual.R"
TRAIN_FRAMES = {"residual": (32,), "average": (32, 38), "tapered": (32,), "planar": (32,)}
MODES = tuple(TRAIN_FRAMES)
MIDDLE_FADE_M = .05


def _smooth(t):
    t = np.clip(t, 0., 1.)
    return t*t*(3.-2.*t)


def install(teacher, mode="residual"):
    if mode not in TRAIN_FRAMES:
        raise ValueError("expected a frozen residual training candidate")
    obj = bpy.context.scene.objects[MAIN]
    if obj.type != "MESH" or obj.data.shape_keys is not None:
        raise ValueError("open a clean standing fitted skirt")
    if any(abs(obj.matrix_world[i][j] - (i == j)) > 1e-6 for i in range(4) for j in range(4)):
        raise ValueError("requires the frozen course's world XYZ frame")
    base = validated_teacher(teacher, obj)
    standing = np.asarray(teacher["standing"], dtype=float)
    moving = np.asarray(teacher["moving"], dtype=float)
    if (np.max(np.abs(moving[0] - base)) > 2e-7
            or np.max(np.abs(standing[0] - base)) > 2e-7):
        raise ValueError("cloth teacher did not start from the fitted cage")
    bottom, top = _rings(obj, _points(obj))
    locked = np.asarray([i for ring in (bottom, top) for i in ring["vertex_list"]], dtype=int)
    index = mirror_indices(obj)
    xy_error = float(np.linalg.norm(base[:, :2]*[-1., 1.] - base[index, :2], axis=1).max())
    frames = np.asarray(TRAIN_FRAMES[mode]) - 1
    residual = np.mean(moving[frames] - standing[frames], axis=0)
    residual *= _smooth(-base[:, 0] / MIDDLE_FADE_M)[:, None]
    if mode in {"tapered", "planar"}:
        depth = -base[:, 2]
        residual *= (_smooth(depth / .10) * _smooth((.43 - depth) / .13))[:, None]
    if mode == "planar":
        residual[:, 2] = 0.
    # Preserve the original basis, its waist and hem, and the uncommanded half.
    residual[locked] = 0.
    right = residual[index] * [-1., 1., 1.]
    obj.shape_key_add(name="Basis", from_mix=False)
    info = {}
    for name, delta in ((LEFT, residual), (RIGHT, right)):
        key = obj.shape_key_add(name=name, from_mix=False)
        for point, co in zip(key.data, base + delta, strict=True):
            point.co = co
        key.value = 0.
        distance = np.linalg.norm(delta, axis=1)
        info[name] = {"affected_cage_vertices": int(np.count_nonzero(distance > 2e-6)),
                      "max_cage_move_m": float(distance.max())}
    bpy.context.view_layer.update()
    return {"mode": mode, "same_frame_standing_subtraction": True,
            "train_frames": TRAIN_FRAMES[mode], "fixed_boundary_vertices": len(locked),
            "middle_fade_width_m": MIDDLE_FADE_M, "reflection_xy_error_m": xy_error,
            "mapping_vertices": len(index), "keys": info}


def set_pose(left, right):
    weights = {LEFT: _strength(left), RIGHT: _strength(right)}
    keys = bpy.context.scene.objects[MAIN].data.shape_keys.key_blocks
    for name, value in weights.items():
        keys[name].value = value
    bpy.context.view_layer.update()
    return weights
