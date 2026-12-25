"""PGF is the proportional falloff move along vertex normals - the engine twin of
Shrink/Fatten (Alt+S) with O enabled, so a course can actually show the keystrokes.

These tests pin what breaks silently: the command missing from the catalog, or one
of the per-op tables forgetting it (a missing entry there renders the step as a
still frame, or drops the origins film needs to interpolate). Behaviour is verified
separately by workbench/arachne-course/verify_pgf_engine.py, which runs the real
engine entry inside Blender; this file needs no bpy.

Run: python3 tests/test_pgf_command.py
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import command_catalog  # noqa: E402


def source(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def test_catalog_entry():
    row = next(r for r in command_catalog.CATALOG if r["name"] == "PGF")
    assert row["syntax"] == "PGF <米> <半径米>"
    assert "Shrink/Fatten" in row["note"]
    assert row["group"] == "变换"


def test_scene_compiles_real_keystrokes():
    scene = source("engine", "scene.py")
    block = scene.split("elif op=='PGF':")[1].split("elif op==")[0]
    assert "'O'" in block and "'Alt+S'" in block and "'Enter'" in block
    assert "args[0]" in block and "args[1]" in block
    assert "float(args[1])<=0" in block and "not float(args[0])" in block
    assert "外推" in block and "内收" in block


def test_duration_and_edit_mode_registered():
    scene = source("engine", "scene.py")
    assert '"PGF":3.4' in scene
    assert "'PG','PGF'" in scene.split("edit_ops=")[1].split("\n")[0]


def test_listed_in_every_per_op_table():
    film = source("engine", "film.py")
    assert "'PG','PGF'" in film  # interpolation list
    assert "PGF" not in film.split("NO_MORPH_OPS=")[1].split("\n")[0]  # not a still-frame op
    assert "'PGF'" in source("engine", "lesson_ir.py")
    assert "'PGF'" in source("engine", "check.py")
    assert "'PGF'" in source("engine", "export.py")
    assert "'PGF':" in source("engine", "overlay.py")
    # origins must be recorded for PGF, otherwise film has nothing to interpolate from
    mesh_ops = source("engine", "mesh_ops.py")
    assert "'SOFT','TS','PG','PGF'" in mesh_ops
    assert "'TS','PG','PGF'" in mesh_ops


def test_implementation_uses_vertex_normals():
    """PGF displaces along the vertex normal, not a radial vector from a pivot:
    a normal has a native keystroke (Alt+S), a custom radial push does not."""
    block = source("engine", "mesh_ops.py").split("if op=='PGF':")[1].split("if op=='PS':")[0]
    assert "v.normal" in block and "normal_update" in block
    assert "co[k]" not in block  # no fixed axis anywhere
    assert "1-3*x*x+2*x*x*x" in block  # same falloff as PG


def test_open_chains_accepts_two_ended_tubes():
    """The skirt is open at both ends, so every vertical chain has two boundary
    endpoints. The selector used to raise 'needs one boundary endpoint' on it."""
    block = source("engine", "mesh_ops.py").split("def rim_angle(chain):")[1].split("chains.sort")[0]
    assert "len(ends)!=1" not in block
    assert "not ends" in block
    assert "atan2" in block  # averages the two end angles


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok", name)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL", name, exc)
    sys.exit(1 if fails else 0)