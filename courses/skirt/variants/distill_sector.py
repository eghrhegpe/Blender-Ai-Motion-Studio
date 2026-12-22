"""Edit-friendly four-skirt-bone fit of a single matched-frame Cloth residual."""
import itertools
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

import drape_sector_rig as sector
from distill_common import validated_teacher

FRAME = 32
LEFT = (1, 2)
RIGHT_MIRROR = (0, 3)
TRAIN_ANGLE = 50.
ACTIVATE_ANGLE = 10.
CAP_M = .075


def _nnls_two(a, b):
    # Exact two-coefficient bounded fit: enumerate interior, edges and corners.
    best = None
    for state in itertools.product((None, 0., CAP_M), repeat=2):
        free = [i for i, v in enumerate(state) if v is None]
        q = np.array([v if v is not None else 0. for v in state])
        if free:
            q[free] = np.linalg.lstsq(a[:, free], b-a @ q, rcond=None)[0]
        if np.any(q < 0.) or np.any(q > CAP_M):
            continue
        err = np.linalg.norm(a @ q-b)
        if best is None or err < best[0]:
            best = err, q
    return best[1]


def install(teacher, mode="xy"):
    """Fit once from F32 moving minus F32 standing; never copy high-frequency cloth."""
    if mode not in ("xy", "radial"):
        raise ValueError("Choose xy or radial")
    obj = bpy.context.scene.objects["Skirt_Main"]
    points = validated_teacher(teacher, obj)
    moving = np.asarray(teacher["moving"], dtype=np.float64)
    standing = np.asarray(teacher["standing"], dtype=np.float64)
    metadata = sector.install(4, "slide")
    rig = bpy.context.scene.objects[sector.RIG]
    group = [obj.vertex_groups[sector._name(i)].index for i in LEFT]
    weights = np.array([[next((g.weight for g in v.groups if g.group == i), 0.) for i in group]
                        for v in obj.data.vertices])
    residual = moving[FRAME-1] - standing[FRAME-1]
    # Opposite half is a zero target to penalize spill across the center.
    target = residual[:, :2].copy()
    target[points[:,0] >= -1e-7] = 0.
    if mode == "xy":
        v = np.linalg.lstsq(weights, target, rcond=None)[0]
        length = np.linalg.norm(v, axis=1)
        v *= (CAP_M / np.maximum(CAP_M,length))[:,None]
    else:
        a = np.array([(math.cos(sector._angle(i, 4)), math.sin(sector._angle(i, 4))) for i in LEFT])
        problem = (weights[:, None, :]*a.T[None, :, :]).reshape(-1, 2)
        v = _nnls_two(problem, target.ravel())[:, None]*a
    rig["distilled_sector_xy"] = v.ravel().tolist()
    return {"mode": mode, "rig": metadata, "teacher_frame": FRAME, "cap_m": CAP_M,
            "left_sector_indices": LEFT, "right_sector_indices": RIGHT_MIRROR,
            "left_sector_xy_m": v.tolist(),
            "matched_frame_residual_rms_mm": float(np.linalg.norm(target)/math.sqrt(len(points))*1000.),
            "fitted_field_residual_rms_mm": float(np.linalg.norm(weights @ v-target)/math.sqrt(len(points))*1000.)}


def set_pose(left, right):
    """Drive two frozen sector vectors; right pose mirrors the left teacher."""
    if not all(math.isfinite(a) for a in (left, right)):
        raise ValueError("Pose angles must be finite")
    rig = bpy.context.scene.objects[sector.RIG]
    xy = rig["distilled_sector_xy"]
    rig.pose.bones[sector.BASE].matrix_basis = Matrix.Identity(4)
    strengths = []
    for degrees, indices, mirror in ((left, LEFT, 1.), (right, RIGHT_MIRROR, -1.)):
        s = sector._smooth((degrees-ACTIVATE_ANGLE)/(TRAIN_ANGLE-ACTIVATE_ANGLE))
        strengths.append(s)
        for j, i in enumerate(indices):
            bone = rig.pose.bones[sector._name(i)]
            local = bone.bone.matrix_local.to_3x3().inverted()
            direction = Vector((mirror*xy[2*j], xy[2*j+1], 0.))
            bone.matrix_basis = Matrix.Translation(local @ (s*direction))
    bpy.context.view_layer.update()
    return strengths
