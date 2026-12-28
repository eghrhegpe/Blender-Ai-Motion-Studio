# test-suite: unit order=12
"""Tests for the read-only asset budget report."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import asset_budget  # noqa: E402


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def release_entry(course, version, sizes):
    tag = f"course-{course}-{version}"
    return {
        "course": course, "version": version, "tag": tag,
        "release_url": f"https://github.com/o/r/releases/tag/{tag}",
        "receipt": True,
        "inputs": {
            "course_sha256": "a" * 64,
            "pipeline_sha256": "b" * 64,
            "engine": {"x.py": "c" * 64},
        },
        "files": {name: f"https://github.com/o/r/releases/download/{tag}/{name}" for name in sizes},
        "assets": {name: {"sha256": "d" * 64, "size": size} for name, size in sizes.items()},
        "viewer": {"html": "index.html", "video": "lesson.mp4", "poster": "cover.jpg"},
    }


class AssetBudgetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write(self.root / "docs/media/cover.webp", "x" * 100)
        index = {"schema": 2, "releases": [
            release_entry("alpha", "V1", {"index.html": 100, "lesson.mp4": 1000, "cover.jpg": 50}),
            release_entry("beta", "V2", {"index.html": 200, "lesson.mp4": 500, "cover.jpg": 30}),
        ]}
        write(self.root / "releases.index.json", json.dumps(index))
        write(self.root / "docs/media/asset.webp", "x" * 10)

    def tearDown(self):
        self.tmp.cleanup()

    def test_measure_sums_release_viewer_and_orders_largest_first(self):
        report = asset_budget.measure(self.root)
        self.assertEqual(report["release_count"], 2)
        self.assertEqual(report["viewer_total_bytes"], 1880)
        self.assertEqual(report["release_total_bytes"], 1880)
        self.assertEqual([row["course"] for row in report["courses"]], ["alpha", "beta"])
        self.assertEqual(report["courses"][0]["html_bytes"], 100)
        self.assertEqual(report["courses"][0]["video_bytes"], 1000)
        self.assertEqual(report["pages_estimate_bytes"], 1880 + 100 + 10)

    def test_direct_artifact_assets_are_counted_in_pages_estimate(self):
        before = asset_budget.measure(self.root)
        write(self.root / "artifacts.index.json", json.dumps({"schema":1,"artifacts":[{
            "assets":{"lesson.mp4":{"size":25},"cover.webp":{"size":5}}
        }]}))
        after = asset_budget.measure(self.root)
        self.assertEqual(after["artifacts_total_bytes"],30)
        self.assertEqual(after["pages_estimate_bytes"],before["pages_estimate_bytes"]+30)

    def test_release_only_attachment_does_not_consume_pages_budget(self):
        before = asset_budget.measure(self.root)
        write(self.root / "artifacts.index.json", json.dumps({"schema":1,"artifacts":[{
            "assets":{"lesson.mp4":{"size":25},"cover.webp":{"size":5},"final.arcd":{"size":100000}},
            "viewer":{"video":"lesson.mp4","poster":"cover.webp"}
        }]}))
        after = asset_budget.measure(self.root)
        self.assertEqual(after["artifacts_total_bytes"],100030)
        self.assertEqual(after["artifact_mirror_bytes"],30)
        self.assertEqual(after["pages_estimate_bytes"],before["pages_estimate_bytes"]+30)

    def test_source_viewer_pages_are_all_counted(self):
        before = asset_budget.measure(self.root)
        write(self.root / "artifacts.index.json", json.dumps({"schema":1,"artifacts":[{
            "kind":"source-viewer-v1", "viewer":{"html":"index.html"},
            "assets":{"index.html":{"size":25},"park.html":{"size":500},"checksums.json":{"size":10}}
        }]}))
        after = asset_budget.measure(self.root)
        self.assertEqual(after["artifact_mirror_bytes"],535)
        self.assertEqual(after["pages_estimate_bytes"],before["pages_estimate_bytes"]+535)

    def test_estimate_counts_current_viewers_and_all_gallery_films(self):
        index=json.loads((self.root/"releases.index.json").read_text())
        index["releases"].append(release_entry("alpha","V2", {"index.html":500,"lesson.mp4":2000,"cover.jpg":50}))
        actual=json.loads((ROOT/"releases.index.json").read_text())
        index["arachne_full"]=[r for r in actual["arachne_full"]
                              if r["scene"] in {"n19","n20","n21"} and r["format"]=="landscape"]
        for row in index["arachne_full"]:
            row["video"]["bytes"]=40*1024*1024
        write(self.root/"releases.index.json",json.dumps(index))
        report=asset_budget.measure(self.root)
        self.assertEqual(report["viewer_total_bytes"],1880+2550)
        self.assertEqual(report["current_viewer_bytes"],730+2550)
        self.assertEqual(report["gallery_video_estimate_bytes"],120*1024*1024)
        self.assertEqual(report["pages_estimate_bytes"],110+730+2550+120*1024*1024+report["gallery_cover_estimate_bytes"])

    def test_actual_site_dir_overrides_estimation(self):
        write(self.root / "_site/index.html", "x" * 42)
        report = asset_budget.measure(self.root)
        self.assertEqual(report["site_dir_bytes"], 42)
        self.assertEqual(report["pages_estimate_bytes"], 42)

    def test_thresholds_and_strict_exit(self):
        run = asset_budget.measure(self.root, warn_pages_mb=0.0001, max_pages_mb=0.0002)
        self.assertTrue(run["pages_over_warn"])
        self.assertTrue(run["pages_over_limit"])
        with redirect_stdout(io.StringIO()):
            rc = asset_budget.main(["--root", str(self.root), "--max-pages-mb", "0.0001", "--strict"])
        self.assertEqual(rc, 1)
        with redirect_stdout(io.StringIO()):
            rc = asset_budget.main(["--root", str(self.root), "--max-pages-mb", "10"])
        self.assertEqual(rc, 0)
        self.assertIn("资产超限警告", asset_budget.render_summary(
            asset_budget.measure(self.root, max_pages_mb=0.0001)))

    def test_github_summary_written(self):
        summary = self.root / "summary.md"
        with patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}), redirect_stdout(io.StringIO()):
            asset_budget.main(["--root", str(self.root), "--github-summary", "--json"])
        text = summary.read_text(encoding="utf-8")
        self.assertIn("## Asset budget", text)
        self.assertIn("Largest mirrored courses", text)


if __name__ == "__main__":
    unittest.main()