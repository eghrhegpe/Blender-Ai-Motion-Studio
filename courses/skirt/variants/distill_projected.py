"""Pose-local projection + native cloth residual, with frozen left-only training."""
import bpy
import numpy as np

from drape_projected import _project
from engine.geometry_structure import boundary_loops
from stride_corrective import MAIN, _strength
from distill_common import mirror_indices, validated_teacher

LEFT, RIGHT = "DistilledProjection.L", "DistilledProjection.R"
BLENDS = (.30, .50, .70)
CANDIDATES = [{"blend": b} for b in BLENDS] + [{"blend": .30, "mode": "direction"}]
TRAIN_FRAME = 32
SEED_BLEND_WIDTH_M = .015


def _unit(v):
    norm = np.linalg.norm(v, axis=1, keepdims=True)
    return np.divide(v, norm, out=np.zeros_like(v), where=norm > 1e-9)


def _direction_blend(delta, cloth, edges, locked, blend):
    """Only change direction, retain projected amplitude, smooth direction increment."""
    amplitude = np.linalg.norm(delta, axis=1)
    active = amplitude > 1e-8
    active[locked] = False
    direction = _unit(delta)
    h = _unit(cloth)-direction
    h[~active] = 0.
    a, b = edges.T
    deg = np.maximum(1, np.bincount(edges.ravel(), minlength=len(delta)))
    for _ in range(3):
        accum = np.zeros_like(h)
        np.add.at(accum, a, h[b])
        np.add.at(accum, b, h[a])
        h = .5*h + .5*accum/deg[:,None]
        h[~active] = 0.
    result = amplitude[:,None]*_unit(direction+blend*h)
    result[~active] = delta[~active]
    return result


def install(teacher, *, blend=.30, mode="vector"):
    if mode not in {"vector", "direction"} or (mode == "direction" and blend != .30):
        raise ValueError("unknown preregistered blend mode")
    if blend not in BLENDS:
        raise ValueError("use one of the three frozen blends")
    obj = bpy.context.scene.objects[MAIN]
    if (obj.type != "MESH" or obj.data.shape_keys is not None
            or any(abs(obj.matrix_world[i][j]-(i==j))>1e-6
                   for i in range(4) for j in range(4))):
        raise ValueError("open fresh fitted skirt in its frozen XYZ frame")
    base = validated_teacher(teacher, obj)
    edges = np.asarray(sorted(tuple(sorted(e.vertices)) for e in obj.data.edges), dtype=int)
    loops = boundary_loops(len(base), [list(p.vertices) for p in obj.data.polygons])
    if len(loops) != 2 or any(not r["closed"] or r["vertices"] != 32 for r in loops):
        raise ValueError("expected fixed hem and waist loops")
    locked = [i for r in loops for i in r["vertex_list"]]
    mirror = mirror_indices(obj)
    mirror_error = float(np.linalg.norm(base[:, :2]*[-1, 1] - base[mirror, :2], axis=1).max())
    left_residual = (np.asarray(teacher["moving"], dtype=float)[TRAIN_FRAME-1] -
                     np.asarray(teacher["standing"], dtype=float)[TRAIN_FRAME-1])
    right_residual = left_residual[mirror] * [-1, 1, 1]
    obj.shape_key_add(name="Basis", from_mix=False)
    stats = {}
    for name, side, cloth in ((LEFT, -1, left_residual), (RIGHT, 1, right_residual)):
        projected, prior = _project(base, edges, locked, side, 1.30)
        d = projected-base
        support = np.clip(np.linalg.norm(d, axis=1)/SEED_BLEND_WIDTH_M, 0, 1)
        support = support*support*(3-2*support)
        support[locked] = 0
        posed = (projected+blend*support[:, None]*(cloth-d) if mode == "vector"
                 else base+_direction_blend(d, cloth, edges, locked, blend))
        key = obj.shape_key_add(name=name, from_mix=False)
        for vertex, point in zip(key.data, posed, strict=True):
            vertex.co = point
        key.value = 0.
        stats[name] = {"projected": prior, "cloth_support_vertices": int(np.count_nonzero(support>1e-8)),
                       "max_key_delta_m": float(np.linalg.norm(posed-base, axis=1).max())}
    bpy.context.view_layer.update()
    return {"blend": blend, "mode": mode, "training_frame": TRAIN_FRAME, "training_pose_deg": [50, -14],
            "teacher": "same-frame moving-minus-standing left Cloth",
            "right": "reflected displacement only; no right Cloth training",
            "mirror_xy_error_m": mirror_error, "lock_vertices": len(locked),
            "support_smoothstep_m": SEED_BLEND_WIDTH_M, "keys": stats}


def set_pose(left, right):
    result = {LEFT: _strength(left), RIGHT: _strength(right)}
    keys = bpy.context.scene.objects[MAIN].data.shape_keys.key_blocks
    for name, value in result.items():
        keys[name].value = value
    bpy.context.view_layer.update()
    return result
