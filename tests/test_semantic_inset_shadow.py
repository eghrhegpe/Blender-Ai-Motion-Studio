# test-suite: unit order=79
"""Unit checks for the read-only Semantic Detail Inset shadow analyzer."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import semantic_inset_shadow as si  # noqa: E402


class _Region:
    def __init__(self, name, rect):
        self.name = name
        self.rect = tuple(float(v) for v in rect)


class _Plan:
    def __init__(self, width, height, regions):
        self.width = width
        self.height = height
        self.regions = [_Region(name, rect) for name, rect in regions]

    def region(self, name):
        for item in self.regions:
            if item.name == name:
                return item
        raise KeyError(name)


class _Layout:
    def __init__(self, width, height, regions):
        self.plan = _Plan(width, height, regions)


def _write_course(root, *, selected=True, op="E", local_label="操作区域", topology=None):
    out = Path(root) / "output" / "toy"
    out.mkdir(parents=True)
    mesh = {"M": [
        [-1.0, -1.0, -1.0], [1.0, -1.0, -1.0], [-1.0, 1.0, -1.0], [1.0, 1.0, -1.0],
        [-1.0, -1.0, 1.0], [1.0, -1.0, 1.0], [-1.0, 1.0, 1.0], [1.0, 1.0, 1.0],
    ]}
    snaps = [[], [["M", [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [1.0, 1.0, 1.0], "方块"]]]
    if topology is None:
        topology = [{"mode": "VERT", "sel": [[0]], "v": [[0.01, 0.0, 0.0], [0.04, 0.0, 0.0], [0.01, 0.0, 0.04]],
                     "e": [[0, 1], [0, 2]]}]
    focus = {"view": [0, 0], "label": local_label if selected else "当前物体", "center": [0.0, 0.0, 0.0]}
    step_meta = {
        "index": 0, "chapter": 0, "title": "选中微小顶点", "op": op,
        "keys": "E → Z → 0.1 → Enter", "hints": ["挤出", "沿 Z 轴", "确认"],
        "start": 0, "length": 10, "cues": [[0, 0, "E"]],
    }
    ir = {"version": 1, "fps": 30, "length": 10,
          "steps": [{"start": 0, "length": 10, "focus": focus,
                     "operation": {"op": op, "object": "方块", "args": ["Z", "0.1"]},
                     "cues": [[0, "E"]]}],
          "track": [[0, 0, 1, None, [[], [], []]]]}
    meta = {"title": "方块", "number": 1, "chapters": ["基础"], "fps": 30, "steps": [step_meta]}
    (out / "lesson.ir.json").write_text(json.dumps(ir, ensure_ascii=False), encoding="utf8")
    (out / "lesson.meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf8")
    (out / "mesh.json").write_text(json.dumps([mesh, snaps], ensure_ascii=False), encoding="utf8")
    (out / "topology.json").write_text(json.dumps(topology, ensure_ascii=False), encoding="utf8")
    video = b"fake-master-video"
    (out / "lesson.mp4").write_bytes(video)
    receipt = {
        "schema": 1,
        "course_sha256": "a" * 64,
        "engine": {"render.py": "b" * 64},
        "pipeline_sha256": "c" * 64,
        "artifacts": {"lesson.mp4": hashlib.sha256(video).hexdigest()},
    }
    (out / "build-inputs.json").write_text(json.dumps(receipt), encoding="utf8")
    return out


class SemanticInsetShadowTests(unittest.TestCase):
    def test_single_vertex_selection_expands_to_one_ring_and_triggers(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = si.analyze_course(_write_course(tmp))
            self.assertEqual(report["provenance"]["schema"], "inset-provenance-v2")
            self.assertEqual(set(report["provenance"]["files"]), {
                "lesson.meta.json", "lesson.ir.json", "mesh.json", "topology.json", "lesson.mp4"})
            self.assertEqual(report["steps"], 1)
            self.assertEqual(report["triggered_steps"], 1)
            self.assertEqual(report["trigger_steps"], [1])
            detail = report["steps_detail"][0]
            self.assertTrue(detail["triggered"])
            self.assertEqual(detail["trigger_reason"], "small_selected_target")
            self.assertEqual(detail["teaching_source"], "selection")
            self.assertEqual(detail["selected_point_count"], 1)
            self.assertEqual(detail["region_point_count"], 3)
            self.assertEqual(detail["adjacency_added"], 2)
            self.assertEqual(detail["adjacency_visible_ratio"], 1.0)
            self.assertEqual(detail["selected_visible_ratio"], 1.0)
            self.assertEqual(detail["recommended_action"], "add_inset")

    def test_whole_object_step_is_not_triggered(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = si.analyze_course(_write_course(tmp, selected=False, topology=[None]))
            self.assertEqual(report["triggered_steps"], 0)
            self.assertEqual(report["trigger_steps"], [])
            detail = report["steps_detail"][0]
            self.assertFalse(detail["triggered"])
            self.assertEqual(detail["trigger_reason"], "whole_object_step")
            self.assertEqual(detail["teaching_source"], "whole_object")
            self.assertEqual(detail["surfaces"], {})

    def test_all_three_surfaces_resolve_with_zero_hard_collisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = si.analyze_course(_write_course(tmp))
            for surface in ("compact", "vertical", "square"):
                summary = report["surfaces"][surface]
                self.assertEqual(summary["triggered_steps"], 1)
                self.assertEqual(summary["hard_collisions"], 0)
                self.assertEqual(summary["hud_collisions"], 0)
                self.assertEqual(summary["roi_collisions"], 0)
                self.assertEqual(summary["out_of_stage"], 0)
                self.assertGreater(summary["median_display_magnification"], 1.0)
                self.assertGreater(summary["median_key_element_gain"], 1.0)
                surf = report["steps_detail"][0]["surfaces"][surface]
                self.assertFalse(surf["hard_collision"])
                self.assertEqual(surf["placement"]["hud_hits"], [])
                self.assertFalse(surf["placement"]["roi_hit"])
                self.assertEqual(surf["placement"]["frame_chrome_overlap"], 0.0)
                self.assertGreater(surf["teaching_roi_visible_ratio"], 0.99)
                self.assertGreater(surf["context_retention_ratio"], 0.99)
                self.assertGreater(surf["inset_area_canvas_ratio"], 0.0)
            cross = report["cross_surface"]
            self.assertTrue(cross["same_trigger_set"])
            self.assertTrue(cross["same_master_crop"])
            self.assertLessEqual(cross["panel_fraction_range"], 0.01)

    def test_builtin_detail_is_detected_avoided_and_recommended_for_replacement(self):
        self.assertEqual(si._builtin_detail_zones("E"), ())
        self.assertTrue(si._builtin_detail_zones("VERT"))
        self.assertTrue(si._builtin_detail_zones("LOOP"))
        with tempfile.TemporaryDirectory() as tmp:
            report = si.analyze_course(_write_course(tmp, op="VERT"))
            self.assertEqual(report["builtin_detail_triggered_steps"], 1)
            self.assertEqual(report["builtin_detail_trigger_steps"], [1])
            self.assertEqual(report["new_inset_triggered_steps"], 0)
            detail = report["steps_detail"][0]
            self.assertTrue(detail["builtin_detail"])
            self.assertEqual(detail["recommended_action"], "replace_builtin_detail")
            for surface in ("compact", "vertical", "square"):
                self.assertFalse(detail["surfaces"][surface]["hard_collision"])
                self.assertLess(detail["surfaces"][surface]["builtin_detail_overlap_ratio"], 0.3)
                self.assertEqual(detail["surfaces"][surface]["frame_chrome_overlap_ratio"], 0.0)

    def test_plan_inset_avoids_hud_and_roi_or_fails_closed(self):
        layout = _Layout(1080, 1080, [
            ("stage", (0, 0, 1080, 880)),
            ("title_row", (700, 0, 360, 300)),
            ("footer", (0, 880, 1080, 200)),
        ])
        cam = {}
        all_master = (np.array([400.0, 450.0]), np.array([300.0, 350.0]))
        placement, roi, stage, candidates = si._plan_inset(
            "square", layout, cam, all_master, 40.0, (400.0, 300.0, 60.0, 60.0), (400.0, 300.0, 10.0, 10.0))
        self.assertFalse(placement["hard_collision"])
        self.assertEqual(placement["hud_hits"], [])
        self.assertFalse(placement["roi_hit"])
        self.assertFalse(placement["out_of_stage"])
        self.assertGreaterEqual(placement["retention"], 0.99)
        self.assertGreaterEqual(len(candidates), 25)
        self.assertEqual(roi[0], 450.0)

        tight = _Layout(300, 300, [
            ("stage", (0, 0, 300, 300)),
            ("hud", (0, 0, 300, 300)),
        ])
        bad, _roi, _stage, bad_candidates = si._plan_inset(
            "compact", tight, {}, (np.array([50.0]), np.array([50.0])), 10.0, (40.0, 40.0, 20.0, 20.0), (40.0, 40.0, 10.0, 10.0))
        self.assertTrue(bad["hard_collision"])
        self.assertTrue(bad["hud_hits"])
        self.assertGreater(len(bad_candidates), 0)

    def test_operator_card_is_avoided_when_drawn(self):
        self.assertEqual(si._op_hud_zones({"keys": "1 → 单击顶点"}), ())
        self.assertEqual(si._op_hud_zones({"keys": "E → Z → 0.1 → Enter"}),
                         (si.OP_HUD_ZONE_MASTER,))
        with tempfile.TemporaryDirectory() as tmp:
            report = si.analyze_course(_write_course(tmp))
            detail = report["steps_detail"][0]
            self.assertTrue(detail["operator_card"])
            for surface in ("compact", "vertical", "square"):
                rec = detail["surfaces"][surface]
                sx, sy, sw, sh = rec["stage_canvas"]
                _cx, _cy, cw, ch = si.SURFACES[surface]["crop"]
                kx, ky = sw / cw, sh / ch
                ox, oy, ow, oh = si.OP_HUD_ZONE_MASTER
                zone = (sx + ox * kx, sy + oy * ky, ow * kx, oh * ky)
                px, py = rec["placement"]["x"], rec["placement"]["y"]
                panel = rec["placement"]["size"]
                self.assertEqual(si._intersection_area((px, py, panel, panel), zone), 0.0)
                self.assertEqual(rec["frame_chrome_overlap_ratio"], 0.0)

    def test_close_factor_matches_loop_then_exit_pan(self):
        steps = [
            {"start": 0, "length": 30, "operation": {"op": "E"}},
            {"start": 30, "length": 30, "operation": {"op": "LOOP"}},
            {"start": 60, "length": 30, "operation": {"op": "EXIT"}},
        ]
        # EXIT begins easing its fade 0.45s before its own step starts (film.py formula).
        self.assertAlmostEqual(si.close_factor(steps, 1, 29), 0.678256, places=4)
        self.assertAlmostEqual(si.close_factor(steps, 2, 29), 0.0, places=4)

    def test_apply_inset_pastes_master_pixels_in_panel(self):
        master = Image.new("RGB", (960, 810), (15, 25, 35))
        for x in range(400, 480):
            for y in range(300, 380):
                master.putpixel((x, y), (210, 40, 50))
        frame = Image.new("RGB", (1080, 1080), (0, 0, 0))
        record = {"placement": {"x": 100, "y": 120, "size": 200}, "display_magnification": 2.5}
        out = si.apply_inset(frame, master, record, {"crop_master": [400.0, 300.0, 80.0]})
        self.assertEqual(out.size, frame.size)
        self.assertEqual(out.getpixel((150, 170)), (210, 40, 50))
        self.assertEqual(out.getpixel((50, 50)), (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
