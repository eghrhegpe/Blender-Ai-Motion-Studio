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
import re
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

    def test_catalogue_card_states_what_the_course_builds(self):
        index = self.pages["courses/index.html"].decode("utf-8")
        card = re.search(r'<article class="course-card"[^>]*>(?:(?!</article>).)*tshirt-d/index\.html'
                         r'(?:(?!</article>).)*</article>', index, re.S)
        self.assertIsNotNone(card, "短袖 T 恤 has no card in the catalogue")
        card = card.group(0)
        # The card只对学习者交代拿到什么：课名可点、一句话说明、成品、步数与章数。
        display = library.course_catalog.read(COURSES)["courses"]["tshirt-d"]["display"]
        self.assertIn(f'href="tshirt-d/index.html">{display}</a>', card)
        self.assertIn(self.d["subtitle"], card)
        self.assertIn(self.d["closing"], card)
        steps = sum(len(chapter["steps"]) for chapter in self.d["chapters"])
        self.assertIn(f"{steps} 步", card)
        self.assertIn(f'{len(self.d["chapters"])} 章', card)
        self.assertIn('href="tshirt-d/index.html">查看课程', card)

    def test_method_selection_is_reachable_from_the_course_page(self):
        # 卡片只负责把人送进课程页；方法选型知识在课程页可达。
        self.assertIn('id="method-selection"', self.page)

    def test_course_page_leads_from_the_overview_into_method_selection(self):
        page = self.page
        entry_at = page.index(self.selection["entry"])
        section_at = page.index('id="method-selection"')
        self.assertLess(entry_at, section_at, "入口要出现在方法选型一节之前")
        link_at = page.rindex('href="#method-selection"', 0, entry_at)
        linked = page[link_at:entry_at + len(self.selection["entry"])]
        self.assertIn(self.selection["entry"], linked, "入口文案本身要链接到方法选型一节")
        self.assertIn(self.selection["combine"], page)
        for method in self.selection["methods"]:
            self.assertIn(f'id="method-{method["id"]}"', page)
            self.assertIn(method["name"], page)

    def test_method_table_cells_carry_their_column_headers(self):
        # 窄屏把表格折成「列名：值」，每个数据格因此必须带自己那一列的表头文字。
        table = self.page[self.page.index('id="method-selection"'):]
        thead = re.search(r"<thead>(.*?)</thead>", table, re.S).group(1)
        headers = re.findall(r"<th>([^<]+)</th>", thead)
        self.assertGreaterEqual(len(headers), 5, thead)
        cells = set(re.findall(r'data-label="([^"]+)"', table))
        self.assertEqual(cells, set(headers[1:]))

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