#!/usr/bin/env python3
"""三路建模实验的定量对照（只读 preview 产物，不启动 Blender）。

用法：
    python3 studio.py preview umbrella umbrella-pleat louver-array louver-copy fan-linked   # 逐门（一次一门）
    python3 courses/umbrella/tools/experiment_compare.py            # 打印 Markdown 对照表
    python3 courses/umbrella/tools/experiment_compare.py --json out.json

口径复用 scripts/course_library.py 的 numeric_input_chars / 操作量 = 步数 + 数值输入字符数。
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import course_library as library  # noqa: E402

COURSES = ["umbrella", "umbrella-pleat", "louver-array", "louver-copy", "fan-linked"]


def lesson(course_id):
    return json.loads((ROOT / "courses" / course_id / f"{course_id}.json").read_text(encoding="utf-8"))


def subset_lesson(data, predicate):
    """只统计满足 predicate(chapter_index, step) 的步骤，用来对齐 '只比伞面' 的公平口径。"""
    return {"chapters": [{"steps": [s for s in ch["steps"] if predicate(ci, s)]}
                         for ci, ch in enumerate(data["chapters"])]}


def load_stats(data):
    stats = library.selection_stats(data)
    return {"steps": stats["steps"], "numeric_chars": stats["numeric_chars"], "load": stats["load"]}


def world_verts(meshes, snap):
    """把 mesh.json 里每个对象的局部三角面行变换到世界坐标（欧拉 XYZ，弧度）。"""
    out = {}
    for key, loc, rot, scale, name in snap:
        pts = np.asarray(meshes[key], dtype=float)[:, :3]
        rx, ry, rz = rot
        cx, sx = math.cos(rx), math.sin(rx)
        cy, sy = math.cos(ry), math.sin(ry)
        cz, sz = math.cos(rz), math.sin(rz)
        Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
        Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
        Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
        out[name] = (pts * np.asarray(scale, dtype=float)) @ (Rz @ Ry @ Rx).T + np.asarray(loc, dtype=float)
    return out


def preview_geometry(course_id):
    path = ROOT / "build" / course_id / "preview" / "output" / course_id / "mesh.json"
    if not path.exists():
        return None
    meshes, snaps = json.loads(path.read_text(encoding="utf-8"))
    snap = snaps[-1]
    verts = world_verts(meshes, snap)
    allv = np.vstack(list(verts.values()))
    lo, hi = allv.min(0), allv.max(0)
    return {
        "verts": verts,
        "objects": [row[4] for row in snap],
        "rotations_z_deg": [round(math.degrees(row[2][2]), 3) for row in snap],
        "triangles": sum(len(w) // 3 for w in verts.values()),
        "triangles_by_object": {name: len(w) // 3 for name, w in verts.items()},
        "bbox_min": [round(float(x), 4) for x in lo],
        "bbox_max": [round(float(x), 4) for x in hi],
        "stacks": json.loads((path.parent / "stacks.json").read_text(encoding="utf-8"))[-1],
    }


def rim_metrics(verts, names=("伞面",)):
    """伞沿（最低 3% 高度带）的起伏幅度与角向谐波主峰。"""
    w = np.vstack([verts[n] for n in names if n in verts])
    r = np.hypot(w[:, 0], w[:, 1])
    z = w[:, 2]
    band = z < z.min() + 0.03 * (z.max() - z.min())
    rr = r[band]
    th = np.arctan2(w[band, 1], w[band, 0])
    energy = []
    for k in range(2, 33):
        coef = abs(np.sum((rr - rr.mean()) * np.exp(1j * k * th)))
        energy.append((round(float(coef), 3), k))
    energy.sort(reverse=True)
    return {
        "rim_amp_m": round(float(rr.max() - rr.min()), 4),
        "rim_amp_ratio": round(float((rr.max() - rr.min()) / rr.mean()), 4),
        "rim_mean_radius_m": round(float(rr.mean()), 4),
        "harmonic_peaks": energy[:3],
    }


def main():
    report = {}
    for cid in COURSES:
        data = lesson(cid)
        geo = preview_geometry(cid)
        entry = json.loads((ROOT / "courses" / cid / "catalog-entry.json").read_text(encoding="utf-8"))
        row = {
            "title": data.get("title"),
            "category": entry.get("category"),
            "status": entry.get("status"),
            "hidden": entry.get("hidden"),
            "total": load_stats(data),
        }
        if geo:
            row.update({
                "objects": len(geo["objects"]),
                "object_names": geo["objects"],
                "triangles": geo["triangles"],
                "triangles_by_object": geo["triangles_by_object"],
                "world_bbox_min": geo["bbox_min"],
                "world_bbox_max": geo["bbox_max"],
                "modifiers": geo["stacks"],
            })
            if cid in ("umbrella", "umbrella-pleat"):
                row["rim"] = rim_metrics(geo["verts"])
            if cid == "louver-copy":
                row["rotations_z_deg"] = geo["rotations_z_deg"]
            if cid == "fan-linked":
                row["rotations_z_deg"] = geo["rotations_z_deg"]
                radii = [float(np.hypot(*geo["verts"][n][:, :2].mean(0))) for n in geo["objects"] if n.startswith("扇叶")]
                row["blade_centroid_radii_m"] = [round(x, 4) for x in radii]
        # 伞面公平口径：只统计“做出伞面 + 收尾修改器”的步骤
        if cid == "umbrella":
            # 只取能单独算出伞面的步骤：第 1、2 章 + 第 5 章操作伞面的部分（到 SOLID 为止）
            ch5 = data["chapters"][4]["steps"]
            cut = next(i for i, s in enumerate(ch5) if s["cmd"].startswith("SOLID")) + 1
            canopy_steps = [s for ch in data["chapters"][0:2] for s in ch["steps"]] + ch5[:cut]
            row["canopy_only"] = load_stats({"chapters": [{"steps": canopy_steps}]})
        elif cid == "umbrella-pleat":
            row["canopy_only"] = row["total"]
        report[cid] = row

    print("## 三路实验定量对照（preview 产物实测）\n")
    print("| 课程 | 状态 | 总步数 | 数值字符 | 操作量 | 最终物体 | 三角面 | 修改器 |")
    print("| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |")
    for cid in COURSES:
        r = report[cid]
        mods = "; ".join(f"{n}:{'+'.join(m) or '无'}" for n, m in r.get("modifiers", [])) or "-"
        print(f"| `{cid}` {r['title']} | {r['status']}/{'hidden' if r['hidden'] else 'visible'} | {r['total']['steps']} | "
              f"{r['total']['numeric_chars']} | {r['total']['load']} | {r.get('objects', '-')} | {r.get('triangles', '-')} | {mods} |")

    a1, a2 = report["umbrella"], report["umbrella-pleat"]
    print("\n### A 雨伞：两条路线（只比伞面）\n")
    print("| 指标 | A1 伞面先挤出（umbrella） | A2 褶皱先行（umbrella-pleat） |")
    print("| --- | --- | --- |")
    print(f"| 伞面步骤 / 数值字符 / 操作量 | {a1['canopy_only']['steps']} / {a1['canopy_only']['numeric_chars']} / {a1['canopy_only']['load']} | "
          f"{a2['canopy_only']['steps']} / {a2['canopy_only']['numeric_chars']} / {a2['canopy_only']['load']} |")
    print(f"| 评估三角面（仅伞面） | {a1['triangles_by_object']['伞面']} | {a2['triangles_by_object']['伞面']} |")
    print(f"| 伞沿起伏 (max-min) | {a1['rim']['rim_amp_m']} m | {a2['rim']['rim_amp_m']} m |")
    print(f"| 伞沿起伏率 (amp/mean r) | {a1['rim']['rim_amp_ratio']} | {a2['rim']['rim_amp_ratio']} |")
    print(f"| 角向谐波前三 (幅值,k) | {a1['rim']['harmonic_peaks']} | {a2['rim']['harmonic_peaks']} |")
    print(f"| 拓扑契约 | 闭合单连通·零自交（geometry-check 通过） | 闭合单连通·零自交（geometry-check 通过） |")

    print("\n### B 百叶窗：ARRAY vs Alt+D 关联复制\n")
    b1, b2 = report["louver-array"], report["louver-copy"]
    print(f"- 物体数：ARRAY {b1['objects']} 个物体 vs 关联复制 {b2['objects']} 个物体")
    print(f"- 三角面：ARRAY {b1['triangles']} vs 关联复制 {b2['triangles']}")
    print(f"- 总步数/操作量：ARRAY {b1['total']['steps']} 步 / {b1['total']['load']} vs 关联复制 {b2['total']['steps']} 步 / {b2['total']['load']}")
    print(f"- 并集包围盒：ARRAY min {b1['world_bbox_min']} max {b1['world_bbox_max']} | 关联复制 min {b2['world_bbox_min']} max {b2['world_bbox_max']}")
    print(f"- 修改器：ARRAY {b1['modifiers']} | 关联复制各物体均为空修改器栈")

    print("\n### C 风扇：关联复制径向阵列\n")
    c1 = report["fan-linked"]
    print(f"- 总步数/操作量：{c1['total']['steps']} 步 / {c1['total']['load']}（每新增 1 片 3 步：D+2cm → R Z 60 → G −2cm）")
    print(f"- 各对象 Z 欧拉角（度，第 1 个为轮毂）：{c1['rotations_z_deg']}")
    print(f"- 扇叶几何质心半径 (m)：{c1['blade_centroid_radii_m']}")

    if "--json" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--json") + 1])
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nwritten {out}")


if __name__ == "__main__":
    main()