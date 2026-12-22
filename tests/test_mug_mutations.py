# test-suite: blender order=5
"""Error-contrast branch for the mug course: two bad-handle variants must be caught by expect.form.

Control: courses/mug/mug.json exports and passes every chapter contract
("55 steps; 290 pause points; geometry OK").

Mutants (chapter 3 handle replaced, the rest of the lesson untouched):
  square-handle  方折杯把: one 90° turn down, one 90° turn back — no 22.5° arcs.
  root-collapse  根部塌陷: after the root extrusion the ring pinches to 55 % for a
                 0.025 m groove and restores to full size at the original plane, so
                 the free handle is identical to the control while the root crease
                 stays. Outer size/center are unchanged.

Both mutants keep the same outer dimensions (size/center contracts pass) and the
same closed orientable topology (topology contract passes); the full check must
stop exactly at the `form.smooth` boxes of chapter 5:
  square-handle -> 杯把弧段, root-collapse -> 杯把根部过渡.

The bridge chapter stores `near` hints normalised to the local bounding box, so a
changed handle shifts the normalisation: hints are re-derived from the boundary
edges after DELETE_FACE with a bounds-only export pass before the real run.

Usage:
  python tests/test_mug_mutations.py [--json out.json]
"""
import atexit
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
from math import cos, sin
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import blender_command  # noqa: E402
import numpy as np  # noqa: E402
from form_quality import max_dihedral, slice_roundness  # noqa: E402

COURSE = ROOT / "courses/mug/mug.json"
SQUARE_L1 = 0.494           # extra horizontal arm before the 90° turn
SQUARE_L2 = 0.688           # lower arm back to the hole plane (L1 + 0.194)
SQUARE_DROP = 1.006         # vertical leg down to the hole height
NECK_SCALE = 0.55           # root pinches to 55 %
NECK_DEPTH = 0.025          # groove depth along -X
ROOT_EXTRUDE = 0.315        # 0.29 + NECK_DEPTH so the restored ring lands on the control plane
ROOT_RESTORE = 1 / NECK_SCALE


def run(cmd, cwd, env=None, timeout=300):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def rot_matrix(rot):
    x, y, z = rot
    return (np.array([[cos(z), -sin(z), 0], [sin(z), cos(z), 0], [0, 0, 1]])
            @ np.array([[cos(y), 0, sin(y)], [0, 1, 0], [-sin(y), 0, cos(y)]])
            @ np.array([[1, 0, 0], [0, cos(x), -sin(x)], [0, sin(x), cos(x)]]))


def replace_handle(lesson, new_steps):
    ch = lesson["chapters"][2]["steps"]
    cut = next(i for i, s in enumerate(ch) if s["cmd"] == "E X 0.29") + 1
    ch[cut:] = new_steps


def square_handle(lesson):
    replace_handle(lesson, [
        {"cmd": "E X %.3f" % SQUARE_L1, "title": "方折：继续水平伸出"},
        {"cmd": "R Y 90", "title": "端面转 90° 朝下"},
        {"cmd": "E Z -%.3f" % SQUARE_DROP, "title": "垂直下折"},
        {"cmd": "R Y 90", "title": "端面再转 90° 朝墙"},
        {"cmd": "E X -%.3f" % SQUARE_L2, "title": "水平折回"},
    ])


def root_collapse(lesson):
    ch = lesson["chapters"][2]["steps"]
    i = next(i for i, s in enumerate(ch) if s["cmd"] == "E X 0.29")
    ch[i]["cmd"] = "E X %.3f" % ROOT_EXTRUDE
    ch[i + 1:i + 1] = [
        {"cmd": "S %g" % NECK_SCALE, "title": "根部缩颈到 55%"},
        {"cmd": "E X -%.3f" % NECK_DEPTH, "title": "短程回折"},
        {"cmd": "S %.4f" % ROOT_RESTORE, "title": "恢复截面"},
    ]


def export(blender, workdir, lesson):
    (workdir / "mug.json").write_text(json.dumps(lesson, ensure_ascii=False, indent=2), encoding="utf-8")
    return run([blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                "--python", str(ROOT / "engine/export.py"), "--", "mug.json"], workdir)


def boundary_hints(workdir):
    """Normalised near-hints for every boundary edge left after the cap DELETE_FACE."""
    topo = json.loads((workdir / "output/mug/topology.json").read_text(encoding="utf-8"))
    rec = next(e for e in reversed(topo) if e)
    v = np.array(rec["v"], float)
    lo, hi = v.min(0), v.max(0)
    incidence = {}
    for poly in rec["f"]:
        for a, b in zip(poly, poly[1:] + poly[:1]):
            key = (min(a, b), max(a, b))
            incidence[key] = incidence.get(key, 0) + 1
    edges = [k for k, c in incidence.items() if c == 1]
    mids = np.array([(v[a] + v[b]) / 2 for a, b in edges])
    return [[round(float(2 * (m[k] - lo[k]) / (hi[k] - lo[k]) - 1), 5) for k in range(3)] for m in mids]


def build_and_check(blender, workdir, bench, lesson):
    """Export once without the bridge steps to derive EDGE hints, then export and check the full lesson."""
    probe = copy.deepcopy(lesson)
    probe["chapters"][3]["steps"] = probe["chapters"][3]["steps"][:1] + [{"cmd": "EXIT", "title": "probe exit"}]
    bounds = bench / "bounds"
    bounds.mkdir(parents=True, exist_ok=True)
    exp = export(blender, bounds, probe)
    assert exp.returncode == 0, "bounds export failed: " + exp.stdout[-1500:] + exp.stderr[-1500:]
    hints = boundary_hints(bounds)
    assert len(hints) == 12, f"expected 12 boundary edges after cap DELETE_FACE, got {len(hints)}"
    lesson["chapters"][3]["steps"][1]["near"] = hints
    exp = export(blender, workdir, lesson)
    assert exp.returncode == 0, "export failed: " + exp.stdout[-1500:] + exp.stderr[-1500:]
    env = os.environ.copy()
    env["MOTION_STUDIO_RUN_TRACK"] = "write"
    chk = run([sys.executable, str(ROOT / "engine/check.py"), "mug.json"], workdir, env)
    text = (chk.stdout + "\n" + chk.stderr).replace("\r", "")
    lines = [line for line in text.splitlines() if line.strip()]
    return chk.returncode, text, (lines[-1] if lines else ""), len(hints)


def measure(workdir, lesson):
    """Form metrics on the final evaluated mesh, using the course's own form boxes."""
    wire = json.loads((workdir / "output/mug/wire.json").read_text(encoding="utf-8"))
    mesh = json.loads((workdir / "output/mug/mesh.json").read_text(encoding="utf-8"))
    key, loc, rot, scale, name = mesh[1][-1][-1]
    v = np.array(wire[key][0], float) * np.array(scale) @ rot_matrix(rot).T + np.array(loc)
    t = np.array(wire[key][2], int)[:, :3]
    form = lesson["chapters"][4]["expect"]["马克杯"]["form"]
    out = {"roundness": {}, "max_dihedral": {}}
    for item in form["roundness"]:
        out["roundness"][item["name"]] = round(float(slice_roundness(v, t, item["axis"], item["at"])["roundness"]), 5)
    for item in form["smooth"]:
        out["max_dihedral"][item["name"]] = round(float(max_dihedral(v, t, item["box"])[0]), 2)
    lo, hi = v.min(0), v.max(0)
    out["size"] = [round(float(x), 3) for x in hi - lo]
    out["center"] = [round(float(x), 3) for x in (hi + lo) / 2]
    return out


def main():
    report_path = None
    if "--json" in sys.argv:
        report_path = Path(sys.argv[sys.argv.index("--json") + 1])
    blender = blender_command()
    base = json.loads(COURSE.read_text(encoding="utf-8"))
    spec = base["chapters"][4]["expect"]["马克杯"]
    tol = spec.get("tol", 0.01)
    report = {"course": "mug", "control": None, "mutants": []}
    with_temp = Path(tempfile.mkdtemp(prefix="mug-mutations-"))
    atexit.register(shutil.rmtree, with_temp, True)

    # Control: the unmodified course must pass every chapter contract end to end.
    cdir = with_temp / "control"
    cdir.mkdir(parents=True, exist_ok=True)
    code, text, last, hints = build_and_check(blender, cdir, with_temp / "control-probe", copy.deepcopy(base))
    assert code == 0, "control course failed:\n" + text[-3000:]
    assert last == "55 steps; 290 pause points; geometry OK", last
    cmetrics = measure(cdir, base)
    for name, value in cmetrics["max_dihedral"].items():
        limit = next(i["max_dihedral"] for i in spec["form"]["smooth"] if i["name"] == name)
        assert value <= limit, f"control {name} {value} > {limit}"
    for name, value in cmetrics["roundness"].items():
        limit = next(i["max"] for i in spec["form"]["roundness"] if i["name"] == name)
        assert value <= limit, f"control {name} {value} > {limit}"
    report["control"] = {"steps": 55, "pause_points": 290, "result": last, "metrics": cmetrics}
    print("control OK:", last, "| form", cmetrics["max_dihedral"], cmetrics["roundness"])

    mutants = [
        ("square-handle", "方折杯把：一次 90° 下折 + 90° 折回，没有 22.5° 分段圆弧", square_handle,
         "form.smooth 杯把弧段 max dihedral"),
        ("root-collapse", "根部塌陷：出根后环缩到 55% 形成 0.025 m 深缩颈沟再恢复", root_collapse,
         "form.smooth 杯把根部过渡 max dihedral"),
    ]
    for mid, desc, mutate, needle in mutants:
        mdir = with_temp / mid
        mdir.mkdir(parents=True, exist_ok=True)
        lesson = copy.deepcopy(base)
        mutate(lesson)
        code, text, last, hints = build_and_check(blender, mdir, with_temp / (mid + "-probe"), lesson)
        assert code != 0, f"{mid}: mutant was accepted by the geometry check"
        assert needle in text, f"{mid}: rejected for the wrong reason: {last}"
        metrics = measure(mdir, lesson)
        # Dimension contracts must still pass: the rejection is specific to form, not a size side effect.
        assert np.allclose(metrics["size"], spec["size"], atol=tol), f"{mid}: size drifted {metrics['size']}"
        assert np.allclose(metrics["center"], spec["center"], atol=tol), f"{mid}: center drifted {metrics['center']}"
        steps = sum(len(c["steps"]) for c in lesson["chapters"])
        line = next((l for l in text.splitlines() if needle in l), last)
        report["mutants"].append({"id": mid, "description": desc, "steps": steps, "rejected": True,
                                  "layer": needle, "message": line, "metrics": metrics})
        print(f"{mid} REJECTED at {needle}:", line.split("ValueError: ")[-1])
        print("  metrics", metrics["max_dihedral"], metrics["roundness"], "size", metrics["size"])

    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("report:", report_path)
    print("mug mutations OK: control accepted, 2/2 bad handles rejected at form layer")


if __name__ == "__main__":
    main()
