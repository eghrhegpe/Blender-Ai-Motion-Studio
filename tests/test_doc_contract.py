# test-suite: unit
"""One generation contract owns command registry, quickref and semantics ledger snapshots."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import doc_contract  # noqa: E402


class DocContractTest(unittest.TestCase):
    def test_every_generated_output_matches_its_generator(self):
        self.assertEqual(doc_contract.check(ROOT), [])
        files = doc_contract.artifacts(ROOT)
        for rel in ("docs/COMMAND-QUICKREF.md", "docs/semantics-ledger.json", "docs/SEMANTICS-LEDGER.md"):
            self.assertIn(rel, files)
            self.assertEqual((ROOT / rel).read_text(encoding="utf-8"), files[rel], rel)

    def test_registry_covers_every_verb_used_by_selected_courses(self):
        self.assertEqual(doc_contract.registry_problems(ROOT), [])
        used = doc_contract.course_verbs(ROOT)
        self.assertTrue(used)
        self.assertIn("ADD", used)

    def test_cli_check_exit_code(self):
        self.assertEqual(doc_contract.main(["--check", "--json"]), 0)

    def test_generated_outputs_are_registered(self):
        registered = {rel for item in doc_contract.GENERATORS.values() for rel in item["outputs"]}
        self.assertEqual(registered, set(doc_contract.artifacts(ROOT)))
        for name, item in doc_contract.GENERATORS.items():
            self.assertTrue((ROOT / item["owner"]).is_file(), name)


if __name__ == "__main__":
    unittest.main()
