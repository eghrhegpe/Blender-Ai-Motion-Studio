"""Shared, pure-Python helpers for the Round-12 expressiveness audit scripts.

Why this module exists
----------------------
The audit driver, quantised-factor driver and official-lesson validator used to
repeat three copies of the shape table, intent filename table, sampling-grid
logic, baseline if/elif chain and Blender subprocess launch.  Future audit
rounds (sampling-endpoint coverage, production-faithful convergence) should
extend behaviour in one place instead of editing three hot files in parallel.

Auto-discovery
--------------
* Intents are discovered by scanning ``intent_*.json`` and reading each
  document's ``name`` field (falling back to the filename stem).  No shape →
  filename map is hard-coded.
* The default audited shape list comes from the existing evidence JSON's
  ``shapes`` keys when present; CLI callers can override with ``--shapes``.
* Control-C baselines are discovered by scanning ``*evidence*.json`` for a
  converged ``C:<shape>`` case with ``ring_z_final`` / ``control_radii_final``;
  no per-shape if/elif chain is needed.

This module does not import bpy or modify any production controller/planner.
"""
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
INTENTS_DIR = HERE.parent
ROOT = HERE.parents[2]

BUDGET = {"radial_max": 0.008, "radial_p95": 0.006, "radial_rms": 0.0045}
PROBE_BUDGET = {"radial_max": 0.001, "radial_p95": 0.006, "radial_rms": 0.0045}
RIM_KEY_BUDGET = {"rim_height": 0.008, "key_height": 0.020}
SAMPLING_STEPS = (("0.02", 0.02), ("0.01", 0.01), ("0.005", 0.005))
# Endpoint-coverage audit grid (adds the 0.001 m pressure step; P0 research only).
ENDPOINT_STEPS = (*SAMPLING_STEPS, ("0.001", 0.001))
P95_METHOD = "numpy.percentile(linear)"
DEFAULT_AUDIT_EVIDENCE = HERE / "expressiveness_round12_evidence.json"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def discover_intents(intent_dir=INTENTS_DIR):
    """Auto-discover intent documents by their declared ``name`` field."""
    found = {}
    for path in sorted(Path(intent_dir).glob("intent_*.json")):
        doc = read_json(path)
        stem = path.stem[len("intent_"):] if path.stem.startswith("intent_") else path.stem
        name = doc.get("name") or stem
        found[name] = path
    return found


def audit_shape_names(intent_dir=INTENTS_DIR, evidence_path=DEFAULT_AUDIT_EVIDENCE):
    """Default audit set: evidence keys when available, else all discovered intents."""
    intents = discover_intents(intent_dir)
    if evidence_path and Path(evidence_path).is_file():
        evidence = read_json(evidence_path)
        names = [name for name in evidence.get("shapes", {}) if name in intents]
        if names:
            return names
    return sorted(intents)


def resolve_shapes(names=None, intent_dir=INTENTS_DIR, evidence_path=DEFAULT_AUDIT_EVIDENCE):
    """Return ordered ``[(name, intent_path), ...]`` for requested or discovered shapes."""
    intents = discover_intents(intent_dir)
    requested = list(names) if names else audit_shape_names(intent_dir, evidence_path)
    missing = [name for name in requested if name not in intents]
    if missing:
        raise SystemExit(f"unknown shape(s) {missing}; discovered: {sorted(intents)}")
    return [(name, intents[name]) for name in requested]


def load_control_c_baseline(shape, evidence_dir=HERE):
    """Auto-discover the converged control-C baseline for ``shape`` from evidence JSONs."""
    candidates = []
    for path in sorted(Path(evidence_dir).glob("*evidence*.json")):
        if path.name == DEFAULT_AUDIT_EVIDENCE.name:
            continue
        try:
            doc = read_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        for section in ("cases", "probes"):
            entry = doc.get(section, {}).get(f"C:{shape}")
            if not isinstance(entry, dict):
                continue
            ring_z = entry.get("ring_z_final")
            radii = entry.get("control_radii_final")
            if not ring_z or not radii:
                continue
            section_rank = 0 if section == "cases" else 1
            converge_rank = 0 if entry.get("stop_reason") == "converged" else 1
            candidates.append((section_rank, converge_rank, path.name, path.name,
                               section, ring_z, radii))
    if not candidates:
        raise SystemExit(f"no control-C baseline with ring_z_final/control_radii_final found for {shape!r}")
    candidates.sort(key=lambda item: item[:4])
    _section_rank, _converge_rank, _sort_name, source, section, ring_z, radii = candidates[0]
    return {
        "ring_z": list(ring_z),
        "control_radii": list(radii),
        "source": source,
        "section": section,
    }


def sample_zs(surface, step, include_end=False):
    """Silhouette sampling zone ``[base_z+0.05, top-0.02)``.

    ``include_end`` is an explicit opt-in used by endpoint-coverage audits.  The
    default stays end-exclusive for exact reproducibility of Round-12 evidence;
    callers that need the closed domain must request it and record coverage.
    """
    stop = surface.top - 0.02
    zs = list(np.arange(surface.base_z + 0.05, stop, step))
    if include_end:
        zs.append(stop)
    return sorted(set(round(float(z), 4) for z in zs))


def sampling_grids(surface, steps=SAMPLING_STEPS, include_end=False):
    """Return ``(dense_zs, dense_targets)`` keyed by step label."""
    dense_zs, dense_targets = {}, {}
    for label, width in steps:
        zs = sample_zs(surface, width, include_end=include_end)
        dense_zs[label] = zs
        dense_targets[label] = [round(float(surface.r(z)), 6) for z in zs]
    return dense_zs, dense_targets


def refine_rings(ring_z, max_band=0.05):
    """Experiment-B freedom: retain baseline rings and bound local ring gaps."""
    out = [round(float(ring_z[0]), 4)]
    for a, b in zip(ring_z[:-1], ring_z[1:]):
        gap = b - a
        n = max(1, int(math.ceil(gap / max_band - 1e-9)))
        if gap >= 0.04 - 1e-9:
            n = max(n, 2)
        for k in range(1, n + 1):
            out.append(round(a + gap * k / n, 4))
    return sorted(set(out))


def metrics_from_radial(radial, axial=None, digits=4):
    """Radial/axial metrics with explicit P95 method and sample coverage."""
    errs = np.array([abs(r["error"]) for r in radial if r["error"] is not None], float)
    worst = max((r for r in radial if r["error"] is not None), key=lambda r: abs(r["error"]))
    out = {
        "radial_max": round(float(errs.max()), digits),
        "radial_rms": round(float(np.sqrt(np.mean(errs ** 2))), digits),
        "radial_p95": round(float(np.percentile(errs, 95)), digits),
        "worst_z": worst["z"],
    }
    if axial is not None:
        out["rim_height"] = round(abs(float(axial["rim_height_error"])), digits)
        out["key_height"] = round(abs(float(axial["key_height_error"])), digits)
    out["sample_count"] = len(errs)
    out["coverage"] = [round(float(radial[0]["z"]), 4), round(float(radial[-1]["z"]), 4)]
    out["p95_method"] = P95_METHOD
    return out


def budget_checks(metrics, budget=BUDGET, rim_key_budget=RIM_KEY_BUDGET):
    radial_ok = bool(
        metrics["radial_max"] <= budget["radial_max"]
        and metrics["radial_p95"] <= budget["radial_p95"]
        and metrics["radial_rms"] <= budget["radial_rms"])
    all_ok = bool(
        radial_ok and metrics["rim_height"] <= rim_key_budget["rim_height"]
        and metrics["key_height"] <= rim_key_budget["key_height"])
    return {"hard_radial_met": radial_ok, "hard_all_met": all_ok}


def blender_command():
    """Return the project's Blender executable path (lazy engine/toolchain import)."""
    sys.path.insert(0, str(ROOT / "engine"))
    from toolchain import blender_command as _blender_command

    return _blender_command()


def run_blender_job(script_name, job_path, label, timeout=280):
    """Launch one audit Blender script and return its parsed JSON output."""
    script = HERE / script_name
    job = read_json(job_path)
    cmd = [blender_command(), "-b", "--factory-startup", "-t", "2",
           "--python-exit-code", "1", "--python", str(script), "--", str(job_path)]
    print(f"[{label}] running Blender offline script {script_name} ...", flush=True)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        print(proc.stdout[-3000:])
        print(proc.stderr[-3000:])
        raise SystemExit(f"{label} failed: rc={proc.returncode} ({script_name})")
    return read_json(job["out_path"])