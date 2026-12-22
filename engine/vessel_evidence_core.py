"""Shared vessel geometry contract for course and experiment evidence.

Both the delivered goblet course and the proportion-transfer variants feed the
probe JSON and a static contract into validate_vessel(). Contracts are authored
separately from any generator; nothing here imports course/variant parameters.
"""
import math


def _pchip_slopes(xs, ys):
    """Fritsch-Carlson monotone cubic slopes for shape-preserving profile interpolation."""
    n = len(xs)
    if n < 2:
        return [0.0] * n
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    if n == 2:
        return [d[0], d[0]]
    m = [0.0] * n
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0:
            w1 = 2 * h[i] + h[i - 1]
            w2 = h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    def edge(h0, h1, d0, d1):
        slope = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
        if slope * d0 <= 0:
            return 0.0
        if d0 * d1 <= 0 and abs(slope) > 3 * abs(d0):
            return 3 * d0
        return slope
    m[0] = edge(h[0], h[1], d[0], d[1])
    m[-1] = edge(h[-1], h[-2], d[-1], d[-2])
    return m


def _pchip_eval(xs, ys, slopes, x):
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            h = xs[i + 1] - xs[i]
            t = (x - xs[i]) / h
            t2, t3 = t * t, t * t * t
            return ((2 * t3 - 3 * t2 + 1) * ys[i] + (t3 - 2 * t2 + t) * h * slopes[i]
                    + (-2 * t3 + 3 * t2) * ys[i + 1] + (t3 - t2) * h * slopes[i + 1])
    return ys[-1]


def profile_corridor_problems(loops, anchors, corridor):
    """Require interior control loops to follow a smooth silhouette through semantic anchors.

    ``anchors`` is ``[(order_index, z, r), ...]`` for matched semantic loops in path
    order; the curve is a shape-preserving PCHIP through those anchors, and each
    interior loop's radius must stay within ``rel_tol`` of the interpolated profile.
    """
    def _num(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    if not isinstance(corridor, dict):
        return ["profile corridor must be a mapping"]
    rel_tol = corridor.get("rel_tol")
    min_radius = corridor.get("min_radius_m", 1e-6)
    if not _num(rel_tol) or rel_tol <= 0:
        return [f"invalid profile corridor tolerance: rel_tol={rel_tol!r}"]
    if not _num(min_radius) or min_radius <= 0:
        return [f"invalid profile corridor min_radius_m={min_radius!r}"]
    rel_tol = float(rel_tol)
    min_radius = float(min_radius)
    for anchor in anchors:
        if len(anchor) != 3 or not all(_num(x) for x in anchor):
            return [f"non-finite semantic anchor for profile corridor: {anchor!r}"]
    ordered = sorted(anchors, key=lambda item: item[0])
    if len(ordered) < 2:
        return []
    zs = [float(a[1]) for a in ordered]
    rs = [float(a[2]) for a in ordered]
    if any(b <= a for a, b in zip(zs, zs[1:])):
        return ["semantic anchors are not ordered by increasing z for profile corridor"]
    anchor_orders = {a[0] for a in ordered}
    slopes = _pchip_slopes(zs, rs)
    problems = []
    for q in sorted(loops, key=lambda item: item["order_index"]):
        oi = q.get("order_index")
        z = q.get("z")
        radius = q.get("r_mean")
        if not _num(oi) or not _num(z) or not _num(radius):
            problems.append(f"non-finite control loop skipped: order_index={oi!r} z={z!r} r={radius!r}")
            continue
        if oi <= ordered[0][0] or oi >= ordered[-1][0] or oi in anchor_orders:
            continue
        predicted = _pchip_eval(zs, rs, slopes, float(z))
        relative = abs(float(radius) - predicted) / max(abs(predicted), min_radius)
        if not math.isfinite(relative) or relative > rel_tol + 1e-12:
            problems.append(
                f"control loop z={z:.3f} r={radius:.4f} deviates from semantic "
                f"profile corridor: interpolated {predicted:.4f}, rel={relative:.1%} > {rel_tol:.0%}")
    return problems


def _r(value, lo, hi, message):
    if value is None or not (lo <= value <= hi):
        raise ValueError(f"{message}: got {value}, expected {lo}..{hi}")
    return value


def validate_vessel(evidence, contract, label="vessel"):
    """Validate a vessel probe (schema 2) against a static geometry contract."""
    if evidence.get("schema") != 2:
        raise ValueError(f"{label}: probe schema {evidence.get('schema')} is not 2; "
                         "regenerate with the hardened vessel_probe.py")
    topo = evidence["evaluated"]
    if topo["boundary_edges"] or topo["nonmanifold_edges"] or not topo["closed"]:
        raise ValueError(
            f"{label}: evaluated mesh is not closed: boundary={topo['boundary_edges']} "
            f"nonmanifold={topo['nonmanifold_edges']}")
    if topo.get("connected_components") != 1:
        raise ValueError(f"{label}: mesh has {topo.get('connected_components')} connected "
                         "components; a single vessel solid is required")
    if not topo.get("orientation_consistent"):
        raise ValueError(f"{label}: evaluated face orientation is not consistent")
    if topo["euler"] != 2 or topo["genus"] != 0:
        raise ValueError(
            f"{label}: evaluated mesh has euler={topo['euler']} genus={topo['genus']}; "
            "a watertight vessel must be a genus-0 solid")
    if evidence["self_intersections"]["pairs"]:
        raise ValueError(
            f"{label}: evaluated mesh self-intersects in {evidence['self_intersections']['pairs']} face pairs")

    cls_early = (evidence.get("wall") or {}).get("classification") or {}
    if cls_early.get("reason"):
        raise ValueError(f"{label}: cavity classification failed: {cls_early['reason']}")

    # -------------------------------------------------------------- loops
    loops_info = evidence.get("control_loops") or {}
    loops = loops_info.get("loops") or []
    lc = contract["loops"]
    if len(loops) < lc["count_min"]:
        raise ValueError(f"{label}: control cage has only {len(loops)} topological loops")
    if lc.get("graph_is_path") and not loops_info.get("graph_is_path"):
        raise ValueError(f"{label}: control cage loop adjacency graph is not a single path")
    order = loops_info.get("order") or []
    if sorted(order) != sorted(q["id"] for q in loops):
        raise ValueError(f"{label}: control loop order does not cover every loop exactly once")
    for q in loops:
        if q.get("closed_cycle") is not True:
            raise ValueError(f"{label}: control loop id={q['id']} at z={q['z']} is not a closed cycle")
        if lc.get("angular_uniform") and q.get("angular_uniform") is not True:
            raise ValueError(f"{label}: control loop id={q['id']} has non-uniform angular spacing")
        if q.get("radial_rel_std") is None or q["radial_rel_std"] > lc["radial_rel_std_max"]:
            raise ValueError(f"{label}: control loop id={q['id']} radius is not uniform: {q}")
    used = {}
    positions = []
    matched = []
    for item in lc["semantic"]:
        cands = [q for q in loops
                 if abs(q["z"] - item["z"]) <= item["tol_z"]
                 and abs(q["r_mean"] - item["r"]) <= item["tol_r"]]
        if not cands:
            raise ValueError(f"{label}: semantic loop {item['label']} (z≈{item['z']}, r≈{item['r']}) "
                             "is missing or moved")
        cands.sort(key=lambda q: abs(q["z"] - item["z"]) + abs(q["r_mean"] - item["r"]))
        q = cands[0]
        if q["id"] in used:
            raise ValueError(f"{label}: semantic targets {used[q['id']]} and {item['label']} "
                             "matched the same control loop")
        used[q["id"]] = item["label"]
        positions.append(q["order_index"])
        matched.append((q, item))
    if any(b <= a for a, b in zip(positions, positions[1:])):
        raise ValueError(f"{label}: semantic loops are not in topological path order: {positions}")
    corridor = lc.get("profile_corridor")
    if corridor:
        anchors = [(q["order_index"], q["z"], q["r_mean"]) for q, _item in matched]
        missing = profile_corridor_problems(loops, anchors, corridor)
        if missing:
            raise ValueError(f"{label}: {missing[0]}")

    # ---------------------------------------------------------------- rays
    rays = evidence["rays"]
    norm_rays = evidence.get("rays_normalized") or {}
    bounds = evidence["bounds"]
    zmax = bounds["z_max"]
    top = rays.get("top_center")
    bottom = rays.get("bottom_center")
    if top is None:
        raise ValueError(f"{label}: top-center ray passed through the vessel: the mouth has no floor")
    if bottom is None:
        raise ValueError(f"{label}: bottom-center ray passed through the vessel: the foot is open")
    rc = contract["rays"]
    _r(top["z"], *rc["inner_floor_z"], f"{label}: top-center inner floor")
    _r(bottom["z"], *rc["underside_z"], f"{label}: bottom-center underside")
    if top["z"] - bottom["z"] < rc["top_bottom_min_gap_m"]:
        raise ValueError(f"{label}: cavity floor sits too close to underside "
                         f"(z={top['z']:.4f} vs {bottom['z']:.4f})")
    if zmax - top["z"] < rc["cavity_depth_min_m"]:
        raise ValueError(f"{label}: cavity depth {zmax - top['z']:.3f} m is too shallow")
    rise = rc["top_norm_max_rise_m"]
    top_mode = rc.get("top_norm_mode", "floor_rise")
    for key in ("top_r10pct", "top_r25pct", "top_r50pct", "top_nx50pct", "top_ny50pct"):
        h = norm_rays.get(key)
        if h is None:
            raise ValueError(f"{label}: normalised ray {key} missed the cavity")
        if top_mode == "floor_rise":
            _r(h["z"], top["z"] - 0.01, top["z"] + rise,
               f"{label}: normalised ray {key}")
        elif top_mode == "presence":
            if not (bounds["z_min"] - 0.01 <= h["z"] <= bounds["z_max"] + 0.01):
                raise ValueError(f"{label}: normalised ray {key} hit outside vessel bounds: {h}")
        else:
            raise ValueError(f"{label}: unknown top_norm_mode {top_mode!r}")
    for key in ("bottom_r10pct", "bottom_r25pct", "bottom_r50pct"):
        h = norm_rays.get(key)
        if h is None:
            raise ValueError(f"{label}: normalised bottom ray {key} passed through the foot")
        _r(h["z"], bottom["z"] - 0.01, bottom["z"] + rc.get("bottom_norm_z_slack_m", 0.02),
           f"{label}: normalised bottom ray {key}")

    # --------------------------------------------------------------- wall
    wall = evidence.get("wall") or {}
    wc = contract["wall"]
    fc = wall.get("face_center_nearest")
    nr = wall.get("normal_ray")
    tm = wall.get("true_min")
    if not fc or not nr or not tm:
        raise ValueError(f"{label}: probe is missing wall measurements "
                         "(need face_center_nearest, normal_ray, true_min)")
    _r(fc["distance"], *wc["face_center_m"], f"{label}: face-centre sampled wall")
    _r(nr["min_m"], *wc["normal_ray_min_m"], f"{label}: normal-ray minimum wall")
    _r(nr["median_m"], *wc["normal_ray_median_m"], f"{label}: normal-ray median wall")
    _r(tm["distance"], *wc["true_min_m"], f"{label}: exact minimum wall")
    if tm["distance"] > fc["distance"] + 1e-5 or tm["distance"] > nr["min_m"] + 1e-5:
        raise ValueError(f"{label}: exact wall {tm['distance']} must not exceed sampled/normal bounds")
    rows = wall.get("radial_distribution") or []
    if len(rows) < wc["radial_min_rows"]:
        raise ValueError(f"{label}: wall radial distribution has only {len(rows)} rows")
    for row in rows:
        _r(row.get("thickness"), *wc["radial_distribution_m"],
           f"{label}: radial wall at z={row.get('z')}")

    # ------------------------------------------------------------- cavity
    cav = evidence.get("cavity") or {}
    cc = contract["cavity"]
    cls = wall.get("classification") or {}
    if cls.get("reason"):
        raise ValueError(f"{label}: cavity classification failed: {cls['reason']}")
    if cls.get("inner_components") != 1 or cls.get("outer_components") != 1:
        raise ValueError(f"{label}: surface partition is not single-component: "
                         f"inner={cls.get('inner_components')} outer={cls.get('outer_components')}")
    _r(cls.get("inner_min_z"), *cc["inner_min_z_m"], f"{label}: cavity inner surface lowest z")
    if cls.get("inner_max_z") is None or cls.get("outer_min_z") is None:
        raise ValueError(f"{label}: classification bounds are missing")
    if cls.get("boundary_loops") != cc["boundary_loops"]:
        raise ValueError(f"{label}: cavity has {cls.get('boundary_loops')} mouth boundary loops, "
                         f"expected {cc['boundary_loops']}")
    if not cls.get("boundary_loop_detail") or not all(
            q.get("closed") and q.get("edges", 0) >= cc["boundary_edges_min"]
            for q in cls["boundary_loop_detail"]):
        raise ValueError(f"{label}: mouth boundary loop is not a closed cycle of sufficient resolution")
    pre = cav.get("pre_cap") or {}
    if pre.get("failed_faces"):
        raise ValueError(f"{label}: {pre['failed_faces']} cavity faces could not be copied")
    if cav.get("cap_faces_added") != cc["cap_faces"]:
        raise ValueError(f"{label}: mouth cap added {cav.get('cap_faces_added')} faces, "
                         f"expected {cc['cap_faces']}")
    post = cav.get("post_cap") or {}
    if not post.get("closed"):
        raise ValueError(f"{label}: capped cavity mesh is not closed")
    if post.get("components") != 1 or not post.get("orientation_consistent"):
        raise ValueError(f"{label}: capped cavity is not a single consistently oriented shell: {post}")
    if cav.get("signed_volume_raw") is None:
        raise ValueError(f"{label}: signed cavity volume was not computed")
    _r(cav.get("volume_m3"), *cc["volume_m3"], f"{label}: cavity mesh volume")
    cross = cav.get("crosscheck_grid") or {}
    if cross.get("volume_m3") is None or cross.get("relative_diff") is None:
        raise ValueError(f"{label}: independent grid volume cross-check is missing")
    if cross["relative_diff"] > cc["crosscheck_rel_diff_max"]:
        raise ValueError(f"{label}: cavity mesh volume differs from grid integration by "
                         f"{cross['relative_diff']:.2%} (limit {cc['crosscheck_rel_diff_max']:.2%})")

    # ---------------------------------------------------- stem, foot, bounds
    waist = evidence.get("stem_waist") or {}
    wc2 = contract["stem_waist"]
    _r(waist.get("min_r"), *wc2["r_m"], f"{label}: stem waist radius")
    _r(waist.get("ratio_to_max_r"), 0.0, wc2["ratio_max"], f"{label}: stem waist ratio")
    _r(waist.get("at_z"), *wc2["z_m"], f"{label}: stem waist height")

    flat = evidence["contact"]["flat_contact_radius"]
    ft = contract["foot"]
    for key in ("1mm", "2mm", "5mm", "10mm", "15mm"):
        if flat.get(key) is None:
            raise ValueError(f"{label}: foot underside has no contact surface at {key}: {flat}")
    if flat["15mm"] < ft["flat_15mm_min_m"]:
        raise ValueError(f"{label}: foot is not approximately flat: 15 mm tolerance reaches "
                         f"r={flat['15mm']} < {ft['flat_15mm_min_m']}")
    if flat["2mm"] > ft["flat_2mm_max_m"]:
        raise ValueError(f"{label}: foot unexpectedly flat at 2 mm: r={flat['2mm']}")
    if flat["5mm"] > ft["flat_5mm_max_m"]:
        raise ValueError(f"{label}: foot flatness at 5 mm changed: r={flat['5mm']}")
    if flat["1mm"] > ft.get("flat_1mm_max_m", 0.06):
        raise ValueError(f"{label}: foot unexpectedly flat at 1 mm: r={flat['1mm']}")
    oc = contract["overall"]
    _r(zmax, *oc["height_m"], f"{label}: overall height")
    _r(bounds["max_radius"], *oc["max_radius_m"], f"{label}: overall max radius")

    return {
        "schema": 2,
        "closed": True,
        "connected_components": topo["connected_components"],
        "orientation_consistent": topo["orientation_consistent"],
        "euler": topo["euler"],
        "genus": topo["genus"],
        "self_intersections": 0,
        "inner_floor_z": top["z"],
        "underside_z": bottom["z"],
        "cavity_depth": round(zmax - top["z"], 4),
        "cavity_volume_m3": cav["volume_m3"],
        "cavity_liters": cav.get("liters"),
        "cavity_crosscheck_rel_diff": cross["relative_diff"],
        "cavity_boundary_loops": cls["boundary_loops"],
        "cavity_cap_faces": cav.get("cap_faces_added"),
        "wall_face_center_nearest_m": fc["distance"],
        "wall_normal_ray_min_m": nr["min_m"],
        "wall_normal_ray_median_m": nr["median_m"],
        "wall_true_min_m": tm["distance"],
        "wall_true_min_where": {"inner": tm["inner_point"], "outer": tm["outer_point"]},
        "wall_radial_distribution_m": [row["thickness"] for row in rows],
        "control_loops": len(loops),
        "control_loop_order_is_path": loops_info.get("graph_is_path"),
        "control_profile": {lab: {
            "z": next(q for q in loops if q["id"] == lid)["z"],
            "r": next(q for q in loops if q["id"] == lid)["r_mean"],
        } for lid, lab in used.items()},
        "stem_waist_r": waist.get("min_r"),
        "stem_waist_ratio": waist.get("ratio_to_max_r"),
        "foot_flat_radius_15mm": flat["15mm"],
        "foot_flat_radius_10mm": flat["10mm"],
        "foot_flat_radius_5mm": flat["5mm"],
        "foot_flat_radius_2mm": flat["2mm"],
        "foot_height_sag_mm": round(
            (evidence["contact"]["vertex_bands"]["15mm"]["max_z"]
             - evidence["contact"]["lowest_vertex_z"]) * 1000, 2),
        "overall_m": {"height": zmax, "max_radius": bounds["max_radius"]},
    }