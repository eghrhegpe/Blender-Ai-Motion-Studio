# test-suite: unit order=66
"""Gate for the method-selection teaching source (courses/tshirt-d/selection.json).

The critique this answers: the D lesson shows *how* to build the T-shirt but not
*when* to choose global bending over column-by-column point moving, curves or
cloth simulation. Teaching text alone would be unreliable (it drifts and nobody
checks it), so the contract is:

1. the selection logic is a structured source beside the lesson JSON
   (``courses/tshirt-d/selection.json``), validated by ``course_library.load_selection``;
2. every claim that names a repository course is anchored to that course's real
   commands (BEND / PIVOT / VERT counts, chapter placement) — checked here;
3. every number shown to learners is recomputed from the course JSON at site
   build time (``course_library.selection_stats``) and the evidence metrics for
   B2 / C / D must agree with the same recomputation — so a lesson edit that
   changes steps or manual picks fails this gate until the teaching is revisited;
4. the static site course page actually renders the section with those numbers,
   and methods without a repository course (curve / cloth) show no fake metrics.

Pure standard library, no Blender: runs in ``run_tests.py``'s blocking unit gate
and in the CI fast gate.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import course_library as library  # noqa: E402
import site_build  # noqa: E402

COURSES = ROOT / "courses"
TSHIRT = ("tshirt-b", "tshirt-b2", "tshirt-c", "tshirt-d")


def lesson(cid):
    return json.loads((COURSES / cid / f"{cid}.json").read_text(encoding="utf-8"))


def commands(data):
    return [step["cmd"] for chapter in data["chapters"] for step in chapter["steps"]]


def page_of(cid):
    files = site_build.build(root=ROOT, use_releases=False)
    return files[f"courses/{cid}/index.html"].decode("utf-8")


class MethodSelectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.selection = library.load_selection(COURSES, "tshirt-d")
        cls.d = lesson("tshirt-d")
        cls.b = lesson("tshirt-b")
        cls.pages = site_build.build(root=ROOT, use_releases=False)
        cls.page = cls.pages["courses/tshirt-d/index.html"].decode("utf-8")

    def test_selection_source_is_structured_and_complete(self):
        selection = self.selection
        self.assertIsNotNone(selection, "courses/tshirt-d/selection.json is missing")
        methods = {method["id"]: method for method in selection["methods"]}
        self.assertEqual(list(methods), ["bend", "column", "curve", "cloth"])
        self.assertEqual([m["id"] for m in selection["methods"] if m.get("recommended")], ["bend"])
        self.assertEqual(methods["bend"]["course"], "tshirt-d")
        self.assertEqual(methods["column"]["course"], "tshirt-b")
        # No fabricated measurements: methods without a repository course carry no course id.
        self.assertIsNone(methods["curve"]["course"])
        self.assertIsNone(methods["cloth"]["course"])
        for method in selection["methods"]:
            self.assertTrue(method["when"], method["id"])
            self.assertTrue(method["avoid"], method["id"])
            self.assertTrue(method["check"].strip(), method["id"])
        self.assertEqual({row["method"] for row in selection["decisions"]}, set(methods))
        for row in selection["decisions"]:
            self.assertTrue(row["question"].strip() and row["then"].strip())
        # The alternative courses referenced by the teaching really exist in the catalog.
        catalog = library.course_catalog.read(COURSES)
        self.assertEqual(catalog["courses"]["tshirt-d"]["status"], "formal")
        self.assertEqual(catalog["courses"]["tshirt-b"]["status"], "baseline")
        for cid in ("tshirt-b", "tshirt-b2", "tshirt-c", "tshirt-d"):
            self.assertIn(cid, catalog["courses"])
            self.assertTrue((COURSES / cid / f"{cid}.json").is_file(), cid)

    def test_claims_anchor_to_real_lesson_commands(self):
        # bend (D): global bend + cursor pivot; manual VERT only for the collar, never in chapter 2.
        d_cmds = commands(self.d)
        self.assertIn("BEND Z 180", d_cmds)
        self.assertIn("PIVOT CURSOR", d_cmds)
        self.assertTrue(all(not step["cmd"].split()[:1] == ["VERT"] for step in self.d["chapters"][1]["steps"]))
        d_stats = library.selection_stats(self.d)
        self.assertEqual((d_stats["steps"], d_stats["numeric_chars"]), (49, 135))
        self.assertEqual((d_stats["vert_steps"], d_stats["vert_targets"]), (2, 6))
        # column (B): no global bend at all and manual selection is the main cost.
        b_cmds = commands(self.b)
        self.assertFalse(any(cmd.split()[:1] == ["BEND"] for cmd in b_cmds))
        b_stats = library.selection_stats(self.b)
        self.assertGreaterEqual(b_stats["vert_steps"], 8)
        self.assertGreater(b_stats["vert_targets"], d_stats["vert_targets"] * 5)
        self.assertGreater(b_stats["steps"], d_stats["steps"])
        # C is the bend experiment the formal D was built from; it shares the method signature.
        c_cmds = commands(lesson("tshirt-c"))
        self.assertTrue(any(cmd.split()[:1] == ["BEND"] for cmd in c_cmds))
        self.assertTrue(any(cmd.split()[:1] == ["PIVOT"] for cmd in c_cmds))

    def test_evidence_metrics_agree_with_course_sources(self):
        # B2 / C / D evidence is recorded against the current lesson sources.
        # (The "B" entry documents the historical 57-step baseline 1d5b7b2 and is
        # intentionally not compared with the revised 64-step courses/tshirt-b.)
        metrics = json.loads((COURSES / "tshirt-d/evidence/metrics.json").read_text(encoding="utf-8"))
        labels = {"tshirt-b2": "B2", "tshirt-c": "C", "tshirt-d": "D"}
        for cid, label in labels.items():
            stats = library.selection_stats(lesson(cid))
            entry = metrics[label]
            self.assertEqual(entry["steps_per_chapter"],
                             [len(ch["steps"]) for ch in lesson(cid)["chapters"]], cid)
            for key in ("steps", "numeric_chars", "vert_steps", "vert_targets"):
                self.assertEqual(entry[key], stats[key], f"{cid} evidence/{label}.{key}")

    def test_course_page_renders_derived_numbers_and_links(self):
        page = self.page
        self.assertIn('id="method-selection"', page)
        for method in self.selection["methods"]:
            self.assertIn(f'id="method-{method["id"]}"', page)
            self.assertIn(method["name"], page)
            for claimed in method["when"]:
                self.assertIn(claimed, page)
        d_stats = library.selection_stats(self.d)
        b_stats = library.selection_stats(self.b)
        self.assertIn(f'{d_stats["steps"]} 步<br>数值输入 {d_stats["numeric_chars"]} 字符'
                      f'<br>手动选点 {d_stats["vert_steps"]} 步 / {d_stats["vert_targets"]} 点', page)
        self.assertIn(f'{b_stats["steps"]} 步<br>数值输入 {b_stats["numeric_chars"]} 字符'
                      f'<br>手动选点 {b_stats["vert_steps"]} 步 / {b_stats["vert_targets"]} 点', page)
        # The visible baseline course is linked; hidden experiments and self are plain text.
        self.assertIn('href="../tshirt-b/index.html"', page)
        self.assertNotIn('href="../tshirt-c/index.html"', page)
        self.assertNotIn('href="../tshirt-b2/index.html"', page)
        self.assertNotIn('href="../tshirt-d/index.html"', page)
        self.assertNotIn("courses/tshirt-c/index.html", self.pages)
        self.assertNotIn("courses/tshirt-b2/index.html", self.pages)
        self.assertIn("仓库内无对照课程", page)
        self.assertIn("不列实测数字", page)
        # The lesson chapters still render after the selection section.
        self.assertIn('<h2>课程章节', page)
        self.assertLess(page.index('id="method-selection"'), page.index('<h2>课程章节'))

    def test_selection_source_is_part_of_the_site_receipt(self):
        manifest = json.loads(self.pages["site-manifest.json"].decode("utf-8"))
        self.assertIn("courses/tshirt-d/selection.json", manifest["inputs"])

    def test_courses_index_leaves_method_selection_to_the_course_page(self):
        index = self.pages["courses/index.html"].decode("utf-8")
        # The catalogue card carries the learner-facing summary only. A wide bar of
        # internal vocabulary ("整体弯曲 vs 逐列搬点") between the chips and the footer
        # made this one card taller than its neighbours, so the entry lives on the
        # course page: overview callout → #method-selection table.
        self.assertEqual(index.count('class="method-entry"'), 0)
        self.assertNotIn(self.selection["entry"], index)
        self.assertIn('href="tshirt-d/index.html"', index)
        contrast = library.contrast_sentence(library.selection_contrast(
            library.resolved_selection(COURSES, "tshirt-d", *library.load_catalog(COURSES)[2:])))
        self.assertNotIn(contrast, index)
        self.assertNotIn("整体弯曲 49 步 · 手动选点 2 步 6 点", index)
        self.assertNotIn("逐列搬点 64 步 · 手动选点 9 步 44 点", index)
        # The linked anchor really exists on the target page.
        self.assertIn('id="method-selection"', self.page)

    def test_course_page_has_prominent_entry_anchor_and_mobile_cards(self):
        page = self.page
        callout = page.index('class="method-callout"')
        section = page.index('id="method-selection"')
        self.assertLess(callout, section)  # entry sits above the summary, section further down
        self.assertIn('href="#method-selection"', page[callout:section])
        self.assertIn(self.selection["entry"], page[callout:section])
        # The top callout stays a plain link; numbers belong to the comparison table only.
        self.assertNotIn("整体弯曲 49 步 · 手动选点 2 步 6 点", page[callout:section])
        self.assertNotIn("手动选点 2 步 6 点", page[callout:section])
        self.assertIn('class="method-selection" aria-labelledby="method-selection-title"', page)
        self.assertIn('<a class="anchor" href="#method-selection" aria-label="链接到方法选型">#</a>', page)
        self.assertIn(self.selection["combine"], page)
        # Selection guide and non-measured methods fold by default so the learning path stays in view.
        self.assertIn('<details class="method-guide">', page)
        self.assertNotIn('<details class="method-guide" open>', page)
        self.assertIn('<details class="method-extra">', page)
        self.assertNotIn('<details class="method-extra" open>', page)
        self.assertLess(page.index('id="method-bend"'), page.index('class="method-extra"'))
        self.assertLess(page.index('id="method-column"'), page.index('class="method-extra"'))
        self.assertLess(page.index('class="method-extra"'), page.index('id="method-curve"'))
        self.assertIn("method-selection h2 .anchor{display:none}", self.pages["site.css"].decode("utf-8"))
        # Mobile card layout: every data cell carries its column label and the narrow-screen CSS exists.
        for label in ("仓库对照", "实测操作量（课程源实时统计）", "何时选它", "何时不选（失效信号）"):
            self.assertIn(f'data-label="{label}"', page)
        css = self.pages["site.css"].decode("utf-8")
        self.assertIn('<link rel="stylesheet" href="../../site.css">', page)
        self.assertNotIn("<style>", page)
        self.assertIn("@media(max-width:640px){.method-selection table", css)
        self.assertIn(".method-selection tbody td::before{content:attr(data-label)", css)

    def test_invalid_selection_source_fails_closed(self):
        import tempfile
        with tempfile.TemporaryDirectory(prefix="selection-") as tmp:
            root = Path(tmp)
            (root / "courses/tshirt-d").mkdir(parents=True)
            path = root / "courses/tshirt-d/selection.json"
            bad = dict(self.selection)
            bad["methods"] = [dict(m) for m in self.selection["methods"]]
            bad["methods"][0]["recommended"] = False  # no recommended method
            path.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(ValueError):
                library.load_selection(root / "courses", "tshirt-d")
            bad = dict(self.selection, course="tshirt-b")
            path.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(ValueError):
                library.load_selection(root / "courses", "tshirt-d")
            for field in ("entry", "combine"):
                bad = {k: v for k, v in self.selection.items() if k != field}
                path.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
                with self.assertRaises(ValueError):
                    library.load_selection(root / "courses", "tshirt-d")
            # A course without the sidecar stays unchanged.
            self.assertIsNone(library.load_selection(root / "courses", "tshirt-b"))


if __name__ == "__main__":
    unittest.main()