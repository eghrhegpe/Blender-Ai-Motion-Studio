"""Aggregated failure reporting in verify_chapter.chapters()."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import verify_chapter as vc  # noqa: E402

SCRIPT = str(ROOT / "tools/verify_chapter.py")


class ChapterAggregateErrorsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "plans"
        self.render = Path(tmp.name) / "render"
        self.root.mkdir()
        self.render.mkdir()

    def prepare(self, name, plan=b'{"frames": []}\n'):
        (self.root / name).mkdir(parents=True, exist_ok=True)
        (self.root / name / vc.PLAN_FILE).write_bytes(plan)
        (self.render / name).mkdir(parents=True, exist_ok=True)
        manifest = {"cameraPlanSHA256": hashlib.sha256(plan).hexdigest()}
        (self.render / name / vc.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")

    def test_all_failures_reported_in_one_error(self):
        self.prepare("n19")
        (self.render / "n20").mkdir()  # missing plan
        self.prepare("n21")
        (self.root / "n21" / vc.PLAN_FILE).write_text('{"frames": [1]}\n', encoding="utf-8")
        with self.assertRaises(vc.ChapterError) as ctx:
            vc.chapters(["n19", "n20", "n21"], self.root, self.render)
        msg = str(ctx.exception)
        self.assertIn("2 chapter(s) failed", msg)
        self.assertIn("n20: missing", msg)
        self.assertIn("n21: render was made from a different camera plan", msg)
        self.assertNotIn("n19", msg)

    def test_invalid_name_is_aggregated_with_other_failures(self):
        with self.assertRaises(vc.ChapterError) as ctx:
            vc.chapters(["bad name", "n99"], self.root, self.render)
        msg = str(ctx.exception)
        self.assertIn("2 chapter(s) failed", msg)
        self.assertIn("invalid chapter name: 'bad name'", msg)
        self.assertIn("n99: missing", msg)

    def test_message_count_is_capped(self):
        names = [f"c{i:02d}" for i in range(vc.MAX_REPORTED_ERRORS + 5)]
        for name in names:
            (self.root / name).mkdir()
        with self.assertRaises(vc.ChapterError) as ctx:
            vc.chapters(names, self.root, self.render)
        msg = str(ctx.exception)
        self.assertTrue(msg.startswith(f"{len(names)} chapter(s) failed"))
        self.assertEqual(msg.count("  - "), vc.MAX_REPORTED_ERRORS)
        self.assertIn(f"... and 5 more error(s) not shown", msg)
        self.assertNotIn(names[-1] + ":", msg)

    def test_cap_constant_is_small_enough_for_a_readable_log(self):
        self.assertGreater(vc.MAX_REPORTED_ERRORS, 0)
        self.assertLessEqual(vc.MAX_REPORTED_ERRORS, 20)

    def test_cli_reports_every_failure_and_prints_nothing_on_stdout(self):
        (self.render / "n20").mkdir()
        (self.root / "n21").mkdir()
        base = [sys.executable, SCRIPT, "--root", str(self.root), "--render", str(self.render)]
        bad = subprocess.run(base + ["n20", "n21"], capture_output=True, text=True, timeout=20)
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(bad.stdout, "")
        self.assertIn("2 chapter(s) failed", bad.stderr)
        self.assertIn("n20: missing", bad.stderr)
        self.assertIn("n21: missing", bad.stderr)


if __name__ == "__main__":
    unittest.main()