# -*- coding: utf-8 -*-
"""Compose the R0 unified acceptance JSON from round-2 artifacts.

R0 = current Motion Studio self-built baseline (sock-loop + boot-sole courses,
Anny real body, E5-D sock/shaft, route D wearable walk).  No new metric is
invented here: every number is copied from a round-2 report JSON that lives in
the ignored ``build/round2`` + ``build/probe`` tree.

Usage:
  python3 workbench/r-experiments/build_r0_baseline.py \
      --round2 build/round2 --probe build/probe --out build/round3/r0-baseline.json
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def course_topology(probe_dir, name):
    d = load(Path(probe_dir) / f"quality-{name}.json")
    agg = dict(verts=0, faces=0, quads=0, tris=0, ngons=0, nonmanifold_edges=0,
               boundary_edges=0, degenerate_faces=0, eval_tris=0, self_intersection_pairs=0)
    objects = {}
    for k, v in d.items():
        b, e = v["base"], v["evaluated"]
        objects[k] = dict(verts=b["verts"], faces=b["faces"], quads=b["quads"],
                          ngons=b["ngons"], eval_tris=e["tris"],
                          self_intersection_pairs=e["self_intersection_pairs"])
        agg["verts"] += b["verts"]; agg["faces"] += b["faces"]; agg["quads"] += b["quads"]
        agg["tris"] += b["tris"]; agg["ngons"] += b["ngons"]
        agg["nonmanifold_edges"] += b["nonmanifold_edges"]
        agg["boundary_edges"] += b["boundary_edges"]
        agg["degenerate_faces"] += b["degenerate_faces"]
        agg["eval_tris"] += e["tris"]
        agg["self_intersection_pairs"] += e["self_intersection_pairs"]
    agg["quad_ratio"] = round(agg["quads"] / agg["faces"], 4) if agg["faces"] else None
    return agg, objects


def uv_control(round2, kind):
    """C-route uv_experiment smart-project control numbers (course meshes have no UV layer)."""
    docs = load(Path(round2) / "route-c" / f"{kind}.json")
    out = []
    for obj in docs["objects"]:
        sm = obj["smart"]
        out.append(dict(
            object=obj["object"],
            islands=sm["islands"],
            overlap_area_ratio=round(sm["overlap_area_ratio"], 8),
            flipped_ratio=sm["flipped_ratio"],
            stretch_p95=sm.get("stretch_ratio", {}).get("95"),
            density_px_per_m_median_2k=sm.get("texel_density_px_per_m", {}).get("50")
            if isinstance(sm.get("texel_density_px_per_m"), dict) else None,
        ))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round2", default="build/round2")
    ap.add_argument("--probe", default="build/probe")
    ap.add_argument("--out", default="build/round3/r0-baseline.json")
    a = ap.parse_args()
    r2, probe = Path(a.round2), Path(a.probe)

    sock_topo, sock_objs = course_topology(probe, "sock-loop")
    boot_topo, boot_objs = course_topology(probe, "boot-sole")
    route_opt = load(r2 / "route-a" / "route_opt_report.json")
    foot_last = load(r2 / "route-b" / "foot_last_report.json")
    d = load(r2 / "route-d" / "report.json")
    wt = d["worst_table"]

    def worst(key):
        if key not in wt:
            return None
        w = wt[key]
        return dict(frame=w["worst_depth"]["frame"],
                    intersections=w["worst_depth"]["intersections"],
                    depth_mm=w["worst_depth"]["depth_mm"])

    total = dict(
        verts=sock_topo["verts"] + boot_topo["verts"],
        faces=sock_topo["faces"] + boot_topo["faces"],
        quads=sock_topo["quads"] + boot_topo["quads"],
        tris=sock_topo["tris"] + boot_topo["tris"],
        ngons=sock_topo["ngons"] + boot_topo["ngons"],
        nonmanifold_edges=sock_topo["nonmanifold_edges"] + boot_topo["nonmanifold_edges"],
        degenerate_faces=sock_topo["degenerate_faces"] + boot_topo["degenerate_faces"],
        boundary_edges=sock_topo["boundary_edges"] + boot_topo["boundary_edges"],
        eval_tris=sock_topo["eval_tris"] + boot_topo["eval_tris"],
        self_intersection_pairs=sock_topo["self_intersection_pairs"] + boot_topo["self_intersection_pairs"],
    )
    total["quad_ratio"] = round(total["quads"] / total["faces"], 4)

    doc = {
        "schema": "r-acceptance/v1",
        "route": "R0",
        "route_name": "Motion Studio 自研基线（sock-loop 59 步 + boot-sole 117 步 + skirt 85 步 + Anny 真实人体 + E5-D 袜/靴筒 + D 套装行走）",
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source_artifacts": [
            "build/probe/quality-sock-loop.json", "build/probe/quality-boot-sole.json",
            "build/round2/route-a/route_opt_report.json", "build/round2/route-b/foot_last_report.json",
            "build/round2/route-c/{sock,boot}.json", "build/round2/route-c/anny-collision-report.json",
            "build/round2/route-d/report.json",
        ],
        "tool": {
            "engine": "Motion Studio 课程引擎（Blender 5.2.5 /home/user/bin/blender 原生重放）",
            "automation": "全部由 studio.py / native_replay.py / 探针脚本自动执行",
            "api_cost_usd": 0.0,
            "man_interventions": 0,
        },
        "character": {
            "archetype": "尚无单一可编辑二次元 JK 少女角色；当前是分件资产 + Anny 写实人体 + 课程产物",
            "target_match": "partial: 服饰部件与装配可行，角色整体（头发/五官/上衣/全套可编辑角色）缺失",
            "assets": {
                "sock_course_steps": 59, "boot_course_steps": 117, "skirt_course_steps": 85,
                "anny_body": "13,718 v / 13,710 quads / 104 bones（参考数据不入库）",
            },
        },
        "outputs": {
            "editable_mesh": True,
            "editability_note": "课程产物由可编辑 JSON 步骤驱动（改步重放）；非单角色编辑器，无头发/五官/服装统一编辑面",
            "files": "build/sock-loop/preview/output/sock-loop/model.blend; build/boot-sole/preview/output/boot-sole/model.blend",
        },
        "topology": {
            "base": {
                "verts": total["verts"], "faces": total["faces"], "tris": total["tris"],
                "quads": total["quads"], "ngons": total["ngons"], "quad_ratio": total["quad_ratio"],
                "nonmanifold_edges": total["nonmanifold_edges"], "boundary_edges": total["boundary_edges"],
                "degenerate_faces": total["degenerate_faces"],
            },
            "evaluated": {
                "tris": total["eval_tris"],
                "self_intersection_pairs": total["self_intersection_pairs"],
            },
            "scope_note": "sock-loop + boot-sole 课程产物合计（不含裙与 Anny 人体；Anny 为 13,718 v / 13,710 quads 参考数据，不入库）",
            "courses": {"sock_loop": sock_topo, "boot_sole": boot_topo},
            "objects": {"sock": sock_objs, "boot": boot_objs},
        },
        "uv": {
            "uv_layer": None,
            "islands": None,
            "overlap_area_ratio": None,
            "flipped_fraction": None,
            "stretch_p95": None,
            "density_px_per_m_median": None,
            "note": "课程产物本身无 UV 层；以下为 C 路 uv_experiment 的 smart-project 2K 对照（非资产自带 UV）",
            "control_smart_2k_sock": uv_control(r2, "sock"),
            "control_smart_2k_boot": uv_control(r2, "boot"),
        },
        "skin_weights": {
            "armature_bones": 104,
            "vertices": None,
            "unweighted_vertices": None,
            "max_influences": None,
            "mean_influences": None,
            "over4_fraction": None,
            "weight_sum_min": None,
            "weight_sum_max": None,
            "scheme": "E5-D 姿态优化 DQS + 局部平滑 k=4；E0–E3 对照见 docs/SOCKBOOT-RELIABILITY.md",
            "note": "R4 统一口径（bpy 骨名组统计）本轮未对 R0 重算；权重与逐姿态数字以 C 路 anny-collision-report.json 为准",
        },
        "post_gen_editability": {
            "objects": "per-course component objects（袜 1 件 / 靴 4 件）",
            "shape_keys": 0,
            "armature_bones": 104,
            "uv_layers": 0,
            "notes": "课程 JSON 步骤可改可重放（非单一角色编辑器）；无头发/五官/上衣",
        },
        "pose_test": {
            "walk_frames": 12,
            "angles": d["walk"].get("angles"),
            "foot_bone_head_max_displacement_m": d["walk"].get("foot_head_max_displacement_m"),
            "render_views": 9,
            "note": "骨盆固定、仅右腿有靴袜；见 docs/SOCKBOOT-WEARABLE-SET.md",
        },
        "three_layer_penetration": {
            "human_sock": worst("body_sock"),
            "sock_boot": worst("body_b_foot_sock") or worst("boot_shaft_b_sole"),
            "boot_self_intersection": worst("self_b_upper"),
            "human_skirt": worst("body_skirt_main"),
            "human_boot_upper": worst("body_b_upper"),
            "sock_boot_interface_shaft_vs_b_upper": worst("boot_shaft_b_upper"),
            "note": "逐对最坏帧来自 D 路 report.json worst_table（精确三角谓词）；E5-D 袜/靴筒自身为 0，靴筒与 B 鞋面踝接口 1171 对未清",
        },
        "timing_s": {
            "route_b_foot_last_pipeline_s": foot_last.get("elapsed_s"),
            "route_d_wearable_walk_s": d.get("elapsed_s"),
        },
        "timing_notes": "人类 authored 教学步数：袜 59 / 靴 117 / 裙 85（非自动生成耗时）",
        "license": {
            "repo": "MIT",
            "anny_code": "Apache-2.0 (NAVER Corp.)",
            "anny_assets": "CC0 1.0",
            "course_assets": "本仓库 MIT",
        },
        "limitations": [
            "没有单一可编辑二次元 JK 少女角色：缺头发、五官、上衣与统一绑定。",
            "课程产物无 UV；UV 只有 smart-project 对照值。",
            "D 路套装存在已知未清穿模（靴筒–B 鞋面踝接口 1171 对、人体–B 鞋面 147 对/14.36 mm）。",
            "sock_loop 59 步 / boot_sole 117 步是教学步骤，不是自动生成；boot 未达 80–100 目标。",
        ],
    }
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("R0_BASELINE_OK", out)
    print("TOTAL", json.dumps(total))


if __name__ == "__main__":
    main()