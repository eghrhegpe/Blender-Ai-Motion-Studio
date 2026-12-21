"""Assert generic vessel geometry for both proportion-transfer variants.

Usage: python3 courses/goblet_cavity/variants/verify_variants.py /tmp/variants
where /tmp/variants/<name>/probe.json is the output of vessel_probe.py.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(name, exp, probe):
    rings = probe["control_rings"]
    ev = probe["evaluated"]
    errs = []
    if ev["closed"] is not True:
        errs.append("not closed")
    if ev["genus"] != 0:
        errs.append(f"genus={ev['genus']}")
    if ev["boundary_edges"] != 0 or ev["nonmanifold_edges"] != 0:
        errs.append("non-manifold boundary")
    if probe["self_intersections"]["pairs"] != 0:
        errs.append("self-intersections")
    # Outer ring profile is strictly monotonic in z.
    zs = [r["z"] for r in rings]
    if any(b <= a + 1e-4 for a, b in zip(zs, zs[1:])):
        errs.append("ring z not monotonic")
    # Each semantic ring target has a matching cage ring.
    matched = []
    for zt, rt in exp["rings"]:
        best = min(rings, key=lambda r: abs(r["z"] - zt) + abs(r["r_max"] - rt))
        ok = abs(best["z"] - zt) <= 0.015 and abs(best["r_max"] - rt) <= 0.015
        matched.append(ok)
        if not ok:
            errs.append(f"ring ({zt},{rt}) nearest ({best['z']},{best['r_max']})")
    rim = rings[-1]
    if abs(rim["r_min"] - (exp["R0"] - exp["inset"])) > 0.02:
        errs.append(f"rim inner {rim['r_min']} != {exp['R0'] - exp['inset']}")
    d = probe["wall"]["min_wall"]["distance"]
    if not (0.004 <= d <= 0.03):
        errs.append(f"min wall {d}")
    vol = probe["cavity"]["liters"]
    lo, hi = exp["volume_liters"]
    if not (lo <= vol <= hi):
        errs.append(f"cavity {vol}L outside {lo}-{hi}L")
    max_cage = max(rt for _, rt in exp["rings"])
    if not (0.85 * max_cage <= probe["bounds"]["max_radius"] <= max_cage):
        errs.append("max radius out of range")
    if not (0.95 * exp["H"] <= probe["bounds"]["z_max"] <= exp["H"]):
        errs.append("height out of range")
    return {"name": name, "ok": not errs, "errors": errs,
            "closed": ev["closed"], "genus": ev["genus"],
            "semantic_rings_matched": f"{sum(matched)}/{len(matched)}",
            "ring_count": len(rings), "min_wall_mm": round(d * 1000, 2),
            "cavity_liters": vol, "height_m": probe["bounds"]["z_max"],
            "max_radius_m": probe["bounds"]["max_radius"]}


def main():
    root = Path(sys.argv[1])
    manifest = json.loads((HERE / "variants_manifest.json").read_text(encoding="utf-8"))
    out, ok_all = [], True
    for name, exp in manifest.items():
        res = check(name, exp, json.loads((root / name / "probe.json").read_text(encoding="utf-8")))
        ok_all &= res["ok"]
        out.append(res)
        print(json.dumps(res, ensure_ascii=False))
    print("ALL PASS" if ok_all else "FAIL")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()