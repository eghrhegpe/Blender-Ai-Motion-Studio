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
