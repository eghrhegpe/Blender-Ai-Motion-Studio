# test-suite: unit order=68
"""Gate for the expert-layer judgment cards and the shared declarative probes.

Answers the critique "专业知识没有转化为学习能力": the expert layer (judge first ->
watch the signal -> act -> diagnose failures) is a structured sidecar beside the
lesson, not prose. Round 3: the probe layer is reused by a second, structurally
different course (goblet) by declaration only, combined faults are tested, and
the verdict vocabulary keeps three outcomes strictly apart. Round 4 adds loop
direction semantics (oriented plane normal, in-plane principal-axis twist, and
left/right cuffs checked as separate loop signatures):

    caught / survived / inconclusive

Only ``caught`` counts as detection; a fixture that fails to build is
``inconclusive`` and makes the gate not ok. Contract:

1. shape is validated fail-closed by ``course_library.load_judgment`` (cards,
   shared probes, cross-references, finite thresholds, no unreferenced probe);
2. every card anchors to a real chapter and its exact title; every declared
   failure mutant is registered in ``scripts/judgment_gate.py`` and its mutation
   hits the intended chapter/steps without touching the base lesson; survey
   candidates are registered separately and never overlap card mutants;
3. the recorded real-Blender gate runs (``courses/<id>/evidence/judgment_gate.json``)
   agree with the card source: control accepted with every referenced probe
   passing, every declared mutant caught, verdicts and thresholds consistent;
4. combined fixtures catch two faults at once; survey and gate summaries refuse
   to call an inconclusive experiment a detection;
5. the goblet course reuses the same probe code by declaration only: its
   judgment.json, gate evidence and rendered course page prove cross-course use;
6. the static site renders the block between method selection and chapters and
   lists judgment.json in the build receipt.

Pure standard library, no Blender at test time: runs in the blocking unit gate
and in the CI fast gate.
"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import course_library as library  # noqa: E402
import judgment_gate as gate  # noqa: E402
import loop_probe  # noqa: E402
import site_build  # noqa: E402

COURSES = ROOT / "courses"
LESSON = COURSES / "tshirt-d" / "tshirt-d.json"
JUDGMENT = COURSES / "tshirt-d" / "judgment.json"
EVIDENCE = COURSES / "tshirt-d" / "evidence" / "judgment_gate.json"
SURVEY = COURSES / "tshirt-d" / "evidence" / "negative_survey.json"
GOBLET_LESSON = COURSES / "goblet" / "goblet.json"
GOBLET_JUDGMENT = COURSES / "goblet" / "judgment.json"
GOBLET_EVIDENCE = COURSES / "goblet" / "evidence" / "judgment_gate.json"


def lesson_data():
    return json.loads(LESSON.read_text(encoding="utf-8"))


def goblet_data():
    return json.loads(GOBLET_LESSON.read_text(encoding="utf-8"))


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
        for cid, path in (("tshirt-d", JUDGMENT), ("goblet", GOBLET_JUDGMENT)):
            loaded = library.load_judgment(COURSES, cid)
            self.assertEqual(loaded, json.loads(path.read_text(encoding="utf-8")))
        loaded = library.load_judgment(COURSES, "tshirt-d")
        self.assertEqual([c["id"] for c in loaded["cards"]],
                         ["collar-hem-waist", "shoulder-sleeve", "mirror-weld", "shell-thickness"])
        self.assertEqual([c["chapter"] for c in loaded["cards"]], [3, 4, 5, 6])
        self.assertEqual(sorted(loaded["probes"]), ["openings-after-weld", "shell-thickness"])
        goblet = library.load_judgment(COURSES, "goblet")
        self.assertEqual([c["id"] for c in goblet["cards"]], ["vessel-mouth-profile"])
        self.assertEqual(list(goblet["probes"]), ["vessel-openings"])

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
        self.assert_bad(lambda d: d["cards"][1].update(chapter=3))            # duplicate chapter
        self.assert_bad(lambda d: d["cards"][1].update(id="collar-hem-waist"))  # duplicate id
        self.assert_bad(lambda d: d["cards"][0].update(gate=[]))
        self.assert_bad(lambda d: d["cards"][0].update(signal=[""]))
        self.assert_bad(lambda d: d["cards"][0].update(transfer=[]))
        self.assert_bad(lambda d: d["cards"][0]["decisions"][0].pop("why"))
        self.assert_bad(lambda d: d["cards"][0]["alternatives"][0].pop("rejected"))
        self.assert_bad(lambda d: d["cards"][0]["failures"][0].pop("repair"))
        self.assert_bad(lambda d: d["cards"][0]["failures"][1].update(mutant=d["cards"][0]["failures"][0]["mutant"]))
        self.assert_bad(lambda d: d["cards"][0].update(probe="no-such-probe"))
        self.assert_bad(lambda d: d["cards"][3].pop("probe"))                  # leaves shell-thickness unused
        self.assert_bad(lambda d: d.update(probes={}))                         # cards point at nothing
        self.assert_bad(lambda d: d["probes"].update(orphan=copy.deepcopy(d["probes"]["shell-thickness"])))

    def test_malformed_probes_fail_closed(self):
        p = lambda d: d["probes"]["openings-after-weld"]
        self.assert_bad(lambda d: p(d).update(after_chapter=0))
        self.assert_bad(lambda d: p(d).update(after_chapter=True))
        self.assert_bad(lambda d: p(d).update(object=""))
        self.assert_bad(lambda d: p(d).update(extra="x"))
        self.assert_bad(lambda d: p(d).update(components=0))
        def no_checks(d):
            for key in ("components", "seam", "loops", "waist"):
                d["probes"]["openings-after-weld"].pop(key)
        self.assert_bad(no_checks)
        self.assert_bad(lambda d: p(d)["seam"].update(axis="W"))
        self.assert_bad(lambda d: p(d)["seam"].update(band=0))
        self.assert_bad(lambda d: p(d)["seam"].update(min=60, max=50))
        self.assert_bad(lambda d: p(d)["seam"].update(extra=1))
        self.assert_bad(lambda d: p(d)["loops"][0].update(edges=2))
        self.assert_bad(lambda d: p(d)["loops"][0].update(tol=0))
        self.assert_bad(lambda d: p(d)["loops"][0].update(name=""))
        self.assert_bad(lambda d: p(d)["loops"][0].update(span={"W": 1.0}))
        self.assert_bad(lambda d: p(d)["loops"][0].update(center={"X": "big"}))
        self.assert_bad(lambda d: p(d)["loops"][1].update(name=p(d)["loops"][0]["name"]))
        cuff = lambda d: p(d)["loops"][2]          # 右袖口: direction semantics
        self.assert_bad(lambda d: cuff(d)["normal"].pop("tol"))
        self.assert_bad(lambda d: cuff(d)["normal"].update(Y=1.5))       # not a unit-vector component
        self.assert_bad(lambda d: cuff(d)["normal"].update(extra=0.1))
        self.assert_bad(lambda d: cuff(d)["twist"].update(ref="W"))
        self.assert_bad(lambda d: cuff(d)["twist"].pop("tol"))
        self.assert_bad(lambda d: cuff(d)["twist"].update(deg="north"))
        self.assert_bad(lambda d: p(d)["waist"].update(across="Z", along="Z"))
        self.assert_bad(lambda d: p(d)["waist"].update(band=[0.35, 0.15]))
        self.assert_bad(lambda d: p(d)["waist"].pop("hem_below"))
        self.assert_bad(lambda d: p(d)["waist"].update(ratio=0))
        s = lambda d: d["probes"]["shell-thickness"]["thickness"]
        self.assert_bad(lambda d: s(d).update(reference_after_chapter=6))   # not before after_chapter
        self.assert_bad(lambda d: s(d).update(median=0))
        self.assert_bad(lambda d: s(d).update(tol=0))
        self.assert_bad(lambda d: s(d).pop("tol"))

    def test_non_finite_thresholds_fail_closed(self):
        # Python's json module round-trips NaN/Infinity; they must never become a passing threshold.
        p = lambda d: d["probes"]["openings-after-weld"]
        self.assert_bad(lambda d: p(d)["loops"][0]["span"].update(X=float("nan")))
        self.assert_bad(lambda d: p(d)["loops"][0]["span"].update(Y=float("inf")))
        self.assert_bad(lambda d: p(d)["loops"][0].update(center={"X": float("-inf")}))
        self.assert_bad(lambda d: p(d)["loops"][0].update(tol=float("inf")))
        self.assert_bad(lambda d: p(d)["waist"].update(ratio=float("nan")))
        self.assert_bad(lambda d: p(d)["waist"].update(band=[0.15, float("nan")]))
        self.assert_bad(lambda d: p(d)["waist"].update(hem_below=float("nan")))
        self.assert_bad(lambda d: d["probes"]["openings-after-weld"]["loops"][2]["normal"].update(X=float("nan")))
        self.assert_bad(lambda d: d["probes"]["openings-after-weld"]["loops"][2]["normal"].update(tol=float("inf")))
        self.assert_bad(lambda d: d["probes"]["openings-after-weld"]["loops"][2]["twist"].update(deg=float("nan")))
        self.assert_bad(lambda d: d["probes"]["openings-after-weld"]["loops"][2]["twist"].update(tol=float("inf")))
        self.assert_bad(lambda d: d["probes"]["shell-thickness"]["thickness"].update(median=float("inf")))

    def test_coverage_counts_chapters_with_cards(self):
        data = lesson_data()
        judgment = library.load_judgment(COURSES, "tshirt-d")
        coverage = library.judgment_coverage(data, judgment)
        self.assertEqual(coverage, {"chapters": 6, "cards": 4, "covered": 4,
                                    "coverage": round(4 / 6, 4), "mutants": 15})
        self.assertEqual(library.judgment_coverage(data, None)["coverage"], 0.0)
        goblet_cov = library.judgment_coverage(goblet_data(), library.load_judgment(COURSES, "goblet"))
        self.assertEqual(goblet_cov, {"chapters": 5, "cards": 1, "covered": 1, "coverage": 0.2, "mutants": 2})


class WiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lesson = lesson_data()
        cls.judgment = library.load_judgment(COURSES, "tshirt-d")
        cls.registry = gate.mutants_for("tshirt-d")
        cls.combined = gate.combined_for("tshirt-d")
        cls.survey = gate.survey_for("tshirt-d")
        cls.goblet = goblet_data()
        cls.goblet_judgment = library.load_judgment(COURSES, "goblet")
        cls.goblet_registry = gate.mutants_for("goblet")

    def test_cards_anchor_to_real_chapters_and_titles(self):
        for lesson, judgment in ((self.lesson, self.judgment), (self.goblet, self.goblet_judgment)):
            titles = [c["title"] for c in lesson["chapters"]]
            for card in judgment["cards"]:
                self.assertLessEqual(card["chapter"], len(titles), card["id"])
                self.assertEqual(card["chapter_title"], titles[card["chapter"] - 1], card["id"])
                self.assertIn(card["probe"], judgment["probes"])

    def test_probes_reference_real_earlier_chapters(self):
        for lesson, judgment in ((self.lesson, self.judgment), (self.goblet, self.goblet_judgment)):
            total = sum(len(c.get("steps", [])) for c in lesson["chapters"])
            for pid, probe in judgment["probes"].items():
                self.assertLessEqual(probe["after_chapter"], len(lesson["chapters"]), pid)
                self.assertLessEqual(loop_probe.snapshot_index_after_chapter(lesson, probe["after_chapter"]), total)
                if "thickness" in probe:
                    self.assertLess(probe["thickness"]["reference_after_chapter"], probe["after_chapter"], pid)
            for card in judgment["cards"]:
                self.assertGreaterEqual(judgment["probes"][card["probe"]]["after_chapter"], card["chapter"], card["id"])
        self.assertEqual(self.judgment["probes"]["openings-after-weld"]["after_chapter"], 5)
        self.assertEqual(self.judgment["probes"]["shell-thickness"]["after_chapter"], 6)
        self.assertEqual(self.goblet_judgment["probes"]["vessel-openings"]["after_chapter"], 4)

    def test_failures_and_registry_biject(self):
        for judgment, registry in ((self.judgment, self.registry), (self.goblet_judgment, self.goblet_registry)):
            declared = [f["mutant"] for c in judgment["cards"] for f in c["failures"]]
            self.assertEqual(len(declared), len(set(declared)))
            self.assertEqual(set(declared), set(registry))
        self.assertEqual(len(self.registry), 15)
        self.assertEqual(set(self.goblet_registry), {"goblet-neck-not-pinched", "goblet-mouth-not-flared"})
        # T-shirt cards and survey candidates are disjoint; goblet has its own registry.
        self.assertTrue(set(self.survey).isdisjoint(self.registry))
        self.assertTrue(set(self.goblet_registry).isdisjoint(self.registry))
        self.assertEqual({c["chapter"] for c in self.judgment["cards"]}, {3, 4, 5, 6})
        self.assertEqual({m["chapter"] for m in self.survey.values()}, {1, 2})

    def test_combined_registry(self):
        self.assertEqual(list(self.combined), [
            "combo-half-sleeve-no-taper", "combo-wide-flat-collar",
            "combo-unwelded-no-waist", "combo-closed-cuff-no-lift"])
        for cid, combo in self.combined.items():
            self.assertTrue(combo["probes"], cid)
            for pid in combo["probes"]:
                self.assertIn(pid, self.judgment["probes"], cid)
        self.assertEqual(gate.combined_for("goblet"), {})

    def test_each_mutation_touches_only_its_chapter(self):
        base = self.lesson
        before = copy.deepcopy(base)
        expected_chapter = {
            "tshirt-wide-collar": 3, "tshirt-flat-collar": 3, "tshirt-narrow-hem": 3,
            "tshirt-no-waist": 3, "tshirt-no-shoulder-lift": 3,
            "tshirt-cuff-closed": 4, "tshirt-half-sleeve": 4, "tshirt-no-sleeve-taper": 4,
            "tshirt-cuff-twist": 4, "tshirt-cuff-inverted": 4, "tshirt-cuff-tilt": 4,
            "tshirt-mirror-unwelded": 5, "tshirt-mirror-missing": 5,
            "tshirt-thin-shell": 6, "tshirt-thick-shell": 6,
            "ch1-short-plane": 1, "ch1-fewer-arc-cuts": 1, "ch1-fewer-row-cuts": 1,
            "ch1-misaligned-edge": 1, "ch2-wrong-depth": 2, "ch2-off-center": 2,
            "ch2-bend-150": 2, "ch2-no-bend-apply": 2,
        }
        everything = dict(self.registry, **self.survey)
        self.assertEqual(set(everything), set(expected_chapter))
        for mid, mutant in everything.items():
            lesson = copy.deepcopy(base)
            mutant["mutate"](lesson)
            changed = [i + 1 for i, (a, b) in enumerate(zip(base["chapters"], lesson["chapters"])) if a != b]
            self.assertEqual(changed, [expected_chapter[mid]], mid)
            self.assertEqual(len(lesson["chapters"]), len(base["chapters"]), mid)
        # Combined fixtures touch exactly the chapters of their two component faults.
        expected_combined = {
            "combo-half-sleeve-no-taper": [4], "combo-wide-flat-collar": [3],
            "combo-unwelded-no-waist": [3, 5], "combo-closed-cuff-no-lift": [3, 4],
        }
        for cid, combo in self.combined.items():
            lesson = copy.deepcopy(base)
            combo["mutate"](lesson)
            changed = [i + 1 for i, (a, b) in enumerate(zip(base["chapters"], lesson["chapters"])) if a != b]
            self.assertEqual(changed, expected_combined[cid], cid)
        self.assertEqual(before, base)  # base lesson never mutated in place

    def test_goblet_mutations_touch_only_chapter3(self):
        base = self.goblet
        before = copy.deepcopy(base)
        for mid, mutant in self.goblet_registry.items():
            lesson = copy.deepcopy(base)
            mutant["mutate"](lesson)
            changed = [i + 1 for i, (a, b) in enumerate(zip(base["chapters"], lesson["chapters"])) if a != b]
            self.assertEqual(changed, [3], mid)
            self.assertEqual(len(lesson["chapters"]), len(base["chapters"]), mid)
        self.assertEqual(before, base)

    def test_specific_mutations_hit_intended_steps(self):
        base = self.lesson
        m = self.registry

        lesson = copy.deepcopy(base); m["tshirt-cuff-closed"]["mutate"](lesson)
        self.assertNotIn("DEL", [s["cmd"] for s in lesson["chapters"][3]["steps"]])
        self.assertEqual([s["cmd"] for s in lesson["chapters"][3]["steps"]],
                         [s["cmd"] for s in base["chapters"][3]["steps"] if s["cmd"] != "DEL"])

        for mid, cmd in (("tshirt-cuff-twist", "R X 90"), ("tshirt-cuff-inverted", "R Y 180"),
                         ("tshirt-cuff-tilt", "R Y 8")):
            lesson = copy.deepcopy(base); m[mid]["mutate"](lesson)
            cmds = [s["cmd"] for s in lesson["chapters"][3]["steps"]]
            self.assertIn(cmd, cmds, mid)
            self.assertEqual(cmds.index(cmd), cmds.index("S YZ 0.96") + 1, mid)
            self.assertEqual(cmds[-1], "DEL", mid)
            self.assertNotIn(cmd, [s["cmd"] for s in base["chapters"][3]["steps"]], mid)

        lesson = copy.deepcopy(base); m["tshirt-half-sleeve"]["mutate"](lesson)
        face = lesson["chapters"][3]["steps"][0]
        self.assertEqual((face["cmd"], len(face["near"])), ("FACE", 1))
        self.assertEqual(face["near"], base["chapters"][3]["steps"][0]["near"][:1])

        lesson = copy.deepcopy(base); m["tshirt-mirror-unwelded"]["mutate"](lesson)
        cmds = [s["cmd"] for s in lesson["chapters"][4]["steps"]]
        self.assertIn("MIRROR", cmds)
        self.assertNotIn("MIRROR 0.001", cmds)
        self.assertIn("MIRROR 0.001", [s["cmd"] for s in base["chapters"][4]["steps"]])

        lesson = copy.deepcopy(base); m["tshirt-thin-shell"]["mutate"](lesson)
        self.assertIn("SOLIDIFY 0.001", [s["cmd"] for s in lesson["chapters"][5]["steps"]])

        lesson = copy.deepcopy(base); m["tshirt-no-waist"]["mutate"](lesson)
        self.assertIn("S XY 1.0", [s["cmd"] for s in lesson["chapters"][2]["steps"]])
        self.assertNotIn("S XY 0.93", [s["cmd"] for s in lesson["chapters"][2]["steps"]])

        g = self.goblet
        for mid, old, new in (("goblet-neck-not-pinched", "S XY 0.898", "S XY 0.98"),
                              ("goblet-mouth-not-flared", "S XY 1.036", "S XY 1.0")):
            lesson = copy.deepcopy(g)
            self.goblet_registry[mid]["mutate"](lesson)
            cmds = [s["cmd"] for s in lesson["chapters"][2]["steps"]]
            self.assertIn(new, cmds, mid)
            self.assertNotIn(old, cmds, mid)
            self.assertIn(old, [s["cmd"] for s in g["chapters"][2]["steps"]], mid)

    def test_snapshot_index_after_chapter(self):
        self.assertEqual(loop_probe.snapshot_index_after_chapter(self.lesson, 1), 9)
        self.assertEqual(loop_probe.snapshot_index_after_chapter(self.lesson, 4), 44)
        self.assertEqual(loop_probe.snapshot_index_after_chapter(self.lesson, 5), 48)
        self.assertEqual(loop_probe.snapshot_index_after_chapter(self.lesson, 6), 49)
        self.assertEqual(loop_probe.snapshot_index_after_chapter(self.goblet, 4), 32)
        self.assertEqual(loop_probe.snapshot_index_after_chapter(self.goblet, 5), 35)


class SummaryTests(unittest.TestCase):
    def lesson_judgment(self):
        lesson = {"chapters": [{}, {}, {}]}
        judgment = {"cards": [{"chapter": 1, "failures": [{"mutant": "m1"}, {"mutant": "m2"}]}]}
        return lesson, judgment

    def record(self, mid, verdict, caught_by=None, probe_failed=None, contract_rejected=None):
        return {"mutant": mid, "verdict": verdict, "caught_by": caught_by,
                "probe_failed": (caught_by == "probe") if probe_failed is None else probe_failed,
                "contract_rejected": (caught_by == "contract") if contract_rejected is None else contract_rejected}

    def test_summary_reports_rates_and_accepts_all_caught(self):
        lesson, judgment = self.lesson_judgment()
        control = {"accepted": False, "probes": []}  # summarize only checks this flag
        control = {"accepted": True, "probes": [{"ok": True}]}
        records = [self.record("m1", "caught", "contract"), self.record("m2", "caught", "probe")]
        summary = gate.summarize(lesson, judgment, control, records, ["m1", "m2"])
        self.assertEqual(summary["chapter_coverage"], round(1 / 3, 4))
        self.assertEqual(summary["verdicts"], {"caught": 2, "survived": 0, "inconclusive": 0})
        self.assertEqual((summary["caught_by_contract"], summary["caught_by_probe"]), (1, 1))
        self.assertEqual((summary["probe_failed_total"], summary["contract_rejected_total"]), (1, 1))
        self.assertEqual((summary["detection_rate"], summary["survived"], summary["inconclusive"]), (1.0, [], []))
        self.assertTrue(summary["ok"])

    def test_inconclusive_is_not_detection_and_blocks_ok(self):
        lesson, judgment = self.lesson_judgment()
        control = {"accepted": True, "probes": [{"ok": True}]}
        records = [self.record("m1", "caught", "contract"), self.record("m2", "inconclusive", None)]
        summary = gate.summarize(lesson, judgment, control, records, ["m1", "m2"])
        self.assertEqual(summary["verdicts"], {"caught": 1, "survived": 0, "inconclusive": 1})
        self.assertEqual((summary["caught"], summary["valid_mutants"], summary["detection_rate"]), (1, 1, 1.0))
        self.assertEqual((summary["inconclusive"], summary["survived"]), (["m2"], []))
        self.assertFalse(summary["ok"])

    def test_summary_fails_on_survivor_control_or_registry_drift(self):
        lesson, judgment = self.lesson_judgment()
        control = {"accepted": True, "probes": [{"ok": True}]}
        records = [self.record("m1", "caught", "contract"), self.record("m2", "caught", "probe")]
        survived = gate.summarize(lesson, judgment, control,
                                  [self.record("m1", "caught", "contract"), self.record("m2", "survived")], ["m1", "m2"])
        self.assertFalse(survived["ok"])
        self.assertEqual((survived["survived"], survived["detection_rate"]), (["m2"], 0.5))
        failed_control = gate.summarize(lesson, judgment, {"accepted": False, "probes": []}, records, ["m1", "m2"])
        self.assertFalse(failed_control["ok"])
        bad_probe = gate.summarize(lesson, judgment, {"accepted": True, "probes": [{"ok": False}]}, records, ["m1", "m2"])
        self.assertFalse(bad_probe["ok"])
        undeclared = gate.summarize(lesson, judgment, control, records, ["m1", "m2", "m3"])
        self.assertEqual(undeclared["undeclared_mutants"], ["m3"])
        self.assertFalse(undeclared["ok"])
        missing = gate.summarize(lesson, judgment, control, records, ["m1"])
        self.assertEqual(missing["missing_mutants"], ["m2"])
        self.assertFalse(missing["ok"])

    def test_combined_fixtures_gate_ok(self):
        lesson, judgment = self.lesson_judgment()
        control = {"accepted": True, "probes": [{"ok": True}]}
        records = [self.record("m1", "caught", "contract"), self.record("m2", "caught", "probe")]
        combined = [{"id": "c1", "verdict": "caught", "caught_by": "probe"}]
        ok = gate.summarize(lesson, judgment, control, records, ["m1", "m2"], combined, ["c1"])
        self.assertEqual((ok["combined_total"], ok["combined_caught"], ok["ok"]), (1, 1, True))
        # A surviving or inconclusive combined fixture blocks the gate.
        for bad_verdict in ("survived", "inconclusive"):
            bad = gate.summarize(lesson, judgment, control, records, ["m1", "m2"],
                                 [{"id": "c1", "verdict": bad_verdict, "caught_by": None}], ["c1"])
            self.assertFalse(bad["ok"], bad_verdict)
            self.assertEqual(bad["combined_" + bad_verdict], ["c1"])
        # Registry mismatch blocks the gate.
        unexercised = gate.summarize(lesson, judgment, control, records, ["m1", "m2"], [], ["c1"])
        self.assertEqual(unexercised["combined_undeclared"], ["c1"])   # registered but never run
        self.assertFalse(unexercised["ok"])
        unregistered = gate.summarize(lesson, judgment, control, records, ["m1", "m2"], combined, ["c1", "c2"])
        self.assertEqual(unregistered["combined_undeclared"], ["c2"])   # registered but never run
        self.assertFalse(unregistered["ok"])

    def test_survey_summary_never_counts_inconclusive_as_ok(self):
        # The core P0 rule: caught is detection, survived is a blind spot, inconclusive is an unfinished experiment.
        records = [{"id": "a", "verdict": "caught"}, {"id": "b", "verdict": "inconclusive"}]
        summary = gate.summarize_survey(records)
        self.assertEqual(summary, {
            "total": 2, "valid": 1, "caught": 1, "survived_count": 0, "inconclusive_count": 1,
            "survived": [], "inconclusive": ["b"], "detection_rate": 1.0, "ok": False})
        self.assertEqual(gate.summarize_survey([{"id": "a", "verdict": "caught"}])["ok"], True)
        mixed = gate.summarize_survey([{"id": "a", "verdict": "caught"}, {"id": "b", "verdict": "survived"}])
        self.assertEqual((mixed["valid"], mixed["detection_rate"], mixed["survived"], mixed["ok"]),
                         (2, 0.5, ["b"], False))
        only_survived = gate.summarize_survey([{"id": "b", "verdict": "survived"}])
        self.assertEqual((only_survived["valid"], only_survived["detection_rate"], only_survived["ok"]), (1, 0.0, False))
        self.assertFalse(gate.summarize_survey([])["ok"])

    def test_contract_reason_picks_first_value_error(self):
        text = "Traceback...\nValueError: Chapter 4 衣身 topology.boundaries 1 != expected 2\nmore"
        self.assertIn("topology.boundaries 1 != expected 2", gate.contract_reason(text))
        self.assertEqual(gate.contract_reason("boom"), "boom")
        self.assertEqual(gate.contract_reason(""), "")


class EvidenceAndSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lesson = lesson_data()
        cls.judgment = library.load_judgment(COURSES, "tshirt-d")
        cls.evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        cls.survey = json.loads(SURVEY.read_text(encoding="utf-8"))
        cls.goblet = goblet_data()
        cls.goblet_judgment = library.load_judgment(COURSES, "goblet")
        cls.goblet_evidence = json.loads(GOBLET_EVIDENCE.read_text(encoding="utf-8"))
        cls.pages = site_build.build(root=ROOT, use_releases=False)
        cls.page = cls.pages["courses/tshirt-d/index.html"].decode("utf-8")
        cls.goblet_page = cls.pages["courses/goblet/index.html"].decode("utf-8")

    def check_gate_evidence(self, course, lesson, judgment, evidence, registered, combined_registered):
        self.assertEqual(evidence["schema"], 3)
        self.assertTrue(evidence["ok"], f"re-run scripts/judgment_gate.py --course {course}")
        self.assertEqual(evidence["course"], course)
        self.assertEqual(evidence["cards"], [{"id": c["id"], "chapter": c["chapter"],
                                              "chapter_title": c["chapter_title"], "probe": c["probe"]}
                                             for c in judgment["cards"]])
        self.assertEqual(sorted(evidence["probes"]), sorted(judgment["probes"]))
        self.assertTrue(evidence["control"]["accepted"])
        for probe in evidence["control"]["probes"]:
            self.assertTrue(probe["ok"], probe["message"])
            self.assertEqual({c["kind"] for c in probe["checks"]},
                             set(judgment["probes"][probe["id"]]) - {"after_chapter", "object"}, probe["id"])
        records = {r["mutant"]: r for r in evidence["mutants"]}
        declared = [f["mutant"] for c in judgment["cards"] for f in c["failures"]]
        self.assertEqual(list(records), declared)
        self.assertEqual(set(declared), set(registered))
        for card in judgment["cards"]:
            for failure in card["failures"]:
                rec = records[failure["mutant"]]
                self.assertEqual(rec["card"], card["id"])
                self.assertEqual(rec["probe"], card["probe"])
                self.assertEqual(rec["verdict"], "caught", failure["mutant"])
                self.assertIn(rec["caught_by"], ("contract", "probe"), failure["mutant"])
                self.assertFalse(rec["export_failed"], failure["mutant"])
                if rec["contract_rejected"]:
                    self.assertTrue(rec["reason"].startswith("ValueError:"), rec["reason"])
                if rec["probe_failed"]:
                    self.assertTrue(rec["probe_message"], failure["mutant"])
                self.assertTrue(rec["contract_rejected"] or rec["probe_failed"], failure["mutant"])
        # Combined fixtures: registered set matches, all caught, none inconclusive.
        combined = {r["id"]: r for r in evidence["combined"]}
        self.assertEqual(list(combined), list(combined_registered))
        for cid, rec in combined.items():
            self.assertEqual(rec["verdict"], "caught", cid)
            self.assertIn(rec["caught_by"], ("contract", "probe"), cid)
            self.assertTrue(rec["contract_rejected"] or rec["probe_failed"], cid)
            self.assertEqual(rec["probes_expected"], list(combined_registered[cid]["probes"]), cid)
            self.assertTrue(rec["probe_failed"], cid)       # probes independently re-flag every combined fault
        summary = evidence["summary"]
        coverage = library.judgment_coverage(lesson, judgment)
        self.assertEqual(summary["chapter_coverage"], coverage["coverage"])
        self.assertEqual(summary["verdicts"], {"caught": len(declared), "survived": 0, "inconclusive": 0})
        self.assertEqual((summary["declared_mutants"], summary["caught"], summary["detection_rate"]),
                         (len(declared), len(declared), 1.0))
        self.assertEqual((summary["survived"], summary["inconclusive"]), ([], []))
        self.assertEqual((summary["combined_total"], summary["combined_caught"],
                          summary["combined_survived"], summary["combined_inconclusive"]),
                         (len(combined), len(combined), [], []))
        self.assertTrue(summary["ok"])
        return records, combined

    def test_recorded_gate_run_matches_card_source(self):
        records, combined = self.check_gate_evidence(
            "tshirt-d", self.lesson, self.judgment, self.evidence,
            gate.mutants_for("tshirt-d"), gate.combined_for("tshirt-d"))
        # Exact layer split recorded by the real run: contract also sees weld/closed-cuff; probe-only catches the rest.
        self.assertEqual(sorted(m for m, r in records.items() if r["caught_by"] == "contract"),
                         ["tshirt-cuff-closed", "tshirt-mirror-missing", "tshirt-mirror-unwelded"])
        self.assertEqual(sorted(m for m, r in records.items() if r["caught_by"] == "probe"),
                         ["tshirt-cuff-inverted", "tshirt-cuff-tilt", "tshirt-cuff-twist",
                          "tshirt-flat-collar", "tshirt-half-sleeve", "tshirt-narrow-hem", "tshirt-no-shoulder-lift",
                          "tshirt-no-sleeve-taper", "tshirt-no-waist", "tshirt-thick-shell", "tshirt-thin-shell",
                          "tshirt-wide-collar"])
        self.assertEqual(sorted(m for m, r in records.items() if r["probe_failed"]), sorted(records))
        self.assertEqual((self.evidence["summary"]["caught_by_contract"],
                          self.evidence["summary"]["caught_by_probe"],
                          self.evidence["summary"]["probe_failed_total"]), (3, 12, 15))
        # Combined: two caught by probe only, two also rejected by the contract; both layers fire on all four.
        self.assertEqual(sorted(m for m, r in combined.items() if r["caught_by"] == "probe"),
                         ["combo-half-sleeve-no-taper", "combo-wide-flat-collar"])
        self.assertEqual(sorted(m for m, r in combined.items() if r["caught_by"] == "contract"),
                         ["combo-closed-cuff-no-lift", "combo-unwelded-no-waist"])

    def test_recorded_gate_thresholds_match_probe_source(self):
        # If a probe threshold in judgment.json changes, the evidence must be regenerated.
        control = {p["id"]: p for p in self.evidence["control"]["probes"]}
        opening = self.judgment["probes"]["openings-after-weld"]
        checks = {c["kind"]: c["message"] for c in control["openings-after-weld"]["checks"]}
        self.assertIn(f"connected components {opening['components']}", checks["components"])
        self.assertIn(f"|{opening['seam']['axis']}|<={opening['seam']['band']} band", checks["seam"])
        self.assertIn(f"{opening['seam']['min']}..{opening['seam']['max']}", checks["seam"])
        for sig in opening["loops"]:
            self.assertIn(f"{sig['name']}: {sig.get('count', 1)}x{sig['edges']}-edge OK", checks["loops"])
        self.assertIn(f"waist ratio {opening['waist']['ratio']:.4f}", checks["waist"])
        self.assertIn(f"+/- {opening['waist']['tol']}", checks["waist"])
        th = self.judgment["probes"]["shell-thickness"]["thickness"]
        tchecks = {c["kind"]: c["message"] for c in control["shell-thickness"]["checks"]}
        self.assertIn(f"median thickness {th['median']:.4f} m", tchecks["thickness"])
        self.assertIn(f"+/- {th['tol']}", tchecks["thickness"])
        for rec in self.evidence["mutants"]:
            if rec["mutant"] == "tshirt-half-sleeve":
                self.assertIn("same-edge loops: []", rec["probe_message"])
                self.assertIn("unexplained boundary loops: [16, 16]", rec["probe_message"])
            if rec["mutant"] == "tshirt-wide-collar":
                self.assertIn("0.241x0.129x0.065", rec["probe_message"])
            if rec["mutant"] == "tshirt-no-waist":
                self.assertIn("waist ratio 1.0139", rec["probe_message"])
            if rec["mutant"] == "tshirt-thin-shell":
                self.assertIn("median thickness 0.0010 m", rec["probe_message"])
            if rec["mutant"] == "tshirt-thick-shell":
                self.assertIn("median thickness 0.0080 m", rec["probe_message"])
            if rec["mutant"] == "tshirt-cuff-twist":
                self.assertIn("in-plane twist", rec["probe_message"])
                self.assertIn("expected 90.0 +/- 15.0 deg, ref Y", rec["probe_message"])
            if rec["mutant"] == "tshirt-cuff-inverted":
                self.assertIn("normal (+0.996", rec["probe_message"])
                self.assertIn("differs from expected (-0.996", rec["probe_message"])
            if rec["mutant"] == "tshirt-cuff-tilt":
                self.assertIn("normal (-0.999", rec["probe_message"])
                self.assertIn("differs from expected (-0.996", rec["probe_message"])

    def test_recorded_survey_is_honest_about_inconclusive(self):
        survey = self.survey
        self.assertEqual(survey["schema"], 2)
        self.assertEqual([c["id"] for c in survey["candidates"]], list(gate.survey_for("tshirt-d")))
        self.assertEqual({c["chapter"] for c in survey["candidates"]}, {1, 2})
        verdicts = {c["id"]: c["verdict"] for c in survey["candidates"]}
        self.assertEqual(sorted(k for k, v in verdicts.items() if v == "caught"),
                         ["ch1-fewer-arc-cuts", "ch1-fewer-row-cuts", "ch1-misaligned-edge", "ch1-short-plane",
                          "ch2-bend-150", "ch2-off-center", "ch2-wrong-depth"])
        self.assertEqual(sorted(k for k, v in verdicts.items() if v == "inconclusive"), ["ch2-no-bend-apply"])
        self.assertNotIn("survived", verdicts.values())
        for cand in survey["candidates"]:
            self.assertTrue(cand["reason"], cand["id"])
            self.assertNotIn(cand["id"], gate.mutants_for("tshirt-d"))
        summary = survey["summary"]
        # Honest arithmetic: 7 finished experiments, 7 caught, 0 survived, 1 unfinished (not a detection).
        self.assertEqual(summary, {"total": 8, "valid": 7, "caught": 7, "survived_count": 0,
                                   "inconclusive_count": 1, "survived": [],
                                   "inconclusive": ["ch2-no-bend-apply"], "detection_rate": 1.0, "ok": False})
        self.assertFalse(survey["ok"], "an inconclusive candidate must keep the census from being ok")
        self.assertEqual(summary["caught"] + summary["inconclusive_count"], summary["total"])
        self.assertNotEqual(summary["caught"], summary["total"], "must not claim 8/8 detected")
        # No card claims chapters 1-2: the census found no blind spot there.
        self.assertEqual({c["chapter"] for c in self.judgment["cards"]} & {1, 2}, set())

    def test_goblet_reuses_the_same_probe_layer_by_declaration_only(self):
        records, combined = self.check_gate_evidence(
            "goblet", self.goblet, self.goblet_judgment, self.goblet_evidence,
            gate.mutants_for("goblet"), gate.combined_for("goblet"))
        self.assertEqual(combined, {})
        # Both real blind spots pass the goblet lesson contract and are caught by the generic loop probe alone.
        for mid, rec in records.items():
            self.assertEqual(rec["caught_by"], "probe", mid)
            self.assertFalse(rec["contract_rejected"], mid)
            self.assertTrue(rec["probe_failed"], mid)
            self.assertIn("same-edge loops: [(32,", rec["probe_message"], mid)
        self.assertIn("1.138x1.138x0.000", records["goblet-neck-not-pinched"]["probe_message"])
        self.assertIn("1.006x1.006x0.000", records["goblet-mouth-not-flared"]["probe_message"])
        self.assertEqual((self.goblet_evidence["summary"]["caught_by_contract"],
                          self.goblet_evidence["summary"]["caught_by_probe"],
                          self.goblet_evidence["summary"]["verdicts"]), (0, 2, {"caught": 2, "survived": 0, "inconclusive": 0}))
        # The probe declaration uses only the generic vocabulary: loops + waist, no course-specific code path.
        probe = self.goblet_judgment["probes"]["vessel-openings"]
        self.assertEqual(set(probe), {"after_chapter", "object", "loops", "waist"})
        control = self.goblet_evidence["control"]["probes"][0]
        checks = {c["kind"]: c["message"] for c in control["checks"]}
        self.assertIn("杯口: 1x32-edge OK (1.043x1.043x0.000)", checks["loops"])
        self.assertIn("waist ratio 0.1548", checks["waist"])

    def test_course_page_renders_cards_between_selection_and_chapters(self):
        page = self.page
        for anchor in ('id="method-selection"', 'id="expert-judgment"', 'id="course-chapters"'):
            self.assertIn(anchor, page)
        self.assertLess(page.index('id="method-selection"'), page.index('id="course-chapters"'))
        self.assertLess(page.index('id="course-chapters"'), page.index('id="expert-judgment"'))
        archive = page.index('<details class="judgment-archive" id="expert-judgment-archive">')
        self.assertLess(page.index('id="releases"'), archive)
        self.assertIn('工程验证记录 · 专家判断卡', page[archive:archive + 200])
        for card in self.judgment["cards"]:
            self.assertIn(f'id="judgment-{card["id"]}"', page)
            self.assertIn(f'第 {card["chapter"]} 章 · {card["chapter_title"]}', page)
            self.assertIn(f'探头 <code>{card["probe"]}</code>', page)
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
        self.assertIn("连通分量须为 1", page)
        self.assertIn("领口 48 边环 × 1", page)
        self.assertIn("右袖口 24 边环 × 1", page)
        self.assertIn("左袖口 24 边环 × 1", page)
        self.assertIn("有向法线", page)
        self.assertIn("面内主轴相对 Y 轴 90.0° ± 15.0°", page)
        self.assertIn("scripts/judgment_gate.py", page)
        self.assertIn("scripts/loop_probe.py", page)
        # Goblet renders the same block from its own declaration.
        gpage = self.goblet_page
        self.assertIn('id="expert-judgment"', gpage)
        self.assertIn('<details class="judgment-archive" id="expert-judgment-archive">', gpage)
        self.assertLess(gpage.index('id="course-chapters"'), gpage.index('id="expert-judgment"'))
        card = self.goblet_judgment["cards"][0]
        self.assertIn(f'id="judgment-{card["id"]}"', gpage)
        self.assertIn(f'第 {card["chapter"]} 章 · {card["chapter_title"]}', gpage)
        self.assertIn("杯口 32 边环 × 1", gpage)
        self.assertIn("探头 <code>vessel-openings</code>", gpage)
        self.assertIn(site_build.escape(self.goblet_judgment["lead"]), gpage)
        # A course without judgment.json renders no block.
        other = self.pages["courses/tshirt-b/index.html"].decode("utf-8")
        self.assertNotIn('id="expert-judgment"', other)

    def test_shared_probe_definition_is_deduplicated_on_page(self):
        page = self.page
        shared_links = page.count('href="#judgment-probe-openings-after-weld"')
        self.assertEqual(shared_links, 3)
        self.assertEqual(page.count('id="judgment-probe-openings-after-weld"'), 1)
        self.assertEqual(page.count("连通分量须为 1"), 1)
        for card in self.judgment["cards"]:
            if card["probe"] == "openings-after-weld":
                card_html = page[page.index(f'id="judgment-{card["id"]}"'):]
                self.assertIn('href="#judgment-probe-openings-after-weld"', card_html)
        # A probe used by a single card keeps its full definition inline.
        self.assertNotIn('id="judgment-probe-shell-thickness"', page)
        self.assertIn("第 6 章结束后测量", page)
        # Goblet's single card also keeps its probe inline (no shared section).
        self.assertNotIn("judgment-probes", self.goblet_page)

    def test_describe_probe_uses_only_declared_thresholds(self):
        for judgment in (self.judgment, self.goblet_judgment):
            for pid, probe in judgment["probes"].items():
                text = site_build.describe_probe(probe)
                self.assertIn(f'第 {probe["after_chapter"]} 章结束后测量', text, pid)
                if "loops" in probe:
                    for sig in probe["loops"]:
                        self.assertIn(f'{sig["name"]} {sig["edges"]} 边环', text)
                        if "normal" in sig:
                            self.assertIn(f'有向法线 (', text)
                            self.assertIn(f'± {sig["normal"]["tol"]}', text)
                        if "twist" in sig:
                            self.assertIn(f'面内主轴相对 {sig["twist"]["ref"]} 轴 {sig["twist"]["deg"]}° '
                                          f'± {sig["twist"]["tol"]}°', text)
                if "thickness" in probe:
                    self.assertIn(f'中位数 = {probe["thickness"]["median"]}', text)

    def test_judgment_source_is_part_of_the_site_receipt(self):
        manifest = json.loads(self.pages["site-manifest.json"].decode("utf-8"))
        self.assertIn("courses/tshirt-d/judgment.json", manifest["inputs"])
        self.assertIn("courses/goblet/judgment.json", manifest["inputs"])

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