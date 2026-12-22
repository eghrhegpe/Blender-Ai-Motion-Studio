"""Independent geometry oracle for native mug Spin experiments.

Use after generating real exporter output (not a synthetic or interpolated mesh):
  python courses/mug/variants/check_spin_geometry.py CONTROL/output/mug CANDIDATE/output/mug [...]

The original chapter-four bridge and chapter-five final contracts keep their
existing thresholds. The supplemental witness rays detect an intact cavity and
an open handle, relative to stock measurements. They are sparse local witnesses,
not proof of global wall thickness or an exhaustive shape-distance bound.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "engine"))
from contract_ledger import evaluated_snap, ray_hits, topology_stats
from form_quality import max_dihedral, slice_roundness
from topology_math import self_intersections

RAYS = {
    "cavity_floor": ((0, 0, 2.2), (0, 0, -1)),
    "opposite_wall": ((0, 0, .9), (-1, 0, 0)),
    "handle_side_wall": ((0, 0, .9), (1, 0, 0)),
    "handle_hole_inner": ((1.2, -2, 1), (0, 1, 0)),
    "handle_hole_outer": ((1.4, -2, 1), (0, 1, 0)),
    "handle_arc": ((1.7, -2, 1), (0, 1, 0)),
}


def load(output):
    def read(name):
        return json.loads((output / (name + ".json")).read_text(encoding="utf-8"))

    wire = read("wire")
    snaps = read("mesh")[1]
    stacks = read("stacks")
    specs = json.loads((ROOT / "courses/mug/mug.json").read_text(encoding="utf-8"))["chapters"]
    final_spec = specs[-1]["expect"]
    assert len(final_spec) == 1
    name = next(iter(final_spec))
    # The experiment replaces only the handle-construction block. The same final
    # two steps SUB + SMOOTH must still follow the completed bridge.
    tail = [s["cmd"] for s in specs[-1]["steps"]]
    assert tail == ["SUB 2", "SMOOTH"], tail
    bridge_index = len(snaps) - 1 - len(tail)
    assert bridge_index > 0
    final = evaluated_snap(snaps[-1], wire)[name]
    bridge = evaluated_snap(snaps[bridge_index], wire)[name]
    return (bridge, final, dict(stacks[-1])[name],
            specs[-2]["expect"][name], final_spec[name], len(snaps) - 1)


def topology(v, t):
    stats = topology_stats("mug", v, t)
    stats["self_intersections"] = self_intersections(v, t)
    return stats


def matches(stats, expected):
    return [k for k, want in expected.items() if stats[k] != want]


def ray_witnesses(v, t):
    return {k: ray_hits(v, t, o, d) for k, (o, d) in RAYS.items()}


def ray_failures(witness, control):
    failures = []
    for key, want in control.items():
        got = witness[key]
        # Both open-handle rays must remain unobstructed; the cavity and opposite
        # wall coordinates must agree within stock dimensional tolerance.
        # On the handle itself we allow 30mm local movement (the sweep is not an
        # exact shape clone), but require the same number of hits.
        if key == "handle_side_wall":
            # First two hits are cup wall, remaining two are handle.
            close = len(got) == len(want) and np.allclose(got[:2], want[:2], rtol=0, atol=.01)
            close = close and np.allclose(got[2:], want[2:], rtol=0, atol=.03)
        else:
            tol = .03 if key == "handle_arc" else .01
            close = len(got) == len(want) and np.allclose(got, want, rtol=0, atol=tol)
        if not close:
            failures.append(key)
    return failures


def measure(output, stock_witness=None):
    bridge, final, modifiers, bridge_spec, final_spec, steps = load(output)
    v, t = final
    failures = []
    stats = {}
    for name, (vertices, tris), spec in (("bridge", bridge, bridge_spec),
                                        ("final", final, final_spec)):
        stats[name] = topology(vertices, tris)
        failures += [name + ".topology." + k for k in matches(stats[name], spec["topology"])]
        stats[name]["vertices"] = len(vertices)
        stats[name]["triangles"] = len(tris)
    if modifiers != final_spec["modifiers"]:
        failures.append("modifiers")
    lo, hi = v.min(0), v.max(0)
    size, center = hi - lo, (hi + lo) / 2
    for key, val in (("size", size), ("center", center)):
        if not np.allclose(val, final_spec[key], rtol=0, atol=final_spec["tol"]):
            failures.append(key)
    form = {}
    form_errors = {}
    for item in final_spec["form"]["roundness"]:
        name = item["name"]
        try:
            value = slice_roundness(v, t, item["axis"], item["at"])["roundness"]
        except ValueError as exc:
            value = None
            form_errors[name] = str(exc)
        form[name] = value
        if value is None or value > item["max"]:
            failures.append(name)
    for item in final_spec["form"]["smooth"]:
        name = item["name"]
        try:
            value, n = max_dihedral(v, t, item["box"])
        except ValueError as exc:
            value, n = None, 0
            form_errors[name] = str(exc)
        form[name] = value
        if value is None or n == 0 or value > item["max_dihedral"]:
            failures.append(name)
    witness = ray_witnesses(v, t)
    if stock_witness is not None:
        failures += ["witness." + k for k in ray_failures(witness, stock_witness)]
    return {"steps": steps, "size": size.tolist(), "center": center.tolist(),
            "topology": stats, "form": form, "form_errors": form_errors,
            "rays": witness, "failures": failures}


def negative_controls(control, witness):
    _, (v, t), _, _, spec, _ = load(control)
    # A genuine omitted face on stock: existing final-topology contract rejects
    # the resulting open boundary regardless of unchanged outer bounds.
    assert "boundaries" in matches(topology(v, t[:-1]), spec["topology"])
    # Invert a real triangle: the two incident edge directions now disagree.
    flipped = t.copy()
    flipped[0] = flipped[0, ::-1]
    assert "orientation_conflicts" in matches(topology(v, flipped), spec["topology"])
    # Put an occluder across the stock handle opening: shape witness alone must
    # fail even with an input that has unchanged original vertices and triangles.
    plug = np.array([[1.0, 0., .85], [1.48, 0., .85], [1.24, 0., 1.3]])
    plug_t = np.array([[len(v), len(v)+1, len(v)+2]])
    blocked = ray_witnesses(np.vstack([v, plug]), np.vstack([t, plug_t]))
    assert "handle_hole_inner" in ray_failures(blocked, witness)
    return ["omitted face", "inverted face", "occluded handle"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("paths", type=Path, nargs="+")
    args = p.parse_args()
    control = measure(args.paths[0])
    assert not control["failures"], control
    witness = control["rays"]
    assert [len(witness[k]) for k in RAYS] == [2, 2, 4, 0, 0, 2], witness
    report = {"stock": control, "negative_controls": negative_controls(args.paths[0], witness)}
    for path in args.paths[1:]:
        report[str(path)] = measure(path, witness)
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
