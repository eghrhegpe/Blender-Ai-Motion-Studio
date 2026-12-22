# test-suite: unit order=78
"""Synthetic checks for the read-only composition shadow analyzer."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import composition_shadow  # noqa: E402


class CompositionShadowTests(unittest.TestCase):
    def _write_course(self, root, *, selected):
        out = Path(root) / "output" / "toy"
        out.mkdir(parents=True)
        mesh = {"M": [[-1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]}
        snaps = [[], [["M", [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [1.0, 1.0, 1.0], "方块"]]]
        if selected:
            focus = {"view": [0, 0], "label": "操作区域", "center": [0.025, 0, 0.02]}
            topo = [{"mode": "VERT", "sel": [[0, 1]], "v": [[0.02, 0, 0.02], [0.03, 0, 0.02], [1, 0, 0]]}]
        else:
            focus = {"view": [0, 0], "label": "当前物体", "center": [0.0, 0, 0.33]}
            topo = [None]
        ir = {"version": 1, "fps": 30, "length": 10,
              "steps": [{"start": 0, "length": 10, "focus": focus,
                         "operation": {"op": "S", "object": "方块", "args": []},
                         "cues": [[0, "S"]]}],
              "track": [[0, 0, 1, None, [[], [], []]]]}
        meta = {"title": "方块", "fps": 30, "steps": [{"index": 0, "title": "拉长方块"}]}
        (out / "lesson.ir.json").write_text(json.dumps(ir, ensure_ascii=False), encoding="utf8")
        (out / "lesson.meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf8")
        (out / "mesh.json").write_text(json.dumps([mesh, snaps], ensure_ascii=False), encoding="utf8")
        (out / "topology.json").write_text(json.dumps(topo, ensure_ascii=False), encoding="utf8")
        return out

    def test_whole_object_is_clear_and_not_a_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = composition_shadow.analyze_course(self._write_course(tmp, selected=False))
            self.assertEqual(report["steps"], 1)
            for surface in ("compact", "vertical", "square"):
                s = report["surfaces"][surface]["current"]
                self.assertGreater(s["mean_visible_ratio"], 0.999)
                self.assertEqual(s["clipped_steps"], 0)
                self.assertEqual(s["too_small_steps"], 0)
                self.assertEqual(report["surfaces"][surface]["semantic_shadow"]["candidate_steps_improved"], 0)

    def test_single_vertex_selection_uses_one_ring_neighborhood(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._write_course(tmp, selected=False)
            topo = [{"mode": "VERT", "sel": [[0]], "e": [[0, 1], [0, 2]],
                     "v": [[0.0, 0.0, 0.0], [0.4, 0.0, 0.0], [0.0, 0.0, 0.4], [9, 9, 9]]}]
            (out / "topology.json").write_text(json.dumps(topo), encoding="utf8")
            ir = json.loads((out / "lesson.ir.json").read_text(encoding="utf8"))
            ir["steps"][0]["focus"] = {"view": [0, 0], "label": "操作区域", "center": [0.02, 0, 0.02]}
            (out / "lesson.ir.json").write_text(json.dumps(ir), encoding="utf8")
            report = composition_shadow.analyze_course(out)
            detail = report["steps_detail"][0]
            self.assertEqual(detail["teaching_source"], "selection")
            self.assertEqual(detail["teaching_selected_points"], 1)
            self.assertTrue(detail["teaching_expanded_to_neighbor_ring"])
            self.assertEqual(detail["teaching_point_count"], 3)
            stage = detail["stages"]["square"]
            self.assertGreater(stage["bbox_w"], 0)
            self.assertGreater(stage["bbox_h"], 0)
            self.assertGreater(stage["size_ratio"], 0.0)
            self.assertLess(stage["semantic_target"]["scale_change_needed"], 50.0)

    def test_tiny_selected_region_is_flagged_too_small_with_scale_needed(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = composition_shadow.analyze_course(self._write_course(tmp, selected=True))
            detail = report["steps_detail"][0]
            self.assertEqual(detail["teaching_source"], "selection")
            for surface in ("compact", "vertical", "square"):
                cur = detail["stages"][surface]
                self.assertTrue(cur["too_small"])
                self.assertFalse(cur["clipped"])
                self.assertEqual(cur["visible_ratio"], 1.0)
                self.assertGreater(cur["semantic_target"]["scale_change_needed"], 10.0)
                s = report["surfaces"][surface]
                self.assertEqual(s["current"]["too_small_steps"], 1)
                self.assertEqual(s["semantic_shadow"]["candidate_steps_improved"], 1)
                self.assertEqual(s["semantic_shadow"]["clipped_steps_for_candidates"], 0)
                self.assertGreater(s["delta"]["too_small_reduction"], 0)


if __name__ == "__main__":
    unittest.main()
