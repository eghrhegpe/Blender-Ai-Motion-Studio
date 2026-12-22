"""Independent counterfactual study for coverage-certificate strength.

This module does not change production thresholds or the existing nine-shape
evidence.  It asks one question: do the current 20 mm peak-location and
peak-bracket tolerances actually support the declared 1 mm minimum feature
half-width?

Two experiments are pure analytic / pure Python:

1. Two equal-height local cosine peaks on the drum domain.  The reference grid
   is the 0.001 m closed grid; a candidate grid is anchored on the secondary
   peak so sampled_max equals reference_max while the primary peak may be
   completely missed.  We sweep half-widths 1/2/4 mm, peak separation and local
   sampling step, and compare current certificate decisions against candidate
   scale-aware rules.
2. Worst-phase single-feature gap sweep, showing what local gap is needed to
   guarantee >= 50 % capture of a cosine bump (half-width rule versus full-width
   rule).

It also re-checks the committed nine-shape evidence under candidate rules,
without rewriting that evidence.

Usage:
  python3 courses/lathe_intent/variants/sampling_certificate_counterfactual.py
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for _p in (str(HERE), str(ROOT / "engine")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lathe_intent as li  # noqa: E402
from expressiveness_shared import discover_intents, read_json, sample_zs, write_json  # noqa: E402
import sampling_contract_study as study  # noqa: E402

DEFAULT_OUT = HERE / "sampling_certificate_counterfactual_evidence.json"
EVIDENCE_PATH = HERE / "sampling_contract_study_evidence.json"
AMPLITUDE_M = 0.01
HALF_WIDTHS_M = (0.001, 0.002, 0.004)
SEPARATIONS_M = (0.002, 0.004, 0.006, 0.008, 0.010, 0.012, 0.016, 0.018)
LOCAL_STEPS_M = (0.001, 0.002, 0.004, 0.008, 0.016, 0.020)
CANDIDATE_SCALES_M = (0.001, 0.002, 0.0025, 0.0045)
DETECTION_THRESHOLD = 0.5


def bump(z, center, half_width, amplitude=AMPLITUDE_M):
    distance = abs(float(z) - float(center))
    if distance >= half_width:
        return 0.0
    return amplitude * 0.5 * (1.0 + math.cos(math.pi * distance / half_width))


def two_peak_profile(z, primary_z, secondary_z, half_width, amplitude=AMPLITUDE_M):
    """Two equal-height bumps; max keeps both peak heights independently readable."""
    return max(bump(z, primary_z, half_width, amplitude),
               bump(z, secondary_z, half_width, amplitude))


def anchored_grid(surface, anchor, step):
    """Closed grid with max gap <= step, anchored on the secondary peak."""
    start = round(surface.base_z + study.BOTTOM_MARGIN, 6)
    stop = round(surface.top - study.TOP_MARGIN_ACCEPTANCE, 6)
    key = round(float(surface.key_z), 6)
    points = {start, stop, key, round(float(anchor), 6)}
    points.update(round(float(z), 6) for z in np.arange(anchor, stop + 1e-9, step))
    points.update(round(float(z), 6) for z in np.arange(anchor - step, start - 1e-9, -step))
    return sorted(points)


def worst_phase_detection_fraction(half_width, gap):
    """Worst phase: feature center sits midway between two samples."""
    nearest = gap / 2.0
    if nearest >= half_width:
        return 0.0
    return 0.5 * (1.0 + math.cos(math.pi * nearest / half_width))


def candidate_variants(cert, half_width):
    common = bool(
        cert["endpoints_covered"] and cert["target_key_anchored"]
        and cert["max_gap_within_base"] and cert["peak_value_consistent"])
    bracket = cert.get("reference_peak_bracket_m")
    location = cert.get("peak_location_delta_m")
    full_width = 2.0 * half_width
    eps = 1e-9
    gap_full = bracket is not None and bracket <= full_width + eps
    gap_half = bracket is not None and bracket <= half_width + eps
    loc_full = location is not None and location <= full_width + eps
    loc_half = location is not None and location <= half_width + eps
    return {
        "current": bool(cert.get("coarse_feature_coverage_verified",
                                  cert["feature_coverage_verified"])),
        "local_gap_le_full_width": bool(common and gap_full),
        "local_gap_le_half_width": bool(common and gap_half),
        "location_le_full_width": bool(common and loc_full),
        "location_le_half_width": bool(common and loc_half),
        "full_width_combined": bool(common and gap_full and loc_full),
        "half_width_combined": bool(common and gap_half and loc_half),
    }


def two_peak_experiment(surface=None):
    if surface is None:
        surface = li.ShapeSpec(read_json(discover_intents()["drum_vessel"]))
    start = surface.base_z + study.BOTTOM_MARGIN
    secondary_z = round(start + 0.20, 6)  # 0.270 m on drum
    reference_zs = sample_zs(surface, study.REFERENCE_STEP_M, include_end=True)
    cases = []
    for half_width in HALF_WIDTHS_M:
        for separation in SEPARATIONS_M:
            primary_z = round(secondary_z - separation, 6)
            reference_errors = [
                two_peak_profile(z, primary_z, secondary_z, half_width)
                for z in reference_zs]
            reference_metrics = study.radial_metrics_from_errors(reference_zs, reference_errors)
            for step in LOCAL_STEPS_M:
                zs = anchored_grid(surface, secondary_z, step)
                errors = [two_peak_profile(z, primary_z, secondary_z, half_width) for z in zs]
                metrics = study.radial_metrics_from_errors(zs, errors)
                cert = study.coverage_certificate(surface, zs, metrics, reference_metrics)
                primary_fraction = max(
                    (bump(z, primary_z, half_width) for z in zs), default=0.0) / AMPLITUDE_M
                variants = candidate_variants(cert, half_width)
                row = {
                    "half_width_m": half_width,
                    "separation_m": separation,
                    "primary_z": round(primary_z, 4),
                    "secondary_z": round(secondary_z, 4),
                    "local_step_m": step,
                    "sample_count": len(zs),
                    "reference_worst_z": cert["reference_worst_z"],
                    "sampled_worst_z": cert["sampled_worst_z"],
                    "reference_peak_bracket_m": cert["reference_peak_bracket_m"],
                    "peak_location_delta_m": cert["peak_location_delta_m"],
                    "peak_value_delta_m": cert["peak_value_delta_m"],
                    "primary_detection_fraction": round(primary_fraction, 6),
                    "variants": variants,
                    "false_positive_current": bool(
                        variants["current"] and primary_fraction < DETECTION_THRESHOLD),
                }
                cases.append(row)

    variant_names = list(cases[0]["variants"])
    summary = {}
    for name in variant_names:
        selected = [r for r in cases if r["variants"][name]]
        false_positives = [r for r in selected
                           if r["primary_detection_fraction"] < DETECTION_THRESHOLD]
        summary[name] = {
            "certified_or_accepted": len(selected),
            "false_positives": len(false_positives),
            "false_positive_by_half_width": {
                str(w): sum(1 for r in false_positives if r["half_width_m"] == w)
                for w in HALF_WIDTHS_M},
        }
    targeted = []
    for half_width, separation, step in (
        (0.001, 0.002, 0.020),
        (0.001, 0.010, 0.020),
        (0.001, 0.018, 0.020),
        (0.002, 0.010, 0.004),
    ):
        targeted.append(next(
            r for r in cases
            if r["half_width_m"] == half_width
            and r["separation_m"] == separation
            and r["local_step_m"] == step))
    return {
        "meta": {
            "surface": "drum_vessel intent",
            "domain_m": [round(start, 4), round(surface.top - study.TOP_MARGIN_ACCEPTANCE, 4)],
            "amplitude_m": AMPLITUDE_M,
            "reference_step_m": study.REFERENCE_STEP_M,
            "half_widths_m": list(HALF_WIDTHS_M),
            "separations_m": list(SEPARATIONS_M),
            "local_steps_m": list(LOCAL_STEPS_M),
            "profile": "max of two equal-height cosine bumps; reference grid closed 0.001 m",
            "primary_detection_definition": "max sampled primary-bump value / amplitude; 0.5 threshold",
            "thresholds_changed": False,
        },
        "summary": summary,
        "targeted_cases": targeted,
        "cases": cases,
    }


def gap_sweep():
    rows = []
    for half_width in HALF_WIDTHS_M:
        for gap in LOCAL_STEPS_M:
            fraction = worst_phase_detection_fraction(half_width, gap)
            rows.append({
                "half_width_m": half_width,
                "full_width_m": 2.0 * half_width,
                "local_gap_m": gap,
                "worst_phase_detection_fraction": round(fraction, 6),
                "meets_50pct": bool(fraction >= DETECTION_THRESHOLD),
                "gap_le_full_width": bool(gap <= 2.0 * half_width + 1e-9),
                "gap_le_half_width": bool(gap <= half_width + 1e-9),
            })
    return {
        "meta": {
            "phase": "worst case: feature center midway between samples",
            "formula": "0.5*(1+cos(pi*(gap/2)/half_width)) for gap<2*half_width, else 0",
        },
        "rows": rows,
    }


def real_nine_assessment():
    if not EVIDENCE_PATH.is_file():
        return {"available": False}
    doc = read_json(EVIDENCE_PATH)
    shapes = doc.get("shapes", {})
    by_scale = {}
    for scale in CANDIDATE_SCALES_M:
        rows = {}
        for name, record in sorted(shapes.items()):
            cert = record["substep"]["curvature_residual"]["certificate"]
            bracket = cert.get("reference_peak_bracket_m")
            location = cert.get("peak_location_delta_m")
            base = bool(cert.get("coarse_feature_coverage_verified",
                                 cert.get("feature_coverage_verified")))
            gap_full = bool(base and bracket is not None and bracket <= 2.0 * scale + 1e-9)
            gap_half = bool(base and bracket is not None and bracket <= scale + 1e-9)
            loc_full = bool(base and location is not None and location <= 2.0 * scale + 1e-9)
            loc_half = bool(base and location is not None and location <= scale + 1e-9)
            rows[name] = {
                "current_feature_coverage_verified": base,
                "reference_peak_bracket_m": bracket,
                "peak_location_delta_m": location,
                "gap_le_full_width": gap_full,
                "gap_le_half_width": gap_half,
                "location_le_full_width": loc_full,
                "location_le_half_width": loc_half,
                "full_width_combined": bool(gap_full and loc_full),
                "half_width_combined": bool(gap_half and loc_half),
                "required_half_width_for_gap_full": (
                    None if bracket is None else round(bracket / 2.0, 6)),
                "required_half_width_for_gap_half": bracket,
            }
        by_scale[str(scale)] = {
            "passed_gap_full_width": sorted(n for n, r in rows.items() if r["gap_le_full_width"]),
            "passed_gap_half_width": sorted(n for n, r in rows.items() if r["gap_le_half_width"]),
            "passed_location_full_width": sorted(n for n, r in rows.items() if r["location_le_full_width"]),
            "passed_full_width_combined": sorted(n for n, r in rows.items() if r["full_width_combined"]),
            "passed_half_width_combined": sorted(n for n, r in rows.items() if r["half_width_combined"]),
            "counts": {
                "current": sum(1 for r in rows.values() if r["current_feature_coverage_verified"]),
                "gap_full_width": sum(1 for r in rows.values() if r["gap_le_full_width"]),
                "gap_half_width": sum(1 for r in rows.values() if r["gap_le_half_width"]),
                "location_full_width": sum(1 for r in rows.values() if r["location_le_full_width"]),
                "full_width_combined": sum(1 for r in rows.values() if r["full_width_combined"]),
                "half_width_combined": sum(1 for r in rows.values() if r["half_width_combined"]),
            },
        }
    brackets = [r["substep"]["curvature_residual"]["certificate"].get("reference_peak_bracket_m")
                for r in shapes.values()]
    locations = [r["substep"]["curvature_residual"]["certificate"].get("peak_location_delta_m")
                 for r in shapes.values()]
    return {
        "available": True,
        "source_evidence": EVIDENCE_PATH.name,
        "shape_count": len(shapes),
        "observed_reference_peak_bracket_max_m": max(brackets) if brackets else None,
        "observed_peak_location_delta_max_m": max(locations) if locations else None,
        "by_candidate_declared_half_width_m": by_scale,
    }


def validator_adversarial_assessment():
    """Run the strict scale-refined validator itself on the two-peak matrix.

    Unlike `two_peak_experiment` (which constructs arbitrary candidate grids),
    this executes the actual deterministic strategy: target-curvature seed grid,
    residual bisection, then observed-peak-neighborhood refinement.  The
    certificate must reject any case where the primary peak is missed.
    """
    surface = li.ShapeSpec(read_json(discover_intents()["drum_vessel"]))
    start = surface.base_z + study.BOTTOM_MARGIN
    stop = surface.top - study.TOP_MARGIN_ACCEPTANCE
    secondary_z = round(start + 0.20, 6)
    reference_zs = sample_zs(surface, study.REFERENCE_STEP_M, include_end=True)
    rows = []

    for half_width in HALF_WIDTHS_M:
        for separation in SEPARATIONS_M:
            primary_z = round(secondary_z - separation, 6)

            class _TwoPeakProbe:
                def error(self, z):
                    return two_peak_profile(z, primary_z, secondary_z, half_width)

                def radius(self, z):
                    return float(surface.r(z)) + self.error(z)

                def sample_errors(self, zs):
                    return [self.error(z) for z in zs]

            probe = _TwoPeakProbe()
            seed_zs = study._curvature_seed_grid(surface, start, stop)
            residual_zs, residual_evals = study._residual_refine(probe, surface, seed_zs)
            refined_zs, added, refine_meta = study._peak_neighborhood_refine(
                probe, start, stop, residual_zs)
            errors = probe.sample_errors(refined_zs)
            metrics = study.radial_metrics_from_errors(refined_zs, errors)
            ref_errors = probe.sample_errors(reference_zs)
            ref_metrics = study.radial_metrics_from_errors(reference_zs, ref_errors)
            cert = study.coverage_certificate(surface, refined_zs, metrics, ref_metrics)
            primary_fraction = max(
                (bump(z, primary_z, half_width) for z in refined_zs), default=0.0) / AMPLITUDE_M
            certified = bool(cert["feature_coverage_verified"])
            hidden = primary_fraction < DETECTION_THRESHOLD
            rows.append({
                "half_width_m": half_width,
                "separation_m": separation,
                "primary_z": round(primary_z, 4),
                "secondary_z": round(secondary_z, 4),
                "seed_count": len(seed_zs),
                "sample_count": len(refined_zs),
                "evaluations": residual_evals + added,
                "added_peak_points": refine_meta["added_points"],
                "primary_detection_fraction": round(primary_fraction, 6),
                "reference_peak_bracket_m": cert["reference_peak_bracket_m"],
                "peak_location_delta_m": cert["peak_location_delta_m"],
                "peak_value_delta_m": cert["peak_value_delta_m"],
                "certified": certified,
                "declared_scale_gap_ok": cert["declared_scale_gap_ok"],
                "declared_scale_location_ok": cert["declared_scale_location_ok"],
                "false_positive": bool(certified and hidden),
                "fail_closed_hidden_peak": bool(not certified and hidden),
            })
    certified_rows = [row for row in rows if row["certified"]]
    summary = {
        "case_count": len(rows),
        "certified": len(certified_rows),
        "certified_and_primary_detected": sum(
            1 for row in certified_rows
            if row["primary_detection_fraction"] >= DETECTION_THRESHOLD),
        "false_positives": sum(1 for row in rows if row["false_positive"]),
        "fail_closed_hidden_peak": sum(
            1 for row in rows if row["fail_closed_hidden_peak"]),
        "min_primary_fraction_when_certified": (
            min(row["primary_detection_fraction"] for row in certified_rows)
            if certified_rows else None),
        "by_half_width": {
            str(w): {
                "cases": sum(1 for row in rows if row["half_width_m"] == w),
                "certified": sum(
                    1 for row in rows if row["half_width_m"] == w and row["certified"]),
                "false_positives": sum(
                    1 for row in rows if row["half_width_m"] == w and row["false_positive"]),
                "fail_closed_hidden_peak": sum(
                    1 for row in rows
                    if row["half_width_m"] == w and row["fail_closed_hidden_peak"]),
            } for w in HALF_WIDTHS_M
        },
    }
    return {"meta": {
        "surface": "drum_vessel intent",
        "reference_step_m": study.REFERENCE_STEP_M,
        "peak_refine_step_m": study.PEAK_REFINE_STEP_M,
        "note": "actual strict validator strategy; no reference peak used by strategy",
    }, "summary": summary, "cases": rows}


def build_report():
    return {
        "meta": {
            "schema": 1,
            "scope": ("independent certificate-strength counterfactual; "
                      "legacy coarse rule vs candidate declared-scale rules"),
            "thresholds_changed": False,
            "minimum_declared_feature_half_width_m_current": study.MIN_DECLARED_FEATURE_HALF_WIDTH_M,
            "current_max_gap_m": study.MAX_GAP_M,
            "current_peak_location_tolerance_m": study.PEAK_LOCATION_TOL_M,
            "current_peak_consistency_margin_m": study.PEAK_CONSISTENCY_MARGIN_M,
        },
        "two_peak_counterfactual": two_peak_experiment(),
        "worst_phase_gap_sweep": gap_sweep(),
        "real_nine_assessment": real_nine_assessment(),
        "validator_adversarial_assessment": validator_adversarial_assessment(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)
    report = build_report()
    write_json(args.out, report)
    summary = report["two_peak_counterfactual"]["summary"]
    print(f"[certificate] wrote {args.out}")
    for name, item in summary.items():
        print(f"[certificate] {name}: accepted={item['certified_or_accepted']} "
              f"false_positive={item['false_positives']}")
    adversarial = report["validator_adversarial_assessment"]["summary"]
    print("[certificate] validator adversarial: "
          f"certified={adversarial['certified']}/{adversarial['case_count']} "
          f"false_positive={adversarial['false_positives']} "
          f"fail_closed_hidden={adversarial['fail_closed_hidden_peak']}")
    assessment = report["real_nine_assessment"]
    if assessment.get("available"):
        print("[certificate] real nine max bracket="
              f"{assessment['observed_reference_peak_bracket_max_m']} "
              f"max location delta={assessment['observed_peak_location_delta_max_m']}")
        for scale, entry in assessment["by_candidate_declared_half_width_m"].items():
            print(f"[certificate] scale={scale}: {entry['counts']}")


if __name__ == "__main__":
    main()