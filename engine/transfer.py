"""Compile a standalone blind test from exported Blender meshes and exercise IDs."""
import json
from pathlib import Path
import numpy as np
from film import matrix


def questions(folder, model, specs):
    def read(name):
        return json.loads((folder / name).read_text(encoding="utf8"))
    snapshots = read("mesh.json")[1]
    wire = read("wire.json")
    steps = read("lesson.ir.json")["steps"]
    exercises = {s["focus"]["name"]: (snapshots[i+1][-1][0], s["exercise"]["edges"])
                 for i, s in enumerate(steps) if s.get("exercise")}
    for part, title, elevation, offsets in specs:
        key, answer = exercises[part]
        points, edges, triangles, ids = [], [], [], []
        for mesh, loc, rot, scale, name in snapshots[-1]:
            loc = np.array(loc) + offsets.get(name, 0)
            if name == part:
                mesh = key
                ids = [len(edges)+j for j in answer]
            verts, lines, faces = wire[mesh]
            offset = len(points)
            points.extend(((np.array(verts)*scale)@matrix(rot).T+loc).round(7).tolist())
            edges.extend([[a+offset, b+offset] for a,b in lines])
            triangles.extend([[a+offset,b+offset,c+offset,f] for a,b,c,f in faces])
        if not ids or len(set(ids)) != 4:
            raise ValueError(part)
        yield dict(model=model, title=title, elevation=elevation, edges=ids,
                   mesh=[points, edges, triangles])


def render(desk, chair):
    # Separate intersecting parts for picking without editing the source geometry.
    exploded = {"靠背": [0, 0.28, 0.18]}
    bank = [*questions(desk, "办公桌", [
        ("下层抽屉", "下层抽屉拉手的正面外沿", [6, 14], {}),
        ("桌面", "桌板上表面的外沿", [28, 54], {})]),
        *questions(chair, "斜背椅", [
        ("坐面", "坐板上表面的外沿", [28, 54], exploded),
        ("靠背", "斜靠背朝向坐垫一面的外沿", [15, 36], exploded)])]
    def source(name):
        return Path(__file__).with_name(name).read_text(encoding="utf8")
    return (source("transfer.html").replace("@CSS@", source("viewer.css"))
            .replace("@BANK@", json.dumps(bank, separators=(",", ":")))
            .replace("@VIEWER@", source("assist.js")+"\n"+source("viewer.js")))
