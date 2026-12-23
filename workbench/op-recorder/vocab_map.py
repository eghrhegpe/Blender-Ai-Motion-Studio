"""Map a recorded native trace back onto the engine's 68-token command vocabulary.

Pure Python on purpose (no `bpy`): it reads the trace JSON that `recorder.py`
writes, so the coverage number can be recomputed and asserted in a normal test
run without launching Blender.

Two coverages are reported, because they answer different questions:

* `step_coverage`   -- of the operator calls a human made, how many have a cmd;
* `silent_coverage` -- of the property edits a human made *between* calls
                       (modifier sliders, transforms), how many could be folded
                       into a cmd argument at all.

A trace can look well covered on the first number while half of what the human
actually decided lives in the second.
"""
import json
from pathlib import Path

MODIFIER_CMD = {"SUBSURF": "SUB", "SOLIDIFY": "SOLID", "BEVEL": "BEVMOD",
                "MIRROR": "MIRROR", "ARRAY": "ARRAY"}

EXACT = {
    "mesh.primitive_cube_add": "ADD",
    "mesh.primitive_plane_add": "PLANE",
    "mesh.primitive_circle_add": "CIRC",
    "mesh.primitive_cylinder_add": "CYL",
    "mesh.primitive_torus_add": "TOR",
    "mesh.subdivide": "SUBDIVIDE",
    "mesh.bevel": "BEVEL",
    "mesh.inset": "I",
    "mesh.extrude_region_move": "E",
    "mesh.loopcut_slide": "LOOP",
    "mesh.duplicate": "DUPE",
    "mesh.delete": "D",
    "mesh.bridge_edge_loops": "BRIDGE",
    "mesh.edge_face_add": "FILL",
    "mesh.spin": "SPIN",
    "mesh.separate": "SEP",
    "transform.translate": "G",
    "transform.resize": "S",
    "transform.rotate": "R",
    "object.duplicate": "DUPE",
    "object.transform_apply": "APPLY",
    "object.modifier_apply": "MODAPPLY",
    "object.shade_smooth": "SMOOTH",
}


def cmd_for(step):
    """Return (cmd, note) for one recorded operator call; cmd None = not expressible."""
    sid, kw = step["id"], step.get("kwargs", {})
    if sid in ("object.select_all", "mesh.select_all"):
        act = kw.get("action", "TOGGLE")
        return {"SELECT": ("ALL", ""), "DESELECT": ("DESEL", ""), "INVERT": ("ALL", "invert has no cmd"),
                "TOGGLE": ("ALL", "toggle folded to ALL")}.get(act, (None, f"action={act}"))
    if sid == "object.mode_set":
        mode = kw.get("mode", "OBJECT")
        return {"EDIT": ("TAB", ""), "OBJECT": ("EXIT", "")}.get(mode, (None, f"mode={mode}"))
    if sid == "object.modifier_add":
        t = kw.get("type")
        return (MODIFIER_CMD[t], "") if t in MODIFIER_CMD else (None, f"modifier type {t}")
    if sid in EXACT:
        return EXACT[sid], ""
    if sid.startswith("wm."):
        return None, "window/manager op (not a modelling step)"
    if sid.startswith("view3d."):
        return None, "viewport op (not a modelling step)"
    return None, "no cmd in vocabulary"


def _diff_state(before, after):
    """Changes a human made between two calls (modifier sliders, transforms)."""
    out = []
    for name, row in (after or {}).items():
        old = (before or {}).get(name)
        if old is None:
            continue
        oldmods = {m[1]: m[2] for m in old["mods"]}
        for mtype, mname, props in row["mods"]:
            if mname not in oldmods:
                continue
            for k, v in props.items():
                was = oldmods[mname].get(k)
                if isinstance(v, float) and isinstance(was, float):
                    if abs(v - was) > 1e-9:
                        out.append({"object": name, "modifier": mname, "type": mtype,
                                    "prop": k, "from": was, "to": v})
                elif was != v:
                    out.append({"object": name, "modifier": mname, "type": mtype,
                                "prop": k, "from": was, "to": v})
        for key in ("loc", "rot", "scale"):
            if row[key] != old[key]:
                out.append({"object": name, "modifier": None, "type": "OBJECT",
                            "prop": key, "from": old[key], "to": row[key]})
    return out


def between_call_edits(steps):
    """Silent edits, measured across call boundaries rather than inside a call."""
    out = []
    for a, b in zip(steps, steps[1:]):
        out.extend(_diff_state(a.get("after_state"), b.get("before_state")))
    return out


def report(payload):
    steps = payload["steps"]
    rows, mapped = [], 0
    for i, step in enumerate(steps):
        cmd, note = cmd_for(step)
        mapped += bool(cmd)
        rows.append({"i": i, "id": step["id"], "cmd": cmd, "note": note,
                     "kwargs": step.get("kwargs", {})})
    silent = between_call_edits(steps)
    foldable = [d for d in silent if d["modifier"] and d["type"] in MODIFIER_CMD]
    free = [d for d in silent if d not in foldable]
    return {
        "steps": len(steps),
        "mapped": mapped,
        "step_coverage": round(mapped / len(steps), 4) if steps else 0.0,
        "silent_edits": len(silent),
        "silent_foldable": len(foldable),
        "silent_unfoldable": len(free),
        "silent_coverage": round(len(foldable) / len(silent), 4) if silent else None,
        "unmapped": [r for r in rows if not r["cmd"]],
        "unfoldable": free,
        "rows": rows,
    }


def summarize(path):
    rep = report(json.loads(Path(path).read_text(encoding="utf-8")))
    return {k: v for k, v in rep.items() if k not in ("rows",)}


if __name__ == "__main__":
    import sys
    rep = report(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    for r in rep["rows"]:
        print(f'{r["i"]:>2} {r["id"]:<34} {r["cmd"] or "—":<10} {r["note"]}')
    print("STEP_COVERAGE", f'{rep["mapped"]}/{rep["steps"]}', rep["step_coverage"])
    print("SILENT_EDITS", rep["silent_edits"], "foldable", rep["silent_foldable"],
          "unfoldable", rep["silent_unfoldable"], "coverage", rep["silent_coverage"])
    for d in rep["unfoldable"]:
        print("UNFOLDABLE", d["object"], d["type"], d["prop"], d["from"], "->", d["to"])