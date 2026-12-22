"""Fifth-round offline counterfactual: bigger pixels vs 1-ring context (read-only).

Reuses the Semantic Detail Inset shadow analyzer and production share-frame helpers, but
never changes the production renderer, layout or share encoder. For three representative
steps already inside the 11-step trigger set it renders two real-frame square comparisons:

* 新增细节: goblet step 12 (E)        -> original frame vs add inset
* 替换标注: tshirt-d step 29 (VERT)   -> built-in circle vs replacement 1-ring inset
* 连续拓扑: skirt step 73 (VERT)      -> tight high-magnification crop vs 1-ring context,
  both at the same panel size/position, with the old built-in circle removed.

For replacement frames the old circle + leader are removed by copying the exact same
screen region from the same step's pre-highlight frame (q < 0.5, where film.py has not
painted the callout yet and geometry/camera are unchanged).

Measured quantities are geometric proxies, not learning scores: selected/1-ring point
visibility, sampled edge visibility, incident-edge pixel sizes in the output, and panel
area. The four teaching dimensions still need human review of the rendered frames.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "tools"))
import semantic_inset_shadow as si  # noqa: E402
import share  # noqa: E402
import theme  # noqa: E402

DEFAULT_COURSES = {
    "goblet": ROOT / "build" / "goblet" / "output" / "goblet",
    "skirt": ROOT / "build" / "skirt" / "output" / "skirt",
    "tshirt-d": Path("/home/user/motion-studio-tshirt-d/build/tshirt-d/output/tshirt-d"),
}
HIGH_MAG_CROP_SIDE = 48.0

CASES = (
    {
        "id": "goblet-extrude",
        "category": "新增细节",
        "course": "goblet",
        "step": 12,
        "variants": ("original", "add_inset"),
        "expected_action": "add_inset",
    },
    {
        "id": "tshirt-collar",
        "category": "替换标注",
        "course": "tshirt-d",
        "step": 29,
        "variants": ("original_builtin", "replacement_1ring"),
        "expected_action": "replace_builtin_detail",
    },
    {
        "id": "skirt-hem",
        "category": "连续拓扑",
        "course": "skirt",
        "step": 73,
        "variants": ("high_mag", "ring_context"),
        "expected_action": "replace_builtin_detail",
    },
)
VARIANT_LABELS = {
    "original": "A · 原视频（无局部细节）",
    "add_inset": "B · Add inset（1-ring 上下文）",
    "original_builtin": "A · 原标注（圆窗 ×2.88）",
    "replacement_1ring": "B · Replacement（1-ring 上下文）",
    "high_mag": "A · 紧裁高倍率（48px 源窗）",
    "ring_context": "B · 1-ring 上下文（同面板同位置）",
}


# --------------------------------------------------------------------------- geometry

def _point_visible(xs, ys, window):
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    kind = window["kind"]
    if kind == "whole":
        return np.ones(len(xs), dtype=bool)
    if kind == "circle":
        return (xs - window["cx"]) ** 2 + (ys - window["cy"]) ** 2 <= window["r"] ** 2
    if kind == "square":
        x0, y0, side = window["x"], window["y"], window["side"]
        return (xs >= x0) & (xs <= x0 + side) & (ys >= y0) & (ys <= y0 + side)
    raise ValueError("unknown window kind: %r" % kind)


def _edge_fraction(x0, y0, x1, y1, window, samples=11):
    ts = np.linspace(0.0, 1.0, int(samples))
    xs = x0 + (x1 - x0) * ts
    ys = y0 + (y1 - y0) * ts
    return float(_point_visible(xs, ys, window).mean())


def _window_metrics(sel_xy, ring_xy, edge_segments, window):
    """Point + sampled-edge visibility inside a master-pixel window."""
    sel_x, sel_y = sel_xy
    ring_x, ring_y = ring_xy
    sel_vis = _point_visible(sel_x, sel_y, window)
    ring_vis = _point_visible(ring_x, ring_y, window) if len(ring_x) else np.zeros(0, dtype=bool)
    fractions = [_edge_fraction(a[0], a[1], b[0], b[1], window) for a, b in edge_segments]
    return {
        "selected_points": int(len(sel_x)),
        "selected_visible": int(sel_vis.sum()),
        "selected_visible_ratio": round(float(sel_vis.mean()) if len(sel_vis) else 1.0, 4),
        "ring_points": int(len(ring_x)),
        "ring_visible": int(ring_vis.sum()),
        "ring_visible_ratio": round(float(ring_vis.mean()) if len(ring_vis) else 1.0, 4),
        "adjacency_points": int(len(sel_x) + len(ring_x)),
        "adjacency_visible": int(sel_vis.sum() + ring_vis.sum()),
        "adjacency_visible_ratio": round(
            float((sel_vis.sum() + ring_vis.sum()) / max(1, len(sel_x) + len(ring_x))), 4),
        "incident_edges": len(fractions),
        "incident_edge_visible_ratio": round(float(np.mean(fractions)) if fractions else 1.0, 4),
    }


def _bbox_center(bbox):
    return bbox[0] + bbox[2] / 2.0, bbox[1] + bbox[3] / 2.0


def _high_mag_crop(selected_bbox, region_bbox, side=HIGH_MAG_CROP_SIDE,
                   width=960.0, height=810.0):
    """Tight crop centred on the selected target (single point keeps its own centre)."""
    bbox = selected_bbox if selected_bbox is not None else region_bbox
    cx, cy = _bbox_center(bbox)
    side = float(side)
    x0 = max(0.0, min(width - side, cx - side / 2.0))
    y0 = max(0.0, min(height - side, cy - side / 2.0))
    return [round(x0, 2), round(y0, 2), round(side, 2)]


# --------------------------------------------------------------------------- course data

def _course_geometry(course_dir, step_number):
    course_dir, ir, meta, meshes, snaps, topology = si._load_course(course_dir)
    i = step_number - 1
    step = meta["steps"][i]
    local = int(step["length"]) - 1
    cam = si._camera_state(ir, meshes, snaps, topology, i, local)
    if cam is None:
        raise RuntimeError("no terminal camera state for %s step %s" % (course_dir, step_number))
    selected, region, verts = si._selection_region(cam["topo"], cam)
    if not selected or not region:
        raise RuntimeError("step %s has no local selection" % step_number)
    sel_x, sel_y = si._project_master(verts[selected], cam)
    reg_x, reg_y = si._project_master(verts[region], cam)
    sel_set = set(selected)
    ring = [j for j in region if j not in sel_set]
    ring_x, ring_y = si._project_master(verts[ring], cam) if ring else (np.zeros(0), np.zeros(0))
    all_x, all_y = si._project_master(cam["all_points"], cam)
    edges = []
    incident_segments = []
    edge_master_lengths = []
    for a, b in cam["topo"].get("e", []):
        if a in sel_set or b in sel_set:
            ex, ey = si._project_master(verts[[a, b]], cam)
            incident_segments.append(((float(ex[0]), float(ey[0])), (float(ex[1]), float(ey[1]))))
            edge_master_lengths.append(float(math.hypot(ex[1] - ex[0], ey[1] - ey[0])))
    return {
        "course_dir": course_dir, "ir": ir, "meta": meta, "meshes": meshes,
        "snaps": snaps, "topology": topology, "index": i, "step": step,
        "local": local, "total": len(ir["steps"]), "cam": cam,
        "selected": selected, "region": region, "ring": ring, "verts": verts,
        "sel_xy": (sel_x, sel_y), "ring_xy": (ring_x, ring_y),
        "sel_bbox": si._bbox(sel_x, sel_y), "reg_bbox": si._bbox(reg_x, reg_y),
        "all_xy": (all_x, all_y), "incident_segments": incident_segments,
        "edge_master_lengths": edge_master_lengths,
    }


def _master_frame_cache():
    cache = {}

    def get(video, frame):
        key = (str(video), int(frame))
        if key not in cache:
            cache[key] = si.extract_master_frame(video, frame)
        return cache[key]
    return get


def _clean_master_without_builtin(geo, get_frame):
    """Remove film.py's baked VERT/EDGE circle + leader using the same step's pre-callout frame."""
    topo = geo["cam"]["topo"]
    if not topo or topo.get("target") is None:
        raise RuntimeError("built-in circle needs topology.target")
    step = geo["step"]
    length = int(step["length"])
    start = int(step["start"])
    term = get_frame(geo["course_dir"] / "lesson.mp4", start + length - 1)
    clean_local = max(0, min(int(length * 0.30), int(length * 0.45)))
    clean = get_frame(geo["course_dir"] / "lesson.mp4", start + clean_local)
    if clean_local >= 0.5 * length:
        raise RuntimeError("clean frame must be before q=0.5 so film.py has not drawn the callout")
    tx, ty = si._project_master(np.asarray([topo["target"]], float), geo["cam"])
    x, y = round(float(tx[0])), round(float(ty[0]))
    mask = Image.new("L", term.size, 0)
    d = ImageDraw.Draw(mask)
    d.ellipse((730, 449, 924, 643), fill=255)  # 184px circle at (735,454) + outline padding
    d.line((x + 24, y + 13, 749, 546), fill=255, width=7)
    return Image.composite(clean, term, mask)


def _square_scale(stage):
    _sx, _sy, sw, sh = stage
    _cx, _cy, cw, ch = si.SURFACES["square"]["crop"]
    return sw / cw, sh / ch


def _edge_stats(lengths_master, kx, display_mag):
    if not lengths_master:
        return {"main": None, "detail": None}
    arr = np.asarray(lengths_master, float) * kx
    out = arr * display_mag
    return {
        "main": {"min": round(float(arr.min()), 1), "median": round(float(np.median(arr)), 1),
                 "max": round(float(arr.max()), 1)},
        "detail": {"min": round(float(out.min()), 1), "median": round(float(np.median(out)), 1),
                   "max": round(float(out.max()), 1)},
    }


def _variant_metrics(geo, report_record, variant, window, display_mag,
                     panel_px=None, detail_area_ratio=None):
    surf = report_record["surfaces"]["square"]
    kx, _ky = _square_scale(surf["stage_canvas"])
    vis = _window_metrics(geo["sel_xy"], geo["ring_xy"], geo["incident_segments"], window)
    sel_span_main = report_record["selected_major_px_master"] * kx
    reg_span_main = report_record["region_major_px_master"] * kx
    sel_x, sel_y = geo["sel_xy"]
    ring_x, ring_y = geo["ring_xy"]
    sel_vis_mask = _point_visible(sel_x, sel_y, window)
    ring_vis_mask = _point_visible(ring_x, ring_y, window) if len(ring_x) else np.zeros(0, dtype=bool)

    def _visible_span(xs, ys):
        if not len(xs):
            return 0.0
        return max(float(xs.max() - xs.min()), float(ys.max() - ys.min()))

    vis_sel_span = _visible_span(sel_x[sel_vis_mask], sel_y[sel_vis_mask])
    all_vx = np.concatenate([sel_x[sel_vis_mask], ring_x[ring_vis_mask]]) if len(ring_x) else sel_x[sel_vis_mask]
    all_vy = np.concatenate([sel_y[sel_vis_mask], ring_y[ring_vis_mask]]) if len(ring_x) else sel_y[sel_vis_mask]
    vis_reg_span = _visible_span(all_vx, all_vy)
    edge_stats = _edge_stats(geo["edge_master_lengths"], kx, display_mag)
    metrics = {
        "variant": variant,
        "label": VARIANT_LABELS.get(variant, variant),
        "window_kind": window["kind"],
        "window_master": ({k: round(float(window[k]), 2) for k in ("x", "y", "side")}
                          if window["kind"] == "square" else
                          ({k: round(float(window[k]), 2) for k in ("cx", "cy", "r")}
                           if window["kind"] == "circle" else None)),
        "crop_side_master": (round(float(window["side"]), 2) if window["kind"] == "square"
                             else (round(float(window["r"]) * 2.0, 2) if window["kind"] == "circle" else None)),
        "display_magnification_square": round(float(display_mag), 3),
        "panel_px_square": panel_px,
        "detail_area_canvas_ratio": round(float(detail_area_ratio), 5) if detail_area_ratio is not None else None,
        "selected_span_px_main": round(sel_span_main, 1),
        "visible_selected_span_px_detail": round(vis_sel_span * kx * display_mag, 1),
        "region_span_px_main": round(reg_span_main, 1),
        "visible_region_span_px_detail": round(vis_reg_span * kx * display_mag, 1),
        "incident_edge_px": edge_stats,
        "hard_collision": bool(surf["hard_collision"]) if variant in ("add_inset", "replacement_1ring", "high_mag", "ring_context") else None,
    }
    metrics.update(vis)
    return metrics


def _square_frame(geo, master):
    stage = si._stage_from_master(master, "square")
    return si.compose_share_frame("square", stage, geo["step"], geo["local"], geo["total"], geo["meta"])


def _apply_variant(geo, report_record, variant, get_frame):
    """Build (square_frame_image, metrics, master_used)."""
    course_dir = geo["course_dir"]
    rec = report_record
    surf = rec["surfaces"]["square"]
    kx, _ky = _square_scale(surf["stage_canvas"])
    canvas = surf["stage_canvas"]
    # Unused; kept explicit so panel coordinate math stays tied to the real square canvas.
    canvas_w, canvas_h = 1080.0, 1080.0
    panel = float(surf["placement"]["size"])
    side = float(rec["crop_master"][2])
    disp = panel / (side * kx)

    if variant == "original":
        master = get_frame(course_dir / "lesson.mp4", int(geo["step"]["start"]) + int(geo["step"]["length"]) - 1)
        frame = _square_frame(geo, master)
        return frame, _variant_metrics(geo, rec, variant, {"kind": "whole"}, 1.0), master

    if variant == "original_builtin":
        master = get_frame(course_dir / "lesson.mp4", int(geo["step"]["start"]) + int(geo["step"]["length"]) - 1)
        tx, ty = si._project_master(np.asarray([geo["cam"]["topo"]["target"]], float), geo["cam"])
        window = {"kind": "circle", "cx": float(tx[0]), "cy": float(ty[0]), "r": 32.0}
        disp_circle = 184.0 / 64.0
        _kx, ky = _square_scale(surf["stage_canvas"])
        circle_area = math.pi * (92.0 * ky) ** 2
        frame = _square_frame(geo, master)
        return frame, _variant_metrics(
            geo, rec, variant, window, disp_circle,
            panel_px=round(184.0 * ky), detail_area_ratio=circle_area / (canvas_w * canvas_h)), master

    if variant in ("add_inset",):
        master = get_frame(course_dir / "lesson.mp4", int(geo["step"]["start"]) + int(geo["step"]["length"]) - 1)
        base = _square_frame(geo, master)
        frame = si.apply_inset(base, master, surf, {"crop_master": rec["crop_master"]})
        crop = rec["crop_master"]
        window = {"kind": "square", "x": crop[0], "y": crop[1], "side": crop[2]}
        return frame, _variant_metrics(
            geo, rec, variant, window, disp, panel_px=round(panel),
            detail_area_ratio=(panel * panel) / (canvas_w * canvas_h)), master

    if variant in ("replacement_1ring", "ring_context"):
        master = _clean_master_without_builtin(geo, get_frame)
        base = _square_frame(geo, master)
        frame = si.apply_inset(base, master, surf, {"crop_master": rec["crop_master"]})
        crop = rec["crop_master"]
        window = {"kind": "square", "x": crop[0], "y": crop[1], "side": crop[2]}
        return frame, _variant_metrics(
            geo, rec, variant, window, disp, panel_px=round(panel),
            detail_area_ratio=(panel * panel) / (canvas_w * canvas_h)), master

    if variant == "high_mag":
        master = _clean_master_without_builtin(geo, get_frame)
        base = _square_frame(geo, master)
        crop = _high_mag_crop(geo["sel_bbox"], geo["reg_bbox"])
        hm_surf = dict(surf)
        hm_disp = panel / (float(crop[2]) * kx)
        hm_surf["display_magnification"] = round(hm_disp, 3)
        frame = si.apply_inset(base, master, hm_surf, {"crop_master": crop})
        window = {"kind": "square", "x": crop[0], "y": crop[1], "side": crop[2]}
        return frame, _variant_metrics(
            geo, rec, variant, window, hm_disp, panel_px=round(panel),
            detail_area_ratio=(panel * panel) / (canvas_w * canvas_h)), master

    raise ValueError("unknown variant: %r" % variant)


# --------------------------------------------------------------------------- report image

def _fit_text(draw, text, max_width, start_size, bold=True, min_size=11):
    size = int(start_size)
    while size > min_size and draw.textlength(text, font=share.font(size, bold)) > max_width:
        size -= 1
    return share.font(size, bold), size


def _comparison_caption(m):
    parts = []
    if m["window_kind"] == "whole":
        parts.append("窗 全景")
    elif m["window_kind"] == "circle":
        parts.append("窗 圆 64px")
    else:
        parts.append("窗 %spx" % (str(int(round(m["crop_side_master"]))) if m["crop_side_master"] else "?"))
    parts.append("显示 ×%.2f" % m["display_magnification_square"])
    parts.append("选中 %d/%d" % (m["selected_visible"], m["selected_points"]))
    parts.append("1-ring %d/%d" % (m["ring_visible"], m["ring_points"]))
    parts.append("邻接 %d/%d" % (m["adjacency_visible"], m["adjacency_points"]))
    parts.append("边可见 %.0f%%" % (100.0 * m["incident_edge_visible_ratio"]))
    if m["incident_edge_px"]["detail"]:
        parts.append("边像素中位 %.1fpx→%.1fpx" % (
            m["incident_edge_px"]["main"]["median"], m["incident_edge_px"]["detail"]["median"]))
    return parts


def _make_comparison(title, variants, frames, path):
    w = 1080
    gap = 16
    top_h = 62
    sub_h = 36
    footer_h = 84
    W = w * 2 + gap
    H = top_h + sub_h + w + footer_h
    img = Image.new("RGB", (W, H), share.INK)
    draw = ImageDraw.Draw(img)
    # Header
    font, _ = _fit_text(draw, title, W - 260, 22, True)
    draw.text((18, top_h / 2), title, font=font, fill=share.PAPER, anchor="lm")
    tag_font = share.font(15, True)
    draw.text((W - 18, top_h / 2), "第五轮离线对照 · 生产渲染未改", font=tag_font,
              fill=share.DIM, anchor="rm")
    for idx, variant in enumerate(variants):
        x = idx * (w + gap)
        m = variants[variant]["metrics"]
        sub_font = share.font(18, True)
        draw.text((x + 16, top_h + sub_h / 2), m["label"], font=sub_font, fill=share.AQUA, anchor="lm")
        img.paste(frames[variant], (x, top_h + sub_h))
        # two metric lines, shrunk if needed
        line1 = " · ".join(_comparison_caption(m))
        line2 = "可见选中跨度 %s · 可见邻接跨度 %.1fpx · 面板 %s (%s)" % (
            ("%.1fpx" % m["visible_selected_span_px_detail"]) if m["visible_selected_span_px_detail"] > 0 else "单点(0px)",
            m["visible_region_span_px_detail"],
            ("%dpx²" % (m["panel_px_square"] ** 2)) if m["panel_px_square"] else "—",
            ("%.2f%% 画布" % (100.0 * m["detail_area_canvas_ratio"]))
            if m["detail_area_canvas_ratio"] is not None else "—")
        f1, _ = _fit_text(draw, line1, w - 32, 16, False)
        f2, _ = _fit_text(draw, line2, w - 32, 15, False)
        y0 = top_h + sub_h + w + 12
        draw.text((x + 16, y0), line1, font=f1, fill=share.PAPER, anchor="lm")
        draw.text((x + 16, y0 + 27), line2, font=f2, fill=share.DIM, anchor="lm")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, quality=90, method=6)
    return img


# --------------------------------------------------------------------------- runner

def _trigger_guard(geo, report_record, case):
    if not report_record.get("triggered"):
        raise RuntimeError("%s step %s is no longer triggered" % (case["course"], case["step"]))
    if report_record.get("recommended_action") != case["expected_action"]:
        raise RuntimeError("%s step %s action changed: %s != %s" % (
            case["course"], case["step"], report_record.get("recommended_action"),
            case["expected_action"]))


def run(out_dir, json_path, course_dirs=None, cases=CASES):
    courses = dict(DEFAULT_COURSES)
    if course_dirs:
        courses.update({k: Path(v) for k, v in course_dirs.items()})
    for name, path in courses.items():
        if not path.exists():
            raise FileNotFoundError("course directory missing for %s: %s" % (name, path))
    share.set_theme(theme.load("studio"))
    reports = {}
    for case in cases:
        course = case["course"]
        if course not in reports:
            reports[course] = si.analyze_course(courses[course])
    get_frame = _master_frame_cache()
    results = []
    for case in cases:
        course = case["course"]
        report = reports[course]
        record = next(r for r in report["steps_detail"] if r["step"] == case["step"])
        _trigger_guard(None, record, case)
        geo = _course_geometry(courses[course], case["step"])
        variants = {}
        frames = {}
        for variant in case["variants"]:
            frame, metrics, _master = _apply_variant(geo, record, variant, get_frame)
            frames[variant] = frame
            variants[variant] = {"metrics": metrics}
        image_name = "counterfactual-r5-%s-step%02d-square.webp" % (case["id"], case["step"])
        image_path = Path(out_dir) / image_name
        title = "第五轮反事实 · %s · %s 步骤 %02d %s" % (
            case["category"], report["title"], case["step"], record["title"])
        _make_comparison(title, variants, frames, image_path)
        surfaces = {}
        for surface in ("compact", "vertical", "square"):
            s = record["surfaces"][surface]
            surfaces[surface] = {
                "hard_collision": s["hard_collision"],
                "hud_collisions": s["hud_collisions"],
                "roi_collision": s["roi_collision"],
                "out_of_stage": s["out_of_stage"],
                "display_magnification": s["display_magnification"],
                "frame_chrome_overlap_ratio": s["frame_chrome_overlap_ratio"],
                "builtin_detail_overlap_ratio": s["builtin_detail_overlap_ratio"],
                "panel_size": s["placement"]["size"],
                "placement": s["placement"]["name"],
            }
        extra = {}
        if course == "goblet":
            origins = geo["cam"]["topo"].get("origins")
            if origins is not None:
                orig = np.asarray(origins, float)[geo["selected"]]
                final = geo["verts"][geo["selected"]]
                ox, oy = si._project_master(orig, geo["cam"])
                fx, fy = si._project_master(final, geo["cam"])
                shift = np.hypot(fx - ox, fy - oy)
                extra["extrusion_shift_px_master"] = {
                    "mean": round(float(shift.mean()), 2),
                    "max": round(float(shift.max()), 2),
                }
        results.append({
            "id": case["id"], "category": case["category"], "course": course,
            "course_title": report["title"], "step": case["step"], "index": record["index"],
            "title": record["title"], "op": record["op"],
            "recommended_action": record["recommended_action"],
            "operator_card": record["operator_card"],
            "builtin_detail": record["builtin_detail"],
            "source_crop_master": [round(v, 2) for v in record["crop_master"]],
            "selected_point_count": record["selected_point_count"],
            "region_point_count": record["region_point_count"],
            "ring_point_count": len(geo["ring"]),
            "variants": variants,
            "surfaces": surfaces,
            "extra": extra,
            "image": image_name,
        })
    payload = {
        "kind": "semantic_inset_counterfactual_r5",
        "scope": "within existing 11 trigger steps; offline shadow only; production renderer untouched",
        "courses": {k: str(v) for k, v in courses.items()},
        "cases": results,
        "guardrails": {
            "trigger_set_unchanged": True,
            "production_renderer_changed": False,
            "old_callout_removal": "same-step pre-highlight frame (q=0.30) masked over circle+leader; offline illustration only",
            "note": "geometric proxies are not learning scores; four teaching dimensions need human review",
        },
    }
    json_path = Path(json_path)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf8")
    return payload


def _print_payload(payload):
    for case in payload["cases"]:
        print("== %s | %s #%02d %s (%s) | op=%s, card=%s, builtin=%s" % (
            case["id"], case["course_title"], case["step"], case["title"], case["category"],
            case["op"], case["operator_card"], case["builtin_detail"]))
        for variant, row in case["variants"].items():
            m = row["metrics"]
            print("   %-17s win=%-7s x%.2f sel=%d/%d ring=%d/%d adj=%d/%d edge_vis=%.2f edge_med %.1f->%.1fpx out=%s" % (
                variant, m["window_kind"], m["display_magnification_square"],
                m["selected_visible"], m["selected_points"], m["ring_visible"], m["ring_points"],
                m["adjacency_visible"], m["adjacency_points"], m["incident_edge_visible_ratio"],
                m["incident_edge_px"]["main"]["median"] if m["incident_edge_px"]["main"] else 0.0,
                m["incident_edge_px"]["detail"]["median"] if m["incident_edge_px"]["detail"] else 0.0,
                m.get("hard_collision")))
        for surface, s in case["surfaces"].items():
            print("   surface %-8s hard=%s hud=%s roi=%s out=%s chord=%.2f builtin=%.2f panel=%d %s" % (
                surface, s["hard_collision"], s["hud_collisions"], s["roi_collision"],
                s["out_of_stage"], s["frame_chrome_overlap_ratio"], s["builtin_detail_overlap_ratio"],
                s["panel_size"], s["placement"]))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out-dir", default=str(ROOT / "docs" / "media" / "evidence"))
    cli.add_argument("--json", default=str(ROOT / "docs" / "media" / "evidence" / "counterfactual-r5.json"))
    cli.add_argument("--course", action="append", default=[],
                     help="override course dir as name=path (repeatable: goblet, tshirt-d, skirt)")
    args = cli.parse_args(argv)
    overrides = {}
    for item in args.course:
        name, sep, path = item.partition("=")
        if not sep:
            cli.error("--course expects name=path")
        overrides[name] = path
    payload = run(args.out_dir, args.json, overrides)
    _print_payload(payload)
    ok = all(not s["hard_collision"] for c in payload["cases"] for s in c["surfaces"].values())
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())