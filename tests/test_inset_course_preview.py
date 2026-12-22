"""Unit checks for the round-8 opt-in full-course add_inset preview selection."""
import json
import sys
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

    def test_replacement_step_is_rejected(self):
        report = json.loads((ROOT / "docs" / "media" / "evidence" / "semantic-inset-tshirt-d.json").read_text())
        with self.assertRaisesRegex(detail_inset.DetailInsetError, "only add_inset"):
            icp.plans_from_report(report, "tshirt-d", [29])


if __name__ == "__main__":
    unittest.main()
