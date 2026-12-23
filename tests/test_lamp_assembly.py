# test-suite: course
"""Check contact of the actual evaluated lamp parts, not just their bounding boxes."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from test_folding_stand import ROOT, blender_command
from test_native_replay import invoke, ok, generate, assert_complete, assert_match, signature, same
from contract_ledger import evaluated_snap, ray_hits
import geometry_math as gm

SOURCE = ROOT / "courses/lamp/lamp.json"
SUPPORT = "灯罩内支撑"
TOL = 1e-6


def snapshots(output):
    _, states = json.loads((output / "mesh.json").read_text(encoding="utf-8"))
    wire = json.loads((output / "wire.json").read_text(encoding="utf-8"))
    return [evaluated_snap(states[i], wire) for i in (44, -1)]


def surfaces(scene):
    return {name: gm.TriangleBVH(v[f].tolist()) for name, (v, f) in scene.items()}


def assembly(scene):
    assert SUPPORT in scene, "missing internal shade support"
    tree = surfaces(scene)
    for a, b in (("底座", "立柱"), ("立柱", "扩散片"),
                 ("扩散片", SUPPORT), (SUPPORT, "灯罩")):
        assert tree[a].any_within(tree[b], TOL), f"{a} / {b} separated"
    support, _ = scene[SUPPORT]
    shade, faces = scene["灯罩"]
    # At every cap perimeter vertex, the support may enter the inner roof,
    # but must remain under the outside surface. The diffuser support seat
    # is checked by actual triangle distance above.
    top = support[:, 2].max()
    cap = support[np.isclose(support[:, 2], top, rtol=0, atol=1e-7)]
    assert len(cap) >= 16
    for x, y, z in cap:
        hits = ray_hits(shade, faces, (x, y, 1.5), (0, 0, 1))
        assert len(hits) == 2, (x, y, hits)
        inner, outer = [1.5+h for h in hits]
        assert inner - TOL <= z and z <= outer - .001, f"support breaches roof: {z} not within {inner, outer}"
    return top


def export_check(blender, folder, lesson):
    folder.mkdir()
    path = folder / SOURCE.name
    path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
    ok(invoke(blender, ROOT/"engine/export.py", path, cwd=folder))
    result = subprocess.run([sys.executable, str(ROOT/"engine/check.py"), str(path)],
                            cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    return path, folder/"output/lamp"


def native_assembly(exported, native):
    """Strict control geometry/new parts; explicit diagnostic for old shade drift."""
    left, right = signature(exported), signature(native)
    assert_match([left[0]], [right[0]], "lamp control topology")
    assert same(left[2], right[2]), "modifier stack drift"
    assert len(left[1]) == len(right[1])
    worst = 0.
    for step, (a, b) in enumerate(zip(left[1], right[1])):
        assert len(a) == len(b)
        for x, y in zip(a, b):
            if x[0] != "灯罩" or step < 34:
                assert same(x, y), (step, x[0])
                continue
            # The historical V3 shade (even export vs another export) has
            # sub-micrometre process-dependent SUBSURF coordinates from
            # step 34. Do not relax test_native_replay's shared threshold:
            # this course test checks its discrete shape and measured vertex
            # displacement separately, while new support remains strict.
            assert same(x[:4], y[:4]) and x[4]["discrete"] == y[4]["discrete"], step
            va, vb = (np.asarray(list(t[4]["continuous"][0].elements())) for t in (x,y))
            for u, v in ((va, vb), (vb, va)):
                for i in range(0, len(u), 128):
                    d = ((u[i:i+128, None] - v[None, :])**2).sum(2)
                    worst = max(worst, float(np.sqrt(d.min(1).max())))
    assert worst <= 2e-6, f"existing shade replay displacement {worst} m"
    assembly(snapshots(native)[-1])
    print(f"Native: exact control/new parts, old shade bidirectional nearest-vertex max {worst:.9g} m", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender", default=blender_command())
    args = ap.parse_args()
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="lamp-assembly-") as td:
        root = Path(td)
        path, output = export_check(args.blender, root/"control", source)
        old, final = snapshots(output)
        # The exact historical 44th step is still present in the lesson.
        assert set(old) == {"底座", "立柱", "灯罩", "扩散片"}
        historical = surfaces(old)
        assert not any(historical["灯罩"].any_within(historical[n], .17)
                       for n in ("底座", "立柱", "扩散片"))
        top = assembly(final)
        print(f"Historical shade separated by >170 mm; new assembly seated, top z={top:.6f}", flush=True)
        for name, data in old.items():
            for before, after in zip(data, final[name]):
                np.testing.assert_array_equal(before, after)
        for label, half, center, reason in (
            ("short", .015, 1.495, "separated"),
            ("pierced", .345, 1.825, "breaches roof"),
        ):
            lesson = copy.deepcopy(source)
            chapter = lesson["chapters"][-1]
            chapter["steps"][2]["cmd"] = f"S Z {half}"
            chapter["steps"][3]["cmd"] = f"G Z {center}"
            # Give the wrong connector a self-consistent isolated shape
            # contract. Only the assembly oracle should reject it.
            chapter["expect"][SUPPORT]["size"][2] = half*2
            chapter["expect"][SUPPORT]["center"][2] = center
            # Keep this mutant's check self-consistent on isolated shape only;
            # the independent assembly oracle below must reject the connector.
            # (F1 formal relations separately reject the same bad connector.)
            for ch in lesson["chapters"]:
                ch.pop("relations", None)
            _, mutant = export_check(args.blender, root/label, lesson)
            try:
                assembly(snapshots(mutant)[-1])
            except AssertionError as exc:
                assert reason in str(exc), (label, exc)
                print(f"{label}: isolated geometry OK; rejected by {exc}", flush=True)
            else:
                raise AssertionError(f"{label}: bad assembly passed")
        script, native = root/"replay.py", root/"native"
        generate(path, script)
        ok(invoke(args.blender, script, "--output", native, cwd=root))
        assert_complete(native)
        native_assembly(output, native)


if __name__ == "__main__":
    main()
