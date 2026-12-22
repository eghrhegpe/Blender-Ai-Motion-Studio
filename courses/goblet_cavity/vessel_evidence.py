"""Validate a vessel probe JSON against the goblet lesson's static contract.

    python courses/goblet_cavity/vessel_evidence.py /tmp/goblet-probe.json

The geometry contract is authored here, independently from the lesson/variant
generators; the shared validation logic lives in vessel_evidence_core.py.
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
        "inner_floor_z": (1.02, 1.06),
        "underside_z": (-0.001, 0.005),
        "top_bottom_min_gap_m": 0.90,
        "cavity_depth_min_m": 0.80,
        "top_norm_max_rise_m": 0.08,
        "bottom_norm_z_slack_m": 0.015,
    },
    "wall": {
        "face_center_m": (0.012, 0.04),
        "normal_ray_min_m": (0.012, 0.04),
        "normal_ray_median_m": (0.025, 0.08),
        "true_min_m": (0.008, 0.025),
        "radial_distribution_m": (0.015, 0.12),
        "radial_min_rows": 4,
    },
    "cavity": {
        "volume_m3": (0.50, 0.65),
        "boundary_loops": 1,
        "boundary_edges_min": 32,
        "cap_faces": 1,
        "crosscheck_rel_diff_max": 0.02,
        "inner_min_z_m": (0.95, 1.10),
    },
    "loops": {
        "count_min": 15,
        "graph_is_path": True,
        "angular_uniform": True,
        "radial_rel_std_max": 0.02,
        "semantic": [
            {"label": "底面", "z": 0.0, "r": 0.52, "tol_z": 0.015, "tol_r": 0.012},
            {"label": "杯脚边沿", "z": 0.06, "r": 0.55, "tol_z": 0.015, "tol_r": 0.012},
            {"label": "杯脚肩部", "z": 0.17, "r": 0.37, "tol_z": 0.015, "tol_r": 0.012},
            {"label": "梗底", "z": 0.30, "r": 0.095, "tol_z": 0.015, "tol_r": 0.012},
            {"label": "梗中收腰", "z": 0.51, "r": 0.082, "tol_z": 0.015, "tol_r": 0.012},
            {"label": "梗顶", "z": 0.72, "r": 0.115, "tol_z": 0.015, "tol_r": 0.012},
            {"label": "下腹", "z": 1.10, "r": 0.40, "tol_z": 0.015, "tol_r": 0.012},
            {"label": "最大杯腹", "z": 1.32, "r": 0.589, "tol_z": 0.015, "tol_r": 0.012},
            {"label": "杯口外沿", "z": 1.90, "r": 0.52, "tol_z": 0.015, "tol_r": 0.012},
            {"label": "杯口内沿", "z": 1.90, "r": 0.49, "tol_z": 0.015, "tol_r": 0.012},
        ],
    },
    "stem_waist": {"r_m": (0.07, 0.105), "ratio_max": 0.20, "z_m": (0.25, 0.75)},
    "foot": {"flat_15mm_min_m": 0.35, "flat_2mm_max_m": 0.06, "flat_5mm_max_m": 0.20},
    "overall": {"height_m": (1.85, 1.91), "max_radius_m": (0.52, 0.57)},
}


def check(evidence):
    return validate_vessel(evidence, CONTRACT, "goblet")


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