"""Validate the vessel probe JSON against the goblet lesson's geometry intent.

    python courses/goblet_cavity/vessel_evidence.py /tmp/goblet-probe.json

Exit 0 and print the accepted evidence on success; exit nonzero with the failed
intent on stderr. A closed manifold is necessary but not sufficient: the top
rays must land on a sealed inner floor, not the rim or the table, and the mesh
must not self-intersect.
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
            "a watertight vessel must be a genus-0 solid")
    if evidence["self_intersections"]["pairs"]:
        raise ValueError(
            f"evaluated mesh self-intersects in {evidence['self_intersections']['pairs']} face pairs")

    rays = evidence["rays"]
    bounds = evidence["bounds"]
    zmax = bounds["z_max"]
    top = rays.get("top_center")
    bottom = rays.get("bottom_center")
    if top is None:
        raise ValueError("top-center ray passed through the vessel: the mouth has no floor")
    if bottom is None:
        raise ValueError("bottom-center ray passed through the vessel: the foot is open")
    if top["z"] > zmax - 0.5:
        raise ValueError(
            f"top-center ray hit z={top['z']:.4f} (top cap) instead of an inner floor; "
            "there is no cavity to hold water")
    if not 0.95 <= top["z"] <= 1.10:
        raise ValueError(f"inner floor at z={top['z']:.4f} is outside the designed cavity base")
    if bottom["z"] > 0.005:
        raise ValueError(f"foot underside at z={bottom['z']:.4f} is not the outer bottom")
    if top["z"] - bottom["z"] < 0.9:
        raise ValueError(
            f"inner floor (z={top['z']:.4f}) sits too close to the underside (z={bottom['z']:.4f}); "
            "the cavity would tunnel into the stem")
    for key in ("top_r0.30", "top_nx0.30", "top_ny0.30", "top_r0.05"):
        h = rays.get(key)
        if h is None or not 0.98 <= h["z"] <= 1.16:
            raise ValueError(f"inner floor ray {key} did not hit the sealed cavity base: {h}")

    for row in evidence["wall_thickness"]:
        t = row["thickness"]
        if t is None:
            raise ValueError(f"no closed wall found at z={row['z']}: {row}")
        if row["z"] < 1.25 and not 0.015 <= t <= 0.07:
            raise ValueError(f"lower bowl wall at z={row['z']} is {t:.4f} m, outside 15-70 mm")
        if 1.25 <= row["z"] < 1.80 and not 0.015 <= t <= 0.06:
            raise ValueError(f"bowl wall at z={row['z']} is {t:.4f} m, outside 15-60 mm")
        if row["z"] >= 1.80 and not 0.01 <= t <= 0.03:
            raise ValueError(f"rim lip at z={row['z']} is {t:.4f} m, outside 10-30 mm")

    waist = evidence["stem_waist"]
    if not 0.05 <= waist["min_r"] <= 0.11 or waist["ratio_to_max_r"] > 0.20:
        raise ValueError(
            f"stem waist r={waist['min_r']:.4f} (ratio {waist['ratio_to_max_r']:.3f}) "
            "is outside the designed pinch")

    contact = evidence["contact"]
    flat = contact["flat_contact_radius"]
    if any(flat.get(k) is None for k in ("15mm", "10mm", "5mm", "2mm", "1mm")):
        raise ValueError(f"foot underside has no measurable contact surface (open bottom): {flat}")
    if flat["15mm"] < 0.35:
        raise ValueError(f"foot is not approximately flat: 15 mm tolerance only reaches r={flat['15mm']}")
    if flat["1mm"] > 0.05:
        raise ValueError(f"foot unexpectedly flat at 1 mm: r={flat['1mm']}")
    if not 1.85 <= zmax <= 1.91 or not 0.52 <= bounds["max_radius"] <= 0.57:
        raise ValueError(
            f"overall proportions changed: height={zmax:.4f} max_radius={bounds['max_radius']:.4f}")

    rings = evidence.get("control_rings") or []
    if len(rings) < 10:
        raise ValueError(f"control cage is missing rings: found {len(rings)}")
    ring_z = [r["z"] for r in rings]
    if any(b <= a for a, b in zip(ring_z, ring_z[1:])):
        raise ValueError(f"control ring heights are not strictly increasing: {ring_z}")
    semantic_rings = (
        ("底面", 0.0, 0.52), ("杯脚边沿", 0.06, 0.55), ("杯脚肩部", 0.17, 0.37),
        ("梗底", 0.30, 0.095), ("梗中收腰", 0.51, 0.082), ("梗顶", 0.72, 0.115),
        ("下腹", 1.10, 0.40), ("最大杯腹", 1.32, 0.589), ("杯口", 1.90, 0.52),
    )
    matched = {}
    profile_z = []
    for label, z, r in semantic_rings:
        found = [q for q in rings if abs(q["z"] - z) <= 0.015 and abs(q["r_max"] - r) <= 0.012]
        if not found:
            raise ValueError(f"control ring for {label} (z≈{z}, r≈{r}) is missing or moved: {rings}")
        matched[label] = {"z": found[0]["z"], "r": found[0]["r_max"]}
        profile_z.append(found[0]["z"])
    if any(b <= a for a, b in zip(profile_z, profile_z[1:])):
        raise ValueError(f"outer profile heights are not monotonic: {profile_z}")
    rim_ring = rings[-1]
    if abs(rim_ring["z"] - 1.90) > 0.015 or abs(rim_ring["r_min"] - 0.49) > 0.02:
        raise ValueError(f"rim control ring does not carry inner/outer wall thickness: {rim_ring}")

    wall = evidence.get("wall") or {}
    min_wall = wall.get("min_wall")
    if not min_wall:
        raise ValueError("probe did not classify inner and outer surfaces for wall thickness")
    if not 0.004 <= min_wall["distance"] <= 0.03:
        raise ValueError(
            f"minimum inner-to-outer wall thickness is {min_wall['distance']:.4f} m; "
            "outside 4–30 mm for this design")
    cavity = evidence.get("cavity") or {}
    volume = cavity.get("volume_m3")
    if volume is None or not 0.35 <= volume <= 0.80:
        raise ValueError(f"cavity volume {volume} m³ is outside the designed 350–800 L vessel")
    return {
        "closed": True,
        "euler": topo["euler"],
        "genus": topo["genus"],
        "self_intersections": 0,
        "inner_floor_z": top["z"],
        "underside_z": bottom["z"],
        "cavity_depth": round(zmax - top["z"], 4),
        "cavity_volume_m3": volume,
        "cavity_liters": cavity.get("liters"),
        "min_wall_thickness_m": min_wall["distance"],
        "min_wall_where": {"inner": min_wall["inner_point"], "outer": min_wall["outer_point"]},
        "wall_thickness_radial_m": {str(r["z"]): r["thickness"] for r in evidence["wall_thickness"]},
        "control_rings": len(rings),
        "control_profile": matched,
        "stem_waist_r": waist["min_r"],
        "stem_waist_ratio": waist["ratio_to_max_r"],
        "foot_flat_radius_15mm": flat["15mm"],
        "foot_flat_radius_10mm": flat["10mm"],
        "foot_flat_radius_5mm": flat["5mm"],
        "foot_flat_radius_2mm": flat["2mm"],
        "foot_height_sag_mm": round(
            (contact["vertex_bands"]["15mm"]["max_z"] - contact["lowest_vertex_z"]) * 1000, 2),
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