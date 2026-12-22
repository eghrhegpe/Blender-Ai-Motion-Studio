# test-suite: unit geometry order=38
"""Generator-level checks for the cross-course automatic mutant builder (no Blender)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import auto_intent_mutations as aim  # noqa: E402


class AutoIntentGeneratorTests(unittest.TestCase):
    def test_each_course_generates_independent_unique_mutants(self):
        for course, path in aim.COURSES.items():
            lesson = json.loads(path.read_text(encoding="utf-8"))
            cands = aim.generate_mutants(lesson)
            self.assertGreaterEqual(len(cands), 6, course)
            ids = [c[0] for c in cands]
            self.assertEqual(len(ids), len(set(ids)), course)
            original = json.dumps(lesson, sort_keys=True)
            for mid, desc, fn in cands:
                mutated = fn()
                self.assertIsNot(mutated, lesson)
                self.assertNotEqual(json.dumps(mutated, sort_keys=True), original, (course, mid))
                self.assertEqual(json.dumps(lesson, sort_keys=True), original, "generator mutated source")
            joined = " ".join(ids)
            self.assertIn("thin-", joined, course)
            self.assertIn("shift-z", joined, course)

    def test_contracts_cover_formal_courses(self):
        contracts = json.loads(aim.CONTRACTS.read_text(encoding="utf-8"))
        self.assertEqual(set(contracts), set(aim.COURSES))
        for course, contract in contracts.items():
            self.assertTrue(contract["objects"], course)
            for name, item in contract["objects"].items():
                self.assertTrue(item.get("topology"), (course, name))


if __name__ == "__main__":
    unittest.main()
