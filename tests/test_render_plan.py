"""Phase A RenderPlan contract tests and layout/golden baseline guards."""
from dataclasses import FrozenInstanceError
import ast
import hashlib
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "tools"))
import render_plan  # noqa: E402
import layout_audit  # noqa: E402

BASELINE_PATH = ROOT / "tests" / "render_plan_phase_a_baseline.json"
NOTO_REGULAR = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
NOTO_BOLD = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")


def small_spec():
    return {
        "schema": 1, "id": "unit-small", "surface": "test",
        "canvas": {"w": 400, "h": 300},
        "safe_area": {"top": 10, "right": 10, "bottom": 10, "left": 10},
        "theme": "studio",
        "regions": {
            "stage": {"rect": [10, 10, 200, 150], "priority": "P0",
                      "content": "model", "overflow": "clip", "min_size": [100, 80]},
            "title": {"rect": [10, 170, 380, 40], "priority": "P1",
                      "content": "title", "overflow": "shrink", "font_size": 24},
            "hint": {"rect": [10, 220, 200, 30], "priority": "P2",
                     "content": "hint", "overflow": "shrink"},
        },
    }


class SchemaContractTests(unittest.TestCase):
    def assert_bad(self, spec, fragment):
        with self.assertRaises(render_plan.LayoutError) as caught:
            render_plan.validate_spec(spec)
        self.assertIn(fragment, str(caught.exception))

    def test_valid_spec_resolves_immutably_in_priority_order(self):
        plan = render_plan.resolve(small_spec())
        self.assertEqual(plan.id, "unit-small")
        self.assertEqual([r.priority for r in plan.regions], ["P0", "P1", "P2"])
        self.assertEqual([r.name for r in plan.regions], ["stage", "title", "hint"])
        self.assertEqual(plan.region("title").rect, (10.0, 170.0, 380.0, 40.0))
        self.assertEqual([r.name for r in plan.by_priority("P1")], ["title"])
        with self.assertRaises(FrozenInstanceError):
            plan.id = "changed"
        with self.assertRaises(FrozenInstanceError):
            plan.regions[0].x = 0
        self.assertEqual(plan.to_dict()["canvas"], {"w": 400, "h": 300})

    def test_fingerprint_is_stable_and_changes_with_geometry(self):
        a = render_plan.resolve(small_spec())
        b = render_plan.resolve(small_spec())
        self.assertEqual(a.fingerprint, b.fingerprint)
        changed = small_spec()
        changed["regions"]["title"]["rect"] = [10, 170, 380, 41]
        self.assertNotEqual(a.fingerprint, render_plan.resolve(changed).fingerprint)

    def test_rejects_bad_schema_fields_and_ranges(self):
        self.assert_bad({**small_spec(), "schema": 2}, "schema must be 1")
        self.assert_bad({**small_spec(), "extra": 1}, "unknown field")
        spec = small_spec(); del spec["regions"]
        self.assert_bad(spec, "missing regions")
        spec = small_spec(); spec["regions"]["title"]["priority"] = "P9"
        self.assert_bad(spec, "priority must be one of")
        spec = small_spec(); spec["regions"]["title"]["overflow"] = "scale"
        self.assert_bad(spec, "overflow must be one of")
        spec = small_spec(); spec["regions"]["title"]["rect"] = [10, 170, 381, 40]
        self.assert_bad(spec, "exceeds safe_area")
        spec = small_spec(); spec["regions"]["title"]["rect"] = [-1, 170, 10, 10]
        self.assert_bad(spec, "start inside the canvas")
        spec = small_spec(); spec["regions"]["title"]["font_size"] = 0
        self.assert_bad(spec, "font_size must be a positive number")

    def test_p0_requires_min_size_and_infeasible_p0_raises(self):
        spec = small_spec()
        del spec["regions"]["stage"]["min_size"]
        self.assert_bad(spec, "P0 region 'stage' must declare min_size")
        spec = small_spec()
        spec["regions"]["stage"]["min_size"] = [201, 150]
        with self.assertRaises(render_plan.LayoutError) as caught:
            render_plan.resolve(spec)
        message = str(caught.exception)
        self.assertIn("P0 region 'stage' does not fit", message)
        self.assertIn("layout infeasible", message)

    def test_assert_visible_priority_reports_missing_regions(self):
        plan = render_plan.resolve(small_spec())
        render_plan.assert_visible_priority(plan, ["stage", "title"])
        with self.assertRaises(render_plan.LayoutError) as caught:
            render_plan.assert_visible_priority(plan, ["stage", "missing"])
        self.assertIn("missing", str(caught.exception))

    def test_module_is_pure_standard_library(self):
        tree = ast.parse((ROOT / "engine" / "render_plan.py").read_text(encoding="utf8"))
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
        self.assertTrue(imports <= {"__future__", "dataclasses", "typing", "hashlib", "json"}, imports)


class PhaseABaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE_PATH.read_text(encoding="utf8"))

    def test_baseline_covers_all_surfaces_and_matches_current_facts(self):
        self.assertEqual(self.baseline["schema"], 1)
        self.assertEqual(self.baseline["phase"], "A")
        specs = self.baseline["surfaces"]
        self.assertEqual(set(specs), {"master_video", "share_compact", "share_vertical", "web_player"})
        for name, spec in specs.items():
            render_plan.validate_spec(spec)
            resolved = render_plan.resolve(spec)
            self.assertEqual(self.baseline["resolved_fingerprints"][name], resolved.fingerprint, name)
        current = layout_audit.build_specs(specs["web_player"]["metadata"]["responsive"])
        self.assertEqual(current, specs)

    def test_extracted_master_facts_match_current_renderer_source(self):
        cut = (ROOT / "engine" / "cut.py").read_text(encoding="utf8")
        hud = (ROOT / "engine" / "op_hud.py").read_text(encoding="utf8")
        for fragment in (
            "Image.new('RGB',(1440,810),ink)",
            "canvas.paste(im,(480,0))",
            "box(960,0,480,810,panel)",
            "tx(1000,201,st['title'],39)",
            "y=322+j*108",
            "box(1001,y-35,151,76,",
            "tx(1077,y+offset,key, min(34,",
            "tx(1174,y,label,min(23,",
            "box(1002,119,394,3,rule)",
        ):
            self.assertIn(fragment, cut)
        self.assertIn("x, y, w, h = 22, 64, 268, 88", hud)
        self.assertIn("while size > 11 and font(size, bold).getlength(text) > limit", hud)

    def test_extracted_share_facts_match_current_renderer_source(self):
        share = (ROOT / "engine" / "share.py").read_text(encoding="utf8")
        for fragment in (
            "GIF_WIDTH = 480", "VERT_W, VERT_H = 1080, 1920",
            "left, right = 64, 150", "stage_top = 236", "kf = font(44)",
            "cap_h, gap, row_gap = 96, 18, 18", "d.text((left, 1610),",
        ):
            self.assertIn(fragment, share)
        sys.path.insert(0, str(ROOT / "engine"))
        import share as share_mod
        geo = share_mod.compact_geometry(480)
        self.assertEqual(geo, dict(k=1.0, stage_h=405, strip_h=132, height=537, pad=12,
                                   title_h=34, gap=8, cap_h=42, gap2=6, hint_h=22, bottom=8))
        spec = self.baseline["surfaces"]["share_compact"]
        self.assertEqual(spec["canvas"], {"w": 480, "h": 537})
        self.assertEqual(spec["regions"]["stage"]["rect"], [0, 0, 480, 405])
        self.assertEqual(spec["regions"]["title_row"]["rect"], [12, 417, 456, 34])
        self.assertEqual(spec["regions"]["key_row"]["rect"], [12, 459, 456, 42])
        self.assertEqual(spec["regions"]["hint_row"]["rect"], [12, 507, 456, 22])

    def test_extracted_web_facts_match_css_and_measured_breakpoints(self):
        css = (ROOT / "engine" / "viewer.css").read_text(encoding="utf8")
        for fragment in (
            "header{height:82px;gap:24px}",
            ".pair{display:grid;grid-template-columns:1fr 1fr;gap:16px}",
            "video,.stage{display:block;width:100%;aspect-ratio:16/9}",
            "@media(max-width:950px){.pair{grid-template-columns:1fr}",
            "@media(max-width:550px)",
        ):
            self.assertIn(fragment, css)
        responsive = self.baseline["surfaces"]["web_player"]["metadata"]["responsive"]
        self.assertEqual(set(responsive), {"1440", "900", "500"})
        # 1440: two columns; <=950: stacked single column; <=550: compact header still 60px.
        pair_1440 = responsive["1440"]["boxes"][".pair section"]
        self.assertEqual(len(pair_1440), 2)
        self.assertLess(pair_1440[0]["box"]["x"], pair_1440[1]["box"]["x"])
        self.assertAlmostEqual(pair_1440[0]["box"]["y"], pair_1440[1]["box"]["y"], delta=1)
        pair_900 = responsive["900"]["boxes"][".pair section"]
        self.assertEqual(len(pair_900), 2)
        self.assertLess(pair_900[0]["box"]["y"] + pair_900[0]["box"]["height"], pair_900[1]["box"]["y"] + 1)
        self.assertEqual(responsive["900"]["boxes"]["header"][0]["box"]["height"], 60)
        self.assertEqual(responsive["500"]["scroll"]["w"], 500)
        # No horizontal overflow at any measured width.
        for width, entry in responsive.items():
            self.assertLessEqual(entry["scroll"]["w"], int(width), width)

    def test_master_golden_baseline_covers_three_courses_and_roles(self):
        master = self.baseline["golden"]["master_video"]
        self.assertEqual(set(master["courses"]), {"goblet", "tshirt-d", "skirt"})
        self.assertEqual(master["environment"]["output_size"], [1440, 810])
        self.assertEqual(master["environment"]["fps"], 30)
        for cid, course in master["courses"].items():
            self.assertGreaterEqual(course["steps"], 35, cid)
            roles = [f["role"] for f in course["frames"]]
            self.assertEqual(roles, ["intro", "first_step", "longest_title_step", "last_step"], cid)
            for frame in course["frames"]:
                self.assertEqual(len(frame["rgb_sha256"]), 64, (cid, frame["frame"]))
                int(frame["rgb_sha256"], 16)
            self.assertEqual(course["frames"][0]["frame"], 0)

    def test_web_golden_screenshots_exist_and_are_nonempty_webp(self):
        golden = self.baseline["golden"]["web_player"]
        self.assertEqual(set(golden["responsive"]), {"1440", "900", "500"})
        for rel in golden["screenshots"]:
            path = ROOT / rel
            self.assertTrue(path.is_file(), rel)
            data = path.read_bytes()
            self.assertGreater(len(data), 1000, rel)
            self.assertEqual(data[:4], b"RIFF")
            self.assertEqual(data[8:12], b"WEBP")


@unittest.skipUnless(NOTO_REGULAR.is_file() and NOTO_BOLD.is_file(), "pinned Noto CJK fonts are not available")
class ShareGoldenBaselineTests(unittest.TestCase):
    def test_share_golden_hashes_match_baseline(self):
        baseline = json.loads(BASELINE_PATH.read_text(encoding="utf8"))
        recorded = baseline["golden"]["share"]
        current = layout_audit.share_golden_hashes()
        self.assertIsNotNone(current)
        self.assertEqual(current["legacy_samples"], recorded["legacy_samples"])
        self.assertEqual(current["production_course_longest_titles"], recorded["production_course_longest_titles"])
        # Keep continuity with the pre-existing Theme golden assertions.
        self.assertEqual(recorded["legacy_samples"]["compact"]["rgb_sha256"],
                         "62e4c6266b65219bb2f309eedcdf755894d367367d87bf15678ccfe0f551884c")
        self.assertEqual(recorded["legacy_samples"]["vertical"]["rgb_sha256"],
                         "d64dda5104390d48648f70409cb9394600fb93412af5850785cb111a70251dbc")


if __name__ == "__main__":
    unittest.main()
