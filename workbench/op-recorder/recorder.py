"""Record native Blender operator calls (plus the non-operator edits between them).

Why capture at the call boundary instead of reading history
-----------------------------------------------------------
Blender exposes no usable retroactive history from Python (measured on 5.2.5):
`wm.operators` stays empty for script-invoked calls in background *and* in a real
GUI session, and `wm.operator_properties_last()` reads `{}` after an explicit
call, so a redo-panel value a human typed cannot be recovered afterwards.

Two measurement traps handled here
----------------------------------
* geometry must be read *outside* edit mode -- in 5.x `ob.data.vertices` still
  reports the pre-edit mesh while a BMesh session is open;
* a pure operation log is not enough: `modifiers["Solidify"].thickness = 0.03` is
  a property assignment, not an operator call, so a replay built from ops alone
  loses it (measured: 9/13 steps, final geometry different).

`install(with_state=True)` therefore also snapshots modifier values and object
transforms before/after every call, which makes the replay exact (13/13).
"""
import hashlib
import os
import bpy

CATEGORIES = ("object", "mesh", "wm")
SCALARS = (float, int, bool, str)
_ORIGINAL = {}


def signature():
    """Geometry of every mesh object, measurable only outside edit mode.

    The explicit depsgraph flush matters: a modifier value written just before the
    read is otherwise invisible in `bound_box` (measured: Array offset 1.1 read back
    as the default 1.0, a 0.2 m bbox error).
    """
    bpy.context.view_layer.update()
    out = {}
    for ob in bpy.data.objects:
        if ob.type != 'MESH':
            continue
        row = {"verts": len(ob.data.vertices), "faces": len(ob.data.polygons),
               "mode": ob.mode, "mods": [(m.type, m.name) for m in ob.modifiers]}
        if ob.mode != 'EDIT' and ob.data.vertices:
            bb = [c for corner in ob.bound_box for c in corner]
            row["bbox"] = [min(bb[0::3]), min(bb[1::3]), min(bb[2::3]),
                           max(bb[0::3]), max(bb[1::3]), max(bb[2::3])]
            row["hash"] = _coords_hash(ob)
        out[ob.name] = row
    return out


def _coords_hash(ob):
    h = hashlib.sha256()
    for v in ob.data.vertices:
        h.update(("%.6f,%.6f,%.6f;" % tuple(v.co)).encode())
    return h.hexdigest()[:16]


def signature_digest(sig):
    h = hashlib.sha256()
    for name in sorted(sig):
        row = sig[name]
        h.update(("%s|%s|%s|%s|%s;" % (name, row["verts"], row["faces"],
                                       row.get("hash"), row["mods"])).encode())
    return h.hexdigest()[:16]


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
                elif getattr(p, "array_length", 0) and p.type in ("FLOAT", "INT"):
                    # vector-valued props (offsets, radii, colors) are not scalars;
                    # skipping them silently loses e.g. an Array offset (0.2 m error)
                    props[p.identifier] = [float(x) if p.type == "FLOAT" else int(x) for x in v]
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
            m = ob.modifiers.get(mname) or ob.modifiers.new(mname, mtype)
            for k, v in props.items():
                try:
                    setattr(m, k, v)
                except Exception:
                    pass


def state_deltas(before, after):
    """Modifier/transform values changed without any operator call."""
    deltas = []
    for name, row in after.items():
        old = before.get(name)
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
                        deltas.append({"object": name, "modifier": mname, "type": mtype,
                                       "prop": k, "from": was, "to": v})
                elif was != v:
                    deltas.append({"object": name, "modifier": mname, "type": mtype,
                                   "prop": k, "from": was, "to": v})
        for key in ("loc", "rot", "scale"):
            if row[key] != old[key]:
                deltas.append({"object": name, "modifier": None, "type": "OBJECT",
                               "prop": key, "from": old[key], "to": row[key]})
    return deltas


class _Cat:
    """Proxy for one `bpy.ops` category: records each call, delegates unchanged."""

    def __init__(self, real, log, with_state, audit):
        self.__dict__["_audit"] = audit
        self.__dict__["_real"] = real
        self.__dict__["_log"] = log
        self.__dict__["_with_state"] = with_state

    def __getattr__(self, name):
        fn = getattr(self.__dict__["_real"], name)
        if not callable(fn):
            return fn
        log, with_state = self.__dict__["_log"], self.__dict__["_with_state"]

        def call(*args, **kwargs):
            before_state = param_state() if with_state else None
            before = signature()
            audit = self.__dict__["_audit"]
            if audit:
                initial = audit.snapshot(fn.idname_py())
            result = fn(*args, **kwargs)
            after = signature()
            log.append({
                "id": fn.idname_py(), "args": list(args),
                "kwargs": {k: (list(v) if isinstance(v, tuple) else v) for k, v in kwargs.items()},
                "ret": sorted(result),
                "before": signature_digest(before), "after": signature_digest(after),
                "deltas": state_deltas(before_state, param_state()) if with_state else [],
                "before_state": before_state,
                "after_state": param_state() if with_state else None,
            })
            if audit and initial:
                log[-1]["geometry"] = audit.compare(initial, audit.snapshot(fn.idname_py()))
            if os.environ.get("OP_REC_SIGS"):
                log[-1]["sig_after"] = after
            return result

        return call

    def __setattr__(self, k, v):
        setattr(self.__dict__["_real"], k, v)


def install(with_state=False, log=None, *, audit=None):
    """Route `bpy.ops.<category>` through the recorder; returns the growing step list."""
    log = [] if log is None else log
    for cat in CATEGORIES:
        if cat not in _ORIGINAL:
            _ORIGINAL[cat] = getattr(bpy.ops, cat)
        setattr(bpy.ops, cat, _Cat(_ORIGINAL[cat], log, with_state, audit))
    return log


def uninstall():
    for cat, real in list(_ORIGINAL.items()):
        setattr(bpy.ops, cat, real)
    _ORIGINAL.clear()