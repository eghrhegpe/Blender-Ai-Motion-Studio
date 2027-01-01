# test-suite: unit order=60
import copy
import json
import unittest
from collections import Counter
from pathlib import Path

from engine.zero_rule_geometry_evidence import analyze_geometry_evidence
from engine.zero_rule_structure_components import aggregate_components
from engine.zero_rule_structure_stability import compare_runs, scan_resolution_stability
from engine.zero_rule_surface_evidence import analyze_curved_surface_evidence
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS
from scripts.zero_rule_geometry_fixtures import (
    segmented_beam_cells, smooth_arc_sheet, table_cells, tilted_support_cells)
from scripts.zero_rule_geometry_identity_stress import voxel_mesh
from scripts.zero_rule_stress import _box_part

ROOT = Path(__file__).resolve().parents[1]


class ZeroRuleRound13Tests(unittest.TestCase):
    def test_study_is_standalone_and_production_untouched(self):
        shadow = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
        l2 = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
        self.assertNotIn("zero_rule_structure_stability", shadow)
        self.assertNotIn("zero_rule_structure_stability", l2)
        source = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in (
            "engine/zero_rule_structure_stability.py",
            "engine/zero_rule_structure_geometry.py",
            "engine/zero_rule_structure_components.py",
            "engine/zero_rule_surface_evidence.py"))
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in source], [])

    def test_compare_runs_is_region_id_and_order_independent(self):
        parts = [voxel_mesh("welded", table_cells())]
        a = analyze_geometry_evidence(parts, resolution=12, sampling="interior", connectivity=4)
        b = copy.deepcopy(a)
        # Reverse region order, renumber IDs, and remap witness keys.
        remap = {r["id"]: 100 + i for i, r in enumerate(reversed(b["regions"]))}
        b["regions"] = [dict(r, id=remap[r["id"]]) for r in reversed(b["regions"])]
        b["witnesses"] = {str(remap[int(k)]): v for k, v in b["witnesses"].items()}
        cmp = compare_runs(a, parts, b, parts)
        self.assertEqual(cmp["S"], 1.0)
        self.assertEqual(cmp["role_changes"], 0)
        self.assertEqual(cmp["witness_drift_mean"], 0.0)
        self.assertEqual(cmp["witness_overlap_rate"], 1.0)

    def test_component_layer_merges_tilted_legs_and_keeps_decor_separate(self):
        tilted = [voxel_mesh("tilted", tilted_support_cells())]
        res = analyze_geometry_evidence(tilted, resolution=20, sampling="interior", connectivity=4)
        agg = aggregate_components(res)
        kinds = Counter(c["component_kind"] for c in agg["components"])
        self.assertEqual(kinds["support_column"], 2)
        self.assertEqual(sum(c["region_count"] for c in agg["components"]
                             if c["component_kind"] == "support_column"), 6)
        self.assertEqual(agg["component_count"], 5)
        self.assertTrue(agg["witnesses_preserved"])
        self.assertEqual(len(agg["preserved_region_ids"]), 9)
        self.assertEqual(sum(1 for q in agg["component_relations"]
                             if q["relation"] == "supports"), 2)

        beam = analyze_geometry_evidence(
            [voxel_mesh("beam", segmented_beam_cells())], resolution=16,
            sampling="interior", connectivity=4)
        bagg = aggregate_components(beam)
        bk = Counter(c["component_kind"] for c in bagg["components"])
        self.assertEqual(bk["connector_brace"], 1)
        self.assertEqual([c["region_count"] for c in bagg["components"]
                          if c["component_kind"] == "connector_brace"], [2])

        # Decoration is explicitly excluded from component merging.
        synthetic = {
            "grid": {"step": 1.0},
            "regions": [
                {"id": 0, "role": "auxiliary_attachment", "centroid": [0, 0, 1],
                 "size": [1, 1, 1], "neighbors": [1]},
                {"id": 1, "role": "auxiliary_attachment", "centroid": [1, 0, 1],
                 "size": [1, 1, 1], "neighbors": [0]},
            ],
            "relations": [{"a": 0, "b": 1, "relation": "contact"}],
            "witnesses": {"0": [{"triangle_index": 0}], "1": [{"triangle_index": 1}]},
        }
        sagg = aggregate_components(synthetic)
        self.assertEqual(sagg["component_count"], 2)
        self.assertEqual(sagg["merged_region_count"], 0)

    def test_shell_component_attaches_unresolved_rim_but_not_aux(self):
        synthetic = {
            "grid": {"step": 1.0},
            "regions": [
                {"id": 0, "role": "body", "centroid": [0, 0, 2], "size": [1, 1, 1],
                 "neighbors": [2]},
                {"id": 1, "role": "body", "centroid": [1, 0, 2], "size": [1, 1, 1],
                 "neighbors": [2]},
                {"id": 2, "role": "unresolved", "centroid": [0.5, 0, 2],
                 "size": [2, 1, 1], "neighbors": [0, 1, 3]},
                {"id": 3, "role": "auxiliary_attachment", "centroid": [0.5, 0, 3],
                 "size": [1, 1, 1], "neighbors": [2]},
            ],
            "relations": [],
            "witnesses": {str(i): [{"triangle_index": i}] for i in range(4)},
        }
        agg = aggregate_components(synthetic)
        kinds = Counter(c["component_kind"] for c in agg["components"])
        self.assertEqual(kinds["curved_shell_assembly"], 1)
        self.assertEqual(kinds["auxiliary_attachment"], 1)
        shell = [c for c in agg["components"] if c["component_kind"] == "curved_shell_assembly"][0]
        self.assertEqual(shell["member_region_ids"], [0, 1, 2])
        self.assertEqual(shell["role_status"], "partially_unresolved")
        self.assertTrue(agg["witnesses_preserved"])

    def test_resolution_scan_reports_instability_without_ids(self):
        parts = [voxel_mesh("tilted", tilted_support_cells())]
        scan = scan_resolution_stability(parts, resolutions=(18, 20), sampling="interior",
                                         connectivity=4)
        self.assertEqual([r["resolution"] for r in scan["runs"]], [18, 20])
        self.assertEqual(len(scan["pairs"]), 1)
        self.assertFalse(scan["role_signature_stable"])
        self.assertGreater(scan["S_pooled"], 0.0)
        self.assertLess(scan["S_pooled"], 1.0)
        self.assertEqual(scan["component_counts"], [3, 5])
        self.assertFalse(scan["component_count_stable"])

    def test_curved_surface_evidence_withholds_role(self):
        arc = analyze_curved_surface_evidence(smooth_arc_sheet(), resolution=16)
        self.assertEqual(arc["evidence_status"], "sufficient_for_role_review")
        self.assertIsNone(arc["assigned_role"])
        self.assertGreater(arc["metrics"]["curved_pair_ratio"], 0.03)
        flat = analyze_curved_surface_evidence(
            [_box_part("flat", (-1, -1, 0), (1, 1, 0.1))], resolution=12)
        self.assertEqual(flat["evidence_status"], "insufficient")
        self.assertIsNone(flat["assigned_role"])
        self.assertIn("local_curvature_below_threshold", flat["reasons"])

    def test_round13_report_contract(self):
        data = json.loads((ROOT / "docs/archive/zero-rule-line/zero-rule-structure-stability-study.json").read_text(
            encoding="utf-8"))
        s = data["summary"]
        self.assertEqual(s["stability_rows"], 10)
        self.assertEqual(s["fully_stable_models"], 1)
        self.assertLess(s["stability_S_pooled_overall_mean"], 0.75)
        self.assertEqual(s["component_cases_passed"], 6)
        self.assertEqual(s["component_cases_total"], 6)
        self.assertEqual(s["curved_roles_assigned"], 0)
        gs = data["resolution_stability"]["group_summary"]
        self.assertEqual(gs["structured_fixtures"]["fully_stable_models"], 0)
        self.assertEqual(gs["known_courses"]["fully_stable_models"], 0)
        self.assertEqual(gs["unseen_models"]["fully_stable_models"], 1)
        rows = {r["model"]: r for r in data["resolution_stability"]["rows"]}
        self.assertEqual(rows["cable-tray"]["runs"][0]["region_count"], 1)
        self.assertLess(rows["goblet"]["S_pooled"], 0.5)
        self.assertEqual(rows["tilted_columns"]["component_counts"], [3, 3, 5, 3, 5])
        self.assertFalse(data["production_untouched"]["shadow_imports_module"])
        self.assertFalse(data["production_untouched"]["l2_imports_module"])
        self.assertEqual(data["forbidden_token_hits"], [])
        cases = {c["case"]: c for c in data["component_aggregation"]["cases"]}
        self.assertTrue(cases["negative_adjacent_decorations_res20"]["passed"])
        self.assertEqual(cases["negative_adjacent_decorations_res20"]["region_count"], 6)
        curved = {c["case"]: c for c in data["curved_bearing_evidence"]["cases"]}
        self.assertTrue(all(c["assigned_role"] is None for c in curved.values()))
        self.assertEqual(curved["smooth_arc_sheet"]["evidence_status"],
                         "sufficient_for_role_review")
        self.assertEqual(curved["goblet"]["evidence_status"], "insufficient")


if __name__ == "__main__":
    unittest.main()
