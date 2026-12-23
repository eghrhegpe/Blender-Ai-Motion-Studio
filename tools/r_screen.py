#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R-series screening & acceptance validator (pure standard library).

Two jobs:

1. Validate ``workbench/r-experiments/screening.json`` (R1-R4 source/licence
   screening) and the ``r-acceptance/v1`` JSON documents (template + any
   measured report under ``build/round3``).
2. ``--check-local``: re-probe this machine (Blender / Node / uv / Chromium /
   GPU / cached MPFB archive) and compare the measured facts with the claims
   stored in the screening document, so a stale screening cannot silently pass.

Examples:
  python3 tools/r_screen.py
  python3 tools/r_screen.py --acceptance workbench/r-experiments/acceptance_template.json
  python3 tools/r_screen.py --acceptance-dir build/round3 --check-local --json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCHEMA_SCREENING = "r-screening/v2"
SCHEMA_ACCEPTANCE = "r-acceptance/v1"
SCREENING_PATH = Path("workbench/r-experiments/screening.json")
TEMPLATE_PATH = Path("workbench/r-experiments/acceptance_template.json")

# Screening route ids (R0 is the in-house baseline and is not a candidate, so
# it is not screened here; docs/ROADMAP-R-EXPERIMENTS.md must still cover R0-R5).
ROUTES = ("R1", "R2a", "R2b", "R3", "R4", "R4a", "R5")
# verdict -> allowed `status` values.  A route's verdict and status must agree.
VERDICT_STATUSES = {
    "enter_actual_run": ("measured",),
    "deferred_env": ("deferred",),
    "defer_manual_confirm": ("deferred",),
    "defer_partial_subroute": ("deferred",),
    "reject": ("rejected",),
    "backlog": ("planned",),
}
STATUS_VERDICTS = {}
for _v, _ss in VERDICT_STATUSES.items():
    for _s in _ss:
        STATUS_VERDICTS.setdefault(_s, set()).add(_v)
VERDICTS = tuple(VERDICT_STATUSES)
DECISION_KEYS = tuple(VERDICT_STATUSES)
ACCEPTANCE_TOP_KEYS = (
    "schema", "route", "route_name", "tool", "character", "outputs",
    "topology", "uv", "skin_weights", "pose_test",
    "three_layer_penetration", "timing_s", "license",
    "post_gen_editability", "limitations",
)
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


# ---------------------------------------------------------------------------
# validators
# ---------------------------------------------------------------------------
def _nonempty_str(v):
    return isinstance(v, str) and bool(v.strip())


def _check_commit(where, value, errs):
    if not (isinstance(value, str) and HEX40.match(value)):
        errs.append(f"{where} must be a 40-hex commit sha, got {value!r}")


def _check_existence(where, ex, errs):
    if not isinstance(ex, dict):
        errs.append(f"{where}.existence must be an object")
        return
    if not isinstance(ex.get("verified"), bool):
        errs.append(f"{where}.existence.verified must be bool")
        return
    if not ex["verified"]:
        return
    repo_urls, commits = [], []
    if _nonempty_str(ex.get("repo_url")):
        repo_urls.append("repo_url")
        commits.append(("repo_url", ex.get("commit_checked")))
    assets = ex.get("assets")
    if isinstance(assets, dict):
        for name, a in assets.items():
            if isinstance(a, dict):
                sha = a.get("vrm_sha256") or a.get("zip_sha256") or a.get("sha256")
                if "vrm_sha256" in a and not (isinstance(a["vrm_sha256"], str) and HEX64.match(a["vrm_sha256"])):
                    errs.append(f"{where}.existence.assets.{name}.vrm_sha256 must be a 64-hex sha256")
    elif "assets" in ex:
        errs.append(f"{where}.existence.assets must be an object")
    comps = ex.get("components")
    if isinstance(comps, dict):
        for name, c in comps.items():
            if isinstance(c, dict) and _nonempty_str(c.get("repo_url")):
                repo_urls.append(f"components.{name}")
                commits.append((f"components.{name}", c.get("commit_checked")))
    elif "components" in ex:
        errs.append(f"{where}.existence.components must be an object")
    if not (repo_urls or isinstance(assets, dict) and assets or isinstance(comps, dict) and comps):
        errs.append(f"{where}.existence: verified route needs repo_url, components or assets")
    for label, commit in commits:
        _check_commit(f"{where}.existence.{label}.commit_checked" if label != "repo_url"
                      else f"{where}.existence.commit_checked", commit, errs)


def validate_screening(doc):
    """Return a list of human-readable error strings (empty == valid).

    Only structural invariants are checked here - never a frozen decision list.
    Routes may change verdict as evidence arrives; what must hold is that every
    route carries its evidence fields and that verdict, status and the
    ``decisions`` buckets agree with each other.
    """
    errs = []
    if not isinstance(doc, dict):
        return ["screening: top level must be an object"]
    if doc.get("schema") != SCHEMA_SCREENING:
        errs.append(f"screening: schema must be {SCHEMA_SCREENING!r}, got {doc.get('schema')!r}")
    if not _nonempty_str(doc.get("generated_at_utc")):
        errs.append("screening: generated_at_utc must be a non-empty string")
    machine = doc.get("machine")
    if not isinstance(machine, dict):
        errs.append("screening: machine must be an object")
    else:
        for k in ("os", "blender", "python", "node", "gpu"):
            if not _nonempty_str(machine.get(k)):
                errs.append(f"screening: machine.{k} missing/empty")

    routes = doc.get("routes")
    if not isinstance(routes, dict):
        errs.append("screening: routes must be an object")
        routes = {}
    for rid in ROUTES:
        if rid not in routes:
            errs.append(f"screening: route {rid} missing")
            continue
        r = routes[rid]
        where = f"screening: routes.{rid}"
        if not isinstance(r, dict):
            errs.append(f"{where} must be an object")
            continue
        for key in ("name", "offline_install", "headless_automatable"):
            if not _nonempty_str(r.get(key)):
                errs.append(f"{where}.{key} must be a non-empty string")
        if "priority" in r and r["priority"] is not None and not _nonempty_str(r["priority"]):
            errs.append(f"{where}.priority must be a non-empty string or null")
        status = r.get("status")
        if status not in STATUS_VERDICTS:
            errs.append(f"{where}.status {status!r} not in {tuple(STATUS_VERDICTS)}")
        verdict = r.get("verdict")
        if verdict not in VERDICTS:
            errs.append(f"{where}.verdict {verdict!r} not in {VERDICTS}")
        elif status in STATUS_VERDICTS and verdict not in STATUS_VERDICTS[status]:
            errs.append(f"{where}: verdict {verdict!r} inconsistent with status {status!r}")
        _check_existence(where, r.get("existence"), errs)
        lic = r.get("license")
        if not isinstance(lic, dict):
            errs.append(f"{where}.license must be an object")
        else:
            if "open_source" not in lic:
                errs.append(f"{where}.license.open_source missing")
            if "code_spdx" not in lic and "assets_spdx" not in lic:
                errs.append(f"{where}.license.code_spdx missing (null allowed when unknown)")
        for key in ("local_requirements", "local_evidence"):
            if not isinstance(r.get(key), dict) or not r[key]:
                errs.append(f"{where}.{key} must be a non-empty object (evidence required for every route)")
        reasons = r.get("reasons")
        if not (isinstance(reasons, list) and reasons and all(_nonempty_str(x) for x in reasons)):
            errs.append(f"{where}.reasons must be a non-empty list of strings")
        if not isinstance(r.get("unknowns"), list):
            errs.append(f"{where}.unknowns must be a list (may be empty)")

    dec = doc.get("decisions")
    if not isinstance(dec, dict):
        errs.append("screening: decisions must be an object")
    else:
        for k in DECISION_KEYS:
            if k in dec and not isinstance(dec.get(k), list):
                errs.append(f"screening: decisions.{k} must be a list")
        for k in dec:
            if k != "rationale" and k not in DECISION_KEYS:
                errs.append(f"screening: unknown decisions bucket {k!r}")
        listed = []
        for k in DECISION_KEYS:
            for rid in dec.get(k, []) if isinstance(dec.get(k), list) else []:
                listed.append(rid)
                if rid not in routes:
                    errs.append(f"screening: decisions.{k} lists unknown route {rid!r}")
                elif routes[rid].get("verdict") != k:
                    errs.append(f"screening: decisions.{k} lists {rid} but its verdict is {routes[rid].get('verdict')!r}")
        for rid in set(listed):
            if listed.count(rid) > 1:
                errs.append(f"screening: route {rid} listed in more than one decision bucket")
        for rid in ROUTES:
            if rid in routes and routes[rid].get("verdict") in VERDICTS and rid not in listed:
                errs.append(f"screening: route {rid} (verdict {routes[rid]['verdict']!r}) missing from decisions")
    return errs


def validate_acceptance(doc):
    """Validate an r-acceptance/v1 document (template or measured report)."""
    errs = []
    if not isinstance(doc, dict):
        return ["acceptance: top level must be an object"]
    if doc.get("schema") != SCHEMA_ACCEPTANCE:
        errs.append(f"acceptance: schema must be {SCHEMA_ACCEPTANCE!r}, got {doc.get('schema')!r}")
    for k in ACCEPTANCE_TOP_KEYS:
        if k not in doc:
            errs.append(f"acceptance: missing top-level key {k!r}")
    is_template = isinstance(doc.get("template_notes"), dict)
    if not _nonempty_str(doc.get("route_name")) and not is_template:
        errs.append("acceptance: route_name must be a non-empty string")
    if not _nonempty_str(doc.get("route")):
        errs.append("acceptance: route must be a non-empty string")

    tool = doc.get("tool")
    if isinstance(tool, dict):
        cost = tool.get("api_cost_usd")
        if cost is not None and not isinstance(cost, (int, float)):
            errs.append("acceptance: tool.api_cost_usd must be number or null")
        mi = tool.get("man_interventions")
        if mi is not None and not isinstance(mi, int):
            errs.append("acceptance: tool.man_interventions must be int or null")
    elif "tool" in doc:
        errs.append("acceptance: tool must be an object")

    outputs = doc.get("outputs")
    if isinstance(outputs, dict):
        em = outputs.get("editable_mesh")
        if em is not None and not isinstance(em, bool):
            errs.append("acceptance: outputs.editable_mesh must be bool or null")
    elif "outputs" in doc:
        errs.append("acceptance: outputs must be an object")

    topo = doc.get("topology")
    if isinstance(topo, dict):
        base = topo.get("base")
        if not isinstance(base, dict):
            errs.append("acceptance: topology.base must be an object")
        else:
            for k in ("verts", "faces", "quads", "ngons", "nonmanifold_edges", "degenerate_faces"):
                if k not in base:
                    errs.append(f"acceptance: topology.base.{k} missing")
                elif base[k] is not None and (not isinstance(base[k], int) or base[k] < 0):
                    errs.append(f"acceptance: topology.base.{k} must be non-negative int or null")
            if (isinstance(base.get("quads"), int) and isinstance(base.get("faces"), int)
                    and base["faces"] > 0 and isinstance(base.get("quad_ratio"), (int, float))):
                expect = base["quads"] / base["faces"]
                if abs(base["quad_ratio"] - expect) > 0.01:
                    errs.append(f"acceptance: topology.base.quad_ratio inconsistent with quads/faces ({expect:.4f})")
        ev = topo.get("evaluated")
        if not isinstance(ev, dict):
            errs.append("acceptance: topology.evaluated must be an object")
        else:
            si = ev.get("self_intersection_pairs")
            if si is not None and (not isinstance(si, int) or si < 0):
                errs.append("acceptance: topology.evaluated.self_intersection_pairs must be non-negative int or null")
    elif "topology" in doc:
        errs.append("acceptance: topology must be an object")

    uv = doc.get("uv")
    if isinstance(uv, dict):
        if "uv_layer" not in uv:
            errs.append("acceptance: uv.uv_layer missing")
        for k in ("islands", "overlap_area_ratio", "flipped_fraction", "stretch_p95"):
            if k not in uv:
                errs.append(f"acceptance: uv.{k} missing")
    elif "uv" in doc:
        errs.append("acceptance: uv must be an object")

    sw = doc.get("skin_weights")
    if isinstance(sw, dict):
        for k in ("armature_bones", "vertices", "unweighted_vertices", "max_influences",
                  "mean_influences", "over4_fraction", "weight_sum_min", "weight_sum_max"):
            if k not in sw:
                errs.append(f"acceptance: skin_weights.{k} missing")
    elif "skin_weights" in doc:
        errs.append("acceptance: skin_weights must be an object")

    if not isinstance(doc.get("pose_test"), dict):
        errs.append("acceptance: pose_test must be an object")

    tlp = doc.get("three_layer_penetration")
    if isinstance(tlp, dict):
        for k in ("human_sock", "sock_boot", "boot_self_intersection"):
            if k not in tlp:
                errs.append(f"acceptance: three_layer_penetration.{k} missing")
                continue
            v = tlp[k]
            if v is not None:
                if not isinstance(v, dict) or not all(x in v for x in ("frame", "intersections", "depth_mm")):
                    errs.append(f"acceptance: three_layer_penetration.{k} must be null or "
                                "{frame, intersections, depth_mm}")
    elif "three_layer_penetration" in doc:
        errs.append("acceptance: three_layer_penetration must be an object")

    ts = doc.get("timing_s")
    if isinstance(ts, dict):
        for k, v in ts.items():
            if v is not None and not isinstance(v, (int, float)):
                errs.append(f"acceptance: timing_s.{k} must be number or null")
    elif "timing_s" in doc:
        errs.append("acceptance: timing_s must be an object")

    if not isinstance(doc.get("license"), dict):
        errs.append("acceptance: license must be an object")
    if not isinstance(doc.get("post_gen_editability"), dict):
        errs.append("acceptance: post_gen_editability must be an object")
    if not isinstance(doc.get("limitations"), list):
        errs.append("acceptance: limitations must be a list")
    return errs


# ---------------------------------------------------------------------------
# local machine check (stdlib only; subprocess with hard timeouts)
# ---------------------------------------------------------------------------
def _run(cmd, timeout=20):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (out.stdout or "") + (out.stderr or ""), out.returncode
    except Exception as exc:  # noqa: BLE001
        return f"{type(exc).__name__}: {exc}", -1


def probe_machine(blender="", node="", mpfb_zip=""):
    """Measure the current machine; returns a plain dict."""
    info = {}
    blender = blender or ("/home/user/bin/blender" if Path("/home/user/bin/blender").exists() else (shutil.which("blender") or ""))
    if blender:
        out, rc = _run([blender, "--version"])
        m = re.search(r"Blender\s+(\d+\.\d+\.\d+)", out)
        info["blender_path"] = blender
        info["blender_version"] = m.group(1) if (rc == 0 and m) else None
    else:
        info["blender_path"] = None
        info["blender_version"] = None
    node = node or shutil.which("node") or ""
    if node:
        out, rc = _run([node, "--version"])
        m = re.search(r"v(\d+)\.(\d+)\.(\d+)", out)
        info["node_version"] = m.group(0) if (rc == 0 and m) else None
        info["node_major"] = int(m.group(1)) if m else None
    else:
        info["node_version"] = None
        info["node_major"] = None
    info["python_version"] = "%d.%d.%d" % sys.version_info[:3]
    info["uv"] = shutil.which("uv")
    info["chromium"] = shutil.which("chromium") or shutil.which("chromium-browser")
    info["gpu"] = "present" if shutil.which("nvidia-smi") else "none"
    if mpfb_zip and Path(mpfb_zip).exists():
        h = hashlib.sha256(Path(mpfb_zip).read_bytes()).hexdigest()
        info["mpfb_zip_sha256"] = h
    else:
        info["mpfb_zip_sha256"] = None
    return info


def compare_machine(screening, machine):
    """Compare measured machine facts against screening claims; return error strings."""
    errs = []
    claimed = screening.get("machine", {})
    if machine.get("blender_version"):
        if machine["blender_version"] not in str(claimed.get("blender", "")):
            errs.append(f"machine: measured Blender {machine['blender_version']} not in screening claim {claimed.get('blender')!r}")
    else:
        errs.append("machine: blender not found at /home/user/bin/blender or PATH")
    if machine.get("node_version"):
        if machine["node_version"].lstrip("v") not in str(claimed.get("node", "")):
            errs.append(f"machine: measured Node {machine['node_version']} not in screening claim {claimed.get('node', '')!r}")
        if machine.get("node_major") is not None and machine["node_major"] < 22:
            errs.append("machine: Node < 22 (Humanoit needs >= 22.12)")
    if machine.get("gpu") == "present":
        errs.append("machine: GPU detected, but screening assumes headless CPU-only VM; re-check R2/R3 reasons")
    r4 = screening.get("routes", {}).get("R4", {})
    claimed_sha = (r4.get("existence") or {}).get("archive_sha256")
    if machine.get("mpfb_zip_sha256") and claimed_sha and machine["mpfb_zip_sha256"] != claimed_sha:
        errs.append("machine: cached MPFB archive sha256 differs from screening R4 archive_sha256")
    return errs


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--screening", default=str(SCREENING_PATH))
    ap.add_argument("--acceptance", action="append", default=[],
                    help="r-acceptance/v1 JSON to validate (repeatable)")
    ap.add_argument("--acceptance-dir", default="", help="validate every *.json in this dir except screening")
    ap.add_argument("--check-local", action="store_true", help="re-probe this machine vs screening claims")
    ap.add_argument("--mpfb-zip", default="/home/user/sockboots-data/r-screen/dl/mpfb-2.0.18.zip")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    errors = []
    report = {"screening": None, "acceptance": {}, "machine": None}

    sp = Path(a.screening)
    if sp.exists():
        try:
            doc = _load(sp)
            e = validate_screening(doc)
            report["screening"] = {"path": str(sp), "ok": not e, "errors": e}
            errors += e
        except Exception as exc:  # noqa: BLE001
            msg = f"screening: cannot parse {sp}: {exc}"
            report["screening"] = {"path": str(sp), "ok": False, "errors": [msg]}
            errors.append(msg)
    else:
        msg = f"screening: file not found: {sp}"
        report["screening"] = {"path": str(sp), "ok": False, "errors": [msg]}
        errors.append(msg)

    acc_paths = [Path(p) for p in a.acceptance]
    if a.acceptance_dir:
        d = Path(a.acceptance_dir)
        if d.is_dir():
            acc_paths += sorted(p for p in d.glob("*.json") if "screening" not in p.name)
    for ap_ in acc_paths:
        try:
            e = validate_acceptance(_load(ap_))
        except Exception as exc:  # noqa: BLE001
            e = [f"acceptance: cannot parse {ap_}: {exc}"]
        report["acceptance"][str(ap_)] = {"ok": not e, "errors": e}
        errors += [f"{ap_}: {x}" for x in e]

    if a.check_local and sp.exists():
        doc = _load(sp)
        machine = probe_machine(mpfb_zip=a.mpfb_zip)
        me = compare_machine(doc, machine)
        report["machine"] = {"measured": machine, "ok": not me, "errors": me}
        errors += me

    report["ok"] = not errors
    report["error_count"] = len(errors)
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"screening: {'OK' if report['screening']['ok'] else 'FAIL'} ({a.screening})")
        for p, r in report["acceptance"].items():
            print(f"acceptance: {'OK' if r['ok'] else 'FAIL'} ({p})")
        if report["machine"] is not None:
            print(f"machine-check: {'OK' if report['machine']['ok'] else 'FAIL'}")
            print("  measured:", json.dumps(report["machine"]["measured"], ensure_ascii=False))
        for e in errors:
            print("  ERROR:", e)
        print("RESULT:", "PASS" if not errors else "FAIL")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())