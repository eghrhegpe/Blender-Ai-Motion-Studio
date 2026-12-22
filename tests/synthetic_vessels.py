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


# --------------------------------------------------- stress-vessel generators

def _tube(points, radii, segments=10):
    """Closed swept tube along a 3D polyline (used for handles and spouts)."""
    import math as _m
    from engine import geometry_math as _gm
    V, F, rings = [], [], []
    for idx, p in enumerate(points):
        if idx == 0:
            t = [points[1][k] - points[0][k] for k in range(3)]
        elif idx == len(points) - 1:
            t = [points[-1][k] - points[-2][k] for k in range(3)]
        else:
            t = [points[idx + 1][k] - points[idx - 1][k] for k in range(3)]
        ln = _m.sqrt(sum(x * x for x in t)) or 1.0
        t = [x / ln for x in t]
        ref = (0.0, 0.0, 1.0) if abs(t[2]) < 0.9 else (1.0, 0.0, 0.0)
        u = vg_normalize(_gm._cross(t, ref))
        v = vg_normalize(_gm._cross(t, u))
        r = radii[idx] if isinstance(radii, (list, tuple)) else radii
        ring = []
        for k in range(segments):
            th = 2.0 * _m.pi * k / segments
            q = [p[j] + r * (_m.cos(th) * u[j] + _m.sin(th) * v[j]) for j in range(3)]
            ring.append(len(V))
            V.append(tuple(q))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(segments):
            j = (k + 1) % segments
            F.append([a[k], a[j], b[j], b[k]])
    c0 = len(V)
    V.append(tuple(points[0]))
    for k in range(segments):
        j = (k + 1) % segments
        F.append([c0, rings[0][k], rings[0][j]])
    c1 = len(V)
    V.append(tuple(points[-1]))
    for k in range(segments):
        j = (k + 1) % segments
        F.append([c1, rings[-1][j], rings[-1][k]])
    if gs.signed_volume(V, F) < 0:
        F = [list(reversed(f)) for f in F]
    return V, F


def vg_normalize(v):
    ln = math.sqrt(sum(x * x for x in v))
    return tuple(x / ln for x in v) if ln > 1e-15 else (0.0, 0.0, 1.0)


def merge_meshes(*meshes):
    V, F = [], []
    for vs, fs in meshes:
        off = len(V)
        V.extend(vs)
        F.extend([[i + off for i in f] for f in fs])
    return V, F


def handle_path(R, zmid=0.5, reach=0.28, half_h=0.32, n=24):
    pts = []
    for i in range(n + 1):
        t = -math.pi / 2 + math.pi * i / n
        pts.append((R + reach * math.cos(t), 0.0, zmid + half_h * math.sin(t)))
    return pts


def rotate_y(V, degrees):
    th = math.radians(degrees)
    c, s = math.cos(th), math.sin(th)
    return [(x * c + z * s, y, -x * s + z * c) for x, y, z in V]


def _straight_body(R=0.5, wall=0.06, H=1.0, floor=0.08, segments=48,
                   scale_xy=(1.0, 1.0), tilt_deg=0.0):
    V, F = revolve_profile(straight_profile(R, wall, H, floor), segments, scale_xy)
    if tilt_deg:
        V = rotate_y(V, tilt_deg)
    total = len(F)
    seg = segments
    # bottom triangle fan + outer wall, then lip top, then inner wall + floor
    truth = {
        "outer": set(range(0, 2 * seg)),
        "rim": set(range(2 * seg, 3 * seg)),
        "inner": set(range(3 * seg, total)),
    }
    return V, F, truth


def _stress_teapot(segments=48):
    V, F, truth = _straight_body(R=0.46, wall=0.06, H=0.8, floor=0.08,
                                 segments=segments)
    h = _tube(handle_path(0.46, zmid=0.42, reach=0.26, half_h=0.26),
              0.045, 10)
    pts = [(0.48 + 0.38 * t, 0.0, 0.62 + 0.28 * t * t)
           for t in [i / 18 for i in range(19)]]
    sp = _tube(pts, [0.065 - 0.03 * i / 18 for i in range(19)], 10)
    V2, F2 = merge_meshes((V, F), h, sp)
    truth["outer"] |= set(range(len(F), len(F2)))
    return V2, F2, truth


def _stress_spout_vase(segments=48):
    V, F = revolve_profile([(0, 0), (0.36, 0), (0.36, 1.3), (0.30, 1.3),
                            (0.30, 0.08), (0, 0.08)], segments)
    truth = {"outer": set(range(0, 96)), "rim": set(range(96, 144)),
             "inner": set(range(144, 240))}
    h = _tube(handle_path(0.36, zmid=0.7, reach=0.22, half_h=0.33), 0.04, 10)
    pts = [(0.38 + 0.36 * t, 0.0, 1.05 + 0.28 * t * t)
           for t in [i / 18 for i in range(19)]]
    sp = _tube(pts, [0.055 - 0.025 * i / 18 for i in range(19)], 10)
    V2, F2 = merge_meshes((V, F), h, sp)
    truth["outer"] |= set(range(len(F), len(F2)))
    return V2, F2, truth


def _stress_handled_cup(segments=48, tilt_deg=0.0, big=False):
    R = 0.7 if big else 0.5
    H = 0.45 if big else 1.0
    V, F, truth = _straight_body(R=R, wall=0.06, H=H, floor=0.08,
                                 segments=segments, tilt_deg=tilt_deg)
    if big:
        pts = handle_path(R, zmid=0.25, reach=0.35, half_h=0.18)
        h = _tube(pts, 0.05, 10)
    else:
        pts = handle_path(R, zmid=0.5, reach=0.28, half_h=0.32)
        h = _tube(pts, 0.05, 10)
    V2, F2 = merge_meshes((V, F), h)
    truth["outer"] |= set(range(len(F), len(F2)))
    return V2, F2, truth


def _stress_flask(segments=48, tilt_deg=0.0, narrow=False):
    if narrow:
        prof = [(0, 0), (0.50, 0), (0.50, 0.55), (0.40, 0.72),
                (0.145, 0.88), (0.145, 1.18), (0.085, 1.18),
                (0.085, 0.88), (0.34, 0.70), (0.34, 0.06), (0, 0.06)]
    else:
        prof = [(0, 0), (0.52, 0), (0.52, 0.55), (0.42, 0.72),
                (0.17, 0.86), (0.17, 1.12), (0.115, 1.12),
                (0.115, 0.86), (0.36, 0.70), (0.36, 0.06), (0, 0.06)]
    V, F = revolve_profile(prof, segments)
    if tilt_deg:
        V = rotate_y(V, tilt_deg)
    seg = segments
    outer_n = 5 * seg
    rim_n = seg
    inner_n = 4 * seg
    truth = {
        "outer": set(range(0, outer_n)),
        "rim": set(range(outer_n, outer_n + rim_n)),
        "inner": set(range(outer_n + rim_n, outer_n + rim_n + inner_n)),
    }
    return V, F, truth


def _stress_deep(segments=48, tilt_deg=0.0):
    V, F, truth = _straight_body(R=0.32, wall=0.055, H=2.2, floor=0.08,
                                 segments=segments, tilt_deg=tilt_deg)
    return V, F, truth


def _stress_deep_narrow(segments=48, tilt_deg=0.0):
    V, F, truth = _straight_body(R=0.24, wall=0.05, H=2.4, floor=0.08,
                                 segments=segments, tilt_deg=tilt_deg)
    return V, F, truth


def _stress_occluded_rolled(segments=48, tilt_deg=0.0):
    R, wall, H, floor = 0.46, 0.06, 1.5, 0.08
    prof = [(0, 0), (R, 0), (R, H - 0.10), (R + 0.035, H - 0.06),
            (R + 0.05, H - 0.01), (R + 0.035, H + 0.035), (R - 0.01, H + 0.05),
            (R - wall, H + 0.025), (R - wall, floor), (0, floor)]
    V, F = revolve_profile(prof, segments)
    # A small inward lip baffle ring is represented by the rolled lip itself;
    # tilting removes the world-z band shortcut and forces visibility fallback.
    if tilt_deg:
        V = rotate_y(V, tilt_deg)
    seg = segments
    truth = {
        "outer": set(range(0, 5 * seg)),
        "rim": set(range(5 * seg, 7 * seg)),
        "inner": set(range(7 * seg, 9 * seg)),
    }
    return V, F, truth


def _stress_compound(kind, segments=48):
    if kind == "oval_tilted":
        return _straight_body(R=0.5, wall=0.06, H=1.0, floor=0.08,
                              segments=segments, scale_xy=(1.18, 0.82),
                              tilt_deg=18.0)
    wave = 0.06
    ellipse = (1.12, 0.88)
    tilt = 15.0
    if kind == "compound_extreme":
        wave = 0.085
        ellipse = (1.22, 0.80)
        tilt = 20.0
    R, wall, H, floor = 0.5, 0.06, 1.0, 0.08
    prof = [(0, 0), (R, 0), (R, H - 0.10), (R + 0.035, H - 0.06),
            (R + 0.05, H - 0.01), (R + 0.035, H + 0.035), (R - 0.01, H + 0.05),
            (R - wall, H + 0.025), (R - wall, floor), (0, floor)]
    V, F = revolve_profile(prof, segments)
    V2 = []
    for x, y, z in V:
        th = math.atan2(y, x)
        zz = z + (wave * math.cos(2.0 * th) if z > 0.35 else 0.0)
        V2.append((x * ellipse[0], y * ellipse[1], zz))
    V2 = rotate_y(V2, tilt)
    seg = segments
    truth = {
        "outer": set(range(0, 5 * seg)),
        "rim": set(range(5 * seg, 7 * seg)),
        "inner": set(range(7 * seg, 9 * seg)),
    }
    if kind == "wave_roll_handle":
        h = _tube(handle_path(0.5, zmid=0.55, reach=0.28, half_h=0.32), 0.05, 10)
        V3, F3 = merge_meshes((V2, F), h)
        truth["outer"] |= set(range(len(F), len(F3)))
        return V3, F3, truth
    return V2, F, truth


def make_stress_vessel(kind, segments=48):
    """Return (vertices, faces, truth) for the A/B/C stress suite."""
    if kind == "handled_cup":
        return _stress_handled_cup(segments)
    if kind == "tilted_handled":
        return _stress_handled_cup(segments, tilt_deg=16.0)
    if kind == "big_handle_bowl":
        return _stress_handled_cup(segments, big=True)
    if kind == "tilted_big_handle_bowl":
        return _stress_handled_cup(segments, tilt_deg=12.0, big=True)
    if kind == "teapot":
        return _stress_teapot(segments)
    if kind == "spout_vase":
        return _stress_spout_vase(segments)
    if kind == "flask":
        return _stress_flask(segments)
    if kind == "flask_tilt":
        return _stress_flask(segments, tilt_deg=18.0)
    if kind == "narrow_flask":
        return _stress_flask(segments, narrow=True)
    if kind == "narrow_flask_tilt":
        return _stress_flask(segments, narrow=True, tilt_deg=18.0)
    if kind == "deep":
        return _stress_deep(segments)
    if kind == "deep_tilt":
        return _stress_deep(segments, tilt_deg=15.0)
    if kind == "deep_narrow_tilt":
        return _stress_deep_narrow(segments, tilt_deg=12.0)
    if kind == "occluded_rolled_tilt":
        return _stress_occluded_rolled(segments, tilt_deg=14.0)
    if kind in ("oval_tilted", "rolled_wavy_tilted", "compound_extreme",
                "wave_roll_handle"):
        return _stress_compound(kind, segments)
    raise ValueError(kind)


def stress_axis(kind):
    """Expected mouth axis for a stress vessel."""
    tilt = {
        "tilted_handled": 16.0, "tilted_big_handle_bowl": 12.0,
        "flask_tilt": 18.0, "narrow_flask_tilt": 18.0, "deep_tilt": 15.0,
        "deep_narrow_tilt": 12.0, "occluded_rolled_tilt": 14.0,
        "oval_tilted": 18.0, "rolled_wavy_tilted": 15.0,
        "compound_extreme": 20.0, "wave_roll_handle": 15.0,
    }.get(kind, 0.0)
    th = math.radians(tilt)
    return (math.sin(th), 0.0, math.cos(th))
