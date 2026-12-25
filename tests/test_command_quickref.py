# test-suite: unit
"""Command catalog: single source of truth for the one-page quick reference.

Runs in the Blender-free fast gate.  The catalog must cover exactly the verbs
``engine/scene.py`` accepts (extracted with an AST, so adding an engine verb
without documenting it fails here) and every verb any course source uses.  The
recorded docs/COMMAND-QUICKREF.md must equal a fresh render, and both entry
documents must stay within a small token budget so a new AI course author does
not have to read the whole manual first.
"""
import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
import command_catalog as catalog  # noqa: E402
import command_quickref as quickref  # noqa: E402

MODES = {catalog.MODE_OBJECT, catalog.MODE_EDIT, catalog.MODE_BOTH}


def _string_literals(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        found = set()
        for element in node.elts:
            found |= _string_literals(element)
        return found
    return set()


def engine_verbs(source):
    """Verbs engine/scene.py accepts, from op comparisons plus primitives/presets."""
    tree = ast.parse(source)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "op":
            for operator, comparator in zip(node.ops, node.comparators):
                if isinstance(operator, (ast.Eq, ast.In)):
                    found |= {value for value in _string_literals(comparator)
                              if value.isupper() or len(value) <= 2}
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id in ("primitives", "presets")
                and isinstance(node.value, ast.Dict)):
            found |= {key.value for key in node.value.keys if isinstance(key, ast.Constant)}
    return found


def course_verbs(root=ROOT):
    verbs = set()
    for path in quickref.course_sources(root):
        import json
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if data.get("kind") == "procedural":
            continue  # event ranges are not DSL commands
        for chapter in data.get("chapters", []):
            for step in chapter.get("steps", []):
                verbs.add(step["cmd"].split()[0])
    return verbs


def estimated_tokens(path):
    text = Path(path).read_text(encoding="utf-8")
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    return cjk + (len(text) - cjk) / 3.5


class CommandQuickrefTest(unittest.TestCase):
    def test_catalog_covers_exactly_engine_verbs(self):
        source = (ROOT / "engine" / "scene.py").read_text(encoding="utf-8")
        engine = engine_verbs(source)
        names = catalog.names()
        self.assertEqual(len(names), len(set(names)), "duplicate catalog entries")
        self.assertEqual(set(names), engine,
                         "engine/command_catalog.py must document every engine verb (and nothing else)")
        self.assertGreaterEqual(len(names), 60)

    def test_catalog_covers_every_verb_used_by_courses(self):
        missing = sorted(course_verbs() - set(catalog.names()))
        self.assertEqual(missing, [], "courses use verbs missing from engine/command_catalog.py")

    def test_catalog_rows_are_complete_and_grouped(self):
        for row in catalog.CATALOG:
            with self.subTest(verb=row["name"]):
                self.assertIn(row["group"], catalog.GROUPS)
                self.assertIn(row["mode"], MODES)
                for field in ("syntax", "defaults", "note"):
                    self.assertTrue(str(row[field]).strip(), field)
                self.assertTrue(row["syntax"].startswith(row["name"]))
        grouped = [row["name"] for _, rows in catalog.grouped() for row in rows]
        self.assertEqual(grouped, list(catalog.names()), "every catalog row must belong to one rendered group")

    def test_recorded_quickref_matches_generator(self):
        recorded = (ROOT / "docs" / "COMMAND-QUICKREF.md").read_text(encoding="utf-8")
        self.assertEqual(recorded, quickref.render_markdown())

    def test_examples_column_is_discovered_from_courses(self):
        examples = quickref.verb_examples()
        used = course_verbs()
        for verb in sorted(used):
            self.assertTrue(examples.get(verb), f"{verb} is used by a course but has no example")
        markdown = quickref.render_group("geometry", examples)
        self.assertIn("| `ADD` | 物体 |", markdown)
        index = quickref.render_markdown(examples)
        self.assertIn("](commands/geometry.md)", index)

    def test_entry_documents_fit_the_read_budget(self):
        quickref_tokens = estimated_tokens(ROOT / "docs" / "COMMAND-QUICKREF.md")
        firstpass_tokens = estimated_tokens(ROOT / "docs" / "FIRST-PASS.md")
        self.assertLessEqual(quickref_tokens, 4000, "COMMAND-QUICKREF.md grew past one page (~4k tokens)")
        self.assertLessEqual(firstpass_tokens, 2600, "FIRST-PASS.md grew past one page (~2.6k tokens)")

    def test_entry_documents_keep_headroom_for_next_verb(self):
        quickref_tokens = estimated_tokens(ROOT / "docs" / "COMMAND-QUICKREF.md")
        firstpass_tokens = estimated_tokens(ROOT / "docs" / "FIRST-PASS.md")
        self.assertLessEqual(quickref_tokens, 3800,
                             "COMMAND-QUICKREF.md headroom below 200 tokens; trim before adding wording")
        self.assertLessEqual(firstpass_tokens, 2500,
                             "FIRST-PASS.md headroom below 100 tokens; trim before adding wording")


if __name__ == "__main__":
    unittest.main()