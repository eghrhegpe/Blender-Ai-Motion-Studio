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
sys.path.insert(0, str(ROOT / "scripts"))
import course_catalog  # noqa: E402
import semantics_ledger as ledger  # noqa: E402


class SemanticsLedgerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = ledger.build_ledger(ROOT)
        cls.by_id = {row["id"]: row for row in cls.built["courses"]}

    def test_generator_is_deterministic_and_repo_holds_no_copy(self):
        # The ledger is a view over course sources, emitted on demand. Computing it
        # twice must give identical bytes, and no stale copy may be committed.
        again = ledger.build_ledger()
        self.assertEqual(json.dumps(again, ensure_ascii=False, sort_keys=True),
                         json.dumps(self.built, ensure_ascii=False, sort_keys=True))
        self.assertEqual(ledger.render_markdown(again), ledger.render_markdown(self.built))
        self.assertFalse((ROOT / "docs/semantics-ledger.json").exists())
        self.assertFalse((ROOT / "docs/SEMANTICS-LEDGER.md").exists())

    def test_course_inventory_and_summary_shape(self):
        summary = self.built["summary"]
        # Course inventory is discovered from course sources, so adding a course
        # never requires editing this test; the semantic vocabulary stays explicit
        # because a new geometry semantic is a deliberate review gate.
        sources = {path.parent.name for path in course_catalog.source_paths(ROOT / "courses")}
        self.assertEqual(summary["courses"], len(sources))
        self.assertEqual(set(self.by_id), sources)
        self.assertEqual(summary["semantics"], len(self.built["semantics"]))
        self.assertEqual([row["id"] for row in self.built["semantics"]], [
            "envelope", "placement", "symmetry", "profile", "modifier_stack", "ray_section", "topology",
            "self_intersection", "opening_loop", "seam", "shell", "cavity", "control_cage", "contact",
            "assembly", "selection"])
        self.assertEqual(summary["uncovered_semantics"], [])
        self.assertEqual(summary["single_course_semantics"], {"seam": ["tshirt-d"]})
        self.assertEqual(len(summary["shared_semantics"]),
                         len(self.built["semantics"]) - len(summary["single_course_semantics"]))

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
        # Exact lists come from the data; the baseline courses below must stay
        # visible as unconstrained, and a newly added course must not be dropped.
        self.assertLessEqual({"cup", "skirt"},
                             set(summary["courses_without_lesson_expect"]))
        self.assertLessEqual({"bow", "cup", "skirt"},
                             set(summary["courses_without_topology_rule"]))
        lesson_less = sorted(cid for cid, row in self.by_id.items()
                             if not row["layers"].get("lesson"))
        self.assertEqual(summary["courses_without_lesson_expect"], lesson_less)
        nightstand = self.by_id["nightstand"]["declared"]
        for semantic in ("envelope", "placement", "topology", "assembly"):
            self.assertEqual(nightstand[semantic], ["lesson"])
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
