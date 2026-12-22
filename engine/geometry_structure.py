"""Course-independent mesh structure recognition (L2).

Works on plain vertex/face arrays so it can serve vessel probes, lamp shells,
garment audits and unit tests without importing Blender.

Capabilities:
  * vertex / face connected components
  * boundary edge / closed boundary loop extraction and validation
  * manifold + consistent-orientation audit and Euler/genus
  * region flood fill on face adjacency with optional stop faces
  * single-loop mouth cap construction + exact signed volume
  * loop adjacency path ordering
"""
import math
from collections import defaultdict, deque


def _edge(a, b):
    return (a, b) if a < b else (b, a)


def vertex_components(vertex_count, edges):
    """Label connected components over edges; isolated vertices are components."""
    parent = list(range(vertex_count))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    labels = [find(i) for i in range(vertex_count)]
    used = sorted(set(labels))
    remap = {root: i for i, root in enumerate(used)}
    return len(used), [remap[l] for l in labels]


def face_components(faces):
    """Connected components of a polygon soup sharing at least one edge or vertex."""
    n = len(faces)
    if not n:
        return 0, []
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    seen = {}
    for fi, f in enumerate(faces):
        for v in set(f):
            if v in seen:
                ra, rb = find(seen[v]), find(fi)
                if ra != rb:
                    parent[rb] = ra
            else:
                seen[v] = fi
    labels = [find(i) for i in range(n)]
    remap = {r: i for i, r in enumerate(sorted(set(labels)))}
    return len(remap), [remap[l] for l in labels]


def _incidence(faces):
    inc = defaultdict(list)
    for fi, f in enumerate(faces):
        m = len(f)
        for i in range(m):
            a, b = f[i], f[(i + 1) % m]
            if a == b:
                continue
            e = _edge(a, b)
            inc[e].append((fi, 1 if a < b else -1))
    return inc


def boundary_edge_groups(vertex_count, faces):
    inc = _incidence(faces)
    return [e for e, hits in inc.items() if len(hits) == 1], inc


def boundary_loops(vertex_count, faces):
    """Extract boundary-edge connected groups and validate closed cycles."""
    boundary, _inc = boundary_edge_groups(vertex_count, faces)
    adj = defaultdict(list)
    for e in boundary:
        a, b = e
        adj[a].append(b)
        adj[b].append(a)
    seen = set()
    loops = []
    for start in sorted(adj):
        if start in seen:
            continue
        stack = [start]
        seen.add(start)
        vs = set()
        while stack:
            v = stack.pop()
            vs.add(v)
            for w in adj[v]:
                if w not in seen:
                    seen.add(w)
                    stack.append(w)
        edges_in = [e for e in boundary if e[0] in vs and e[1] in vs]
        deg = {v: len(adj[v]) for v in vs}
        deg_ok = all(d == 2 for d in deg.values())
        closed = deg_ok and len(edges_in) == len(vs) and len(vs) >= 3
        loops.append({
            "edges": len(edges_in),
            "vertices": len(vs),
            "edge_list": [[a, b] for a, b in sorted(edges_in)],
            "vertex_list": sorted(vs),
            "closed": bool(closed),
            "deg_ok": bool(deg_ok),
        })
    return loops


def orientation_consistent(faces, closed=True):
    """Every shared edge is traversed in opposite directions by its two faces."""
    inc = _incidence(faces)
    for e, hits in inc.items():
        if len(hits) > 2:
            return False
        if len(hits) == 2:
            if hits[0][1] == hits[1][1]:
                return False
        elif closed:
            return False
    return True


def surface_topology(vertex_count, faces):
    """Topology summary for a polygon soup (mesh or constructed cap surface)."""
    inc = _incidence(faces)
    boundary = sum(1 for h in inc.values() if len(h) == 1)
    nonmanifold = sum(1 for h in inc.values() if len(h) > 2)
    edges = len(inc)
    v_ids = {v for f in faces for v in f}
    comps, _ = face_components(faces)
    euler = len(v_ids) - edges + len(faces)
    closed = boundary == 0 and nonmanifold == 0 and len(faces) > 0
    ok_orient = orientation_consistent(faces, closed=closed)
    genus = (2 - euler) // 2 if closed and (2 - euler) % 2 == 0 else None
    return {
        "vertices": len(v_ids), "edges": edges, "faces": len(faces),
        "euler": euler, "boundary_edges": boundary, "nonmanifold_edges": nonmanifold,
        "connected_components": comps, "closed": closed,
        "orientation_consistent": ok_orient, "genus": genus,
    }


def face_adjacency(faces):
    """Face adjacency by shared undirected mesh edge."""
    edge_to_faces = defaultdict(list)
    for fi, f in enumerate(faces):
        m = len(f)
        for i in range(m):
            a, b = f[i], f[(i + 1) % m]
            if a == b:
                continue
            edge_to_faces[_edge(a, b)].append(fi)
    adj = [set() for _ in faces]
    for fl in edge_to_faces.values():
        if len(fl) <= 1:
            continue
        for i in fl:
            for j in fl:
                if i != j:
                    adj[i].add(j)
    return adj


def flood_region(faces, seed_face, stop_faces=None, adjacency=None):
    """BFS region from ``seed_face`` over edge adjacency, never entering stop_faces."""
    stop = set(stop_faces or ())
    if seed_face in stop or seed_face < 0 or seed_face >= len(faces):
        return set(), 0
    adj = face_adjacency(faces) if adjacency is None else adjacency
    seen = {seed_face}
    q = deque([seed_face])
    blocked_edges = 0
    while q:
        f = q.popleft()
        for nb in adj[f]:
            if nb in stop:
                blocked_edges += 1
                continue
            if nb not in seen:
                seen.add(nb)
                q.append(nb)
    return seen, blocked_edges


def directed_cap_loop(vertex_count, faces):
    """Order the single boundary loop for a cap face (opposite to face winding)."""
    loops = boundary_loops(vertex_count, faces)
    if len(loops) != 1:
        raise ValueError(f"expected exactly one boundary loop, found {len(loops)}")
    loop = loops[0]
    if not loop["closed"]:
        raise ValueError("boundary is not a closed cycle")
    if loop["edges"] < 3:
        raise ValueError("boundary loop has fewer than 3 edges")
    inc = _incidence(faces)
    directed = []
    for (a, b), hits in inc.items():
        if len(hits) != 1:
            continue
        # Reconstruct the face traversal direction from the sign bit.
        fi, sign = hits[0]
        f = faces[fi]
        # Find the edge as it appears in the face.
        m = len(f)
        found = None
        for i in range(m):
            u, v = f[i], f[(i + 1) % m]
            if _edge(u, v) == (a, b):
                found = (u, v)
                break
        if found is None:
            raise ValueError("boundary edge not found in face traversal")
        directed.append((found[1], found[0]))  # cap runs opposite
    nxt = {}
    for u, v in directed:
        if u in nxt and nxt[u] != v:
            raise ValueError("boundary vertex has multiple outgoing cap edges")
        nxt[u] = v
    start = min(nxt)
    order = [start]
    seen = {start}
    cur = start
    while True:
        cur = nxt.get(cur)
        if cur is None:
            raise ValueError("cap boundary chain is not closed")
        if cur == start:
            break
        if cur in seen:
            raise ValueError("cap boundary chain self-intersects")
        seen.add(cur)
        order.append(cur)
    if len(order) != loop["vertices"]:
        raise ValueError("cap loop did not visit every boundary vertex once")
    return order, loop


def signed_volume(vertices, faces):
    """Signed volume via divergence theorem over polygon fans."""
    total = 0.0
    for f in faces:
        if len(f) < 3:
            continue
        p0 = vertices[f[0]]
        for i in range(1, len(f) - 1):
            p1, p2 = vertices[f[i]], vertices[f[i + 1]]
            total += (p0[0] * (p1[1] * p2[2] - p1[2] * p2[1]) -
                      p0[1] * (p1[0] * p2[2] - p1[2] * p2[0]) +
                      p0[2] * (p1[0] * p2[1] - p1[1] * p2[0]))
    return total / 6.0


def cap_and_measure(vertices, faces, expected_loops=1, min_loop_edges=3,
                    force_positive=True):
    """Validate one open boundary loop, cap it, and measure signed volume.

    Returns a dict ready for evidence: pre_cap boundary count, cap face count,
    post-cap closed/component/orientation checks, signed volume and positive volume.
    Face winding is flipped globally only if ``force_positive`` and signed volume < 0.
    """
    loops = boundary_loops(len(vertices), faces)
    pre_detail = [{"edges": q["edges"], "closed": q["closed"]} for q in loops]
    if len(loops) != expected_loops:
        raise ValueError(f"expected {expected_loops} boundary loop(s), found {len(loops)}")
    order, loop = directed_cap_loop(len(vertices), faces)
    if loop["edges"] < min_loop_edges:
        raise ValueError(f"boundary loop has {loop['edges']} edges, need >= {min_loop_edges}")
    cap = list(order)
    capped = [list(f) for f in faces] + [cap]
    post = surface_topology(len(vertices), capped)
    if not post["closed"]:
        raise ValueError("capped surface is not closed")
    if post["connected_components"] != 1:
        raise ValueError(f"capped surface has {post['connected_components']} components")
    if not post["orientation_consistent"]:
        raise ValueError("capped surface orientation is not consistent")
    raw = signed_volume(vertices, capped)
    flipped = False
    if force_positive and raw < 0:
        capped = [list(reversed(f)) for f in capped]
        raw_pos = signed_volume(vertices, capped)
        post = surface_topology(len(vertices), capped)
        if not post["orientation_consistent"]:
            raise ValueError("flipped capped surface orientation is not consistent")
        raw, flipped = raw_pos, True
    return {
        "pre_cap": {"faces": len(faces), "boundary_edges": sum(q["edges"] for q in loops),
                    "boundary_loops": len(loops), "boundary_loop_detail": pre_detail},
        "cap_faces_added": 1,
        "cap_face": cap,
        "faces": capped,
        "post_cap": {"closed": post["closed"],
                     "components": post["connected_components"],
                     "orientation_consistent": post["orientation_consistent"],
                     "euler": post["euler"],
                     "boundary_edges": post["boundary_edges"],
                     "nonmanifold_edges": post["nonmanifold_edges"]},
        "signed_volume_raw": raw,
        "normals_flipped": flipped,
        "volume_m3": abs(raw),
    }


def graph_path_order(node_count, edges):
    """Return a path order over an undirected graph if it is a single simple path."""
    adj = [set() for _ in range(node_count)]
    for a, b in edges:
        if a == b:
            continue
        adj[a].add(b)
        adj[b].add(a)
    if node_count == 0:
        return None, {"connected": True, "is_path": True, "degrees": []}
    # Connectivity.
    seen = {0}
    stack = [0]
    while stack:
        x = stack.pop()
        for y in adj[x]:
            if y not in seen:
                seen.add(y)
                stack.append(y)
    connected = len(seen) == node_count
    degs = [len(a) for a in adj]
    endpoints = [i for i, d in enumerate(degs) if d == 1]
    is_path = connected and node_count > 1 and len(endpoints) == 2 and \
        all(d in (1, 2) for d in degs)
    if not is_path:
        return None, {"connected": connected, "is_path": False, "degrees": degs}
    order = [min(endpoints)]
    prev = -1
    cur = order[0]
    while True:
        nxt = [x for x in adj[cur] if x != prev]
        if not nxt:
            break
        prev, cur = cur, nxt[0]
        order.append(cur)
    return order, {"connected": True, "is_path": len(order) == node_count,
                   "degrees": degs}


def face_normals(vertices, faces):
    out = []
    for f in faces:
        p0 = vertices[f[0]]
        nx = ny = nz = 0.0
        for i in range(1, len(f) - 1):
            p1, p2 = vertices[f[i]], vertices[f[i + 1]]
            ax, ay, az = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            bx, by, bz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
            nx += ay * bz - az * by
            ny += az * bx - ax * bz
            nz += ax * by - ay * bx
        ln = math.sqrt(nx * nx + ny * ny + nz * nz)
        out.append((nx / ln, ny / ln, nz / ln) if ln > 1e-15 else (0.0, 0.0, 0.0))
    return out


def face_centroids(vertices, faces):
    out = []
    for f in faces:
        n = len(f)
        out.append((sum(vertices[v][0] for v in f) / n,
                    sum(vertices[v][1] for v in f) / n,
                    sum(vertices[v][2] for v in f) / n))
    return out