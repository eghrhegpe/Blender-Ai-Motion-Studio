"""Native Blender replay: the generated file is the only input in a clean directory."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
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


# Blender 的 bmesh.ops.subdivide_edges(use_grid_fill=True) 在不同进程里会产生 1 ULP
# （约 1e-8）的 float32 坐标抖动。旧实现先把坐标 round(..., 5) 再按 Counter 精确比较，
# 落在十进制舍入边界上的顶点会在两次运行间翻到相邻刻度（如 skirt 的 y=-0.068755）。
# 这里保留原始坐标并做 5e-6 m 容差的多重集匹配：既吸收 ULP 噪声，又比原来的 1e-5
# 刻度更细，真实几何漂移仍会失败。
TOLERANCE = 5e-6


def point(co):
    return tuple(float(x) for x in co)


def same(left, right):
    """Structural equality where point coordinates may differ within TOLERANCE."""
    if left == right:
        return True
    if (isinstance(left, (int, float)) and not isinstance(left, bool)
            and isinstance(right, (int, float)) and not isinstance(right, bool)):
        return abs(left - right) <= TOLERANCE
    if isinstance(left, Counter) and isinstance(right, Counter):
        return _match_counter(left, right)
    if isinstance(left, (tuple, list)) and isinstance(right, (tuple, list)):
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    return False


def _kind(key):
    if isinstance(key, tuple) and key:
        if isinstance(key[0], tuple):
            return "facet"
        if isinstance(key[0], (int, float)):
            return "point"
    return "scalar"


def _close(a, b):
    return all(abs(x - y) <= TOLERANCE for x, y in zip(a, b))


def _facet_close(a, b):
    if len(a) != len(b):
        return False
    if all(_close(p, q) for p, q in zip(a, b)):
        return True
    # Coordinate sort order can flip across an ULP tie. Match occurrences
    # one-to-one without enumerating permutations of a polygon's vertices.
    return _match_counter(Counter(a), Counter(b))


def _anchor(key, kind):
    if kind == "point":
        return key
    n = len(key)
    return tuple(sum(p[k] for p in key) / n for k in range(3))


def _bucket(coords):
    # 2x tolerance keeps neighbour search safe from float rounding at exact cell edges.
    cell = 2 * TOLERANCE
    return tuple(math.floor(c / cell) for c in coords)


def _neighbor_cells(cell):
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                yield cell[0] + dx, cell[1] + dy, cell[2] + dz


def _augment(start, candidates, match_left, match_right):
    """Iterative Kuhn augmenting path from one leftover left node."""
    parent_right = {}
    seen_left = {start}
    queue = [start]
    head = 0
    found = -1
    while head < len(queue) and found < 0:
        i = queue[head]
        head += 1
        for j in candidates[i]:
            if j in parent_right:
                continue
            parent_right[j] = i
            if match_right[j] < 0:
                found = j
                break
            nxt = match_right[j]
            if nxt not in seen_left:
                seen_left.add(nxt)
                queue.append(nxt)
    if found < 0:
        return False
    j = found
    while j >= 0:
        i = parent_right[j]
        previous = match_left[i]
        match_left[i] = j
        match_right[j] = i
        j = previous
    return True


def _match_multiset(left_keys, right_keys, kind):
    close = _close if kind == "point" else _facet_close
    index = defaultdict(list)
    for j, key in enumerate(right_keys):
        index[_bucket(_anchor(key, kind))].append(j)
    candidates = []
    for key in left_keys:
        cell = _bucket(_anchor(key, kind))
        found = [j for neighbor in _neighbor_cells(cell)
                 for j in index.get(neighbor, ()) if close(key, right_keys[j])]
        if not found:
            return False
        candidates.append(found)
    match_left = [-1] * len(left_keys)
    match_right = [-1] * len(right_keys)
    for i in range(len(left_keys)):
        if not _augment(i, candidates, match_left, match_right):
            return False
    return True


def _match_counter(left, right):
    if left == right:
        return True
    if sum(left.values()) != sum(right.values()):
        return False
    kinds = {_kind(key) for key in left} | {_kind(key) for key in right}
    if len(kinds) != 1:
        return False
    kind = kinds.pop()
    if kind == "scalar":
        return False
    if kind == "facet":
        # Triangles, quads, and n-gons can coexist but cannot match each other.
        def grouped(values):
            groups = defaultdict(Counter)
            for key, count in values.items():
                groups[len(key)][key] = count
            return groups

        by_left, by_right = grouped(left), grouped(right)
        return by_left.keys() == by_right.keys() and all(
            _match_group(values, by_right[size], kind) for size, values in by_left.items())
    return _match_group(left, right, kind)


def _match_group(left, right, kind):
    if sum(left.values()) != sum(right.values()):
        return False
    left_only, right_only = left - right, right - left
    if not left_only:
        return True

    def match(a, b):
        return _match_multiset(list(a.elements()), list(b.elements()), kind)

    if match(left_only, right_only):
        return True
    # Under tolerance, an exact pair may need to be reassigned to complete a
    # one-to-one match. Retry the full group only if exact cancellation mattered.
    return sum(left_only.values()) < sum(left.values()) and match(left, right)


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
            assert same(x, y), (what, step)


def assert_complete(output):
    marker = output / ".incomplete"
    assert not (marker.exists() or marker.is_symlink()), f"incomplete replay: {output}"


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
        for name, steps in (("cup", 21), ("skirt", 76)):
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
            assert_complete(output)
            assert (output / "model.blend").is_file()
            info = json.loads((output / "replay.json").read_text(encoding="utf-8"))
            assert info["steps"] == steps and info["blender"]
            assert info["inputs_sha256"][source.name] == hashlib.sha256(source.read_bytes()).hexdigest()
            snapshot = signature(output)
            if name == "cup":
                rotation_step = snapshot[1][18][-1]
                assert rotation_step[0] == "杯把" and tuple(round(x, 4) for x in rotation_step[2]) == (1.5708, 0, 0), rotation_step[:4]
            expected = old / "output" / name
            assert_match(snapshot, signature(expected), name + " same-version")
            summary = reopen(args.blender, output / "model.blend")
            assert summary == reopen(args.blender, expected / "model.blend"), name
            if args.other_blender:
                secondary = clean / "第二版回放"
                ok(invoke(args.other_blender, script, "--output", secondary, cwd=clean))
                assert_complete(secondary)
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
    print("cup (21), skirt (76): standalone parity, no overwrite, unsupported step rejection")


if __name__ == "__main__":
    main()
