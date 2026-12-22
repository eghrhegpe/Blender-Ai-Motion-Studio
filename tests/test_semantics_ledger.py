# test-suite: unit geometry order=43
"""Cross-course geometry semantics ledger: static source of truth + recorded files.

Runs in the Blender-free fast gate. The recorded ledger/markdown must equal a
fresh build from the current course sources, so the ledger cannot silently
drift when lessons, judgment cards, structure contracts or vessel contracts
change.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import semantics_ledger as ledger  # noqa: E402


class SemanticsLedgerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = ledger.build_ledger(ROOT)
        cls.by_id = {row["id"]: row for row in cls.built["courses"]}

    def test_recorded_json_and_markdown_match_generator(self):
        recorded = json.loads((ROOT / "docs/semantics-ledger.json").read_text(encoding="utf-8"))
        self.assertEqual(recorded, self.built)
        self.assertEqual((ROOT / "docs/SEMANTICS-LEDGER.md").read_text(encoding="utf-8"),
                         ledger.render_markdown(self.built))

    def test_course_inventory_and_summary_shape(self):
        summary = self.built["summary"]
        self.assertEqual(summary["courses"], 19)
        self.assertEqual(summary["semantics"], 15)
        self.assertEqual(len(self.built["semantics"]), 15)
        self.assertEqual(set(self.by_id), {
            "bow", "cable-tray", "chair", "cup", "desk", "dual-axis-lamp", "folding-stand", "goblet", "goblet_cavity", "lamp",
            "mug", "nightstand", "paired-support", "shelf", "skirt", "tshirt-b", "tshirt-b2", "tshirt-c", "tshirt-d"})
        self.assertEqual(summary["uncovered_semantics"], [])
        self.assertEqual(summary["single_course_semantics"], {"seam": ["tshirt-d"]})
        self.assertEqual(len(summary["shared_semantics"]), 14)

    def test_known_layer_facts(self):
        goblet = self.by_id["goblet"]["declared"]
        self.assertEqual(goblet["ray_section"], ["lesson", "vessel"])
        self.assertEqual(goblet["cavity"], ["vessel"])
        self.assertEqual(goblet["control_cage"], ["vessel"])
        self.assertEqual(goblet["contact"], ["vessel"])
        self.assertEqual(goblet["topology"], ["structure", "vessel"])
        self.assertEqual(goblet["opening_loop"], ["judgment", "structure"])
        tshirt_d = self.by_id["tshirt-d"]["declared"]
        self.assertEqual(tshirt_d["seam"], ["judgment"])
        self.assertEqual(tshirt_d["opening_loop"], ["judgment", "structure"])
        self.assertEqual(tshirt_d["shell"], ["judgment", "structure"])
        self.assertEqual(self.by_id["lamp"]["declared"]["ray_section"], ["lesson"])
        self.assertEqual(self.by_id["lamp"]["declared"]["modifier_stack"], ["lesson", "structure"])

    def test_unconstrained_courses_are_reported_not_hidden(self):
        summary = self.built["summary"]
        self.assertEqual(summary["courses_without_lesson_expect"],
                         ["cup", "nightstand", "skirt"])
        self.assertEqual(summary["courses_without_topology_rule"],
                         ["bow", "cup", "nightstand", "skirt"])
        self.assertEqual(self.by_id["nightstand"]["declared"], {})
        desk=self.by_id["desk"]["declared"]
        for semantic in ("envelope", "placement", "ray_section", "topology", "self_intersection"):
            self.assertEqual(desk[semantic], ["lesson"])

    def test_vessel_contract_is_parsed_not_imported(self):
        source = (ROOT / "tools/semantics_ledger.py").read_text(encoding="utf-8")
        self.assertIn("ast.literal_eval", source)
        for forbidden in ("importlib", "runpy", "spec_from_file_location", "subprocess"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
