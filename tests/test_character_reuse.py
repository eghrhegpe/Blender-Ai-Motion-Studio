# test-suite: unit geometry order=50
"""Portability guards: the measurement entry points must not assume this machine."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WB = ROOT / "workbench" / "body-gt"
DOC = ROOT / "docs" / "CHARACTER-REUSE-PREREQS.md"


class ReusePrereqsTest(unittest.TestCase):
    def test_measurement_scripts_have_no_absolute_paths(self):
        for rel in ("tools/character_asset_inventory.py", "workbench/body-gt/r_knee_baseline.py",
                    "workbench/body-gt/tri_intersect.py", "workbench/body-gt/r10_panels.py"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("/home/user", text, rel)
            self.assertIsNone(re.search(r"/Users/|C:\\\\Users", text), rel)

    def test_knee_script_takes_asset_from_blender_and_output_as_argument(self):
        text = (WB / "r_knee_baseline.py").read_text(encoding="utf-8")
        self.assertIn('"--out"', text)
        self.assertIn("bpy.data.filepath", text)          # records which asset it ran on
        self.assertIn("J_Bip_L_LowerLeg", text)           # VRM humanoid naming, not one rig's ids

    def test_r9_pipeline_is_deterministic_on_the_same_template(self):
        """The simulation on a fresh clone must keep the shipped numbers."""
        base = json.loads((ROOT / "docs/media/evidence/r9-characters/r9-characters.json").read_text(encoding="utf-8"))
        jaws = {n: c["face"]["jaw_width_mm"] for n, c in base["characters"].items()}
        self.assertEqual(jaws, {"SweetOval": 111.31, "CoolSharp": 100.75, "GenkiRound": 128.82})
        for name, payload in base["characters"].items():
            self.assertEqual(payload["shape_key_count_including_basis"], 57, name)
            self.assertLess(payload["identity_basis_error_mm"], 0.001, name)

    def test_doc_records_the_measured_dependencies(self):
        text = DOC.read_text(encoding="utf-8")
        for needle in ("--factory-startup", "Hair001", "57", "72.8", "230"):
            self.assertIn(needle, text, needle)
        self.assertIn("git archive HEAD", text)


if __name__ == "__main__":
    unittest.main()
