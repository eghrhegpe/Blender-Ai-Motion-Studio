# test-suite: unit order=58

import json
import unittest
from collections import Counter
from pathlib import Path

from engine.zero_rule_internal_structure import probe_internal_structure
from scripts import zero_rule_internal_structure_probe as r11
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS
from scripts.zero_rule_geometry_identity_stress import voxel_mesh
from scripts.zero_rule_topology_stress import structural_fixture

ROOT = Path(__file__).resolve().parents[1]


class ZeroRuleRound11Tests(unittest.TestCase):
    def test_probe_is_standalone_and_production_untouched(self):
        shadow = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
        l2 = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
        self.assertNotIn("zero_rule_internal_structure", shadow)
        self.assertNotIn("zero_rule_internal_structure", l2)
        source = (ROOT / "engine/zero_rule_internal_structure.py").read_text(encoding="utf-8")
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in source], [])

    def test_welded_table_recovers_roles_relations_and_witnesses(self):
        base = probe_internal_structure(structural_fixture(), resolution=20)
        welded = probe_internal_structure([voxel_mesh("welded", r11.table_cells())], resolution=20)
        self.assertEqual(r11.signature(welded), r11.signature(base))
        self.assertEqual(Counter(r["role"] for r in welded["regions"]),
                         {"bearing_surface": 1, "support_column": 2, "connector_brace": 1})
        self.assertFalse(welded["blocking"])
        self.assertTrue(welded["mode"] == "shadow")
        self.assertFalse(welded["integrated_into_zero_rule_l2"])
        witness_counts = {int(k): len(v) for k, v in welded["witnesses"].items()}
        self.assertTrue(all(witness_counts.get(r["id"], 0) > 0 for r in welded["regions"]))

    def test_negative_blind_decoration_and_solid_slab_do_not_fabricate_roles(self):
        decor = probe_internal_structure(
            [voxel_mesh("decor", r11.decorated_table_cells())], resolution=20)
        roles = Counter(r["role"] for r in decor["regions"])
        self.assertEqual(roles, {"bearing_surface": 1, "support_column": 2,
                                 "connector_brace": 1, "auxiliary_attachment": 1})
        self.assertEqual(roles.get("reinforcement", 0), 0)
        slab = probe_internal_structure(
            [voxel_mesh("slab", r11.slab_cells())], resolution=20)
        self.assertEqual(Counter(r["role"] for r in slab["regions"]), {"bearing_surface": 1})
        self.assertEqual(slab["relations"], [])

    def test_round11_report_contract_and_recorded_failure_boundary(self):
        data = json.loads((ROOT / "docs/archive/zero-rule-line/zero-rule-internal-structure-probe.json").read_text(
            encoding="utf-8"))
        s = data["summary"]
        self.assertEqual(s["structured_passed"], 6)
        self.assertEqual(s["structured_cases"], 6)
        self.assertEqual(s["counterfactual_passed"], 6)
        self.assertEqual(s["counterfactual_cases"], 6)
        self.assertFalse(data["production_untouched"]["shadow_imports_probe"])
        self.assertFalse(data["production_untouched"]["l2_imports_probe"])
        self.assertEqual(data["forbidden_token_hits"], [])
        self.assertTrue(data["summary"]["all_structured_regions_witnessed"])
        by = {r["case"]: r for r in data["counterfactual_rows"]}
        self.assertNotEqual(by["table_yaw30_axis_aligned_limit"]["signature"]["roles"],
                            by["table_yaw90"]["signature"]["roles"])
        blind = {r["course"]: r for r in data["blind_models"]}
        self.assertEqual(blind["cable-tray"]["region_count"], 0)
        self.assertEqual(blind["dual-axis-lamp"]["role_counts"].get("mounted_mass"), 1)


if __name__ == "__main__":
    unittest.main()
