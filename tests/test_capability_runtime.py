# test-suite: blender order=19
"""Real Blender acceptance for the three engine-capability experiments (A/B/C)."""
import argparse
import copy
import json
import math
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from test_folding_stand import ROOT, world_vertices
from toolchain import blender_command

COURSES = ROOT / "courses"


def invoke(blender, script, path, check=False):
    res = subprocess.run([blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                          "--python", str(script), "--", str(path)], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
    assert res.returncode == 0, res.stdout + res.stderr
    if check:
        res = subprocess.run([sys.executable, str(ROOT / "engine/check.py"), str(path)], cwd=ROOT,
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        assert res.returncode == 0, res.stdout + res.stderr


def run_course(blender, root, name, course, check=True):
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (name + ".json")
    path.write_text(json.dumps(course, ensure_ascii=False), encoding="utf-8")
    invoke(blender, ROOT / "engine/export.py", path, check=check)
    return folder / "output" / name


def load(out):
    meshes, snaps = json.loads((out / "mesh.json").read_text(encoding="utf-8"))
    wire = json.loads((out / "wire.json").read_text(encoding="utf-8"))
    stacks = json.loads((out / "stacks.json").read_text(encoding="utf-8"))
    return meshes, snaps, wire, stacks


def track_depth(obj, snaps):
    depth = 0
    stack = [obj]
    while stack:
        cur = stack.pop()
        for key, *_ in cur:
            if key in snaps.get("parents", {}):
                depth += 1
    return depth


def span(points, axis):
    v = [p[axis] for p in points]
    return max(v) - min(v)


def rounded(points, nd=4):
    return sorted(tuple(round(c, nd) for c in p) for p in points)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blender", default=blender_command())
    args = ap.parse_args()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)

        # ---- A: radial / spiral / combined ARRAY (Object Offset) ----
        fan = json.loads((COURSES / "fan-radial-array/fan-radial-array.json").read_text(encoding="utf-8"))
        out = run_course(args.blender, root, "fan-radial-array", fan)
        meshes, snaps, wire, stacks = load(out)
        assert ["扇叶", ["ARRAY"]] in stacks[-1], stacks[-1]
        world = world_vertices(snaps[-1], wire)
        assert len(world["扇叶"]) == 6 * 8, len(world["扇叶"])  # 6 copies x 8-vert blade
        radii = [math.hypot(p[0], p[1]) for p in world["扇叶"]]
        assert 0.16 < min(radii) and max(radii) < 0.69, (min(radii), max(radii))
        print("A1 fan-radial-array: ARRAY modifier + 6 blades (48 verts), OK", flush=True)

        stair = json.loads((COURSES / "spiral-stair/spiral-stair.json").read_text(encoding="utf-8"))
        out = run_course(args.blender, root, "spiral-stair", stair)
        meshes, snaps, wire, stacks = load(out)
        assert ["台阶", ["ARRAY"]] in stacks[-1], stacks[-1]
        world = world_vertices(snaps[-1], wire)
        zs = [p[2] for p in world["台阶"]]
        assert len(world["台阶"]) == 12 * 8, len(world["台阶"])
        assert abs(min(zs) + 0.02) < 0.01 and abs(max(zs) - 2.22) < 0.01, (min(zs), max(zs))
        print("A2 spiral-stair: ARRAY modifier + 12 steps, z -0.02..2.22, OK", flush=True)

        rail = json.loads((COURSES / "round-railing/round-railing.json").read_text(encoding="utf-8"))
        out = run_course(args.blender, root, "round-railing", rail)
        meshes, snaps, wire, stacks = load(out)
        assert ["立柱", ["ARRAY"]] in stacks[-1], stacks[-1]
        world = world_vertices(snaps[-1], wire)
        assert len(world["立柱"]) == 12 * 64, len(world["立柱"])
        rr = [math.hypot(p[0], p[1]) for p in world["立柱"]]
        assert abs(min(rr) - 0.57) < 0.01 and abs(max(rr) - 0.63) < 0.01, (min(rr), max(rr))
        print("A3 round-railing: ARRAY modifier + 12 posts on r=0.6 ring, OK", flush=True)

        # ---- B: shared mesh edits propagate to every linked alias in snapshots ----
        fse = json.loads((COURSES / "fan-shared-edit/fan-shared-edit.json").read_text(encoding="utf-8"))
        out = run_course(args.blender, root, "fan-shared-edit", fse)
        meshes, snaps, wire, stacks = load(out)
        blades = [f"扇叶{i:02d}" for i in range(2, 7)]
        names = ["扇叶"] + blades
        assert len(snaps) == sum(len(c["steps"]) for c in fse["chapters"]) + 1
        for step_index in (33, len(snaps) - 1):
            final = {name: key for key, *_, name in snaps[step_index]}
            keys = {final[n] for n in names}
            assert len(keys) == 1, (step_index, final)
            assert next(iter(keys)) in meshes
        before_keys = {name: key for key, *_, name in snaps[33]}
        after_keys = {name: key for key, *_, name in snaps[-1]}
        for n in names:
            assert abs(span(wire[before_keys[n]][0], 1) - 0.16) < 0.005, (n, span(wire[before_keys[n]][0], 1))
            assert abs(span(wire[after_keys[n]][0], 1) - 0.136) < 0.005, (n, span(wire[after_keys[n]][0], 1))
        print("B1 fan-shared-edit: 6 aliases share one snapshot mesh key; width 0.16 -> 0.136", flush=True)

        lse = json.loads((COURSES / "louver-shared-edit/louver-shared-edit.json").read_text(encoding="utf-8"))
        out = run_course(args.blender, root, "louver-shared-edit", lse)
        meshes, snaps, wire, stacks = load(out)
        louver_names = ["叶片"] + [f"百叶{i:02d}" for i in range(2, 13)]
        final = {name: key for key, *_, name in snaps[-1]}
        keys = {final[n] for n in louver_names}
        assert len(keys) == 1, final
        before = world_vertices(snaps[-5], wire)  # step before ch3 edit
        after = world_vertices(snaps[-1], wire)
        for n in louver_names:
            assert abs(span(before[n], 0) - 1.2) < 0.02, (n, span(before[n], 0))
            assert abs(span(after[n], 0) - 1.32) < 0.02, (n, span(after[n], 0))
        print("B2 louver-shared-edit: 12 aliases share one snapshot mesh key; width 1.2 -> 1.32", flush=True)

        # ---- C: structural selection reproduces the near-based umbrella exactly ----
        ustru = json.loads((COURSES / "umbrella-structural/umbrella-structural.json").read_text(encoding="utf-8"))
        out = run_course(args.blender, root, "umbrella-structural", ustru)
        meshes, snaps, wire, stacks = load(out)
        world_s = world_vertices(snaps[-1], wire)
        u = json.loads((COURSES / "umbrella/umbrella.json").read_text(encoding="utf-8"))
        out = run_course(args.blender, root, "umbrella", u)
        meshes, snaps, wire, stacks = load(out)
        world_u = world_vertices(snaps[-1], wire)
        assert set(world_s) == set(world_u) == {"伞面", "伞杆", "握把", "伞尖"}, (set(world_s), set(world_u))
        import numpy as np
        def hausdorff(a, b):
            A, B = np.asarray(a, float), np.asarray(b, float)
            worst = 0.0
            for X, Y in ((A, B), (B, A)):
                for i in range(0, len(X), 256):
                    d = np.linalg.norm(X[i:i + 256, None, :] - Y[None, :, :], axis=2).min(1).max()
                    worst = max(worst, float(d))
            return worst
        for n in world_s:
            assert len(world_s[n]) == len(world_u[n]), (n, len(world_s[n]), len(world_u[n]))
            worst = hausdorff(world_s[n], world_u[n])
            assert worst < 1e-4, (n, worst)
        print("C1 umbrella-structural: final evaluated vertices identical to umbrella (4 objects)", flush=True)

        # ---- C2: structural selection survives parameter variants (no near recompute) ----
        def strip_geometry_expects(course):
            v = copy.deepcopy(course)
            for ch in v["chapters"]:
                ch.pop("expect", None)
                for s in ch["steps"]:
                    if s.get("where") or s.get("cmd", "").startswith("CHECKER"):
                        continue
                    s.pop("expect", None)
            return v

        vs = strip_geometry_expects(ustru)
        assert vs["chapters"][0]["steps"][1]["cmd"] == "CRAD 0.8"
        vs["chapters"][0]["steps"][1]["cmd"] = "CRAD 1.2"
        run_course(args.blender, root, "umbrella-structural-scale", vs, check=True)
        print("C2a structural variant r=1.2: boundary 32/32 + open-chains 48 still selected, OK", flush=True)

        vv = strip_geometry_expects(ustru)
        circ = vv["chapters"][0]["steps"][0]
        assert circ["cmd"] == "CIRC"
        circ["vertices"] = 40
        crad = vv["chapters"][0]["steps"][1]
        assert crad["cmd"] == "CRAD 0.8"  # F9 半径预设会重建圆环，变体需同步边数
        crad["vertices"] = 40
        for ci, want in ((0, 40), (1, 40)):
            step = next(s for s in vv["chapters"][ci]["steps"] if s.get("where") in ("boundary-top", "boundary-bottom"))
            step["expect"] = {"edges": want}
        checker = next(s for ch in vv["chapters"] for s in ch["steps"] if s.get("cmd", "").startswith("CHECKER"))
        checker["expect"] = {"verts": 10}
        chains = next(s for s in vv["chapters"][4]["steps"] if s.get("where") == "open-chains")
        chains["expect"] = {"edges": 60}
        run_course(args.blender, root, "umbrella-structural-40", vv, check=True)
        print("C2b structural variant 40 verts: boundary 40/40 + every-4 chains 60, OK", flush=True)

        # ---- 独立原生重放：A/B/C 各取一门，重放产物与导出产物逐对象比对 ----
        for cid in ("fan-radial-array", "fan-shared-edit", "umbrella-structural"):
            source = COURSES / cid / f"{cid}.json"
            script = root / f"{cid}-replay.py"
            subprocess.run([sys.executable, str(ROOT / "engine/native_replay.py"), str(source), "--out", str(script)],
                           check=True, cwd=ROOT, timeout=60)
            out = root / f"{cid}-native"
            res = subprocess.run([args.blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                                  "--python", str(script), "--", "--output", str(out)], cwd=ROOT,
                                 capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            assert res.returncode == 0, res.stdout + res.stderr
            assert not (out / ".incomplete").exists(), cid
            exported = root / cid / "output" / cid
            _, es, ew, est = load(exported)
            _, ns, nw, nst = load(out)
            assert est[-1] == nst[-1], (cid, est[-1], nst[-1])
            world_e, world_n = world_vertices(es[-1], ew), world_vertices(ns[-1], nw)
            assert set(world_e) == set(world_n), cid
            for name in world_e:
                assert len(world_e[name]) == len(world_n[name]), (cid, name)
                assert hausdorff(world_e[name], world_n[name]) < 1e-4, (cid, name)
        print("Native replay parity: fan-radial-array / fan-shared-edit / umbrella-structural, OK", flush=True)


if __name__ == "__main__":
    main()
