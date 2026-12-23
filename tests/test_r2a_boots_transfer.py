# -*- coding: utf-8 -*-
"""Static regression checks for the V02 short-boot merge into the R2a edited
character (evidence consistency only; no Blender runtime required)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "media" / "evidence" / "r2-vroid"
REPORT = EVIDENCE / "r2a-edited-boots.json"
IMAGE = EVIDENCE / "r2a-edited-boots.webp"
SCRIPT = ROOT / "workbench" / "r-experiments" / "r2a_boots_transfer.py"
RENDER = ROOT / "workbench" / "r-experiments" / "render_r2a_boots_mtoon.py"
DOC = ROOT / "docs" / "R2A-VRM-IMPORT.md"
DEFECT_KEYS = (
    "boot_pair", "boot_L_skin", "boot_L_skirt", "boot_R_skin", "boot_R_skirt",
    "boot_L_self", "boot_R_self", "belt_skin", "belt_skirt",
    "buckle_skin", "buckle_skirt",
)


class R2aBootsTransferEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_evidence_keeps_coordinate_weights_and_exact_new_objects(self):
        r = self.report
        self.assertEqual(r["schema"], "r2a-boots-transfer/v1")
        self.assertEqual(r["output"]["blend"], "jk-girl-edited-boots.blend")
        align = r["coordinate_alignment"]
        self.assertIn("Rz(180", align["transform"])
        self.assertLess(max(align["rest_error_mm"].values()), 1e-3)
        for side in ("L", "R"):
            expected = {f"J_Bip_{side}_Foot", f"J_Bip_{side}_ToeBase",
                        f"J_Bip_{side}_LowerLeg"}
            w = r["weights"][side]
            self.assertEqual(w["vertices"], 1480)
            self.assertEqual(w["faces"], 1442)
            self.assertEqual(set(w["bones"]), expected)
            self.assertLess(w["max_weight_sum_error"], 1e-4)
        self.assertEqual(r["objects"]["R2a.Boot.L"]["matrix_world_rotation"], "Rz(180deg)")
        self.assertEqual(r["objects"]["R2a.Boot.R"]["matrix_world_rotation"], "Rz(180deg)")
        self.assertEqual(r["objects"]["R2a.Buckle.L"]["faces"], 108)
        for name in ("R2a.Boot.L", "R2a.Boot.R", "R2a.Belt.L", "R2a.Belt.R",
                     "R2a.Buckle.L", "R2a.Buckle.R"):
            self.assertEqual(r["objects"][name]["parent"], "Armature")
            self.assertIn("ARMATURE", r["objects"][name]["modifiers"])

    def test_preservation_keeps_hair_bow_shape_keys_rig_and_walk(self):
        p = self.report["preservation"]
        self.assertTrue(all(p["objects_unchanged"].values()))
        self.assertTrue(p["old_shoes_unchanged"])
        self.assertTrue(p["rig_bones_unchanged"])
        self.assertTrue(p["actions_preserved"])
        self.assertTrue(p["walk_active"])
        self.assertTrue(p["walk_pose_identical"])
        self.assertLess(p["walk_pose_max_abs_delta"], 1e-4)
        self.assertTrue(p["scene_range_fps_unchanged"])
        self.assertTrue(p["old_shoes_excluded_collection"])
        self.assertEqual(p["shape_keys"]["Face"]["count"], 57)
        self.assertIn("Bangs_Shorten_15pct", p["shape_keys"]["Hair001"]["names"])
        self.assertIn("Hem_Lengthen_50mm", p["shape_keys"]["Part_Skirt"]["names"])
        self.assertEqual(self.report["action"]["name"], "Walk_12f")
        self.assertEqual(self.report["action"]["frame_range"], [1.0, 13.0])
        self.assertEqual(self.report["action"]["tested_frames"], list(range(1, 13)))

    def test_rest_and_all_walk_frames_have_zero_new_contacts(self):
        r = self.report
        self.assertEqual([row["frame"] for row in r["walk"]], list(range(1, 13)))
        for name, value in r["rest"].items():
            if name in DEFECT_KEYS:
                self.assertEqual(value, 0, name)
        for row in r["walk"]:
            for key in DEFECT_KEYS:
                self.assertEqual(row[key], 0, (row["frame"], key))
        # Existing R2a layer contacts are baseline, not caused by the transfer.
        self.assertEqual(r["baseline_contacts"]["rest"],
                         {"skin_tops": 335, "skin_skirt": 72, "hair_face": 579, "bow_skin": 42})
        for key in ("skin_tops", "skin_skirt", "hair_face", "bow_skin"):
            self.assertEqual(r["baseline_contacts"]["walk_max"][key],
                             r["baseline_contacts"]["rest"][key])
        # Belt/buckle seating on the boot is intentional hardware contact.
        self.assertGreater(r["hardware_seating"]["rest"]["belt_boot"], 0)
        self.assertEqual(r["hardware_seating"]["rest"]["buckle_boot"], 18)
        self.assertEqual(r["hardware_seating"]["rest"]["buckle_belt"], 72)

    def test_motion_ground_clearance_and_reopen(self):
        r = self.report
        self.assertTrue(r["walk_summary"]["new_contact_free"])
        for name in ("R2a.Boot.L", "R2a.Boot.R"):
            self.assertGreater(r["walk_summary"]["max_boot_motion_mm"][name], 10)
            self.assertGreater(r["walk_summary"]["min_boot_z_m"][name],
                               r["baseline_original_shoe_min_z_m_walk"] - 0.001)
        self.assertTrue(r["reopen"]["verified"])
        self.assertTrue(r["reopen"]["old_shoes_collection_excluded"])

    def test_scripts_render_and_docs_registered(self):
        self.assertTrue(SCRIPT.is_file())
        script = SCRIPT.read_text(encoding="utf-8")
        for token in ("--boot-course", "R2a_Original_Shoes_Excluded", "Walk_12f",
                      "self_test=True", "Rz(180"):
            self.assertIn(token, script)
        self.assertTrue(RENDER.is_file())
        self.assertTrue(IMAGE.is_file())
        self.assertGreater(IMAGE.stat().st_size, 10000)
        text = DOC.read_text(encoding="utf-8")
        self.assertIn("## 21. R2a 短靴硬件与逐帧验证并行分支", text)
        self.assertIn("media/evidence/r2-vroid/r2a-edited-boots.webp", text)
        self.assertIn("media/evidence/r2-vroid/r2a-edited-boots.json", text)
        self.assertIn("jk-girl-edited-boots.blend", text)
        self.assertIn("未对 round5 统一角色的 34 帧", text)


if __name__ == "__main__":
    unittest.main()
