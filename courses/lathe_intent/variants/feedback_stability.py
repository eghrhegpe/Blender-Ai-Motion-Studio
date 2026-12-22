"""Feedback-stability experiment: compare A (per-ring), B (adaptive damping), C (global fit).

All three methods share the same staging: the same initial adaptive control rings
(insertion is disabled so the ring topology is held fixed), the same existing
``plan_vessel`` planner, real Blender export/measurement each round, and the same
axial rim compensation.  Only the radial control-ring update law differs:

  A  ring_local      : each ring moves by 0.85 * local silhouette residual (baseline,
                       fixed ring topology, no insertion)
  B  adaptive_damped : trial step = eta * best-state residual; eta adapts (halved on a
                       failed/tradeoff trial, slightly raised on strict improvement) and
                       the next trial rolls back to the best radii + residual vector.
                       Acceptance forbids worsening RMS/P95 (no local overfit trade).
  C  global_fit      : damped Broyden sensitivity matrix + trust-region (0.012 m)
                       regularised least-squares over the full dense error curve;
                       rejects trust-region steps that worsen the L2 objective, rolls
                       back to the best radii/residual state, and halves a step-scale
                       factor on consecutive rejection (line-search backtracking).

Every round records: max radial error, RMS, P95 radial error, rim-height error,
key-height error, curvature error (finite-difference proxy, advisory), control-ring
movement, change direction and the full per-z error curve.

A unified geometry quality contract (independent hard constraints, not a single
Euclidean norm) decides convergence:
  radial_max <= 0.008 m, radial_p95 <= 0.006 m, radial_rms <= 0.0045 m,
  rim_height <= 0.008 m, key_height <= 0.020 m.
"""
import argparse
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine.toolchain import blender_command  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


li = _load("feedback_lathe_intent", HERE / "lathe_intent.py")

BUDGET = {
    "radial_max": 0.008,
    "radial_p95": 0.006,
    "radial_rms": 0.0045,
    "rim_height": 0.008,
    "key_height": 0.020,
}
MAX_ITERATIONS = 10
SAMPLE_STEP = 0.02
RING_CHORD_TOL = 0.006
CURVATURE_ADVISORY = True  # finite-difference curvature is recorded, not a hard gate yet
METHODS = ("A", "B", "C")
EVIDENCE_PATH = HERE / "feedback_evidence.json"
SCRATCH_ROOT = Path("/tmp/lathe_feedback")


def initial_rings(surface):
    """Shared initial control-ring staging for all methods.

    Adaptive chord sampling plus one generic bottom support ring
    (base_z + 0.05).  Subdivision smooths the open/tiny bottom cap strongly;
    without a support ring the silhouette contracts over the first 5 cm
    regardless of the feedback law.  If an adaptive ring sits within 2 cm of
    the support height, snap that ring there instead of adding a 1 cm duplicate
    loop (thin bands destabilise subdivision response).  Generic boundary loop,
    not a per-shape parameter.
    """
    rings = list(li.adaptive_rings(surface, chord_tol=RING_CHORD_TOL))
    support = round(surface.base_z + 0.05, 2)
    if surface.base_z + 0.02 <= support <= surface.top - 0.05:
        if any(abs(support - z) < 0.02 for z in rings):
            # Snap a nearby adaptive ring to the support height instead of leaving a
            # thin 1-2 cm band next to the base cap (which destabilises subdivision).
            if all(abs(support - z) >= 0.005 for z in rings):
                rings = [z for z in rings if abs(support - z) >= 0.02] + [support]
        else:
            rings.append(support)
        rings = sorted(set(round(z, 2) for z in rings))
    return rings


def dense_zs(surface):
    """Silhouette evaluation zone: excludes the bottom fillet and top rim boundary bands.

    Uses the same lower margin (base_z + 0.05) as ``lathe_intent.dense_samples`` so the
    measurement zone matches the existing generalization evidence.
    """
    zs = list(np.arange(surface.base_z + 0.05, surface.top - 0.02, SAMPLE_STEP))
    return sorted(set(round(float(z), 4) for z in zs))


def curvature_proxy(zs, radii):
    z = np.asarray(zs, float)
    r = np.asarray(radii, float)
    if len(z) < 5:
        return np.zeros_like(r)
    dr = np.gradient(r, z)
    d2 = np.gradient(dr, z)
    return d2 / np.maximum(1.0 + dr * dr, 1e-6) ** 1.5


def compute_metrics(surface, radial_rows, axial):
    errs = np.array([abs(row["error"]) for row in radial_rows if row["error"] is not None], float)
    zs = [row["z"] for row in radial_rows if row["error"] is not None]
    targets = [row["target"] for row in radial_rows if row["error"] is not None]
    measured = [row["measured"] for row in radial_rows if row["error"] is not None]
    kt = curvature_proxy(zs, targets)
    km = curvature_proxy(zs, measured)
    dk = np.abs(km - kt)
    return {
        "radial_max": round(float(errs.max()), 4),
        "radial_rms": round(float(math.sqrt(float(np.mean(errs ** 2)))), 4),
        "radial_p95": round(float(np.percentile(errs, 95)), 4),
        "rim_height": round(float(abs(axial["rim_height_error"])), 4),
        "key_height": round(float(abs(axial["key_height_error"])), 4),
        "curvature_max": round(float(dk.max()), 4),
        "curvature_mean": round(float(dk.mean()), 4),
        "rim_height_signed": axial["rim_height_error"],
        "key_height_signed": axial["key_height_error"],
        "worst_z": round(float(zs[int(np.argmax(errs))]), 4),
    }


def budget_checks(metrics, budget=None):
    budget = budget or BUDGET
    checks = {
        "radial_max": metrics["radial_max"] <= budget["radial_max"],
        "radial_p95": metrics["radial_p95"] <= budget["radial_p95"],
        "radial_rms": metrics["radial_rms"] <= budget["radial_rms"],
        "rim_height": metrics["rim_height"] <= budget["rim_height"],
        "key_height": metrics["key_height"] <= budget["key_height"],
    }
    return {"checks": checks, "hard_met": all(checks.values()),
            "curvature_advisory": metrics.get("curvature_mean")}


def direction(prev, cur):
    if prev is None:
        return {"class": "initial", "delta_max": None, "delta_rms": None, "delta_p95": None}
    dmax = round(cur["radial_max"] - prev["radial_max"], 4)
    drms = round(cur["radial_rms"] - prev["radial_rms"], 4)
    dp95 = round(cur["radial_p95"] - prev["radial_p95"], 4)
    if dmax <= 0 and drms <= 0:
        cls = "improved"
    elif dmax < 0 < drms:
        cls = "tradeoff_max_down_rms_up"
    elif dmax > 0 and drms <= 0:
        cls = "tradeoff_max_up_rms_down"
    elif dmax > 0 and drms > 0:
        cls = "worsened"
    else:
        cls = "flat"
    return {"class": cls, "delta_max": dmax, "delta_rms": drms, "delta_p95": dp95}


def residual_at_rings(radial_rows, ring_zs):
    rows = [row for row in radial_rows if row["error"] is not None]
    ez = [row["z"] for row in rows]
    res = [-row["error"] for row in rows]  # target - measured
    return [float(li._interp_xy(ez, res, z)) for z in ring_zs]


def piecewise_weights(ring_zs, sample_zs):
    """Linear interpolation matrix from ring radii to dense silhouette heights."""
    n = len(ring_zs)
    m = len(sample_zs)
    J = np.zeros((m, n), float)
    for row, z in enumerate(sample_zs):
        if z <= ring_zs[0]:
            J[row, 0] = 1.0
        elif z >= ring_zs[-1]:
            J[row, n - 1] = 1.0
        else:
            for k in range(n - 1):
                if ring_zs[k] <= z <= ring_zs[k + 1]:
                    u = (z - ring_zs[k]) / max(ring_zs[k + 1] - ring_zs[k], 1e-9)
                    J[row, k] = 1.0 - u
                    J[row, k + 1] = u
                    break
    return J


def budget_score(metrics, budget=None):
    """Radial acceptance score for method B (RMS/P95 weighted to reject local overfit)."""
    budget = budget or BUDGET
    return round(
        2.0 * metrics["radial_max"] / budget["radial_max"]
        + 3.0 * metrics["radial_rms"] / budget["radial_rms"]
        + 2.0 * metrics["radial_p95"] / budget["radial_p95"], 5)


class FeedbackState:
    def __init__(self, method, surface, ring_zs, ring_radii):
        self.method = method
        self.ring_zs = list(ring_zs)
        self.ring_radii = list(ring_radii)
        n = len(ring_zs)
        self.lambdas = [0.3] * n
        self.eta = 0.35
        self.best_radii = None
        self.best_score = None
        self.best_residuals = None
        self.best_rms = None
        self.best_p95 = None
        self.best_e = None
        self.best_obj = None
        self.best_metrics = None
        self.best_measured = None
        self.J_base_radii = None
        self.J_base_measured = None
        self.trial_dr = None
        self.trust = 0.012
        self.c_scale = 1.0
        self.prev_residuals = None
        self.move_total_l1 = 0.0
        self.move_total_linf = 0.0
        self.J = None
        self.prev_measured = None
        self.prev_applied_dr = None
        self.no_improve = 0
        self.oscillation_hits = 0
        self.prev_metrics = None
        self.stop_reason = None
        self.sign_flip_history = []

    def update(self, radial_rows, metrics, axial, sample_zs):
        rows = [row for row in radial_rows if row["error"] is not None]
        residuals = residual_at_rings(radial_rows, self.ring_zs)
        measured_vec = np.array([row["measured"] for row in rows], float)
        target_vec = np.array([row["target"] for row in rows], float)
        n = len(self.ring_zs)
        if self.method == "A":
            new_r = [max(0.015, r + 0.85 * res) for r, res in zip(self.ring_radii, residuals)]
        elif self.method == "B":
            # Adaptive damping with best-state rollback: step size is halved when a
            # trial step fails to improve the normalised budget score, and the next
            # trial restarts from the best observed radii *and its residual vector*.
            score = budget_score(metrics)
            improved = (self.best_score is None or (
                score < self.best_score - 1e-4
                and metrics["radial_rms"] <= self.best_rms + 0.0002
                and metrics["radial_p95"] <= self.best_p95 + 0.0002))
            if improved:
                self.best_radii = list(self.ring_radii)
                self.best_residuals = list(residuals)
                self.best_score = score
                self.best_rms = metrics["radial_rms"]
                self.best_p95 = metrics["radial_p95"]
                self.best_metrics = metrics
                self.eta = min(0.4, self.eta * 1.05)
                base = self.ring_radii
                res_use = residuals
            else:
                base = self.best_radii if self.best_radii is not None else self.ring_radii
                res_use = self.best_residuals if self.best_residuals is not None else residuals
                self.eta = max(0.05, self.eta * 0.5)
            new_r = []
            for r, res in zip(base, res_use):
                delta = self.eta * res
                delta = max(-0.004, min(0.004, delta))
                new_r.append(max(0.015, r + delta))
        else:  # C global_fit (damped Gauss-Newton with trust region + rollback)
            e_cur = target_vec - measured_vec
            obj_cur = float(e_cur @ e_cur)
            if self.J is None:
                self.J = piecewise_weights(self.ring_zs, sample_zs)
                self.best_radii = list(self.ring_radii)
                self.best_e = e_cur.copy()
                self.best_obj = obj_cur
                self.best_measured = measured_vec.copy()
                self.best_metrics = metrics
                self.J_base_radii = list(self.ring_radii)
                self.J_base_measured = measured_vec.copy()
                self.trial_dr = np.zeros(n)
            else:
                # Damped Broyden update from the base state to the measured trial.
                dr_trial = np.asarray(self.trial_dr, float)
                dm = measured_vec - self.J_base_measured
                if float(dr_trial @ dr_trial) > 1e-12:
                    upd = np.outer(dm - self.J @ dr_trial, dr_trial) / float(dr_trial @ dr_trial)
                    self.J = np.clip(self.J + 0.7 * upd, 0.0, 1.2)
                improved = obj_cur < self.best_obj - 1e-6
                if improved:
                    self.best_radii = list(self.ring_radii)
                    self.best_e = e_cur.copy()
                    self.best_obj = obj_cur
                    self.best_measured = measured_vec.copy()
                    self.best_metrics = metrics
                    self.J_base_radii = list(self.ring_radii)
                    self.J_base_measured = measured_vec.copy()
                    self.trust = min(0.02, self.trust * 1.15)
                    self.c_scale = 1.0
                else:
                    self.trust = max(0.003, self.trust * 0.5)
                    self.c_scale = max(0.125, self.c_scale * 0.5)
            JTJ = self.J.T @ self.J
            reg_r = 5e-4 * np.eye(n)
            if n >= 2:
                D = np.zeros((n - 1, n), float)
                for i in range(n - 1):
                    D[i, i] = -1.0
                    D[i, i + 1] = 1.0
                reg_s = 8e-3 * (D.T @ D)
            else:
                reg_s = np.zeros((n, n))
            A = JTJ + reg_r + reg_s
            b = self.J.T @ self.best_e
            dr = np.linalg.solve(A, b)
            dr = dr * self.c_scale
            peak = float(np.max(np.abs(dr))) if len(dr) else 0.0
            if peak > self.trust:
                dr = dr * (self.trust / peak)
            new_r = []
            for r, delta in zip(self.best_radii, dr):
                nr = max(0.015, float(r + float(delta)))
                new_r.append(min(nr, max(0.6, float(r) * 2.5)))
            # Effective trial step recorded relative to the base state (for next Broyden).
            self.trial_dr = np.asarray(new_r, float) - np.asarray(self.J_base_radii, float)
        # Ring movement statistics (radii only; top-ring z compensation tracked separately).
        deltas = [nr - r for nr, r in zip(new_r, self.ring_radii)]
        self.move_total_l1 += float(sum(abs(d) for d in deltas))
        if deltas:
            self.move_total_linf = max(self.move_total_linf, float(max(abs(d) for d in deltas)))
        # Diagnostics: sign flips at rings and improvement/stall/oscillation.
        flips = 0
        if self.prev_residuals is not None:
            for prev, now in zip(self.prev_residuals, residuals):
                if abs(prev) > 1e-5 and abs(now) > 1e-5 and prev * now < 0:
                    flips += 1
        self.sign_flip_history.append(flips)
        self.prev_residuals = residuals
        return new_r, {
            "sign_flip_rings": flips,
            "lambdas": [round(self.eta, 3)] * len(self.ring_zs) if self.method == "B" else None,
            "damping_eta": round(self.eta, 3) if self.method == "B" else None,
            "step_l1": round(float(sum(abs(d) for d in deltas)), 4),
            "step_linf": round(float(max(abs(d) for d in deltas)) if deltas else 0.0, 4),
        }


def decide_stop(state, metrics, prev_metrics, iteration, budget_override=None):
    """Shared stopping diagnostics: converged / oscillating / stalled / max_iter."""
    verdict = budget_checks(metrics, budget_override)
    if verdict["hard_met"]:
        return "converged", verdict
    reference = state.best_metrics if (state.method in ("B", "C") and state.best_metrics is not None) else prev_metrics
    if reference is not None:
        improved = (metrics["radial_max"] < reference["radial_max"] - 0.0002
                    or metrics["radial_rms"] < reference["radial_rms"] - 0.0002)
        state.no_improve = 0 if improved else state.no_improve + 1
    if state.sign_flip_history and state.sign_flip_history[-1] >= max(1, len(state.ring_zs) // 4):
        state.oscillation_hits += 1
    if state.method in ("B", "C"):
        if state.no_improve >= 3:
            return "stalled_no_improvement", verdict
        if state.oscillation_hits >= 2 and state.no_improve >= 2 and iteration >= 5:
            return "oscillation_detected", verdict
    if iteration >= MAX_ITERATIONS:
        return "max_iterations", verdict
    return None, verdict


def ensure_export(blender, lesson_path, target, contracts):
    lesson = li.planner.plan(target, contracts)
    lesson_path.parent.mkdir(parents=True, exist_ok=True)
    lesson_path.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    li.export_lesson(blender, lesson_path)
    return lesson


def run_case(method, shape_name, blender, budget_override=None, max_iterations=None,
             out_path=None, verbose=True):
    intent_path = HERE.parent / f"intent_{shape_name}.json"
    intent = json.loads(intent_path.read_text(encoding="utf-8"))
    surface = li.ShapeSpec(intent)
    ring_zs = initial_rings(surface)
    ring_radii = [surface.r(z) for z in ring_zs]
    sample_zs = dense_zs(surface)
    work = SCRATCH_ROOT / f"{method}_{shape_name}"
    work.mkdir(parents=True, exist_ok=True)
    lesson_path = work / f"{shape_name}.json"
    contracts = li.provisional_contracts(shape_name, surface)
    state = FeedbackState(method, surface, ring_zs, ring_radii)
    history = []
    prev_metrics = None
    stop_reason = None
    verdict = None
    max_iters = max_iterations or MAX_ITERATIONS
    for it in range(1, max_iters + 1):
        target = li.build_target(surface, intent["title"], intent["object"],
                                 state.ring_zs, state.ring_radii, shape_name)
        ensure_export(blender, lesson_path, target, contracts)
        radial, _rstats, axial = li.measure_case(surface, lesson_path, intent["object"], sample_zs)
        metrics = compute_metrics(surface, radial, axial)
        dir_info = direction(prev_metrics, metrics)
        stop_reason, verdict = decide_stop(state, metrics, prev_metrics, it, budget_override)
        # Cap iterations when max_iterations was explicitly lowered.
        if it >= max_iters and stop_reason is None:
            stop_reason = "max_iterations"
        if verbose:
            print(f"[{method}/{shape_name}] iter {it}: max={metrics['radial_max']} rms={metrics['radial_rms']} "
                  f"p95={metrics['radial_p95']} rim={metrics['rim_height']} key={metrics['key_height']} "
                  f"dir={dir_info['class']} stop={stop_reason}", flush=True)
        # Apply feedback + axial rim compensation before next export.
        if stop_reason in ("converged", "oscillation_detected", "stalled_no_improvement", "max_iterations"):
            new_r, upd = None, {"sign_flip_rings": 0, "lambdas": None, "step_l1": 0.0, "step_linf": 0.0}
            # still log this iteration's diagnostics from state history
            upd["sign_flip_rings"] = state.sign_flip_history[-1] if state.sign_flip_history else 0
            upd["lambdas"] = [round(state.eta, 3)] * len(state.ring_zs) if method == "B" else None
            upd["damping_eta"] = round(state.eta, 3) if method == "B" else None
        else:
            new_r, upd = state.update(radial, metrics, axial, sample_zs)
        history.append({
            "iteration": it,
            "metrics": metrics,
            "direction": dir_info,
            "feedback": upd,
            "budget": verdict,
            "ring_z": [round(z, 4) for z in state.ring_zs],
            "control_radii": [round(r, 4) for r in state.ring_radii],
            "radial_error_curve": radial,
        })
        if stop_reason is not None:
            break
        # axial compensation identical for all methods
        rim_res = surface.top - axial["measured_z_max"]
        if abs(rim_res) > 0.004:
            new_top = round(state.ring_zs[-1] + rim_res, 2)
            if new_top > state.ring_zs[-2] + 0.02:
                state.ring_zs[-1] = new_top
        state.ring_radii = new_r
        prev_metrics = metrics
    final_metrics = history[-1]["metrics"]
    eff_budget = budget_override or BUDGET
    best_entry = min(history, key=lambda h: budget_score(h["metrics"], eff_budget))
    final_zs = [round(z, 4) for z in state.ring_zs]
    final_radii = [round(r, 4) for r in state.ring_radii]
    final_state_restored = False
    last_trial_metrics = None
    # B/C keep a best observed state; on a non-converged terminal stop, re-export
    # and re-measure that state instead of leaving the last rejected trial on disk.
    if (stop_reason != "converged" and method in ("B", "C")
            and best_entry["iteration"] != history[-1]["iteration"]):
        restore_zs = [float(z) for z in best_entry["ring_z"]]
        restore_radii = [float(r) for r in best_entry["control_radii"]]
        target = li.build_target(surface, intent["title"], intent["object"],
                                 restore_zs, restore_radii, shape_name)
        ensure_export(blender, lesson_path, target, contracts)
        radial, _rstats, axial = li.measure_case(surface, lesson_path, intent["object"], sample_zs)
        restored_metrics = compute_metrics(surface, radial, axial)
        last_trial_metrics = final_metrics
        final_metrics = restored_metrics
        final_zs = [round(z, 4) for z in restore_zs]
        final_radii = [round(r, 4) for r in restore_radii]
        final_state_restored = True
        if verbose:
            print(f"[{method}/{shape_name}] RESTORED best iter {best_entry['iteration']} "
                  f"(last trial iter {history[-1]['iteration']} max={last_trial_metrics['radial_max']}) -> "
                  f"max={restored_metrics['radial_max']} rms={restored_metrics['radial_rms']} "
                  f"p95={restored_metrics['radial_p95']}", flush=True)
    result = {
        "method": method,
        "shape": shape_name,
        "budget": eff_budget,
        "stop_reason": stop_reason,
        "budget_met": bool(verdict and verdict["hard_met"]),
        "rounds": len(history),
        "ring_count": len(final_zs),
        "ring_z_final": final_zs,
        "control_radii_final": final_radii,
        "final_state_restored": final_state_restored,
        "restored_iteration": best_entry["iteration"] if final_state_restored else None,
        "last_trial_metrics": last_trial_metrics,
        "final_metrics": final_metrics,
        "best_iteration": best_entry["iteration"],
        "best_metrics": best_entry["metrics"],
        "diagnostics": {
            "oscillation_hits": state.oscillation_hits,
            "max_sign_flip_rings": max(state.sign_flip_history) if state.sign_flip_history else 0,
            "no_improve_rounds": state.no_improve,
        },
        "totals": {
            "ring_movement_l1": round(state.move_total_l1, 4),
            "ring_movement_linf": round(state.move_total_linf, 4),
        },
        "history": history,
    }
    # Freeze and verify geometry for converged cases (real Blender + engine/check.py).
    if stop_reason == "converged":
        target = li.build_target(surface, intent["title"], intent["object"],
                                 state.ring_zs, state.ring_radii, shape_name)
        target_path = work / f"target_{shape_name}.json"
        target_path.write_text(json.dumps(target, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        frozen = li.measure_mod.measure(target, lesson_path)
        contracts = {shape_name: frozen}
        lesson = li.planner.plan(target, contracts)
        lesson_path.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        li.export_lesson(blender, lesson_path)
        checked = subprocess.run(
            [sys.executable, str(ROOT / "engine/check.py"), str(lesson_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        check_ok = checked.returncode == 0 and "geometry OK" in checked.stdout
        radial, _rstats, axial = li.measure_case(surface, lesson_path, intent["object"], sample_zs)
        final_metrics2 = compute_metrics(surface, radial, axial)
        result["verified"] = {
            "geometry_check": "OK" if check_ok else checked.stdout[-400:],
            "check_stdout": checked.stdout.strip().splitlines()[-3:],
            "final_metrics": final_metrics2,
            "error_curve": radial,
        }
        if verbose:
            print(f"[{method}/{shape_name}] VERIFIED geometry={'OK' if check_ok else 'FAIL'} "
                  f"max={final_metrics2['radial_max']} rms={final_metrics2['radial_rms']} "
                  f"p95={final_metrics2['radial_p95']}", flush=True)
    if out_path:
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def _enrich_case(case, eff_budget):
    """Add best-state / diagnostic fields when reading evidence produced by older code."""
    if "best_iteration" not in case:
        best = min(case["history"], key=lambda h: budget_score(h["metrics"], eff_budget))
        case["best_iteration"] = best["iteration"]
        case["best_metrics"] = best["metrics"]
    if "diagnostics" not in case:
        hist = case["history"]
        flips = [h.get("feedback", {}).get("sign_flip_rings", 0) for h in hist]
        thr = max(1, case["ring_count"] // 4)
        case["diagnostics"] = {
            "oscillation_hits": sum(1 for f in flips[1:] if f >= thr),
            "max_sign_flip_rings": max(flips) if flips else 0,
            "no_improve_rounds": len(hist) - case["best_iteration"],
        }
    return case


def assemble_evidence(raw_path, probe_paths, out_path):
    raw = json.loads(Path(raw_path).read_text(encoding="utf-8"))
    cases = {}
    for key, case in raw.items():
        eff_budget = case.get("budget") or BUDGET
        cases[key] = _enrich_case(case, eff_budget)
    probes = {}
    for probe_path in probe_paths:
        data = json.loads(Path(probe_path).read_text(encoding="utf-8"))
        for key, case in data.items():
            eff_budget = case.get("budget") or BUDGET
            probes[key] = _enrich_case(case, eff_budget)
    summary = {}
    for key, case in cases.items():
        fm = case["final_metrics"]
        summary[key] = {
            "method": case["method"], "shape": case["shape"],
            "stop_reason": case["stop_reason"], "budget_met": case["budget_met"],
            "rounds": case["rounds"], "best_iteration": case["best_iteration"],
            "final": {k: fm[k] for k in ("radial_max", "radial_rms", "radial_p95", "rim_height", "key_height", "curvature_mean")},
            "ring_movement_l1": case["totals"]["ring_movement_l1"],
            "ring_movement_linf": case["totals"]["ring_movement_linf"],
            "geometry_check": case.get("verified", {}).get("geometry_check"),
        }
    doc = {
        "meta": {
            "experiment": "round-5 feedback stability comparison + unified geometry budget",
            "date": "2026-12-22",
            "ring_staging": {
                "chord_tol": RING_CHORD_TOL,
                "base_support_offset": 0.05,
                "base_support_rule": "exact base_z+0.05; snap nearby adaptive ring within 0.02 m",
                "insertion": "disabled for all methods (fixed ring topology)",
                "ring_counts": {shape: next(c["ring_count"] for k, c in cases.items() if c["shape"] == shape)
                                for shape in ("hourglass_vase", "trumpet_lamp", "drum_vessel")},
            },
            "sample_zone": {"step": SAMPLE_STEP, "lower_margin": "base_z+0.05", "upper_margin": "top-0.02"},
            "max_iterations": MAX_ITERATIONS,
            "budget_hard_constraints": BUDGET,
            "curvature_advisory": CURVATURE_ADVISORY,
            "methods": {
                "A": "per-ring local residual, relaxation 0.85, fixed topology",
                "B": "adaptive global damping with best-state rollback; RMS/P95 no-harm acceptance",
                "C": "damped Broyden Gauss-Newton global least squares, trust-region + regularisation + step-scale backtracking on rejection",
            },
            "normalization": "budget_score = 2*max/limit + 3*rms/limit + 2*p95/limit (used for best-iteration & method B acceptance)",
        },
        "summary": summary,
        "cases": cases,
        "probes": probes,
    }
    Path(out_path).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return doc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", default="all", choices=("A", "B", "C", "all"))
    parser.add_argument("--shape", action="append", default=None)
    parser.add_argument("--blender", default=None)
    parser.add_argument("--iterations", type=int, default=MAX_ITERATIONS)
    parser.add_argument("--radial-max", type=float, default=None, help="override budget radial_max (unreachable-target probe)")
    parser.add_argument("--out", default=None)
    parser.add_argument("--assemble", action="store_true", help="assemble raw cases + probes into feedback_evidence.json")
    parser.add_argument("--raw", default="/tmp/feedback_cases.json")
    parser.add_argument("--probe", action="append", default=None)
    args = parser.parse_args(argv)
    if args.assemble:
        probe_paths = args.probe if args.probe is not None else [
            "/tmp/probe_A.json", "/tmp/probe_C.json"]
        out = args.out or str(HERE / "feedback_evidence.json")
        doc = assemble_evidence(args.raw, probe_paths, out)
        print(f"assembled {len(doc['cases'])} cases + {len(doc['probes'])} probes -> {out}")
        return doc
    blender = args.blender or blender_command()
    shapes = args.shape or ["hourglass_vase", "trumpet_lamp", "drum_vessel"]
    methods = METHODS if args.method == "all" else (args.method,)
    budget_override = None
    if args.radial_max is not None:
        budget_override = dict(BUDGET)
        budget_override["radial_max"] = args.radial_max
    results = {}
    for method in methods:
        for shape in shapes:
            key = f"{method}:{shape}"
            res = run_case(method, shape, blender, budget_override=budget_override,
                           max_iterations=args.iterations)
            results[key] = res
            if args.out:
                Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return results


if __name__ == "__main__":
    main()