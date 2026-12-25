# test-suite: unit geometry order=54
"""R11 report guards: the corrective must not be reported as a win it is not."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/media/evidence/body-gt/r11_knee_report.json"
R10 = ROOT / "docs/media/evidence/body-gt/r10_knee_report.json"
DOC = ROOT / "docs/archive/body-line/BODY-R11-KNEE-CORRECTIVE.md"


class R11ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_baseline_row_reproduces_r10(self):
        """The corrective study must sit on the same measurement as R10, not a new one."""
        r10 = json.loads(R10.read_text(encoding="utf-8"))["poses"]
        base = self.doc["methods"]["baseline"]
        self.assertEqual(sorted(r10), sorted(base))
        for angle in r10:
            self.assertEqual(r10[angle]["s2_min"], base[angle]["s2_min"], angle)
            self.assertEqual(r10[angle]["knee_band_self_intersections"],
                             base[angle]["knee_band_self_intersections"], angle)

    def test_combo_fixes_the_60_degree_pinch(self):
        base, combo = self.doc["methods"]["baseline"], self.doc["methods"]["combo"]
        self.assertLess(base["60"]["s2_min"], 0.05)
        self.assertGreater(combo["60"]["s2_min"], 0.40)
        self.assertEqual(base["60"]["s2_lt03"] > 0, True)
        self.assertEqual(combo["60"]["s2_lt03"], 0.0)

    def test_combo_leaves_30_and_120_untouched(self):
        base, combo = self.doc["methods"]["baseline"], self.doc["methods"]["combo"]
        for angle in ("30", "120"):
            for key in ("s2_min", "s1_max", "s2_lt03", "knee_band_self_intersections"):
                self.assertEqual(base[angle][key], combo[angle][key], f"{angle}/{key}")

    def test_the_cost_is_recorded_not_hidden(self):
        """s1_max rises at 60/90 deg — that is the whole reason this is not a fix."""
        base, combo = self.doc["methods"]["baseline"], self.doc["methods"]["combo"]
        self.assertGreater(combo["60"]["s1_max"], base["60"]["s1_max"] + 0.3)
        self.assertGreater(combo["90"]["s1_max"], base["90"]["s1_max"] + 0.5)

    def test_every_key_only_acts_near_its_own_angle(self):
        methods = self.doc["methods"]
        only60 = methods["a60_f0.9_i10"]
        only90 = methods["a90_f0.9_i10"]
        base = methods["baseline"]
        self.assertEqual(only60["90"], base["90"])
        self.assertEqual(only90["60"], base["60"])

    def test_doc_states_the_topology_verdict(self):
        text = DOC.read_text(encoding="utf-8")
        for needle in ("140", "230", "0.457", "2.031", "加环"):
            self.assertIn(needle, text, needle)
        self.assertIn("状态：实验记录", text)


if __name__ == "__main__":
    unittest.main()