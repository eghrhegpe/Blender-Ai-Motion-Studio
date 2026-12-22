"""Validate the thin-shell FILL goblet probe JSON against its geometry intent.

    python courses/goblet/vessel_evidence.py /tmp/goblet-fill-probe.json

The formal 35-step lesson makes a single-wall profile, closes its bottom boundary
with FILL, then uses SUBSURF -> SOLIDIFY for a uniform ~20 mm shell.  A closed
manifold alone is not enough: the mouth must stay open to the floor and the foot
must rest on z=0.
"""
import argparse
import json
from pathlib import Path


def check(evidence):
    topo = evidence["evaluated"]
    if topo["boundary_edges"] or topo["nonmanifold_edges"] or not topo["closed"]:
        raise ValueError(
            f"evaluated mesh is not closed: boundary={topo['boundary_edges']} "
            f"nonmanifold={topo['nonmanifold_edges']}")
    if topo["euler"] != 2 or topo["genus"] != 0:
        raise ValueError(
            f"evaluated mesh has euler={topo['euler']} genus={topo['genus']}; "
            "the FILL + SOLIDIFY shell must be a closed genus-0 vessel")
    if evidence["self_intersections"]["pairs"]:
        raise ValueError(
            f"evaluated mesh self-intersects in {evidence['self_intersections']['pairs']} face pairs")

    rays = evidence["rays"]
    bounds = evidence["bounds"]
    zmin, zmax = bounds["z_min"], bounds["z_max"]
    top = rays.get("top_center")
    bottom = rays.get("bottom_center")
    if top is None:
        raise ValueError("top-center ray passed through the vessel: bottom FILL is missing or open")
    if bottom is None:
        raise ValueError("bottom-center ray passed through the vessel: the foot is open")
    if top["z"] > zmax - 1.0:
        raise ValueError(
            f"top-center ray hit z={top['z']:.4f} (mouth/rim cap) instead of a deep inner floor")
    if not 0.005 <= top["z"] <= 0.05:
        raise ValueError(f"inner floor at z={top['z']:.4f} is outside the designed deep cavity")
    if bottom["z"] > 0.005 or bottom["z"] < -0.005:
        raise ValueError(f"foot underside at z={bottom['z']:.4f} does not rest on the ground")
    if top["z"] - bottom["z"] < 0.012:
        raise ValueError(
            f"bottom shell is too thin: inner floor z={top['z']:.4f}, underside z={bottom['z']:.4f}")
    for key in ("top_r0.30", "top_nx0.30", "top_ny0.30", "top_r0.05"):
        if rays.get(key) is None:
            raise ValueError(f"interior downward ray {key} did not hit the bowl: {rays.get(key)}")

    radial = evidence["wall_thickness"]
    for row in radial:
        t = row["thickness"]
        if t is None:
            raise ValueError(f"no closed wall found at z={row['z']}: {row}")
        if not 0.015 <= t <= 0.032:
            raise ValueError(f"wall thickness at z={row['z']} is {t:.4f} m, outside 15-32 mm")
    wall = evidence.get("wall") or {}
    min_wall = wall.get("min_wall")
    if not min_wall:
        raise ValueError("probe did not classify inner and outer surfaces for wall thickness")
    if not 0.010 <= min_wall["distance"] <= 0.030:
        raise ValueError(
            f"sampled inner-to-outer wall thickness is {min_wall['distance']:.4f} m; "
            "outside 10-30 mm for the 20 mm shell")
    true_min = wall.get("true_min")
    if not true_min or "distance" not in true_min:
        raise ValueError("probe did not compute exact triangle-triangle wall thickness (true_min)")
    if not 0.010 <= true_min["distance"] <= 0.030:
        raise ValueError(
            f"exact minimum wall thickness is {true_min['distance']:.4f} m; "
            "outside 10-30 mm for the 20 mm shell")
    if true_min["distance"] > min_wall["distance"] + 1e-9:
        raise ValueError(
            f"exact minimum wall {true_min['distance']:.4f} m exceeds sampled {min_wall['distance']:.4f} m")

    waist = evidence["stem_waist"]
    if not 0.05 <= waist["min_r"] <= 0.11 or waist["ratio_to_max_r"] > 0.20:
        raise ValueError(
            f"stem waist r={waist['min_r']:.4f} (ratio {waist['ratio_to_max_r']:.3f}) "
            "is outside the designed pinch")

    contact = evidence["contact"]
    flat = contact["flat_contact_radius"]
    if any(flat.get(k) is None for k in ("15mm", "10mm", "5mm", "2mm", "1mm")):
        raise ValueError(f"foot underside has no measurable contact surface (open bottom): {flat}")
    if flat["15mm"] < 0.40:
        raise ValueError(f"foot is not approximately flat: 15 mm tolerance only reaches r={flat['15mm']}")
    if flat["1mm"] > 0.05:
        raise ValueError(f"foot unexpectedly flat at 1 mm: r={flat['1mm']}")
    sag_mm = (contact["vertex_bands"]["15mm"]["max_z"] - contact["lowest_vertex_z"]) * 1000
    if sag_mm > 15:
        raise ValueError(f"foot underside sags {sag_mm:.2f} mm across the contact band")
    if not 1.82 <= zmax <= 1.91 or not 0.56 <= bounds["max_radius"] <= 0.61:
        raise ValueError(
            f"overall proportions changed: height={zmax:.4f} max_radius={bounds['max_radius']:.4f}")

    rings = evidence.get("control_rings") or []
    if len(rings) < 12:
        raise ValueError(f"control cage is missing rings: found {len(rings)}")
    ring_z = [r["z"] for r in rings]
    if any(b <= a for a, b in zip(ring_z, ring_z[1:])):
        raise ValueError(f"control ring heights are not strictly increasing: {ring_z}")
    semantic_rings = (
        ("底面", 0.02, 0.55), ("杯脚肩部", 0.13, 0.37),
        ("梗底", 0.26, 0.095), ("梗中收腰", 0.41, 0.085), ("梗顶", 0.68, 0.115),
        ("下腹", 1.06, 0.40), ("最大杯腹", 1.28, 0.589), ("杯口", 1.86, 0.52),
    )
    matched = {}
    profile_z = []
    for label, z, r in semantic_rings:
        found = [q for q in rings if abs(q["z"] - z) <= 0.015 and abs(q["r_max"] - r) <= 0.015]
        if not found:
            raise ValueError(f"control ring for {label} (z≈{z}, r≈{r}) is missing or moved: {rings}")
        matched[label] = {"z": found[0]["z"], "r": found[0]["r_max"]}
        profile_z.append(found[0]["z"])
    if any(b <= a for a, b in zip(profile_z, profile_z[1:])):
        raise ValueError(f"outer profile heights are not monotonic: {profile_z}")
    rim_ring = rings[-1]
    if abs(rim_ring["z"] - 1.86) > 0.015 or abs(rim_ring["r_max"] - 0.52) > 0.015:
        raise ValueError(f"rim control ring is outside the designed mouth: {rim_ring}")

    cavity = evidence.get("cavity") or {}
    volume = cavity.get("volume_m3")
    if volume is None or not 0.70 <= volume <= 1.05:
        raise ValueError(f"cavity volume {volume} m³ is outside the designed 700–1050 L vessel")
    depth = round(zmax - top["z"], 4)
    if depth < 1.80:
        raise ValueError(f"cavity depth {depth} m is shallower than the designed 1.80 m")
    return {
        "closed": True,
        "euler": topo["euler"],
        "genus": topo["genus"],
        "self_intersections": 0,
        "inner_floor_z": top["z"],
        "underside_z": bottom["z"],
        "cavity_depth": depth,
        "cavity_volume_m3": volume,
        "cavity_liters": cavity.get("liters"),
        "min_wall_thickness_m": true_min["distance"],
        "min_wall_where": {"inner": true_min["inner_point"], "outer": true_min["outer_point"]},
        "min_wall_thickness_sampled_m": min_wall["distance"],
        "min_wall_where_sampled": {"inner": min_wall["inner_point"], "outer": min_wall["outer_point"]},
        "wall_thickness_radial_m": {str(r["z"]): r["thickness"] for r in radial},
        "control_rings": len(rings),
        "control_profile": matched,
        "stem_waist_r": waist["min_r"],
        "stem_waist_ratio": waist["ratio_to_max_r"],
        "foot_flat_radius_15mm": flat["15mm"],
        "foot_flat_radius_10mm": flat["10mm"],
        "foot_flat_radius_5mm": flat["5mm"],
        "foot_flat_radius_2mm": flat["2mm"],
        "foot_height_sag_mm": round(sag_mm, 2),
        "overall_m": {"height": zmax, "max_radius": bounds["max_radius"]},
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("probe", type=Path)
    args = cli.parse_args()
    try:
        summary = check(json.loads(args.probe.read_text(encoding="utf-8")))
    except ValueError as exc:
        cli.error(str(exc))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
