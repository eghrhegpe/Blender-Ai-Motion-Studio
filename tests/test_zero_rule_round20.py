# test-suite: unit order=67
import json
import unittest
from pathlib import Path

from engine.zero_rule_geometry_evidence import INTERVAL_TOLERANCE_CELLS
from engine.zero_rule_phase_partition import (
    SHAPE_BOX,
    SHAPE_COLUMN,
    SHAPE_LOW_FILL,
    SHAPE_SLAB,
    partition_anatomy,
    region_overlap_matrix,
    shape_class,
)
from engine.zero_rule_representation_invariance import analyze_with_canonical_frame
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS
from scripts.zero_rule_geometry_fixtures import build_fixture
from scripts.zero_rule_geometry_identity_stress import voxel_mesh

ROOT = Path(__file__).resolve().parents[1]


def _res(entries, lo=(0.0, 0.0, 0.0), step=1.0):
    """entries: list of (cells, role, size, fill)."""
    regions, cells_map = [], {}
    for i, (cells, role, size, fill) in enumerate(entries):
        regions.append({
            "id": i, "role": role, "size": size, "bbox_fill_ratio": fill,
            "centroid": [0.0, 0.0, 0.0],
        })
        cells_map[str(i)] = [list(c) for c in cells]
    return {
        "regions": regions, "region_cells": cells_map,
        "region_grid": {"lo": list(lo), "step": step, "dims": [16, 16, 16]},
    }


def _tilted():
    return [voxel_mesh("tilted", build_fixture("tilted_support")["cells"])]


class ZeroRuleRound20Tests(unittest.TestCase):
    def test_round20_is_standalone_and_production_untouched(self):
        shadow = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
        l2 = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
        for name in ("zero_rule_geometry_evidence", "zero_rule_phase_partition",
                     "zero_rule_phase_partition_study"):
            self.assertNotIn(name, shadow)
            self.assertNotIn(name, l2)
        source = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in (
            "engine/zero_rule_geometry_evidence.py",
            "engine/zero_rule_representation_invariance.py",
            "engine/zero_rule_phase_partition.py",
            "scripts/zero_rule_phase_partition_study.py"))
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in source], [])

    def test_shape_class_uses_geometry_not_context_role(self):
        self.assertEqual(shape_class({"size": [4, 4, 0.8], "bbox_fill_ratio": 0.6}), SHAPE_SLAB)
        self.assertEqual(shape_class({"size": [4, 4, 0.8], "bbox_fill_ratio": 0.4}), SHAPE_LOW_FILL)
        self.assertEqual(shape_class({"size": [1, 1, 4], "bbox_fill_ratio": 0.5}), SHAPE_COLUMN)
        self.assertEqual(shape_class({"size": [2, 2, 2], "bbox_fill_ratio": 0.95}), SHAPE_BOX)

    def test_overlap_matrix_and_stable_context_role_flip(self):
        cells = [[(0, 0, 0)], [(0, 0, 0), (1, 0, 0)]]
        mat = region_overlap_matrix([cells[0]], (0, 0, 0), 1.0, [cells[0]], (0, 0, 0), 1.0)
        self.assertEqual(mat, [[1.0]])
        a = _res([([(0, 0, 0)], "bearing_surface", [4, 4, 0.8], 0.6)])
        b = _res([([(0, 0, 0)], "auxiliary_plate", [4, 4, 0.8], 0.6)])
        r = partition_anatomy(a, b, min_overlap_frac=0.4)
        self.assertEqual(r["counts"]["stable_1to1"], 1)
        self.assertEqual(r["role_equal_stable"], 0)
        self.assertEqual(r["role_changed_stable"], 1)
        self.assertEqual(r["context_only_stable_changes"], 1)
        self.assertEqual(r["shape_family_stable_changes"], 0)
        self.assertEqual(r["region_stability"], 1.0)
        with self.assertRaises(ValueError):
            partition_anatomy({"regions": []}, {"regions": []})

    def test_partition_classifies_split_merge_and_orphan(self):
        # Split: one A region covers two disjoint B regions.
        a_split = _res([([(0, 0, 0), (1, 0, 0)], "body", [2, 2, 2], 1.0)])
        b_split = _res([
            ([(0, 0, 0)], "body", [1, 2, 2], 1.0),
            ([(1, 0, 0)], "body", [1, 2, 2], 1.0),
        ])
        r = partition_anatomy(a_split, b_split, min_overlap_frac=0.4)
        self.assertEqual(r["counts"]["split"], 1)
        self.assertEqual(r["counts"]["stable_1to1"], 0)
        # Merge: two A regions covered by one B region.
        r = partition_anatomy(b_split, a_split, min_overlap_frac=0.4)
        self.assertEqual(r["counts"]["merge"], 1)
        # Orphan: disjoint cells.
        a = _res([([(0, 0, 0)], "body", [1, 1, 1], 1.0)])
        b = _res([([(5, 5, 5)], "body", [1, 1, 1], 1.0)])
        r = partition_anatomy(a, b, min_overlap_frac=0.4)
        self.assertEqual(r["counts"]["a_only"], 1)
        self.assertEqual(r["counts"]["b_only"], 1)
        self.assertEqual(r["region_stability"], 0.0)

    def test_cell_sets_and_tolerance_are_opt_in(self):
        parts = _tilted()
        base = analyze_with_canonical_frame(parts, resolution=16)
        self.assertNotIn("region_cells", base)
        self.assertNotIn("region_grid", base)
        self.assertEqual(base["grid"]["interval_tolerance"],
                         INTERVAL_TOLERANCE_CELLS)
        explicit = analyze_with_canonical_frame(parts, resolution=16,
                                                 interval_tolerance=2)
        self.assertEqual([r["role"] for r in base["regions"]],
                         [r["role"] for r in explicit["regions"]])
        diag = analyze_with_canonical_frame(parts, resolution=16,
                                            return_cell_sets=True,
                                            interval_tolerance=0)
        self.assertEqual(diag["grid"]["interval_tolerance"], 0)
        self.assertIn("region_cells", diag)
        self.assertIn("region_grid", diag)
        self.assertEqual(set(diag["region_cells"]),
                         {str(r["id"]) for r in diag["regions"]})
        self.assertAlmostEqual(diag["region_grid"]["step"], diag["grid"]["step"], places=6)
        self.assertGreater(len(diag["regions"]), len(base["regions"]))

    def test_round20_report_contract(self):
        path = ROOT / "docs/archive/zero-rule-line/zero-rule-phase-partition-study.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertFalse(data["training"])
        self.assertEqual(data["mode"], "shadow")
        self.assertFalse(data["blocking"])
        self.assertFalse(data["production_integration"])
        self.assertFalse(data["production_untouched"]["l2_imports_module"])
        self.assertFalse(data["production_untouched"]["shadow_imports_module"])
        self.assertEqual(data["forbidden_token_hits"], [])
        for key in ("engine/zero_rule_phase_partition.py",
                    "engine/zero_rule_geometry_evidence.py",
                    "scripts/zero_rule_phase_partition_study.py"):
            self.assertIn(key, data["tested_code_sha256"])
        s = data["summary"]
        self.assertEqual(s["models"], 12)
        self.assertEqual(s["resolution_pairs"], 24)
        self.assertEqual(s["overlap_thresholds"], ["0.25", "0.40"])
        self.assertEqual(s["primary_threshold"], "0.40")
        for key in ("0.25", "0.40"):
            self.assertIn(key, s["partition_by_threshold"])
        p = s["partition_by_threshold"]["0.40"]
        self.assertAlmostEqual(
            p["stable_region_share"] + p["split_merge_complex_region_share"]
            + p["orphan_region_share"], 1.0, places=2)
        self.assertEqual(
            s["tolerance0_improved_pairs"] + s["tolerance0_worsened_pairs"]
            + s["tolerance0_equal_pairs"], 24)
        self.assertGreater(s["stable_region_share"], 0.0)
        self.assertLess(s["stable_region_share"], 1.0)
        md = (ROOT / "docs/archive/zero-rule-line/zero-rule-phase-partition-study.md").read_text(encoding="utf-8")
        self.assertIn("是否还需要改进", md)
        self.assertIn("阈值", md)
        self.assertIn("tolerance0", md)


if __name__ == "__main__":
    unittest.main()