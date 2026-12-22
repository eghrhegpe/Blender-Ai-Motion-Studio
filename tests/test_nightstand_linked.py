# test-suite: manual
"""Original course and native linked-copy experiment; no new lesson command."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from test_native_replay import ROOT, assert_complete, assert_match, generate, invoke, ok, signature
from toolchain import blender_command

SOURCE = ROOT / "courses/nightstand/nightstand.json"
PROBE = ROOT / "courses/nightstand/variants/compare_linked.py"


def check_saved(blender, path, linked):
    # Reopen in a new process. Shared data-block identity is not a geometry-only
    # property and must never be inferred from vertex count or raw pointer values
    # obtained in another process.
    code = f"""
import bpy
a,b=[bpy.context.scene.objects[n] for n in ('下层抽屉','上层抽屉')]
assert (a.data == b.data) == {linked!r}
assert abs(a.location.y-b.location.y-.17)<1e-6
assert len([o for o in bpy.context.scene.objects if o.type=='MESH'])==4
"""
    run = subprocess.run([blender, "-b", "-t", "2", str(path), "--python-exit-code", "1",
                          "--python-expr", code], capture_output=True, text=True, timeout=60)
    ok(run)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender", default=blender_command())
    ap.add_argument("--evidence", type=Path, help="optional new directory of native .blend evidence")
    args = ap.parse_args()
    if args.evidence:
        args.evidence.mkdir(parents=True, exist_ok=False)
    original_hash = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    with TemporaryDirectory(prefix="nightstand-linked-") as tmp:
        base = Path(tmp)
        course = base / SOURCE.name
        shutil.copyfile(SOURCE, course)
        ok(invoke(args.blender, ROOT / "engine/export.py", course, cwd=base))
        original = base / "output/nightstand"
        subprocess.run([sys.executable, str(ROOT / "engine/check.py"), str(course)],
                       cwd=ROOT, check=True, timeout=120)
        script, native = base / "replay.py", base / "native"
        generate(course, script)
        ok(invoke(args.blender, script, "--output", native, cwd=base))
        assert_complete(native)
        assert_match(signature(original), signature(native), "stock nightstand")
        print("Stock source and portable replay: full step geometry/topology equal", flush=True)
        for scenario, model in (("duplicate", original), ("linked", native)):
            folder = (args.evidence or base / "evidence") / scenario
            result = base / f"{scenario}.json"
            blob = model / "model.blend"
            original_blend_hash = hashlib.sha256(blob.read_bytes()).hexdigest()
            run = subprocess.run([args.blender, "-b", "-t", "2", str(blob), "--python-exit-code", "1",
                                  "--python", str(PROBE), "--", scenario, str(result),
                                  "--evidence", str(folder)],
                                 capture_output=True, text=True, encoding="utf-8", timeout=120)
            ok(run)
            record = json.loads(result.read_text(encoding="utf-8"))
            assert record["mesh_data_blocks"] == (1 if scenario == "linked" else 2)
            assert record["after_width_m"] == [.342, .342 if scenario == "linked" else .36]
            assert record["single_user_isolation"] == (scenario == "linked")
            assert record["fixed_parts_unchanged"]
            check_saved(args.blender, folder / "open.blend", scenario == "linked")
            assert hashlib.sha256(blob.read_bytes()).hexdigest() == original_blend_hash
            if args.evidence:
                shutil.copyfile(result, args.evidence / result.name)
            print(record, flush=True)
        # Same width and name are not sufficient to justify sharing.
        # Mutate only the upper drawer's depth in a disposable .blend.
        fault = base / "unlike.blend"
        code = f"""
import bpy
upper=bpy.context.scene.objects['上层抽屉']
upper.data.vertices[0].co.y += .005
upper.data.update()
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath={str(fault)!r}, copy=True)
"""
        ok(subprocess.run([args.blender, "-b", "-t", "2", str(original / "model.blend"),
                           "--python-exit-code", "1", "--python-expr", code],
                          capture_output=True, text=True, timeout=60))
        rejected = subprocess.run([args.blender, "-b", "-t", "2", str(fault),
                                   "--python-exit-code", "1", "--python", str(PROBE),
                                   "--", "linked", str(base / "unexpected.json")],
                                  capture_output=True, text=True, timeout=60)
        assert rejected.returncode and "cannot link unlike stock drawers" in rejected.stderr
        assert not (base / "unexpected.json").exists()
        print("Negative control: same-width unlike drawers rejected", flush=True)
        assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == original_hash


if __name__ == "__main__":
    main()
