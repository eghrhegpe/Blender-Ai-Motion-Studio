# test-suite: unit
"""P0 coverage-certificate strength counterfactual tests (pure Python)."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
VARIANTS = ROOT / "courses" / "lathe_intent" / "variants"
sys.path.insert(0, str(VARIANTS))
sys.path.insert(0, str(ROOT / "engine"))

import sampling_certificate_counterfactual as counter  # noqa: E402


class CertificateCounterfactualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = counter.build_report()
        cls.two_peak = cls.report["two_peak_counterfactual"]
        cls.by_case = {
            (r["half_width_m"], r["separation_m"], r["local_step_m"]): r
            for r in cls.two_peak["cases"]
        }

    def test_current_certificate_can_pass_while_primary_peak_is_missed(self):
        row = self.by_case[(0.001, 0.002, 0.020)]
        self.assertTrue(row["variants"]["current"])
        self.assertEqual(row["primary_detection_fraction"], 0.0)
        self.assertAlmostEqual(row["reference_peak_bracket_m"], 0.020, places=6)
        self.assertAlmostEqual(row["peak_location_delta_m"], 0.002, places=4)
        # Location is inside 2x declared width, but local support gap is not.
        self.assertTrue(row["variants"]["location_le_full_width"])
        self.assertFalse(row["variants"]["local_gap_le_full_width"])
        self.assertFalse(row["variants"]["full_width_combined"])
        self.assertTrue(row["false_positive_current"])
        summary = self.two_peak["summary"]
        self.assertGreater(summary["current"]["false_positives"], 0)
        self.assertEqual(summary["current"]["certified_or_accepted"], len(self.two_peak["cases"]))

    def test_full_width_gap_rule_alone_still_has_worst_phase_false_positives(self):
        summary = self.two_peak["summary"]
        self.assertGreater(summary["local_gap_le_full_width"]["false_positives"], 0)
        self.assertGreater(summary["full_width_combined"]["false_positives"], 0)
        # Half-width local spacing/combined rule had no false positives in this matrix.
        self.assertEqual(summary["local_gap_le_half_width"]["false_positives"], 0)
        self.assertEqual(summary["half_width_combined"]["false_positives"], 0)
        self.assertGreater(summary["local_gap_le_half_width"]["certified_or_accepted"], 0)

    def test_worst_phase_gap_sweep_shows_half_width_needed_for_50pct(self):
        rows = {
            (r["half_width_m"], r["local_gap_m"]): r
            for r in self.report["worst_phase_gap_sweep"]["rows"]
        }
        for half_width in (0.001, 0.002, 0.004):
            with self.subTest(half_width=half_width):
                at_half = rows[(half_width, half_width)]
                at_full = rows[(half_width, 2.0 * half_width)]
                self.assertTrue(at_half["meets_50pct"])
                self.assertAlmostEqual(at_half["worst_phase_detection_fraction"], 0.5, places=6)
                self.assertFalse(at_full["meets_50pct"])
                self.assertEqual(at_full["worst_phase_detection_fraction"], 0.0)
                self.assertTrue(at_full["gap_le_full_width"])
                self.assertFalse(at_full["gap_le_half_width"])

    def test_real_nine_assessment_quantifies_scale_gap(self):
        assessment = self.report["real_nine_assessment"]
        self.assertTrue(assessment["available"])
        self.assertEqual(assessment["shape_count"], 9)
        self.assertAlmostEqual(assessment["observed_reference_peak_bracket_max_m"], 0.004495, places=6)
        self.assertAlmostEqual(assessment["observed_peak_location_delta_max_m"], 0.0015, places=4)
        at_1mm = assessment["by_candidate_declared_half_width_m"]["0.001"]["counts"]
        self.assertEqual(at_1mm["current"], 9)
        self.assertEqual(at_1mm["gap_full_width"], 3)
        self.assertEqual(at_1mm["location_full_width"], 9)
        self.assertEqual(at_1mm["full_width_combined"], 3)
        at_2mm = assessment["by_candidate_declared_half_width_m"]["0.002"]["counts"]
        self.assertEqual(at_2mm["gap_full_width"], 7)
        at_25 = assessment["by_candidate_declared_half_width_m"]["0.0025"]["counts"]
        self.assertEqual(at_25["gap_full_width"], 9)
        self.assertEqual(at_25["full_width_combined"], 9)

    def test_strict_validator_never_certifies_a_missed_primary_peak(self):
        assessment = self.report["validator_adversarial_assessment"]
        summary = assessment["summary"]
        self.assertEqual(summary["case_count"], 24)
        self.assertEqual(summary["false_positives"], 0)
        self.assertEqual(
            summary["certified_and_primary_detected"], summary["certified"])
        self.assertGreater(summary["certified"], 0)
        self.assertGreater(summary["fail_closed_hidden_peak"], 0)
        self.assertGreaterEqual(summary["min_primary_fraction_when_certified"], 0.5)
        by_case = {(r["half_width_m"], r["separation_m"]): r for r in assessment["cases"]}
        target = by_case[(0.001, 0.002)]
        self.assertFalse(target["certified"])
        self.assertEqual(target["primary_detection_fraction"], 0.0)
        self.assertTrue(target["fail_closed_hidden_peak"])

    def test_published_counterfactual_evidence_matches_live_summary(self):
        path = VARIANTS / "sampling_certificate_counterfactual_evidence.json"
        self.assertTrue(path.is_file())
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertFalse(doc["meta"]["thresholds_changed"])
        self.assertEqual(
            doc["two_peak_counterfactual"]["summary"],
            self.two_peak["summary"])
        self.assertEqual(
            doc["real_nine_assessment"]["by_candidate_declared_half_width_m"],
            self.report["real_nine_assessment"]["by_candidate_declared_half_width_m"])
        self.assertEqual(
            doc["validator_adversarial_assessment"]["summary"],
            self.report["validator_adversarial_assessment"]["summary"])


if __name__ == "__main__":
    unittest.main()