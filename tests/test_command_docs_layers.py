# test-suite: unit order=77
"""Three-layer command knowledge contract: minimal entry -> group docs -> single-verb query."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
import command_catalog as catalog  # noqa: E402
import command_quickref as quickref  # noqa: E402
import doc_contract  # noqa: E402


def estimated_tokens(text):
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    return cjk + (len(text) - cjk) / 3.5


class CommandDocsLayersTest(unittest.TestCase):
    def test_six_authoring_categories_cover_every_verb_once(self):
        ids = [item["id"] for item in catalog.CATEGORIES]
        self.assertEqual(ids, ["geometry", "materials", "selection", "modifiers", "objects", "inspection"])
        seen = []
        for item in catalog.CATEGORIES:
            rows = catalog.category_rows(item["id"])
            self.assertTrue(rows, item["id"])
            seen.extend(row["name"] for row in rows)
        self.assertEqual(sorted(seen), sorted(catalog.names()))
        self.assertEqual(len(seen), len(set(seen)))

    def test_layer1_entry_is_compact_and_points_to_query_interface(self):
        text = (ROOT / "docs" / "FIRST-PASS.md").read_text(encoding="utf-8")
        tokens = estimated_tokens(text)
        self.assertGreaterEqual(tokens, 700, "FIRST-PASS.md should keep the minimal usable contract")
        self.assertLessEqual(tokens, 1500, "FIRST-PASS.md must stay a 1000-1500 token entry layer")
        for needle in ("--list", "--group", "--show", "COMMAND-QUICKREF.md"):
            self.assertIn(needle, text)

    def test_layer2_group_docs_are_generated_and_indexed(self):
        outputs = set(doc_contract.artifacts(ROOT))
        index = (ROOT / "docs" / "COMMAND-QUICKREF.md").read_text(encoding="utf-8")
        self.assertLessEqual(estimated_tokens(index), 1800)
        for item in catalog.CATEGORIES:
            rel = f"docs/commands/{item['id']}.md"
            self.assertIn(rel, outputs)
            self.assertTrue((ROOT / rel).is_file(), rel)
            self.assertEqual((ROOT / rel).read_text(encoding="utf-8"),
                             quickref.render_group(item["id"]))
            self.assertIn(f"](commands/{item['id']}.md)", index)

    def test_layer2_group_docs_do_not_carry_full_catalog_payload(self):
        group_text = quickref.render_group("materials")
        self.assertLessEqual(estimated_tokens(group_text), 1000)
        for verb in ("MATNEW", "MATCOLOR", "MATPROP", "MAT", "LINKMAT"):
            self.assertIn(verb, group_text)

    def test_layer3_single_verb_query_derives_exact_contract(self):
        text = quickref.render_command("MATPROP")
        for field in ("MATPROP", "两用", "roughness", "metallic", "导出写 Principled", "skirt"):
            self.assertIn(field, text)
        self.assertLessEqual(estimated_tokens(text), 260)
        self.assertEqual(quickref.render_command("MATPROP"),
                         quickref.render_command("matprop"))
        self.assertIn("未知命令", quickref.render_command("NOT_A_VERB"))

    def test_generated_group_docs_are_registered_with_doc_contract(self):
        registered = set(doc_contract.GENERATORS["command-quickref"]["outputs"])
        for item in catalog.CATEGORIES:
            self.assertIn(f"docs/commands/{item['id']}.md", registered)
        self.assertEqual(doc_contract.check(ROOT), [])


if __name__ == "__main__":
    unittest.main()