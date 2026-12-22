"""Measure frozen evaluate-stage contracts for a planned vessel lesson.

Run once after ``engine/export.py`` has exported a lesson whose control chapters
already pass.  The measured numbers are reviewed and pasted into
``vessel_contracts.json``; tests never regenerate contracts from a fresh export.

    python3 courses/goblet/variants/measure_contracts.py \
        --target courses/goblet/variants/vessel_target_squat.json \
        --lesson courses/goblet/variants/goblet_squat.json
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np


def rotation(rot):
    x, y, z = rot
    cx, sx = math.cos(x), math.sin(x)
    cy, sy = math.cos(y), math.sin(y)
    cz, sz = math.cos(z), math.sin(z)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return rz @ ry @ rx


def evaluated(snap, wire):
    """World-space vertices and triangles per object name."""
    result = {}
    for key, loc, rot, scale, name in snap:
        verts = np.array(wire[key][0], float) * np.array(scale, float) @ rotation(rot).T + np.array(loc, float)
        raw = wire[key][2]
        tris = np.array([[t[0], t[1], t[2]] for t in raw], dtype=int) if raw else np.zeros((0, 3), int)
        result[name] = (verts, tris)
    return result


def ray_hits(verts, tris, origin, direction):
    d = np.array(direction, float)
    d /= np.linalg.norm(d)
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
    out = []
    for x in np.sort(t[mask]):
        if not out or abs(float(x) - out[-1]) > 1e-5:
            out.append(float(x))
    return out


def measure(target, lesson):
    lesson_data = json.loads(Path(lesson).read_text(encoding="utf-8"))
    out = Path(lesson).resolve().parent / "output" / Path(lesson).stem
    wire = json.loads((out / "wire.json").read_text(encoding="utf-8"))
    _meshes, snaps = json.loads((out / "mesh.json").read_text(encoding="utf-8"))
    stacks = json.loads((out / "stacks.json").read_text(encoding="utf-8"))
    object_name = target["object"]
    result = {}
    step = 0
    for ch, real in zip(target["chapters"], lesson_data["chapters"]):
        step += len(real["steps"])
        kind = ch["kind"]
        if kind not in ("fill", "finish"):
            continue
        verts, tris = evaluated(snaps[step], wire)[object_name]
        rays = [sorted(round(h, 4) for h in ray_hits(verts, tris, p["from"], p["dir"])) for p in ch["probes"]]
        if kind == "fill":
            result["fill"] = {
                "modifiers": next(mods for name, mods in stacks[step] if name == object_name),
                "rays": rays,
            }
        else:
            lo, hi = verts.min(0), verts.max(0)
            result["finish"] = {
                "size": [round(float(x), 4) for x in (hi - lo)],
                "center": [round(float(x), 4) for x in (hi + lo) / 2],
                "tol": 0.008,
                "symmetric": ["X", "Y"],
                "modifiers": next(mods for name, mods in stacks[step] if name == object_name),
                "rays": rays,
            }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True)
    parser.add_argument("--lesson", required=True)
    parser.add_argument("--out")
    args = parser.parse_args()
    target = json.loads(Path(args.target).read_text(encoding="utf-8"))
    measured = measure(target, args.lesson)
    block = json.dumps({target["name"]: measured}, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(block + "\n", encoding="utf-8")
    print(block)


if __name__ == "__main__":
    main()