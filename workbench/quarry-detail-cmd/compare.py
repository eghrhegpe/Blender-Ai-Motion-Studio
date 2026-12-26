"""Compare the cmd-built meshes with the reference rebuilt from the course script.

Face counts alone cannot tell a coplanar inset from a recessed one, so this asks for
coordinate agreement plus rotation-invariant summaries (edge lengths, face areas):

  * vertex / edge / face counts
  * Hausdorff distance between vertex sets (nearest-neighbour, both directions)
  * multiset of edge lengths and face areas
  * bounding box in the mesh's own local frame

  python3 workbench/quarry-detail-cmd/compare.py /tmp/ref.json <topology.json> <build.json>
"""
import argparse
import json
import math
import sys

# Counts must match exactly: a coplanar inset and a recessed one can share them,
# but nothing else about the two meshes can be assumed from a count alone.
MAX_HAUSDORFF = 1e-4          # metres, discrete vertex-to-vertex
MAX_RELATIVE = 2e-3           # edge lengths and face areas, relative
# Tiny faces make a relative check meaningless: 4e-3 of a 0.24 mm^2 face is 1 um^2.
# A gap only fails when it is large both relatively and absolutely.
MAX_EDGE_ABS = 2e-5           # metres
MAX_AREA_ABS = 2e-6           # square metres


def load(path):
    return json.loads(open(path).read())


def dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def hausdorff(A, B):
    def one(X, Y):
        worst = 0.0
        for p in X:
            best = min(dist(p, q) for q in Y)
            worst = max(worst, best)
        return worst
    return max(one(A, B), one(B, A))


def edges_of(faces):
    seen = {}
    for face in faces:
        for i, a in enumerate(face):
            b = face[(i + 1) % len(face)]
            key = tuple(sorted((a, b)))
            seen[key] = seen.get(key, 0) + 1
    return seen


def face_area(face, verts):
    """Newell's normal: correct for concave n-gons, where a fan over-counts.

    The inset ring around a tapered top is exactly the concave case: fanning from
    vertex 0 adds the reflex triangles instead of subtracting them.
    """
    pts = [verts[i] for i in face]
    if len(pts) < 3:
        return 0.0
    nx = ny = nz = 0.0
    for i, (ax, ay, az) in enumerate(pts):
        bx, by, bz = pts[(i + 1) % len(pts)]
        nx += (ay - by) * (az + bz)
        ny += (az - bz) * (ax + bx)
        nz += (ax - bx) * (ay + by)
    return 0.5 * math.sqrt(nx * nx + ny * ny + nz * nz)


def summarize(verts, faces):
    lengths = []
    for (a, b), _ in edges_of(faces).items():
        lengths.append(round(dist(verts[a], verts[b]), 6))
    areas = [round(face_area(f, verts), 6) for f in faces]
    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    zs = [v[2] for v in verts]
    return {
        "verts": len(verts), "faces": len(faces),
        "edges": len(edges_of(faces)),
        "lengths": sorted(lengths), "areas": sorted(areas),
        "bbox": [round(max(xs) - min(xs), 6), round(max(ys) - min(ys), 6),
                 round(max(zs) - min(zs), 6)],
    }


def multiset_delta(a, b, label, abs_tol):
    """Largest gap between two sorted multisets; fails on relative *and* absolute."""
    if len(a) != len(b):
        return f"{label}: 数量不同 {len(a)} vs {len(b)}", True
    worst = 0.0
    worst_abs = 0.0
    at = None
    bad = False
    for x, y in zip(a, b):
        scale = max(abs(x), abs(y), 1e-9)
        gap = abs(x - y) / scale
        if gap > worst:
            worst, worst_abs, at = gap, abs(x - y), (x, y)
        if gap > MAX_RELATIVE and abs(x - y) > abs_tol:
            bad = True
    return (f"{label}: 最大相对差 {worst:.3e}（绝对 {worst_abs:.2e}）@ {at}", bad)


def final_per_chapter(topo, meta):
    """topology rows are per step; the last row of each chapter is its finished mesh."""
    chapter_of = [s["chapter"] for s in meta["steps"]]
    last = {}
    for index, row in enumerate(topo):
        if row and row.get("v") and row.get("f"):
            last[chapter_of[index]] = row
    return last


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ref")
    ap.add_argument("topology")
    ap.add_argument("meta")
    ap.add_argument("--map", default="rock01:0,tower01:1,slab01:2",
                    help="ref part name : chapter index, comma separated")
    args = ap.parse_args()
    ref_path, topo_path, meta_path = args.ref, args.topology, args.meta
    ref = load(ref_path)
    topo = load(topo_path)
    meta = load(meta_path)

    by_object = final_per_chapter(topo, meta)
    print("chapters with topology:", {k: v["mode"] for k, v in by_object.items()})

    mapping = {}
    for item in args.map.split(","):
        name, index = item.split(":")
        mapping[name] = int(index)
    verdict = True
    for ref_name, obj in mapping.items():
        row = by_object.get(obj)
        if not row:
            print(f"{ref_name}: cmd 侧找不到第 {obj} 章的拓扑")
            verdict = False
            continue
        verts = [tuple(map(float, v)) for v in row["v"]]
        faces = [tuple(int(i) for i in f) for f in row["f"]]
        s_cmd = summarize(verts, faces)
        r = ref[ref_name]
        s_ref = summarize([tuple(v) for v in r["verts"]], [tuple(f) for f in r["faces"]])
        print(f"\n== {ref_name} vs chapter {obj}")
        print(f"   counts ref v/e/f {s_ref['verts']}/{s_ref['edges']}/{s_ref['faces']}"
              f"  cmd {s_cmd['verts']}/{s_cmd['edges']}/{s_cmd['faces']}")
        print(f"   bbox ref {s_ref['bbox']}  cmd {s_cmd['bbox']}")
        if (s_ref["verts"], s_ref["edges"], s_ref["faces"]) != (
                s_cmd["verts"], s_cmd["edges"], s_cmd["faces"]):
            print("   计数不一致：拓扑不等价")
            verdict = False
            continue
        gap = hausdorff([tuple(v) for v in r["verts"]], verts)
        print(f"   Hausdorff {gap:.3e} m")
        if gap > MAX_HAUSDORFF:
            print(f"   超过阈值 {MAX_HAUSDORFF} m")
            verdict = False
        for ref_values, cmd_values, label, abs_tol in (
                (s_ref["lengths"], s_cmd["lengths"], "边长", MAX_EDGE_ABS),
                (s_ref["areas"], s_cmd["areas"], "面积", MAX_AREA_ABS)):
            text, bad = multiset_delta(ref_values, cmd_values, label, abs_tol)
            print("  ", text)
            if bad:
                print(f"   超阈值：相对 >{MAX_RELATIVE:.1e} 且绝对 >{abs_tol:.0e}")
                verdict = False

    print("\nverdict:", "pass" if verdict else "fail")
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())