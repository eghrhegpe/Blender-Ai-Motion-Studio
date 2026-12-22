# test-suite: blender order=14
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


# Blender 的 bmesh.ops.subdivide_edges(use_grid_fill=True) 在不同进程里会产生
# float32 坐标抖动；旧实现先把坐标 round(..., 5) 再按 Counter 精确比较，落在十进制
# 舍入边界上的顶点会在两次运行间翻到相邻刻度（如 skirt 的 y=-0.068755）。
# TOLERANCE 不按导出后的 1e-5 猜：由 scripts/calibrate_native_replay.py 对 cup/skirt
# 重复原生回放匹配原始坐标标定。3 次重复 × 2 门课（4 组两两对比，共 21,696 个匹配
# 点）中最大坐标漂移 3.332e-8 m（skirt p99 3.332e-8；cup 两次对比均为 0），目标点最大
# 4.91e-9，变换为 0，离散拓扑/选择/修改器栈/签名全部一致。
# 5e-7 m 是实测最大值的约 15 倍，同时比旧 5e-6 紧 10 倍。
TOLERANCE = 5e-7


def point(co):
    return tuple(float(x) for x in co)


def same(left, right):
    """Structural equality: discrete fields exact, continuous coordinates tolerant."""
    if left == right:
        return True
    if type(left) is dict and type(right) is dict:
        if left.keys() != right.keys():
            return False
        for key in left:
            if key == "discrete":
                if left[key] != right[key]:
                    return False
            elif not same(left[key], right[key]):
                return False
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


def topology_record(record):
    """Split a topology record into exact discrete invariants and tolerant coordinates.

    Blender evaluates modifier stacks in a different vertex order run to run, so raw
    index numbers cannot be compared directly.  Counts, face/edge degree profiles,
    connected components, selection multiplicities and mode are exact; coordinate
    multisets (vertices, edges, faces, selections, target) use TOLERANCE.
    """
    if record is None:
        return None
    verts = list(map(point, record["v"]))
    edges = [tuple(sorted(verts[i] for i in seq)) for seq in record["e"]]
    faces = [tuple(sorted(verts[i] for i in seq)) for seq in record["f"]]
    selections = tuple(Counter(seq[i] for i in indexes)
                       for seq, indexes in zip((verts, edges, faces), record["sel"]))
    n = len(verts)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    degree = Counter()
    used = set()
    for a, b in record["e"]:
        union(a, b)
        degree[a] += 1
        degree[b] += 1
        used.update((a, b))
    for seq in record["f"]:
        used.update(seq)
    components = len({find(i) for i in used}) if used else 0
    face_degrees = tuple(sorted(Counter(len(seq) for seq in record["f"]).items()))
    edge_degrees = tuple(sorted(Counter(degree[i] for i in used).items()))
    selection_counts = tuple(len(seq) for seq in record["sel"])
    discrete = (
        record["mode"], n, len(edges), len(faces), len(record.get("triangles", ())),
        face_degrees, edge_degrees, components, selection_counts,
    )
    target = tuple(point(record["target"])) if record.get("target") is not None else None
    continuous = (Counter(verts), Counter(edges), Counter(faces), selections, target)
    return {"discrete": discrete, "continuous": continuous}


def signature(directory):
    def read(name):
        return json.loads((directory / name).read_text(encoding="utf-8"))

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
        states[key] = {
            "discrete": (len(verts), len(edges), len(triangles), len(polys),
                          tuple(sorted(Counter(len(vs) for vs in polys.values()).items())),
                          tuple(sorted(materials.items()))),
            "continuous": (Counter(verts), actual_edges, actual_faces),
        }
    mesh_steps = [[(name, point(loc), point(rot), point(scale), states[key])
                   for key, loc, rot, scale, name in frame] for frame in snapshots]
    stacks = {"discrete": read("stacks.json"), "continuous": ()}
    return [topology_record(r) for r in read("topology.json")], mesh_steps, stacks


def assert_match(left, right, what):
    assert len(left) == len(right), what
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



def assert_skirt_colors(blender, model):
    # Blender node RGB is scene-linear; the displayed hex should match the
    # actual lesson, not just the compiler's key labels.
    probe = """
import bpy
from mathutils import Color
from collections import Counter
def hex_color(mat):
    rgba = mat.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value
    rgb = Color(rgba[:3]).from_scene_linear_to_srgb()
    return '#%02X%02X%02X' % tuple(round(v * 255) for v in rgb)
main = bpy.data.objects['Skirt_Main']
waist = bpy.data.objects['Skirt_Waistband']
def counts(ob):
    return Counter(ob.data.materials[f.material_index].name for f in ob.data.polygons)
assert counts(main) == {'M_Skirt_Navy': 192, 'M_Skirt_White': 64}, counts(main)
assert counts(waist) == {'M_Skirt_Navy': 32}, counts(waist)
assert main.data.materials[1] == waist.data.materials[1]
assert hex_color(bpy.data.materials['M_Skirt_Navy']) == '#263451'
assert hex_color(bpy.data.materials['M_Skirt_White']) == '#E8EDF5'
print('SKIRT_COLORS_OK')
"""
    result = subprocess.run([blender, "-b", "-t", "2", str(model), "--python-exit-code", "1",
                             "--python-expr", probe], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=60)
    ok(result)
    assert "SKIRT_COLORS_OK" in result.stdout, result.stdout


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blender", default=find_blender())
    p.add_argument("--other-blender", help="optional second Blender for cross-version parity")
    args = p.parse_args()
    if not args.blender:
        p.error(f"Blender not found: pass --blender or set {BLENDER_ENV}")
    with tempfile.TemporaryDirectory(prefix="native-replay-") as tmp:
        base = Path(tmp)
        for name, steps in (("cup", 21), ("skirt", 83)):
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
            if name == "skirt":
                assert_skirt_colors(args.blender, output / "model.blend")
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
    print("cup (21), skirt (83): standalone parity, no overwrite, unsupported step rejection")


if __name__ == "__main__":
    main()
