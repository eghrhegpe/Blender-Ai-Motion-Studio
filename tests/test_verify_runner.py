"""Contract for tools/verify.py inspect_receipt: runner receipt shapes and diagnostics."""
import json
import tempfile
import unittest
from pathlib import Path

from tools import verify

ROOT = verify.ROOT


def runner_payload(**overrides):
    data = {
        "schema": 1,
        "domains": ["core"],
        "inputs_stable": True,
        "result": "pass",
        "suites": [
            {"label": "unit", "command": ["python", "-m", "unittest"], "required": True, "status": "pass"},
            {"label": "smoke", "command": None, "required": True, "status": "warn"},
        ],
    }
    data.update(overrides)
    return data


class InspectReceiptRunnerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name) / "evidence"
        self.run_dir.mkdir()
        self.task = verify.Task("L1-fast", ["run_tests.py", "--fast"], receipt="runner")

    def inspect(self, payload, task=None):
        path = self.run_dir / "runner.json"
        if payload is None:
            path.unlink(missing_ok=True)
        elif isinstance(payload, bytes):
            path.write_bytes(payload)
        elif isinstance(payload, str):
            path.write_text(payload, encoding="utf-8")
        else:
            path.write_text(json.dumps(payload), encoding="utf-8")
        row = {"name": (task or self.task).name}
        return verify.inspect_receipt(task or self.task, self.run_dir, row), row

    def test_module_counts_separate_skipped_tests_from_fresh_modules(self):
        cache = {"hits": 1, "misses": 1, "tests_skipped": 3, "modules": {
            "a": {"status": "hit", "executed_this_run": False},
            "b": {"status": "miss", "executed_this_run": True, "cacheable": False},
        }}
        payload = runner_payload(suites=[{"label": "unit", "status": "pass", "cache": cache}])
        status, row = self.inspect(payload)
        self.assertEqual(status, "pass")
        self.assertEqual(row["module_counts"]["unit"], {
            "fresh": 1, "cached": 1, "uncacheable": 1, "tests_skipped": 3})
        del cache["tests_skipped"]
        self.assertIsNone(self.inspect(payload)[1]["module_counts"]["unit"]["tests_skipped"])
        cache["hits"] = 2
        self.assertEqual(self.inspect(payload)[0], "fail")
        cache["hits"] = 1
        cache["modules"]["a"]["executed_this_run"] = True
        self.assertEqual(self.inspect(payload)[0], "fail")

    def test_valid_producer_receipts_keep_existing_statuses(self):
        status, row = self.inspect(runner_payload())
        self.assertEqual(status, "warn")
        self.assertEqual(row["domains"], ["core"])
        self.assertEqual(row["suites"], {"unit": "pass", "smoke": "warn"})
        self.assertNotIn("receipt_error", row)

        status, row = self.inspect(runner_payload(suites=[
            {"label": "unit", "status": "pass"}, {"label": "smoke", "status": "pass"}]))
        self.assertEqual(status, "pass")
        self.assertEqual(row["suites"], {"unit": "pass", "smoke": "pass"})

        for overrides in ({"result": "fail"}, {"inputs_stable": False},
                          {"suites": [{"label": "unit", "status": "not-run"}]},
                          {"suites": []}, {"domains": None, "result": "no-changes"}):
            status, row = self.inspect(runner_payload(**overrides))
            self.assertEqual(status, "fail", overrides)
            self.assertNotIn("receipt_error", row)

        changed = verify.Task("changed", ["run_tests.py", "--changed"], receipt="runner")
        empty = {"suites": [], "result": "no-changes", "domains": [], "inputs_stable": True}
        self.assertEqual(self.inspect(empty, changed)[0], "no-changes")
        self.assertEqual(self.inspect(dict(empty, suites=[{"label": "u", "status": "pass"}]), changed)[0], "fail")

    def test_missing_or_unreadable_receipt_fails_with_diagnostic(self):
        for payload in (None, b"", b"{", b"not json", b"\x00\xff"):
            status, row = self.inspect(payload)
            self.assertEqual(status, "fail", payload)
            self.assertTrue(row["receipt_error"].startswith("Invalid runner receipt:"))
            self.assertNotIn("suites", row)
            self.assertNotIn("domains", row)

    def test_malformed_json_shapes_fail_cleanly(self):
        bad_payloads = [
            "[]", "null", "42", '"text"',
            {}, {"suites": None}, {"suites": {}}, {"suites": "u"}, {"suites": [None]},
            {"suites": ["u"]}, {"suites": [{"status": "pass"}]},
            {"suites": [{"label": "", "status": "pass"}]},
            {"suites": [{"label": "u"}]}, {"suites": [{"label": "u", "status": None}]},
            {"suites": [{"label": "u", "status": 1}]},
            {"suites": [], "result": None}, {"suites": []},
            {"suites": [], "result": "pass", "domains": "core"},
            {"suites": [], "result": "pass", "domains": [1]},
            {"suites": [], "result": "pass", "inputs_stable": "false"},
        ]
        for payload in bad_payloads:
            status, row = self.inspect(payload)
            self.assertEqual(status, "fail", payload)
            self.assertTrue(row["receipt_error"].startswith("Invalid runner receipt:"), payload)
            self.assertNotIn("suites", row)
            self.assertNotIn("domains", row)

    def test_duplicate_suite_labels_fail_with_both_positions(self):
        payload = runner_payload(suites=[
            {"label": "unit", "status": "pass"},
            {"label": "other", "status": "pass"},
            {"label": "unit", "status": "pass"},
        ])
        status, row = self.inspect(payload)
        self.assertEqual(status, "fail")
        self.assertNotIn("suites", row)
        self.assertEqual(row["receipt_error"],
                         "Duplicate suite label 'unit' at suites[0] and suites[2]")


if __name__ == "__main__":
    unittest.main()
