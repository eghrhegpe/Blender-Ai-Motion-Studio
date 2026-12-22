"""Gate for the expert-layer judgment cards (courses/tshirt-d/judgment.json).

Answers the critique "专业知识没有转化为学习能力": the expert layer (judge first ->
watch the signal -> act -> diagnose failures) is a structured sidecar beside the
lesson, not prose. Second round: shared probes (``probes`` table referenced by
cards), negative-fixture census for chapters that still have no card, and a
card only where a real blind spot was found. Contract:

1. shape is validated fail-closed by ``course_library.load_judgment`` (cards,
   shared probes, cross-references, no unreferenced probe);
2. every card anchors to a real chapter and its exact title; every declared
   failure mutant is registered in ``scripts/judgment_gate.py`` and its mutation
   hits the intended chapter/steps without touching the base lesson; survey
   candidates are registered separately and never overlap card mutants;
3. the recorded real-Blender gate run (``courses/tshirt-d/evidence/judgment_gate.json``)
   agrees with the card source: control accepted with every referenced probe
   passing, every declared mutant caught by contract or probe, verdicts and
   thresholds consistent — editing a card or probe without re-running the gate
   fails this suite;
4. the recorded survey (``courses/tshirt-d/evidence/negative_survey.json``) has
   no survivor: chapters 1-2 candidates are all caught by the existing contract
   or fail to export, which is why they carry no card;
5. the static site renders the block between method selection and chapters and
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


def lesson_data():
    return json.loads(LESSON.read_text(encoding="utf-8"))


def find_probe(judgment, card_id):
    card = next(c for c in judgment["cards"] if c["id"] == card_id)
    return judgment["probes"][card["probe"]]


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
        self.assertEqual([c["id"] for c in loaded["cards"]],
                         ["collar-hem-waist", "shoulder-sleeve", "mirror-weld", "shell-thickness"])
        self.assertEqual([c["chapter"] for c in loaded["cards"]], [3, 4, 5, 6])
        self.assertEqual(sorted(loaded["probes"]), ["openings-after-weld", "shell-thickness"])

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
        self.assert_bad(lambda d: p(d)["waist"].update(across="Z", along="Z"))
        self.assert_bad(lambda d: p(d)["waist"].update(band=[0.35, 0.15]))
        self.assert_bad(lambda d: p(d)["waist"].pop("hem_below"))
        self.assert_bad(lambda d: p(d)["waist"].update(ratio=0))
        s = lambda d: d["probes"]["shell-thickness"]["thickness"]
        self.assert_bad(lambda d: s(d).update(reference_after_chapter=6))   # not before after_chapter
        self.assert_bad(lambda d: s(d).update(median=0))
        self.assert_bad(lambda d: s(d).update(tol=0))
        self.assert_bad(lambda d: s(d).pop("tol"))

    def test_coverage_counts_chapters_with_cards(self):
        data = lesson_data()
        judgment = library.load_judgment(COURSES, "tshirt-d")
        coverage = library.judgment_coverage(data, judgment)
        self.assertEqual(coverage, {"chapters": 6, "cards": 4, "covered": 4,
                                    "coverage": round(4 / 6, 4), "mutants": 12})
        self.assertEqual(library.judgment_coverage(data, None)["coverage"], 0.0)


class WiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lesson = lesson_data()
        cls.judgment = library.load_judgment(COURSES, "tshirt-d")
        cls.registry = gate.mutants_for("tshirt-d")
        cls.survey = gate.survey_for("tshirt-d")

    def test_cards_anchor_to_real_chapters_and_titles(self):
        titles = [c["title"] for c in self.lesson["chapters"]]
        for card in self.judgment["cards"]:
            self.assertLessEqual(card["chapter"], len(titles), card["id"])
            self.assertEqual(card["chapter_title"], titles[card["chapter"] - 1], card["id"])
            self.assertIn(card["probe"], self.judgment["probes"])

    def test_probes_reference_real_earlier_chapters(self):
        total = sum(len(c.get("steps", [])) for c in self.lesson["chapters"])
        for pid, probe in self.judgment["probes"].items():
            self.assertLessEqual(probe["after_chapter"], len(self.lesson["chapters"]), pid)
            self.assertLessEqual(loop_probe.snapshot_index_after_chapter(self.lesson, probe["after_chapter"]), total)
            if "thickness" in probe:
                self.assertLess(probe["thickness"]["reference_after_chapter"], probe["after_chapter"], pid)
        # Opening signatures are measured after the mirror+weld chapter, not before it.
        self.assertEqual(self.judgment["probes"]["openings-after-weld"]["after_chapter"], 5)
        self.assertEqual(self.judgment["probes"]["shell-thickness"]["after_chapter"], 6)
        # Probe chapter never precedes the chapter of a card that relies on it.
        for card in self.judgment["cards"]:
            self.assertGreaterEqual(self.judgment["probes"][card["probe"]]["after_chapter"], card["chapter"], card["id"])

    def test_failures_and_registry_biject(self):
        declared = [f["mutant"] for c in self.judgment["cards"] for f in c["failures"]]
        self.assertEqual(len(declared), len(set(declared)))
        self.assertEqual(set(declared), set(self.registry))
        self.assertEqual(len(declared), 12)
        survey_ids = set(self.survey)
        self.assertTrue(survey_ids.isdisjoint(self.registry), "card mutants and survey candidates must not overlap")
        self.assertEqual({c["chapter"] for c in self.judgment["cards"]}, {3, 4, 5, 6})
        self.assertEqual({m["chapter"] for m in self.survey.values()}, {1, 2})

    def test_each_mutation_touches_only_its_chapter(self):
        base = self.lesson
        before = copy.deepcopy(base)
        expected_chapter = {
            "tshirt-wide-collar": 3, "tshirt-flat-collar": 3, "tshirt-narrow-hem": 3,
            "tshirt-no-waist": 3, "tshirt-no-shoulder-lift": 3,
            "tshirt-cuff-closed": 4, "tshirt-half-sleeve": 4, "tshirt-no-sleeve-taper": 4,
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
            if mid not in ("tshirt-half-sleeve",):
                # every other mutant only drops or rewrites existing steps; nothing invented
                self.assertLessEqual(len(lesson["chapters"][-1]["steps"]),
                                     len(base["chapters"][-1]["steps"]) + 0)
        self.assertEqual(before, base)  # base lesson never mutated in place

    def test_specific_mutations_hit_intended_steps(self):
        base = self.lesson
        m = self.registry

        lesson = copy.deepcopy(base); m["tshirt-cuff-closed"]["mutate"](lesson)
        self.assertNotIn("DEL", [s["cmd"] for s in lesson["chapters"][3]["steps"]])
        self.assertEqual([s["cmd"] for s in lesson["chapters"][3]["steps"]],
                         [s["cmd"] for s in base["chapters"][3]["steps"] if s["cmd"] != "DEL"])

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

    def test_snapshot_index_after_chapter(self):
        self.assertEqual(loop_probe.snapshot_index_after_chapter(self.lesson, 1), 9)
        self.assertEqual(loop_probe.snapshot_index_after_chapter(self.lesson, 4), 44)
        self.assertEqual(loop_probe.snapshot_index_after_chapter(self.lesson, 5), 48)
        self.assertEqual(loop_probe.snapshot_index_after_chapter(self.lesson, 6), 49)


class SummaryTests(unittest.TestCase):
    def lesson_judgment(self):
        lesson = {"chapters": [{}, {}, {}]}
        judgment = {"cards": [{"chapter": 1, "failures": [{"mutant": "m1"}, {"mutant": "m2"}]}]}
        return lesson, judgment

    def record(self, mid, caught_by, probe_failed=None, contract_rejected=None):
        return {"mutant": mid, "caught_by": caught_by, "export_failed": caught_by == "export",
                "probe_failed": caught_by == "probe" if probe_failed is None else probe_failed,
                "contract_rejected": caught_by == "contract" if contract_rejected is None else contract_rejected}

    def test_summary_reports_rates_and_accepts_all_caught(self):
        lesson, judgment = self.lesson_judgment()
        control = {"accepted": True, "probes": [{"ok": True}]}
        records = [self.record("m1", "contract"), self.record("m2", "probe")]
        summary = gate.summarize(lesson, judgment, control, records, ["m1", "m2"])
        self.assertEqual(summary["chapter_coverage"], round(1 / 3, 4))
        self.assertEqual((summary["caught_by_contract"], summary["caught_by_probe"]), (1, 1))
        self.assertEqual((summary["probe_failed_total"], summary["contract_rejected_total"]), (1, 1))
        self.assertEqual((summary["detection_rate"], summary["survived"]), (1.0, []))
        self.assertTrue(summary["ok"])

    def test_contract_catch_also_counted_in_probe_failed_total(self):
        lesson, judgment = self.lesson_judgment()
        control = {"accepted": True, "probes": [{"ok": True}]}
        records = [self.record("m1", "contract", probe_failed=True, contract_rejected=True),
                   self.record("m2", "probe")]
        summary = gate.summarize(lesson, judgment, control, records, ["m1", "m2"])
        self.assertEqual((summary["caught_by_contract"], summary["probe_failed_total"]), (1, 2))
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

    def test_survey_summary_requires_no_survivor(self):
        records = [{"id": "a", "verdict": "caught"}, {"id": "b", "verdict": "export_failed"}]
        summary = gate.summarize_survey(records)
        self.assertEqual(summary, {"total": 2, "caught": 1, "export_failed": 1, "survived": [], "ok": True})
        bad = gate.summarize_survey(records + [{"id": "c", "verdict": "survived"}])
        self.assertEqual((bad["survived"], bad["ok"]), (["c"], False))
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
        cls.pages = site_build.build(root=ROOT, use_releases=False)
        cls.page = cls.pages["courses/tshirt-d/index.html"].decode("utf-8")

    def test_recorded_gate_run_matches_card_source(self):
        evidence = self.evidence
        self.assertEqual(evidence["schema"], 2)
        self.assertTrue(evidence["ok"], "re-run scripts/judgment_gate.py --course tshirt-d")
        self.assertEqual(evidence["cards"], [{"id": c["id"], "chapter": c["chapter"],
                                              "chapter_title": c["chapter_title"], "probe": c["probe"]}
                                             for c in self.judgment["cards"]])
        self.assertEqual(sorted(evidence["probes"]), sorted(self.judgment["probes"]))
        self.assertTrue(evidence["control"]["accepted"])
        self.assertEqual([p["id"] for p in evidence["control"]["probes"]], ["openings-after-weld", "shell-thickness"])
        for probe in evidence["control"]["probes"]:
            self.assertTrue(probe["ok"], probe["message"])
            kinds = {c["kind"] for c in probe["checks"]}
            want = set(self.judgment["probes"][probe["id"]]) - {"after_chapter", "object"}
            self.assertEqual(kinds, want, probe["id"])

        records = {r["mutant"]: r for r in evidence["mutants"]}
        declared = [f["mutant"] for c in self.judgment["cards"] for f in c["failures"]]
        self.assertEqual(list(records), declared)
        for card in self.judgment["cards"]:
            for failure in card["failures"]:
                rec = records[failure["mutant"]]
                self.assertEqual(rec["card"], card["id"])
                self.assertEqual(rec["probe"], card["probe"])
                self.assertFalse(rec["export_failed"], failure["mutant"])
                self.assertIn(rec["caught_by"], ("contract", "probe"), failure["mutant"])
                if rec["contract_rejected"]:
                    self.assertEqual(rec["caught_by"], "contract")
                    self.assertTrue(rec["reason"].startswith("ValueError:"), rec["reason"])
                if rec["probe_failed"]:
                    self.assertTrue(rec["probe_message"], failure["mutant"])
                self.assertTrue(rec["contract_rejected"] or rec["probe_failed"], failure["mutant"])

        # Exact layer split recorded by the real run: contract also sees weld/closed-cuff; probe-only catches the rest.
        self.assertEqual(sorted(m for m, r in records.items() if r["caught_by"] == "contract"),
                         ["tshirt-cuff-closed", "tshirt-mirror-missing", "tshirt-mirror-unwelded"])
        self.assertEqual(sorted(m for m, r in records.items() if r["caught_by"] == "probe"),
                         ["tshirt-flat-collar", "tshirt-half-sleeve", "tshirt-narrow-hem", "tshirt-no-shoulder-lift",
                          "tshirt-no-sleeve-taper", "tshirt-no-waist", "tshirt-thick-shell", "tshirt-thin-shell",
                          "tshirt-wide-collar"])
        # Every card failure row is caught by the shared opening probe or the shell-thickness probe.
        self.assertEqual(sorted(m for m, r in records.items() if r["probe_failed"]),
                         sorted(declared))

        summary = evidence["summary"]
        coverage = library.judgment_coverage(self.lesson, self.judgment)
        self.assertEqual(summary["chapter_coverage"], coverage["coverage"])
        self.assertEqual((summary["declared_mutants"], summary["caught"], summary["detection_rate"]),
                         (len(declared), len(declared), 1.0))
        self.assertEqual((summary["caught_by_contract"], summary["caught_by_probe"],
                          summary["probe_failed_total"]), (3, 9, 12))
        self.assertEqual((summary["survived"], summary["export_failed"]), ([], []))
        self.assertEqual((summary["undeclared_mutants"], summary["missing_mutants"]), ([], []))
        self.assertTrue(summary["ok"])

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
        # Observed opening spans sit inside each signature tolerance.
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

    def test_recorded_survey_has_no_survivor(self):
        survey = self.survey
        self.assertEqual(survey["schema"], 1)
        self.assertTrue(survey["ok"], "re-run scripts/judgment_gate.py --course tshirt-d --survey")
        self.assertEqual([c["id"] for c in survey["candidates"]], list(gate.survey_for("tshirt-d")))
        self.assertEqual({c["chapter"] for c in survey["candidates"]}, {1, 2})
        for cand in survey["candidates"]:
            # "caught" = contract/step assertion rejects it; "export_failed" = the pipeline cannot even
            # build the next steps on it. Neither is a blind spot; only "survived" would be.
            self.assertIn(cand["verdict"], ("caught", "export_failed"), cand["id"])
            self.assertTrue(cand["reason"], cand["id"])
            self.assertNotIn(cand["id"], gate.mutants_for("tshirt-d"))
        self.assertEqual([c["id"] for c in survey["candidates"] if c["verdict"] == "export_failed"],
                         ["ch2-no-bend-apply"])
        summary = survey["summary"]
        self.assertEqual((summary["total"], summary["caught"], summary["export_failed"],
                          summary["survived"], summary["ok"]), (8, 7, 1, [], True))
        # No card claims chapters 1-2: the census found no blind spot there.
        self.assertEqual({c["chapter"] for c in self.judgment["cards"]} & {1, 2}, set())

    def test_course_page_renders_cards_between_selection_and_chapters(self):
        page = self.page
        for anchor in ('id="method-selection"', 'id="expert-judgment"', '<h2>章节'):
            self.assertIn(anchor, page)
        self.assertLess(page.index('id="method-selection"'), page.index('id="expert-judgment"'))
        self.assertLess(page.index('id="expert-judgment"'), page.index('<h2>章节'))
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
        self.assertIn("袖口 24 边环 × 2", page)
        self.assertIn("scripts/judgment_gate.py", page)
        self.assertIn("scripts/loop_probe.py", page)
        # A course without judgment.json renders no block.
        other = self.pages["courses/tshirt-b/index.html"].decode("utf-8")
        self.assertNotIn('id="expert-judgment"', other)

    def test_describe_probe_uses_only_declared_thresholds(self):
        for pid, probe in self.judgment["probes"].items():
            text = site_build.describe_probe(probe)
            self.assertIn(f'第 {probe["after_chapter"]} 章结束后测量', text, pid)
            if "loops" in probe:
                for sig in probe["loops"]:
                    self.assertIn(f'{sig["name"]} {sig["edges"]} 边环', text)
            if "thickness" in probe:
                self.assertIn(f'中位数 = {probe["thickness"]["median"]}', text)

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