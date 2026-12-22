"""Scratch harness: build control + two bad-handle variants, export, run full check, print form metrics.

The bridge chapter's EDGE step stores `near` hints normalised to the mesh's
local bounding box at that step; a changed handle changes the bounds, so the
hints are re-derived from the boundary edges after DELETE_FACE (two-pass export).
"""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import blender_command  # noqa: E402
import numpy as np  # noqa: E402
from form_quality import slice_roundness, max_dihedral  # noqa: E402

BASE = json.loads((ROOT / "courses/mug/mug.json").read_text(encoding="utf-8"))
OUT = ROOT / "workbench/mug-v2/mutants"
L1 = float(sys.argv[1]) if len(sys.argv) > 1 else 0.488
L2 = L1 + 0.194


def matrix(rot):
    x, y, z = rot
    from math import cos, sin
    return (np.array([[cos(z), -sin(z), 0], [sin(z), cos(z), 0], [0, 0, 1]])
            @ np.array([[cos(y), 0, sin(y)], [0, 1, 0], [-sin(y), 0, cos(y)]])
            @ np.array([[1, 0, 0], [0, cos(x), -sin(x)], [0, sin(x), cos(x)]]))


def replace_handle(lesson, new_steps):
    ch = lesson["chapters"][2]["steps"]
    cut = next(i for i, s in enumerate(ch) if s["cmd"] == "E X 0.29") + 1
    ch[cut:] = new_steps


def square(lesson):
    replace_handle(lesson, [
        {"cmd": "E X %.3f" % L1, "title": "方折：继续水平伸出"},
        {"cmd": "R Y 90", "title": "端面转 90° 朝下"},
        {"cmd": "E Z -1.006", "title": "垂直下折"},
        {"cmd": "R Y 90", "title": "端面再转 90° 朝墙"},
        {"cmd": "E X -%.3f" % L2, "title": "水平折回"},
    ])


def root_collapse(lesson):
    ch = lesson["chapters"][2]["steps"]
    i = next(i for i, s in enumerate(ch) if s["cmd"] == "E X 0.29")
    ch[i]["cmd"] = "E X 0.315"
    ch[i + 1:i + 1] = [
        {"cmd": "S 0.55", "title": "根部缩颈到 55%"},
        {"cmd": "E X -0.025", "title": "短程回折"},
        {"cmd": "S 1.8182", "title": "恢复截面"},
    ]


def run(cmd, cwd, env=None, timeout=300):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def export(blender, vdir, lesson, tag="mug.json"):
    (vdir / tag).write_text(json.dumps(lesson, ensure_ascii=False, indent=2), encoding="utf-8")
    return run([blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                "--python", str(ROOT / "engine/export.py"), "--", tag], vdir)


def boundary_hints(vdir):
    topo = json.loads((vdir / "output/mug/topology.json").read_text(encoding="utf-8"))
    rec = next(e for e in reversed(topo) if e)
    v = np.array(rec["v"], float)
    lo, hi = v.min(0), v.max(0)
    incidence = {}
    for poly in rec["f"]:
        n = len(poly)
        for a, b in zip(poly, poly[1:] + poly[:1]):
            key = (min(a, b), max(a, b))
            incidence[key] = incidence.get(key, 0) + 1
    edges = [k for k, c in incidence.items() if c == 1]
    mids = np.array([(v[a] + v[b]) / 2 for a, b in edges])
    return [[round(float(2 * (m[k] - lo[k]) / (hi[k] - lo[k]) - 1), 5) for k in range(3)] for m in mids]


def prepare(blender, vdir, bench, lesson):
    """Pass 1: drop the bridge steps, export, derive EDGE hints, pass 2: full export."""
    ch4 = lesson["chapters"][3]["steps"]
    bdir = bench / "bounds"
    bdir.mkdir(parents=True, exist_ok=True)
    probe = copy.deepcopy(lesson)
    probe["chapters"][3]["steps"] = ch4[:1] + [{"cmd": "EXIT", "title": "probe exit"}]
    exp = export(blender, bdir, probe)
    assert exp.returncode == 0, exp.stdout[-2000:] + exp.stderr[-2000:]
    hints = boundary_hints(bdir)
    ch4[1]["near"] = hints
    exp = export(blender, vdir, lesson)
    assert exp.returncode == 0, exp.stdout[-2000:] + exp.stderr[-2000:]
    return len(hints)


def evaluate(vdir):
    wire = json.loads((vdir / "output/mug/wire.json").read_text(encoding="utf-8"))
    mesh = json.loads((vdir / "output/mug/mesh.json").read_text(encoding="utf-8"))
    key, loc, rot, scale, name = mesh[1][-1][-1]
    v = np.array(wire[key][0], float) * np.array(scale) @ matrix(rot).T + np.array(loc)
    t = np.array(wire[key][2], int)[:, :3]
    r1 = slice_roundness(v, t, "Z", 0.9)
    r2 = slice_roundness(v, t, "Z", 1.94)
    smooth = [
        max_dihedral(v, t, [-1.1, -1.1, 0.0, 1.9, 1.1, 1.85]),
        max_dihedral(v, t, [1.05, -0.4, 0.2, 1.9, 0.4, 1.75]),
        max_dihedral(v, t, [0.9, -0.45, 0.25, 1.35, 0.45, 1.75]),
    ]
    lo, hi = v.min(0), v.max(0)
    return dict(round_body=round(float(r1["roundness"]), 5), round_rim=round(float(r2["roundness"]), 5),
                body=round(float(smooth[0][0]), 2), arc=round(float(smooth[1][0]), 2),
                root=round(float(smooth[2][0]), 2),
                minx=round(float(lo[0]), 4), maxx=round(float(hi[0]), 4),
                size=[round(float(x), 3) for x in (hi - lo)],
                center=[round(float(x), 3) for x in (0.5 * (hi + lo))])


def main():
    blender = blender_command()
    for name, fn in [("control", None), ("square", square), ("root", root_collapse)]:
        vdir = OUT / name / "work"
        vdir.mkdir(parents=True, exist_ok=True)
        bench = OUT / name / "probe"
        bench.mkdir(parents=True, exist_ok=True)
        lesson = copy.deepcopy(BASE)
        if fn:
            fn(lesson)
        nh = prepare(blender, vdir, bench, lesson)
        env = os.environ.copy()
        env["MOTION_STUDIO_RUN_TRACK"] = "write"
        chk = run([sys.executable, str(ROOT / "engine/check.py"), "mug.json"], vdir, env)
        tail = (chk.stdout + "\n" + chk.stderr).strip().splitlines()[-1:]
        print(f"[{name}] hints={nh} check exit={chk.returncode} :: " + " | ".join(tail))
        print(f"[{name}] metrics", evaluate(vdir))


if __name__ == "__main__":
    main()
