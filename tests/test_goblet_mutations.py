# test-suite: blender order=19
"""Mutation tests for the hardened vessel probe/evidence gates.

1. Evidence-level mutations (13 cases): take the real probe of the delivered
   goblet and corrupt one semantic field; the shared contract must reject it.
2. Model-level mutations (6 cases): reconstruct the real model.blend, apply a
   geometric mutation inside Blender, re-probe it, and assert the pipeline
   rejects it (and for the inward foot slope, that the cavity partition did not
   absorb the foot faces).
"""
import copy
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "courses/goblet_cavity"))
from toolchain import blender_command
from vessel_evidence import CONTRACT, check as check_evidence


def run(cmd, timeout=300):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def expect_reject(name, probe, needle):
    try:
        check_evidence(probe)
    except ValueError as exc:
        if needle not in str(exc):
            raise AssertionError(f"{name}: rejected for wrong reason: {exc} (wanted {needle!r})")
        return str(exc)
    raise AssertionError(f"{name}: mutation was accepted")


def evidence_mutations(base):
    def m(fn):
        p = copy.deepcopy(base)
        fn(p)
        return p

    def flip_loop_order(p):
        loops = p["control_loops"]["loops"]
        a = next(q for q in loops if abs(q["z"] - 0.06) < 0.02)
        b = next(q for q in loops if abs(q["z"] - 0.17) < 0.02)
        a["order_index"], b["order_index"] = b["order_index"], a["order_index"]

    cases = [
        ("local_thin_dimple", lambda p: p["wall"]["true_min"].update(distance=0.003), "exact minimum wall"),
        ("thin_radial_wall", lambda p: p["wall"]["radial_distribution"][0].update(thickness=0.005), "radial wall"),
        ("foot_face_in_cavity", lambda p: p["wall"]["classification"].update(inner_min_z=0.05), "cavity inner surface lowest z"),
        ("two_boundary_loops", lambda p: (
            p["wall"]["classification"].update(boundary_loops=2,
                boundary_loop_detail=[{"edges": 64, "closed": True}, {"edges": 64, "closed": True}])),
         "boundary loops"),
        ("extra_independent_shell", lambda p: p["evaluated"].update(connected_components=2), "connected components"),
        ("broken_semantic_arc", lambda p: p["control_loops"]["loops"][1].update(closed_cycle=False, edges=20, vertices=32),
         "not a closed cycle"),
        ("ring_height_crossing", flip_loop_order, "topological path order"),
        ("flipped_local_normals", lambda p: p["evaluated"].update(orientation_consistent=False),
         "orientation is not consistent"),
        ("floor_extends_into_stem", lambda p: (
            p["rays"]["top_center"].update(z=0.75),
            [h.update(z=0.75) for h in p["rays_normalized"].values() if "top" in h or h["z"] < 1.1]),
         "inner floor"),
        ("cavity_crosscheck_mismatch", lambda p: p["cavity"]["crosscheck_grid"].update(relative_diff=0.05),
         "differs from grid integration"),
        ("cavity_not_closed", lambda p: p["cavity"]["post_cap"].update(closed=False),
         "capped cavity mesh is not closed"),
        ("mouth_cap_missing", lambda p: p["cavity"].update(cap_faces_added=0), "mouth cap added"),
        ("inner_surface_two_components", lambda p: p["wall"]["classification"].update(inner_components=2),
         "not single-component"),
    ]
    rejected = []
    for name, fn, needle in cases:
        rejected.append((name, expect_reject(name, m(fn), needle)))
    assert len(cases) == 13
    return rejected


def main():
    blender = blender_command()
    course = json.loads((ROOT / "courses/goblet_cavity/goblet_cavity.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="goblet-mutations-") as td:
        root = Path(td)
        fixed = root / "fixed" / "goblet_cavity.json"
        fixed.parent.mkdir()
        fixed.write_text(json.dumps(course, ensure_ascii=False), encoding="utf-8")
        exp = run([blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                   "--python", ROOT / "engine/export.py", "--", fixed])
        assert exp.returncode == 0, exp.stdout + exp.stderr
        model = fixed.parent / "output" / "goblet_cavity" / "model.blend"
        base_json = fixed.parent / "probe.json"
        pr = run([blender, "-b", model, "--python-exit-code", "1",
                  "--python", ROOT / "courses/goblet_cavity/vessel_probe.py", "--", base_json])
        assert pr.returncode == 0, pr.stdout + pr.stderr
        base = json.loads(base_json.read_text(encoding="utf-8"))
        check_evidence(base)
        print("base", "accepted")

        rejected = evidence_mutations(base)
        print("evidence-mutations", f"{len(rejected)}/{len(rejected)} rejected")
        for name, reason in rejected:
            print("  -", name, "->", reason.split("goblet: ")[-1][:90])

        model_cases = [
            ("extra_shell", "connected components"),
            ("thin_wall", "wall"),
            ("flip_normals", "orientation is not consistent"),
            ("lower_floor", "inner floor"),
            ("crossing_rings", "semantic loop"),
            ("foot_inward", "semantic loop"),
        ]
        ok = 0
        for mode, needle in model_cases:
            out_blend = root / f"mut-{mode}.blend"
            out_json = root / f"mut-{mode}.json"
            mu = run([blender, "-b", model, "--python-exit-code", "1",
                      "--python", ROOT / "courses/goblet_cavity/mutate_model.py", "--", mode, str(out_blend)])
            assert mu.returncode == 0, mu.stdout + mu.stderr
            mp = run([blender, "-b", out_blend, "--python-exit-code", "1",
                      "--python", ROOT / "courses/goblet_cavity/vessel_probe.py", "--", out_json])
            assert mp.returncode == 0, mp.stdout + mp.stderr
            probe = json.loads(out_json.read_text(encoding="utf-8"))
            reason = expect_reject(f"model:{mode}", probe, needle)
            if mode == "foot_inward":
                bc = base["wall"]["classification"]
                mc = probe["wall"]["classification"]
                assert mc["inner_faces"] == bc["inner_faces"], (mc["inner_faces"], bc["inner_faces"])
                assert mc["outer_faces"] == bc["outer_faces"]
                assert mc["inner_min_z"] > 0.9, mc["inner_min_z"]
            ok += 1
            print("  model", mode, "-> rejected:", reason.split("goblet: ")[-1][:90])
        total = len(rejected) + len(model_cases)
        print(f"model-mutations {ok}/{len(model_cases)} rejected")
        print(f"ALL REJECTED {total}/{total} ({100.0 * total / total:.1f}%)")


if __name__ == "__main__":
    main()