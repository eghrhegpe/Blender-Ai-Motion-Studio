# test-suite: unit order=16
"""Tests for Actions cache retention planner: class isolation, guarded apply and weekly dry-run."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cache_retention  # noqa: E402


def cache(cid, key, size=100, created="2026-12-01T00:00:00Z"):
    return {"id": cid, "key": key, "size_in_bytes": size, "created_at": created,
            "last_accessed_at": created, "ref": "refs/heads/master"}


class Completed:
    def __init__(self, returncode, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class SequenceFetcher:
    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        if not self.payloads:
            raise AssertionError("unexpected extra inventory fetch")
        item = self.payloads.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class CacheRetentionTest(unittest.TestCase):
    def test_plan_isolates_managed_classes_and_leaves_toolchain_caches_untouched(self):
        rows = cache_retention.normalize_caches([
            cache(10, "pages-course-assets-v2-old", 1000, "2026-12-01T00:00:00Z"),
            cache(11, "pages-course-assets-v2-new", 1100, "2026-12-03T00:00:00Z"),
            cache(12, "pages-course-assets-v1-legacy", 1200, "2026-11-01T00:00:00Z"),
            cache(20, "course-release-state-v1-aaa", 500, "2026-12-01T00:00:00Z"),
            cache(21, "course-release-state-v1-bbb", 600, "2026-12-02T00:00:00Z"),
            cache(22, "course-release-state-v1-ccc", 700, "2026-12-03T00:00:00Z"),
            cache(30, "blender-5.2.5-linux-x64-Linux-v1", 9999, "2026-01-01T00:00:00Z"),
            cache(31, "fonts-noto-cjk-20220127-v1", 8888, "2026-01-01T00:00:00Z"),
            cache(32, "pip-something", 7777, "2026-01-01T00:00:00Z"),
        ])
        result = cache_retention.plan(rows, pages_keep=2, release_state_keep=2)
        kept_pages = {r["id"] for r in result["keep"] if r["class"] == "pages"}
        kept_release = {r["id"] for r in result["keep"] if r["class"] == "release_state"}
        self.assertEqual(kept_pages, {11, 10})
        self.assertEqual(kept_release, {22, 21})
        self.assertEqual([r["id"] for r in result["prune"]], [12, 20])
        self.assertEqual(result["prune_bytes"], 1200 + 500)
        self.assertEqual([r["id"] for r in result["unmanaged"]], [30, 31, 32])

    def test_protected_key_survives_and_newest_n_is_sorted_deterministically(self):
        rows = cache_retention.normalize_caches([
            cache(1, "pages-course-assets-v2-a", 1, "2026-12-01T00:00:00Z"),
            cache(2, "pages-course-assets-v2-b", 2, "2026-12-01T00:00:00Z"),
            cache(3, "pages-course-assets-v2-c", 3, "2026-12-02T00:00:00Z"),
        ])
        result = cache_retention.plan(rows, pages_keep=1, release_state_keep=0,
                                       protected_keys={"pages-course-assets-v2-a"})
        self.assertEqual([r["id"] for r in result["prune"]], [2])
        kept = {r["id"]: r["reason"] for r in result["keep"]}
        self.assertEqual(kept[3], "newest 1 pages cache(s)")
        self.assertEqual(kept[1], "protected key")

    def test_normalize_flattens_slurped_api_pages_and_api_dict(self):
        payload = [[cache(1, "pages-course-assets-v2-a")], [cache(1, "pages-course-assets-v2-a"), cache(2, "pages-course-assets-v2-b")]]
        rows = cache_retention.normalize_caches(payload)
        self.assertEqual([r["id"] for r in rows], [1, 2])
        api_shape = {"total_count": 1, "actions_caches": [cache(3, "pages-course-assets-v2-c", 10)]}
        rows = cache_retention.normalize_caches(api_shape)
        self.assertEqual((rows[0]["id"], rows[0]["size_bytes"]), (3, 10))

    def test_scale_60_release_states_keep_10_and_50_pages_keep_2(self):
        rows = []
        for index in range(60):
            rows.append(cache(1000 + index, f"course-release-state-v1-build{index}",
                              size=100 + index, created=f"2026-12-{(index % 28) + 1:02d}T00:00:00Z"))
        for index in range(50):
            rows.append(cache(2000 + index, f"pages-course-assets-v2-hash{index}",
                              size=10 + index, created=f"2026-12-{(index % 28) + 1:02d}T00:00:00Z"))
        result = cache_retention.plan(cache_retention.normalize_caches(rows),
                                       pages_keep=2, release_state_keep=10)
        self.assertEqual(len(result["keep"]), 12)
        self.assertEqual(len(result["prune"]), 98)
        self.assertEqual(len([r for r in result["prune"] if r["class"] == "pages"]), 48)
        self.assertEqual(len([r for r in result["prune"] if r["class"] == "release_state"]), 50)

    def test_fetch_caches_calls_gh_and_returns_payload(self):
        calls = []
        payload = [[cache(1, "pages-course-assets-v2-a", 10)]]

        def runner(argv, **kwargs):
            calls.append(argv)
            return Completed(0, stdout=json.dumps(payload))

        got = cache_retention.fetch_caches("o/r", runner=runner)
        self.assertEqual(got, payload)
        self.assertEqual(calls, [["gh", "api", "--paginate", "--slurp",
                                  "repos/o/r/actions/caches?per_page=100"]])
        with self.assertRaises(RuntimeError):
            cache_retention.fetch_caches("o/r", runner=lambda *a, **k: Completed(1, stderr="nope"))

    def test_apply_refetches_and_skips_drifted_inventory_without_delete(self):
        rows = cache_retention.normalize_caches([
            cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
            cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z"),
            cache(3, "pages-course-assets-v2-c", 30, "2026-12-03T00:00:00Z"),
        ])
        result = cache_retention.plan(rows, pages_keep=1)
        fetcher = SequenceFetcher([
            [[cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z"),
              cache(3, "pages-course-assets-v2-c", 30, "2026-12-03T00:00:00Z")]],
            [[cache(3, "pages-course-assets-v2-c", 30, "2026-12-03T00:00:00Z")]],
        ])
        calls = []

        def runner(argv, **kwargs):
            calls.append(argv)
            return Completed(0)

        applied = cache_retention.apply_plan(result, "o/r", runner=runner, fetcher=fetcher)
        self.assertEqual(fetcher.calls, 2)
        self.assertEqual([r["id"] for r in applied["deleted"]], [2])
        self.assertEqual([r["id"] for r in applied["skipped"]], [1])
        self.assertEqual([call[-1].rsplit('/', 1)[-1] for call in calls], ["2"])
        self.assertTrue(applied["postcheck"]["ok"])
        self.assertFalse(applied["postcheck"]["deleted_still_present"])
        self.assertEqual(applied["postcheck"]["unexpected_missing_ids"], [])

    def test_apply_skips_candidate_that_became_keep_in_fresh_inventory(self):
        rows = cache_retention.normalize_caches([
            cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
            cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z"),
            cache(3, "pages-course-assets-v2-c", 30, "2026-12-03T00:00:00Z"),
        ])
        result = cache_retention.plan(rows, pages_keep=1)
        # Newest cache disappeared; id=2 is now the newest and must not be deleted.
        fetcher = SequenceFetcher([
            [[cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
              cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z")]],
            [[cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z")]],
        ])
        calls = []

        def runner(argv, **kwargs):
            calls.append(argv)
            return Completed(0)

        applied = cache_retention.apply_plan(result, "o/r", runner=runner, fetcher=fetcher)
        self.assertEqual([r["id"] for r in applied["deleted"]], [1])
        self.assertEqual([r["id"] for r in applied["skipped"]], [2])
        self.assertIn("no longer a prune candidate", applied["skipped"][0]["reason"])
        self.assertEqual([call[-1].rsplit('/', 1)[-1] for call in calls], ["1"])

    def test_apply_allowlist_limits_deletion_and_rejects_unknown_ids(self):
        rows = cache_retention.normalize_caches([
            cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
            cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z"),
            cache(3, "pages-course-assets-v2-c", 30, "2026-12-03T00:00:00Z"),
        ])
        result = cache_retention.plan(rows, pages_keep=1)
        raw = [cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
               cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z"),
               cache(3, "pages-course-assets-v2-c", 30, "2026-12-03T00:00:00Z")]
        fetcher = SequenceFetcher([raw, raw[1:]])
        calls = []

        def runner(argv, **kwargs):
            calls.append(argv)
            return Completed(0)

        applied = cache_retention.apply_plan(result, "o/r", runner=runner, fetcher=fetcher,
                                               only_ids=[1])
        self.assertEqual([r["id"] for r in applied["deleted"]], [1])
        self.assertEqual([call[-1].rsplit('/', 1)[-1] for call in calls], ["1"])
        with self.assertRaises(ValueError):
            cache_retention.apply_plan(result, "o/r", runner=runner, fetcher=SequenceFetcher([]), only_ids=[999])
        with self.assertRaises(ValueError):
            cache_retention.apply_plan(result, "o/r", runner=runner, fetcher=SequenceFetcher([]), only_ids=[])

    def test_apply_postcheck_reports_target_still_present(self):
        rows = cache_retention.normalize_caches([
            cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
            cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z"),
        ])
        result = cache_retention.plan(rows, pages_keep=1)
        raw = [cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
               cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z")]
        fetcher = SequenceFetcher([raw, raw])
        applied = cache_retention.apply_plan(result, "o/r", runner=lambda *a, **k: Completed(0), fetcher=fetcher)
        self.assertEqual([r["id"] for r in applied["deleted"]], [1])
        self.assertFalse(applied["postcheck"]["ok"])
        self.assertEqual(applied["postcheck"]["deleted_still_present"], [1])

    def test_apply_fresh_fetch_failure_aborts_without_delete(self):
        rows = cache_retention.normalize_caches([
            cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
            cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z"),
        ])
        result = cache_retention.plan(rows, pages_keep=1)
        calls = []
        with self.assertRaises(RuntimeError):
            cache_retention.apply_plan(
                result, "o/r", runner=lambda *a, **k: calls.append(a) or Completed(0),
                fetcher=SequenceFetcher([RuntimeError("gh unavailable")]),
            )
        self.assertEqual(calls, [])

    def test_apply_deletes_only_prune_ids_and_reports_partial_failure(self):
        rows = cache_retention.normalize_caches([
            cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
            cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z"),
            cache(3, "pages-course-assets-v2-c", 30, "2026-12-03T00:00:00Z"),
            cache(4, "blender-5.2.5-linux-x64-Linux-v1", 999, "2026-01-01T00:00:00Z"),
        ])
        result = cache_retention.plan(rows, pages_keep=1)
        raw = [cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
               cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z"),
               cache(3, "pages-course-assets-v2-c", 30, "2026-12-03T00:00:00Z"),
               cache(4, "blender-5.2.5-linux-x64-Linux-v1", 999, "2026-01-01T00:00:00Z")]
        fetcher = SequenceFetcher([raw, [raw[1], raw[2], raw[3]]])
        calls = []

        def runner(argv, **kwargs):
            calls.append(argv)
            cache_id = int(argv[-1].rsplit("/", 1)[-1])
            return Completed(1, stderr="boom") if cache_id == 2 else Completed(0)

        applied = cache_retention.apply_plan(result, "o/r", runner=runner, fetcher=fetcher)
        self.assertEqual({r["id"] for r in applied["deleted"]}, {1})
        self.assertEqual([r["id"] for r in applied["failed"]], [2])
        self.assertEqual([call[-1].rsplit('/', 1)[-1] for call in calls], ["1", "2"])
        self.assertTrue(all(call[:4] == ["gh", "api", "-X", "DELETE"] for call in calls))
        self.assertTrue(all(call[4].startswith("repos/o/r/actions/caches/") for call in calls))
        self.assertTrue(applied["postcheck"]["ok"])

    def test_cli_apply_uses_only_id_and_returns_nonzero_on_skipped_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            caches = root / "caches.json"
            caches.write_text(json.dumps([
                cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
                cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z"),
                cache(3, "pages-course-assets-v2-c", 30, "2026-12-03T00:00:00Z"),
            ]), encoding="utf-8")
            # Newest cache disappeared: id=2 becomes the newest and must be skipped, not deleted.
            fresh = [cache(1, "pages-course-assets-v2-a", 10, "2026-12-01T00:00:00Z"),
                     cache(2, "pages-course-assets-v2-b", 20, "2026-12-02T00:00:00Z")]
            with mock.patch.dict(os.environ, {"GH_TOKEN": "x"}, clear=False), \
                    mock.patch.object(cache_retention, "fetch_caches", side_effect=[fresh]), \
                    mock.patch.object(cache_retention.subprocess, "run") as run, \
                    redirect_stdout(io.StringIO()):
                code = cache_retention.main(["--caches-json", str(caches), "--pages-keep", "1",
                                             "--repo", "o/r", "--apply", "--only-id", "2"])
            self.assertEqual(code, 1)
            run.assert_not_called()

    def test_cli_dry_run_does_not_call_gh_and_writes_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            caches = root / "caches.json"
            caches.write_text(json.dumps([cache(1, "pages-course-assets-v2-a"),
                                          cache(2, "pages-course-assets-v2-b"),
                                          cache(3, "fonts-noto-cjk-20220127-v1")]), encoding="utf-8")
            summary = root / "summary.md"
            with mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}, clear=False), \
                    mock.patch.object(cache_retention.subprocess, "run") as run, \
                    redirect_stdout(io.StringIO()):
                code = cache_retention.main(["--caches-json", str(caches), "--pages-keep", "1",
                                             "--github-summary"])
            self.assertEqual(code, 0)
            run.assert_not_called()
            text = summary.read_text(encoding="utf-8")
            self.assertIn("Actions cache retention plan", text)
            self.assertIn("pages-course-assets-v2-a", text)

    def test_plan_rejects_negative_keep(self):
        with self.assertRaises(ValueError):
            cache_retention.plan([], pages_keep=-1)
        with self.assertRaises(ValueError):
            cache_retention.plan([], release_state_keep=-1)

    def test_workflow_has_weekly_dry_run_schedule_and_manual_apply_only(self):
        workflow = (ROOT / ".github/workflows/cache-retention.yml").read_text(encoding="utf-8")
        self.assertIn("schedule:", workflow)
        self.assertIn("cron:", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn('EVENT_NAME: ${{ github.event_name }}', workflow)
        self.assertIn('if [ "$EVENT_NAME" = "schedule" ]; then', workflow)
        self.assertIn('APPLY="false"', workflow)
        self.assertIn("only_ids:", workflow)
        self.assertIn("--only-id", workflow)


if __name__ == "__main__":
    unittest.main()
