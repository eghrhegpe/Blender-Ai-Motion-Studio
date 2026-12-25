"""Compare the cmd-built meshes with the reference rebuilt from the course script.

Face counts alone cannot tell a coplanar inset from a recessed one, so this asks for
coordinate agreement plus rotation-invariant summaries (edge lengths, face areas):

  * vertex / edge / face counts
  * Hausdorff distance between vertex sets (nearest-neighbour, both directions)
  * multiset of edge lengths and face areas
  * bounding box in the mesh's own local frame

  python3 workbench/quarry-detail-cmd/compare.py /tmp/ref.json <topology.json> <build.json>
"""
import json
import math
import sys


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
    pts = [verts[i] for i in face]
    if len(pts) < 3:
        return 0.0
    ox, oy, oz = pts[0]
    total = 0.0
    for i in range(1, len(pts) - 1):
        ax, ay, az = (pts[i][0] - ox, pts[i][1] - oy, pts[i][2] - oz)
        bx, by, bz = (pts[i + 1][0] - ox, pts[i + 1][1] - oy, pts[i + 1][2] - oz)
        cx, cy, cz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
        total += 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)
    return total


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


def multiset_delta(a, b, label):
    """Largest relative gap between two sorted multisets of the same length."""
    if len(a) != len(b):
        return f"{label}: 数量不同 {len(a)} vs {len(b)}"
    worst = 0.0
    at = None
    for x, y in zip(a, b):
        scale = max(abs(x), abs(y), 1e-9)
        gap = abs(x - y) / scale
        if gap > worst:
            worst, at = gap, (x, y)
    return f"{label}: 最大相对差 {worst:.3e} @ {at}"


def final_per_chapter(topo, meta):
    """topology rows are per step; the last row of each chapter is its finished mesh."""
    chapter_of = [s["chapter"] for s in meta["steps"]]
    last = {}
    for index, row in enumerate(topo):
        if row and row.get("v") and row.get("f"):
            last[chapter_of[index]] = row
    return last


def main():
    ref_path, topo_path, meta_path = sys.argv[1:4]
    ref = load(ref_path)
    topo = load(topo_path)
    meta = load(meta_path)

    by_object = final_per_chapter(topo, meta)
    print("chapters with topology:", {k: v["mode"] for k, v in by_object.items()})

    mapping = {"rock01": 0, "tower01": 1, "slab01": 2}
    verdict = True
    for ref_name, obj in mapping.items():
        row = by_object.get(obj)
        if not row:
            print(f"{ref_name}: cmd 侧找不到第 {obj} 章的拓扑"); verdict = False; continue
        verts = [tuple(map(float, v)) for v in row["v"]]
        faces = [tuple(int(i) for i in f) for f in row["f"]]
        s_cmd = summarize(verts, faces)
        r = ref[ref_name]
        s_ref = summarize([tuple(v) for v in r["verts"]], [tuple(f) for f in r["faces"]])
        print(f"\n== {ref_name} vs chapter {obj}")
        print(f"   counts ref v/e/f {s_ref['verts']}/{s_ref['edges']}/{s_ref['faces']}"
              f"  cmd {s_cmd['verts']}/{s_cmd['edges']}/{s_cmd['faces']}")
        print(f"   bbox ref {s_ref['bbox']}  cmd {s_cmd['bbox']}")
        if s_ref["verts"] == s_cmd["verts"]:
            print(f"   Hausdorff {hausdorff([tuple(v) for v in r['verts']], verts):.3e} m")
        print("  ", multiset_delta(s_ref["lengths"], s_cmd["lengths"], "边长"))
        print("  ", multiset_delta(s_ref["areas"], s_cmd["areas"], "面积"))


main()