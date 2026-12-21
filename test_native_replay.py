"""Native Blender replay: the generated file is the only input in a clean directory."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, find_blender


def invoke(blender, script, *args, cwd):
    return subprocess.run([blender, "-b", "-t", "2", "--factory-startup", "--python-exit-code",
                           "1", "--python", str(script), "--", *map(str, args)],
                          cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace", timeout=120)


def ok(result):
    assert result.returncode == 0, result.stdout


def generate(course, script):
    subprocess.run([sys.executable, str(ROOT / "engine/native_replay.py"),
                    str(course), "--out", str(script)], check=True, timeout=15)


def point(co):
    return tuple(round(float(x), 5) for x in co)


def signature(directory):
    def read(name):
        return json.loads((directory / name).read_text(encoding="utf-8"))

    def topology(record):
        if record is None:
            return None
        verts = list(map(point, record["v"]))
        edges, faces = ([tuple(sorted(verts[i] for i in seq)) for seq in record[key]]
                        for key in ("e", "f"))
        selections = tuple(Counter(seq[i] for i in indexes)
                           for seq, indexes in zip((verts, edges, faces), record["sel"]))
        return record["mode"], Counter(verts), Counter(edges), Counter(faces), selections

    meshes, snapshots = read("mesh.json")
    wire = read("wire.json")
    states = {}
    for key, (coords, edges, triangles) in wire.items():
        verts = list(map(point, coords))
        polys = defaultdict(set)
        for a, b, c, polygon in triangles:
            polys[polygon].update((verts[a], verts[b], verts[c]))
        # Polygon vertex sets deliberately ignore triangulation diagonals and vertex numbering.
        actual_faces = Counter(tuple(sorted(coords)) for coords in polys.values())
        actual_edges = Counter(tuple(sorted(verts[i] for i in seq)) for seq in edges)
        materials = Counter(row[6] for row in meshes[key])
        states[key] = Counter(verts), actual_edges, actual_faces, materials
    mesh_steps = [[(name, point(loc), point(rot), point(scale), states[key])
                   for key, loc, rot, scale, name in frame] for frame in snapshots]
    return [topology(r) for r in read("topology.json")], mesh_steps


def assert_match(left, right, what):
    for a, b in zip(left, right):
        assert len(a) == len(b), what
        for step, (x, y) in enumerate(zip(a, b), 1):
            assert x == y, (what, step)


def reopen(blender, model):
    probe = ("import bpy,json; print('REPLAY_OBJECTS '+json.dumps(sorted("
             "(o.name,len(o.data.vertices),len(o.data.edges),len(o.data.polygons),"
             "[m.type for m in o.modifiers]) for o in bpy.context.scene.objects if o.type=='MESH')))")
    r = subprocess.run([blender, "-b", "-t", "2", str(model), "--python-exit-code", "1",
                        "--python-expr", probe], capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=60)
    ok(r)
    lines = [x for x in r.stdout.splitlines() if x.startswith("REPLAY_OBJECTS ")]
    assert len(lines) == 1, r.stdout
    return json.loads(lines[0].split(" ", 1)[1])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blender", default=find_blender())
    p.add_argument("--other-blender", help="optional second Blender for cross-version parity")
    args = p.parse_args()
    if not args.blender:
        p.error(f"Blender not found: pass --blender or set {BLENDER_ENV}")
    with tempfile.TemporaryDirectory(prefix="native-replay-") as tmp:
        base = Path(tmp)
        for name, steps in (("cup", 21), ("skirt", 41)):
            source = ROOT / "courses" / name / (name + ".json")
            old = base / "reference"
            old.mkdir(exist_ok=True)
            case = old / source.name
            shutil.copyfile(source, case)
            ok(invoke(args.blender, ROOT / "engine/export.py", case, cwd=old))
            clean = base / (name + " 干净目录")
            clean.mkdir()
            script = clean / (name + ".py")
            generate(source, script)
            assert list(clean.iterdir()) == [script]
            output = clean / "回放产物"
            ok(invoke(args.blender, script, "--output", output, cwd=clean))
            assert (output / "model.blend").is_file()
            info = json.loads((output / "replay.json").read_text(encoding="utf-8"))
            assert info["steps"] == steps and info["blender"]
            assert info["inputs_sha256"][source.name] == hashlib.sha256(source.read_bytes()).hexdigest()
            snapshot = signature(output)
            if name == "cup":
                rotation_step = snapshot[1][18][-1]
                assert rotation_step[0] == "杯把" and rotation_step[2] == (1.5708, 0, 0), rotation_step[:4]
            expected = old / "output" / name
            assert_match(snapshot, signature(expected), name + " same-version")
            summary = reopen(args.blender, output / "model.blend")
            assert summary == reopen(args.blender, expected / "model.blend"), name
            if args.other_blender:
                secondary = clean / "第二版回放"
                ok(invoke(args.other_blender, script, "--output", secondary, cwd=clean))
                second = json.loads((secondary / "replay.json").read_text(encoding="utf-8"))
                assert info["inputs_sha256"] == second["inputs_sha256"]
                print(name, "comparison version", second["blender"])
                assert_match(snapshot, signature(secondary), name + " cross-version")
                assert summary == reopen(args.other_blender, secondary / "model.blend"), name
            print(name, info["blender"], "steps", steps, "reopened", summary)
            again = invoke(args.blender, script, "--output", output, cwd=clean)
            assert again.returncode != 0 and "already exists" in again.stdout, again.stdout
        bad = base / "bad.json"
        bad.write_text(json.dumps({"chapters": [{"steps": [{"cmd": "ADD", "title": "box"},
                     {"cmd": "NO_SUCH_OP", "title": "bad"}]}]}), encoding="utf-8")
        script = base / "bad.py"
        generate(bad, script)
        empty = base / "must-not-exist"
        fail = invoke(args.blender, script, "--output", empty, cwd=base)
        assert fail.returncode != 0 and "step 2" in fail.stdout, fail.stdout
        assert not empty.exists()
    print("cup (21), skirt (41): standalone parity, no overwrite, unsupported step rejection")


if __name__ == "__main__":
    main()
