"""Analytic SDF leg model: ellipsoids + tapered capsules + polynomial smooth-union.

Single source for the voxel/SDF body route experiment (see docs/BODY-SDF-EXPERIMENT.md).
Everything is torch float32 so the same evaluator serves one-shot evaluation (B)
and gradient-based fitting against a reference mesh (C).
"""
import torch

F32 = torch.float32


def _v(x):
    if isinstance(x, (list, tuple)):
        return torch.stack([_v(i) for i in x])  # keeps autograd through param views
    return torch.as_tensor(x, dtype=F32)


def sd_sphere(p, c, r):
    return torch.linalg.norm(p - c, dim=-1) - r


def sd_ellipsoid(p, c, radii):
    """iq's approximate ellipsoid distance (good gradient, small bias)."""
    radii = torch.as_tensor(radii, dtype=F32).clamp_min(1e-6)
    q = (p - c) / radii
    k0 = torch.linalg.norm(q, dim=-1)
    k1 = torch.linalg.norm(q / radii, dim=-1).clamp_min(1e-9)
    inside = (k0 - 1.0) * radii.min()          # iq's branch: exact-depth proxy at centre
    outside = k0 * (k0 - 1.0) / k1
    return torch.where(k0 < 1.0, inside, outside)


def sd_round_cone(p, a, b, r1, r2):
    """Exact round-cone SDF (Inigo Quilez): capsule with linearly varying radius."""
    a = torch.as_tensor(a, dtype=F32)
    b = torch.as_tensor(b, dtype=F32)
    r1 = torch.as_tensor(r1, dtype=F32)
    r2 = torch.as_tensor(r2, dtype=F32)
    ba = b - a
    l2 = (ba * ba).sum().clamp_min(1e-12)
    rr = r1 - r2
    a2 = l2 - rr * rr
    il2 = 1.0 / l2
    pa = p - a
    y = (pa * ba).sum(-1)
    z = y - l2
    w = pa * l2 - ba * y.unsqueeze(-1)
    x2 = (w * w).sum(-1)
    y2 = y * y * l2
    z2 = z * z * l2
    k = torch.sign(rr) * rr * rr * x2
    d_end = torch.sqrt((x2 + z2).clamp_min(1e-12)) * il2 - r2
    d_start = torch.sqrt((x2 + y2).clamp_min(1e-12)) * il2 - r1
    d_mid = (torch.sqrt((x2 * a2 * il2).clamp_min(1e-12)) + y * rr) * il2 - r1
    out = torch.where(torch.sign(z) * a2 * z2 > k, d_end,
                      torch.where(torch.sign(y) * a2 * y2 < k, d_start, d_mid))
    return out


def smin(a, b, k):
    """Polynomial smooth minimum; k -> 0 degenerates to hard union."""
    if k <= 0:
        return torch.minimum(a, b)
    h = torch.clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b * (1 - h) + a * h - k * h * (1 - h)


# Parameter layout for a single (right) leg, in reference-mesh coordinates (metres, Z up,
# -Y forward). 25 scalars; all radii are clamped to RADIUS_RANGE by LegSDF.clamp_.
PARAM_NAMES = [
    "hip_x", "hip_y", "hip_z", "hip_r",
    "knee_x", "knee_y", "knee_z", "knee_r",
    "ankle_x", "ankle_y", "ankle_z", "ankle_r",
    "calf_x", "calf_y", "calf_z", "calf_rx", "calf_ry", "calf_rz",
    "foot_x", "foot_y", "foot_z", "foot_rx", "foot_ry", "foot_rz",
    "foot_pitch",
]

# One-shot prior written from anatomy alone (no GT fitting): crotch at hip_r below the
# top cut, knee at ~28% of leg length from the ground, ankle at ~5%.
PRIOR = {
    "hip_x": 0.100, "hip_y": -0.015, "hip_z": -0.060, "hip_r": 0.080,
    "knee_x": 0.145, "knee_y": -0.020, "knee_z": -0.455, "knee_r": 0.056,
    "ankle_x": 0.175, "ankle_y": 0.000, "ankle_z": -0.800, "ankle_r": 0.034,
    "calf_x": 0.146, "calf_y": 0.012, "calf_z": -0.585, "calf_rx": 0.046, "calf_ry": 0.056, "calf_rz": 0.095,
    "foot_x": 0.182, "foot_y": -0.065, "foot_z": -0.842, "foot_rx": 0.044, "foot_ry": 0.120, "foot_rz": 0.024,
    "foot_pitch": 0.0,
}

RADIUS_RANGE = (0.012, 0.11)
SMOOTH_K = 0.035


class LegSDF:
    def __init__(self, values=None):
        v = dict(PRIOR)
        if values is not None:
            if isinstance(values, dict):
                v.update(values)
            else:
                v.update(dict(zip(PARAM_NAMES, [float(x) for x in values])))
        self.v = v

    def vector(self):
        return [float(self.v[k]) for k in PARAM_NAMES]

    def from_vector(self, vec):
        vals = vec.detach().numpy() if hasattr(vec, "detach") else vec
        return LegSDF({k: float(x) for k, x in zip(PARAM_NAMES, vals)})

    def clamp_(self):
        lo, hi = RADIUS_RANGE
        for k in PARAM_NAMES:
            if k.endswith("_r") or "_r" in k:
                self.v[k] = min(max(self.v[k], lo), hi)
        return self

    def sdf(self, p):
        """p: (N,3) tensor -> (N,) signed distance (negative inside)."""
        g = {k: _v(self.v[k]) for k in PARAM_NAMES}
        hip = _v([self.v["hip_x"], self.v["hip_y"], self.v["hip_z"]])
        knee = _v([self.v["knee_x"], self.v["knee_y"], self.v["knee_z"]])
        ankle = _v([self.v["ankle_x"], self.v["ankle_y"], self.v["ankle_z"]])
        calf_c = _v([self.v["calf_x"], self.v["calf_y"], self.v["calf_z"]])
        foot_c = _v([self.v["foot_x"], self.v["foot_y"], self.v["foot_z"]])
        calf_r = _v([self.v["calf_rx"], self.v["calf_ry"], self.v["calf_rz"]])
        foot_r = _v([self.v["foot_rx"], self.v["foot_ry"], self.v["foot_rz"]])
        d_thigh = sd_round_cone(p, hip, knee, g["hip_r"], g["knee_r"])
        d_calf = sd_round_cone(p, knee, ankle, g["knee_r"], g["ankle_r"])
        p_foot_local = p - foot_c
        ang = g["foot_pitch"]
        ca, sa = torch.cos(ang), torch.sin(ang)
        x = p_foot_local[:, 0] * ca + p_foot_local[:, 2] * sa
        z = -p_foot_local[:, 0] * sa + p_foot_local[:, 2] * ca
        p_foot_local = torch.stack([x, p_foot_local[:, 1], z], dim=-1)
        d_foot = sd_ellipsoid(p_foot_local + foot_c, foot_c, foot_r)
        d_calf_muscle = sd_ellipsoid(p, calf_c, calf_r)
        d = smin(d_thigh, d_calf, SMOOTH_K)
        d = smin(d, d_calf_muscle, SMOOTH_K)
        d = smin(d, d_foot, SMOOTH_K * 0.6)
        return d