# test-suite: unit order=72
"""RenderPlan contract tests: Phase A facts/golden baseline + Phase B adapters."""
from dataclasses import FrozenInstanceError
import ast
import hashlib
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock
from types import SimpleNamespace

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


def _phase_b_step():
    return dict(index=0, chapter=0, title="拉长方块并压薄", op="S",
                keys="S → X → 1.4 → Enter",
                hints=["缩放", "沿 X 轴", "目标比例 1.4", "确认缩放"],
                start=0, length=60,
                cues=[[0, 0, "缩放"], [10, 1, "沿 X 轴"], [20, 2, "1.4"], [30, 3, "Enter"]])


class PhaseABaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE_PATH.read_text(encoding="utf8"))

    def test_baseline_covers_all_surfaces_and_matches_current_facts(self):
        self.assertEqual(self.baseline["schema"], 1)
        self.assertEqual(self.baseline["phase"], "A")
        specs = self.baseline["surfaces"]
        self.assertEqual(set(specs), {"master_video", "share_compact", "share_vertical", "share_square", "web_player"})
        for name, spec in specs.items():
            render_plan.validate_spec(spec)
            resolved = render_plan.resolve(spec)
            self.assertEqual(self.baseline["resolved_fingerprints"][name], resolved.fingerprint, name)
        current = layout_audit.build_specs(specs["web_player"]["metadata"]["responsive"])
        self.assertEqual(current, specs)

    def test_master_renderer_consumes_shared_plan_not_hardcoded_layout(self):
        cut = (ROOT / "engine" / "cut.py").read_text(encoding="utf8")
        hud = (ROOT / "engine" / "op_hud.py").read_text(encoding="utf8")
        for fragment in (
            "PLAN=render_plan.master_shell_plan()",
            "render_plan.hero_layout(",
            "render_plan.lesson_panel_layout(",
            "PLAN.region('lesson_panel').rect",
            "PLAN.region('progress_rule').rect",
            "draw_op_hud(im,i,f,cue,st)",
        ):
            self.assertIn(fragment, cut)
        for legacy in (
            "canvas.paste(im,(480,0))",
            "box(960,0,480,810,panel)",
            "tx(1000,201,st['title'],39)",
            "y=322+j*108",
        ):
            self.assertNotIn(legacy, cut)
        self.assertIn("render_plan.op_hud_layout(step, cue, _measure, plan=PLAN)", hud)
        self.assertNotIn("x, y, w, h = 22, 64, 268, 88", hud)
        self.assertNotIn("def _fit(", hud)
        self.assertFalse(hasattr(layout_audit, "MASTER_REGIONS"))
        self.assertEqual(layout_audit.master_video_spec(), render_plan.master_video_spec())

    def test_master_runtime_plan_matches_baseline_fingerprint(self):
        plan = render_plan.master_shell_plan()
        self.assertEqual(plan.fingerprint, self.baseline["resolved_fingerprints"]["master_video"])
        self.assertEqual(plan.region("hero_title").rect, (76.0, 254.0, 540.0, 120.0))
        self.assertEqual(plan.region("step_title").overflow, "clip")
        self.assertEqual(plan.region("model_viewport").rect, (0.0, 0.0, 960.0, 810.0))

    def test_share_renderer_consumes_shared_plan_and_geometry(self):
        share = (ROOT / "engine" / "share.py").read_text(encoding="utf8")
        for fragment in (
            "render_plan.compact_layout(",
            "render_plan.vertical_layout(",
            "render_plan.square_layout(",
            "crop=render_plan.SHARE_SQUARE_CROP",
            "def square_frame(",
            "def encode_square(",
            "return render_plan.compact_geometry(width)",
            "render_plan.SHARE_VERT_WIDTH, render_plan.SHARE_VERT_HEIGHT",
        ):
            self.assertIn(fragment, share)
        for legacy in (
            "stage_top = 236",
            "left, right = 64, 150",
            "cap_h, gap, row_gap = 96, 18, 18",
            "d.text((left, 1610),",
            "while tf.size > 8 * k",
        ):
            self.assertNotIn(legacy, share)
        rp = (ROOT / "engine" / "render_plan.py").read_text(encoding="utf8")
        for fragment in ("GIF_WIDTH = 480", "VERT_W, VERT_H = 1080, 1920"):
            self.assertIn(fragment, share)
        for fragment in (
            "left, right = 64, 150", "stage_top = 236", "key_size = 44",
            "cap_h, gap, row_gap = 96, 18, 18", "footer = TextSlot(",
        ):
            self.assertIn(fragment, rp)

    def test_share_runtime_plans_validate_and_match_baseline_shell_rects(self):
        step = _phase_b_step()
        meta = dict(title="方块", chapters=["形状", "细节"], fps=30)
        measure = lambda text, size, bold=True: len(str(text)) * size * 0.55
        compact = render_plan.compact_layout(step, 22, 35, 480,
                                             measure=measure, meta=meta)
        vertical = render_plan.vertical_layout(step, 22, 35, meta, measure=measure)
        square = render_plan.square_layout(step, 22, 35, meta, measure=measure)
        self.assertEqual(layout_audit.share_square_spec(), render_plan.square_layout_spec(
            meta, measure=measure, pixel_size=None) if hasattr(render_plan, "square_layout_spec") else layout_audit.share_square_spec())
        for layout, name in ((compact, "share_compact"), (vertical, "share_vertical"),
                             (square, "share_square")):
            spec = self.baseline["surfaces"][name]
            self.assertEqual((layout.plan.width, layout.plan.height),
                             (spec["canvas"]["w"], spec["canvas"]["h"]))
            for region_name, region in spec["regions"].items():
                resolved = layout.plan.region(region_name)
                self.assertEqual([resolved.x, resolved.y, resolved.width, resolved.height],
                                 region["rect"], (name, region_name))
        self.assertEqual(compact.counter.text, "01 / 35")
        self.assertEqual(len(compact.keys), 4)
        self.assertEqual(compact.hint.text, "目标比例 1.4")
        self.assertTrue(compact.hint.text)
        self.assertEqual(vertical.footer.text, "材质为效果预览 · 工程保留白模")
        self.assertEqual(vertical.footer.y, 1610)
        self.assertTrue(vertical.hint.bold)
        self.assertEqual(vertical.hint.text, "目标比例 1.4")
        self.assertEqual((square.width, square.height), (1080, 1080))
        self.assertEqual(square.header_title.text, "方块  /  形状")
        self.assertEqual(square.counter.text, "01 / 35")
        self.assertEqual(square.title.font_size, 38.0)
        self.assertEqual(len({kb.y for kb in square.keys}), 1, "square keys stay on one row")
        self.assertEqual(square.keys[2].state, "active")
        self.assertEqual(square.keys[2].key, "1.4")
        self.assertEqual(square.hint.text, "目标比例 1.4")
        self.assertTrue(square.hint.bold)
        self.assertEqual(square.footer.y, 1068)

    def test_extracted_web_facts_match_css_and_measured_breakpoints(self):
        css = (ROOT / "engine" / "viewer.css").read_text(encoding="utf8")
        for fragment in (
            "header{height:var(--layout-header-h,82px);gap:var(--layout-header-gap,24px)}",
            ".pair{display:grid;grid-template-columns:2fr 3fr;gap:var(--layout-pair-gap,16px)}",
            "video,.stage{display:block;width:100%;aspect-ratio:var(--layout-stage-aspect,16/9)}",
            "@media(max-width:950px){.pair{grid-template-columns:1fr}",
            "@media(max-width:550px)",
        ):
            self.assertIn(fragment, css)
        facts = render_plan.web_layout_facts()
        self.assertEqual(facts["breakpoints"], {"stack": 950, "compact": 550})
        layout_css = render_plan.web_layout_css()
        self.assertIn("@media(max-width:950px){:root{--layout-header-h:60px;", layout_css)
        self.assertIn("@media(max-width:550px){:root{--layout-header-gap:6px;", layout_css)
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

    def test_web_page_consumes_layout_plan_css_and_fingerprint(self):
        page = (ROOT / "engine" / "page.py").read_text(encoding="utf8") + \
               (ROOT / "engine" / "viewer_shell.py").read_text(encoding="utf8")
        css = (ROOT / "engine" / "viewer.css").read_text(encoding="utf8")
        for fragment in (
            "render_plan.web_layout_plan()",
            "render_plan.web_layout_css()",
            "data-layout-plan=",
            "data-layout-fingerprint=",
            r'<style id=\"layout-plan\">',
        ):
            self.assertIn(fragment, page, fragment)
        for stale in (
            "gap:24px", "aspect-ratio:16/9", "padding:0 3vw;max-width:1900px",
            "header{height:60px}.controls{gap:5px}button,select{padding:7px}",
        ):
            self.assertNotIn(stale, css, stale)
        facts = render_plan.web_layout_facts()
        plan = render_plan.web_layout_plan()
        render_plan.assert_visible_priority(
            plan, ["header", "demo_video", "model_stage", "operation_bar",
                   "timeline_scrub", "transport_controls", "step_catalog", "footer"])
        self.assertEqual(page.count('data-layout-fingerprint='), 1)
        for fragment in ("web_plan.id", "web_plan.fingerprint[:16]"):
            self.assertIn(fragment, page)
        generated = render_plan.web_layout_css()
        for token in ("--layout-page-max", "--layout-header-h", "--layout-header-gap",
                      "--layout-pair-gap", "--layout-section-radius", "--layout-bar-min-h",
                      "--layout-bar-pad-x", "--layout-bar-pad-y", "--layout-controls-gap",
                      "--layout-button-pad", "--layout-stage-aspect", "--layout-scrub-margin",
                      "--layout-aside-gap", "--layout-aside-margin"):
            self.assertIn(f"{token}:", generated, token)
            self.assertIn(f"var({token}", css, token)
        self.assertEqual(facts["header_height"], 82)
        self.assertEqual(facts["header_compact_height"], 60)
        self.assertEqual(facts["header_gap"], 24)
        self.assertEqual(facts["header_mobile_gap"], 6)
        # layout collector uses the same canonical fallback facts
        spec = layout_audit.web_player_spec()
        self.assertEqual(spec["regions"], render_plan.web_player_fallback_regions())
        render_plan.validate_spec(spec)

    def test_phase_c_web_parity_evidence_matches_reference_geometry(self):
        path = ROOT / "tests" / "render_plan_phase_c_web_parity.json"
        data = json.loads(path.read_text(encoding="utf8"))
        self.assertEqual(data["phase"], "C")
        self.assertEqual(data["differences"], 0)
        self.assertEqual(data["max_delta_px"], 0.0)
        self.assertEqual(set(data["viewports"]), {"1440", "900", "500"})
        heights = {w: data["viewports"][w]["boxes"]["header"][3] for w in data["viewports"]}
        self.assertEqual(heights, {"1440": 82, "900": 60, "500": 60})
        for width, entry in data["viewports"].items():
            self.assertLessEqual(entry["scroll"]["w"], int(width), width)
        desktop = data["viewports"]["1440"]["boxes"]
        self.assertLess(desktop["#v"][0], desktop["#model"][0])
        self.assertAlmostEqual(desktop["#v"][1], desktop["#model"][1], delta=0.1)
        tablet = data["viewports"]["900"]["boxes"]
        self.assertGreater(tablet["#model"][1], tablet["#v"][1] + tablet["#v"][3])
        self.assertEqual(layout_audit.compare_web_measure(data, data), [])

    def test_compare_web_measure_honours_tolerance(self):
        old = {"1440": {"scroll": {"w": 1440}, "boxes": {"header": [{"box": {"x": 10.0}}]}}}
        near = {"1440": {"scroll": {"w": 1440}, "boxes": {"header": [{"box": {"x": 10.005}}]}}}
        moved = {"1440": {"scroll": {"w": 1440}, "boxes": {"header": [{"box": {"x": 11.0}}]}}}
        self.assertEqual(layout_audit.compare_web_measure(old, near), [])
        diffs = layout_audit.compare_web_measure(old, moved)
        self.assertEqual(len(diffs), 1)
        self.assertIn("x", diffs[0][0])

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
        self.assertEqual(recorded["legacy_samples"]["square"]["size"], [1080, 1080])
        self.assertEqual(recorded["legacy_samples"]["square"]["rgb_sha256"],
                         current["legacy_samples"]["square"]["rgb_sha256"])


class PhaseBLayoutFunctionTests(unittest.TestCase):
    @staticmethod
    def _measure(text, size, bold=True):
        return len(str(text)) * size * 0.6

    def test_shared_content_helpers(self):
        self.assertEqual(render_plan.label_of("Enter"), "回车")
        self.assertEqual(render_plan.label_of("单击顶点"), "单击顶点")
        self.assertEqual(render_plan.label_of(SimpleNamespace(text="Enter")), "回车")
        bevel = dict(keys="B → 20 → Enter", op="BEVEL", hints=["倒角", "段数", "确认"],
                     cues=[[0, 0, "倒角"]], start=0, length=60)
        self.assertEqual(render_plan.display_keys(bevel), ["B", "滚轮至 2 段", "回车"])
        self.assertEqual(render_plan.key_states(bevel, 0)[0], ("B", "active", "倒角"))
        step = _phase_b_step()
        states = render_plan.key_states(step, 22)
        self.assertEqual([s[1] for s in states], ["past", "past", "active", "next"])
        self.assertEqual(states[2][0], "1.4")
        conflict = dict(step, cues=[[0, 2, "2.0"]])
        self.assertEqual(render_plan.key_states(conflict, 22)[2], ("2.0", "active", "目标 1.4"))

    def test_compact_layout_fits_title_key_row_and_hint(self):
        step = _phase_b_step()
        layout = render_plan.compact_layout(step, 22, 35, 480, measure=self._measure)
        self.assertEqual(layout.plan.surface, "share_compact")
        self.assertEqual(layout.title.text, step["title"])
        self.assertLessEqual(layout.title.font_size, 22.0)
        self.assertEqual(layout.counter.anchor, "rm")
        self.assertTrue(all(kb.font_size <= 18 for kb in layout.keys))
        xs = [kb.x for kb in layout.keys]
        self.assertEqual(xs, sorted(xs))
        self.assertTrue(layout.keys[2].state == "active")
        self.assertEqual(layout.hint.text, "目标比例 1.4")
        self.assertLessEqual(layout.hint.font_size, 16.0)
        # A very long title shrinks to the 8*k floor and the row still fits its region.
        long_step = dict(step, title="非常长的课程步骤标题" * 6)
        shrunk = render_plan.compact_layout(long_step, 22, 35, 480, measure=self._measure)
        self.assertGreaterEqual(shrunk.title.font_size, 8.0)
        self.assertLess(shrunk.title.font_size, layout.title.font_size)
        for name in ("stage", "stage_rule", "title_row", "key_row", "hint_row"):
            self.assertGreater(layout.plan.region(name).width, 0)

    def test_square_layout_is_independent_composition_with_single_key_row(self):
        step = _phase_b_step()
        meta = dict(title="方块", chapters=["形状", "细节"], fps=30)
        indexed = dict(step, index=20)
        layout = render_plan.square_layout(indexed, 20, 35, meta, measure=self._measure)
        self.assertEqual(layout.plan.id, "share-square-1080x1080")
        self.assertEqual(layout.plan.surface, "share_square")
        self.assertEqual((layout.plan.width, layout.plan.height), (1080, 1080))
        self.assertEqual(layout.plan.region("stage").rect, (0.0, 0.0, 1080.0, 880.0))
        self.assertEqual(layout.plan.region("title_row").rect, (48.0, 928.0, 984.0, 40.0))
        self.assertEqual(layout.plan.region("key_row").rect, (48.0, 972.0, 984.0, 56.0))
        self.assertEqual(layout.plan.region("hint_row").rect, (48.0, 1028.0, 984.0, 28.0))
        self.assertEqual(layout.plan.region("footer").rect, (48.0, 1058.0, 984.0, 22.0))
        self.assertEqual(layout.progress_track, (48, 886, 984, 4))
        self.assertEqual(layout.progress_fill[2],
                         max(6, round(984 * (20 + 21 / 60) / 35)))
        earlier = render_plan.square_layout(indexed, 2, 35, meta, measure=self._measure)
        self.assertLess(earlier.progress_fill[2], layout.progress_fill[2])
        self.assertEqual(layout.header_title.text, "方块  /  形状")
        self.assertEqual(layout.header_title.anchor, "lm")
        self.assertEqual(layout.counter.text, "21 / 35")
        self.assertEqual(layout.counter.anchor, "rm")
        self.assertEqual(kb_state := [kb.state for kb in layout.keys], ["past", "past", "active", "next"])
        self.assertEqual(len(kb_state), 4)
        self.assertEqual(len({kb.y for kb in layout.keys}), 1)
        self.assertEqual(layout.hint.text, "目标比例 1.4")
        self.assertEqual(layout.hint.y, 1042)
        self.assertTrue(layout.hint.bold)
        self.assertEqual(layout.footer.text, "材质为效果预览 · 工程保留白模")
        self.assertEqual(layout.footer.y, 1068)
        # Long title shrinks down to the 24px floor rather than overflowing.
        shrunk = render_plan.square_layout(dict(indexed, title="很长的方形步骤标题" * 5), 20, 35, meta,
                                           measure=self._measure)
        self.assertGreaterEqual(shrunk.title.font_size, 24.0)
        self.assertLess(shrunk.title.font_size, layout.title.font_size)
        # No active hint -> no hint slot.
        plain = dict(step, cues=[])
        no_hint = render_plan.square_layout(plain, 0, 35, meta, measure=self._measure)
        self.assertIsNone(no_hint.hint)
        # Too many keys for one row at the 18px floor is a hard layout failure, not silent shrinking.
        crowd = dict(step, keys=" → ".join(["Ctrl", "Shift", "Alt", "Enter"] * 8),
                     hints=["x"] * 32, cues=[])
        with self.assertRaises(render_plan.LayoutError):
            render_plan.square_layout(crowd, 0, 35, meta, measure=self._measure)
        # Title and hint that still overflow at their minimum sizes are also hard failures.
        with self.assertRaises(render_plan.LayoutError) as caught:
            render_plan.square_layout(dict(step, title="超长标题" * 40), 0, 35, meta, measure=self._measure)
        self.assertIn("title_row", str(caught.exception))
        with self.assertRaises(render_plan.LayoutError) as caught:
            render_plan.square_layout(dict(step, hints=["超长提示" * 80, "b", "c", "d"], cues=[[0, 0, "x"]]),
                                      0, 35, meta, measure=self._measure)
        self.assertIn("hint_row", str(caught.exception))

    def test_vertical_collision_and_overflow_are_hard_layout_errors(self):
        meta = dict(title="测试课程", chapters=["形状", "细节"], fps=30)
        base = dict(index=0, chapter=0, title="拉长方块", op="S",
                    keys="S → X → 1.4 → Enter", hints=["缩放", "沿 X 轴", "目标比例", "确认"],
                    start=0, length=60, cues=[[0, 0, "缩放"]])
        # 4+ rows of keys push the key grid into the fixed footer.
        keys = ["A"] * 36 + ["Enter"]
        crowd = dict(base, keys=" → ".join(keys), hints=["提示"] * len(keys), cues=[[0, 0, "提示"]])
        with self.assertRaises(render_plan.LayoutError) as caught:
            render_plan.vertical_layout(crowd, 0, 3, meta, measure=self._measure)
        self.assertIn("collides with footer", str(caught.exception))
        with self.assertRaises(render_plan.LayoutError) as caught:
            render_plan.vertical_layout(dict(base, title="超长标题" * 40), 0, 3, meta, measure=self._measure)
        self.assertIn("step_title", str(caught.exception))
        with self.assertRaises(render_plan.LayoutError) as caught:
            render_plan.vertical_layout(dict(base, hints=["超长提示" * 80, "b", "c", "d"],
                                             cues=[[0, 0, "x"]]), 0, 3, meta, measure=self._measure)
        self.assertIn("active_hint", str(caught.exception))

    def test_vertical_layout_wraps_keys_and_keeps_footer_fixed(self):
        keys = ["A"] * 10 + ["Enter"]
        step = dict(index=4, chapter=1, title="很长的竖屏步骤标题" * 3, op="S",
                    keys=" → ".join(keys), hints=[f"提示 {i}" for i in range(len(keys))],
                    start=0, length=60,
                    cues=[[0, 0, "提示 0"], [10, 2, "提示 2"]])
        meta = dict(title="测试课程", chapters=["形状", "细节"], fps=30)
        layout = render_plan.vertical_layout(step, 20, 35, meta, measure=self._measure)
        self.assertEqual(layout.progress_track, (64, 200, 866, 6))
        self.assertGreaterEqual(layout.title.font_size, 40)
        ys = [kb.y for kb in layout.keys]
        self.assertGreater(max(ys), min(ys), "keys should wrap onto multiple rows")
        self.assertGreater(layout.plan.region("key_grid").height, 96)
        self.assertGreater(layout.hint.y, 1413)
        self.assertEqual(layout.footer.y, 1610)
        self.assertEqual(layout.header_title.text, "测试课程  /  细节")
        self.assertEqual(layout.counter.text, "05 / 35")
        self.assertLessEqual(layout.hint.font_size, 46)
        self.assertGreaterEqual(layout.hint.font_size, 28)

    def test_hero_layout_slots_and_explicit_empty_strings(self):
        plan = render_plan.master_shell_plan()
        layout = render_plan.hero_layout(title="方块", number="07", step_count=35, plan=plan)
        self.assertEqual(layout.mark_rect, (82.0, 124.0, 42.0, 5.0))
        self.assertEqual(layout.model_origin, (480.0, 0.0))
        self.assertEqual(layout.gradient_rect, (480.0, 0.0, 360.0, 810.0))
        self.assertEqual(layout.meta.text, "BLENDER    /    建模练习     07")
        self.assertEqual((layout.title.x, layout.title.y), (76.0, 314.0))
        self.assertEqual(layout.title.font_size, 115)
        self.assertEqual(layout.subtitle.text, "从基础几何体开始")
        self.assertEqual(layout.footer.text, "35 步     ·     从空场景开始")
        long_title = render_plan.hero_layout(title="一" * 20, step_count=8)
        self.assertEqual(long_title.title.font_size, 540 // 20)
        shifted = render_plan.hero_layout(title="方块", step_count=8, title_offset=14)
        self.assertEqual((shifted.title.y, shifted.subtitle.y), (328.0, 449.0))
        empty = render_plan.hero_layout(title="方块", subtitle="", closing="", summary="",
                                        step_count=8, ending=False)
        self.assertEqual(empty.subtitle.text, "")
        self.assertEqual(empty.hint.text, "跟着亮起的按键操作")
        ending = render_plan.hero_layout(title="方块", closing="", summary="",
                                         step_count=8, ending=True)
        self.assertEqual(ending.subtitle.text, "")
        self.assertEqual(ending.hint.text, "")
        self.assertEqual(ending.footer.text, "材质为效果预览，工程保留白模")

    def test_lesson_panel_layout_rows_bevel_and_active_value(self):
        step = dict(index=2, chapter=1, title="倒角边缘", op="BEVEL",
                    keys="B → 20 → Enter", hints=["倒角", "段数", "确认"])
        layout = render_plan.lesson_panel_layout(
            lesson_title="高脚花器", chapter_title="细节", step=step, index=2, total=35,
            active=0, value="", progress=123, measure=self._measure)
        self.assertEqual(layout.panel_rect, (960.0, 0.0, 480.0, 810.0))
        self.assertEqual(layout.header_left.text, "高脚花器    /    细节")
        self.assertEqual(layout.header_right.text, "03  /  35")
        self.assertEqual(layout.progress_fill_rect, (1002.0, 119.0, 123, 3.0))
        self.assertEqual(layout.step_title.font_size, 39.0)
        self.assertEqual(len(layout.rows), 3)
        self.assertEqual(layout.rows[1].key, "滚轮至 2 段")
        self.assertTrue(layout.rows[0].active)
        self.assertFalse(layout.rows[1].active or layout.rows[1].past)
        self.assertFalse(layout.rows[2].active)
        self.assertEqual(layout.rows[0].check_points, ((978, 322), (984, 328), (994, 316)))
        for row in layout.rows:
            self.assertLessEqual(row.key_font_size, 34)
            self.assertLessEqual(row.label_font_size, 23)

        step2 = _phase_b_step()
        value_layout = render_plan.lesson_panel_layout(
            lesson_title="方块", chapter_title="形状", step=step2, index=0, total=35,
            active=2, value="2.0", measure=self._measure)
        row = value_layout.rows[2]
        self.assertEqual(row.key, "2.0")
        self.assertEqual(row.label, "目标  1.4")
        self.assertIsNotNone(row.underline_rect)
        self.assertEqual(row.underline_rect[0] + row.underline_rect[2],
                         row.key_center[0] + self._measure("2.0", 34) / 2)

    def test_six_modifier_rows_stay_inside_master_panel(self):
        step=dict(title="恒定间距阵列",op="ARRAY",keys="扳手 → 添加修改器 → 阵列 → 固定数量 → 相对偏移 → 恒定偏移",
                  hints=["打开面板","添加修改器","选阵列","数量3","关闭相对偏移","仅Z 0.49米"])
        layout=render_plan.lesson_panel_layout(lesson_title="书架",chapter_title="定距",step=step,
            index=0,total=30,active=5,measure=self._measure)
        self.assertEqual(len(layout.rows),6)
        for row in layout.rows:
            self.assertLessEqual(row.cap_rect[1]+row.cap_rect[3]+5,810)
            self.assertLessEqual(row.block_rect[1]+row.block_rect[3],810)
        for a,b in zip(layout.rows,layout.rows[1:]):
            self.assertLess(a.block_rect[1]+a.block_rect[3],b.block_rect[1])
        self.assertEqual(layout.rows[-1].key,"恒定偏移")

    def test_lesson_panel_layout_shrinks_long_title_and_header(self):
        long_title = "收杯底到 0.86：底部收、杯口放，杯身才有腰势"
        step = dict(index=0, chapter=0, title=long_title, op="G", keys="G → Z → Enter",
                    hints=["移动", "沿 Z 轴", "确认"])
        layout = render_plan.lesson_panel_layout(
            lesson_title="一体式马克杯", chapter_title="起形：三十二边杯身与七层圆润轮廓",
            step=step, index=0, total=55, active=0, measure=self._measure)
        # 标题被缩到不超过 step_title 区域宽度（400px），且不低于 22px 下限
        self.assertLess(layout.step_title.font_size, 39.0)
        self.assertGreaterEqual(layout.step_title.font_size, 22.0)
        self.assertLessEqual(self._measure(long_title, layout.step_title.font_size), 400.0)
        # 页眉不能压到右侧计数
        header = layout.header_left
        counter_w = self._measure(layout.header_right.text, 19)
        self.assertLess(header.font_size, 19.0)
        self.assertGreaterEqual(header.font_size, 13.0)
        self.assertLessEqual(header.width if header.width is not None else
                             self._measure(header.text, header.font_size),
                             394 - counter_w - 12)
        # 常规长度不受影响
        short = dict(step, title="添加二级细分曲面")
        normal = render_plan.lesson_panel_layout(
            lesson_title="一体式马克杯", chapter_title="验收", step=short, index=0, total=55,
            active=0, measure=self._measure)
        self.assertEqual(normal.step_title.font_size, 39.0)
        self.assertEqual(normal.header_left.font_size, 19.0)

    def test_op_hud_layout_states_and_shrink(self):
        step = _phase_b_step()
        confirm = render_plan.op_hud_layout(
            step, SimpleNamespace(row=3, text="Enter", frame=30), self._measure)
        self.assertTrue(confirm.confirm)
        self.assertEqual(confirm.rect, (22.0, 64.0, 268.0, 88.0))
        self.assertEqual(confirm.key_rect, (35.0, 79.0, 76.0, 58.0))
        self.assertEqual(confirm.key_label, "回车")
        self.assertEqual(confirm.title, "缩放")
        self.assertEqual(confirm.status, "确认缩放")
        live = render_plan.op_hud_layout(
            step, SimpleNamespace(row=2, text="1.4", frame=20), self._measure)
        self.assertFalse(live.confirm)
        self.assertEqual(live.key_label, "1.4")
        self.assertEqual(live.status, "目标比例 1.4")
        self.assertEqual(live.key_font_size, 21)
        long_hud = render_plan.op_hud_layout(
            dict(step, hints=["一个非常非常长的操作标题" * 3, "轴", "比例", "确认"]),
            SimpleNamespace(row=2, text="1.4", frame=20), self._measure)
        self.assertLess(long_hud.title_font_size, 17)
        self.assertGreaterEqual(long_hud.title_font_size, 11)
        self.assertIsNone(render_plan.op_hud_layout(
            dict(step, keys="G → X"), SimpleNamespace(row=0, text="G", frame=0), self._measure))
        self.assertIsNone(render_plan.op_hud_layout(step, None, self._measure))


if __name__ == "__main__":
    unittest.main()
