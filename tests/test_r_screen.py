# -*- coding: utf-8 -*-
"""Unit tests for tools/r_screen.py (R-series screening & acceptance validator).

Pure standard library; no Blender, no network.
"""
import copy
import importlib.util
import io
import json
import sys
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


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class ScreeningValidationTest(unittest.TestCase):
    def test_repo_screening_is_valid(self):
        doc = _load(SCREENING)
        self.assertEqual(r_screen.validate_screening(doc), [])

    def test_repo_screening_decisions_cover_all_routes(self):
        doc = _load(SCREENING)
        dec = doc["decisions"]
        covered = sum((dec[k] for k in r_screen.DECISION_KEYS), [])
        self.assertEqual(sorted(covered), ["R1", "R2", "R3", "R4"])
        self.assertEqual(dec["enter_actual_run"], ["R4"])

    def test_repo_screening_has_no_fabricated_versions(self):
        doc = _load(SCREENING)
        for rid in r_screen.ROUTES:
            route = doc["routes"][rid]
            # every route states what it could not verify instead of inventing it
            self.assertIn("unknowns", route)
            self.assertIsInstance(route["unknowns"], list)

    def test_rejects_bad_schema(self):
        doc = _load(SCREENING)
        doc["schema"] = "r-screening/v0"
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any("schema" in e for e in errs))

    def test_rejects_missing_route(self):
        doc = _load(SCREENING)
        del doc["routes"]["R3"]
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any("R3" in e for e in errs))

    def test_rejects_bad_commit_sha(self):
        doc = _load(SCREENING)
        doc = copy.deepcopy(doc)
        doc["routes"]["R1"]["existence"]["commit_checked"] = "not-a-sha"
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any("commit_checked" in e for e in errs), errs)

    def test_rejects_decision_verdict_mismatch(self):
        doc = copy.deepcopy(_load(SCREENING))
        doc["routes"]["R1"]["verdict"] = "reject"
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any("R1" in e and "decisions" in e for e in errs), errs)

    def test_rejects_route_in_two_buckets(self):
        doc = copy.deepcopy(_load(SCREENING))
        doc["decisions"]["reject"].append("R4")
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any("more than one" in e for e in errs), errs)

    def test_rejects_empty_reasons(self):
        doc = copy.deepcopy(_load(SCREENING))
        doc["routes"]["R3"]["reasons"] = []
        errs = r_screen.validate_screening(doc)
        self.assertTrue(any("reasons" in e for e in errs))


class AcceptanceValidationTest(unittest.TestCase):
    def test_repo_template_is_valid(self):
        doc = _load(TEMPLATE)
        self.assertEqual(r_screen.validate_acceptance(doc), [])

    def test_template_has_required_fields(self):
        doc = _load(TEMPLATE)
        for k in r_screen.ACCEPTANCE_TOP_KEYS:
            self.assertIn(k, doc)
        for k in ("human_sock", "sock_boot", "boot_self_intersection"):
            self.assertIn(k, doc["three_layer_penetration"])

    def test_rejects_missing_top_key(self):
        doc = copy.deepcopy(_load(TEMPLATE))
        del doc["three_layer_penetration"]
        errs = r_screen.validate_acceptance(doc)
        self.assertTrue(any("three_layer_penetration" in e for e in errs))

    def test_rejects_wrong_schema(self):
        doc = copy.deepcopy(_load(TEMPLATE))
        doc["schema"] = "x"
        self.assertTrue(r_screen.validate_acceptance(doc))

    def test_rejects_inconsistent_quad_ratio(self):
        doc = copy.deepcopy(_load(TEMPLATE))
        doc["topology"]["base"].update({"verts": 10, "faces": 100, "quads": 50, "ngons": 0, "quad_ratio": 0.95})
        errs = r_screen.validate_acceptance(doc)
        self.assertTrue(any("quad_ratio" in e for e in errs), errs)

    def test_rejects_bad_penetration_shape(self):
        doc = copy.deepcopy(_load(TEMPLATE))
        doc["three_layer_penetration"]["sock_boot"] = {"frame": 1}
        errs = r_screen.validate_acceptance(doc)
        self.assertTrue(any("sock_boot" in e for e in errs), errs)

    def test_rejects_non_numeric_timing(self):
        doc = copy.deepcopy(_load(TEMPLATE))
        doc["timing_s"]["note"] = "oops"
        self.assertTrue(r_screen.validate_acceptance(doc))

    def test_accepts_null_optional_values(self):
        doc = copy.deepcopy(_load(TEMPLATE))
        doc["route"], doc["route_name"] = "R0", "unit-test baseline"
        doc["tool"] = {"api_cost_usd": 0.0, "man_interventions": 0}
        doc["outputs"] = {"editable_mesh": True}
        doc["topology"]["base"].update({"verts": 648, "faces": 603, "quads": 592, "ngons": 3, "quad_ratio": 0.9818})
        doc["topology"]["evaluated"]["self_intersection_pairs"] = 0
        self.assertEqual(r_screen.validate_acceptance(doc), [])

    def test_validate_measured_outputs_when_present(self):
        # build/ is ignored; only validate when this checkout has generated files.
        out_dir = ROOT / "build" / "round3"
        files = sorted(out_dir.glob("*.json")) if out_dir.is_dir() else []
        if not files:
            self.skipTest("build/round3 not present in this checkout")
        for path in files:
            self.assertEqual(r_screen.validate_acceptance(_load(path)), [], path)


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