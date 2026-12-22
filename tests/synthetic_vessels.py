"""Synthetic thick-walled open vessels for rim-classification experiments."""
import math

from engine import geometry_structure as gs


def revolve_profile(profile, segments=64, scale_xy=(1.0, 1.0)):
    """Revolve a profile from bottom centre over the outer skin, lip and inner skin.

    ``profile`` is a list of (r, z) points: start and end at r=0 (bottom and
    cavity floor centres).  Returns a closed, consistently oriented polygon mesh.
    """
    V, F = [], []
    rings = []  # per profile point: list of vertex ids or a single centre id
    for r, z in profile:
        if r <= 1e-9:
            rings.append([len(V)])
            V.append((0.0, 0.0, z))
        else:
            ids = []
            for k in range(segments):
                th = 2.0 * math.pi * k / segments
                ids.append(len(V))
                V.append((r * math.cos(th) * scale_xy[0], r * math.sin(th) * scale_xy[1], z))
            rings.append(ids)
    for p in range(len(profile) - 1):
        a, b = rings[p], rings[p + 1]
        if len(a) == 1 and len(b) == 1:
            continue
        for k in range(segments):
            j = (k + 1) % segments
            if len(a) == 1:
                F.append([a[0], b[j], b[k]])
            elif len(b) == 1:
                F.append([a[k], a[j], b[0]])
            else:
                F.append([a[k], a[j], b[j], b[k]])
    # Ensure outward orientation via positive signed volume.
    if gs.signed_volume(V, F) < 0:
        F = [list(reversed(f)) for f in F]
    return V, F


def straight_profile(R=0.5, wall=0.06, H=1.0, floor=0.08):
    return [(0.0, 0.0), (R, 0.0), (R, H), (R - wall, H), (R - wall, floor), (0.0, floor)]


def make_cup(kind="straight", segments=48):
    if kind == "rolled":
        R, wall, H, floor = 0.5, 0.06, 1.0, 0.08
        prof = [(0.0, 0.0), (R, 0.0), (R, H - 0.10), (R + 0.035, H - 0.06),
                (R + 0.05, H - 0.01), (R + 0.035, H + 0.035), (R - 0.01, H + 0.05),
                (R - wall, H + 0.025), (R - wall, floor), (0.0, floor)]
        return revolve_profile(prof, segments)
    V, F = revolve_profile(straight_profile(), segments)
    if kind == "straight":
        return V, F
    if kind == "tilted":
        th = math.radians(18.0)
        c, s = math.cos(th), math.sin(th)
        # Rotate about +Y: local +Z mouth axis maps to (sin th, 0, cos th).
        V2 = [(x * c + z * s, y, -x * s + z * c) for x, y, z in V]
        return V2, F
    if kind == "wavy":
        # Non-axisymmetric mouth: oval cross-section + 2-lobe wavy upper rim.
        V2 = []
        for x, y, z in V:
            th = math.atan2(y, x)
            zz = z + (0.07 * math.cos(2.0 * th) if z > 0.35 else 0.0)
            V2.append((x * 1.18, y * 0.82, zz))
        return V2, F
    raise ValueError(kind)


def cup_axis(kind):
    if kind == "tilted":
        th = math.radians(18.0)
        return (math.sin(th), 0.0, math.cos(th))
    return (0.0, 0.0, 1.0)
