"""Pick a camera view from the real selection geometry.

A step already says what it wants: `FACE` names a world-space face through its
selection, `I`/`E` name the face being edited.  Until now the camera ignored that
and stayed on the course's global view, so a step that asks for the bottom face of
a cup was filmed from above — the text said "click the face below" while the face
was hidden behind the object.

This module derives the view from that same operation intent:

1. take the selected faces of the step, compute their area-weighted world normal
   and their sample points;
2. if the current view already faces the target and nothing occludes it, keep the
   camera still (no gratuitous movement);
3. otherwise score candidate (azimuth, elevation) pairs by front-facing margin,
   how many sample points are really visible (ray/triangle test) and how far the
   camera has to travel;
4. apply the winner to the step's `view` and give that turn a longer blend than
   the default for large swings;
5. put the course view back when the step stops being about a local patch — a
   whole-object step (`ALL`), or leaving edit mode.

No course-specific numbers: everything comes from the selection, the mesh and the
normal the step already declared.
"""
import json
import math
import os

import numpy as np

LOCAL_MAX = 0.5           # selection this large means "the object", not a patch
RESTORE_OPS = {'ALL'}
DEFAULT_BLEND = 0.38      # the player's historical camera blend, in seconds
MAX_BLEND = 1.4
FRONT_MIN = 0.30          # cos margin below this means "you are looking at the back"
KEEP_MARGIN = 0.12        # score gain needed before the camera is allowed to move
EPS = 0.995               # a ray landing this close to the sample point is not an occluder
AZ_STEPS = (-60, -40, -20, 0, 20, 40, 60)
EL_STEPS = (-55, -40, -25, -10, 10, 25, 40, 55)
OPS = ('FACE', 'I', 'E')


def matrix(rot):
    """Euler XYZ -> rotation matrix, same convention as film.matrix."""
    x, y, z = rot
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    return rz @ ry @ rx


def blend_for(delta):
    """Seconds a camera turn needs: short hops keep the old pace, big swings slow down."""
    return round(min(DEFAULT_BLEND + abs(delta) / 90.0 * 0.55, MAX_BLEND), 3)


def eye_vector(az_deg, el_deg):
    az, el = math.radians(az_deg), math.radians(el_deg)
    return np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])


def view_of(direction, fallback_az=0.0):
    """(azimuth, elevation) whose eye vector points along `direction`."""
    d = np.asarray(direction, dtype=float)
    d = d / max(np.linalg.norm(d), 1e-12)
    el = math.degrees(math.asin(max(-1.0, min(1.0, d[2]))))
    if math.hypot(d[0], d[1]) < 0.15:
        az = fallback_az + 30.0
    else:
        az = math.degrees(math.atan2(d[0], -d[1]))
    return az, max(-55.0, min(60.0, el))


def face_normal(points):
    """Newell normal of one polygon, oriented as its winding."""
    p = np.asarray(points, dtype=float)
    n = np.zeros(3)
    for a, b in zip(p, np.roll(p, -1, axis=0)):
        n += np.cross(a, b)
    length = np.linalg.norm(n)
    return n / length if length > 1e-12 else None


def sample_points(loops, limit=5, inset=0.15):
    """Centroid plus points pulled inside the face.

    The corners themselves are a bad visibility probe: a ray to a corner runs
    almost inside the neighbouring faces, so a face that is plainly visible reads
    as half hidden.  Pulling each sample a little towards the centroid removes
    that grazing self-intersection without weakening the occlusion test.
    """
    pts = np.vstack(loops)
    centre = pts.mean(axis=0)
    if len(pts) > limit - 1:
        step = max(1, len(pts) // (limit - 1))
        pts = pts[::step][:limit - 1]
    inner = centre + (pts - centre) * (1.0 - inset)
    return np.vstack([centre, inner])


def visible(origin, points, triangles):
    """Fraction of sample points with an unobstructed straight line to `origin`."""
    if not len(triangles):
        return 1.0
    v0 = triangles[:, 0]
    e1 = triangles[:, 1] - v0
    e2 = triangles[:, 2] - v0
    seen = 0
    for point in points:
        d = point - origin
        length = np.linalg.norm(d)
        if length < 1e-9:
            seen += 1
            continue
        d = d / length
        h = np.cross(d, e2)
        a = np.einsum('ij,ij->i', e1, h)
        ok = np.abs(a) > 1e-12
        inv = np.zeros_like(a)
        inv[ok] = 1.0 / a[ok]
        s = origin - v0
        u = inv * np.einsum('ij,ij->i', s, h)
        q = np.cross(s, e1)
        v = inv * (q @ d)
        t = inv * np.einsum('ij,ij->i', e2, q)
        hit = ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        hit &= (t > 1e-6) & (t < length * EPS - 1e-6)
        if not hit.any():
            seen += 1
    return seen / len(points)


def score_view(normal, points, triangles, centre, distance, az, el, current):
    eye = eye_vector(az, el)
    margin = float(np.dot(normal, eye))
    origin = centre + eye * distance
    seen = visible(origin, points, triangles)
    travel = max(abs(az - current[0]), abs(el - current[1]))
    return 2.0 * seen + margin - 0.6 * travel / 90.0, seen, margin


def choose_view(normal, points, triangles, centre, distance, current):
    """Return (az, el, why) — or current when the target is already clear."""
    base_az, base_el = view_of(normal, fallback_az=current[0])
    best = None
    for daz in AZ_STEPS:
        for el in EL_STEPS:
            az = base_az + daz
            score, seen, margin = score_view(normal, points, triangles, centre, distance,
                                             az, el, current)
            if best is None or score > best[0]:
                best = (score, az, el, seen, margin)
    now, seen_now, margin_now = score_view(normal, points, triangles, centre, distance,
                                           current[0], current[1], current)
    if margin_now >= FRONT_MIN and seen_now >= 0.999:
        return current[0], current[1], 'kept'
    if best[0] < now + KEEP_MARGIN:
        return current[0], current[1], 'kept'
    return best[1], best[2], f'seen={best[3]:.2f} margin={best[4]:.2f}'


def _triangles(snaps, pieces, index):
    """World triangles of the objects visible at step `index`."""
    rows = snaps[index + 1] if index + 1 < len(snaps) else snaps[-1]
    chunks = []
    for key, loc, rot, scale, _name in rows:
        verts, _edges, tris = pieces[key]
        world = (np.asarray(verts, dtype=float) * scale) @ np.asarray(matrix(rot)).T + loc
        if not len(tris):
            continue
        chunks.append(world[np.asarray(tris, dtype=int)])
    return np.vstack(chunks) if chunks else np.zeros((0, 3, 3))


def _selection(rec):
    """(world normal, sample points, centre, share of faces) of a step's selection."""
    if not rec or not rec.get('f') or not rec.get('sel') or not rec['sel'][2]:
        return None
    verts = np.asarray(rec['v'], dtype=float)
    loops, weighted = [], np.zeros(3)
    for face in rec['sel'][2]:
        idx = rec['f'][face]
        ring = verts[idx]
        loops.append(ring)
        n = face_normal(ring)
        if n is None:
            continue
        area = 0.0
        for a, b in zip(ring, np.roll(ring, -1, axis=0)):
            area += float(np.linalg.norm(np.cross(a - ring.mean(axis=0), b - ring.mean(axis=0))))
        weighted += n * area
    if not loops or not np.linalg.norm(weighted):
        return None
    normal = weighted / np.linalg.norm(weighted)
    points = sample_points(loops)
    total = len(rec.get('f') or [])
    frac = len(loops) / total if total else 1.0
    return normal, points, points[0], frac


def plan(steps, topo, snaps, pieces, home, distance):
    """Write `view`/`view_dur` on the steps that need a different camera. Returns what moved."""
    home = list(home)
    current = list(home)
    moved = {}

    def restore(step, i, reason):
        nonlocal current
        step['view'] = list(home)
        step['view_dur'] = blend_for(max(abs(home[0] - current[0]), abs(home[1] - current[1])))
        current = list(home)
        moved[i + 1] = reason

    for i, step in enumerate(steps):
        explicit = step.get('view')
        if explicit:
            current = list(explicit)
            continue
        if step['op'] in RESTORE_OPS:
            # Whole-object step: back out of any local detour.
            if current != home:
                restore(step, i, 'restore')
            continue
        if step['op'] not in OPS:
            # Leaving edit mode ends the local detour.
            if step['op'] == 'EXIT' and current != home:
                restore(step, i, 'restore')
            continue
        found = _selection(topo[i] if i < len(topo) else None)
        if not found:
            continue
        normal, points, centre, frac = found
        if frac >= LOCAL_MAX:
            # Whole-object selection: the learner is looking at the object, not a patch.
            if current != home:
                restore(step, i, 'restore')
            continue
        az, el, why = choose_view(normal, points, _triangles(snaps, pieces, i),
                                  centre, distance, current)
        if why == 'kept' and (az, el) == (current[0], current[1]):
            continue
        step['view'] = [round(az, 1), round(el, 1)]
        step['view_dur'] = blend_for(max(abs(az - current[0]), abs(el - current[1])))
        current = list(step['view'])
        moved[i + 1] = why
    return moved


def apply(workspace=None, enabled=None):
    """Plan the camera on the course currently being built."""
    if enabled is None:
        enabled = os.environ.get('MOTION_STUDIO_DIRECTOR', '1') != '0'
    if not enabled:
        return {}
    from scene import S, L, out
    base = workspace or out
    try:
        _meshes, snaps = json.loads((base / 'mesh.json').read_text(encoding='utf8'))
        wire = json.loads((base / 'wire.json').read_text(encoding='utf8'))
        topo = json.loads((base / 'topology.json').read_text(encoding='utf8'))
    except (OSError, ValueError):
        return {}
    extent = float(np.linalg.norm(np.ptp(np.vstack([v[0] for v in wire.values()]), axis=0))) \
        if wire else 1.0
    return plan(S, topo, snaps, wire, L.get('view') or [28, 18], max(extent * 1.6, 0.2))