"""Pick a camera view, and a click point, from the real selection geometry.

A step already says what it wants: `FACE` names a world-space face through its
selection, `I`/`E` name the face being edited.  Until now the camera ignored that
and stayed on the course's global view, so a step that asks for the bottom face of
a cup was filmed from above — the text said "click the face below" while the face
was hidden behind the object.

Everything here works in the renderer's own projection model: `film.camera()`
gives an orthonormal (right, up, eye) frame and `film.layout()` projects with
``screen = origin + zoom * (p·right, -p·up)`` — an orthographic view, so sight
lines are parallel to ``eye`` and nearer geometry has a larger ``p·eye``.  The
visibility test below projects triangles into that basis and compares depths,
instead of inventing a perspective eye point of its own.

Pipeline:

1. take the selected faces, find their real triangles (the exporter writes
   Blender's own triangulation), and sample points *inside* those triangles with
   an area-weighted budget — a concave or disjoint selection never produces a
   sample off the surface;
2. if the current view already faces the target and nothing occludes it, keep the
   camera still (no gratuitous movement);
3. otherwise score candidate (azimuth, elevation) pairs by front-facing margin,
   how many samples are really visible and how far the camera turns — the turn is
   the spherical angle between the two eye directions, so 179° → -179° is 2°;
4. write the winner to the step's `view` and give the turn a blend length that
   grows with that angle;
5. put the course view back when the step stops being about a local patch — a
   whole-object step (`ALL`), leaving edit mode, or a selection covering half the
   faces.

The same sampling and occlusion code answers "where should the mouse click"
(`safe_point`): inside the target's visible area, as far from its outline as the
candidates allow, so a click lands where the face really is.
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
SAMPLE_BUDGET = 8         # visibility probes spread over the selected faces
AZ_STEPS = (-60, -40, -20, 0, 20, 40, 60)
# 75/85/90 are for cavities: a box, sink or cup floor is only fully exposed from
# almost straight above, and -75/-85/-90 likewise for a shelf's underside.
EL_STEPS = (-90, -85, -75, -55, -40, -25, -10, 10, 25, 40, 60, 75, 85, 90)
STEEP = 85.0              # at or past this the azimuth only spins the picture
OPS = ('FACE', 'I', 'E')


def matrix(rot):
    """Euler XYZ -> rotation matrix, same convention as film.matrix."""
    x, y, z = rot
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    return rz @ ry @ rx


def basis(az_deg, el_deg):
    """(right, up, eye) for one view — the same frame film.camera() builds."""
    az, el = math.radians(az_deg), math.radians(el_deg)
    c, s, h, g = math.cos(az), math.sin(az), math.sin(el), math.cos(el)
    return (np.array([c, s, 0.]),
            np.array([-s * h, c * h, g]),
            np.array([s * g, -c * g, h]))


def eye_vector(az_deg, el_deg):
    return basis(az_deg, el_deg)[2]


def turn_between(first, second):
    """Spherical angle in degrees between two views (shortest way round)."""
    a = eye_vector(*first)
    b = eye_vector(*second)
    return math.degrees(math.acos(float(np.clip(np.dot(a, b), -1.0, 1.0))))


def blend_for(turn):
    """Seconds a camera turn needs: short hops keep the old pace, big swings slow down."""
    return round(min(DEFAULT_BLEND + abs(turn) / 90.0 * 0.55, MAX_BLEND), 3)


def view_of(direction, fallback_az=0.0):
    """(azimuth, elevation) whose eye vector points along `direction`."""
    d = np.asarray(direction, dtype=float)
    d = d / max(np.linalg.norm(d), 1e-12)
    el = math.degrees(math.asin(max(-1.0, min(1.0, d[2]))))
    if math.hypot(d[0], d[1]) < 0.15:
        az = fallback_az + 30.0
    else:
        az = math.degrees(math.atan2(d[0], -d[1]))
    return az, max(-90.0, min(90.0, el))


def face_normal(points):
    """Newell normal of one polygon, oriented as its winding."""
    p = np.asarray(points, dtype=float)
    n = np.zeros(3)
    for a, b in zip(p, np.roll(p, -1, axis=0)):
        n += np.cross(a, b)
    length = np.linalg.norm(n)
    return n / length if length > 1e-12 else None


def face_triangles(rec, face):
    """Triangles of one face: the exporter's triangulation when it is there.

    The exporter writes Blender's own triangulation, which is the only correct one
    for a concave polygon.  When it is missing we fan the loop, then drop any piece
    whose centroid falls outside the outline — a fan across a concave corner would
    otherwise put samples in thin air.
    """
    idx = rec['f'][face]
    loop = set(idx)
    flat = rec.get('triangles') or []
    own = [flat[k:k + 3] for k in range(0, len(flat) - 2, 3)
           if loop.issuperset(flat[k:k + 3])]
    if own:
        return own
    fanned = [[idx[0], idx[k], idx[k + 1]] for k in range(1, len(idx) - 1)]
    verts = np.asarray(rec['v'], dtype=float)
    ring = verts[idx][:, :3]
    normal = face_normal(ring)
    if normal is None:
        return fanned
    frame = planar_frame(normal)
    poly = ring @ frame.T
    ears = _ear_clip([(float(p[0]), float(p[1])) for p in poly])
    if ears:
        return [[idx[a], idx[b], idx[c]] for a, b, c in ears]
    # Self-intersecting or otherwise not simple: the fan is all that is left.
    return fanned


def _ear_clip(poly):
    """Triangulate a simple 2D polygon by ear clipping; [] when it is not simple.

    A fan plus "centroid inside" is not enough: an L or U outline can pass the
    centroid test while the fan triangle still covers the notch.  Ear clipping
    refuses ears that swallow another vertex, so every output triangle is inside.
    """
    n = len(poly)
    if n < 3:
        return []
    corners = list(range(n))
    area = sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1]
               for i in range(n))
    if area < 0:
        corners.reverse()
    out = []
    for _ in range(n * n):
        if len(corners) < 3:
            break
        if len(corners) == 3:
            out.append(list(corners))
            return out
        for k in range(len(corners)):
            i0, i1, i2 = corners[k - 1], corners[k], corners[(k + 1) % len(corners)]
            a, b, c = poly[i0], poly[i1], poly[i2]
            if _cross2(a, b, c) <= 1e-12:
                continue
            if any(_in_tri2(poly[j], a, b, c) for j in corners if j not in (i0, i1, i2)):
                continue
            out.append([i0, i1, i2])
            corners.pop(k)
            break
        else:
            return []
    return out


def _cross2(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _in_tri2(p, a, b, c):
    """True when p is inside the ear or on its boundary — both must block the clip.

    A reflex vertex sitting exactly on the candidate diagonal means that diagonal
    cuts through the outline, which is the L/U case this replaces.
    """
    return (_cross2(a, b, p) >= -1e-12 and _cross2(b, c, p) >= -1e-12
            and _cross2(c, a, p) >= -1e-12)


def planar_frame(normal):
    """Two orthonormal in-plane axes for a normal."""
    n = np.asarray(normal, dtype=float)
    helper = np.array([0., 0., 1.]) if abs(n[2]) < 0.9 else np.array([1., 0., 0.])
    a = np.cross(n, helper)
    a = a / np.linalg.norm(a)
    b = np.cross(n, a)
    return np.array([a, b])


def _inside_polygon(poly, point):
    """Even-odd containment for a projected polygon."""
    x, y = float(point[0]), float(point[1])
    inside = False
    for (x1, y1), (x2, y2) in zip(poly, np.roll(poly, -1, axis=0)):
        if (y1 > y) != (y2 > y):
            xc = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xc:
                inside = not inside
    return inside


def _triangle_area(verts, tri):
    a, b, c = verts[tri[0]], verts[tri[1]], verts[tri[2]]
    return 0.5 * float(np.linalg.norm(np.cross(b - a, c - a)))


def _inside_points(verts, tri, steps=3):
    """Grid points strictly inside one triangle, kept off its edges."""
    a, b, c = verts[tri[0]], verts[tri[1]], verts[tri[2]]
    pts = []
    for i in range(1, steps + 1):
        for j in range(1, steps + 2 - i):
            k = steps + 1 - i - j
            if k < 1:
                continue
            pts.append((a * i + b * j + c * k) / (steps + 1))
    return pts


def samples(rec, faces, budget=SAMPLE_BUDGET):
    """Points inside the selected faces: area-weighted, never more than `budget`."""
    verts = np.asarray(rec['v'], dtype=float)
    tris, areas = [], []
    for face in faces:
        for tri in face_triangles(rec, face):
            tris.append(tri)
            areas.append(_triangle_area(verts, tri))
    if not tris:
        return []
    areas = np.asarray(areas, dtype=float)
    total = float(areas.sum())
    weights = areas / total if total > 0 else np.full(len(tris), 1.0 / len(tris))
    out = []
    for k, n in enumerate(_allocate(weights, max(1, int(budget)))):
        if n <= 0:
            continue
        inside = _inside_points(verts, tris[k])
        if not inside:
            inside = [verts[tris[k]].mean(axis=0)]
        if n >= len(inside):
            out.extend(inside)
        else:
            step = len(inside) / n
            out.extend(inside[int(j * step)] for j in range(n))
    return out


def _allocate(weights, budget):
    """Largest-remainder split of `budget` over triangles; the total is the cap."""
    raw = np.asarray(weights, dtype=float) * budget
    base = np.floor(raw).astype(int)
    left = budget - int(base.sum())
    if left > 0:
        order = np.argsort(-(raw - base), kind='stable')
        base[order[:left]] += 1
    return base


def camera_frame(eye):
    """(right, up) for an eye direction — matches film.camera()'s roll-free frame."""
    right = np.cross(eye, np.array([0., 0., 1.]))
    if np.linalg.norm(right) < 1e-6:
        right = np.array([1., 0., 0.])
    right = right / np.linalg.norm(right)
    up = np.cross(eye, right)
    return right, up


class OrthographicDepthQuery:
    """Shared renderer-axis depth query. Each triangle is the actual world
    surface; near means larger p·eye, as in the existing director.
    """
    def __init__(self, triangles, eye):
        right, up = camera_frame(eye)
        self.frame = np.array([right, up, eye])
        tri = np.asarray(triangles, dtype=float).reshape(-1, 3, 3) @ self.frame.T
        self.a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
        self.v0, self.v1 = b-self.a, c-self.a
        den = self.v0[:, 0]*self.v1[:, 1]-self.v1[:, 0]*self.v0[:, 1]
        self.ok = np.abs(den)>1e-14
        self.inv = np.zeros_like(den)
        self.inv[self.ok] = 1.0/den[self.ok]

    def depths(self, point):
        p = self.frame @ np.asarray(point, dtype=float)[:3]
        v2x, v2y = p[0]-self.a[:,0], p[1]-self.a[:,1]
        u = (v2x*self.v1[:,1]-self.v1[:,0]*v2y)*self.inv
        v = (self.v0[:,0]*v2y-v2x*self.v0[:,1])*self.inv
        inside = self.ok & (u>=-1e-9) & (v>=-1e-9) & (u+v<=1+1e-9)
        indices = np.flatnonzero(inside)
        depths = self.a[indices,2] + u[indices]*self.v0[indices,2] + v[indices]*self.v1[indices,2]
        return p[2], indices, depths

    def first_surface(self, point, owners, expected_owner, eps):
        """Strict surface evidence: a miss, nearer surface, or coincident
        bystander never certifies an active-object detail point.
        """
        pz, indices, depths = self.depths(point)
        if not len(indices):
            return dict(status='miss', depthResidualM=None, owners=[])
        nearest = float(depths.max())
        hit = sorted(set(map(int, np.asarray(owners)[indices[depths>=nearest-eps]])))
        residual = nearest-float(pz)
        return dict(status='visible' if hit==[expected_owner] and abs(residual)<=eps else 'wrong-first-surface',
                    depthResidualM=residual, owners=hit)


def visible(points, triangles, eye, eps):
    """Fraction of sample points the camera can see, tested in the orthographic frame.

    A point is hidden when a nearer triangle covers the same screen spot: with
    parallel sight lines along `eye`, "nearer" is simply a larger ``p·eye``.
    """
    if not len(triangles) or not len(points):
        return 1.0
    right, up = camera_frame(eye)
    frame = np.array([right, up, eye])
    tri = np.asarray(triangles, dtype=float) @ frame.T
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    v0 = b - a
    v1 = c - a
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    ok = np.abs(den) > 1e-14
    inv = np.zeros_like(den)
    inv[ok] = 1.0 / den[ok]
    seen = 0
    for point in points:
        p = frame @ np.asarray(point, dtype=float)[:3]
        v2x = p[0] - a[:, 0]
        v2y = p[1] - a[:, 1]
        u = (v2x * v1[:, 1] - v1[:, 0] * v2y) * inv
        v = (v0[:, 0] * v2y - v2x * v0[:, 1]) * inv
        inside = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        if not inside.any():
            seen += 1
            continue
        depth = a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2])
        if not (inside & (depth > p[2] + eps)).any():
            seen += 1
    return seen / len(points)


def score_view(normal, points, triangles, az, el, current, eps):
    eye = eye_vector(az, el)
    margin = float(np.dot(normal, eye))
    seen = visible(points, triangles, eye, eps)
    # Facing the face squarely only has to clear FRONT_MIN; past that a bigger
    # margin should not buy a steeper camera on its own, or a flat lid and the
    # object's silhouette end up fighting each other.
    facing = min(margin, FRONT_MIN + 0.30)
    return 2.0 * seen + facing - 0.6 * turn_between((az, el), current) / 90.0, seen, margin


def choose_view(normal, points, triangles, current, eps):
    """Return (az, el, why) — or current when the target is already clear."""
    now, seen_now, margin_now = score_view(normal, points, triangles, current[0], current[1],
                                           current, eps)
    if margin_now >= FRONT_MIN and seen_now >= 0.999:
        return current[0], current[1], 'kept'
    base_az, _base_el = view_of(normal, fallback_az=current[0])
    best = (now, current[0], current[1], seen_now, margin_now)
    for el in EL_STEPS:
        # Past STEEP the azimuth only spins the picture, so one az is enough.
        for daz in ((0.0,) if abs(el) >= STEEP else AZ_STEPS):
            az = base_az + daz
            score, seen, margin = score_view(normal, points, triangles, az, el, current, eps)
            if score > best[0]:
                best = (score, az, el, seen, margin)
    if best[0] < now + KEEP_MARGIN:
        return current[0], current[1], 'kept'
    return best[1], best[2], f'seen={best[3]:.2f} margin={best[4]:.2f}'


def _triangles(snaps, pieces, index):
    """World triangles of the objects visible at step `index`."""
    rows = snaps[index + 1] if index + 1 < len(snaps) else snaps[-1]
    chunks = []
    for key, loc, rot, scale, _name in rows:
        verts, _edges, tris = pieces[key]
        if not len(tris):
            continue
        world = (np.asarray(verts, dtype=float) * scale) @ np.asarray(matrix(rot)).T + loc
        chunks.append(world[np.asarray([list(t[:3]) for t in tris], dtype=int)])
    return np.vstack(chunks) if chunks else np.zeros((0, 3, 3))


def _polygon_area(ring):
    p = np.asarray(ring, dtype=float)
    c = p.mean(axis=0)
    area = 0.0
    for a, b in zip(p, np.roll(p, -1, axis=0)):
        area += float(np.linalg.norm(np.cross(a - c, b - c)))
    return area


def _selection(rec):
    """(world normal, sample points, share of faces) of a step's selection."""
    if not rec or not rec.get('f') or not rec.get('sel') or not rec['sel'][2]:
        return None
    verts = np.asarray(rec['v'], dtype=float)
    loops, weighted = [], np.zeros(3)
    for face in rec['sel'][2]:
        ring = verts[rec['f'][face]]
        loops.append(ring)
        n = face_normal(ring)
        if n is None:
            continue
        weighted += n * _polygon_area(ring)
    if not loops or not np.linalg.norm(weighted):
        return None
    points = samples(rec, rec['sel'][2])
    if not points:
        return None
    total = len(rec['f'])
    return weighted / np.linalg.norm(weighted), points, len(loops) / total if total else 1.0


def plan(steps, topo, snaps, pieces, home, extent):
    """Write `view`/`view_dur` on the steps that need a different camera. Returns what moved."""
    home = list(home)
    current = list(home)
    moved = {}
    eps = max(1e-6, 1e-5 * float(extent))

    def restore(step, i):
        nonlocal current
        step['view'] = list(home)
        step['view_dur'] = blend_for(turn_between(current, home))
        current = list(home)
        moved[i + 1] = 'restore'

    for i, step in enumerate(steps):
        explicit = step.get('view')
        if explicit:
            current = list(explicit)
            continue
        if step['op'] in RESTORE_OPS:
            # Whole-object step: back out of any local detour.
            if current != home:
                restore(step, i)
            continue
        if step['op'] not in OPS:
            # Leaving edit mode ends the local detour.
            if step['op'] == 'EXIT' and current != home:
                restore(step, i)
            continue
        found = _selection(topo[i] if i < len(topo) else None)
        if not found:
            continue
        normal, points, frac = found
        if frac >= LOCAL_MAX:
            # Whole-object selection: the learner is looking at the object, not a patch.
            if current != home:
                restore(step, i)
            continue
        az, el, why = choose_view(normal, points, _triangles(snaps, pieces, i), current, eps)
        if why == 'kept':
            continue
        step['view'] = [round(az, 1), round(el, 1)]
        step['view_dur'] = blend_for(turn_between(current, [az, el]))
        current = list(step['view'])
        moved[i + 1] = why
    return moved


_SCENE = None             # (snaps, pieces) of the course being built, set by apply()


def scene_triangles(index):
    """Every object's triangles at one step — the set the director itself used."""
    if _SCENE is None:
        return None
    snaps, pieces = _SCENE
    return _triangles(snaps, pieces, index)


def safe_point(rec, eye, triangles, eps):
    """World point to click: visible, and as far from the face outline as candidates allow.

    `triangles` must be the whole scene, not just the target object: a hand, a
    lid or the other shoe can sit in front of the face being taught.

    ``argmax d(p, dM)`` over a barycentric candidate grid approximates the centre
    of the visible region without a distance transform or an extra render pass.
    """
    if not rec or not rec.get('sel') or not rec['sel'][2]:
        return None
    faces = rec['sel'][2]
    verts = np.asarray(rec['v'], dtype=float)
    right, up = camera_frame(np.asarray(eye, dtype=float))
    candidates = samples(rec, faces, budget=24)
    if not candidates:
        return None
    edges = []
    for face in faces:
        ring = verts[rec['f'][face]]
        for a, b in zip(ring, np.roll(ring, -1, axis=0)):
            edges.append((a, b))
    seg_a = np.array([e[0][:3] for e in edges]) @ np.array([right, up]).T
    seg_b = np.array([e[1][:3] for e in edges]) @ np.array([right, up]).T
    best = None
    for point in candidates:
        if visible([point], triangles, eye, eps) < 0.999:
            continue
        p = np.array([point[:3] @ right, point[:3] @ up])
        score = min(_distance_to_segments(p, seg_a, seg_b), 60.0)
        if best is None or score > best[0]:
            best = (score, np.asarray(point, dtype=float))
    return None if best is None else best[1]


def _distance_to_segments(p, seg_a, seg_b):
    d = seg_b - seg_a
    denom = np.einsum('ij,ij->i', d, d)
    denom[denom < 1e-18] = 1e-18
    t = np.clip(np.einsum('ij,ij->i', d, p - seg_a) / denom, 0.0, 1.0)
    foot = seg_a + d * t[:, None]
    return float(np.min(np.linalg.norm(foot - p, axis=1)))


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
    global _SCENE
    _SCENE = (snaps, wire)
    return plan(S, topo, snaps, wire, L.get('view') or [28, 18], extent)