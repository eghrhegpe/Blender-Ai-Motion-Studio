import unittest

from scripts import zero_rule_blind_stress as r4
from scripts import zero_rule_shadow as zsh
from scripts.zero_rule_stress import _box_part
from scripts.zero_rule_topology_stress import structural_fixture


class ZeroRuleRound4Tests(unittest.TestCase):
    def test_full_containment_and_scale_stability(self):
        big = _box_part("big", (-1, -1, 0), (1, 1, 2))
        small = _box_part("small", (-0.2, -0.2, 0.8), (0.2, 0.2, 1.2))
        rows = [r4._pair_relation(big, small, sc) for sc in (0.001, 1.0, 1000.0)]
        for row in rows:
            self.assertEqual(row["relation"], "contained")
            self.assertTrue(row["connected"])
            self.assertFalse(row["valid_contact"])
            self.assertTrue(row["containment"]["contained"])
            self.assertEqual(row["containment"]["direction"], "b_inside_a")
        ratios = [r["penetration_ratio"] for r in rows]
        self.assertLess((max(ratios) - min(ratios)) / max(ratios), 0.02)

    def test_partial_penetration_is_scale_stable_and_not_contained(self):
        plate = _box_part("plate", (-1, -1, 1.0), (1, 1, 1.2))
        big = _box_part("big", (-1, -1, 0), (1, 1, 2))
        for kind, frac, expected, contact in (
                ("shallow", 0.0015, "shallow_penetration", True),
                ("deep", 0.015, "deep_embedding", False)):
            ratios = []
            for sc in (0.001, 1.0, 1000.0):
                overlap = frac * r4._span([big]) * sc
                peg = _box_part("peg", (-0.1, -0.1, 0.0), (0.1, 0.1, 1.0 + overlap / sc))
                row = r4._pair_relation(plate, peg, sc)
                self.assertEqual(row["relation"], expected, kind)
                self.assertTrue(row["connected"])
                self.assertEqual(row["valid_contact"], contact)
                self.assertFalse(row["containment"]["contained"])
                ratios.append(row["penetration_ratio"])
            self.assertLess((max(ratios) - min(ratios)) / max(ratios), 0.02)

    def test_open_and_nonmanifold_meshes_report_measurement_boundaries(self):
        out = r4.open_and_nonmanifold()
        self.assertEqual(out["passed"], out["total"], out["cases"])
        self.assertEqual(out["unmeasured_explicit_rate"], 1.0)
        open_row = next(r for r in out["cases"] if r["case"] == "open_single_sheet")
        self.assertEqual(open_row["wall_status"], "unmeasured")
        self.assertEqual(open_row["coverage"]["reliable_rate"], 0.0)
        nm_row = next(r for r in out["cases"] if r["case"] == "nonmanifold_shared_edge")
        self.assertGreater(nm_row["non_manifold_edges"], 0)
        self.assertTrue("part_1" in nm_row["low_confidence_parts"]
                        or "part_1" in nm_row["unmeasured_parts"])

    def test_auxiliary_mesh_does_not_become_ground_and_known_role_limits_visible(self):
        out = r4.assembly_counterfactuals()
        self.assertEqual(out["passed"], out["total"], out["rows"])
        aux = next(r for r in out["rows"] if r["case"] == "add_far_below_auxiliary")
        self.assertTrue(aux["auxiliary_parts"])
        self.assertIn("merge_bearing_with_leg", out["known_role_limits"])
        self.assertIn("merge_all_into_one_object", out["known_role_limits"])

    def test_injected_blind_mutations_are_caught_on_generic_fixture(self):
        base = structural_fixture()
        base_res = zsh.analyze_parts(base)
        cases = r4._blind_mutations(base, base_res)
        self.assertEqual(len(cases), 3)
        for case in cases:
            res = zsh.analyze_parts(case["parts"])
            self.assertTrue(r4._caught(case, res), case["name"])
        probe = next(c for c in cases if c["kind"] == "deep_embedding_probe")
        res = zsh.analyze_parts(probe["parts"])
        conn = next(s for s in res["suggestions"] if s["code"] == "part_connection")
        self.assertTrue(conn["evidence"]["deep_embedding_supports"])

    def test_no_course_names_in_detector_sources(self):
        from scripts.zero_rule_experiment import DETECTOR_SOURCES, FORBIDDEN_TOKENS
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        text = "\n".join((root / p).read_text(encoding="utf-8") for p in DETECTOR_SOURCES)
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in text], [])


if __name__ == "__main__":
    unittest.main()
