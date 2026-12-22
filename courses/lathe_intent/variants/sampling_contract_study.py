"""P0 sampling-contract study: production endpoint contract, 9-shape regression, sub-step sampling.

Since schema 2 the production ``lathe_intent.ShapeSpec.dense_samples`` endpoint
contract is closed (legacy open grid kept only as a historical comparison).
Since schema 3 ``feature_coverage_verified`` requires the strict declared-scale
rule (peak-neighborhood bracket and peak-location delta <= declared half width
1 mm) on a validator that locally densifies around observed residual peaks;
the earlier coarse 20 mm rule is retained separately as
``coarse_feature_coverage_verified``.  The study:

* reconstructs the nine converged control-C shapes directly from committed
  evidence JSONs (auto-discovered ``ring_z_final`` / ``control_radii_final``),
  replays each through the unmodified production planner, exports with real
  Blender, runs ``engine/check.py`` and re-measures the evaluated mesh.
* compares the historical open grid, production closed grid, independent
  0.01/0.005/0.001 closed grids, and four sub-step strategies (uniform
  densification, local adaptive chord refinement, curvature/residual driven
  refinement, and curvature/residual + peak-neighborhood scale refinement).
* emits geometry-gated acceptance fields (``sampled_pass``, ``refined_pass``,
  ``feature_coverage_verified``) plus raw ``measurement`` flags, and a scoped
  coverage certificate (symmetric peak value + reference peak location/bracket).
* records provenance (schema, source hashes, planner/measurement hashes,
  Blender version, sampling config hash) and only resumes cached shapes when
  the full provenance matches.

Usage:
  # full real-Blender nine-shape regression (resumable JSON output)
  python3 courses/lathe_intent/variants/sampling_contract_study.py \
      --out /tmp/sampling_contract_study.json --workdir /tmp/p0_sampling_contract

  # pure Python sub-step extremum experiment only (no Blender)
  python3 courses/lathe_intent/variants/sampling_contract_study.py \
      --substep-only --out /tmp/substep_study.json
"""
import argparse
import bisect
import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LATHE = HERE.parent
ROOT = HERE.parents[2]
for _p in (str(HERE), str(ROOT / "engine")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lathe_intent as li  # noqa: E402
import sampling_provenance as sp  # noqa: E402
from expressiveness_shared import (  # noqa: E402
    BUDGET,
    RIM_KEY_BUDGET,
    blender_command,
    budget_checks,
    discover_intents,
    metrics_from_radial,
    read_json,
    sample_zs,
    write_json,
)

TOP_MARGIN_PRODUCTION = 0.015
TOP_MARGIN_ACCEPTANCE = 0.02
BOTTOM_MARGIN = 0.05
PRODUCTION_STEP = 0.03
DENSE_STEPS = (("0.005", 0.005), ("0.001", 0.001))
STUDY_SCHEMA = 3
MAX_GAP_M = 0.02
PEAK_CONSISTENCY_MARGIN_M = 0.0005
PEAK_LOCATION_TOL_M = 0.02
REFERENCE_STEP_M = 0.001
# Explicit scope boundary: the 0.001 m closed reference + curvature/residual
# anchors are only claimed for declared features at least this half-width.
# Narrower features require a finer declared reference or extra anchors.
MIN_DECLARED_FEATURE_HALF_WIDTH_M = 0.001
# Local peak-neighborhood resolution: 1/4 of the declared half-width (0.25 mm).
# Worst-phase midpoint offset is 0.125 mm, keeping a 1 mm half-width cosine bump
# within the 0.5 mm peak-value margin at the study's 0.01 m amplitude scale.
PEAK_REFINE_STEP_M = MIN_DECLARED_FEATURE_HALF_WIDTH_M / 4.0
COVERAGE_SCOPE = (
    "declared target features with half-width >= 0.001 m under independent "
    "0.001 m closed reference; feature_coverage_verified requires endpoints, "
    "target key anchor, max gap <= 0.02 m, symmetric peak-value consistency "
    "<= 0.0005 m, and local peak-neighborhood bracket + peak-location delta "
    "<= 0.001 m (half-width combined rule from "
    "sampling_certificate_counterfactual_evidence.json); not a mathematical "
    "guarantee over arbitrary narrower or undeclared defects"
)


# ---------------------------------------------------------------------------
# Baseline auto-discovery (nine control-C shapes)
# ---------------------------------------------------------------------------
def discover_control_c_cases(variants_dir=HERE):
    """Auto-discover converged control-C final rings for every intent shape.

    Scans ``*evidence*.json`` ``cases``/``probes`` entries carrying
    ``ring_z_final`` and ``control_radii_final``.  Ranking prefers the
    ``C:<shape>`` key, converged cases, and non-probe sections; no shape table
    is hard-coded here.
    """
    variants_dir = Path(variants_dir)
    intents = discover_intents()
    candidates = {}
    for path in sorted(variants_dir.glob("*evidence*.json")):
        try:
            doc = read_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        for section in ("cases", "probes", "control_cases"):
            entries = doc.get(section) or {}
            if not isinstance(entries, dict):
                continue
            for key, entry in entries.items():
                if not isinstance(entry, dict):
                    continue
                ring_z = entry.get("ring_z_final")
                radii = entry.get("control_radii_final")
                if not ring_z or not radii:
                    continue
                shape = entry.get("shape")
                if isinstance(shape, dict):
                    shape = shape.get("name") or shape.get("id")
                if not isinstance(shape, str) or shape not in intents:
                    shape = key.split(":", 1)[-1]
                if shape not in intents:
                    continue
                is_c = key.startswith("C:") or (":" not in key and entry.get("method") in ("C", None))
                converged = entry.get("stop_reason") == "converged" and bool(entry.get("budget_met"))
                rank = (section == "probes", not converged, not is_c, path.name, key)
                if shape not in candidates or rank < candidates[shape][0]:
                    candidates[shape] = (rank, {
                        "shape": shape,
                        "source": path.name,
                        "section": section,
                        "key": key,
                        "ring_z": [float(z) for z in ring_z],
                        "control_radii": [float(r) for r in radii],
                        "stop_reason": entry.get("stop_reason"),
                        "budget_met": entry.get("budget_met"),
                    })
    return {shape: candidates[shape][1] for shape in sorted(candidates)}


# ---------------------------------------------------------------------------
# Sampling contract prototypes / coverage metadata
# ---------------------------------------------------------------------------
def prototype_dense_samples(surface, step=PRODUCTION_STEP, include_end=False):
    """Independent prototype of a production ``dense_samples`` endpoint fix.

    Legacy grid matches ``surface.dense_samples(step)`` exactly when
    ``include_end=False``.  With ``include_end=True`` the explicit domain stop
    ``top - 0.015`` is appended when missing; the production method is untouched.
    """
    start = surface.base_z + BOTTOM_MARGIN
    stop = surface.top - TOP_MARGIN_PRODUCTION
    zs = list(np.arange(start, stop, step))
    if include_end:
        zs.append(stop)
    return sorted(set(round(float(z), 4) for z in zs))


def sampling_metadata(surface, zs, top_margin):
    start = round(surface.base_z + BOTTOM_MARGIN, 6)
    stop = round(surface.top - top_margin, 6)
    gaps = [b - a for a, b in zip(zs[:-1], zs[1:])]
    return {
        "count": len(zs),
        "first": round(float(zs[0]), 6),
        "last": round(float(zs[-1]), 6),
        "domain_start": start,
        "domain_stop": stop,
        "covers_start": abs(zs[0] - start) <= 1e-6,
        "covers_stop": abs(zs[-1] - stop) <= 1e-6,
        "uncovered_tail_m": round(max(0.0, stop - zs[-1]), 6),
        "max_gap_m": round(max(gaps), 6) if gaps else 0.0,
        "p95_method": "numpy.percentile(linear)",
    }


def measure_contract(surface, lesson_path, object_name, label, zs, top_margin):
    radial, _stats, axial = li.measure_case(surface, lesson_path, object_name, zs)
    metrics = metrics_from_radial(radial, axial)
    checks = budget_checks(metrics)
    return {
        "label": label,
        "sampling": sampling_metadata(surface, zs, top_margin),
        "metrics": metrics,
        "budget": checks,
    }


# ---------------------------------------------------------------------------
# Cached radial probe + sub-step sampling strategies
# ---------------------------------------------------------------------------
class RadialProbe:
    """Cached exact copy of ``lathe_intent.measure_case`` radial ray casting."""

    def __init__(self, surface, lesson_path, object_name):
        self.surface = surface
        verts, tris = li.evaluated_snapshot(lesson_path)[object_name]
        self.verts, self.tris = verts, tris
        self.cache = {}

    def radius(self, z):
        key = round(float(z), 6)
        if key not in self.cache:
            hits = li.measure_mod.ray_hits(self.verts, self.tris, [0, 0, float(z)], [1, 0, 0])
            self.cache[key] = float(hits[0]) if hits else None
        return self.cache[key]

    def error(self, z):
        r = self.radius(z)
        return None if r is None else float(r) - float(self.surface.r(z))

    def sample_errors(self, zs):
        return [self.error(z) for z in zs]


def radial_metrics_from_errors(zs, errors):
    pairs = [(float(z), abs(float(e))) for z, e in zip(zs, errors) if e is not None]
    if not pairs:
        return {"count": 0}
    errs = np.array([e for _, e in pairs], float)
    worst_i = int(np.argmax(errs))
    return {
        "sample_count": len(pairs),
        "radial_max": round(float(errs.max()), 4),
        "radial_rms": round(float(np.sqrt(np.mean(errs ** 2))), 4),
        "radial_p95": round(float(np.percentile(errs, 95)), 4),
        "worst_z": round(pairs[worst_i][0], 4),
        "worst_error": round(float(errors[worst_i]), 4),
    }


def _local_adaptive_chord(probe, start, stop, base_step=0.02, geom_tol=0.0005,
                          min_step=0.0003, max_points=6000, include_anchors=()):
    """Measured-geometry chord subdivision: refine where curve deviates from chord."""
    seeds = sorted(set(round(float(z), 6) for z in np.linspace(start, stop,
                    max(1, int(math.ceil((stop - start) / base_step - 1e-9)) + 1))))
    for anchor in include_anchors:
        if start <= anchor <= stop:
            seeds.append(round(float(anchor), 6))
    seeds = sorted(set(seeds))
    radius = {z: probe.radius(z) for z in seeds}
    evaluations = len(seeds)
    kept = set(seeds)
    stack = list(zip(seeds[:-1], seeds[1:]))
    while stack and len(kept) < max_points:
        a, b = stack.pop()
        if b - a <= 2 * min_step:
            continue
        m = round((a + b) / 2.0, 6)
        if m <= a or m >= b:
            continue
        rm = probe.radius(m)
        evaluations += 1
        ra, rb = radius[a], radius[b]
        if None in (ra, rb, rm):
            continue
        chord = (ra + rb) / 2.0
        if abs(rm - chord) > geom_tol:
            radius[m] = rm
            kept.add(m)
            stack.append((a, m))
            stack.append((m, b))
    zs = sorted(kept)
    return zs, evaluations


def _target_curvature(surface, z, h=1e-3):
    return abs((surface.r(z + h) - 2.0 * surface.r(z) + surface.r(z - h)) / (h * h))


def _curvature_seed_grid(surface, start, stop, curv_tol=0.00025, base_step=0.02, min_step=0.001):
    """Target-curvature-driven nonuniform seed grid + key feature anchor."""
    zs = [round(start, 6)]
    z = start
    while z < stop - 1e-9:
        kappa = max(_target_curvature(surface, min(max(z, start + 1e-3), stop - 1e-3)), 1e-9)
        h = math.sqrt(8.0 * curv_tol / kappa)
        h = max(min_step, min(base_step, h))
        z = min(stop, z + h)
        zs.append(round(z, 6))
    key = surface.key_z
    if start <= key <= stop:
        zs.append(round(float(key), 6))
    return sorted(set(zs))


def _residual_refine(probe, surface, zs, err_tol=0.0005, min_step=0.001,
                     high_error_trigger=0.004, high_error_gap=0.005, max_points=6000):
    """Residual-driven bisection on the error curve (midpoint deviation + near-budget)."""
    zs = sorted(set(round(float(z), 6) for z in zs))
    errors = {z: probe.error(z) for z in zs}
    evaluations = len(zs)
    kept = set(zs)
    stack = list(zip(zs[:-1], zs[1:]))
    while stack and len(kept) < max_points:
        a, b = stack.pop()
        gap = b - a
        if gap <= 2 * min_step:
            continue
        m = round((a + b) / 2.0, 6)
        if m <= a or m >= b:
            continue
        em = probe.error(m)
        evaluations += 1
        ea, eb = errors[a], errors[b]
        if None in (ea, eb, em):
            continue
        dev = abs(em - 0.5 * (ea + eb))
        near_budget = max(abs(ea), abs(eb), abs(em)) > high_error_trigger and gap > high_error_gap
        if dev > err_tol or near_budget:
            errors[m] = em
            kept.add(m)
            stack.append((a, m))
            stack.append((m, b))
    return sorted(kept), evaluations


def _peak_neighborhood_refine(probe, start, stop, zs, sample_step_m=PEAK_REFINE_STEP_M,
                              radius_m=0.002, relative_threshold=0.5):
    """Densify on the declared half-width lattice around observed residual peaks.

    Uses only the sampled error curve (never the independent reference), so the
    certificate remains an independent audit of this deterministic strategy.
    """
    zs = sorted(set(round(float(z), 6) for z in zs))
    errors = {z: probe.error(z) for z in zs}
    magnitudes = [abs(errors[z]) if errors[z] is not None else 0.0 for z in zs]
    peak_value = max(magnitudes) if magnitudes else 0.0
    peaks = []
    if peak_value > 0.0:
        threshold = relative_threshold * peak_value
        for i, z in enumerate(zs):
            if magnitudes[i] < threshold:
                continue
            left = magnitudes[i - 1] if i > 0 else float("-inf")
            right = magnitudes[i + 1] if i + 1 < len(zs) else float("-inf")
            if magnitudes[i] > left and magnitudes[i] >= right:
                peaks.append(z)
    added = set()
    for peak in peaks:
        lo = math.floor((peak - radius_m) / sample_step_m) * sample_step_m
        hi = math.ceil((peak + radius_m) / sample_step_m) * sample_step_m
        steps = int(round((hi - lo) / sample_step_m))
        for index in range(steps + 1):
            point = round(lo + index * sample_step_m, 6)
            if start - 1e-9 <= point <= stop + 1e-9 and point not in errors:
                added.add(point)
    refined = sorted(set(zs) | added)
    meta = {
        "sample_step_m": sample_step_m,
        "radius_m": radius_m,
        "relative_threshold": relative_threshold,
        "peak_count": len(peaks),
        "peak_z": [round(z, 6) for z in peaks],
        "added_points": len(added),
    }
    return refined, len(added), meta


def _peak_bracket(zs, z):
    """Width of the sampled interval bracketing ``z``; 0 when a sample hits it."""
    if not zs or z is None:
        return None
    idx = bisect.bisect_left(zs, z)
    if idx < len(zs) and abs(zs[idx] - z) <= 1e-6:
        return 0.0
    if idx == 0:
        return abs(zs[0] - z)
    if idx == len(zs):
        return abs(z - zs[-1])
    return zs[idx] - zs[idx - 1]


def coverage_certificate(surface, zs, metrics, ref_metrics, margin=PEAK_CONSISTENCY_MARGIN_M,
                         max_gap_limit=MAX_GAP_M, peak_location_tol=PEAK_LOCATION_TOL_M):
    """Scoped coverage evidence: endpoints, key anchor, symmetric peak value + location.

    ``feature_coverage_verified`` is deliberately scoped by ``COVERAGE_SCOPE``:
    it is evidence for declared target features under the independent 0.001 m
    closed reference, never a proof that an arbitrary sub-step defect is absent.
    """
    start = surface.base_z + BOTTOM_MARGIN
    stop = surface.top - TOP_MARGIN_ACCEPTANCE
    gaps = [b - a for a, b in zip(zs[:-1], zs[1:])]
    sampled_worst_z = metrics.get("worst_z")
    reference_worst_z = ref_metrics.get("worst_z")
    sampled_bracket = _peak_bracket(zs, sampled_worst_z)
    reference_bracket = _peak_bracket(zs, reference_worst_z)
    sampled_max = float(metrics.get("radial_max", 0.0))
    ref_max = float(ref_metrics.get("radial_max", 0.0))
    endpoint_ok = abs(zs[0] - start) <= 1e-4 and abs(zs[-1] - stop) <= 1e-4
    peak_value_delta = abs(ref_max - sampled_max)
    peak_value_consistent = peak_value_delta <= margin + 1e-9
    peak_location_delta = (
        abs(float(sampled_worst_z) - float(reference_worst_z))
        if sampled_worst_z is not None and reference_worst_z is not None else None)
    reference_peak_in_domain = bool(
        reference_worst_z is not None
        and start - 1e-6 <= float(reference_worst_z) <= stop + 1e-6)
    reference_peak_covered = bool(
        reference_peak_in_domain and reference_bracket is not None
        and reference_bracket <= max_gap_limit + 1e-6)
    peak_location_consistent = bool(
        peak_location_delta is not None and peak_location_delta <= peak_location_tol + 1e-9)
    peak_consistent = bool(
        peak_value_consistent and reference_peak_covered and peak_location_consistent)
    key_present = not (start <= surface.key_z <= stop) or any(
        abs(z - surface.key_z) <= 0.0005 for z in zs)
    max_gap = round(max(gaps), 6) if gaps else 0.0
    max_gap_ok = max_gap <= max_gap_limit + 1e-6
    declared_full_width = 2.0 * MIN_DECLARED_FEATURE_HALF_WIDTH_M
    declared_gap_half_ok = bool(
        reference_peak_in_domain and reference_bracket is not None
        and reference_bracket <= MIN_DECLARED_FEATURE_HALF_WIDTH_M + 1e-6)
    declared_gap_full_ok = bool(
        reference_peak_in_domain and reference_bracket is not None
        and reference_bracket <= declared_full_width + 1e-6)
    declared_location_half_ok = bool(
        peak_location_delta is not None
        and peak_location_delta <= MIN_DECLARED_FEATURE_HALF_WIDTH_M + 1e-9)
    declared_location_full_ok = bool(
        peak_location_delta is not None
        and peak_location_delta <= declared_full_width + 1e-9)
    # Strict canonical rule: half-width combined, zero false positives in the
    # independent counterfactual matrix (coarse 20 mm and full-width rules are
    # preserved only as diagnostics / historical baselines).
    declared_scale_gap_ok = declared_gap_half_ok
    declared_scale_location_ok = declared_location_half_ok
    coarse_feature_coverage_verified = bool(
        endpoint_ok and key_present and peak_consistent and max_gap_ok)
    declared_scale_verified = bool(
        endpoint_ok and key_present and max_gap_ok and peak_value_consistent
        and declared_gap_half_ok and declared_location_half_ok)
    return {
        "endpoints_covered": bool(endpoint_ok),
        "target_key_anchored": bool(key_present),
        "max_gap_m": max_gap,
        "max_gap_within_base": bool(max_gap_ok),
        "worst_peak_bracket_m": None if sampled_bracket is None else round(sampled_bracket, 6),
        "reference_worst_z": None if reference_worst_z is None else round(float(reference_worst_z), 4),
        "sampled_worst_z": None if sampled_worst_z is None else round(float(sampled_worst_z), 4),
        "reference_peak_bracket_m": None if reference_bracket is None else round(reference_bracket, 6),
        "peak_location_delta_m": None if peak_location_delta is None else round(peak_location_delta, 4),
        "sampled_max_m": round(sampled_max, 4),
        "reference_max_m": round(ref_max, 4),
        "peak_value_delta_m": round(peak_value_delta, 4),
        "peak_missed_m": round(max(0.0, ref_max - sampled_max), 4),
        "peak_overestimate_m": round(max(0.0, sampled_max - ref_max), 4),
        "peak_value_consistent": bool(peak_value_consistent),
        "reference_peak_covered": bool(reference_peak_covered),
        "peak_location_consistent": bool(peak_location_consistent),
        "peak_consistent": bool(peak_consistent),
        "declared_min_feature_half_width_m": MIN_DECLARED_FEATURE_HALF_WIDTH_M,
        "declared_scale_full_width_m": declared_full_width,
        "declared_scale_gap_ok": declared_scale_gap_ok,
        "declared_scale_location_ok": declared_scale_location_ok,
        "declared_scale_gap_le_half_width": declared_gap_half_ok,
        "declared_scale_gap_le_full_width": declared_gap_full_ok,
        "declared_scale_location_le_half_width": declared_location_half_ok,
        "declared_scale_location_le_full_width": declared_location_full_ok,
        "declared_scale_verified": declared_scale_verified,
        "reference_step_m": REFERENCE_STEP_M,
        "coverage_scope": COVERAGE_SCOPE,
        "coarse_feature_coverage_verified": coarse_feature_coverage_verified,
        "feature_coverage_verified": declared_scale_verified,
    }


def substep_strategies(surface, probe, start, stop, ref_zs, ref_errors):
    """Run fixed densification vs local adaptive vs curvature/residual on one shape."""
    ref_metrics = radial_metrics_from_errors(ref_zs, ref_errors)
    out = {}

    fixed = {}
    for step in (0.02, 0.01, 0.005, 0.001):
        zs = sorted(set(round(float(z), 6) for z in np.arange(start, stop + 1e-9, step)))
        if abs(zs[-1] - stop) > 1e-6:
            zs.append(round(stop, 6))
        errs = probe.sample_errors(zs)
        metrics = radial_metrics_from_errors(zs, errs)
        fixed[f"fixed_{step:g}"] = {
            **metrics,
            "evaluations": len(zs),
            "certificate": coverage_certificate(surface, zs, metrics, ref_metrics),
        }
    out["fixed"] = fixed

    zs_local, evals_local = _local_adaptive_chord(probe, start, stop, base_step=0.02,
                                                  geom_tol=0.0005, min_step=0.0003)
    metrics_local = radial_metrics_from_errors(zs_local, probe.sample_errors(zs_local))
    out["local_adaptive"] = {
        **metrics_local,
        "evaluations": evals_local,
        "certificate": coverage_certificate(surface, zs_local, metrics_local, ref_metrics),
    }

    seed_z = _curvature_seed_grid(surface, start, stop)
    zs_curv, evals_curv = _residual_refine(probe, surface, seed_z)
    metrics_curv = radial_metrics_from_errors(zs_curv, probe.sample_errors(zs_curv))
    out["curvature_residual"] = {
        **metrics_curv,
        "evaluations": evals_curv,
        "seed_count": len(seed_z),
        "certificate": coverage_certificate(surface, zs_curv, metrics_curv, ref_metrics),
    }
    zs_refined, added_refined, refine_meta = _peak_neighborhood_refine(
        probe, start, stop, zs_curv)
    metrics_refined = radial_metrics_from_errors(zs_refined, probe.sample_errors(zs_refined))
    out["curvature_residual_scale_refined"] = {
        **metrics_refined,
        "evaluations": evals_curv + added_refined,
        "seed_count": len(seed_z),
        "peak_refinement": refine_meta,
        "certificate": coverage_certificate(
            surface, zs_refined, metrics_refined, ref_metrics),
    }
    return out, ref_metrics


# ---------------------------------------------------------------------------
# Synthetic sub-step local-extremum experiment (pure analytic, no Blender)
# ---------------------------------------------------------------------------
def _cos_bump(z, center, half, amplitude):
    d = abs(z - center)
    if d >= half:
        return 0.0
    return amplitude * 0.5 * (1.0 + math.cos(math.pi * d / half))


def synthetic_extremum_study(surface=None, widths=(0.004, 0.002, 0.001, 0.0006, 0.0004),
                             amplitude=0.01):
    """Inject a localized cosine bump at a sub-step site and compare strategies.

    The bump center is midway between 0.001 m grid points, so a fixed 0.001 m
    closed grid can straddle even a 1 mm-wide bump without reaching half max.
    This isolates the second blind spot (sub-step local extrema) from endpoint
    omission.
    """
    if surface is None:
        surface = li.ShapeSpec(read_json(LATHE / "intent_drum_vessel.json"))
    start = surface.base_z + BOTTOM_MARGIN
    stop = surface.top - TOP_MARGIN_ACCEPTANCE
    center = start + 0.0105  # half-way between 0.001 m grid points (.080 / .081 for drum)
    rows = []
    for half_width in widths:
        def measured_radius(z, hw=half_width):
            return surface.r(z) + _cos_bump(z, center, hw, amplitude)

        class _BumpProbe:
            def radius(self, z):
                return measured_radius(z)

            def error(self, z):
                return measured_radius(z) - surface.r(z)

            def sample_errors(self, zs):
                return [self.error(z) for z in zs]

        probe = _BumpProbe()
        ref_zs = sorted(set(round(float(z), 6) for z in np.arange(start, stop + 1e-9, 0.00025)))
        if abs(ref_zs[-1] - stop) > 1e-6:
            ref_zs.append(round(stop, 6))
        ref_errors = probe.sample_errors(ref_zs)
        ref_max = max(abs(e) for e in ref_errors)
        detection_threshold = 0.5 * amplitude
        row = {"bump_half_width_m": half_width, "amplitude_m": amplitude,
               "center_z": round(center, 6), "true_max_m": round(ref_max, 6),
               "detection_threshold_m": detection_threshold, "strategies": {}}
        # fixed densification
        for step in (0.02, 0.01, 0.005, 0.001):
            zs = sorted(set(round(float(z), 6) for z in np.arange(start, stop + 1e-9, step)))
            if abs(zs[-1] - stop) > 1e-6:
                zs.append(round(stop, 6))
            errs = probe.sample_errors(zs)
            smax = max(abs(e) for e in errs)
            row["strategies"][f"fixed_{step:g}"] = {
                "count": len(zs), "sampled_max_m": round(smax, 6),
                "detected": smax >= detection_threshold,
                "captured_fraction": round(smax / max(ref_max, 1e-12), 4),
            }
        # local adaptive chord (no target anchors)
        zs_local, ev_local = _local_adaptive_chord(probe, start, stop, base_step=0.02,
                                                   geom_tol=0.0005, min_step=0.0002)
        smax = max(abs(e) for e in probe.sample_errors(zs_local))
        row["strategies"]["local_adaptive"] = {
            "count": len(zs_local), "evaluations": ev_local,
            "sampled_max_m": round(smax, 6), "detected": smax >= detection_threshold,
            "captured_fraction": round(smax / max(ref_max, 1e-12), 4),
            "certificate": coverage_certificate(surface, zs_local,
                radial_metrics_from_errors(zs_local, probe.sample_errors(zs_local)),
                radial_metrics_from_errors(ref_zs, ref_errors)),
        }
        # curvature/residual driven
        seeds = _curvature_seed_grid(surface, start, stop)
        zs_curv, ev_curv = _residual_refine(probe, surface, seeds)
        smax = max(abs(e) for e in probe.sample_errors(zs_curv))
        row["strategies"]["curvature_residual"] = {
            "count": len(zs_curv), "evaluations": ev_curv,
            "seed_count": len(seeds), "sampled_max_m": round(smax, 6),
            "detected": smax >= detection_threshold,
            "captured_fraction": round(smax / max(ref_max, 1e-12), 4),
            "certificate": coverage_certificate(surface, zs_curv,
                radial_metrics_from_errors(zs_curv, probe.sample_errors(zs_curv)),
                radial_metrics_from_errors(ref_zs, ref_errors)),
        }
        zs_refined, added_refined, refine_meta = _peak_neighborhood_refine(
            probe, start, stop, zs_curv)
        refined_errors = probe.sample_errors(zs_refined)
        refined_metrics = radial_metrics_from_errors(zs_refined, refined_errors)
        refined_max = max(abs(e) for e in refined_errors)
        row["strategies"]["curvature_residual_scale_refined"] = {
            "count": len(zs_refined), "evaluations": ev_curv + added_refined,
            "seed_count": len(seeds), "peak_refinement": refine_meta,
            "sampled_max_m": round(refined_max, 6),
            "detected": refined_max >= detection_threshold,
            "captured_fraction": round(refined_max / max(ref_max, 1e-12), 4),
            "certificate": coverage_certificate(
                surface, zs_refined, refined_metrics,
                radial_metrics_from_errors(ref_zs, ref_errors)),
        }
        rows.append(row)
    return {
        "meta": {
            "surface": "drum_vessel intent",
            "center_rule": "start + 0.0105 m (midway between 0.001 m grid points)",
            "amplitude_m": amplitude,
            "reference_step_m": 0.00025,
            "detection_threshold_m": 0.5 * amplitude,
            "note": "pure analytic bump; production contract unchanged",
        },
        "rows": rows,
    }


# ---------------------------------------------------------------------------
# Study provenance: only skip a shape when inputs + environment are identical
# ---------------------------------------------------------------------------
def _rel_path(path):
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(resolved)


def _blender_version(blender):
    try:
        proc = subprocess.run([str(blender), "--version"], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    for line in proc.stdout.splitlines():
        if line.strip():
            return line.strip()
    return "unknown"


def sampling_config_payload():
    return {
        "production_step_m": PRODUCTION_STEP,
        "production_top_margin_m": TOP_MARGIN_PRODUCTION,
        "acceptance_top_margin_m": TOP_MARGIN_ACCEPTANCE,
        "bottom_margin_m": BOTTOM_MARGIN,
        "dense_steps_m": {label: step for label, step in DENSE_STEPS},
        "reference_step_m": REFERENCE_STEP_M,
        "max_gap_m": MAX_GAP_M,
        "peak_consistency_margin_m": PEAK_CONSISTENCY_MARGIN_M,
        "peak_location_tolerance_m": PEAK_LOCATION_TOL_M,
        "min_declared_feature_half_width_m": MIN_DECLARED_FEATURE_HALF_WIDTH_M,
        "declared_scale_rule": "half_width_combined (gap <= half width, location <= half width)",
        "local_adaptive": {"base_step": 0.02, "geom_tol": 0.0005,
                           "min_step": 0.0003, "max_points": 6000},
        "curvature_seed": {"curv_tol": 0.00025, "base_step": 0.02, "min_step": 0.001},
        "residual_refine": {"err_tol": 0.0005, "min_step": 0.001,
                            "high_error_trigger": 0.004, "high_error_gap": 0.005,
                            "max_points": 6000},
        "peak_neighborhood_refine": {
            "sample_step_m": PEAK_REFINE_STEP_M,
            "radius_m": 0.002,
            "relative_threshold": 0.5,
        },
        "budget": BUDGET,
        "rim_key_budget": RIM_KEY_BUDGET,
    }


def sampling_config_hash():
    payload = json.dumps(sampling_config_payload(), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_provenance(cases, blender, blender_version_str=None, runtime_modules=None):
    """Identity from auto-discovered dependency closure + inputs + runtime.

    Static imports and local script references are auto-discovered; dynamic
    ``spec_from_file_location`` loads are explicitly registered; runtime module
    objects are checked for unregistered repo-local dependencies.  Any closure
    violation raises ``sampling_provenance.ProvenanceError`` before a study
    certificate can be written.
    """
    if runtime_modules is None:
        runtime_roots = [module for module in (sys.modules.get(__name__), li)
                         if module is not None]
    else:
        runtime_roots = list(runtime_modules)
    study_closure = sp.study_dependency_closure(runtime_modules=runtime_roots)
    planner_closure = sp.planner_dependency_closure()
    source_hashes = dict(study_closure["source_hashes"])
    for _shape, path in discover_intents().items():
        source_hashes[_rel_path(path)] = sp.sha256_file(path)
    for entry in cases.values():
        path = HERE / entry["source"]
        source_hashes[_rel_path(path)] = sp.sha256_file(path) if path.is_file() else "MISSING"
    return {
        "study_schema": STUDY_SCHEMA,
        "source_hashes": dict(sorted(source_hashes.items())),
        "planner_hash": sp.closure_hash(planner_closure["source_hashes"]),
        "measurement_hash": sp.closure_hash(study_closure["source_hashes"]),
        "blender_version": blender_version_str or _blender_version(blender),
        "sampling_config_hash": sampling_config_hash(),
        "min_declared_feature_half_width_m": MIN_DECLARED_FEATURE_HALF_WIDTH_M,
        "coverage_scope": COVERAGE_SCOPE,
        "dependency_discovery": {
            "mode": ("static AST imports + local .py script references + "
                     "registered dynamic loads + runtime module check"),
            "study_files": study_closure["files"],
            "planner_files": planner_closure["files"],
            "dynamic_loads": study_closure["dynamic_loads"],
            "script_references": study_closure["script_references"],
            "runtime_files_checked": study_closure["runtime_files"],
        },
    }


def resume_allowed(record, provenance):
    return bool(
        isinstance(record, dict)
        and record.get("geometry_check") == "OK"
        and "status" in record
        and record.get("provenance") == provenance)


# ---------------------------------------------------------------------------
# Real Blender replication
# ---------------------------------------------------------------------------
def export_shape(cases, shape, workdir, blender):
    entry = cases[shape]
    intent_path = discover_intents()[shape]
    intent = read_json(intent_path)
    surface = li.ShapeSpec(intent)
    work = Path(workdir) / shape
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)
    lesson_path = work / f"{shape}.json"
    target = li.build_target(surface, intent.get("title", intent["object"]), intent["object"],
                             entry["ring_z"], entry["control_radii"], shape)
    contracts = li.provisional_contracts(shape, surface)
    lesson = li.planner.plan(target, contracts)
    write_json(lesson_path, lesson)
    li.export_lesson(blender, lesson_path)
    frozen = li.measure_mod.measure(target, lesson_path)
    contracts = {shape: frozen}
    lesson = li.planner.plan(target, contracts)
    write_json(lesson_path, lesson)
    li.export_lesson(blender, lesson_path)
    checked = subprocess.run(
        [sys.executable, str(ROOT / "engine/check.py"), str(lesson_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    check_ok = checked.returncode == 0 and "geometry OK" in checked.stdout
    return surface, intent, lesson_path, {
        "geometry_check": "OK" if check_ok else "FAIL",
        "check_tail": checked.stdout.strip().splitlines()[-3:],
        "ring_count": len(entry["ring_z"]),
        "source": f"{entry['source']}::{entry['key']}",
    }


def compute_status(contracts, substep, geometry_check=None):
    """Gate every pass flag on real geometry verification, keep raw measurements.

    ``measurement`` preserves the sampling-budget / certificate outcomes so a
    Blender geometry failure cannot be misreported as a sampling-budget failure.
    """
    geometry_verified = geometry_check == "OK"
    measurement = {
        "production_budget_pass": bool(
            contracts["production_closed_0.03"]["budget"]["hard_all_met"]),
        "refined_budget_pass": bool(
            contracts["acceptance_closed_0.01"]["budget"]["hard_all_met"]),
        "feature_certificate_pass": bool(
            substep["curvature_residual_scale_refined"]["certificate"]["feature_coverage_verified"]),
        "coarse_feature_certificate_pass": bool(
            substep["curvature_residual"]["certificate"]["coarse_feature_coverage_verified"]),
        "pressure_0.005_budget_pass": bool(
            contracts["acceptance_closed_0.005"]["budget"]["hard_all_met"]),
        "pressure_0.001_budget_pass": bool(
            contracts["acceptance_closed_0.001"]["budget"]["hard_all_met"]),
    }
    return {
        "geometry_verified": geometry_verified,
        "measurement": measurement,
        "sampled_pass": bool(geometry_verified and measurement["production_budget_pass"]),
        "refined_pass": bool(geometry_verified and measurement["refined_budget_pass"]),
        "feature_coverage_verified": bool(
            geometry_verified and measurement["feature_certificate_pass"]),
        "pressure_0.005_pass": bool(
            geometry_verified and measurement["pressure_0.005_budget_pass"]),
        "pressure_0.001_pass": bool(
            geometry_verified and measurement["pressure_0.001_budget_pass"]),
    }


def study_shape(cases, shape, workdir, blender, include_real_export=True, provenance=None):
    entry = cases[shape]
    surface = li.ShapeSpec(read_json(discover_intents()[shape]))
    start = surface.base_z + BOTTOM_MARGIN
    stop = surface.top - TOP_MARGIN_ACCEPTANCE
    record = {"shape": shape, "feature_kind": surface.kind, "ring_count": len(entry["ring_z"]),
              "baseline_source": f"{entry['source']}::{entry['key']}"}
    if provenance is not None:
        record["provenance"] = provenance
    if include_real_export:
        surface, intent, lesson_path, export_meta = export_shape(cases, shape, workdir, blender)
        record.update(export_meta)
        object_name = intent["object"]
        contracts = {}
        legacy_open = prototype_dense_samples(surface, include_end=False)
        contracts["historical_open_0.03"] = measure_contract(
            surface, lesson_path, object_name, "historical_open_0.03", legacy_open,
            TOP_MARGIN_PRODUCTION)
        production_closed = surface.dense_samples()
        contracts["production_closed_0.03"] = measure_contract(
            surface, lesson_path, object_name, "production_closed_0.03", production_closed,
            TOP_MARGIN_PRODUCTION)
        contracts["production_closed_matches_prototype"] = (
            production_closed == prototype_dense_samples(surface, include_end=True))
        contracts["production_contains_stop"] = bool(
            abs(production_closed[-1] - (surface.top - TOP_MARGIN_PRODUCTION)) <= 1e-4)
        for label, step, include_end, margin in (
            ("acceptance_open_0.01", 0.01, False, TOP_MARGIN_ACCEPTANCE),
            ("acceptance_closed_0.01", 0.01, True, TOP_MARGIN_ACCEPTANCE),
            ("acceptance_closed_0.005", 0.005, True, TOP_MARGIN_ACCEPTANCE),
            ("acceptance_closed_0.001", 0.001, True, TOP_MARGIN_ACCEPTANCE),
        ):
            zs = sample_zs(surface, step, include_end=include_end)
            contracts[label] = measure_contract(surface, lesson_path, object_name, label, zs, margin)
        record["contracts"] = contracts
        probe = RadialProbe(surface, lesson_path, object_name)
        ref_zs = sample_zs(surface, REFERENCE_STEP_M, include_end=True)
        ref_errors = probe.sample_errors(ref_zs)
        substep, ref_metrics = substep_strategies(surface, probe, start, stop, ref_zs, ref_errors)
        record["substep"] = substep
        record["reference_0.001_closed"] = {"metrics": ref_metrics,
                                            "evaluations": len(ref_zs)}
        record["status"] = compute_status(contracts, substep, record.get("geometry_check"))
    else:
        # pure-Python variant for fast structural checks: status from evidence fields only
        record["baseline"] = entry
    return record


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/sampling_contract_study.json")
    ap.add_argument("--workdir", default="/tmp/p0_sampling_contract")
    ap.add_argument("--shapes", nargs="+", default=None)
    ap.add_argument("--substep-only", action="store_true")
    ap.add_argument("--no-resume", action="store_true")
    args = ap.parse_args(argv)

    if args.substep_only:
        result = {
            "meta": {
                "study_schema": STUDY_SCHEMA,
                "sampling_config_hash": sampling_config_hash(),
                "coverage_scope": COVERAGE_SCOPE,
                "min_declared_feature_half_width_m": MIN_DECLARED_FEATURE_HALF_WIDTH_M,
            },
            "substep_synthetic": synthetic_extremum_study(),
        }
        write_json(args.out, result)
        for row in result["substep_synthetic"]["rows"]:
            s = row["strategies"]
            print(f"[substep] w={row['bump_half_width_m']} true={row['true_max_m']} "
                  f"fixed.001={s['fixed_0.001']['sampled_max_m']}/{s['fixed_0.001']['detected']} "
                  f"local={s['local_adaptive']['sampled_max_m']}/{s['local_adaptive']['detected']} "
                  f"curv={s['curvature_residual']['sampled_max_m']}/{s['curvature_residual']['detected']}")
        return

    cases = discover_control_c_cases()
    selected = args.shapes if args.shapes else sorted(cases)
    missing = [s for s in selected if s not in cases]
    if missing:
        raise SystemExit(f"missing control-C evidence for: {missing}")
    out_path = Path(args.out)
    blender = blender_command()
    provenance = compute_provenance(cases, blender)
    existing = {}
    if out_path.is_file() and not args.no_resume:
        try:
            previous_doc = read_json(out_path)
        except (OSError, json.JSONDecodeError):
            previous_doc = {}
        if previous_doc.get("meta", {}).get("provenance") == provenance:
            existing = previous_doc.get("shapes", {})
        elif previous_doc:
            print("[study] provenance changed; discarding cached shapes", flush=True)
    result = {"meta": {
        "study_schema": STUDY_SCHEMA,
        "scope": "P0 production sampling-fidelity study; dense_samples endpoint closed, planner/thresholds unchanged",
        "production_step_m": PRODUCTION_STEP,
        "production_top_margin_m": TOP_MARGIN_PRODUCTION,
        "acceptance_top_margin_m": TOP_MARGIN_ACCEPTANCE,
        "bottom_margin_m": BOTTOM_MARGIN,
        "budget": BUDGET, "rim_key_budget": RIM_KEY_BUDGET,
        "status_vocabulary": ("sampled_pass / refined_pass / feature_coverage_verified "
                              "(strict declared-scale half-width rule; all gated by geometry_verified)"),
        "min_declared_feature_half_width_m": MIN_DECLARED_FEATURE_HALF_WIDTH_M,
        "coverage_scope": COVERAGE_SCOPE,
        "provenance": provenance,
        "substep_synthetic": synthetic_extremum_study(),
    }, "shapes": existing}
    for shape in selected:
        prev = existing.get(shape)
        if not args.no_resume and resume_allowed(prev, provenance):
            prev["status"] = compute_status(
                prev["contracts"], prev["substep"], prev.get("geometry_check"))
            result["shapes"][shape] = prev
            print(f"[study] skip verified {shape} (provenance match)", flush=True)
            continue
        print(f"[study] exporting/measuring {shape} ...", flush=True)
        try:
            record = study_shape(cases, shape, args.workdir, blender, provenance=provenance)
        except Exception as exc:  # keep partial progressive evidence
            record = {"shape": shape, "error": f"{type(exc).__name__}: {exc}",
                      "provenance": provenance}
            result["shapes"][shape] = record
            write_json(out_path, result)
            print(f"[study] FAILED {shape}: {exc}", flush=True)
            continue
        result["shapes"][shape] = record
        write_json(out_path, result)
        c = record.get("contracts", {})
        print(f"[study] {shape}: check={record.get('geometry_check')} "
              f"legacy_open={status_text(c.get('historical_open_0.03'))} "
              f"prod_closed={status_text(c.get('production_closed_0.03'))} "
              f"acc0.01={status_text(c.get('acceptance_closed_0.01'))} "
              f"status={record.get('status')}", flush=True)
    write_json(out_path, result)
    print(f"[study] wrote {out_path}")


def status_text(entry):
    if not entry:
        return "n/a"
    m = entry["metrics"]
    return f"{m['radial_max']}/{m['radial_rms']}/{m['radial_p95']} {'PASS' if entry['budget']['hard_all_met'] else 'FAIL'}"


if __name__ == "__main__":
    main()
