#!/usr/bin/env python3
"""三路袜子/靴子建模实验的定量对照（只读课程 JSON 与探针产物，不启动 Blender）。

用法：
    python3 studio.py preview sock-loop            # 路线 A 预览产物
    python3 studio.py preview boot-sole            # 路线 B 预览产物
    blender -b build/sock-loop/preview/output/sock-loop/model.blend --python courses/sock-loop/tools/mesh_quality_probe.py -- build/probe/quality-sock-loop.json
    blender -b build/boot-sole/preview/output/boot-sole/model.blend --python courses/sock-loop/tools/mesh_quality_probe.py -- build/probe/quality-boot-sole.json
    blender -b build/sock-loop/preview/output/sock-loop/model.blend --python courses/sock-loop/tools/route_c_probe.py -- build/probe
    python3 courses/sock-loop/tools/compare_routes.py               # 打印 Markdown 对照表
    python3 courses/sock-loop/tools/compare_routes.py --json build/sock-boots-compare.json

口径复用 scripts/course_library.py 的 numeric_input_chars / 操作量 = 步数 + 数值输入字符数。
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import course_library as library  # noqa: E402

PROBE = ROOT / "build" / "probe"


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def course_row(course_id, label):
    path = ROOT / "courses" / course_id / f"{course_id}.json"
    data = load_json(path)
    stats = library.selection_stats(data)
    quality = load_json(PROBE / f"quality-{course_id}.json")
    rows = []
    for name, item in sorted(quality.items()):
        base, ev = item["base"], item["evaluated"]
        rows.append(dict(name=name, verts=base["verts"], faces=base["faces"], quads=base["quads"],
                         ngons=base["ngons"], boundary_edges=base["boundary_edges"],
                         nonmanifold_edges=base["nonmanifold_edges"], degenerate_faces=base["degenerate_faces"],
                         euler=base["euler"], eval_tris=ev["tris"], self_intersections=ev["self_intersection_pairs"],
                         bbox_min=ev["bbox_min"], bbox_max=ev["bbox_max"], volume=ev["volume_m3"],
                         modifiers=item["modifiers"], materials=[m for m in item["materials"] if m and m != "未指定"]))
    mats = []
    mods = []
    for r in rows:
        for m in r["materials"]:
            if m not in mats:
                mats.append(m)
        for m in r["modifiers"]:
            if m not in mods:
                mods.append(m)
    return dict(
        id=course_id, label=label, kind="course", chapters=len(data["chapters"]), steps=stats["steps"],
        numeric_chars=stats["numeric_chars"], load=stats["load"],
        objects=len(rows), verts=sum(r["verts"] for r in rows), faces=sum(r["faces"] for r in rows),
        quads=sum(r["quads"] for r in rows), ngons=sum(r["ngons"] for r in rows),
        boundary_edges=sum(r["boundary_edges"] for r in rows),
        nonmanifold_edges=sum(r["nonmanifold_edges"] for r in rows),
        degenerate_faces=sum(r["degenerate_faces"] for r in rows),
        eval_tris=sum(r["eval_tris"] for r in rows),
        self_intersections=sum(r["self_intersections"] for r in rows),
        modifiers=mods, materials=mats, per_object=rows,
    )


def route_c_row():
    report = load_json(PROBE / "route_c_report.json")
    base = report["route_a_base"]
    shell = report["route_c_shell"]
    ev = report["route_a_evaluated"]
    return dict(
        id="route-c-probe", label="C 人体衍生（探针）", kind="probe",
        steps=None, numeric_chars=None, load=None,
        objects=2, verts=shell["verts"], faces=shell["faces"], quads=shell["quads"], ngons=shell["ngons"],
        boundary_edges=shell["boundary_edges"], nonmanifold_edges=shell["nonmanifold_edges"],
        degenerate_faces=0, eval_tris=shell["tris"] + 2 * shell["quads"], self_intersections=None,
        modifiers=[], materials=[],
        leg_source=report["leg_source"], ease_m=report["ease_m"],
        fit=report["fit_route_c"], bend=report["bend"], engine_gaps=report["engine_gaps"],
        route_a_leg_proxy_source=base, route_c_shell_without_solidify=True,
    )


def bend_penetration(rows, route, angle):
    for r in rows:
        if r["route"] == route and r["angle"] == angle:
            return r
    return None


def build_report():
    a = course_row("sock-loop", "A 袜子·连续边环挤出")
    b = course_row("boot-sole", "B 靴子·鞋底轮廓生长 + 分件")
    c = route_c_row()
    return dict(routes=[a, b, c], baseline=load_json(ROOT / "courses/sock-loop/baseline.json"))


def fmt(v, dash="—"):
    return dash if v is None else f"{v:,}" if isinstance(v, int) else str(v)


def markdown(report):
    a, b, c = report["routes"]
    lines = []
    lines.append("| 指标 | A 袜子 `sock-loop` | B 靴子 `boot-sole` | C 人体衍生 `route-c-probe` |")
    lines.append("| --- | ---: | ---: | ---: |")
    lines.append(f"| 运行方式 | 课程 JSON 原生重放 | 课程 JSON 原生重放 | 引擎外 Blender 探针 |")
    lines.append(f"| 章节 / 步数 | {a['chapters']} / {fmt(a['steps'])} | {b['chapters']} / {fmt(b['steps'])} | —（脚本 1 步：复制 1 次 + 法线偏移 1 次） |")
    lines.append(f"| 数值输入字符 | {fmt(a['numeric_chars'])} | {fmt(b['numeric_chars'])} | — |")
    lines.append(f"| 操作量（步数+数值字符） | {fmt(a['load'])} | {fmt(b['load'])} | — |")
    lines.append(f"| 物体数 | {a['objects']} | {b['objects']} | {c['objects']}（腿 + 袜壳） |")
    lines.append(f"| 基础网格 顶点 / 面 | {a['verts']} / {a['faces']} | {b['verts']} / {b['faces']} | {c['verts']} / {c['faces']} |")
    lines.append(f"| ├ 四边面 / n-gon | {a['quads']} / {a['ngons']} | {b['quads']} / {b['ngons']} | {c['quads']} / {c['ngons']} |")
    lines.append(f"| 修改器后三角面 | {a['eval_tris']:,} | {b['eval_tris']:,} | {c['eval_tris']:,}（仅 1 级细分，未实体化） |")
    lines.append(f"| 非流形边 | {a['nonmanifold_edges']} | {b['nonmanifold_edges']} | {c['nonmanifold_edges']} |")
    lines.append(f"| 开口边界边 | {a['boundary_edges']}（袜口） | {b['boundary_edges']} | {c['boundary_edges']}（袜口 + 脚底切口） |")
    lines.append(f"| 退化面 | {a['degenerate_faces']} | {b['degenerate_faces']} | {c['degenerate_faces']} |")
    lines.append(f"| 自相交（修改器后） | {a['self_intersections']} | {b['self_intersections']} | 需实体化后再测 |")
    lines.append(f"| 修改器栈 | {' / '.join(a['modifiers'])} | {' / '.join(b['modifiers'])} | 无（探针中直接偏移，课程里需再 SOLID） |")
    lines.append(f"| 材质槽 | {len(a['materials'])}：{', '.join(a['materials'])} | {len(b['materials'])}：{', '.join(b['materials'])} | 无 |")
    lines.append("")
    lines.append("### 脚踝弯曲测试（把 z<0.078 部分绕踝轴 (0.085, 0.022, 0.078) 旋转，测袜面顶点到腿面的有符号距离）")
    lines.append("")
    lines.append("| 角度 | A 袜子 穿入顶点 / 最深 (mm) | C 袜壳 穿入顶点 / 最深 (mm) |")
    lines.append("| ---: | ---: | ---: |")
    for ang in (0, 15, -15, 30, -30):
        ra = bend_penetration(c["bend"], "A", ang)
        rc = bend_penetration(c["bend"], "C", ang)
        lines.append(f"| {ang:+d}° | {ra['inside']} / {abs(min(0.0, ra['min_signed'])) * 1000:.2f} | {rc['inside']} / {abs(min(0.0, rc['min_signed'])) * 1000:.2f} |")
    lines.append("")
    lines.append(f"> A 袜子是 2 层壳（SUBSURF + SOLIDIFY 0.002 m），内壁贴近腿面，所以静止时也有个别顶点在 0.25 mm 量级擦入；"
                 f"C 袜壳是单层、沿腿面法线整体外偏 {c['ease_m'] * 1000:.1f} mm（贴合误差 {c['fit']['min_signed'] * 1000:.2f}–{c['fit']['max_signed'] * 1000:.2f} mm）。"
                 "两条路线在 −15°/−30°（脚尖上抬方向）都会在踝前褶皱处穿进腿面，因为两者都没有权重/矫正变形可分配。")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", help="把完整对照写为 JSON")
    args = ap.parse_args()
    report = build_report()
    text = markdown(report)
    print(text)
    if args.json:
        path = Path(args.json)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nwrote {path}")


if __name__ == "__main__":
    main()