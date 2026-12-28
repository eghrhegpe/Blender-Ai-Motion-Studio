# test-suite: unit
"""Literal source inputs, not translated GUI routes or fabricated dimensions."""
import copy
from pathlib import Path
import unittest

from engine.procedural_contract import load_bound
from scripts.archive_recipe_parameters import archive_recipe_cards, recipe_parameter_card
from scripts.teaching_facts import archive_replay_context

ROOT = Path(__file__).resolve().parents[1]


def cards(slug):
    p = ROOT / "courses" / slug / (slug + ".json")
    b = load_bound(p, source_only=True)
    return b, archive_recipe_cards(b, archive_replay_context(p, b))


class ArchiveRecipeParametersTests(unittest.TestCase):
    def test_actual_public_courses(self):
        for slug, count in (("n22-native-espresso",48),("n23-native-lamp",37),
                            ("n24-native-radio",58),("n25-native-fan",111)):
            bound, output = cards(slug)
            self.assertEqual(len(output), count)
            self.assertEqual(set(output), set(range(count)))
            self.assertTrue(all(x["basis"] == "bound-archive-recipe-input-v1" and "keys" not in x
                                and "measurement" not in x for x in output.values()))
            self.assertEqual(len(bound["events"]), count)

    def test_actual_parameter_examples(self):
        _, fan = cards("n25-native-fan")
        self.assertEqual(fan[41]["parameters"][:2], ["截面 6", "分段 20"])
        self.assertEqual(fan[43]["operation"], "原位复制")
        self.assertEqual(fan[69]["operation"], "原位复制")
        self.assertIn("宽度请求 1 mm", fan[105]["parameters"])
        self.assertEqual(fan[110]["parameters"], ["复用 Soft antique brass"])
        _, radio = cards("n24-native-radio")
        self.assertIn("宽度请求 12 mm", radio[4]["parameters"])
        self.assertIn("请求分段 3", radio[4]["parameters"])
        _, lamp = cards("n23-native-lamp")
        self.assertTrue(any(x["parameters"] == ["厚度请求 3 mm","向内","封边"] for x in lamp.values()))

    def test_invalid_or_unverified_events(self):
        slug = "n23-native-lamp"
        p = ROOT/"courses"/slug/(slug+".json")
        b = load_bound(p, source_only=True)
        c = archive_replay_context(p,b)
        altered = copy.deepcopy(b)
        altered["events"][0]["checkpointSha256"] = "f"*64
        self.assertFalse(archive_recipe_cards(altered,c))
        self.assertFalse(archive_recipe_cards(b,{}))
        self.assertIsNone(recipe_parameter_card({"type":"unknown"}))
        self.assertNotIn("宽度请求 nan mm",
                         recipe_parameter_card({"type":"autoBevel","mm":float("nan")})["parameters"])
        self.assertEqual(recipe_parameter_card({"type":"duplicateObjects","nodes":[1],"offset":[.1,0,0]})["operation"],"复制并移动")


if __name__ == "__main__":
    unittest.main()
