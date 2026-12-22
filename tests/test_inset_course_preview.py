# test-suite: unit order=83
"""Unit checks for the round-8 opt-in full-course add_inset preview selection."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "engine"))
import detail_inset  # noqa: E402
import inset_course_preview as icp  # noqa: E402


class CoursePreviewSelectionTests(unittest.TestCase):
    def test_goblet_default_selects_all_add_inset_triggers(self):
        report = json.loads((ROOT / "docs" / "media" / "evidence" / "semantic-inset-goblet.json").read_text())
        plans = icp.plans_from_report(report, "goblet")
        self.assertEqual([p["step"] for p in plans], [12, 14, 16, 18])
        self.assertTrue(all(p["action"] == "add_inset" and p["surface"] == "square" for p in plans))


    def test_publish_package_writes_manifest_and_refuses_non_empty_dir(self):
        meta = {"title": "演示课程", "chapters": ["章"], "fps": 30,
                "steps": [{"index": 0, "title": "第一步"}, {"index": 1, "title": "第二步"}]}
        plan = {"action": "add_inset", "surface": "square", "step": 2, "title": "第二步",
                "placement": {"x": 700, "y": 40, "size": 264},
                "crop_master": [300.0, 300.0, 55.7], "display_magnification": 4.21}
        probe = {"width": 1080, "height": 1080, "codec": "h264", "pix_fmt": "yuv420p",
                 "fps": 30.0, "frames": 8, "duration": 0.267, "audio_codec": "aac"}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src, out = tmp / "src", tmp / "out"
            src.mkdir()
            (src / "step-01.mp4").write_bytes(b"plain-step-1")
            (src / "step-02.mp4").write_bytes(b"inset-step-2")
            (src / "full.mp4").write_bytes(b"full-video")
            manifest = icp.publish_package(src, out, meta, "demo", {2: plan}, [4, 4], probe)
            self.assertEqual(manifest["triggered_steps"], [2])
            self.assertEqual([e["detail_inset"] for e in manifest["steps"]], [False, True])
            self.assertEqual(manifest["steps"][1]["bytes"], len(b"inset-step-2"))
            self.assertEqual(manifest["merged"]["bytes"], len(b"full-video"))
            self.assertEqual((out / "step-02.mp4").read_bytes(), b"inset-step-2")
            self.assertEqual(json.loads((out / "manifest.json").read_text()), manifest)
            self.assertFalse(manifest["default_production_path"])
            before = (out / "step-01.mp4").read_bytes()
            with self.assertRaises(FileExistsError):
                icp.publish_package(src, out, meta, "demo", {2: plan}, [4, 4], probe)
            self.assertEqual((out / "step-01.mp4").read_bytes(), before)

    def test_replacement_step_is_rejected(self):
        report = json.loads((ROOT / "docs" / "media" / "evidence" / "semantic-inset-tshirt-d.json").read_text())
        with self.assertRaisesRegex(detail_inset.DetailInsetError, "only add_inset"):
            icp.plans_from_report(report, "tshirt-d", [29])


if __name__ == "__main__":
    unittest.main()
