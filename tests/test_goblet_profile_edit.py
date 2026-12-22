# test-suite: manual
"""Real Blender experiments: actual cage, native Screw and local edits.

Not a replacement lesson/release gate. Uses a new isolated evidence directory
and never writes into the checked-in course or its generated outputs.
"""
import argparse
import subprocess
import sys
from pathlib import Path
from tempfile import mkdtemp

ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT / "courses/goblet/goblet.json"
VARIANTS = COURSE.parent / "variants"
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import blender_command


def run(blender, script, directory, *args, model=None):
    cmd = [blender, "-b", "-t", "2", "--factory-startup"]
    if model is not None:
        cmd.append(str(model))
    cmd += ["--python-exit-code", "1", "-P", str(script), "--", *map(str, args)]
    result = subprocess.run(cmd, cwd=directory, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=240)
    (directory / f"{script.stem}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{script.name} failed: {result.returncode}\n{result.stdout[-3000:]}\n{result.stderr[-3000:]}")
    print(script.name, "OK", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default=blender_command())
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    root = args.evidence.resolve() if args.evidence else Path(mkdtemp(prefix="goblet-profile-"))
    if args.evidence:
        root.mkdir(parents=True, exist_ok=False)
    original = COURSE.read_bytes()
    copy = root / "goblet.json"
    copy.write_bytes(original)
    run(args.blender, ROOT / "engine/export.py", root, copy)
    stock = root / "output/goblet/model.blend"
    assert stock.is_file()
    run(args.blender, VARIANTS / "native_screw.py", root, root / "screw", model=stock)
    run(args.blender, VARIANTS / "solidify_normal_compat.py", root,
        root / "normal-compat.json", model=stock)
    run(args.blender, VARIANTS / "native_screw_edit.py", root, root / "stem-wall")
    run(args.blender, VARIANTS / "edit_belly.py", root, root / "belly", model=stock)
    assert COURSE.read_bytes() == original
    print("GOBLET PROFILE EDIT OK:", root)


if __name__ == "__main__":
    main()
