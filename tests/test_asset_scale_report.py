# test-suite: unit order=14
"""Tests for the deterministic asset scale projection model."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import asset_scale_report  # noqa: E402

MB = 1024 * 1024


class ProjectTest(unittest.TestCase):
    def test_mirror_budget_boundary_and_release_only_projection(self):
        # avg viewer 10 MB, budget 25 MB -> exactly 2 courses fit; docs 5 MB -> site 25 MB.
        row = asset_scale_report.project(
            3, avg_release_bytes=40 * MB, avg_viewer_bytes=10 * MB, docs_bytes=5 * MB,
            mirror_budget_bytes=25 * MB, pages_hard_bytes=26 * MB,
            history_versions=4, keep=2,
        )
        self.assertEqual(row["mirrored_courses"], 2)
        self.assertEqual(row["release_only_courses"], 1)
        self.assertTrue(row["mirror_budget_hit"])
        self.assertEqual(row["site_bytes"], 25 * MB)
        self.assertTrue(row["pages_hard_guard_pass"])
        self.assertEqual(row["release_retained_bytes"], 3 * 2 * 40 * MB)
        self.assertEqual(row["release_unbounded_bytes"], 3 * 4 * 40 * MB)
        self.assertEqual(row["retention_saved_bytes"], 3 * 2 * 40 * MB)

        exact_guard = asset_scale_report.project(
            2, avg_release_bytes=0, avg_viewer_bytes=10 * MB, docs_bytes=5 * MB,
            mirror_budget_bytes=20 * MB, pages_hard_bytes=25 * MB,
        )
        self.assertEqual(exact_guard["release_only_courses"], 0)
        self.assertFalse(exact_guard["pages_hard_guard_pass"])  # strict guard uses >= threshold

    def test_more_retention_keeps_less_history_and_zero_viewer_is_safe(self):
        keep1 = asset_scale_report.project(
            5, avg_release_bytes=MB, avg_viewer_bytes=0, docs_bytes=0,
            mirror_budget_bytes=MB, pages_hard_bytes=10 * MB, history_versions=3, keep=1,
        )
        keep3 = asset_scale_report.project(
            5, avg_release_bytes=MB, avg_viewer_bytes=0, docs_bytes=0,
            mirror_budget_bytes=MB, pages_hard_bytes=10 * MB, history_versions=3, keep=3,
        )
        self.assertEqual(keep1["retention_saved_bytes"], 10 * MB)
        self.assertEqual(keep3["retention_saved_bytes"], 0)
        self.assertEqual(keep1["mirrored_courses"], 5)
        self.assertEqual(keep1["mirror_bytes"], 0)

    def test_project_rejects_invalid_arguments(self):
        for kwargs in (
            {"courses": 0},
            {"history_versions": 0},
            {"keep": 0},
            {"avg_viewer_bytes": -1},
            {"docs_bytes": -1},
        ):
            values = dict(
                courses=1, avg_release_bytes=1, avg_viewer_bytes=1, docs_bytes=0,
                mirror_budget_bytes=10, pages_hard_bytes=10, history_versions=3, keep=2,
            )
            values.update(kwargs)
            with self.assertRaises(ValueError):
                asset_scale_report.project(**values)

    def test_parse_courses_dedupes_and_rejects_bad_counts(self):
        self.assertEqual(asset_scale_report._parse_courses("60, 12, 24, 12"), [12, 24, 60])
        with self.assertRaises(ValueError):
            asset_scale_report._parse_courses("12,-1")
        with self.assertRaises(ValueError):
            asset_scale_report._parse_courses(" , ")


class CliTest(unittest.TestCase):
    def test_cli_projects_overrides_and_writes_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            summary = root / "summary.md"
            args = [
                "--root", str(root), "--courses", "1,2,3", "--history-versions", "3", "--keep", "2",
                "--avg-release-mb", "1", "--avg-viewer-mb", "0.5", "--docs-mb", "0",
                "--mirror-budget-mb", "1", "--pages-hard-mb", "2", "--json",
            ]
            buffer = io.StringIO()
            with patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}), redirect_stdout(buffer):
                code = asset_scale_report.main(args + ["--github-summary"])
            self.assertEqual(code, 0)
            payload = json.loads(buffer.getvalue())
            rows = {row["courses"]: row for row in payload["rows"]}
            self.assertEqual(rows[1]["mirrored_courses"], 1)
            self.assertEqual(rows[2]["mirrored_courses"], 2)
            self.assertEqual(rows[3]["mirrored_courses"], 2)
            self.assertEqual(rows[3]["release_only_courses"], 1)
            self.assertTrue(rows[3]["mirror_budget_hit"])
            self.assertEqual(rows[2]["release_retained_bytes"], 2 * 2 * MB)
            text = summary.read_text(encoding="utf-8")
            self.assertIn("## Asset scale projection", text)
            self.assertIn("mirror budget hit", text)

    def test_cli_rejects_bad_courses(self):
        with redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                asset_scale_report.main(["--root", str(ROOT), "--courses", "0,abc"])
        self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
