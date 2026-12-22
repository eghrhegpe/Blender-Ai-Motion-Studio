# test-suite: unit order=52

import copy
import unittest

from scripts import zero_rule_identity_stress as r5
from scripts import zero_rule_shadow as zsh
from scripts.zero_rule_stress import _box_part
from scripts.zero_rule_topology_stress import hollow_open_box_part, open_sheet_part, structural_fixture


class ZeroRuleRound5Tests(unittest.TestCase):
    def test_connected_component_decomposition_restores_object_invariance(self):
        base = structural_fixture()
        base_res = zsh.analyze_parts(base)
        self.assertEqual(base_res["parts"], 4)
        self.assertEqual(base_res["analyzed_parts"], 4)
        base_fp = r5.semantic_fingerprint(base_res)
        for groups in ([list(range(4))], [[0, 1], [2, 3]], [[3, 2, 1, 0]]):
            merged = r5.merge_parts_groups(base, groups)
            res = zsh.analyze_parts(merged)
            self.assertEqual(res["parts"], len(groups))
            self.assertEqual(res["analyzed_parts"], 4)
            self.assertEqual(r5.semantic_fingerprint(res), base_fp)
            self.assertEqual(len(res["component_map"]), 4)

    def test_role_rename_order_and_mesh_order_stability(self):
        base = structural_fixture()
        base_fp = r5.semantic_fingerprint(zsh.analyze_parts(base))
        for parts in (r5._rename(base), list(reversed(copy.deepcopy(base))),
                      r5.shuffle_mesh_order(base)):
            self.assertEqual(r5.semantic_fingerprint(zsh.analyze_parts(parts)), base_fp)

    def test_auxiliary_mesh_isolated_and_merge_equivalent(self):
        base = structural_fixture()
        base_res = zsh.analyze_parts(base)
        base_role = r5.semantic_fingerprint(base_res, include_aux=False)
        base_role.pop("analyzed_parts", None)
        aux1 = copy.deepcopy(base) + r5._aux_cubes(base, 1)
        res1 = zsh.analyze_parts(aux1)
        fp1 = r5.semantic_fingerprint(res1)
        role1 = r5.semantic_fingerprint(res1, include_aux=False)
        role1.pop("analyzed_parts", None)
        self.assertEqual(len(fp1["aux_boxes"]), 1)
        self.assertEqual(role1, base_role)
        groups = [list(range(4)) + [4]]
        merged = r5.merge_parts_groups(aux1, groups)
        res_merged = zsh.analyze_parts(merged)
        self.assertEqual(r5.semantic_fingerprint(res_merged), fp1)

    def test_four_states_and_not_applicable(self):
        sheet = zsh.analyze_parts([open_sheet_part()])
        by = r5._by_code(sheet)
        self.assertEqual(by["local_wall_thickness"]["status"], "uncertain")
        self.assertTrue(by["local_wall_thickness"]["ok"])
        self.assertTrue(any("not treated as normal" in u
                            for u in by["local_wall_thickness"]["uncertainty"]))
        cube = zsh.analyze_parts([_box_part("cube", (-0.3, -0.3, 0), (0.3, 0.3, 0.6))])
        cby = r5._by_code(cube)
        for code in r5.STRUCTURAL_CODES:
            self.assertEqual(cby[code]["status"], "not_applicable")
        self.assertEqual(cby["support_structure"]["evidence"]["applicability"],
                         "no_horizontal_bearing")
        self.assertEqual(cby["local_thickness"]["status"], "not_applicable")
        for s in sheet["suggestions"] + cube["suggestions"]:
            self.assertIn(s["status"], r5.VALID_STATES)
            self.assertFalse(s["blocking"])
            self.assertEqual(s["mode"], "shadow")

    def test_shell_measurement_vs_uncertain_states(self):
        thin = r5._shell_row("thin", hollow_open_box_part("shell", (0.6, 0.5, 0.4), 0.008),
                             "fail")
        thick = r5._shell_row("thick", hollow_open_box_part("shell", (0.6, 0.5, 0.4), 0.04),
                              "pass")
        holed_part = copy.deepcopy(hollow_open_box_part("holed", (0.6, 0.5, 0.4), 0.008))
        holed_part["triangles"] = holed_part["triangles"][:-2]
        holed = r5._shell_row("holed", holed_part, "uncertain")
        self.assertTrue(thin["passed"], thin)
        self.assertTrue(thick["passed"], thick)
        self.assertTrue(holed["passed"], holed)
        self.assertEqual(thin["status"], "fail")
        self.assertEqual(thick["status"], "pass")
        self.assertEqual(holed["status"], "uncertain")
        out = r5.shell_and_intent_counterfactual()
        self.assertEqual(out["passed"], out["total"], out["rows"])
        self.assertFalse(out["design_intent_auto_judgement"])
        intent_row = next(r for r in out["rows"] if r["case"] == "thin_shell_design_intent_not_decided")
        self.assertTrue(intent_row["passed"])

    def test_containment_counters_are_recorded(self):
        from engine import geometry_math as gm
        from engine import zero_rule_solid as zsolid
        big = _box_part("big", (-1, -1, 0), (1, 1, 2))
        small = _box_part("small", (-0.2, -0.2, 0.8), (0.2, 0.2, 1.2))
        ba = gm.TriangleBVH(zsolid.part_tris(big))
        bb = gm.TriangleBVH(zsolid.part_tris(small))
        q = ba.query(bb)
        self.assertGreater(q["raw_tri_pairs"], 0)
        self.assertGreater(q["visited_node_pairs"], 0)
        span = 2.0
        rel = zsolid.classify_solid_relation(big, ba, small, bb, float(q["distance"]),
                                             max(1e-9, 0.01 * span), span)
        self.assertEqual(rel["relation"], "contained")
        self.assertEqual(rel["containment_checks"], 1)
        self.assertGreater(rel["point_in_mesh_tests"], 0)
        self.assertTrue(rel["nested_bbox"])

    def test_no_course_names_in_detector_sources(self):
        from pathlib import Path
        from scripts.zero_rule_experiment import DETECTOR_SOURCES, FORBIDDEN_TOKENS
        root = Path(__file__).resolve().parents[1]
        text = "\n".join((root / p).read_text(encoding="utf-8") for p in DETECTOR_SOURCES)
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in text], [])


if __name__ == "__main__":
    unittest.main()
