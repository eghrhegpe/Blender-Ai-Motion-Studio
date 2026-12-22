"""Round-11 prototype: a model-trust diagnostic layer beside control C.

This module deliberately does NOT change the production planner, the frozen
hard budget, the Broyden clipping bounds, or the control-C algorithm.  It adds
an observer/state machine that compares the response predicted by the current
Jacobian with the real Blender response, keeps trust state per local ring
region, and (in ``gated`` mode) limits updates only in regions whose local
response model has lost credibility.

The control experiment always uses ``feedback_stability.run_case`` (unchanged
C).  The prototype runner below reuses the exact same helper functions and
baseline ``decide_stop`` but records predicted-vs-actual response diagnostics
and optionally applies the trust gate to the next ring-radius proposal.
"""
import argparse
import copy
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


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fs = _load("trust_feedback_stability", HERE / "feedback_stability.py")
li = fs.li

TRUSTED = "trusted"
DEGRADED = "degraded"
UNTRUSTED = "untrusted"
RECOVERING = "recovering"

# New diagnostic thresholds (not changes to the frozen geometry budget).
DIAG = {
    "min_local_samples": 3,
    "corr_degraded": 0.70,
    "corr_bad": 0.40,
    "gain_low_degraded": 0.50,
    "gain_high_degraded": 2.0,
    "gain_low_bad": 0.25,
    "gain_high_bad": 3.5,
    "sign_frac_degraded": 0.15,
    "sign_frac_bad": 0.33,
    "rho_degraded": 0.25,
    "rho_bad": 0.0,
    "min_local_delta": 1e-4,
    "acceptance_step": 0.01,
    "boundary_step": 0.005,
}
OBSERVATION_STEP = fs.SAMPLE_STEP  # 0.02: runtime feedback sampling, unchanged


def _norm(x):
    return float(np.sqrt(np.mean(np.asarray(x, float) ** 2)))


def _pearson(a, b):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    if len(a) < 2:
        return None
    if float(np.std(a)) < 1e-12 or float(np.std(b)) < 1e-12:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def response_diagnostics(pred_dm, actual_dm, e_prev, e_actual, e_pred=None):
    """Compare predicted and actual measured-profile changes.

    ``pred_dm`` / ``actual_dm`` are dense profile deltas; ``e_prev`` is the
    residual before the trial (target - measured), ``e_actual`` after.  The
    weighted residual objective is phi = mean(e^2).  ``e_pred`` is the residual
    predicted by the linear model; if omitted it is e_prev - pred_dm.
    """
    pred_dm = np.asarray(pred_dm, float)
    actual_dm = np.asarray(actual_dm, float)
    e_prev = np.asarray(e_prev, float)
    e_actual = np.asarray(e_actual, float)
    if e_pred is None:
        e_pred = e_prev - pred_dm
    e_pred = np.asarray(e_pred, float)
    pred_rms = _norm(pred_dm)
    actual_rms = _norm(actual_dm)
    if pred_rms < DIAG["min_local_delta"] and actual_rms < DIAG["min_local_delta"]:
        corr = None
        gain = 1.0
        sign_frac = 0.0
        sufficient_signal = False
    else:
        mask = np.abs(pred_dm) > 1e-6
        sufficient_signal = bool(mask.any())
        corr = _pearson(pred_dm[mask], actual_dm[mask]) if mask.any() else None
        denom = float(pred_dm @ pred_dm)
        gain = float(actual_dm @ pred_dm) / denom if denom > 1e-12 else None
        if mask.any():
            sign_frac = float(np.mean((pred_dm[mask] * actual_dm[mask]) < 0.0))
        else:
            sign_frac = 0.0
    phi_prev = float(np.mean(e_prev ** 2))
    phi_actual = float(np.mean(e_actual ** 2))
    phi_pred = float(np.mean(e_pred ** 2))
    denom_phi = phi_prev - phi_pred
    rho = ((phi_prev - phi_actual) / denom_phi) if abs(denom_phi) > 1e-10 else None
    return {
        "sufficient_signal": sufficient_signal,
        "corr": None if corr is None else round(corr, 4),
        "gain": None if gain is None else round(gain, 4),
        "sign_reversal_frac": round(sign_frac, 4),
        "pred_rms": round(pred_rms, 5),
        "actual_rms": round(actual_rms, 5),
        "pred_max_delta": round(float(np.max(np.abs(pred_dm))) if len(pred_dm) else 0.0, 5),
        "actual_max_delta": round(float(np.max(np.abs(actual_dm))) if len(actual_dm) else 0.0, 5),
        "phi_prev": round(phi_prev, 8),
        "phi_pred": round(phi_pred, 8),
        "phi_actual": round(phi_actual, 8),
        "predicted_reduction": round(phi_prev - phi_pred, 8),
        "actual_reduction": round(phi_prev - phi_actual, 8),
        "rho": None if rho is None else round(rho, 4),
    }


def classify_observation(obs):
    """Map one local/global response observation to ok/degraded/bad."""
    if not obs.get("sufficient_signal"):
        return "insufficient"
    corr = obs.get("corr")
    gain = obs.get("gain")
    sf = obs.get("sign_reversal_frac", 0.0)
    rho = obs.get("rho")
    bad = False
    degraded = False
    if corr is not None and corr < DIAG["corr_bad"]:
        bad = True
    elif corr is not None and corr < DIAG["corr_degraded"]:
        degraded = True
    if gain is not None:
        if gain < DIAG["gain_low_bad"] or gain > DIAG["gain_high_bad"]:
            bad = True
        elif gain < DIAG["gain_low_degraded"] or gain > DIAG["gain_high_degraded"]:
            degraded = True
    if sf >= DIAG["sign_frac_bad"]:
        bad = True
    elif sf >= DIAG["sign_frac_degraded"]:
        degraded = True
    if rho is not None:
        if rho <= DIAG["rho_bad"]:
            bad = True
        elif rho < DIAG["rho_degraded"]:
            degraded = True
    if bad:
        return "bad"
    if degraded:
        return "degraded"
    return "ok"


def apply_trust_gate(ring_radii, proposed_radii, gates):
    """Apply per-ring trust gates to a proposed radius update only.

    Uses the current ring radius as the base and clamps to the same minimum
    radius used by control C.  This is a pure helper so local-isolation
    counterfactuals can be checked without Blender.
    """
    out = []
    for r, p, g in zip(ring_radii, proposed_radii, gates):
        out.append(max(0.015, float(r + float(g) * (float(p) - float(r)))))
    return out


def initial_region_map(ring_zs, sample_zs):
    """Assign each dense sample to its nearest control ring (Voronoi regions)."""
    rz = np.asarray(ring_zs, float)
    sz = np.asarray(sample_zs, float)
    # Nearest ring; ties resolve to the lower ring.
    return [int(np.argmin(np.abs(rz - z))) for z in sz]


class TrustStateMachine:
    """Per-region trust state machine (trusted/degraded/untrusted/recovering)."""

    def __init__(self, ring_zs):
        self.ring_zs = [round(float(z), 4) for z in ring_zs]
        self.regions = []
        for i, z in enumerate(self.ring_zs):
            self.regions.append({
                "ring_index": i,
                "ring_z": z,
                "status": TRUSTED,
                "bad_streak": 0,
                "good_streak": 0,
                "cause": "ok",
                "gate": 1.0,
                "last_obs": None,
                "history": [],
            })

    def _transition(self, region, cls, cause, obs):
        prev = region["status"]
        if cls == "insufficient":
            # No reliable local signal: keep previous trust, recommend denser sampling.
            region["cause"] = "sampling_insufficient"
            region["last_obs"] = obs
            region["history"].append({"from": prev, "to": prev, "cls": cls, "cause": region["cause"]})
            return
        if cls == "bad":
            region["bad_streak"] += 1
            region["good_streak"] = 0
            if prev == UNTRUSTED or region["bad_streak"] >= 2:
                new = UNTRUSTED
            elif prev == RECOVERING:
                new = UNTRUSTED
            else:
                new = DEGRADED
            region["cause"] = cause
        elif cls == "degraded":
            region["bad_streak"] += 1
            region["good_streak"] = 0
            if prev == UNTRUSTED:
                new = UNTRUSTED
            elif prev == RECOVERING:
                new = DEGRADED
            else:
                new = DEGRADED
            region["cause"] = cause
        else:  # ok
            region["good_streak"] += 1
            region["bad_streak"] = 0
            if prev == UNTRUSTED:
                new = RECOVERING
            elif prev == RECOVERING:
                new = TRUSTED if region["good_streak"] >= 2 else RECOVERING
            else:
                new = TRUSTED
            region["cause"] = "ok"
        region["status"] = new
        region["last_obs"] = obs
        region["history"].append({"from": prev, "to": new, "cls": cls, "cause": region["cause"]})

    def update(self, obs_by_region, global_obs, boundary_suspect=False):
        for i, region in enumerate(self.regions):
            obs = obs_by_region.get(i)
            if obs is None:
                obs = {"sufficient_signal": False, "corr": None, "gain": None,
                       "sign_reversal_frac": 0.0, "rho": None, "n_samples": 0}
                cls = "insufficient"
                cause = "sampling_insufficient"
            else:
                cls = classify_observation(obs)
                if cls in ("bad", "degraded"):
                    cause = ("possible_reachability_boundary" if boundary_suspect
                             else "model_distortion")
                else:
                    cause = "ok"
            self._transition(region, cls, cause, obs)
            region["gate"] = self._gate_for(region)
        # Recompute gate after transition (gate is consumed on the next step).
        return self.snapshot(global_obs)

    @staticmethod
    def _gate_for(region):
        if region["status"] == UNTRUSTED:
            return 0.0
        if region["status"] in (DEGRADED, RECOVERING):
            return 0.5
        return 1.0

    def gates(self):
        return [float(r["gate"]) for r in self.regions]

    def global_status(self):
        """Worst local state: any untrusted region makes the global label untrusted.

        Local gates remain per-region; this aggregate label is for reporting and
        for the prototype's conservative no-new-best stop guard.
        """
        states = [r["status"] for r in self.regions]
        if any(s == UNTRUSTED for s in states):
            return UNTRUSTED
        if any(s in (DEGRADED, RECOVERING) for s in states):
            return DEGRADED
        return TRUSTED

    def causes(self):
        return sorted({r["cause"] for r in self.regions if r["cause"] != "ok"})

    def snapshot(self, global_obs=None):
        return {
            "global_status": self.global_status(),
            "causes": self.causes(),
            "global_obs": global_obs,
            "regions": [
                {k: r[k] for k in ("ring_index", "ring_z", "status", "bad_streak",
                                   "good_streak", "cause", "gate", "last_obs")}
                for r in self.regions
            ],
        }


class TrustDiagnostics:
    """Step-wise predicted-vs-actual diagnostics with local ring regions."""

    def __init__(self, ring_zs, sample_zs, target_vec):
        self.sample_zs = [round(float(z), 4) for z in sample_zs]
        self.target_vec = np.asarray(target_vec, float)
        self.region_of_sample = initial_region_map(ring_zs, sample_zs)
        self.sm = TrustStateMachine(ring_zs)
        self.steps = []

    def local_observations(self, pred_dm, actual_dm, e_prev, e_actual):
        obs = {}
        for i in range(len(self.sm.regions)):
            idx = [j for j, r in enumerate(self.region_of_sample) if r == i]
            if len(idx) < DIAG["min_local_samples"]:
                obs[i] = {
                    "sufficient_signal": False, "n_samples": len(idx),
                    "corr": None, "gain": None, "sign_reversal_frac": 0.0, "rho": None,
                }
                continue
            ii = np.asarray(idx, int)
            o = response_diagnostics(pred_dm[ii], actual_dm[ii], e_prev[ii], e_actual[ii])
            o["n_samples"] = len(idx)
            obs[i] = o
        return obs

    def update(self, pred_dm, actual_dm, e_prev, e_actual, boundary_suspect=False):
        pred_dm = np.asarray(pred_dm, float)
        actual_dm = np.asarray(actual_dm, float)
        e_prev = np.asarray(e_prev, float)
        e_actual = np.asarray(e_actual, float)
        global_obs = response_diagnostics(pred_dm, actual_dm, e_prev, e_actual)
        global_obs["n_samples"] = len(pred_dm)
        local_obs = self.local_observations(pred_dm, actual_dm, e_prev, e_actual)
        snap = self.sm.update(local_obs, global_obs, boundary_suspect=boundary_suspect)
        self.steps.append(snap)
        return snap


# ---------------------------------------------------------------------------
# Prototype runner: same numerical path as control C, plus diagnostics + gate.
# ---------------------------------------------------------------------------

def _sampling_meta(surface, zs):
    zs = sorted(float(z) for z in zs)
    return {
        "sample_count": len(zs),
        "z_min": round(zs[0], 4) if zs else None,
        "z_max": round(zs[-1], 4) if zs else None,
        "coverage": [round(surface.base_z + 0.05, 4), round(surface.top - 0.02, 4)],
        "p95_method": "numpy.percentile(linear)",
    }


def _measure(surface, lesson_path, object_name, sample_zs):
    radial, _rstats, axial = li.measure_case(surface, lesson_path, object_name, sample_zs)
    metrics = fs.compute_metrics(surface, radial, axial)
    rows = [r for r in radial if r["error"] is not None]
    measured = np.array([r["measured"] for r in rows], float)
    target = np.array([r["target"] for r in rows], float)
    return radial, axial, metrics, measured, target


def run_trust_case(shape_name, blender, mode="gated", budget_override=None,
                   max_iterations=None, out_path=None, verbose=True):
    """Run one C trajectory with the trust layer observing (or gating) it."""
    intent_path = HERE.parent / f"intent_{shape_name}.json"
    intent = json.loads(intent_path.read_text(encoding="utf-8"))
    surface = li.ShapeSpec(intent)
    ring_zs = fs.initial_rings(surface)
    ring_radii = [surface.r(z) for z in ring_zs]
    sample_zs = fs.dense_zs(surface)
    work = Path("/tmp/lathe_trust") / f"{mode}_{shape_name}"
    work.mkdir(parents=True, exist_ok=True)
    lesson_path = work / f"{shape_name}.json"
    contracts = li.provisional_contracts(shape_name, surface)
    state = fs.FeedbackState("C", surface, ring_zs, ring_radii)
    diag = TrustDiagnostics(ring_zs, sample_zs, [surface.r(z) for z in sample_zs])
    history = []
    prev_metrics = None
    prev_measured = None
    prev_target = None
    prev_J = None
    prev_dr = None
    prev_error_vec = None
    stop_reason = None
    verdict = None
    max_iters = max_iterations or fs.MAX_ITERATIONS
    for it in range(1, max_iters + 1):
        target = li.build_target(surface, intent["title"], intent["object"],
                                 state.ring_zs, state.ring_radii, shape_name)
        fs.ensure_export(blender, lesson_path, target, contracts)
        radial, axial, metrics, measured_vec, target_vec = _measure(
            surface, lesson_path, intent["object"], sample_zs)
        error_vec = target_vec - measured_vec
        if prev_measured is not None:
            actual_dm = measured_vec - prev_measured
            pred_dm = np.asarray(prev_J @ prev_dr, float)
            # A non-converged trajectory whose best objective has not improved for
            # two trials is a candidate reachability-floor case; only a diagnostic
            # label, not a mathematical proof.
            boundary_suspect = (
                not fs.budget_checks(metrics, budget_override or fs.BUDGET)["hard_met"]
                and state.no_improve >= 2
            )
            diag.update(pred_dm, actual_dm, prev_error_vec, error_vec,
                        boundary_suspect=boundary_suspect)
        else:
            diag.steps.append({
                "global_status": TRUSTED, "causes": [],
                "global_obs": None,
                "regions": [
                    {k: r[k] for k in ("ring_index", "ring_z", "status", "bad_streak",
                                       "good_streak", "cause", "gate", "last_obs")}
                    for r in diag.sm.regions
                ],
            })
        dir_info = fs.direction(prev_metrics, metrics)
        stop_reason, verdict = fs.decide_stop(state, metrics, prev_metrics, it, budget_override)
        if it >= max_iters and stop_reason is None:
            stop_reason = "max_iterations"
        # Diagnostic prototype stop guard: at least one region untrusted and no new
        # best improvement from the last trial.  Local gates still allow trusted
        # regions to update; this guard only prevents continuing after a failed
        # global trial while the model is already partially untrusted.
        if (mode == "gated" and stop_reason is None
                and diag.sm.global_status() == UNTRUSTED and state.no_improve >= 1):
            stop_reason = "model_untrusted"
        if verbose:
            print(f"[trust/{mode}/{shape_name}] iter {it}: max={metrics['radial_max']} "
                  f"rms={metrics['radial_rms']} p95={metrics['radial_p95']} "
                  f"trust={diag.sm.global_status()} causes={diag.sm.causes()} "
                  f"dir={dir_info['class']} stop={stop_reason}", flush=True)
        if stop_reason in ("converged", "oscillation_detected", "stalled_no_improvement",
                           "max_iterations", "model_untrusted"):
            new_r = None
            upd = {"sign_flip_rings": 0, "step_l1": 0.0, "step_linf": 0.0,
                   "gate_by_ring": diag.sm.gates(), "gated": False}
            upd["sign_flip_rings"] = state.sign_flip_history[-1] if state.sign_flip_history else 0
            upd["lambdas"] = None
            upd["damping_eta"] = None
        else:
            new_r, upd = state.update(radial, metrics, axial, sample_zs)
            pre_gate_r = list(new_r)
            gates = diag.sm.gates() if mode == "gated" else [1.0] * len(new_r)
            gated_r = apply_trust_gate(state.ring_radii, new_r, gates)
            upd["gate_by_ring"] = [round(float(g), 3) for g in gates]
            upd["gated"] = bool(mode == "gated" and any(g < 0.999 for g in gates))
            if upd["gated"]:
                upd["pre_gate_step_linf"] = round(
                    float(max(abs(a - b) for a, b in zip(pre_gate_r, state.ring_radii))), 4)
                upd["step_l1"] = round(float(sum(abs(a - b) for a, b in zip(gated_r, state.ring_radii))), 4)
                upd["step_linf"] = round(
                    float(max(abs(a - b) for a, b in zip(gated_r, state.ring_radii))), 4)
                state.trial_dr = np.asarray(gated_r, float) - np.asarray(state.J_base_radii, float)
                new_r = gated_r
            prev_J = state.J.copy()
            prev_dr = np.asarray(state.trial_dr, float).copy()
        history.append({
            "iteration": it,
            "metrics": metrics,
            "direction": dir_info,
            "feedback": upd,
            "budget": verdict,
            "ring_z": [round(z, 4) for z in state.ring_zs],
            "control_radii": [round(r, 4) for r in state.ring_radii],
            "radial_error_curve": radial,
            "diagnostics": copy.deepcopy(diag.steps[-1]) if diag.steps else None,
        })
        if stop_reason is not None:
            break
        # Axial compensation identical to baseline run_case.
        rim_res = surface.top - axial["measured_z_max"]
        if abs(rim_res) > 0.004:
            new_top = round(state.ring_zs[-1] + rim_res, 2)
            if new_top > state.ring_zs[-2] + 0.02:
                state.ring_zs[-1] = new_top
        state.ring_radii = new_r
        prev_measured = measured_vec
        prev_target = target_vec
        prev_error_vec = error_vec
        prev_metrics = metrics
    final_metrics = history[-1]["metrics"]
    eff_budget = budget_override or fs.BUDGET
    best_entry = min(history, key=lambda h: fs.budget_score(h["metrics"], eff_budget))
    final_zs = [round(z, 4) for z in state.ring_zs]
    final_radii = [round(r, 4) for r in state.ring_radii]
    final_state_restored = False
    last_trial_metrics = None
    if (stop_reason != "converged" and best_entry["iteration"] != history[-1]["iteration"]):
        restore_zs = [float(z) for z in best_entry["ring_z"]]
        restore_radii = [float(r) for r in best_entry["control_radii"]]
        target = li.build_target(surface, intent["title"], intent["object"],
                                 restore_zs, restore_radii, shape_name)
        fs.ensure_export(blender, lesson_path, target, contracts)
        radial, _r, axial = li.measure_case(surface, lesson_path, intent["object"], sample_zs)
        restored_metrics = fs.compute_metrics(surface, radial, axial)
        last_trial_metrics = final_metrics
        final_metrics = restored_metrics
        final_zs = [round(z, 4) for z in restore_zs]
        final_radii = [round(r, 4) for r in restore_radii]
        final_state_restored = True
        if verbose:
            print(f"[trust/{mode}/{shape_name}] RESTORED best iter {best_entry['iteration']} "
                  f"-> max={restored_metrics['radial_max']} rms={restored_metrics['radial_rms']} "
                  f"p95={restored_metrics['radial_p95']}", flush=True)
    # Independent acceptance sampling: 0.01 m routine, 0.005 m boundary audit.
    acceptance = {}
    if stop_reason != "converged":
        # ensure final state on disk is the restored/best state
        target = li.build_target(surface, intent["title"], intent["object"],
                                 final_zs, final_radii, shape_name)
        fs.ensure_export(blender, lesson_path, target, contracts)
    for label, step in (("independent_0.01", DIAG["acceptance_step"]),
                        ("boundary_0.005", DIAG["boundary_step"])):
        zs = sorted(set(round(float(z), 4) for z in np.arange(
            surface.base_z + 0.05, surface.top - 0.02, step)))
        rad, _r, ax = li.measure_case(surface, lesson_path, intent["object"], zs)
        met = fs.compute_metrics(surface, rad, ax)
        chk = fs.budget_checks(met, eff_budget)
        acceptance[label] = {
            "metrics": met, "budget": chk,
            "sampling": _sampling_meta(surface, zs),
        }
    verified = None
    if stop_reason == "converged":
        target = li.build_target(surface, intent["title"], intent["object"],
                                 final_zs, final_radii, shape_name)
        target_path = work / f"target_{shape_name}.json"
        target_path.write_text(json.dumps(target, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        frozen = li.measure_mod.measure(target, lesson_path)
        contracts2 = {shape_name: frozen}
        lesson = li.planner.plan(target, contracts2)
        lesson_path.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        li.export_lesson(blender, lesson_path)
        checked = subprocess.run(
            [sys.executable, str(ROOT / "engine/check.py"), str(lesson_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        check_ok = checked.returncode == 0 and "geometry OK" in checked.stdout
        verified = {
            "geometry_check": "OK" if check_ok else checked.stdout[-400:],
            "check_stdout": checked.stdout.strip().splitlines()[-3:],
        }
        # re-measure acceptance after freeze
        for label, step in (("independent_0.01", DIAG["acceptance_step"]),
                            ("boundary_0.005", DIAG["boundary_step"])):
            zs = sorted(set(round(float(z), 4) for z in np.arange(
                surface.base_z + 0.05, surface.top - 0.02, step)))
            rad, _r, ax = li.measure_case(surface, lesson_path, intent["object"], zs)
            met = fs.compute_metrics(surface, rad, ax)
            acceptance[label] = {
                "metrics": met, "budget": fs.budget_checks(met, eff_budget),
                "sampling": _sampling_meta(surface, zs),
            }
    result = {
        "mode": mode, "method": "trust_gated_C" if mode == "gated" else "observe_only_C",
        "shape": shape_name, "budget": eff_budget, "stop_reason": stop_reason,
        "budget_met": bool(verdict and verdict["hard_met"]),
        "rounds": len(history), "ring_count": len(final_zs),
        "ring_z_final": final_zs, "control_radii_final": final_radii,
        "final_state_restored": final_state_restored,
        "restored_iteration": best_entry["iteration"] if final_state_restored else None,
        "last_trial_metrics": last_trial_metrics, "final_metrics": final_metrics,
        "best_iteration": best_entry["iteration"], "best_metrics": best_entry["metrics"],
        "acceptance": acceptance, "verified": verified,
        "diagnostic_thresholds": dict(DIAG),
        "diagnostic_summary": {
            "states_by_round": [h["diagnostics"]["global_status"] if h.get("diagnostics") else None
                                for h in history],
            "causes_by_round": [h["diagnostics"]["causes"] if h.get("diagnostics") else []
                                for h in history],
            "untrusted_ring_rounds": sum(
                1 for h in history if h.get("diagnostics") and any(
                    r["status"] == UNTRUSTED for r in h["diagnostics"]["regions"])),
            "gated_updates": sum(1 for h in history if h["feedback"].get("gated")),
        },
        "history": history,
    }
    if out_path:
        Path(out_path).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


GROUPS = {
    "A": ("blind_wide_bulge", None),
    "B": ("blind_lower_sharp_waist", None),
    "C": ("drum_vessel", {"radial_max": 0.001}),
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", default="all", choices=("A", "B", "C", "all"))
    parser.add_argument("--mode", default="gated", choices=("gated", "observe"))
    parser.add_argument("--out", default=None)
    parser.add_argument("--blender", default=None)
    args = parser.parse_args(argv)
    blender = args.blender or fs.blender_command()
    groups = list(GROUPS) if args.group == "all" else [args.group]
    all_results = {}
    for g in groups:
        shape, override = GROUPS[g]
        budget_override = None
        if override:
            budget_override = dict(fs.BUDGET)
            budget_override.update(override)
        res = run_trust_case(shape, blender, mode=args.mode, budget_override=budget_override)
        res["experiment_group"] = g
        all_results[g] = res
        if args.out:
            Path(args.out).write_text(json.dumps(all_results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return all_results


if __name__ == "__main__":
    main()