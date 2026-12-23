# test-suite: blender order=27
"""Step-level `vertices` for CIRC / CRAD rings (was: exporter hard-coded 32).

Cases:
  * CIRC vertices:16          -> ring has 16 verts; a following bare CRAD inherits 16
  * CIRC vertices:24 + CRAD vertices:12 -> explicit CRAD vertices overrides
  * bare CIRC                 -> default 32
Runs the real Blender exporter + geometry checker and inspects topology.json / mesh.json.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, blender_command


def run(cmd):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300)


def step(cmd, **kw):
    return dict(cmd=cmd, title=cmd, **kw)


def tube(name, gx, circle_kw, crad_kw):
    steps = [step("CIRC", object=name, **circle_kw), step("CRAD 0.1", **crad_kw)]
    if gx:
        steps.append(step("G X %s" % gx))
    return steps + [step("TAB"), step("ALL"), step("E Z 0.05"), step("EXIT")]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--blender", default=blender_command(),
                     help=f"defaults to {BLENDER_ENV} or the standard install")
    args = cli.parse_args()
    with TemporaryDirectory(prefix="circle-vertices-") as tmp:
        tmp = Path(tmp)
        data = dict(title="圆环顶点数", chapters=[
            dict(title="16 顶点且 CRAD 继承", steps=tube("Ring16A", None, {"vertices": 16}, {})),
            dict(title="24 顶点且 CRAD 覆盖为 12", steps=tube("Ring24", 0.5, {"vertices": 24}, {"vertices": 12})),
            dict(title="默认 32", steps=[step("CIRC", object="RingDef"), step("G X 1.0"), step("S 0.5"), step("APPLY"), step("R Z 20"), step("TAB"),
                                      step("ALL"), step("E Z 0.05"), step("EXIT")]),
        ])
        path = tmp / "circle_vertices" / "circle_vertices.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        exp = run([args.blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                   "--python", ROOT / "engine/export.py", "--", path])
        assert exp.returncode == 0, exp.stdout + exp.stderr
        chk = run([sys.executable, ROOT / "engine/check.py", path])
        assert chk.returncode == 0 and "geometry OK" in chk.stdout, chk.stdout + chk.stderr

        out = path.parent / "output" / "circle_vertices"
        topo = json.loads((out / "topology.json").read_text(encoding="utf-8"))
        # chapter 1: 0 CIRC, 1 CRAD (6 steps) ; chapter 2: 6 CIRC, 7 CRAD (7 steps) ; chapter 3: 13 CIRC
        expected = {0: 16, 1: 16, 6: 24, 7: 12, 8: 12, 13: 32, 14: 32, 15: 32, 16: 32, 17: 32}
        for idx, count in expected.items():
            rec = topo[idx]
            assert rec and rec.get("mode") == "WIRE", (idx, rec and rec.get("mode"))
            assert len(rec["v"]) == count, f"step {idx + 1}: expected {count} ring verts, got {len(rec['v'])}"
            assert len(rec["e"]) == count, f"step {idx + 1}: expected {count} ring edges, got {len(rec['e'])}"

        meshes, snaps = json.loads((out / "mesh.json").read_text(encoding="utf-8"))
        last = [s for s in snaps if s][-1]
        tris = {entry[4]: len(meshes[entry[0]]) // 3 for entry in last}
        assert tris == {"Ring16A": 32, "Ring24": 24, "RingDef": 64}, tris
        print("circle vertices OK: CIRC vertices 16/24/default 32, bare CRAD inherits CIRC count, "
              "CRAD vertices overrides")


if __name__ == "__main__":
    main()