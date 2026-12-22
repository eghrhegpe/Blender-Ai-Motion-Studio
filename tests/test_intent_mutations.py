# test-suite: unit order=29
"""Unit coverage for the geometry-intent mutation harness (no Blender needed)."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("intent_mutations", ROOT / "scripts/intent_mutations.py")
im = importlib.util.module_from_spec(spec)
spec.loader.exec_module(im)


class MutationDefinitionTests(unittest.TestCase):
    def lesson(self, course):
        return json.loads(im.COURSES[course].read_text(encoding="utf-8"))

    def test_lamp_mutations_hit_the_intended_commands(self):
        base = self.lesson("lamp")
        mutants = {m["id"]: m for m in im.mutants_for("lamp")}
        self.assertEqual(len(mutants), 5)
        self.assertEqual(len({m["id"] for m in mutants.values()}), 5)

        closed = im.apply_mutant(base, mutants["lamp-close-bottom"])
        cmds = [s["cmd"] for s in closed["chapters"][2]["steps"]]
        self.assertNotIn("DELETE_FACE", cmds)
        self.assertEqual(cmds, [s["cmd"] for s in base["chapters"][2]["steps"] if s["cmd"] != "DELETE_FACE"])

        wrong = im.apply_mutant(base, mutants["lamp-wrong-modifier-order"])
        self.assertNotIn("MODUP", [s["cmd"] for s in wrong["chapters"][2]["steps"]])

        no_bevel = im.apply_mutant(base, mutants["lamp-remove-bevelmod"])
        bevel_cmds = [s["cmd"] for s in no_bevel["chapters"][2]["steps"] if s["cmd"].startswith("BEVMOD")]
        self.assertEqual(bevel_cmds, [])
        self.assertIn("BEVMOD 0.008 2 30", [s["cmd"] for s in no_bevel["chapters"][1]["steps"]])

        shifted = im.apply_mutant(base, mutants["lamp-shift-shade"])
        self.assertIn("G Z 1.54", [s["cmd"] for s in shifted["chapters"][2]["steps"]])

        thin = im.apply_mutant(base, mutants["lamp-thin-wall"])
        self.assertIn("SOLID 0.002 -1", [s["cmd"] for s in thin["chapters"][2]["steps"]])
        # Base lesson is never mutated.
        self.assertIn("DELETE_FACE", [s["cmd"] for s in base["chapters"][2]["steps"]])

    def test_goblet_mutations_hit_the_intended_commands(self):
        base = self.lesson("goblet")
        mutants = {m["id"]: m for m in im.mutants_for("goblet")}
        self.assertEqual(len(mutants), 5)

        no_fill = im.apply_mutant(base, mutants["goblet-remove-fill"])
        self.assertNotIn("FILL", [s["cmd"] for s in no_fill["chapters"][3]["steps"]])
        no_solid = im.apply_mutant(base, mutants["goblet-remove-solidify"])
        self.assertEqual([s["cmd"] for s in no_solid["chapters"][4]["steps"]], ["SUB 1", "SMOOTH"])
        no_sub = im.apply_mutant(base, mutants["goblet-remove-subsurf"])
        self.assertEqual([s["cmd"] for s in no_sub["chapters"][4]["steps"]], ["SOLID 0.02 -1", "SMOOTH"])
        raised = im.apply_mutant(base, mutants["goblet-move-base-up"])
        self.assertIn("G Z 0.12", [s["cmd"] for s in raised["chapters"][0]["steps"]])
        rim = im.apply_mutant(base, mutants["goblet-shrink-rim"])
        self.assertIn("S XY 0.80", [s["cmd"] for s in rim["chapters"][2]["steps"]])
        self.assertIn("S XY 1.036", [s["cmd"] for s in base["chapters"][2]["steps"]])

    def test_contract_matching_and_summary(self):
        self.assertTrue(im.contract_matches("modifiers", "ValueError: Chapter 3 灯罩 modifiers ['SOLIDIFY', 'SUBSURF'] != expected"))
        self.assertTrue(im.contract_matches("rays", "ValueError: Chapter 3 灯罩 ray 底部开口进内腔 hits [] != expected"))
        self.assertTrue(im.contract_matches("center", "ValueError: Chapter 1 高脚花器 center [0, 0, 0.125] != expected"))
        self.assertFalse(im.contract_matches("size", "ValueError: Chapter 3 灯罩 modifiers ..."))
        self.assertEqual(im.actual_contract("Traceback...\nValueError: Chapter 3 灯罩 modifiers ['SUBSURF']"), "modifiers")
        self.assertEqual(im.actual_contract("ValueError: Chapter 3 灯罩 ray 底部开口进内腔 hits []"), "rays")
        self.assertEqual(im.actual_contract("ValueError: Chapter 3 灯罩 size [1] != expected [2]"), "size")
        self.assertEqual(im.actual_contract("ValueError: Chapter 1 高脚花器 center [0] != expected [1]"), "center")
        records = [
            {"id": "a", "rejected": True, "export_failed": False, "expected_contract": "rays", "matched_contract": True},
            {"id": "b", "rejected": False, "export_failed": False, "expected_contract": "modifiers", "matched_contract": False},
            {"id": "c", "rejected": False, "export_failed": True, "expected_contract": "size", "matched_contract": False},
        ]
        summary = im.summarize(records)
        self.assertEqual(summary["valid"], 2)
        self.assertEqual(summary["rejected"], 1)
        self.assertEqual(summary["survived"], ["b"])
        self.assertEqual(summary["invalid_export"], ["c"])
        self.assertAlmostEqual(summary["rejection_rate"], 0.5)


if __name__ == "__main__":
    unittest.main()
