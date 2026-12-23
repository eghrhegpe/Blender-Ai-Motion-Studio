"""E7 anatomical pose audit (Anny native local-bone oracle).

Generates +90/-90 deg knee poses through Anny's own local-bone API (not the
hand-written world rotation matrix used by E7) and records which sign moves
the ankle posteriorly (anatomical flexion).
Usage: python3 workbench/body-gt/e7_pose_audit_native.py
"""
import json, math
from pathlib import Path
import numpy as np
import torch
import anny

HERE = Path(__file__).resolve().parent
E6 = HERE / "out" / "e6"
OUT = HERE / "out" / "e7"
OUT.mkdir(parents=True, exist_ok=True)
data = np.load(E6 / "e6_blender_data.npz")
meta = json.load(open(E6 / "e6_blender_meta.json", encoding="utf-8"))
Q = data["Q"].astype(np.float64); names = meta["names"]; parent = meta["parents"]
KN = names.index("lowerleg01.L"); FT = names.index("foot.L"); TOE = names.index("toe1-1.L")
toe_y = float(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]))
ankle_y = float(Q[FT, 1, 3]); anterior_sign = float(np.sign(toe_y - ankle_y))
assert anterior_sign != 0.0
flex_x_deg_sign = -anterior_sign  # world Rx(+flex_sign*deg) moves ankle posterior

torch.set_num_threads(1)
model = anny.Anny(local_changes="default", facial_actions="all", topology="anny-quads",
                  rig="anny", skinning_method="lbs").to(dtype=torch.float32)
assert list(model.bone_labels) == names
N = len(names)
ident = torch.eye(4).expand(1, N, 4, 4).clone()

def rot(axis, deg):
    t = math.radians(deg); c, s = math.cos(t), math.sin(t)
    R = torch.eye(4)
    if axis == "x": R[1, 1] = c; R[1, 2] = -s; R[2, 1] = s; R[2, 2] = c
    elif axis == "y": R[0, 0] = c; R[0, 2] = s; R[2, 0] = -s; R[2, 2] = c
    else: R[0, 0] = c; R[0, 1] = -s; R[1, 0] = s; R[1, 1] = c
    return R

res = {}
arrays = {}
with torch.inference_mode():
    rest = model(pose_parameters=ident, pose_parameterization="local-bone")
    rest_bp = rest["bone_poses"][0].numpy(); rest_v = rest["vertices"][0].numpy()
    arrays["rest"] = rest_v.astype(np.float32)
    for label, deg in (("ext90", -90.0), ("flex90", 90.0)):
        P = ident.clone(); P[0, KN] = rot("x", deg)
        o = model(pose_parameters=P, pose_parameterization="local-bone")
        bp = o["bone_poses"][0].numpy(); v = o["vertices"][0].numpy()
        arrays[label] = v.astype(np.float32); arrays[label + "_bones"] = bp.astype(np.float32)
        dy = float(bp[FT, 1, 3] - rest_bp[FT, 1, 3]); dz = float(bp[FT, 2, 3] - rest_bp[FT, 2, 3])
        res[label] = {"local_x_deg": deg, "ankle_dy_m": round(dy, 4), "ankle_dz_m": round(dz, 4),
                      "ankle_moves_posterior": bool(dy * anterior_sign < 0),
                      "native_bone_pose_ankle": bp[FT, :3, 3].round(4).tolist()}
np.savez_compressed(OUT / "e7_native_pose.npz", **arrays)
report = {
    "schema": "e7-pose-anatomy-audit/v1",
    "coordinate_frame": {"anterior_is_negative_y": bool(anterior_sign < 0),
                         "toe_y_minus_ankle_y_m": round(toe_y - ankle_y, 4),
                         "anterior_sign": anterior_sign,
                         "flex_world_x_deg_sign": flex_x_deg_sign},
    "anny_native_local_bone": res,
    "interpretation": "Anny native local-bone +X rotation moves ankle posteriorly (flexion); -X moves it anteriorly (hyperextension).",
}
(OUT / "e7_pose_audit_native.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
