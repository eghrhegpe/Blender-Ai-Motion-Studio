import tempfile
import unittest
from pathlib import Path

from scripts import zero_rule_geometry_fixtures as fx
from scripts import zero_rule_study_models as models


class ZeroRuleStudySharedTests(unittest.TestCase):
    def test_fixture_registry_is_complete_and_buildable(self):
        names = fx.list_fixtures()
        for required in ("welded_table", "deco_wedge", "tilted_support",
                         "curved_arc", "segmented_beam", "adjacent_decoration",
                         "smooth_arc_sheet", "bracket_rib", "lamp"):
            self.assertIn(required, names)
        for name in names:
            built = fx.build_fixture(name)
            if built["kind"] == "cells":
                self.assertTrue(built["cells"], name)
            else:
                self.assertTrue(built["parts"] and built["parts"][0]["triangles"], name)

    def test_auto_detects_export_roots_and_catalog_cohorts(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "zero_roundX" / "cup" / "output" / "cup").mkdir(parents=True)
            (root / "zero_roundX" / "cup" / "output" / "cup" / "mesh.json").write_text("[]")
            (root / "zero-rule-Y" / "cable-tray" / "output" / "cable-tray").mkdir(parents=True)
            (root / "zero-rule-Y" / "cable-tray" / "output" / "cable-tray" / "mesh.json").write_text("[]")
            old = models.tempfile.gettempdir
            models.tempfile.gettempdir = lambda: td
            try:
                roots = models.discover_export_roots()
                found = models.discover_exported_models()
                cohorts = models.discover_cohorts()
            finally:
                models.tempfile.gettempdir = old
            self.assertIn((root / "zero_roundX").resolve(), roots)
            self.assertIn((root / "zero-rule-Y").resolve(), roots)
            self.assertEqual(found["cup"]["mesh_dir"].resolve(),
                             (root / "zero_roundX/cup/output/cup").resolve())
            self.assertIn("cup", cohorts["known_courses"])
            self.assertIn("cable-tray", cohorts["unseen_models"])

    def test_study_scripts_use_shared_fixtures_and_auto_roots(self):
        for rel in ("scripts/zero_rule_geometry_representation_study.py",
                    "scripts/zero_rule_structure_stability_study.py"):
            src = (Path(__file__).resolve().parents[1] / rel).read_text(encoding="utf-8")
            self.assertNotIn("/tmp/zero_round4", src)
            self.assertNotIn("/tmp/zero_round8", src)
            self.assertNotIn("--blind-root", src)
            self.assertIn("zero_rule_study_models", src)
            self.assertIn("zero_rule_geometry_fixtures", src)
            self.assertNotIn("def smooth_arc_sheet", src)
            self.assertNotIn("def segmented_beam_cells", src)


if __name__ == "__main__":
    unittest.main()
