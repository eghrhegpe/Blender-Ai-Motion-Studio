# test-suite: unit order=48
"""Checks for the zero-rule shadow experiment manifest, operations and recorded snapshot (no Blender)."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT))
import zero_rule_experiment as exp  # noqa: E402
import zero_rule_shadow as shadow  # noqa: E402

MANIFEST = ROOT / "scripts/zero_rule_manifest.json"


def box(lo, hi, name="box"):
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    verts = [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
             [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]]
    tris = [[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6],
            [0, 4, 5], [0, 5, 1], [1, 5, 6], [1, 6, 2],
            [2, 6, 7], [2, 7, 3], [3, 7, 4], [3, 4, 0]]
    return {"name": name, "vertices": verts, "triangles": tris}


class ZeroRuleExperimentTests(unittest.TestCase):
    def test_manifest_is_frozen_and_separates_controls_variants_defects(self):
        m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(m["schema"], 1)
        self.assertEqual(set(m["courses"]), {"chair", "desk", "nightstand"})
        controls = [c["id"] for c in m["controls"]]
        variants = [c["id"] for c in m["legal_variants"]]
        defects = [c["id"] for c in m["blind_defects"]]
        self.assertEqual(len(controls), 3)
        self.assertEqual(len(variants), 6)
        self.assertEqual(len(defects), 6)
        self.assertEqual(len(set(controls + variants + defects)), 15)
        self.assertEqual({d["family"] for d in m["blind_defects"]},
                         {"local_thickness", "part_connection"})
        for item in m["blind_defects"]:
            self.assertTrue(item["operations"], item["id"])
        for case in m["legal_variants"]:
            self.assertTrue(case["operations"], case["id"])

    def test_geometry_operations_are_scoped_and_scale_relations_hold(self):
        parts = [box((-1, -1, 1), (1, 1, 1.2), "seat"), box((.7, .7, 0), (.9, .9, 1), "leg")]
        thin = exp.apply_operations(parts, [{"op": "scale_part_z_from_bottom", "part": "seat", "factor": 0.075}])
        self.assertEqual(min(v[2] for v in thin[0]["vertices"]), 1.0)
        self.assertAlmostEqual(max(v[2] for v in thin[0]["vertices"]) - 1.0, 0.015)
        self.assertEqual(parts[0]["vertices"][0][2], 1.0, "source parts mutated")
        moved = exp.apply_operations(parts, [{"op": "translate_part", "part": "leg", "delta": [0.4, 0, 0]}])
        self.assertAlmostEqual(min(v[0] for v in moved[1]["vertices"]), 1.1)
        scaled = exp.apply_operations(parts, [{"op": "scale_all", "factor": 0.9}])
        self.assertAlmostEqual(max(v[2] for v in scaled[0]["vertices"]), 1.08)
        self.assertEqual([p["name"] for p in scaled], ["seat", "leg"])

    def test_analyzer_ignores_object_names_and_marks_shadow(self):
        parts = [box((-1, -1, 1), (1, 1, 1.2), "坐面"), box((.7, .7, 0), (.9, .9, 1), "椅腿")]
        a = shadow.analyze_parts(parts)
        renamed = copy.deepcopy(parts)
        renamed[0]["name"], renamed[1]["name"] = "desk", "top"
        b = shadow.analyze_parts(renamed)
        self.assertEqual([(s["code"], s["ok"], s["parts"]) for s in a["suggestions"]],
                         [(s["code"], s["ok"], s["parts"]) for s in b["suggestions"]])
        for s in a["suggestions"]:
            self.assertEqual(s["mode"], "shadow")
            self.assertFalse(s["blocking"])
            self.assertIn("confidence", s)
            self.assertIn("uncertainty", s)
            self.assertIn("evidence", s)

    def test_recorded_report_is_consistent(self):
        report = json.loads((ROOT / exp.REPORT_JSON.relative_to(ROOT)).read_text(encoding="utf-8"))
        m = report["metrics"]
        defects = report["blind_defects"]
        variants = report["legal_variants"]
        controls = report["controls"]
        caught = sum(d["caught"] for d in defects)
        self.assertEqual(m["blind_defect_catch_rate"]["caught"], caught)
        self.assertEqual(m["blind_defect_catch_rate"]["total"], len(defects))
        self.assertEqual(m["legal_variant_false_positive_rate"]["false_positive"],
                         sum(v["false_positive"] for v in variants))
        self.assertEqual(m["control_false_positive_rate"]["false_positive"],
                         sum(c["false_positive"] for c in controls))
        self.assertEqual(caught, len(defects))
        self.assertEqual(sum(v["false_positive"] for v in variants), 0)
        self.assertEqual(sum(c["false_positive"] for c in controls), 0)
        self.assertEqual(m["zero_declaration_coverage"]["covered_pairs"], len(exp.RELATION_CODES) * 3)
        self.assertEqual(m["cross_course_transfer"]["course_specific_branches"], 0)
        self.assertEqual(report["manifest_sha256"],
                         exp.hashlib.sha256(MANIFEST.read_bytes()).hexdigest())
        self.assertEqual((ROOT / exp.REPORT_MD.relative_to(ROOT)).read_text(encoding="utf-8"),
                         exp.render_markdown(report))


if __name__ == "__main__":
    unittest.main()
