#!/usr/bin/env python3
"""Phase A layout facts collector for Blender AI Motion Studio.

Commands:
  collect       Build LayoutSpec facts + golden-frame baseline JSON.
  measure-web   Measure a running player page at 1440/900/500px via Playwright.
  check         Validate an existing baseline JSON against current facts.

The collector imports Pillow/theme only for the share golden hashes and never
imports Blender or renders a course. Master-video golden hashes come from real
``studio.py frames`` output recorded in a manifest (see docs/RENDER-PLAN.md).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import render_plan  # noqa: E402

NOTO_REGULAR = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
NOTO_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
DEFAULT_BASE = ROOT / "tests" / "render_plan_phase_a_baseline.json"

MASTER_REGIONS = {
    "model_viewport": {
        "rect": [0, 0, 960, 810], "priority": "P0", "overflow": "clip",
        "content": "三维模型舞台（片头 hero 与步骤视角共用 960×810 视口）",
        "min_size": [480, 405],
        "notes": "cut.py:50 canvas.paste(im,(480,0)); cut.py:61 viewport(); hero/步骤复用",
    },
    "lesson_panel": {
        "rect": [960, 0, 480, 810], "priority": "P0", "overflow": "clip",
        "content": "右侧教学面板整体（底色、标题、进度、步骤标题、按键行、提示）",
        "min_size": [320, 540], "font_size": 39,
        "notes": "cut.py:66 box(960,0,480,810,panel)",
    },
    "op_hud": {
        "rect": [22, 64, 268, 88], "priority": "P1", "overflow": "shrink",
        "content": "视口内操作卡（当前键、操作标题、状态提示）", "min_size": [220, 64],
        "font_size": 30,
        "notes": "op_hud.py:35 x,y,w,h=22,64,268,88；_fit 最小 11px",
    },
    "hero_title": {
        "rect": [76, 209, 540, 120], "priority": "P1", "overflow": "shrink",
        "content": "片头课程主标题", "min_size": [320, 64], "font_size": 115,
        "notes": "cut.py:55 tx(76,314+y,title,min(115,540//len(title)))",
    },
    "step_title": {
        "rect": [1000, 170, 400, 62], "priority": "P1", "overflow": "shrink",
        "content": "当前步骤标题", "min_size": [280, 48], "font_size": 39,
        "notes": "cut.py:72 tx(1000,201,st['title'],39)",
    },
    "key_rows": {
        "rect": [1001, 287, 371, 400], "priority": "P1", "overflow": "shrink",
        "content": "按键行与右侧提示（行距 108，最多按实际按键数扩展）",
        "min_size": [300, 76], "font_size": 34,
        "notes": "cut.py:75-89 y=322+j*108；按键块 151×76，键字号≤34，标签字号≤23；未限制最大行数",
    },
    "panel_header": {
        "rect": [1002, 67, 394, 36], "priority": "P2", "overflow": "shrink",
        "content": "课程/章节名（左）与进度 01/35（右）", "min_size": [260, 24], "font_size": 19,
        "notes": "cut.py:68-69 y=85 字号19；右侧右对齐 x=1396",
    },
    "progress_rule": {
        "rect": [1002, 119, 394, 3], "priority": "P3", "overflow": "clip",
        "content": "进度条底轨与进度填充", "min_size": [100, 3],
        "notes": "cut.py:70-71 box(1002,119,394,3); 进度填充 394×(i+f/FPS/lengths[i])/len(S)",
    },
    "hero_subtitle": {
        "rect": [82, 411, 600, 48], "priority": "P2", "overflow": "shrink",
        "content": "片头副标题 / 片尾结束语", "min_size": [280, 36], "font_size": 38,
        "notes": "cut.py:56 y=435+y 字号38",
    },
    "hero_hint": {
        "rect": [84, 502, 600, 34], "priority": "P3", "overflow": "shrink",
        "content": "片头操作引导 / 片尾总结", "min_size": [200, 24], "font_size": 22,
        "notes": "cut.py:57 y=519 字号22",
    },
    "hero_meta": {
        "rect": [82, 156, 560, 34], "priority": "P3", "overflow": "shrink",
        "content": "片头眉题（BLENDER / 建模练习 / 编号）", "min_size": [200, 24], "font_size": 22,
        "notes": "cut.py:54 y=173 字号22",
    },
    "hero_footer": {
        "rect": [84, 677, 600, 34], "priority": "P3", "overflow": "shrink",
        "content": "步数说明 / 材质说明", "min_size": [200, 24], "font_size": 19,
        "notes": "cut.py:58 y=694 字号19",
    },
    "hero_mark": {
        "rect": [82, 124, 42, 5], "priority": "P3", "overflow": "clip",
        "content": "片头主色短横线装饰", "min_size": [24, 3],
        "notes": "cut.py:53 box(82,124,42,5,aqua)",
    },
    "operator_overlay": {
        "rect": [30, 150, 500, 587], "priority": "P1", "overflow": "clip",
        "content": "操作弹窗（添加菜单/应用/圆环参数/搜索 Checker）",
        "min_size": [220, 96],
        "notes": "cut.py:119-161 五个分支各自硬编码矩形，无统一容器或优先级表",
    },
}


def master_video_spec():
    return {
        "schema": render_plan.SCHEMA,
        "id": "master-video-1440x810",
        "surface": "master_video",
        "canvas": {"w": 1440, "h": 810},
        "theme": "lesson.meta.json theme (default studio)",
        "source": "engine/cut.py, engine/op_hud.py",
        "notes": "16:9 主视频；片头/片尾与步骤画面共用同一画布。字体随主题 token 与安全字体回落变化。",
        "regions": MASTER_REGIONS,
    }


def _compact_metrics(k=1.0):
    return dict(
        k=k, pad=round(12 * k), title_h=round(34 * k), gap=round(8 * k),
        cap_h=round(42 * k), gap2=round(6 * k), hint_h=round(22 * k), bottom=round(8 * k),
    )


def share_compact_spec(width=480):
    m = _compact_metrics(width / 480)
    stage_h = round(width * 810 / 960)
    y = stage_h
    title_y = y + m["pad"]
    keys_y = title_y + m["title_h"] + m["gap"]
    hint_y = keys_y + m["cap_h"] + m["gap2"]
    regions = {
        "stage": {
            "rect": [0, 0, width, stage_h], "priority": "P0", "overflow": "clip",
            "content": "主视频 960×810 视口裁切缩放的模型舞台",
            "min_size": [round(width / 2), round(stage_h / 2)],
            "notes": "share.py:193 _stage_frames ffmpeg crop=960:810:0:0；有意复用主视频舞台",
        },
        "title_row": {
            "rect": [m["pad"], title_y, width - 2 * m["pad"], m["title_h"]],
            "priority": "P1", "overflow": "shrink",
            "content": "课程标题（左）+ 步骤计数 xx / N（右）",
            "min_size": [round(width * 0.5), round(m["title_h"] * 0.6)],
            "font_size": 22 * m["k"],
            "notes": "share.py:98-107；标题字号 22k 循环缩到 8k；计数 16k 固定",
        },
        "key_row": {
            "rect": [m["pad"], keys_y, width - 2 * m["pad"], m["cap_h"]],
            "priority": "P1", "overflow": "shrink",
            "content": "按键胶囊行（活跃/已完成/下一步状态）",
            "min_size": [round(width * 0.5), round(m["cap_h"] * 0.7)],
            "font_size": 18 * m["k"],
            "notes": "share.py:109-133；字号 18k 缩到 11k；总宽≤width-2pad；圆角 KEY_RADIUS*2/3*k",
        },
        "hint_row": {
            "rect": [m["pad"], hint_y, width - 2 * m["pad"], m["hint_h"]],
            "priority": "P2", "overflow": "shrink",
            "content": "当前活跃按键对应的操作提示（AQUA）",
            "min_size": [round(width * 0.4), round(m["hint_h"] * 0.55)],
            "font_size": 16 * m["k"],
            "notes": "share.py:135-140；字号 16k 缩到 10k；活跃提示缺失时为空白",
        },
    }
    return {
        "schema": render_plan.SCHEMA,
        "id": "share-compact-480",
        "surface": "share_compact",
        "canvas": {"w": width, "h": stage_h + 132},
        "theme": "lesson.meta.json theme (default studio)",
        "source": "engine/share.py compact_frame()/compact_geometry()",
        "notes": "GIF/WebP 紧凑卡：舞台在上，标题/按键/提示三段竖排在 132px 条带内。",
        "regions": regions,
    }


def share_vertical_spec():
    width, height = 1080, 1920
    stage_top, stage_h = 236, round(810 * 1080 / 960)
    title_y = stage_top + stage_h
    keys_y = title_y + 128
    regions = {
        "stage": {
            "rect": [0, stage_top, width, stage_h], "priority": "P0", "overflow": "clip",
            "content": "主视频裁切舞台（1080×911）", "min_size": [540, round(stage_h / 2)],
            "notes": "share.py:159-160 stage_top=236；960:810 裁切后缩放到 1080 宽",
        },
        "header_title": {
            "rect": [64, 139, 866, 52], "priority": "P2", "overflow": "shrink",
            "content": "课程标题 / 章节名（左）与步骤计数（右）", "min_size": [360, 36],
            "font_size": 32,
            "notes": "share.py:152-153 y=165；标题32、计数30，无溢出缩放",
        },
        "progress_bar": {
            "rect": [64, 200, 866, 6], "priority": "P3", "overflow": "clip",
            "content": "全片进度条", "min_size": [240, 6],
            "notes": "share.py:154-157 rounded_rectangle(...,6, fill=...)",
        },
        "step_title": {
            "rect": [64, 1178, 866, 72], "priority": "P1", "overflow": "shrink",
            "content": "当前步骤标题", "min_size": [320, 48], "font_size": 68,
            "notes": "share.py:161-165 y=stage_bottom+62=1209；字号 68 缩到 40；单行",
        },
        "key_grid": {
            "rect": [64, 1275, 866, 250], "priority": "P1", "overflow": "wrap",
            "content": "按键胶囊网格（每行最多 usable=866，超出换行，行高96间距18）",
            "min_size": [360, 96], "font_size": 44,
            "notes": "share.py:168-182；单键宽 max(100.8, textwidth+40)；未限制最大行数，行数多时会逼近页脚",
        },
        "active_hint": {
            "rect": [64, 1545, 866, 56], "priority": "P2", "overflow": "shrink",
            "content": "当前活跃按键提示", "min_size": [320, 36], "font_size": 46,
            "notes": "share.py:183-188 y=keys_end+42；字号 46 缩到 28；位置随按键行数动态下移",
        },
        "footer": {
            "rect": [64, 1596, 866, 28], "priority": "P3", "overflow": "clip",
            "content": "固定页脚说明：材质为效果预览 · 工程保留白模", "min_size": [260, 24],
            "font_size": 28,
            "notes": "share.py:189 d.text((left,1610), ...)；与动态提示区无碰撞检测",
        },
    }
    return {
        "schema": render_plan.SCHEMA,
        "id": "share-vertical-1080x1920",
        "surface": "share_vertical",
        "canvas": {"w": width, "h": height},
        "theme": "lesson.meta.json theme (default studio)",
        "source": "engine/share.py vertical_frame()",
        "notes": "9:16 竖屏：舞台 + 步骤标题 + 可换行按键 + 提示 + 固定页脚。",
        "regions": regions,
    }


WEB_SELECTORS = [
    "header", "main", ".pair", ".pair section", ".bar", ".demo", "#v", ".stage", "#model",
    "#scrub", ".controls", "aside", "footer", ".settings-toggle", "#jump", "#progress", "h1",
]


def _style_subset(style):
    return {k: style[k] for k in ("display", "fontSize", "lineHeight", "gridTemplateColumns")
            if k in style and style[k] is not None}


def web_player_spec(measure=None):
    """Desktop (1440) layout facts; responsive boxes at 900/500 live in metadata."""
    desktop = {}
    if measure and "1440" in measure:
        desktop = measure["1440"]["boxes"]

    def box_of(sel, index=0, fallback=(0, 0, 0, 0)):
        items = desktop.get(sel) or []
        if len(items) <= index or not items[index].get("box"):
            return list(fallback)
        b = items[index]["box"]
        return [round(b["x"], 2), round(b["y"], 2), round(b["width"], 2), round(b["height"], 2)]

    regions = {
        "header": {
            "rect": box_of("header", fallback=(43.2, 0, 1353.6, 82)), "priority": "P2",
            "overflow": "wrap", "content": "站点标题、课程标题、播放设置、步骤跳转、总进度",
            "min_size": [320, 44], "font_size": 22.05,
            "notes": "viewer.css: header{height:82px;gap:24px}; ≤950px 变 60px 并隐藏英文眉题",
        },
        "demo_video": {
            "rect": box_of("#v", fallback=(44.2, 133, 666.8, 375.1)), "priority": "P0",
            "overflow": "clip", "content": "操作演示视频（共享时间轴驱动）",
            "min_size": [240, 135],
            "notes": "viewer.css: .pair{grid-template-columns:1fr 1fr;gap:16px}; video aspect-ratio:16/9",
        },
        "model_stage": {
            "rect": box_of("#model", fallback=(729, 133, 666.8, 375.1)), "priority": "P0",
            "overflow": "clip", "content": "三维跟练视口（Canvas / Three.js）",
            "min_size": [240, 135],
            "notes": "viewer.css: .stage{aspect-ratio:16/9}; ≤950px 两列 stack 为单列",
        },
        "operation_bar": {
            "rect": box_of(".bar", fallback=(43.2, 82, 668.8, 51)), "priority": "P2",
            "overflow": "wrap", "content": "左：操作演示/时钟；右：自动聚焦/前/后/单独看/线框/复位",
            "min_size": [220, 36], "font_size": 15,
            "notes": "viewer.css: .bar{min-height:50px;padding-block:6px}; 按钮 flex-wrap",
        },
        "timeline_scrub": {
            "rect": box_of("#scrub", fallback=(43.2, 526.1, 1353.6, 16)), "priority": "P1",
            "overflow": "clip", "content": "共享时间轴（拖动/逐帧）", "min_size": [240, 16],
            "notes": "viewer.css: #scrub{width:100%;margin:17px 0}",
        },
        "transport_controls": {
            "rect": box_of(".controls", fallback=(43.2, 559.1, 1353.6, 42)), "priority": "P1",
            "overflow": "wrap", "content": "播放控制、速度、当前步骤、按键序列", "min_size": [320, 36],
            "font_size": 15,
            "notes": "viewer.css: .controls{display:flex;flex-wrap:wrap}",
        },
        "step_catalog": {
            "rect": box_of("aside", fallback=(43.2, 623.1, 1353.6, 78)), "priority": "P2",
            "overflow": "wrap", "content": "章节与步骤目录（横向滚动）", "min_size": [320, 60],
            "notes": "viewer.css: aside{display:flex;overflow:auto;margin:22px 0 12px}",
        },
        "footer": {
            "rect": box_of("footer", fallback=(43.2, 713.1, 1353.6, 26)), "priority": "P3",
            "overflow": "wrap", "content": "操作提示与免责声明", "min_size": [240, 24], "font_size": 15,
            "notes": "viewer.css: footer{line-height:2;margin-bottom:18px}",
        },
        "played_settings_panel": {
            "rect": [43.2, 185, 1353.6, 168], "priority": "P2", "overflow": "wrap",
            "content": "播放设置弹层（显示字号/高对比/隐藏提示/速度），默认 hidden",
            "min_size": [320, 120], "font_size": 15,
            "notes": "viewer.css: .settings grid auto-fit minmax(190px,1fr); 测量时不占布局高度",
        },
    }
    return {
        "schema": render_plan.SCHEMA,
        "id": "web-player-responsive",
        "surface": "web_player",
        "canvas": {"w": 1440, "h": 1000},
        "theme": "lesson.meta.json theme (CSS variables)",
        "source": "engine/page.py, engine/viewer.css, engine/presentation.py",
        "notes": "Web 布局由 CSS grid/flex + 950/550px 媒体查询解析；此处记录 1440 基准盒，900/500 实测见 metadata.responsive。",
        "metadata": {"responsive": _web_measure_summary(measure)} if measure else {},
        "regions": regions,
    }


def _web_measure_summary(measure):
    if not measure:
        return {}
    out = {}
    for width in ("1440", "900", "500"):
        entry = measure.get(width)
        if not entry:
            continue
        boxes = {}
        for sel in WEB_SELECTORS:
            items = entry.get("boxes", {}).get(sel, [])
            if not items:
                continue
            boxes[sel] = []
            for item in items[:2]:
                b = item.get("box")
                boxes[sel].append({
                    "box": {k: round(v, 2) for k, v in b.items()} if b else None,
                    "style": _style_subset(item.get("style", {})),
                })
        out[width] = {"scroll": entry.get("scroll"), "boxes": boxes}
    return out


def build_specs(web_measure=None):
    specs = {
        "master_video": master_video_spec(),
        "share_compact": share_compact_spec(480),
        "share_vertical": share_vertical_spec(),
        "web_player": web_player_spec(web_measure),
    }
    for spec in specs.values():
        render_plan.validate_spec(spec)
    return specs


def _synthetic_stage():
    from PIL import Image
    stage = Image.new("RGB", (960, 810), "#1b2b33")
    px = stage.load()
    for y in range(810):
        for x in range(960):
            px[x, y] = ((x * 255) // 960, (y * 255) // 810, 80)
    return stage


def _ordered_share_step():
    """Exact fixture used by tests/test_theme.py::ShareGoldenTests."""
    return dict(index=0, chapter=0, title="添加方块并压薄", op="S",
                keys="S → Z → 0.3 → Enter",
                hints=["沿 Z 轴缩放", "输入厚度", "确认缩放"],
                start=0, length=60,
                cues=[[0, 0, "沿 Z 轴缩放"], [10, 1, "输入 0.3"], [20, 2, "确认缩放"]])


def share_golden_hashes():
    """Render pinned-font share fixtures; skip/report cleanly when fonts are absent."""
    if not (Path(NOTO_REGULAR).is_file() and Path(NOTO_BOLD).is_file()):
        return None
    old = {k: os.environ.get(k) for k in ("MOTION_STUDIO_FONT", "MOTION_STUDIO_FONT_BOLD", "MOTION_STUDIO_FONT_INDEX")}
    os.environ.update({
        "MOTION_STUDIO_FONT": NOTO_REGULAR,
        "MOTION_STUDIO_FONT_BOLD": NOTO_BOLD,
        "MOTION_STUDIO_FONT_INDEX": "0",
    })
    try:
        import share
        import theme
        import typeface
        typeface.font.cache_clear()
        typeface._auto_index.cache_clear()
        share.set_theme(theme.load("studio"))
        stage = _synthetic_stage()
        meta = dict(title="方块", chapters=["形状", "细节"], fps=30)
        step = _ordered_share_step()
        geo = share.compact_geometry(share.GIF_WIDTH)
        compact = share.compact_frame(stage, step, 15, 3, meta, geo)
        vertical = share.vertical_frame(stage, step, 15, 3, meta)

        # Production-sized fixtures using the longest real step title of each course.
        def production_frames(title, chapters, step_title, index, total):
            small = stage.resize((share.GIF_WIDTH, geo["stage_h"]))
            large = stage.resize((share.VERT_W, round(810 * share.VERT_W / 960)))
            m = dict(title=title, chapters=chapters, fps=30)
            st = dict(index=index, chapter=0, title=step_title, op="S",
                      keys="S → X → 1.4 → Enter",
                      hints=["缩放", "沿 X 轴", "目标比例 1.4", "确认缩放"],
                      start=0, length=60,
                      cues=[[0, 0, "缩放"], [10, 1, "沿 X 轴"], [20, 2, "目标比例 1.4"], [30, 3, "确认缩放"]])
            c = share.compact_frame(small, st, 22, total, m, geo)
            v = share.vertical_frame(large, st, 22, total, m)
            return {"compact": [c.width, c.height, hashlib.sha256(c.tobytes()).hexdigest()],
                    "vertical": [v.width, v.height, hashlib.sha256(v.tobytes()).hexdigest()]}

        courses = {}
        for cid in ("goblet", "tshirt-d", "skirt"):
            doc = json.loads((ROOT / "courses" / cid / f"{cid}.json").read_text(encoding="utf8"))
            steps = [s for ch in doc["chapters"] for s in ch["steps"]]
            longest = max(range(len(steps)), key=lambda i: len(steps[i]["title"]))
            chapters = [ch["title"] for ch in doc["chapters"]]
            courses[cid] = {
                "step_index": longest,
                "step_title": steps[longest]["title"],
                **production_frames(doc["title"], chapters, steps[longest]["title"], longest, len(steps)),
            }
        return {
            "fixture": "960x810 synthetic gradient stage / studio theme / pinned Noto Sans CJK",
            "font": {"regular": NOTO_REGULAR, "bold": NOTO_BOLD, "index": 0},
            "legacy_samples": {
                "compact": {"size": [compact.width, compact.height],
                            "rgb_sha256": hashlib.sha256(compact.tobytes()).hexdigest()},
                "vertical": {"size": [vertical.width, vertical.height],
                             "rgb_sha256": hashlib.sha256(vertical.tobytes()).hexdigest()},
            },
            "production_course_longest_titles": courses,
        }
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        try:
            typeface.font.cache_clear()
            typeface._auto_index.cache_clear()
        except Exception:
            pass


def build_baseline(master_manifest=None, web_measure=None, include_share=True):
    specs = build_specs(web_measure)
    resolved = {name: render_plan.resolve(spec) for name, spec in specs.items()}
    baseline = {
        "schema": 1,
        "phase": "A",
        "purpose": "三端布局事实普查 + 黄金帧基线；只读描述当前输出，不驱动渲染。",
        "surfaces": specs,
        "resolved_fingerprints": {name: plan.fingerprint for name, plan in resolved.items()},
        "golden": {
            "master_video": master_manifest or {},
            "web_player": {
                "source": "真实线上高脚花器跟练页（Playwright Chromium 1440/900/500 视口）",
                "responsive": _web_measure_summary(web_measure),
                "screenshots": [
                    "docs/media/evidence/layout-goblet-1440.webp",
                    "docs/media/evidence/layout-goblet-900.webp",
                    "docs/media/evidence/layout-goblet-500.webp",
                ],
            },
        },
    }
    if include_share:
        baseline["golden"]["share"] = share_golden_hashes()
    return baseline


def cmd_collect(args):
    master = json.loads(Path(args.master_manifest).read_text(encoding="utf8")) if args.master_manifest else {}
    web = json.loads(Path(args.web_measure).read_text(encoding="utf8")) if args.web_measure else None
    baseline = build_baseline(master, web, include_share=not args.no_share)
    Path(args.out).write_text(json.dumps(baseline, ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    print(f"wrote {args.out}")
    for name, fp in baseline["resolved_fingerprints"].items():
        print(f"  {name}: {fp[:16]}")


def cmd_check(args):
    baseline = json.loads(Path(args.baseline).read_text(encoding="utf8"))
    current = build_specs(baseline["surfaces"]["web_player"].get("metadata", {}).get("responsive") or None)
    for name, spec in current.items():
        expected_fp = render_plan.resolve(spec).fingerprint
        got_fp = baseline["resolved_fingerprints"].get(name)
        if expected_fp != got_fp:
            raise SystemExit(f"fingerprint drift for {name}: baseline={got_fp} current={expected_fp}")
    print(f"OK: {len(current)} layout specs match baseline fingerprints")



def cmd_master_manifest(args):
    """Re-run ``studio.py frames`` for the three Phase A courses and record RGB hashes."""
    import re
    import subprocess
    out = {"environment": {}, "courses": {}}
    all_courses = ("goblet", "tshirt-d", "skirt")
    for cid in (args.courses or all_courses):
        course = json.loads((ROOT / "courses" / cid / f"{cid}.json").read_text(encoding="utf8"))
        steps = [s for ch in course["chapters"] for s in ch["steps"]]
        longest = max(range(len(steps)), key=lambda i: len(steps[i]["title"]))
        seed = subprocess.run(
            [sys.executable, str(ROOT / "studio.py"), "frames", cid, "--frame", "0", "30", "60", "90"],
            cwd=ROOT, text=True, capture_output=True, timeout=args.timeout)
        if seed.returncode != 0:
            raise SystemExit(f"studio.py frames failed for {cid}:\n{seed.stderr[-2000:]}\n{seed.stdout[-2000:]}")
        line = None
        for candidate in seed.stdout.splitlines():
            if re.match(r"^\[[0-9]", candidate) and "] " in candidate:
                line = candidate
        if line is None:
            raise SystemExit(f"could not find step timeline in studio.py output for {cid}")
        left, right = line.rsplit("] ", 1)
        starts = [float(x) for x in left[1:].split(", ")]
        total = float(right.split()[-1])
        frames = [0,
                  int(round((starts[0] + .8) * 30)),
                  int(round((starts[longest] + .8) * 30)),
                  int(round((starts[-1] + .8) * 30))]
        run = subprocess.run(
            [sys.executable, str(ROOT / "studio.py"), "frames", cid, "--frame", *[str(f) for f in frames]],
            cwd=ROOT, text=True, capture_output=True, timeout=args.timeout)
        if run.returncode != 0:
            raise SystemExit(f"studio.py frames failed for {cid}:\n{run.stderr[-2000:]}\n{run.stdout[-2000:]}")
        dest = None
        for candidate in run.stdout.splitlines():
            if candidate.startswith(str(ROOT / "build")):
                dest = Path(candidate.strip())
        if dest is None or not (dest / "frames.json").is_file():
            raise SystemExit(f"studio.py frames did not report frames.json directory for {cid}")
        fx = json.loads((dest / "frames.json").read_text(encoding="utf8"))
        out["environment"] = {"fps": fx["fps"], "renderer": fx["renderer"], "output_size": fx["output_size"]}
        roles = ["intro", "first_step", "longest_title_step", "last_step"]
        step_indices = [None, 0, longest, len(steps) - 1]
        items = []
        for f, role, idx in zip(fx["frames"], roles, step_indices):
            item = {"frame": f["frame"], "time_s": round(f["frame"] / fx["fps"], 3),
                    "rgb_sha256": f["rgb_sha256"], "role": role}
            if idx is not None:
                item["step_index"] = idx
                item["step_title"] = steps[idx]["title"]
            items.append(item)
        out["courses"][cid] = {"steps": len(steps), "duration_s": round(total, 3), "frames": items}
        print(f"  {cid}: {len(steps)} steps, {len(items)} frames, {total:.2f}s")
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    print(f"wrote {args.out}")


def cmd_measure_web(args):
    from playwright.sync_api import sync_playwright
    sels = ["header", "main", ".pair", ".pair section", ".bar", ".demo", "#v", ".stage", "#model",
            "#scrub", ".controls", "#playerSettings", "aside", "footer", ".settings-toggle",
            "#jump", "#progress", "h1", "#current", "#keys"]
    data = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=args.chromium, args=["--no-sandbox"])
        for width in (1440, 900, 500):
            page = browser.new_page(viewport={"width": width, "height": 1000}, device_scale_factor=1)
            page.goto(args.url, wait_until="domcontentloaded", timeout=args.timeout * 1000)
            page.wait_for_timeout(args.wait_ms)
            boxes = {}
            for sel in sels:
                loc = page.locator(sel)
                items = []
                for i in range(min(loc.count(), 4)):
                    box = loc.nth(i).bounding_box()
                    style = loc.nth(i).evaluate(
                        "e=>{const s=getComputedStyle(e);return {display:s.display,fontSize:s.fontSize,"
                        "lineHeight:s.lineHeight,gridTemplateColumns:s.gridTemplateColumns}}")
                    items.append({"box": box, "style": style})
                boxes[sel] = items
            data[str(width)] = {
                "viewport": {"w": width, "h": 1000},
                "scroll": page.evaluate("({w:document.documentElement.scrollWidth,h:document.documentElement.scrollHeight})"),
                "boxes": boxes,
            }
            if args.shots:
                Path(args.shots).mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(Path(args.shots) / f"goblet-{width}.png"), full_page=True)
            page.close()
        browser.close()
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    print(f"wrote {args.out}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("collect")
    p.add_argument("--master-manifest", help="JSON from real studio.py frames runs")
    p.add_argument("--web-measure", help="JSON from measure-web")
    p.add_argument("--out", default=str(DEFAULT_BASE))
    p.add_argument("--no-share", action="store_true")
    p.set_defaults(func=cmd_collect)
    p = sub.add_parser("check")
    p.add_argument("--baseline", default=str(DEFAULT_BASE))
    p.set_defaults(func=cmd_check)
    p = sub.add_parser("master-manifest")
    p.add_argument("--out", required=True)
    p.add_argument("--courses", nargs="+")
    p.add_argument("--timeout", type=int, default=300)
    p.set_defaults(func=cmd_master_manifest)
    p = sub.add_parser("measure-web")
    p.add_argument("--url", required=True)
    p.add_argument("--chromium", default="/usr/local/bin/chromium")
    p.add_argument("--out", required=True)
    p.add_argument("--shots")
    p.add_argument("--wait-ms", type=int, default=900)
    p.add_argument("--timeout", type=int, default=30)
    p.set_defaults(func=cmd_measure_web)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
