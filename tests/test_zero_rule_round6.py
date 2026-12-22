# test-suite: unit order=53

import copy
import unittest

from scripts import zero_rule_geometry_identity_stress as r6
from scripts import zero_rule_shadow as zsh
from scripts.zero_rule_stress import rot_matrix, transform_parts
from scripts.zero_rule_topology_stress import structural_fixture
import math
import numpy as np


class ZeroRuleRound6Tests(unittest.TestCase):
    def test_welded_assembly_loses_structural_roles_but_unwelded_merge_keeps_them(self):
        out = r6.welded_assembly_experiment()
        rows = {r["case"]: r for r in out["rows"]}
        self.assertTrue(rows["independent_assembly"]["passed"])
        self.assertTrue(rows["object_merged_not_welded"]["passed"])
        self.assertEqual(rows["object_merged_not_welded"]["analyzed_parts"], 4)
        self.assertFalse(rows["welded_union_all"]["role_preserved"])
        self.assertEqual(rows["welded_union_all"]["analyzed_parts"], 1)
        self.assertEqual(out["welded_structural_na_count"], 4)
        self.assertFalse(out["welded_structure_identity_recovered"])
        self.assertFalse(rows["welded_bearing_with_left_support"]["role_preserved"])

    def test_topology_variants_preserve_synthetic_roles(self):
        base = structural_fixture()
        base_role = r6.role_signature(zsh.analyze_parts(base))
        for parts in (r6.retriangulate(base), r6.subdivide(base)):
            res = zsh.analyze_parts(parts)
            self.assertEqual(r6.role_signature(res), base_role)
            self.assertEqual(res["analyzed_parts"], 4)
        individual = [r6.voxel_mesh(f"voxel_{p['name']}", r6._cells_from_part(p))
                      for p in base]
        res = zsh.analyze_parts(individual)
        self.assertEqual(r6.role_signature(res), base_role)

    def test_co_rotated_and_fixed_world_posture_counterfactual(self):
        base = structural_fixture()
        base_role = r6.role_signature(zsh.analyze_parts(base))
        R = rot_matrix(ry=math.radians(45))
        rotated = transform_parts(base, matrix=R)
        up_body = tuple(float(x) for x in (R @ np.array([0.0, 0.0, 1.0])))
        body_role = r6.role_signature(zsh.analyze_parts(rotated, up=up_body))
        fixed_role = r6.role_signature(zsh.analyze_parts(rotated, up=(0.0, 0.0, 1.0)))
        self.assertFalse(fixed_role == base_role)
        # body-frame co-rotation keeps structural roles even at 45 deg once
        # support adjacency and bearing contact use exact pairwise checks
        self.assertEqual(body_role, base_role)
        Rz = rot_matrix(rz=math.radians(90))
        yaw_parts = transform_parts(base, matrix=Rz)
        self.assertEqual(r6.role_signature(zsh.analyze_parts(yaw_parts)), base_role)

    def test_hanging_and_slanted_supports(self):
        hang = zsh.analyze_parts(r6.suspended_board_parts())
        by = r6._by_code(hang)
        self.assertEqual(by["support_structure"]["status"], "not_applicable")
        self.assertFalse(all(by[c]["status"] == "pass" for c in r6.STRUCTURAL_CODES))
        self.assertEqual(by["support_structure"]["evidence"]["applicability"],
                         "bearing_is_ground_contact_without_separate_supports")
        slant = zsh.analyze_parts(r6.slanted_table_parts())
        sby = r6._by_code(slant)
        self.assertTrue(all(sby[c]["status"] == "pass" for c in r6.STRUCTURAL_CODES))
        self.assertTrue(all(g["relation"] == "touching"
                            for g in sby["part_connection"]["evidence"]["gaps"]))

    def test_fragment_and_tiny_gap_counterfactual(self):
        out = r6.fragment_experiment()
        rows = {r["case"]: r for r in out["rows"]}
        self.assertTrue(rows["duplicate_faces_all_parts"]["passed"])
        self.assertEqual(rows["duplicate_faces_all_parts"]["wall_status"], "uncertain")
        self.assertGreater(rows["duplicate_faces_all_parts"]["non_manifold_edges"], 0)
        self.assertTrue(rows["decorative_cube_on_tabletop"]["passed"])
        self.assertTrue(rows["decorative_far_object"]["passed"])
        self.assertTrue(rows["segmented_bearing_4_tiles_with_beam"]["passed"])
        self.assertEqual(len(rows["segmented_bearing_4_tiles_with_beam"]["bearing_group"]), 4)
        self.assertTrue(rows["segmented_bearing_4_tiles_without_beam"]["passed"])
        self.assertTrue(rows["segmented_left_leg_4_touching_segments"]["passed"])
        self.assertTrue(out["tiny_gap_transition_ok"])
        below = next(r for r in out["gap_sweep"] if r["delta_m"] == 0.028)
        above = next(r for r in out["gap_sweep"] if r["delta_m"] == 0.029)
        self.assertEqual(below["relation"], "touching")
        self.assertEqual(below["part_connection_status"], "pass")
        self.assertEqual(above["relation"], "near_gap")
        self.assertEqual(above["part_connection_status"], "fail")

    def test_shadow_states_and_forbidden_tokens(self):
        from pathlib import Path
        from scripts.zero_rule_experiment import DETECTOR_SOURCES, FORBIDDEN_TOKENS
        root = Path(__file__).resolve().parents[1]
        text = "\n".join((root / p).read_text(encoding="utf-8") for p in DETECTOR_SOURCES)
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in text], [])
        res = zsh.analyze_parts(structural_fixture())
        for s in res["suggestions"]:
            self.assertIn(s["status"], r6.VALID_STATES)
            self.assertFalse(s["blocking"])
            self.assertEqual(s["mode"], "shadow")


if __name__ == "__main__":
    unittest.main()
