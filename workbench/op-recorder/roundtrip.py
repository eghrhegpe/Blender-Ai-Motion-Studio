"""Spike: does a recorded native session replay to identical geometry?

Usage (two fresh Blender processes, both headless):
    blender -b --factory-startup -noaudio --python roundtrip.py -- --record steps.json [--state]
    blender -b --factory-startup -noaudio --python roundtrip.py -- --replay steps.json [--state]

`--state` additionally captures non-operator edits (modifier values, object
transforms) that happen *between* operator calls -- the thing a pure operation
log cannot see.  Exit code 0 = geometry identical, 3 = mismatch.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy
import recorder

SCALARS = (float, int, bool, str)


def param_state():
    """Everything a step can depend on that no operator call records."""
    out = {}
    for ob in bpy.data.objects:
        row = {"loc": [round(v, 6) for v in ob.location],
               "rot": [round(v, 6) for v in ob.rotation_euler],
               "scale": [round(v, 6) for v in ob.scale],
               "mods": []}
        for m in ob.modifiers:
            props = {}
            for p in m.bl_rna.properties:
                if p.identifier in ("rna_type", "name"):
                    continue
                try:
                    v = getattr(m, p.identifier)
                except Exception:
                    continue
                if isinstance(v, SCALARS):
                    props[p.identifier] = v
            row["mods"].append([m.type, m.name, props])
        out[ob.name] = row
    return out


def apply_param_state(state):
    for name, row in state.items():
        ob = bpy.data.objects.get(name)
        if ob is None:
            continue
        ob.location = row["loc"]
        ob.rotation_euler = row["rot"]
        ob.scale = row["scale"]
        for mtype, mname, props in row["mods"]:
            m = ob.modifiers.get(mname)
            if m is None:
                m = ob.modifiers.new(mname, mtype)
            for k, v in props.items():
                try:
                    setattr(m, k, v)
                except Exception:
                    pass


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
    # 非操作符编辑：直接给属性赋值（UI 里改修改器面板也是同样性质）
    ob = bpy.context.object
    ob.modifiers["Solidify"].thickness = 0.03
    ob.modifiers["Solidify"].offset = -1.0
    bpy.ops.object.modifier_apply(modifier="Solidify")
    bpy.ops.object.modifier_add(type='ARRAY')
    ob.modifiers["Array"].count = 3
    ob.modifiers["Array"].relative_offset_displace[0] = 1.1
    bpy.ops.object.shade_flat()
    bpy.ops.object.mode_set(mode='OBJECT')


def do_record(path, with_state):
    log = recorder.install()
    states = []
    orig = recorder._Cat.__getattr__

    def patched(self, name):
        fn = getattr(object.__getattribute__(self, "_real"), name)
        if not callable(fn):
            return fn
        inner_log = object.__getattribute__(self, "_log")

        def call(*args, **kwargs):
            before_state = param_state() if with_state else None
            before = recorder.signature()
            result = fn(*args, **kwargs)
            after = recorder.signature()
            inner_log.append({"id": fn.idname_py(), "kwargs": {k: (list(v) if isinstance(v, tuple) else v)
                                                              for k, v in kwargs.items()},
                              "ret": sorted(result),
                              "before": recorder.signature_digest(before),
                              "after": recorder.signature_digest(after),
                              "before_state": before_state,
                              "after_state": param_state() if with_state else None})
            return result
        return call

    recorder._Cat.__getattr__ = patched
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
            apply_param_state(step["before_state"])
        cat, name = step["id"].split(".")  # 5.x idname_py() returns "object.select_all"
        r = getattr(getattr(bpy.ops, cat), name)(**step["kwargs"])
        if with_state and step.get("after_state"):
            apply_param_state(step["after_state"])
        got = recorder.signature_digest(recorder.signature())
        ok = got == step["after"]
        matched += ok
        if not ok:
            print("MISMATCH_STEP", i, step["id"], "want", step["after"], "got", got)
    final = recorder.signature_digest(recorder.signature())
    same = final == payload["final"]
    print("REPLAYED", len(payload["steps"]), "steps", "per_step", f"{matched}/{len(payload['steps'])}",
          "final", "IDENTICAL" if same else f"DIFFERENT want {payload['final']} got {final}")
    return 0 if same else 3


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
    bpy.ops.wm.quit_blender() if bpy.app.background else None
    raise SystemExit(code)
