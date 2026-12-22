"""Gate for the expert-layer judgment cards (courses/tshirt-d/judgment.json).

Answers the critique "专业知识没有转化为学习能力": the expert layer (judge first ->
watch the signal -> act -> diagnose failures) is a structured sidecar beside the
lesson, not prose. Contract:

1. shape is validated fail-closed by ``course_library.load_judgment``;
2. every card anchors to a real chapter and its exact title; every declared
   failure mutant is registered in ``scripts/judgment_gate.py`` and its mutation
   hits the intended steps without touching the base lesson;
3. boundary-loop probe math is covered on synthetic meshes (two loops, spans,
   wrong edge count, rotated/translated snapshots);
4. the recorded real-Blender run (``courses/tshirt-d/evidence/judgment_gate.json``)
   agrees with the card source: control accepted, every declared mutant caught,
   probe threshold inside the observed span — so editing a card or its probe
   without re-running the gate fails this suite;
5. the static site renders the block between method selection and chapters and
   lists judgment.json in the build receipt.

Pure standard library, no Blender at test time: runs in the blocking unit gate
and in the CI fast gate.
"""
import copy
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import course_library as library  # noqa: E402
import judgment_gate as gate  # noqa: E402
import site_build  # noqa: E402

COURSES = ROOT / "courses"
LESSON = COURSES / "tshirt-d" / "tshirt-d.json"
JUDGMENT = COURSES / "tshirt-d" / "judgment.json"
EVIDENCE = COURSES / "tshirt-d" / "evidence" / "judgment_gate.json"


def lesson_data():
    return json.loads(LESSON.read_text(encoding="utf-8"))


def ring_mesh(side=4):
    """Square grid of cells with the center cell removed: one 4-edge hole, one 4*side-edge rim."""
    points = [[float(i), float(j), 0.0] for j in range(side) for i in range(side)]
    tris = []
    def vid(i, j):
        return j * side + i
    mid = (side - 1) // 2
    for cy in range(side - 1):
        for cx in range(side - 1):
            if cx == mid and cy == mid:
                continue
            a, b, c, d = vid(cx, cy), vid(cx + 1, cy), vid(cx + 1, cy + 1), vid(cx, cy + 1)
            tris += [[a, b, c, 0], [a, c, d, 0]]
    return points, tris


class LoaderTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(JUDGMENT.read_text(encoding="utf-8"))
        self.tmp = tempfile.TemporaryDirectory(prefix="judgment-load-")
        self.root = Path(self.tmp.name)
        (self.root / "tshirt-d").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data):
        (self.root / "tshirt-d" / "judgment.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def assert_bad(self, mutate):
        bad = copy.deepcopy(self.data)
        mutate(bad)
        self.write(bad)
        with self.assertRaises(ValueError):
            library.load_judgment(self.root, "tshirt-d")

    def test_repo_judgment_loads(self):
        loaded = library.load_judgment(COURSES, "tshirt-d")
        self.assertEqual(loaded["course"], "tshirt-d")
        self.assertEqual([c["id"] for c in loaded["cards"]], ["shoulder-sleeve", "mirror-weld"])
        self.assertEqual([c["chapter"] for c in loaded["cards"]], [4, 5])

    def test_missing_file_is_none(self):
        self.assertIsNone(library.load_judgment(COURSES, "tshirt-b"))
        self.assertIsNone(library.load_judgment(self.root, "tshirt-d"))

    def test_malformed_sources_fail_closed(self):
        self.assert_bad(lambda d: d.update(schema=2))
        self.assert_bad(lambda d: d.update(course="tshirt-b"))
        self.assert_bad(lambda d: d.update(title=""))
        self.assert_bad(lambda d: d.update(cards=[]))
        self.assert_bad(lambda d: d["cards"][0].update(chapter=0))
        self.assert_bad(lambda d: d["cards"][0].update(chapter=True))
        self.assert_bad(lambda d: d["cards"][1].update(chapter=4))          # duplicate chapter
        self.assert_bad(lambda d: d["cards"][1].update(id="shoulder-sleeve"))  # duplicate id
        self.assert_bad(lambda d: d["cards"][0].update(gate=[]))
        self.assert_bad(lambda d: d["cards"][0].update(signal=[""]))
        self.assert_bad(lambda d: d["cards"][0].update(transfer=[]))
        self.assert_bad(lambda d: d["cards"][0]["decisions"][0].pop("why"))
        self.assert_bad(lambda d: d["cards"][0]["alternatives"][0].pop("rejected"))
        self.assert_bad(lambda d: d["cards"][0]["failures"][0].pop("repair"))
        self.assert_bad(lambda d: d["cards"][0]["failures"][1].update(mutant=d["cards"][0]["failures"][0]["mutant"]))
        self.assert_bad(lambda d: d["cards"][0]["probe"].update(after_chapter=0))
        self.assert_bad(lambda d: d["cards"][0]["probe"].update(extra="x"))
        self.assert_bad(lambda d: d["cards"][0]["probe"]["boundary_loop"].update(edges=2))
        self.assert_bad(lambda d: d["cards"][0]["probe"]["boundary_loop"].update(span_axis="W"))
        self.assert_bad(lambda d: d["cards"][0]["probe"]["boundary_loop"].update(tol=0))
        self.assert_bad(lambda d: d["cards"][0]["probe"]["boundary_loop"].update(span=-1))

    def test_coverage_counts_chapters_with_cards(self):
        data = lesson_data()
        judgment = library.load_judgment(COURSES, "tshirt-d")
        coverage = library.judgment_coverage(data, judgment)
        self.assertEqual(coverage, {"chapters": 6, "cards": 2, "covered": 2,
                                    "coverage": round(2 / 6, 4), "mutants": 3})
        self.assertEqual(library.judgment_coverage(data, None)["coverage"], 0.0)


class WiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lesson = lesson_data()
        cls.judgment = library.load_judgment(COURSES, "tshirt-d")
        cls.registry = gate.mutants_for("tshirt-d")

    def test_cards_anchor_to_real_chapters_and_titles(self):
        titles = [c["title"] for c in self.lesson["chapters"]]
        for card in self.judgment["cards"]:
            self.assertLessEqual(card["chapter"], len(titles), card["id"])
            self.assertEqual(card["chapter_title"], titles[card["chapter"] - 1], card["id"])
        probed = [c for c in self.judgment["cards"] if c.get("probe")]
        self.assertEqual([c["id"] for c in probed], ["shoulder-sleeve"])
        self.assertEqual(probed[0]["probe"]["after_chapter"], probed[0]["chapter"])

    def test_failures_and_registry_biject(self):
        declared = [f["mutant"] for c in self.judgment["cards"] for f in c["failures"]]
        self.assertEqual(len(declared), len(set(declared)))
        self.assertEqual(set(declared), set(self.registry))

    def test_mutations_hit_intended_steps_without_touching_base(self):
        base = self.lesson
        before = copy.deepcopy(base)

        closed = gate.mutants_for("tshirt-d")["tshirt-cuff-closed"]["mutate"]
        lesson = copy.deepcopy(base); closed(lesson)
        self.assertNotIn("DEL", [s["cmd"] for s in lesson["chapters"][3]["steps"]])
        self.assertEqual(len(lesson["chapters"][3]["steps"]), len(base["chapters"][3]["steps"]) - 1)
        self.assertEqual([s["cmd"] for s in lesson["chapters"][3]["steps"]],
                         [s["cmd"] for s in base["chapters"][3]["steps"] if s["cmd"] != "DEL"])

        half = gate.mutants_for("tshirt-d")["tshirt-half-sleeve"]["mutate"]
        lesson = copy.deepcopy(base); half(lesson)
        face = lesson["chapters"][3]["steps"][0]
        self.assertEqual(face["cmd"], "FACE")
        self.assertEqual(len(face["near"]), 1)
        self.assertEqual(face["near"], base["chapters"][3]["steps"][0]["near"][:1])
        self.assertEqual(len(lesson["chapters"][3]["steps"]), len(base["chapters"][3]["steps"]))
        self.assertEqual([s["cmd"] for s in lesson["chapters"][3]["steps"][1:]],
                         [s["cmd"] for s in base["chapters"][3]["steps"][1:]])

        unwelded = gate.mutants_for("tshirt-d")["tshirt-mirror-unwelded"]["mutate"]
        lesson = copy.deepcopy(base); unwelded(lesson)
        cmds = [s["cmd"] for s in lesson["chapters"][4]["steps"]]
        self.assertIn("MIRROR", cmds)
        self.assertNotIn("MIRROR 0.001", cmds)
        self.assertIn("MIRROR 0.001", [s["cmd"] for s in base["chapters"][4]["steps"]])
        self.assertEqual(before, base)  # base lesson never mutated

    def test_snapshot_index_after_chapter(self):
        self.assertEqual(gate.snapshot_index_after_chapter(self.lesson, 1), 9)
        self.assertEqual(gate.snapshot_index_after_chapter(self.lesson, 4), 44)
        self.assertEqual(gate.snapshot_index_after_chapter(self.lesson, 5), 48)
        self.assertEqual(gate.snapshot_index_after_chapter(self.lesson, 6), 49)
        for bad in (0, 7, True, "4"):
            with self.assertRaises(ValueError):
                gate.snapshot_index_after_chapter(self.lesson, bad)


class ProbeMathTests(unittest.TestCase):
    def test_world_points_apply_scale_rotation_and_location(self):
        wire = {"k": [[[1.0, 0.0, 0.0]], [], []]}
        entry = ["k", [1.0, 2.0, 3.0], [0.0, 0.0, math.pi / 2], [2.0, 2.0, 2.0], "衣身"]
        points = gate.world_points(entry, wire)
        self.assertAlmostEqual(points[0][0], 1.0)
        self.assertAlmostEqual(points[0][1], 4.0)
        self.assertAlmostEqual(points[0][2], 3.0)
        identity = gate.world_points(["k", [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [1.0, 1.0, 1.0], "x"], wire)
        self.assertEqual(identity, [[1.0, 0.0, 0.0]])

    def test_boundary_loops_find_outer_rim_and_inner_hole(self):
        points, tris = ring_mesh(4)
        loops = gate.boundary_loops(points, tris)
        self.assertEqual([loop["edges"] for loop in loops], [4, 12])
        hole, rim = loops
        self.assertEqual((hole["verts"], round(hole["span"]["X"], 6), round(hole["span"]["Y"], 6)), (4, 1.0, 1.0))
        self.assertEqual((rim["verts"], round(rim["span"]["X"], 6), round(rim["span"]["Y"], 6)), (12, 3.0, 3.0))

    def test_boundary_loops_reject_open_boundary_branches(self):
        # One triangle: every boundary vertex has degree 2 except the loop closure — still a 3-edge loop.
        three = gate.boundary_loops([[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2, 0]])
        self.assertEqual([(l["edges"], l["verts"]) for l in three], [(3, 3)])
        # A bow-tie boundary (two triangles sharing only vertex 0) gives degree 4 at the pinch -> rejected.
        with self.assertRaises(ValueError):
            gate.boundary_loops([[0, 0, 0], [1, 0, 0], [0, 1, 0], [-1, 0, 0], [0, -1, 0]],
                                [[0, 1, 2, 0], [0, 3, 4, 1]])

    def probe_inputs(self):
        points, tris = ring_mesh(4)
        lesson = {"chapters": [{"steps": [{}]}, {"steps": [{}, {}]}]}
        wire = {"k": [points, [], tris]}
        snaps = [[], [], [], [["k", [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [1.0, 1.0, 1.0], "衣身"]]]
        return wire, snaps, lesson

    def test_boundary_probe_accepts_matching_loop(self):
        wire, snaps, lesson = self.probe_inputs()
        probe = {"after_chapter": 2, "object": "衣身",
                 "boundary_loop": {"edges": 4, "span_axis": "Y", "span": 1.0, "tol": 0.01}}
        result = gate.evaluate_boundary_probe(wire, snaps, lesson, probe)
        self.assertTrue(result["ok"], result["message"])
        self.assertEqual((result["snapshot"], result["matched"], result["observed_span"]), (3, 1, 1.0))

    def test_boundary_probe_rejects_wrong_edges_span_or_object(self):
        wire, snaps, lesson = self.probe_inputs()
        base = {"after_chapter": 2, "object": "衣身",
                "boundary_loop": {"edges": 4, "span_axis": "Y", "span": 1.0, "tol": 0.01}}
        wrong_edges = copy.deepcopy(base); wrong_edges["boundary_loop"]["edges"] = 6
        result = gate.evaluate_boundary_probe(wire, snaps, lesson, wrong_edges)
        self.assertFalse(result["ok"])
        self.assertIn("found 0", result["message"])
        wrong_span = copy.deepcopy(base); wrong_span["boundary_loop"]["span"] = 2.0
        result = gate.evaluate_boundary_probe(wire, snaps, lesson, wrong_span)
        self.assertFalse(result["ok"])
        self.assertIn("!= expected", result["message"])
        missing = copy.deepcopy(base); missing["object"] = "袖子"
        result = gate.evaluate_boundary_probe(wire, snaps, lesson, missing)
        self.assertFalse(result["ok"])
        self.assertIn("missing", result["message"])

    def test_boundary_probe_uses_chapter_snapshot_not_last(self):
        # After chapter 1 the snapshot holds no object: proves the probe reads the chapter's snapshot.
        wire, snaps, lesson = self.probe_inputs()
        probe = {"after_chapter": 1, "object": "衣身",
                 "boundary_loop": {"edges": 4, "span_axis": "Y", "span": 1.0, "tol": 0.01}}
        result = gate.evaluate_boundary_probe(wire, snaps, lesson, probe)
        self.assertFalse(result["ok"])
        self.assertEqual(result["snapshot"], 1)


class SummaryTests(unittest.TestCase):
    def lesson_judgment(self):
        lesson = {"chapters": [{}, {}, {}]}
        judgment = {"cards": [{"chapter": 1, "failures": [{"mutant": "m1"}, {"mutant": "m2"}]}]}
        return lesson, judgment

    def record(self, mid, caught_by):
        return {"mutant": mid, "caught_by": caught_by, "export_failed": caught_by == "export"}

    def test_summary_reports_rates_and_accepts_all_caught(self):
        lesson, judgment = self.lesson_judgment()
        control = {"accepted": True, "probes": [{"ok": True}]}
        records = [self.record("m1", "contract"), self.record("m2", "probe")]
        summary = gate.summarize(lesson, judgment, control, records, ["m1", "m2"])
        self.assertEqual(summary["chapter_coverage"], round(1 / 3, 4))
        self.assertEqual((summary["caught_by_contract"], summary["caught_by_probe"]), (1, 1))
        self.assertEqual((summary["detection_rate"], summary["survived"]), (1.0, []))
        self.assertTrue(summary["ok"])

    def test_summary_fails_on_survivor_control_or_registry_drift(self):
        lesson, judgment = self.lesson_judgment()
        control = {"accepted": True, "probes": [{"ok": True}]}
        survived = gate.summarize(lesson, judgment, control, [self.record("m1", "contract"),
                                                              self.record("m2", "survived")], ["m1", "m2"])
        self.assertFalse(survived["ok"])
        self.assertEqual((survived["survived"], survived["detection_rate"]), (["m2"], 0.5))
        failed_control = gate.summarize(lesson, judgment, {"accepted": False, "probes": []},
                                        [self.record("m1", "contract"), self.record("m2", "probe")], ["m1", "m2"])
        self.assertFalse(failed_control["ok"])
        bad_probe = gate.summarize(lesson, judgment, {"accepted": True, "probes": [{"ok": False}]},
                                   [self.record("m1", "contract"), self.record("m2", "probe")], ["m1", "m2"])
        self.assertFalse(bad_probe["ok"])
        undeclared = gate.summarize(lesson, judgment, control,
                                    [self.record("m1", "contract"), self.record("m2", "probe")], ["m1", "m2", "m3"])
        self.assertEqual(undeclared["undeclared_mutants"], ["m3"])
        self.assertFalse(undeclared["ok"])
        missing = gate.summarize(lesson, judgment, control,
                                 [self.record("m1", "contract"), self.record("m2", "probe")], ["m1"])
        self.assertEqual(missing["missing_mutants"], ["m2"])
        self.assertFalse(missing["ok"])

    def test_contract_reason_picks_first_value_error(self):
        text = "Traceback...\nValueError: Chapter 4 衣身 topology.boundaries 1 != expected 2\nmore"
        self.assertIn("topology.boundaries 1 != expected 2", gate.contract_reason(text))
        self.assertEqual(gate.contract_reason("boom"), "boom")


class EvidenceAndSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lesson = lesson_data()
        cls.judgment = library.load_judgment(COURSES, "tshirt-d")
        cls.evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        cls.pages = site_build.build(root=ROOT, use_releases=False)
        cls.page = cls.pages["courses/tshirt-d/index.html"].decode("utf-8")

    def test_recorded_gate_run_matches_card_source(self):
        evidence = self.evidence
        self.assertTrue(evidence["ok"], "re-run scripts/judgment_gate.py --course tshirt-d")
        self.assertEqual(evidence["cards"], [{"id": c["id"], "chapter": c["chapter"],
                                              "chapter_title": c["chapter_title"]} for c in self.judgment["cards"]])
        self.assertTrue(evidence["control"]["accepted"])
        probes = {p["card"]: p for p in evidence["control"]["probes"]}
        for card in self.judgment["cards"]:
            if not card.get("probe"):
                continue
            probe = probes[card["id"]]
            self.assertTrue(probe["ok"], probe["message"])
            want = card["probe"]["boundary_loop"]
            self.assertLessEqual(abs(probe["observed_span"] - want["span"]), want["tol"])

        records = {r["mutant"]: r for r in evidence["mutants"]}
        declared = [f["mutant"] for c in self.judgment["cards"] for f in c["failures"]]
        self.assertEqual(list(records), declared)
        for mid in declared:
            self.assertEqual(records[mid]["caught_by"], "probe" if mid == "tshirt-half-sleeve" else "contract", mid)
            self.assertFalse(records[mid]["export_failed"], mid)
        # A survivor in the recorded run can never be silently accepted.
        self.assertEqual(records["tshirt-half-sleeve"]["probe_failed"], True)
        self.assertTrue(records["tshirt-half-sleeve"]["probe_message"])
        summary = evidence["summary"]
        coverage = library.judgment_coverage(self.lesson, self.judgment)
        self.assertEqual(summary["chapter_coverage"], coverage["coverage"])
        self.assertEqual((summary["declared_mutants"], summary["caught"], summary["detection_rate"]),
                         (len(declared), len(declared), 1.0))
        self.assertEqual((summary["caught_by_contract"], summary["caught_by_probe"]), (2, 1))
        self.assertEqual((summary["survived"], summary["export_failed"]), ([], []))

    def test_course_page_renders_cards_between_selection_and_chapters(self):
        page = self.page
        for anchor in ('id="method-selection"', 'id="expert-judgment"', '<h2>章节'):
            self.assertIn(anchor, page)
        self.assertLess(page.index('id="method-selection"'), page.index('id="expert-judgment"'))
        self.assertLess(page.index('id="expert-judgment"'), page.index('<h2>章节'))
        for card in self.judgment["cards"]:
            self.assertIn(f'id="judgment-{card["id"]}"', page)
            self.assertIn(f'第 {card["chapter"]} 章 · {card["chapter_title"]}', page)
            for item in card["gate"] + card["signal"] + card["transfer"]:
                self.assertIn(site_build.escape(item), page)
            for row in card["decisions"]:
                self.assertIn(site_build.escape(row["then"]), page)
                self.assertIn(site_build.escape(row["why"]), page)
            for row in card["alternatives"]:
                self.assertIn(site_build.escape(row["rejected"]), page)
            for row in card["failures"]:
                self.assertIn(f'<code>{row["mutant"]}</code>', page)
                self.assertIn(site_build.escape(row["diagnose"]), page)
                self.assertIn(site_build.escape(row["repair"]), page)
        self.assertIn("边界环须有 6 条边", page)
        self.assertIn("scripts/judgment_gate.py", page)
        # A course without judgment.json renders no block.
        other = self.pages["courses/tshirt-b/index.html"].decode("utf-8")
        self.assertNotIn('id="expert-judgment"', other)

    def test_judgment_source_is_part_of_the_site_receipt(self):
        manifest = json.loads(self.pages["site-manifest.json"].decode("utf-8"))
        self.assertIn("courses/tshirt-d/judgment.json", manifest["inputs"])

    def test_broken_judgment_file_stops_site_build(self):
        with tempfile.TemporaryDirectory(prefix="judgment-site-") as tmp:
            root = Path(tmp)
            (root / "courses/tshirt-d").mkdir(parents=True)
            (root / "docs").mkdir()
            (root / "docs/INDEX.md").write_text("# 索引\n\n占位。\n", encoding="utf-8")
            (root / "site.json").write_text(json.dumps({
                "schema": 1, "title": "测试站点",
                "docs": [{"source": "docs/INDEX.md", "slug": "index", "title": "索引"}],
                "courses": {"slug": "courses"},
            }, ensure_ascii=False), encoding="utf-8")
            (root / "courses/tshirt-d/tshirt-d.json").write_text(LESSON.read_text(encoding="utf-8"), encoding="utf-8")
            (root / "courses/tshirt-d/judgment.json").write_text("{bad", encoding="utf-8")
            with self.assertRaises(ValueError):
                site_build.build(root=root, releases_dir=None, use_releases=False)


if __name__ == "__main__":
    unittest.main()