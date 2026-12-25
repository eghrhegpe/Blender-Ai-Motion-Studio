# test-suite: unit geometry order=56
"""R12: the densify route is refuted, DQS is the clean win, the bulge is strength-independent."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs/media/evidence/body-gt"
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_index import body_gt_path  # noqa: E402

DOC = ROOT / "docs/archive/body-line/BODY-R12-KNEE-SKINNING.md"


class R12ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dqs = json.loads(body_gt_path("r12_dqs_report.json").read_text(encoding="utf-8"))
        cls.dense = json.loads(body_gt_path("r12_dense_report.json").read_text(encoding="utf-8"))
        cls.r11 = json.loads(body_gt_path("r11_knee_report.json").read_text(encoding="utf-8"))

    def test_dqs_flag_really_reached_the_modifier(self):
        self.assertTrue(self.dqs["skinning"]["preserve_volume"])
        self.assertEqual(self.dqs["skinning"]["modifier"], "Armature")
        self.assertEqual(self.dqs["densify"]["levels"], 0)

    def test_dqs_plus_key_clears_the_60_degree_self_intersections(self):
        combo = self.dqs["methods"]["combo"]
        self.assertGreaterEqual(combo["60"]["s2_min"], 0.35)
        self.assertEqual(combo["60"]["knee_band_self_intersections"], 0)
        self.assertEqual(combo["60"]["s2_lt03"], 0.0)

    def test_dqs_also_cuts_the_90_degree_intersections(self):
        self.assertGreaterEqual(self.dqs["methods"]["baseline"]["90"]["knee_band_self_intersections"], 30)
        self.assertLessEqual(self.dqs["methods"]["combo"]["90"]["knee_band_self_intersections"], 5)

    def test_densify_makes_the_fold_worse_not_better(self):
        """The negative control: subdivision is supposed to help, and measurably does not."""
        self.assertEqual(self.dense["densify"]["levels"], 1)
        self.assertGreater(self.dense["densify"]["verts_after"], 20000)
        self.assertGreater(self.dense["asset"]["tris_in_band"], 1000)
        base = self.dense["methods"]["baseline"]
        self.assertGreater(base["60"]["knee_band_self_intersections"], 20)
        self.assertGreater(base["90"]["knee_band_self_intersections"], 80)

    def test_the_bulge_survives_every_strength(self):
        """Whatever the factor, s1_max at 60 deg stays above the 1.8 acceptance line."""
        rows = {k: v for k, v in self.dqs["methods"].items() if k.startswith("a60_")}
        self.assertGreaterEqual(len(rows), 1)
        for tag, row in rows.items():
            self.assertGreater(row["60"]["s1_max"], 1.8, tag)
            self.assertGreater(row["60"]["s2_min"], 0.35, tag)

    def test_doc_states_the_verdict_and_the_two_shippable_options(self):
        text = DOC.read_text(encoding="utf-8")
        for needle in ("24,718", "1,401", "0.384", "2.262", "Preserve Volume", "加环", "零自交"):
            self.assertIn(needle, text, needle)
        self.assertIn("状态：实验记录", text)


if __name__ == "__main__":
    unittest.main()
