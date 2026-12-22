"""Validate the formal 35-step FILL goblet probe JSON against its geometry intent.

    python courses/goblet/vessel_evidence.py /tmp/goblet-fill-probe.json

The formal FILL shell (single-wall profile -> FILL bottom -> SUBSURF -> SOLIDIFY)
is now measured and validated with the same shared schema-2 ruler as the cavity
baseline (engine.vessel_geometry + engine.vessel_evidence_core).  Course-specific
design intent lives in CONTRACT: 8 semantic rings, foot flatness, stem waist and
the designed cavity range.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine.vessel_evidence_core import validate_vessel  # noqa: E402

CONTRACT = {
    "rays": {
        "inner_floor_z": (0.005, 0.045),
        "underside_z": (-0.005, 0.005),
        "top_bottom_min_gap_m": 0.012,
        "cavity_depth_min_m": 1.80,
        "top_norm_max_rise_m": 0.90,
        "top_norm_mode": "presence",
        "bottom_norm_z_slack_m": 0.02,
    },
    "wall": {
        "face_center_m": (0.010, 0.020),
        "normal_ray_min_m": (0.010, 0.020),
        "normal_ray_median_m": (0.015, 0.025),
        "true_min_m": (0.008, 0.020),
        "radial_distribution_m": (0.015, 0.035),
        "radial_min_rows": 4,
    },
    "cavity": {
        "volume_m3": (0.70, 1.05),
        "boundary_loops": 1,
        "boundary_edges_min": 32,
        "cap_faces": 1,
        "crosscheck_rel_diff_max": 0.02,
        "inner_min_z_m": (0.01, 0.045),
    },
    "loops": {
        "count_min": 13,
        "graph_is_path": True,
        "angular_uniform": True,
        "radial_rel_std_max": 0.02,
        "profile_corridor": {"rel_tol": 0.15},
        "semantic": [
            {"label": "底面", "z": 0.02, "r": 0.55, "tol_z": 0.015, "tol_r": 0.015},
            {"label": "杯脚肩部", "z": 0.13, "r": 0.37, "tol_z": 0.015, "tol_r": 0.015},
            {"label": "梗底", "z": 0.26, "r": 0.095, "tol_z": 0.015, "tol_r": 0.015},
            {"label": "梗中收腰", "z": 0.41, "r": 0.085, "tol_z": 0.015, "tol_r": 0.015},
            {"label": "梗顶", "z": 0.68, "r": 0.115, "tol_z": 0.015, "tol_r": 0.015},
            {"label": "下腹", "z": 1.06, "r": 0.40, "tol_z": 0.015, "tol_r": 0.015},
            {"label": "最大杯腹", "z": 1.28, "r": 0.589, "tol_z": 0.015, "tol_r": 0.015},
            {"label": "杯口", "z": 1.86, "r": 0.52, "tol_z": 0.015, "tol_r": 0.015},
        ],
    },
    "stem_waist": {"r_m": (0.085, 0.10), "ratio_max": 0.20, "z_m": (0.25, 0.75)},
    "foot": {"flat_15mm_min_m": 0.40, "flat_2mm_max_m": 0.06,
             "flat_5mm_max_m": 0.20, "flat_1mm_max_m": 0.06},
    "overall": {"height_m": (1.82, 1.91), "max_radius_m": (0.56, 0.61)},
}


def check(evidence):
    return validate_vessel(evidence, CONTRACT, "goblet_fill")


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
