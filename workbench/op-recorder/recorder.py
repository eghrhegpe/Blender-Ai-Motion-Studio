"""Spike: record native Blender operator calls as a replayable step list.

Why this exists
---------------
Blender exposes no retroactive operation history from Python:
`wm.operators` stays empty for script-invoked calls (background *and* a real
GUI session), and `wm.operator_properties_last()` stays empty too, so a call
that omits a parameter cannot be read back afterwards.  Capture therefore has
to happen at the call boundary: wrap `bpy.ops`, record the arguments and the
geometry that resulted.

Two measurement traps this module already handles:

* geometry must be read *outside* edit mode -- in 5.x `ob.data.vertices` still
  reports the pre-edit mesh while a BMesh session is open;
* a signature has to include the selection-free geometry (counts + bbox + a
  hash of rounded coordinates), otherwise a changed bevel width passes.

No engine, DSL or gate is touched by this spike.
"""
import hashlib
import bpy

CATEGORIES = ("object", "mesh", "wm")


def _coords_hash(ob):
    h = hashlib.sha256()
    for v in ob.data.vertices:
        h.update(("%.6f,%.6f,%.6f;" % tuple(v.co)).encode())
    return h.hexdigest()[:16]


def signature():
    """Geometry of every mesh object, measurable only outside edit mode."""
    out = {}
    for ob in bpy.data.objects:
        if ob.type != 'MESH':
            continue
        row = {"verts": len(ob.data.vertices), "faces": len(ob.data.polygons),
               "mode": ob.mode, "mods": [(m.type, m.name) for m in ob.modifiers]}
        if ob.mode != 'EDIT':
            bb = [round(c, 6) for corner in ob.bound_box for c in corner]
            row["bbox"] = [min(bb[0::3]), min(bb[1::3]), min(bb[2::3]),
                           max(bb[0::3]), max(bb[1::3]), max(bb[2::3])]
            row["hash"] = _coords_hash(ob)
        out[ob.name] = row
    return out


def signature_digest(sig):
    h = hashlib.sha256()
    for name in sorted(sig):
        row = sig[name]
        h.update(("%s|%s|%s|%s|%s;" % (name, row["verts"], row["faces"],
                                       row.get("hash"), row["mods"])).encode())
    return h.hexdigest()[:16]


class _Cat:
    def __init__(self, real, log, label):
        object.__setattr__(self, "_real", real)
        object.__setattr__(self, "_log", log)
        object.__setattr__(self, "_label", label)

    def __getattr__(self, name):
        fn = getattr(self._real, name)
        if not callable(fn):
            return fn
        log = self._log

        def call(*args, **kwargs):
            before = signature()
            result = fn(*args, **kwargs)
            after = signature()
            log.append({"id": fn.idname_py(), "args": list(args),
                        "kwargs": {k: (list(v) if isinstance(v, tuple) else v) for k, v in kwargs.items()},
                        "ret": sorted(result),
                        "before": signature_digest(before), "after": signature_digest(after),
                        "changed": sorted(n for n in after if n not in before or after[n] != before[n])})
            return result

        return call

    def __setattr__(self, k, v):
        setattr(self._real, k, v)


def install(log=None):
    """Route bpy.ops.<category> through the recorder; returns the step list."""
    log = [] if log is None else log
    for cat in CATEGORIES:
        setattr(bpy.ops, cat, _Cat(getattr(bpy.ops, cat), log, cat))
    return log


def uninstall():
    for cat in CATEGORIES:
        cur = getattr(bpy.ops, cat)
        if isinstance(cur, _Cat):
            setattr(bpy.ops, cat, object.__getattribute__(cur, "_real"))
