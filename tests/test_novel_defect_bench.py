# test-suite: unit order=44
"""Novel structural-defect bench: static checks on definitions and recorded baseline.

The real Blender run is a snapshot in docs/novel-defects.json; these tests are
Blender-free and keep the snapshot consistent with the generator:
* every declared defect applies cleanly as a lesson-command edit;
* recorded snapshot covers exactly the declared defects, with counts that add up;
* recorded snapshot and NOVEL-DEFECT-BENCH.md agree with the renderer.
"""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import novel_defect_bench as bench  # noqa: E402


class NovelDefectDefinitionsTest(unittest.TestCase):
    def test_defects_are_unique_and_cover_all_courses(self):
        ids = [d["id"] for d in bench.DEFECTS]
        self.assertEqual(len(ids), len(set(ids)), "duplicate defect id")
        courses = {d["course"] for d in bench.DEFECTS}
        self.assertTrue(courses <= set(bench.COURSES))
        self.assertEqual(courses, {"goblet", "lamp", "tshirt-d", "chair"})
        for d in bench.DEFECTS:
            self.assertTrue(d["family"].strip(), d["id"])
            self.assertGreaterEqual(len(d["edits"]), 1, d["id"])
            self.assertIn(d["course"], bench.COURSES, d["id"])

    def test_every_edit_applies_and_is_scoped_to_target_step(self):
        for defect in bench.DEFECTS:
            before = json.loads(bench.COURSES[defect["course"]].read_text(encoding="utf-8"))
            snapshot = copy.deepcopy(before)
            after = bench.apply_edits(before, defect["edits"])
            self.assertEqual(before, snapshot, f"{defect['id']}: apply_edits mutated its input")
            self.assertNotEqual(after, before, f"{defect['id']}: no-op mutation")
            # Only chapter 'steps' cmd strings may differ.
            changed = []
            for ci, (ca, cb) in enumerate(zip(before["chapters"], after["chapters"]), start=1):
                for key in set(ca) | set(cb):
                    if key != "steps" and ca.get(key) != cb.get(key):
                        raise AssertionError(f"{defect['id']}: chapter {ci} field {key} changed")
                for si, (sa, sb) in enumerate(zip(ca["steps"], cb["steps"])):
                    if sa != sb:
                        for key in set(sa) | set(sb):
                            if key != "cmd" and sa.get(key) != sb.get(key):
                                raise AssertionError(f"{defect['id']}: step {ci}.{si} field {key} changed")
                        changed.append((ci, si))
            self.assertEqual(len(changed), len(defect["edits"]), defect["id"])

    def test_missing_or_ambiguous_edit_is_rejected(self):
        lesson = json.loads(bench.COURSES["chair"].read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            bench.apply_edits(lesson, [(1, "NOT A REAL STEP", "X")])
        # Duplicate the same command into two steps, then require it be rejected as ambiguous.
        step = lesson["chapters"][0]["steps"][0]
        lesson["chapters"][0]["steps"].append(copy.deepcopy(step))
        with self.assertRaises(ValueError):
            bench.apply_edits(lesson, [(1, step["cmd"], "X")])


class RecordedNovelDefectBaselineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((ROOT / bench.REPORT_JSON).read_text(encoding="utf-8"))

    def test_snapshot_covers_all_declared_defects(self):
        recorded = [d["id"] for d in self.report["defects"]]
        self.assertEqual(recorded, [d["id"] for d in bench.DEFECTS])
        self.assertEqual(self.report["schema"], 1)
        self.assertEqual(self.report["generated_by"], "scripts/novel_defect_bench.py")
        self.assertEqual(self.report["layers"], list(bench.LAYER_ORDER))

    def test_summary_totals_match_details(self):
        defects = self.report["defects"]
        summary = self.report["summary"]
        valid = [d for d in defects if d["valid"]]
        self.assertEqual(summary["total"], len(defects))
        self.assertEqual(summary["valid"], len(valid))
        self.assertEqual(summary["invalid"], len(defects) - len(valid))
        for d in defects:
            self.assertEqual(d["caught_by"], [n for n in bench.LAYER_ORDER
                                              if d["layers"].get(n, {}).get("caught")], d["id"])
            self.assertEqual(d["survived"], bool(d["valid"] and not d["caught_by"]), d["id"])
            self.assertEqual(d["export_ok"], d["valid"], d["id"])
            if d["valid"]:
                self.assertIn("contract", d["layers"], d["id"])
        self.assertEqual(summary["caught"], sum(1 for d in valid if d["caught_by"]))
        self.assertEqual(summary["survived"],
                         [d["id"] for d in valid if d["survived"]])
        for layer in bench.LAYER_ORDER:
            row = summary["by_layer"][layer]
            ran = [d for d in valid if d["layers"].get(layer, {}).get("ran")]
            hit = [d["id"] for d in ran if d["layers"][layer]["caught"]]
            self.assertEqual(row["ran"], len(ran), layer)
            self.assertEqual(row["caught"], len(hit), layer)
            self.assertEqual(row["ids"], hit, layer)
        fam_total = sum(f["total"] for f in summary["families"].values())
        fam_caught = sum(f["caught"] for f in summary["families"].values())
        self.assertEqual(fam_total, len(valid))
        self.assertEqual(fam_caught, summary["caught"])

    def test_control_group_is_accepted_everywhere(self):
        controls = self.report["controls"]
        self.assertEqual(set(controls), {d["course"] for d in bench.DEFECTS})
        self.assertTrue(all(c["accepted"] for c in controls.values()), controls)
        self.assertTrue(all(self.report["summary"]["control_accepted"].values()))

    def test_markdown_snapshot_matches_renderer(self):
        recorded_md = (ROOT / bench.REPORT_MD).read_text(encoding="utf-8")
        self.assertEqual(recorded_md, bench.render_markdown(self.report))


if __name__ == "__main__":
    unittest.main()