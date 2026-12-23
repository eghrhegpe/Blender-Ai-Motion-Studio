"""Export one Python file that replays a lesson in a fresh Blender process."""
import argparse
import hashlib
import json
from pathlib import Path
from pprint import pformat
import re

SOURCES = ("scene.py", "mesh_ops.py", "snapshot_rows.py", "geometry_math.py", "assembly_contract.py", "export.py")
def expected_input_hashes(course: Path):
    """Current full source contract, shared by replay receipt consumers.

    Missing/changed dependencies invalidate a previously exported replay.
    Keep this derived from SOURCES so new engine dependencies cannot silently
    invalidate every consumer's separate hard-coded list.
    """
    engine = Path(__file__).resolve().parent
    hashes = {name: hashlib.sha256((engine/name).read_bytes()).hexdigest() for name in SOURCES}
    hashes[course.name] = hashlib.sha256(course.read_bytes()).hexdigest()
    return hashes


RUNTIME = '''
def main():
    import argparse
    import json
    from pathlib import Path
    import runpy
    import shutil
    import sys
    import tempfile
    import bpy

    cli = argparse.ArgumentParser(description="Replay this lesson using native Blender operations")
    cli.add_argument("--output", required=True, type=Path,
                     help="new directory for model.blend and step evidence")
    if not bpy.app.background or "--" not in sys.argv:
        raise RuntimeError("Use a new background Blender process with -- --output DIRECTORY")
    args = cli.parse_args(sys.argv[sys.argv.index("--") + 1:])
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        cli.error("Output already exists; choose a new directory")
    if not output.parent.is_dir():
        cli.error("The output parent directory must already exist")
    with tempfile.TemporaryDirectory(prefix="blender-replay-") as td:
        root = Path(td)
        for filename, content in ENGINE.items():
            (root / filename).write_text(content, encoding="utf-8")
        course = root / (COURSE + ".json")
        course.write_text(LESSON, encoding="utf-8")
        exporter = root / "export.py"
        prior_argv = sys.argv
        try:
            sys.argv = [str(exporter), "--", str(course)]
            state = runpy.run_path(str(exporter), run_name="__main__")
        finally:
            sys.argv = prior_argv
        source = root / "output" / COURSE
        files = ("model.blend", "mesh.json", "topology.json", "wire.json", "stacks.json")
        if any(not (source / name).is_file() for name in files):
            raise RuntimeError("Native replay did not produce all geometry artifacts")
        output.mkdir()  # exclusive: another replay may have won after the first check
        marker = output / ".incomplete"
        marker.touch(exist_ok=False)
        for name in files:
            shutil.copyfile(source / name, output / name)
        report = dict(schema=1, blender=bpy.app.version_string, steps=len(state["S"]),
                      course=COURSE, inputs_sha256=INPUT_SHA256)
        (output / "replay.json").write_text(json.dumps(report, indent=2) + chr(10), encoding="utf-8")
        marker.unlink()
        print(f"Native replay complete: {report['steps']} steps, Blender {report['blender']}")


if __name__ == "__main__":
    main()
'''


def export_script(course: Path, output: Path):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", course.stem):
        raise ValueError("Use an ASCII course filename with letters, digits or hyphens")
    raw = course.read_bytes()
    text = raw.decode("utf-8-sig")
    json.loads(text)
    base = Path(__file__).resolve().parent
    originals = {name: (base / name).read_bytes() for name in SOURCES}
    code = {name: data.decode("utf-8-sig") for name, data in originals.items()}
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in originals.items()}
    hashes[course.name] = hashlib.sha256(raw).hexdigest()
    header = ['# -*- coding: utf-8 -*-',
              '# Generated Motion Studio native replay. Do not run in an open Blender scene.',
              '# blender --background --factory-startup --python-exit-code 1 --python FILE -- --output NEW_DIR',
              f'COURSE = {course.stem!r}', f'LESSON = {text!r}',
              f'ENGINE = {pformat(code, width=120, sort_dicts=False)}',
              f'INPUT_SHA256 = {pformat(hashes, sort_dicts=False)}']
    with output.open("x", encoding="utf-8", newline="\n") as fp:
        fp.write("\n".join(header) + "\n" + RUNTIME)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("course", type=Path)
    p.add_argument("--out", required=True, type=Path, help="new .py file")
    a = p.parse_args()
    if a.out.suffix.lower() != ".py":
        p.error("--out must end in .py")
    try:
        export_script(a.course, a.out)
    except (OSError, ValueError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
