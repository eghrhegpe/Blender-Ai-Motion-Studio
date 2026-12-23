# -*- coding: utf-8 -*-
"""Unit tests for tools/r_screen.py (R-series screening & acceptance validator).

Pure standard library; no Blender, no network.

Design rule for this file: assert *invariants*, never freeze the current
decisions.  If a route later changes verdict (enter -> deferred -> reject ...)
and the screening document is updated consistently, every test here must still
pass.  Only broken documents (missing route, verdict/status mismatch, missing
evidence, decision bucket out of sync, bad sha, ...) may fail.
"""
import copy
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("r_screen", ROOT / "tools" / "r_screen.py")
r_screen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(r_screen)

SCREENING = ROOT / "workbench" / "r-experiments" / "screening.json"
TEMPLATE = ROOT / "workbench" / "r-experiments" / "acceptance_template.json"
ROADMAP = ROOT / "docs" / "ROADMAP-R-EXPERIMENTS.md"


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class ScreeningInvariantTest(unittest.TestCase):
    def test_repo_screening_is_valid(self):
        self.assertEqual(r_screen.validate_screening(_load(SCREENING)), [])

    def test_every_screened_route_has_one_consistent_decision(self):
        doc = _load(SCREENING)
        dec = doc["decisions"]
        placed = []
        for bucket in r_screen.DECISION_KEYS:
            for rid in dec.get(bucket, []):
                placed.append(rid)
                self.assertIn(rid, doc["routes"], f"{rid} in decisions.{bucket} but not in routes")
                self.assertEqual(doc["routes"][rid]["verdict"], bucket)
        self.assertEqual(len(placed), len(set(placed)), "a route is listed in two decision buckets")
        for rid in doc["routes"]:
            self.assertIn(rid, placed, f"route {rid} has verdict {doc['routes'][rid]['verdict']} but no decision bucket")

    def test_every_route_carries_decision_and_evidence_fields(self):
        doc = _load(SCREENING)
        for rid, route in doc["routes"].items():
            with self.subTest(route=rid):
                for key in ("name", "verdict", "status", "priority", "existence", "license",
                            "local_requirements", "local_evidence", "offline_install",
                            "headless_automatable", "reasons", "unknowns"):
                    self.assertIn(key, route, f"{rid} missing {key}")
                self.assertIsInstance(route["local_evidence"], dict)
                self.assertTrue(route["local_evidence"], f"{rid} has empty local_evidence")
                self.assertTrue(route["reasons"], f"{rid} has empty reasons")
                self.assertIsInstance(route["unknowns"], list)

    def test_verdict_and_status_agree(self):
        doc = _load(SCREENING)
        for rid, route in doc["routes"].items():
            with self.subTest(route=rid):
                self.assertIn(route["verdict"], r_screen.VERDICTS)
                self.assertIn(route["status"], r_screen.STATUS_VERDICTS)
                self.assertIn(route["verdict"], r_screen.STATUS_VERDICTS[route["status"]])

    def test_route_family_covers_the_roadmap_axes(self):
        """R0 is the in-house baseline (not screened); R1-R5 must all be represented."""
        doc = _load(SCREENING)
        routes = set(doc["routes"])
        self.assertEqual(routes, set(r_screen.ROUTES))
        for rid in ("R1", "R2a", "R2b", "R3", "R4", "R4a", "R5"):
            self.assertIn(rid, routes)

    def test_roadmap_document_covers_r0_to_r5_and_dual_track(self):
        text = ROADMAP.read_text(encoding="utf-8")
        for token in ("R0", "R1", "R2a", "R2b", "R3", "R4", "R4a", "R5"):
            self.assertIn(token, text, f"roadmap does not mention {token}")
        for phrase in ("双轨验收", "技术验收", "创作验收", "核心验收任务"):
            self.assertIn(phrase, text, f"roadmap missing section phrase {phrase}")

    def test_changing_a_verdict_consistently_keeps_screening_valid(self):
        """A later round may re-decide any route; only consistency is enforced."""
        doc = copy.deepcopy(_load(SCREENING))
        for rid in r_screen.ROUTES:
            route = doc["routes"][rid]
            old_bucket = route["verdict"]
            new_bucket = next(b for b in r_screen.DECISION_KEYS if b != old_bucket)
            new_status = r_screen.VERDICT_STATUSES[new_bucket][0]
            route["verdict"] = new_bucket
            route["status"] = new_status
            if rid in doc["decisions"].get(old_bucket, []):
                doc["decisions"][old_bucket].remove(rid)
            doc["decisions"].setdefault(new_bucket, []).append(rid)
            self.assertEqual(r_screen.validate_screening(doc), [], f"re-deciding {rid} -> {new_bucket} broke validation")

    def test_rejects_bad_schema(self):
        doc = _load(SCREENING)
        doc["schema"] = "r-screening/v0"
        self.assertTrue(any("schema" in e for e in r_screen.validate_screening(doc)))

    def test_rejects_missing_route(self):
        doc = copy.deepcopy(_load(SCREENING))
        victim = next(iter(doc["routes"]))
        del doc["routes"][victim]
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any(victim in e for e in errs), errs)

    def test_rejects_missing_evidence(self):
        doc = copy.deepcopy(_load(SCREENING))
        rid = next(iter(doc["routes"]))
        doc["routes"][rid]["local_evidence"] = {}
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any(rid in e and "local_evidence" in e for e in errs), errs)

    def test_rejects_bad_commit_sha(self):
        doc = copy.deepcopy(_load(SCREENING))
        target = None
        for rid, route in doc["routes"].items():
            if "commit_checked" in route["existence"]:
                target = rid
                route["existence"]["commit_checked"] = "not-a-sha"
                break
        self.assertIsNotNone(target, "expected at least one repo route with commit_checked")
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any("commit_checked" in e for e in errs), errs)

    def test_rejects_verdict_status_mismatch(self):
        doc = copy.deepcopy(_load(SCREENING))
        rid = next(iter(doc["routes"]))
        r = doc["routes"][rid]
        r["status"] = next(s for s in r_screen.STATUS_VERDICTS if r["verdict"] not in r_screen.STATUS_VERDICTS[s])
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any(rid in e and "inconsistent" in e for e in errs), errs)

    def test_rejects_decision_bucket_out_of_sync(self):
        doc = copy.deepcopy(_load(SCREENING))
        rid = next(iter(doc["routes"]))
        wrong = next(b for b in r_screen.DECISION_KEYS if b != doc["routes"][rid]["verdict"])
        doc["decisions"].setdefault(wrong, []).append(rid)
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any(rid in e and "verdict" in e for e in errs), errs)

    def test_rejects_route_in_two_buckets(self):
        doc = copy.deepcopy(_load(SCREENING))
        rid = next(iter(doc["routes"]))
        bucket = doc["routes"][rid]["verdict"]
        doc["decisions"][bucket].append(rid)
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any("more than one" in e for e in errs), errs)

    def test_rejects_empty_reasons(self):
        doc = copy.deepcopy(_load(SCREENING))
        rid = next(iter(doc["routes"]))
        doc["routes"][rid]["reasons"] = []
        self.assertTrue(any("reasons" in e for e in r_screen.validate_screening(doc)))


class AcceptanceValidationTest(unittest.TestCase):
    def _minimal_acceptance(self):
        doc = copy.deepcopy(_load(TEMPLATE))
        doc["route"], doc["route_name"] = "R0", "unit-test baseline"
        doc["tool"] = {"api_cost_usd": 0.0, "man_interventions": 0}
        doc["outputs"] = {"editable_mesh": True}
        doc["topology"]["base"].update({"verts": 648, "faces": 603, "quads": 592, "ngons": 3, "quad_ratio": 0.9818})
        doc["topology"]["evaluated"]["self_intersection_pairs"] = 0
        return doc

    def test_repo_template_is_valid(self):
        self.assertEqual(r_screen.validate_acceptance(_load(TEMPLATE)), [])

    def test_template_has_required_fields(self):
        doc = _load(TEMPLATE)
        for k in r_screen.ACCEPTANCE_TOP_KEYS:
            self.assertIn(k, doc)
        for k in ("human_sock", "sock_boot", "boot_self_intersection"):
            self.assertIn(k, doc["three_layer_penetration"])

    def test_acceptance_validates_without_screening(self):
        """Acceptance is self-contained: built from template + numbers only."""
        self.assertEqual(r_screen.validate_acceptance(self._minimal_acceptance()), [])

    def test_screening_validates_without_acceptance(self):
        self.assertEqual(r_screen.validate_screening(_load(SCREENING)), [])

    def test_validation_is_repeatable_and_pure(self):
        s = _load(SCREENING)
        a = self._minimal_acceptance()
        before = json.dumps([s, a], sort_keys=True)
        e1 = r_screen.validate_screening(s) + r_screen.validate_acceptance(a)
        e2 = r_screen.validate_screening(s) + r_screen.validate_acceptance(a)
        self.assertEqual(e1, e2)
        self.assertEqual(json.dumps([s, a], sort_keys=True), before, "validators mutated their input")

    def test_rejects_missing_top_key(self):
        doc = self._minimal_acceptance()
        del doc["three_layer_penetration"]
        errs = r_screen.validate_acceptance(doc)
        self.assertTrue(any("three_layer_penetration" in e for e in errs))

    def test_rejects_wrong_schema(self):
        doc = self._minimal_acceptance()
        doc["schema"] = "x"
        self.assertTrue(r_screen.validate_acceptance(doc))

    def test_rejects_inconsistent_quad_ratio(self):
        doc = self._minimal_acceptance()
        doc["topology"]["base"]["quad_ratio"] = 0.95
        errs = r_screen.validate_acceptance(doc)
        self.assertTrue(any("quad_ratio" in e for e in errs), errs)

    def test_rejects_bad_penetration_shape(self):
        doc = self._minimal_acceptance()
        doc["three_layer_penetration"]["sock_boot"] = {"frame": 1}
        errs = r_screen.validate_acceptance(doc)
        self.assertTrue(any("sock_boot" in e for e in errs), errs)

    def test_rejects_non_numeric_timing(self):
        doc = self._minimal_acceptance()
        doc["timing_s"]["note"] = "oops"
        self.assertTrue(r_screen.validate_acceptance(doc))

    def test_validate_measured_outputs_when_present(self):
        # build/ is ignored; only validate when this checkout has generated files.
        found = []
        for sub in ("round3", "round4"):
            out_dir = ROOT / "build" / sub
            if out_dir.is_dir():
                found += sorted(out_dir.glob("*.json"))
        if not found:
            self.skipTest("no build/round3 or build/round4 outputs in this checkout")
        checked = 0
        for path in found:
            doc = _load(path)
            if doc.get("schema") != r_screen.SCHEMA_ACCEPTANCE:
                continue  # e.g. r5-transfer/v1 is a companion document, not an acceptance record
            self.assertEqual(r_screen.validate_acceptance(doc), [], path)
            checked += 1
        self.assertGreater(checked, 0)


class MachineCompareTest(unittest.TestCase):
    def test_compare_ok(self):
        doc = _load(SCREENING)
        machine = {
            "blender_version": "5.2.5", "node_version": "v22.24.0", "node_major": 22,
            "gpu": "none", "mpfb_zip_sha256": doc["routes"]["R4"]["existence"].get("archive_sha256"),
        }
        self.assertEqual(r_screen.compare_machine(doc, machine), [])

    def test_compare_flags_gpu(self):
        doc = _load(SCREENING)
        machine = {"blender_version": "5.2.5", "node_version": "v22.24.0", "node_major": 22,
                   "gpu": "present", "mpfb_zip_sha256": None}
        errs = r_screen.compare_machine(doc, machine)
        self.assertTrue(any("GPU" in e for e in errs), errs)

    def test_compare_flags_wrong_blender_or_node(self):
        doc = _load(SCREENING)
        machine = {"blender_version": "4.2.0", "node_version": "v20.1.0", "node_major": 20,
                   "gpu": "none", "mpfb_zip_sha256": None}
        errs = r_screen.compare_machine(doc, machine)
        self.assertTrue(any("Blender" in e for e in errs))
        self.assertTrue(any("Node" in e for e in errs))

    def test_compare_flags_sha_mismatch(self):
        doc = _load(SCREENING)
        machine = {"blender_version": "5.2.5", "node_version": "v22.24.0", "node_major": 22,
                   "gpu": "none", "mpfb_zip_sha256": "0" * 64}
        errs = r_screen.compare_machine(doc, machine)
        self.assertTrue(any("sha256" in e for e in errs), errs)


class CliTest(unittest.TestCase):
    def test_cli_pass_on_repo_files(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = r_screen.main(["--screening", str(SCREENING), "--acceptance", str(TEMPLATE)])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertIn("RESULT: PASS", buf.getvalue())

    def test_cli_fail_on_bad_acceptance(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.json"
            bad.write_text(json.dumps({"schema": "nope"}), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = r_screen.main(["--screening", str(SCREENING), "--acceptance", str(bad)])
        self.assertEqual(rc, 1)
        self.assertIn("RESULT: FAIL", buf.getvalue())

    def test_cli_json_mode_is_parseable(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = r_screen.main(["--screening", str(SCREENING), "--acceptance", str(TEMPLATE), "--json"])
        payload = json.loads(buf.getvalue())
        self.assertEqual(rc, 0)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["error_count"], 0)


if __name__ == "__main__":
    unittest.main()