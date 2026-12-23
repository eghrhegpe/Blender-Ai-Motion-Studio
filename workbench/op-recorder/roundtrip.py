"""Two-process round trip: does a recorded native session replay to identical geometry?

    blender -b --factory-startup -noaudio --python roundtrip.py -- --record s.json [--state]
    blender -b --factory-startup -noaudio --python roundtrip.py -- --replay s.json [--state]

`--state` also captures the non-operator edits between calls (modifier values,
object transforms).  Without it the replay diverges exactly where a modifier was
tuned by property assignment.  Exit code 0 = final geometry identical, 3 = mismatch.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy
import recorder


def session():
    """A short but non-trivial native session: primitives, edit ops, modifiers."""
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.subdivide(number_cuts=2)
    bpy.ops.mesh.bevel(offset=0.02, segments=2, affect='EDGES')
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.modifier_add(type='SOLIDIFY')
    ob = bpy.context.object
    # 非操作符编辑：直接给属性赋值（UI 里改修改器面板是同一性质）
    ob.modifiers["Solidify"].thickness = 0.03
    ob.modifiers["Solidify"].offset = -1.0
    bpy.ops.object.modifier_apply(modifier="Solidify")
    bpy.ops.object.modifier_add(type='ARRAY')
    ob.modifiers["Array"].count = 3
    ob.modifiers["Array"].relative_offset_displace[0] = 1.1
    bpy.ops.object.shade_flat()
    bpy.ops.object.mode_set(mode='OBJECT')


TOL = 1e-6  # metres; cross-process replays differ by ~1e-8, so hashes are diagnostics only


def compare(want, got, tol=TOL):
    """Structural equality plus a coordinate tolerance; returns (ok, max_delta_m)."""
    if set(want) != set(got):
        return False, float("inf")
    worst = 0.0
    for name, w in want.items():
        g = got[name]
        mods = lambda m: [[str(a), str(b)] for a, b in m]  # JSON turns tuples into lists
        if (w["verts"], w["faces"], mods(w["mods"])) != (g["verts"], g["faces"], mods(g["mods"])):
            return False, float("inf")
        if "bbox" in w and "bbox" in g:
            worst = max(worst, max(abs(a - b) for a, b in zip(w["bbox"], g["bbox"])))
    return worst <= tol, worst


def do_record(path, with_state):
    log = recorder.install(with_state=with_state)
    session()
    final = recorder.signature()
    payload = {"steps": log, "final": recorder.signature_digest(final),
               "final_sig": final, "with_state": with_state}
    Path(path).write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    print("RECORDED", len(log), "steps", "final", payload["final"])


def do_replay(path, with_state):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    matched = 0
    for i, step in enumerate(payload["steps"]):
        if with_state and step.get("before_state"):
            recorder.apply_param_state(step["before_state"])
        cat, name = step["id"].split(".")  # 5.x idname_py() returns "object.select_all"
        getattr(getattr(bpy.ops, cat), name)(**step["kwargs"])
        if with_state and step.get("after_state"):
            recorder.apply_param_state(step["after_state"])
        ok, delta = compare(step.get("sig_after") or {}, recorder.signature())
        if step.get("sig_after") is None:
            ok = recorder.signature_digest(recorder.signature()) == step["after"]
        matched += ok
        if not ok:
            print("MISMATCH_STEP", i, step["id"], "max_delta_m", delta)
    ok, delta = compare(payload.get("final_sig") or {}, recorder.signature())
    if payload.get("final_sig") is None:
        ok = recorder.signature_digest(recorder.signature()) == payload["final"]
    print("REPLAYED", len(payload["steps"]), "steps", "per_step", f"{matched}/{len(payload['steps'])}",
          "final", "IDENTICAL" if ok else f"DIFFERENT (max_delta_m {delta})", "max_delta_m", delta)
    return 0 if ok else 3


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    cli = argparse.ArgumentParser()
    cli.add_argument("--record", type=Path)
    cli.add_argument("--replay", type=Path)
    cli.add_argument("--state", action="store_true")
    a = cli.parse_args(argv)
    if a.record:
        do_record(a.record, a.state)
        return 0
    if a.replay:
        return do_replay(a.replay, a.state)
    raise SystemExit("need --record or --replay")


if __name__ == "__main__":
    code = main()
    raise SystemExit(code)