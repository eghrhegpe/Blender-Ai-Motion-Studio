"""P0 independent audit: silhouette sampling-domain endpoint coverage.

Round-12 showed that ``sample_zs`` (``np.arange(base_z+0.05, top-0.02, step)``)
is end-exclusive.  This script quantifies the blind strip and exercises
boundary counterfactuals *without* changing any production contract.

For every auto-discovered shape and each step in 0.02 / 0.01 / 0.005 / 0.001 m
it records, for the legacy open grid and the explicit closed grid
(``include_end=True``):

* sample count, first/last sample, interval domain, uncovered tail width;
* four boundary counterfactuals (measured profile = target + localized defect):
  - ``top_boundary``: defect only inside the unsampled tail, reaching the stop;
  - ``bottom_boundary``: defect at the lower domain start (already sampled);
  - ``narrow_waist_tail``: narrow waist reaching the stop from inside the tail;
  - ``local_extremum_inside_tail``: sub-step bump strictly inside the tail that
    even a single appended endpoint cannot see (remaining resolution risk).

It also statically lists ``np.arange(`` sampling sites in lathe/vessel/feedback/
expressiveness code so the production impact map is explicit.

Usage:
  python3 courses/lathe_intent/variants/expressiveness_endpoint_audit.py \
      --out /tmp/expressiveness_endpoint_audit.json
"""
import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "engine"))

import lathe_intent as li  # noqa: E402
from expressiveness_shared import (  # noqa: E402
    ENDPOINT_STEPS,
    read_json,
    resolve_shapes,
    sample_zs,
    write_json,
)

TOP_MARGIN = 0.02
BOTTOM_MARGIN = 0.05
PRODUCTION_TOP_MARGIN = 0.015
DEFECT_DELTA = 0.004  # metres, same order as the 0.004 radial budget margin


def domain(surface):
    return {"start": round(surface.base_z + BOTTOM_MARGIN, 6),
            "stop": round(surface.top - TOP_MARGIN, 6)}


def grid_report(surface, step, include_end=False):
    """Coverage facts for one grid; never mutates production sampling."""
    start = surface.base_z + BOTTOM_MARGIN
    stop = surface.top - TOP_MARGIN
    zs = sample_zs(surface, step, include_end=include_end)
    last = zs[-1]
    uncovered = max(0.0, stop - last)
    return {
        "step": step,
        "include_end": include_end,
        "count": len(zs),
        "first": zs[0],
        "last": last,
        "domain_start": round(start, 6),
        "domain_stop": round(stop, 6),
        "covers_domain_start": abs(zs[0] - start) <= 1e-6,
        "covers_domain_stop": abs(last - stop) <= 1e-6,
        "uncovered_tail_m": round(uncovered, 6),
        "zs": zs,
    }


def _window(z, center, half):
    """Compact C1 cosine defect support on ``|z-center| < half``."""
    if half <= 0:
        return 0.0
    d = abs(z - center)
    if d >= half:
        return 0.0
    return 0.5 * (1.0 + math.cos(math.pi * d / half))


def _defect(kind, z, start, stop, last_open, gap, delta):
    if kind == "top_boundary":
        # Flat defect confined to the unsampled tail; reaches the stop.
        return delta if z > last_open + 1e-12 else 0.0
    if kind == "bottom_boundary":
        # Control: at the lower endpoint, which np.arange already includes.
        return delta if z <= start + 0.02 + 1e-12 else 0.0
    if kind == "narrow_waist_tail":
        # Narrow waist support crossing the stop from inside the tail.
        if gap <= 0:
            return -delta * _window(z, stop, gap if gap > 0 else 1e-9)
        return -delta * _window(z, stop - 0.15 * gap, 0.30 * gap)
    if kind == "local_extremum_inside_tail":
        # Sub-step local extremum strictly between last open sample and stop;
        # a single appended stop point cannot see it either.
        center = last_open + 0.5 * gap
        half = max(0.20 * gap, 1e-9)
        return delta * _window(z, center, half)
    raise ValueError(f"unknown counterfactual: {kind}")


def counterfactual_report(surface, step, delta=DEFECT_DELTA):
    """Compare max sampled defect for open vs closed grids (true max = delta)."""
    start = surface.base_z + BOTTOM_MARGIN
    stop = surface.top - TOP_MARGIN
    open_zs = sample_zs(surface, step, include_end=False)
    closed_zs = sample_zs(surface, step, include_end=True)
    last_open = open_zs[-1]
    gap = max(0.0, stop - last_open)
    out = {}
    for kind in ("top_boundary", "bottom_boundary", "narrow_waist_tail",
                 "local_extremum_inside_tail"):
        open_err = max(abs(_defect(kind, z, start, stop, last_open, gap, delta)) for z in open_zs)
        closed_err = max(abs(_defect(kind, z, start, stop, last_open, gap, delta)) for z in closed_zs)
        out[kind] = {
            "true_max_m": delta,
            "open_max_sampled_m": round(open_err, 6),
            "closed_max_sampled_m": round(closed_err, 6),
            "open_hidden": open_err < 1e-9,
            "closed_eliminates_hidden": open_err < 1e-9 and closed_err > 1e-9,
        }
    return out


def scan_sampling_sites(root=ROOT):
    """Static inventory of ``np.arange(`` sites in lathe/vessel/feedback/expressiveness code."""
    root = Path(root)
    dirs = [root / "courses" / "lathe_intent" / "variants", root / "engine", root / "scripts"]
    name_tokens = ("lathe", "vessel", "feedback", "expressiveness")
    sites = []
    seen = set()
    for folder in dirs:
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*.py")):
            if not any(token in path.name.lower() for token in name_tokens):
                continue
            if path.name == Path(__file__).name:
                continue  # this audit's own documentation/pattern strings are not sampling sites
            resolved = path.resolve()
            if resolved in seen or not resolved.is_file():
                continue
            seen.add(resolved)
            for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if "arange(" not in line:
                    continue
                rel = resolved.relative_to(root.resolve()).as_posix()
                if rel.endswith("lathe_intent.py") and "self.top - 0.015" in line:
                    role = "production_lathe_intent_acceptance"
                elif "expressiveness_shared.py" in rel:
                    role = "expressiveness_audit_and_validator"
                else:
                    role = "research_controller_or_diagnostic"
                sites.append({"path": rel, "line": lineno, "role": role, "source": line.strip()})
    return sites


def audit_shape(name, intent_path, steps=ENDPOINT_STEPS):
    surface = li.ShapeSpec(read_json(intent_path))
    grids = {}
    counterfactuals = {}
    for label, step in steps:
        open_rep = grid_report(surface, step, include_end=False)
        closed_rep = grid_report(surface, step, include_end=True)
        # Keep the evidence compact: drop the verbose z list after computing gaps.
        grids[label] = {
            "open": {k: v for k, v in open_rep.items() if k != "zs"},
            "closed": {k: v for k, v in closed_rep.items() if k != "zs"},
        }
        counterfactuals[label] = counterfactual_report(surface, step)
    return {
        "shape": name,
        "base_z": surface.base_z,
        "top_z": surface.top,
        "feature_kind": surface.kind,
        "sampling_domain": domain(surface),
        "steps": grids,
        "counterfactuals": counterfactuals,
    }


def audit(shapes=None, steps=ENDPOINT_STEPS, root=ROOT):
    return {
        "meta": {
            "scope": "independent P0 sampling-endpoint audit; production controller/contracts unchanged",
            "margin_bottom_m": BOTTOM_MARGIN,
            "margin_top_m": TOP_MARGIN,
            "production_top_margin_m": PRODUCTION_TOP_MARGIN,
            "defect_delta_m": DEFECT_DELTA,
            "steps_m": [label for label, _ in steps],
            "open_sampling": "np.arange(base_z+0.05, top-0.02, step) (end-exclusive)",
            "closed_sampling": "same grid + explicit domain stop (sample_zs include_end=True)",
        },
        "sampling_sites": scan_sampling_sites(root),
        "shapes": {name: audit_shape(name, path, steps) for name, path in resolve_shapes(shapes)},
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/expressiveness_endpoint_audit.json")
    ap.add_argument("--shapes", nargs="+", default=None)
    args = ap.parse_args(argv)
    result = audit(args.shapes)
    write_json(args.out, result)
    print("[endpoint audit] sampling sites:")
    for site in result["sampling_sites"]:
        print(f"  {site['path']}:{site['line']}: {site['source']}")
    for name, shape in result["shapes"].items():
        parts = []
        for label, rep in shape["steps"].items():
            tail = rep["open"]["uncovered_tail_m"]
            added = rep["closed"]["count"] - rep["open"]["count"]
            parts.append(f"{label}: tail={tail:.4f}m +{added}pt")
        top = shape["counterfactuals"].get("0.01", {}).get("top_boundary", {})
        print(f"[endpoint audit] {name}: " + " | ".join(parts)
              + f" | top_defect open={top.get('open_max_sampled_m')} closed={top.get('closed_max_sampled_m')}")
    print(f"[endpoint audit] wrote {args.out}")


if __name__ == "__main__":
    main()
