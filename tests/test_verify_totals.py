"""Totals added to publish() output in tools/verify.py."""
import importlib.util
import json
from pathlib import Path
import tempfile
import types
import unittest


def load_verify():
    path = Path(__file__).resolve().parents[1] / "tools/verify.py"
    spec = importlib.util.spec_from_file_location("verify_under_test_extra", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PublishTotals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "build/verification"
        self.run = self.out / "runs/20260101T000000Z-fixture"
        (self.run / "logs").mkdir(parents=True)
        self.verify = load_verify()
        self.verify.ROOT = self.root
        self.verify.OUT = self.out

    def publish(self, rows, names):
        tasks = [types.SimpleNamespace(name=n, categories=("test",), receipt="") for n in names]
        status = self.verify.publish(self.run, rows, tasks, {})
        report = json.loads((self.run / "summary.json").read_text(encoding="utf-8"))
        md = (self.run / "summary.md").read_text(encoding="utf-8")
        return status, report, md

    def test_partial_run_reports_counts_not_run_and_seconds(self):
        rows = [
            dict(name="L0-syntax", status="pass", seconds=1.25),
            dict(name="L0-contract", status="pass", seconds=0.5),
            dict(name="L1-fast", status="fail", seconds=2.0),
        ]
        status, report, md = self.publish(rows, ["L0-syntax", "L0-contract", "L1-fast",
                                                 "L2-replay", "L3-lessons"])
        self.assertEqual(status, "fail")
        self.assertEqual(report["totals"], dict(counts={"pass": 2, "fail": 1},
                                                not_run=["L2-replay", "L3-lessons"],
                                                seconds=3.75))
        total_lines = [line for line in md.splitlines() if line.startswith("Totals:")]
        self.assertEqual(total_lines, ["Totals: pass 2, fail 1 · not run: 2 · 3.75s"])
        self.assertIn("Not run: L2-replay, L3-lessons", md)

    def test_single_task_has_no_totals_line(self):
        status, report, md = self.publish([dict(name="L1-fast", status="warn", seconds=4.0)],
                                          ["L1-fast"])
        self.assertEqual(status, "warn")
        self.assertEqual(report["totals"], dict(counts={"warn": 1}, not_run=[], seconds=4.0))
        self.assertNotIn("Totals:", md)


if __name__ == "__main__":
    unittest.main()