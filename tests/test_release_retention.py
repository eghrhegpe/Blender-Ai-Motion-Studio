# test-suite: unit order=13
"""Contract tests for release_retention.py: dry-run planning, live-index protection and apply."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import release_retention  # noqa: E402
import releases_index  # noqa: E402


def api_release(tag, size=100, draft=False, prerelease=False):
    return {
        "tag_name": tag,
        "draft": draft,
        "prerelease": prerelease,
        "html_url": f"https://github.com/o/r/releases/tag/{tag}",
        "assets": [{"name": f"{tag}-offline.zip", "size": size}],
    }


def index_with_tags(tmp, tags):
    root = Path(tmp)
    rows = []
    for tag in tags:
        match = release_retention.API_TAG.fullmatch(tag)
        course, version = match.group("course"), match.group("version")
        rows.append({
            "course": course,
            "version": version,
            "tag": tag,
            "release_url": f"https://github.com/o/r/releases/tag/{tag}",
            "receipt": True,
            "inputs": {
                "course_sha256": "a" * 64,
                "pipeline_sha256": "b" * 64,
                "engine": {"page.py": "c" * 64},
            },
            "files": {f"{course}-{version}-offline.zip": f"https://github.com/o/r/releases/download/{tag}/{course}-{version}-offline.zip"},
            "assets": {f"{course}-{version}-offline.zip": {"sha256": "d" * 64, "size": 100}},
            "viewer": {"html": f"{course}-{version}-offline.zip", "video": f"{course}-{version}-offline.zip"},
        })
    data = {"schema": 2, "releases": rows}
    releases_index.validate_index(data)
    releases_index.write_index(root / "releases.index.json", data)


class ReleaseRetentionTest(unittest.TestCase):
    def test_plan_keeps_newest_versions_and_never_prunes_live_index_tags(self):
        rows = release_retention.normalize_releases([
            api_release("course-goblet-V1", 10),
            api_release("course-goblet-V2", 20),
            api_release("course-goblet-V3", 30),
            api_release("course-lamp-V1", 40),
            api_release("course-lamp-V2", 50),
            api_release("course-lamp-V3", 55),
            api_release("course-goblet-V4", 60, draft=True),
            api_release("not-a-course-tag", 70),
            api_release("course-tshirt-b-V1", 80),
        ])
        result = release_retention.plan(rows, keep=2, protected_tags={"course-goblet-V1"})
        self.assertEqual([r["tag"] for r in result["prune"]], ["course-lamp-V1"])
        kept = {r["tag"] for r in result["keep"]}
        self.assertIn("course-goblet-V1", kept)
        self.assertIn("course-goblet-V3", kept)
        self.assertEqual(result["prune_bytes"], 40)
        ignored = {r["tag"] for r in result["ignored"]}
        self.assertIn("not-a-course-tag", ignored)
        self.assertIn("course-goblet-V4", ignored)

    def test_live_index_protection_is_independent_of_keep_count(self):
        rows = release_retention.normalize_releases([
            api_release("course-bow-V1", 1), api_release("course-bow-V2", 2),
            api_release("course-bow-V3", 3),
        ])
        result = release_retention.plan(rows, keep=1, protected_tags={"course-bow-V1", "course-bow-V3"})
        self.assertEqual([r["tag"] for r in result["prune"]], ["course-bow-V2"])
        kept = {r["tag"]: r["reason"] for r in result["keep"]}
        self.assertEqual(kept["course-bow-V3"], "newest 1 version(s)")
        self.assertEqual(kept["course-bow-V1"], "referenced by releases.index.json")

    def test_normalize_flattens_paginated_api_payloads_and_dedupes(self):
        payload = [[api_release("course-bow-V1", 5)], [api_release("course-bow-V1", 6), api_release("course-bow-V2", 7)]]
        rows = release_retention.normalize_releases(payload)
        self.assertEqual([r["tag"] for r in rows], ["course-bow-V1", "course-bow-V2"])
        self.assertEqual(rows[0]["assets_bytes"], 5)

    def test_apply_deletes_only_prune_candidates_without_cleanup_tag(self):
        rows = release_retention.normalize_releases([
            api_release("course-bow-V1", 1), api_release("course-bow-V2", 2),
        ])
        result = release_retention.plan(rows, keep=1)
        calls = []

        class Completed:
            returncode = 0
            stderr = ""

        def runner(argv, **kwargs):
            calls.append(argv)
            return Completed()

        applied = release_retention.apply_plan(result, runner=runner)
        self.assertEqual(applied["deleted"], [{"tag": "course-bow-V1", "assets_bytes": 1}])
        self.assertEqual(applied["freed_bytes"], 1)
        self.assertEqual(calls, [["gh", "release", "delete", "course-bow-V1", "--yes"]])
        self.assertNotIn("--cleanup-tag", calls[0])

    def test_semver_ordering_keeps_v2_1_and_v10_over_v1_v2(self):
        rows = release_retention.normalize_releases([
            api_release("course-bow-V1", 1), api_release("course-bow-V2", 2),
            api_release("course-bow-V2.1", 3), api_release("course-bow-V10", 4),
        ])
        result = release_retention.plan(rows, keep=2)
        kept = {row["tag"] for row in result["keep"]}
        pruned = {row["tag"] for row in result["prune"]}
        self.assertEqual(kept, {"course-bow-V2.1", "course-bow-V10"})
        self.assertEqual(pruned, {"course-bow-V1", "course-bow-V2"})

    def test_apply_reports_partial_failure_and_continues(self):
        rows = release_retention.normalize_releases([
            api_release("course-alpha-V1", 10), api_release("course-alpha-V2", 20),
            api_release("course-beta-V1", 30), api_release("course-beta-V2", 40),
        ])
        result = release_retention.plan(rows, keep=1)
        calls = []

        class Completed:
            def __init__(self, returncode, stderr=""):
                self.returncode = returncode
                self.stderr = stderr

        def runner(argv, **kwargs):
            calls.append(argv)
            tag = argv[3]
            return Completed(1, "boom " + tag) if tag == "course-alpha-V1" else Completed(0)

        applied = release_retention.apply_plan(result, runner=runner)
        self.assertEqual(applied["deleted"], [{"tag": "course-beta-V1", "assets_bytes": 30}])
        self.assertEqual(len(applied["failed"]), 1)
        self.assertEqual(applied["failed"][0]["tag"], "course-alpha-V1")
        self.assertIn("boom course-alpha-V1", applied["failed"][0]["error"])
        self.assertEqual(len(calls), 2)

    def test_large_history_retention_is_bounded_and_idempotent(self):
        rows = []
        for index in range(60):
            course = f"course{index:02d}"
            for version in ("V1", "V2", "V3", "V4", "V5"):
                rows.append(api_release(f"course-{course}-{version}", 100 + index))
        normalized = release_retention.normalize_releases(rows)
        protected = {f"course-course{i:02d}-V5" for i in range(60)}
        first = release_retention.plan(normalized, keep=2, protected_tags=protected)
        self.assertEqual(len(first["keep"]), 120)
        self.assertEqual(len(first["prune"]), 180)
        self.assertEqual(first["prune_bytes"], sum(100 + i for i in range(60)) * 3)
        # After applying deletions, removing pruned rows leaves zero further work.
        remaining_tags = {row["tag"] for row in first["keep"]}
        remaining = [row for row in normalized if row["tag"] in remaining_tags]
        second = release_retention.plan(remaining, keep=2, protected_tags=protected)
        self.assertEqual(second["prune"], [])
        self.assertEqual(second["prune_bytes"], 0)

    def test_cli_dry_run_writes_summary_and_does_not_call_gh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            index_with_tags(root, ["course-bow-V2"])
            releases = root / "releases.json"
            releases.write_text(json.dumps([api_release("course-bow-V1", 11), api_release("course-bow-V2", 22)]), encoding="utf-8")
            summary = root / "summary.md"
            env = {"GITHUB_STEP_SUMMARY": str(summary)}
            with mock.patch.dict(os.environ, env, clear=False), \
                    mock.patch.object(release_retention.subprocess, "run") as run:
                code = release_retention.main(["--root", str(root), "--releases-json", str(releases),
                                               "--keep", "1", "--github-summary"])
            self.assertEqual(code, 0)
            run.assert_not_called()
            text = summary.read_text(encoding="utf-8")
            self.assertIn("Release retention plan", text)
            self.assertIn("course-bow-V1", text)


if __name__ == "__main__":
    unittest.main()
