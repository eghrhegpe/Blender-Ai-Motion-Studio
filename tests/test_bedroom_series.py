# test-suite: unit order=51
"""Bedroom series invariants (docs/BEDROOM-BED.md).

The bedroom work is Blender-side, so the tests guard what survives without Blender:
the recorded measurements, the assembly contract, and the claim that the bed shares
the same metre-scale floor as the shipped nightstand / desk courses.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVID = ROOT / "docs" / "media" / "evidence" / "bedroom"
DOC = ROOT / "docs" / "BEDROOM-BED.md"


def load(name):
    return json.loads((EVID / name).read_text(encoding="utf-8"))


class BedStructureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bed = load("bed_structure.json")

    def test_frame_is_real_scale(self):
        size = self.bed["bbox"]["size"]
        self.assertAlmostEqual(size[0], 1.62, places=2)   # frame 1.60 + head cap overhang
        self.assertAlmostEqual(size[1], 2.195, places=2)  # frame 2.10 + headboard
        self.assertAlmostEqual(size[2], 0.97, places=2)   # head cap top

    def test_mattress_and_rail_heights(self):
        self.assertAlmostEqual(self.bed["mattress_top"], 0.505, places=3)
        self.assertAlmostEqual(self.bed["rail_top"], 0.30, places=2)
        # the nightstand course tops out at 0.54: the bed must sit inside ±5 cm of it
        self.assertLessEqual(abs(0.54 - self.bed["mattress_top"]), 0.05)

    def test_slat_load_path(self):
        self.assertEqual(self.bed["slat_count"], 16)
        slats = [k for k in self.bed["parts"] if k.startswith("slat_")]
        self.assertEqual(len(slats), 16)

    def test_no_nonmanifold_surfaces(self):
        self.assertEqual(self.bed["totals"]["nonmanifold_edges"], 0)


class SoftBodyLaneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pillow = load("pillow_lanes.json")
        cls.duvet = load("duvet_lanes.json")

    def test_three_pillow_lanes_share_a_footprint(self):
        self.assertEqual(set(self.pillow), {"A_hand_subdiv", "B_cloth_pressure", "C_parametric"})
        for lane in self.pillow.values():
            # all three lanes now start from the nominal 0.65 x 0.40 patch: no lane may shrink
            self.assertLessEqual(abs(lane["size_m"][0] - 0.65), 0.02)
            self.assertLessEqual(abs(lane["size_m"][1] - 0.40), 0.03)

    def test_cloth_lane_inflates_instead_of_shrinking(self):
        # the earlier "cloth tension shrinks the pillow 14%" reading was wrong: that lane simply
        # started from a mesh already scaled by 0.84/0.78.  With the nominal patch it bulges.
        self.assertGreater(self.pillow["B_cloth_pressure"]["height_above_top"],
                           self.pillow["C_parametric"]["height_above_top"])
        self.assertGreater(self.pillow["B_cloth_pressure"]["size_m"][2],
                           self.pillow["C_parametric"]["size_m"][2])

    def test_parametric_pillow_is_welded_shut(self):
        # two independent sheets sharing coincident rim vertices used to leave 368 open edges
        for lane in self.pillow.values():
            self.assertEqual(lane["boundary_edges"], 0)

    def test_parametric_is_the_fast_lane(self):
        self.assertLess(self.pillow["C_parametric"]["seconds"], self.pillow["B_cloth_pressure"]["seconds"])
        self.assertLess(self.duvet["param"]["seconds"], self.duvet["cloth"]["seconds"])

    def test_duvet_drapes_below_the_mattress_top(self):
        for lane in ("cloth", "param"):
            self.assertGreater(self.duvet[lane]["drop_below_top"], 0.20)

    def test_lanes_stay_watertight(self):
        for lane in self.pillow.values():
            self.assertEqual(lane["nonmanifold_edges"], 0)
        for lane in ("cloth", "param"):
            self.assertEqual(self.duvet[lane]["nonmanifold_edges"], 0)


class BedroomAssemblyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = load("bedroom_scene.json")

    def test_all_assembly_rules_pass(self):
        self.assertTrue(all(self.scene["pass"].values()), self.scene["pass"])

    def test_nightstand_clears_both_frame_and_duvet(self):
        self.assertGreaterEqual(self.scene["gap_frame_to_nightstand_m"], 0.05)
        self.assertGreaterEqual(self.scene["gap_duvet_to_nightstand_m"], 0.0)

    def test_lamp_sits_flat_on_the_nightstand(self):
        self.assertLessEqual(abs(self.scene["lamp_base_minus_nightstand_top_m"]), 0.005)

    def test_reused_courses_have_their_own_footprint(self):
        ns = self.scene["nightstand"]
        self.assertAlmostEqual(ns["max"][0] - ns["min"][0], 0.48, places=2)   # 0.48 wide course
        self.assertAlmostEqual(ns["max"][2], 0.54, places=2)                  # its published top


class BedroomFinalTest(unittest.TestCase):
    """Bed 05: the duvet is baked, thick, and clear of the nightstand."""

    @classmethod
    def setUpClass(cls):
        cls.final = load("bedroom_final.json")

    def test_duvet_is_baked_not_simulated(self):
        self.assertTrue(self.final["duvet_baked"])
        self.assertEqual(self.final["duvet_stats"]["boundary_edges"], 0)
        self.assertEqual(self.final["duvet_stats"]["nonmanifold_edges"], 0)

    def test_duvet_collides_with_mattress_and_both_pillows(self):
        self.assertEqual(sorted(self.final["collision_objects"]),
                         ["mattress", "pillow_col_0", "pillow_col_1"])

    def test_duvet_clears_the_nightstand(self):
        self.assertGreaterEqual(self.final["gap_duvet_to_nightstand_m"], 0.01)

    def test_loft_is_positive(self):
        self.assertGreaterEqual(self.final["loft_m"], 0.03)


class BedroomDocTest(unittest.TestCase):
    def test_doc_registered_and_images_exist(self):
        self.assertTrue(DOC.exists())
        text = DOC.read_text(encoding="utf-8")
        for rel in ("media/evidence/bedroom/bedroom_hero.webp",
                    "media/evidence/bedroom/pillow_lanes_and_sections.webp",
                    "media/evidence/bedroom/duvet_compare.webp"):
            self.assertIn(rel, text)
            self.assertTrue((ROOT / "docs" / rel).exists(), rel)

    def test_draft_numbers_match_the_committed_draft(self):
        draft = load("course-draft.json")
        verify = load("course-draft-verify.json")
        steps = sum(len(c["steps"]) for c in draft["chapters"])
        self.assertEqual(steps, 72)                          # 202 before dedupe
        self.assertEqual(draft["source"]["taught_parts"], 7)
        self.assertEqual(draft["source"]["duplicated_parts"], 21)
        self.assertEqual(verify["parts"], 28)
        self.assertEqual(verify["worst_error_m"], 0.0)
        self.assertTrue(verify["pass"])
        text = DOC.read_text(encoding="utf-8")
        for phrase in ("72 步", "202 步", "0.00000 m"):
            self.assertIn(phrase, text, phrase)

    def test_finish_draft_mirrors_the_script_bevels(self):
        draft = load("course-draft-finish.json")
        verify = load("course-draft-finish-verify.json")
        steps = sum(len(c["steps"]) for c in draft["chapters"])
        self.assertEqual(steps, 79)                     # 72 blocking + 7 BEVMOD
        self.assertEqual(verify["parts"], 28)
        self.assertEqual(verify["worst_error_m"], 0.0)
        # production hard-surface parts sum to 1648 verts; the draft must not inflate
        prod = load("bed_structure.json")["parts"]
        soft = {"mattress", "pillow_0", "pillow_1"}
        self.assertEqual(sum(v["verts"] for k, v in prod.items() if k not in soft), 1648)
        text = DOC.read_text(encoding="utf-8")
        for phrase in ("1,648", "79"):
            self.assertIn(phrase, text, phrase)

    def test_draft_coverage_is_declared(self):
        cov = load("course-draft-coverage.json")["rows"]
        by = {r["script"].split("/")[-1]: r for r in cov}
        self.assertEqual(len(cov), 5)
        bed = by["bed_build.py"]
        self.assertEqual((bed["captured_objects"], bed["objects"]), (29, 35))
        self.assertEqual((bed["captured_verts"], bed["scene_verts"]), (1652, 13879))
        self.assertAlmostEqual(bed["fraction"], 0.119, places=3)
        self.assertEqual(sorted(bed["gap"]["helper"]),
                         ["hb_section (64 v)", "mattress_section (1285 v)", "rail_section (40 v)"])
        self.assertIn("mattress (2402 v)", bed["gap"]["procedural"])
        # a soft-body-only script must not look teachable
        self.assertLess(by["bed_pillow_lanes.py"]["fraction"], 0.01)

    def test_scripts_are_present(self):
        for name in ("bed_common.py", "bed_build.py", "bed_pillow_lanes.py",
                     "bed_duvet_lanes.py", "bedroom_scene.py", "bedroom_final.py"):
            self.assertTrue((ROOT / "workbench" / "bedroom" / name).exists(), name)


if __name__ == "__main__":
    unittest.main()