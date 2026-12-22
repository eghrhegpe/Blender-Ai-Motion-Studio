"""Geometry probes over exported lesson snapshots (wire.json + mesh.json).

The second quality layer beside the lesson's own ``expect`` contract. A probe
reads the evaluated snapshots written by ``engine/export.py`` and measures what
the chapter contract does not see:

  * ``loops``       boundary-loop signatures: edge count, X/Y/Z span, center,
                    oriented loop-plane normal, in-plane principal-axis twist
                    (angle modulo 180 degrees), number of matching loops (e.g.
                    left and right 24-edge cuff openings checked separately);
  * ``components``  connected components of the evaluated triangles (weld check);
  * ``seam``        vertices inside a thin band on the mirror axis (weld density);
  * ``waist``       narrowest cross-section width in a height band divided by the
                    hem width (silhouette pinch the bounding box cannot see);
  * ``thickness``   distance from each reference-snapshot vertex to the nearest
                    final-shell vertex, doubled (solidify thickness that stays
                    inside the size tolerance).

Probes are declared in ``courses/<id>/judgment.json`` and evaluated by
``scripts/judgment_gate.py``; pure standard library so unit tests run without
Blender or numpy.
"""
import math

AXES = "XYZ"


def snapshot_index_after_chapter(lesson, chapter):
    """Snapshot index (steps executed) after a 1-based chapter number."""
    chapters = lesson["chapters"]
    if isinstance(chapter, bool) or not isinstance(chapter, int) or not 1 <= chapter <= len(chapters):
        raise ValueError(f"chapter {chapter!r} is outside 1..{len(chapters)}")
    return sum(len(c.get("steps", [])) for c in chapters[:chapter])


def _rot(euler):
    """Blender default XYZ euler -> 3x3 rotation matrix (Rz @ Ry @ Rx)."""
    cx, sx = math.cos(euler[0]), math.sin(euler[0])
    cy, sy = math.cos(euler[1]), math.sin(euler[1])
    cz, sz = math.cos(euler[2]), math.sin(euler[2])

    def mul(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

    rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    return mul(rz, mul(ry, rx))


def world_points(entry, wire):
    """World-space vertices for one snapshot entry [key, loc, rot, scale, name]."""
    key, loc, rot, scale, _name = entry
    r = _rot(rot)
    points = []
    for v in wire[key][0]:
        scaled = [v[i] * scale[i] for i in range(3)]
        p = [sum(r[i][k] * scaled[k] for k in range(3)) + loc[i] for i in range(3)]
        if any(not isinstance(c, (int, float)) or not math.isfinite(c) for c in p):
            raise ValueError("non-finite vertex in snapshot")
        points.append(p)
    if not points:
        raise ValueError("snapshot object has no vertices")
    return points


def boundary_loops(points, tris):
    """Closed boundary loops with spans, centers and oriented plane normals.

    Boundary edges are those used by exactly one triangle (same incidence rule
    as engine/check.py's topology_stats, so loop counts agree with the lesson
    contract). Loops are walked in triangle winding order: the Newell normal of
    that walk flips when the opening / winding is reversed, and its sign
    distinguishes two opposite openings of the same shape (e.g. left vs right
    cuff). ``ring`` keeps the ordered world points for ``loop_twist``. Raises
    ValueError when the boundary is pinched / open / inconsistently oriented.
    """
    incidence = {}
    directed = {}
    for tri in tris:
        a, b, c = tri[0], tri[1], tri[2]
        for u, v in ((a, b), (b, c), (c, a)):
            edge = (u, v) if u < v else (v, u)
            incidence[edge] = incidence.get(edge, 0) + 1
            directed.setdefault(edge, []).append((u, v))
    boundary = [edge for edge, count in incidence.items() if count == 1]
    nxt, incoming = {}, {}
    for edge in boundary:
        u, v = directed[edge][0]
        if u in nxt or v in incoming:
            raise ValueError("boundary is not consistently oriented")
        nxt[u] = v
        incoming[v] = u
    if set(nxt) != set(incoming):
        raise ValueError("boundary is not a set of closed loops")
    seen, loops = set(), []
    for edge in boundary:
        start = directed[edge][0][0]
        if start in seen:
            continue
        seq, cur = [], start
        while cur not in seen:
            seen.add(cur)
            seq.append(cur)
            cur = nxt[cur]
        if cur != start:
            raise ValueError("boundary is not a set of closed loops")
        ring = [points[v] for v in seq]
        spans, centers = {}, {}
        for axis, name in enumerate(AXES):
            values = [p[axis] for p in ring]
            spans[name] = max(values) - min(values)
            centers[name] = (max(values) + min(values)) / 2
            if not math.isfinite(spans[name]) or not math.isfinite(centers[name]):
                raise ValueError("non-finite boundary loop geometry")
        nx = ny = nz = 0.0
        for i in range(len(ring)):
            x1, y1, z1 = ring[i]
            x2, y2, z2 = ring[(i + 1) % len(ring)]
            nx += (y1 - y2) * (z1 + z2)
            ny += (z1 - z2) * (x1 + x2)
            nz += (x1 - x2) * (y1 + y2)
        length = math.sqrt(nx * nx + ny * ny + nz * nz)
        if not math.isfinite(length) or length <= 1e-12:
            raise ValueError("degenerate boundary loop (zero area)")
        normal = {"X": nx / length, "Y": ny / length, "Z": nz / length}
        if any(not math.isfinite(normal[a]) for a in AXES):
            raise ValueError("non-finite boundary loop normal")
        loops.append({"edges": len(seq), "verts": len(seq), "span": spans,
                      "center": centers, "normal": normal, "ring": ring})
    return sorted(loops, key=lambda loop: (loop["edges"], round(loop["span"]["X"], 6), round(loop["span"]["Z"], 6)))


def loop_twist(loop, ref="Y"):
    """In-plane principal-axis angle of a loop, in [-90, 90) degrees.

    Frame: ``u`` is the world reference axis projected into the loop plane and
    ``v = normal x u``. The covariance of the ordered ring points in (u, v)
    gives the principal axis; the returned angle is measured from ``u``. The
    sign follows the loop's oriented normal, so callers compare modulo 180
    degrees. Raises ValueError when the loop is isotropic in-plane (no principal
    axis), degenerate, or ``ref`` is parallel to the loop normal.
    """
    if ref not in AXES:
        raise ValueError(f"twist reference must be X, Y or Z, got {ref!r}")
    normal = [loop["normal"][a] for a in AXES]
    ring = loop["ring"]
    if not ring:
        raise ValueError("empty loop ring")
    r = [1.0 if a == ref else 0.0 for a in AXES]
    d = sum(r[i] * normal[i] for i in range(3))
    u = [r[i] - d * normal[i] for i in range(3)]
    ul = math.sqrt(sum(x * x for x in u))
    if not math.isfinite(ul) or ul <= 1e-9:
        raise ValueError(f"reference axis {ref} is parallel to loop normal")
    u = [x / ul for x in u]
    v = [normal[1] * u[2] - normal[2] * u[1],
         normal[2] * u[0] - normal[0] * u[2],
         normal[0] * u[1] - normal[1] * u[0]]
    n = len(ring)
    mean = [sum(p[k] for p in ring) / n for k in range(3)]
    caa = cbb = cab = 0.0
    for p in ring:
        q = [p[k] - mean[k] for k in range(3)]
        a = sum(q[i] * u[i] for i in range(3))
        b = sum(q[i] * v[i] for i in range(3))
        caa += a * a
        cbb += b * b
        cab += a * b
    caa /= n
    cbb /= n
    cab /= n
    if not all(math.isfinite(x) for x in (caa, cbb, cab)):
        raise ValueError("non-finite loop covariance")
    spread = math.hypot(caa - cbb, 2.0 * cab)
    if spread <= 1e-9 * max(caa, cbb, 1e-30):
        raise ValueError("loop shape is isotropic in-plane; principal axis is undefined")
    angle = 0.5 * math.degrees(math.atan2(2.0 * cab, caa - cbb))
    if not math.isfinite(angle):
        raise ValueError("non-finite loop twist")
    return angle


def connected_components(tris):
    """Number of connected components over triangle vertex ids."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for tri in tris:
        a, b, c = tri[0], tri[1], tri[2]
        ra, rb, rc = find(a), find(b), find(c)
        if rb != ra:
            parent[rb] = ra
        if find(c) != find(a):
            parent[find(c)] = find(a)
    return len({find(x) for x in parent})


def seam_count(points, spec):
    """Vertices within +/-band of 0 on one axis (a welded seam is a single layer)."""
    axis = AXES.index(spec["axis"])
    band = spec["band"]
    return sum(1 for p in points if abs(p[axis]) <= band)


def measure_thickness(pre_points, post_points, cell=0.02):
    """Double the nearest post-shell distance for each reference-surface vertex.

    Solidify with offset 0 moves every surface vertex by +/- thickness/2 along its
    normal, so the nearest final-shell vertex of a reference vertex sits at
    thickness/2. Returns median / p10 / p90 of the doubled distances.
    """
    if not pre_points or not post_points:
        return {"count": 0, "median": 0.0, "p10": 0.0, "p90": 0.0}
    grid = {}
    for p in post_points:
        grid.setdefault((int(p[0] // cell), int(p[1] // cell), int(p[2] // cell)), []).append(p)
    distances = []
    for p in pre_points:
        cx, cy, cz = int(p[0] // cell), int(p[1] // cell), int(p[2] // cell)
        best = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for q in grid.get((cx + dx, cy + dy, cz + dz), ()):
                        d = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2
                        if best is None or d < best:
                            best = d
        if best is not None:
            distances.append(2 * best ** 0.5)
    if not distances:
        return {"count": 0, "median": 0.0, "p10": 0.0, "p90": 0.0}
    distances.sort()
    n = len(distances)
    return {"count": n, "median": distances[n // 2],
            "p10": distances[int(n * 0.1)], "p90": distances[int(n * 0.9)]}


def waist_ratio(points, spec):
    """Narrowest cross-section extent along ``along`` inside ``band`` / hem extent.

    Slices are 0.02 m bins along the ``across`` axis (only bins with at least 20
    vertices count); the hem extent is measured below ``hem_below`` on that axis.
    """
    a, b = AXES.index(spec["across"]), AXES.index(spec["along"])
    lo, hi = spec["band"]
    hem = [p[b] for p in points if p[a] <= spec["hem_below"]]
    if len(hem) < 2:
        raise ValueError("hem slice is empty")
    hem_span = max(hem) - min(hem)
    if not math.isfinite(hem_span) or hem_span <= 0:
        raise ValueError("hem span is zero or non-finite")
    bins = {}
    for p in points:
        if lo <= p[a] <= hi:
            bins.setdefault(round(p[a] / 0.02) * 0.02, []).append(p[b])
    slices = [max(values) - min(values) for values in bins.values() if len(values) >= 20]
    if not slices:
        raise ValueError("waist band has no slice with at least 20 vertices")
    narrowest = min(slices)
    if not math.isfinite(narrowest) or not math.isfinite(hem_span):
        raise ValueError("non-finite waist geometry")
    return narrowest / hem_span


def _check(kind, ok, message):
    return {"kind": kind, "ok": bool(ok), "message": message}


def _fmt_span(span):
    return "x".join(f"{span[axis]:.3f}" for axis in AXES)


def _within(value, target, tol):
    """Finite, non-negative-tolerance comparison: NaN / inf never passes."""
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x)
           for x in (value, target, tol)):
        return False
    return tol >= 0 and abs(value - target) <= tol


def _fmt_vec(vec):
    return "(" + ",".join(f"{vec[a]:+.3f}" for a in AXES) + ")"


def _angle_diff(a, b):
    """Smallest difference modulo 180 degrees, in [0, 90]."""
    return abs(((a - b + 90.0) % 180.0) - 90.0)


def _loop_semantics(loop, sig):
    """Reasons why ``loop`` violates a signature's optional normal / twist fields."""
    problems = []
    if "normal" in sig:
        spec = sig["normal"]
        tol = spec["tol"]
        got = loop["normal"]
        wrong = [a for a in AXES if a in spec and not _within(got[a], spec[a], tol)]
        if wrong:
            expected = "(" + ",".join(f"{spec[a]:+.3f}" if a in spec else "*" for a in AXES) + ")"
            problems.append(f"normal {_fmt_vec(got)} differs from expected {expected} +/- {tol}")
    if "twist" in sig:
        spec = sig["twist"]
        try:
            angle = loop_twist(loop, spec["ref"])
        except ValueError as exc:
            problems.append(f"twist unavailable: {exc}")
        else:
            if not _within(_angle_diff(angle, spec["deg"]), 0.0, spec["tol"]):
                problems.append(f"in-plane twist {angle:.1f} deg (expected {spec['deg']} +/- "
                                f"{spec['tol']} deg, ref {spec['ref']})")
    return problems


def evaluate_probe(wire, snaps, lesson, probe):
    """Fail-closed wrapper: malformed or missing data can never pass a probe."""
    try:
        return _evaluate_probe(wire, snaps, lesson, probe)
    except Exception as exc:  # noqa: BLE001 - any data/shape error is a failed check, not a pass
        message = f"probe error: {type(exc).__name__}: {exc}"
        return {"ok": False, "checks": [_check("data", False, message)], "message": message}


def _evaluate_probe(wire, snaps, lesson, probe):
    """Evaluate one declarative probe; returns {ok, checks, message}.

    Checks run independently and all are reported, so a failing probe says which
    signal broke (components, seam, loops, waist, thickness) and what was observed.
    """
    checks = []
    index = snapshot_index_after_chapter(lesson, probe["after_chapter"])
    entry = next((e for e in snaps[index] if e[4] == probe["object"]), None)
    if entry is None:
        message = f"object {probe['object']!r} missing at snapshot {index}"
        return {"ok": False, "checks": [_check("object", False, message)], "message": message}
    points = world_points(entry, wire)
    tris = wire[entry[0]][2]

    if "components" in probe:
        got = connected_components(tris)
        want = probe["components"]
        checks.append(_check("components", got == want,
                             f"connected components {got} (expected {want})"))

    if "seam" in probe:
        spec = probe["seam"]
        got = seam_count(points, spec)
        low, high = spec.get("min", 0), spec.get("max", 10 ** 9)
        checks.append(_check("seam", low <= got <= high,
                             f"vertices in |{spec['axis']}|<={spec['band']} band: {got} "
                             f"(expected {low}..{high})"))

    if "loops" in probe:
        try:
            loops = boundary_loops(points, tris)
        except ValueError as exc:
            checks.append(_check("loops", False, f"boundary loops unavailable: {exc}"))
        else:
            claimed, parts, ok = set(), [], True
            for sig in probe["loops"]:
                tol = sig["tol"]
                name = sig.get("name", f"{sig['edges']}-edge")
                fits, rejected = [], []
                for li, loop in enumerate(loops):
                    if li in claimed or loop["edges"] != sig["edges"]:
                        continue
                    if any(not _within(loop["span"][ax], value, tol) for ax, value in sig.get("span", {}).items()):
                        continue
                    if any(not _within(loop["center"][ax], value, tol) for ax, value in sig.get("center", {}).items()):
                        continue
                    problems = _loop_semantics(loop, sig)
                    if problems:
                        rejected.append((loop, problems))
                    else:
                        fits.append(li)
                want = sig.get("count", 1)
                if len(fits) == want:
                    claimed.update(fits)
                    sample = loops[fits[0]]
                    detail = _fmt_span(sample["span"])
                    if "normal" in sig:
                        detail += f"; normal {_fmt_vec(sample['normal'])}"
                    if "twist" in sig:
                        try:
                            detail += f"; twist {loop_twist(sample, sig['twist']['ref']):.1f} deg"
                        except ValueError as exc:
                            detail += f"; twist unavailable: {exc}"
                    parts.append(f"{name}: {len(fits)}x{sig['edges']}-edge OK ({detail})")
                else:
                    ok = False
                    same = [(loop["edges"], _fmt_span(loop["span"])) for loop in loops if loop["edges"] == sig["edges"]]
                    parts.append(f"{name}: expected {want} loop(s) of {sig['edges']} edges "
                                 f"matching {sig.get('span', {})} +/- {tol}, found {len(fits)} "
                                 f"(same-edge loops: {same})")
                    for loop, problems in rejected:
                        parts.append(f"{name} shape-matched loop {_fmt_span(loop['span'])} rejected: "
                                     + "; ".join(problems))
            leftovers = [loops[i]["edges"] for i in range(len(loops)) if i not in claimed]
            if leftovers:
                ok = False
                parts.append(f"unexplained boundary loops: {leftovers}")
            checks.append(_check("loops", ok, "; ".join(parts)))

    if "waist" in probe:
        spec = probe["waist"]
        try:
            ratio = waist_ratio(points, spec)
        except ValueError as exc:
            checks.append(_check("waist", False, f"waist ratio unavailable: {exc}"))
        else:
            ok = _within(ratio, spec["ratio"], spec["tol"])
            checks.append(_check("waist", ok,
                                 f"waist ratio {ratio:.4f} (expected {spec['ratio']} +/- {spec['tol']})"))

    if "thickness" in probe:
        spec = probe["thickness"]
        ref_index = snapshot_index_after_chapter(lesson, spec["reference_after_chapter"])
        ref = next((e for e in snaps[ref_index] if e[4] == probe["object"]), None)
        if ref is None:
            checks.append(_check("thickness", False,
                                 f"object {probe['object']!r} missing at reference snapshot {ref_index}"))
        else:
            measured = measure_thickness(world_points(ref, wire), points)
            ok = measured["count"] > 0 and _within(measured["median"], spec["median"], spec["tol"])
            checks.append(_check("thickness", ok,
                                 f"median thickness {measured['median']:.4f} m (expected {spec['median']} "
                                 f"+/- {spec['tol']}, samples {measured['count']})"))

    ok = bool(checks) and all(c["ok"] for c in checks)
    message = "; ".join(c["message"] for c in checks if not c["ok"]) or "; ".join(c["message"] for c in checks)
    return {"ok": ok, "checks": checks, "message": message}