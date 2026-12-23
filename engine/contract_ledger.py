"""Evaluate every declared chapter contract against real exported artifacts.

`engine/check.py` is fail-fast: it raises on the first violated contract.  Repair
needs the full picture (which contracts already pass, which fail, measured
values), so this module re-evaluates all chapter-level `expect` entries from
`output/<stem>/{wire,mesh,stacks}.json` and returns a flat contract ledger.

Supported fields mirror the contracts used by the composite bow and variants:
  size / center / symmetric / waist / notch / rays / modifiers / topology,
  including `frame` (local orthonormal pose) and `waist.at`, plus chapter
  assembly `relations` (surface distance contact / gap / clearance).
"""
import json
from pathlib import Path

import numpy as np

from assembly_contract import measure_relations
from topology_math import orientation_conflicts

AXES = "XYZ"


def rotation_matrix(rot):
    x, y, z = [float(v) for v in rot]
    cx, sx = np.cos(x), np.sin(x)
    cy, sy = np.cos(y), np.sin(y)
    cz, sz = np.cos(z), np.sin(z)
    return (np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @
            np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @
            np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]))


def apply_frame(points, frame):
    origin = np.array(frame["origin"], float)
    axes = np.array(frame["axes"], float)
    return (points - origin) @ axes.T


def evaluated_snap(snap, wire):
    """World-space evaluated vertices and triangles per object for one snapshot."""
    result = {}
    for key, loc, rot, scale, name in snap:
        v = np.array(wire[key][0], float) * np.array(scale, float) @ rotation_matrix(rot).T \
            + np.array(loc, float)
        raw = wire[key][2]
        tris = np.array([[t[0], t[1], t[2]] for t in raw], dtype=int) if raw else np.zeros((0, 3), int)
        result[name] = (v, tris)
    return result


def ray_hits(verts, tris, origin, direction):
    if not len(tris):
        return []
    d = np.array(direction, float)
    d = d / np.linalg.norm(d)
    o = np.array(origin, float)
    a = verts[tris[:, 0]]
    e1 = verts[tris[:, 1]] - a
    e2 = verts[tris[:, 2]] - a
    p = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-12
    inv = np.zeros_like(det)
    inv[ok] = 1.0 / det[ok]
    tvec = o - a
    u = np.einsum("ij,ij->i", tvec, p) * inv
    q = np.cross(tvec, e1)
    v = np.einsum("j,ij->i", d, q) * inv
    t = np.einsum("ij,ij->i", e2, q) * inv
    mask = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 1e-9)
    hits = []
    for value in np.sort(t[mask]):
        if not hits or abs(float(value) - hits[-1]) > 1e-5:
            hits.append(float(value))
    return hits


def mirror_error(points, axis, about=0.0):
    mirrored = points.copy()
    mirrored[:, axis] = 2 * about - mirrored[:, axis]
    worst = 0.0
    for start in range(0, len(mirrored), 128):
        d = mirrored[start:start + 128, None, :] - points[None, :, :]
        worst = max(worst, float(np.sqrt((d * d).sum(-1)).min(axis=1).max())) if len(mirrored) else 0.0
    return worst


def topology_stats(name, verts, tris):
    tri = np.asarray(tris, int)
    if len(tri):
        a, b, c = verts[tri[:, 0]], verts[tri[:, 1]], verts[tri[:, 2]]
        areas = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
        degenerate = int(np.count_nonzero(areas <= 1e-12))
    else:
        degenerate = 0
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    incidence = {}
    for row in tri:
        a, b, c = int(row[0]), int(row[1]), int(row[2])
        for x in (a, b, c):
            find(x)
        union(a, b)
        union(b, c)
        for e in ((a, b), (b, c), (c, a)):
            e = (e[0], e[1]) if e[0] < e[1] else (e[1], e[0])
            incidence[e] = incidence.get(e, 0) + 1
    used = set(parent)
    components = len({find(x) for x in used}) if used else 0
    boundary = [e for e, count in incidence.items() if count == 1]
    nonmanifold = sum(1 for count in incidence.values() if count > 2)
    bparent = {}

    def bfind(x):
        bparent.setdefault(x, x)
        while bparent[x] != x:
            bparent[x] = bparent[bparent[x]]
            x = bparent[x]
        return x

    for a, b in boundary:
        ra, rb = bfind(a), bfind(b)
        if ra != rb:
            bparent[rb] = ra
    return {
        "components": components,
        "boundaries": len({bfind(x) for x in bparent}),
        "nonmanifold_edges": nonmanifold,
        "euler": len(used) - len(incidence) + len(tri),
        "degenerate_faces": degenerate,
        "orientation_conflicts": orientation_conflicts(tri),
    }


def snapshot_after_chapter(lesson, chapter_index):
    return sum(len(c.get("steps", [])) for c in lesson["chapters"][:chapter_index + 1])


def _r(values):
    return [round(float(v), 4) for v in np.asarray(values).reshape(-1)]


def evaluate_contracts(lesson, output_dir):
    """Return a flat ledger for every chapter-level contract in ``lesson``."""
    output_dir = Path(output_dir)
    wire = json.loads((output_dir / "wire.json").read_text(encoding="utf-8"))
    snaps = json.loads((output_dir / "mesh.json").read_text(encoding="utf-8"))[1]
    stacks = json.loads((output_dir / "stacks.json").read_text(encoding="utf-8"))
    records = []

    def add(chapter, name, field, ok, observed, expected, message="", **extra):
        item = {
            "chapter": chapter + 1,
            "object": name,
            "field": field,
            "ok": bool(ok),
            "observed": observed,
            "expected": expected,
        }
        if message:
            item["message"] = message
        item.update(extra)
        records.append(item)

    for c, chapter in enumerate(lesson.get("chapters", [])):
        exp = chapter.get("expect") or {}
        relations = chapter.get("relations") or []
        if not exp and not relations:
            continue
        snap_index = snapshot_after_chapter(lesson, c)
        objects = evaluated_snap(snaps[snap_index], wire)
        for name, spec in exp.items():
            if name not in objects:
                add(c, name, "missing_object", False, None, name,
                    f"Chapter {c + 1} expect: missing object {name}")
                continue
            verts, tris = objects[name]
            frame = spec.get("frame")
            w = apply_frame(verts, frame) if frame else verts
            lo, hi = w.min(0), w.max(0)
            size = hi - lo
            center = (lo + hi) / 2
            tol = float(spec.get("tol", 0.01))
            if "size" in spec:
                expected = [float(v) for v in spec["size"]]
                ok = not np.any(np.abs(size - np.array(expected)) > tol)
                add(c, name, "size", ok, _r(size), expected,
                    "" if ok else (f"Chapter {c + 1} {name} size {np.round(size, 4).tolist()} "
                                   f"!= expected {expected} (tol {tol})"), tol=tol)
            if "center" in spec:
                expected = [float(v) for v in spec["center"]]
                ok = not np.any(np.abs(center - np.array(expected)) > tol)
                add(c, name, "center", ok, _r(center), expected,
                    "" if ok else (f"Chapter {c + 1} {name} center {np.round(center, 4).tolist()} "
                                   f"!= expected {expected} (tol {tol})"), tol=tol)
            if "symmetric" in spec:
                about = spec.get("about", [0, 0, 0])
                errors = {}
                for ax in spec["symmetric"]:
                    idx = AXES.index(ax)
                    err = mirror_error(w, idx, float(about[idx]))
                    errors[ax] = round(err, 4)
                    ok = err <= 0.005
                    add(c, name, "symmetric", ok, errors[ax], {"axis": ax, "about": about[idx], "tol": 0.005},
                        "" if ok else (f"Chapter {c + 1} {name} not symmetric about "
                                       f"{ax}={float(about[idx]):g}: max mirror error {err:.4f} m"),
                        axis=ax)
            if "waist" in spec:
                q = spec["waist"]
                a, b = AXES.index(q["across"]), AXES.index(q["along"])
                at = float(q["at"]) if "at" in q else float(center[a])
                band = np.abs(w[:, a] - at) <= 0.01 * size[a]
                expected = float(q["ratio"])
                tolq = float(q.get("tol", 0.02))
                if not band.any():
                    add(c, name, "waist", False, None, expected,
                        f"Chapter {c + 1} {name} waist: no vertices in central slice", tol=tolq)
                else:
                    ratio = float((w[band, b].max() - w[band, b].min()) / size[b])
                    ok = abs(ratio - expected) <= tolq
                    add(c, name, "waist", ok, round(ratio, 4), expected,
                        "" if ok else (f"Chapter {c + 1} {name} waist ratio {ratio:.4f} "
                                       f"!= expected {expected} (tol {tolq})"), tol=tolq)
            if "notch" in spec:
                q = spec["notch"]
                a, b = AXES.index(q["across"]), AXES.index(q["along"])
                tolq = float(q.get("tol", 0.02))
                depths = []
                if "center" in q:
                    split = float(q["center"])
                    low, high = float(w[:, b].min()), float(w[:, b].max())
                    slab = w[w[:, b] <= low + 0.2 * (high - low)]
                    span = float(slab[:, a].max() - slab[:, a].min()) if len(slab) else 0.0
                    middle = slab[np.abs(slab[:, a] - split) <= 0.03 * span] if span > 0 else slab[:0]
                    if len(middle):
                        depths.append(float(middle[:, b].min() - low))
                else:
                    for mask in (w[:, a] < center[a], w[:, a] >= center[a]):
                        half = w[mask]
                        if not len(half):
                            continue
                        low, high = half[:, b].min(), half[:, b].max()
                        slab = half[half[:, b] <= low + 0.2 * (high - low)]
                        alo, ahi = slab[:, a].min(), slab[:, a].max()
                        if ahi - alo <= 0:
                            continue
                        mid = (alo + ahi) / 2
                        middle = slab[np.abs(slab[:, a] - mid) <= 0.1 * (ahi - alo)]
                        if len(middle):
                            depths.append(float(middle[:, b].min() - low))
                expected = float(q["depth"])
                ok = bool(depths) and all(abs(d - expected) <= tolq for d in depths)
                add(c, name, "notch", ok, [round(d, 4) for d in depths], expected,
                    "" if ok else (f"Chapter {c + 1} {name} notch depth "
                                   f"{[round(d, 4) for d in depths]} != expected {expected} (tol {tolq})"),
                    tol=tolq)
            if "modifiers" in spec:
                stack = next((mods for obj, mods in stacks[snap_index] if obj == name), None)
                ok = stack == spec["modifiers"]
                add(c, name, "modifiers", ok, stack, spec["modifiers"],
                    "" if ok else (f"Chapter {c + 1} {name} modifiers {stack} != expected {spec['modifiers']}"))
            if "topology" in spec:
                stats = topology_stats(name, verts, tris)
                for key, want in spec["topology"].items():
                    if key == "self_intersections":
                        continue
                    got = stats.get(key)
                    ok = got == want
                    add(c, name, f"topology.{key}", ok, got, want,
                        "" if ok else f"Chapter {c + 1} {name} topology.{key} {got} != expected {want}")
            if "rays" in spec:
                rverts = apply_frame(verts, frame) if frame else verts
                for j, ray in enumerate(spec["rays"]):
                    label = ray.get("name") or f"#{j + 1}"
                    tolray = float(ray.get("tol", tol))
                    hits = ray_hits(rverts, tris, ray["from"], ray["dir"])
                    expected = sorted(float(x) for x in ray["hits"])
                    ok = len(hits) == len(expected) and all(abs(a - b) <= tolray for a, b in zip(hits, expected))
                    add(c, name, "rays", ok, [round(x, 4) for x in hits], expected,
                        "" if ok else (f"Chapter {c + 1} {name} ray {label} hits "
                                       f"{[round(x, 4) for x in hits]} != expected {expected} (tol {tolray})"),
                        ray_name=label, tol=tolray)
        if relations:
            try:
                rows = measure_relations(relations, objects, chapter=c + 1)
            except ValueError as exc:
                add(c, "/".join(r.get("objects", ["?"]) for r in relations), "relation", False,
                    None, relations, str(exc), metric="surface_distance")
            else:
                for row in rows:
                    label = " <-> ".join(row["objects"])
                    add(c, label, "relation." + row["type"], row["ok"], round(row["distance"], 6),
                        row["expected"], row["message"], metric=row["metric"],
                        relations_objects=row["objects"], candidates=row["candidates"],
                        raw_tri_pairs=row["raw_tri_pairs"], triangles=row["triangles"],
                        bvh_nodes=row["bvh_nodes"])
    return records


def summarize_ledger(records):
    failed = [r for r in records if not r["ok"]]
    return {
        "total": len(records),
        "passed": len(records) - len(failed),
        "failed": len(failed),
        "ok": not failed,
        "failed_by_chapter": sorted({r["chapter"] for r in failed}),
        "failed_contracts": [
            {k: r[k] for k in ("chapter", "object", "field", "observed", "expected") if k in r}
            | ({"ray_name": r["ray_name"]} if "ray_name" in r else {})
            for r in failed
        ],
    }