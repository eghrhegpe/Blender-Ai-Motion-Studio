# test-suite: unit order=15
"""Edge tests for shared Pages mirror budget selection policy."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mirror_budget  # noqa: E402

MB = 1024 * 1024


def entry(html=0, video=0, poster=0):
    assets = {
        "index.html": {"size": html},
        "lesson.mp4": {"size": video},
        "cover.jpg": {"size": poster},
    }
    return {"viewer": {"html": "index.html", "video": "lesson.mp4", "poster": "cover.jpg"},
            "assets": assets}


class MirrorBudgetTest(unittest.TestCase):
    def test_exact_budget_and_greedy_skip_then_fill_with_later_course(self):
        entries = {
            "big": entry(1000),
            "small-a": entry(300),
            "small-b": entry(300),
        }
        selected, excluded = mirror_budget.select(entries, 600, order_prefix=["big", "small-a", "small-b"])
        self.assertEqual(selected, ["small-a", "small-b"])
        self.assertIn("big", excluded)
        self.assertEqual(mirror_budget.viewer_bytes(entries["big"]), 1000)
        # Exact fit is accepted.
        selected, excluded = mirror_budget.select({"a": entry(600)}, 600)
        self.assertEqual(selected, ["a"])
        self.assertEqual(excluded, {})

    def test_path_order_hidden_catalog_and_site_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "courses").mkdir()
            (root / "courses" / "paths.json").write_text(json.dumps({
                "paths": [{"title": "p", "courses": ["beta", "alpha", "hidden-one"]}],
            }), encoding="utf-8")
            (root / "courses" / "catalog.json").write_text(json.dumps({
                "courses": {
                    "alpha": {"hidden": False}, "beta": {"hidden": False},
                    "hidden-one": {"hidden": True}, "zeta": {"hidden": False},
                },
            }), encoding="utf-8")
            (root / "site.json").write_text(json.dumps({
                "practice": {"mirror_budget_mb": 600 / MB},
                "paths": {"source": "courses/paths.json"},
            }), encoding="utf-8")
            entries = {
                "alpha": entry(300), "beta": entry(300), "hidden-one": entry(100), "zeta": entry(300),
            }
            selected, excluded = mirror_budget.select_for_root(entries, root)
            self.assertEqual(selected, ["beta", "alpha"])
            self.assertEqual(excluded, {"zeta": excluded["zeta"]})
            self.assertNotIn("hidden-one", selected)
            self.assertNotIn("hidden-one", excluded)

    def test_no_policy_selects_all_and_invalid_budget_raises(self):
        entries = {"b": entry(1), "a": entry(1)}
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(mirror_budget.select_for_root(entries, tmp), (["a", "b"], {}))
            Path(tmp, "site.json").write_text(json.dumps({"practice": {"mirror_budget_mb": 0}}), encoding="utf-8")
            with self.assertRaises(ValueError):
                mirror_budget.load_policy(tmp)

    def test_viewer_bytes_ignores_missing_asset_metadata(self):
        self.assertEqual(mirror_budget.viewer_bytes({"viewer": {"html": "x.html"}, "assets": {}}), 0)
        self.assertEqual(mirror_budget.viewer_bytes({"viewer": {"html": "x.html"},
                                                     "assets": {"x.html": {"size": 7}}}), 7)


if __name__ == "__main__":
    unittest.main()
