# test-suite: unit order=6
"""Contract tests for play_mirror.py: viewer verification, degradation states and fetch recovery."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import play_mirror  # noqa: E402
import releases_index  # noqa: E402

REPO = "owner/repo"


def make_release(tmp, course="goblet", version="V1", cover=True):
    folder = Path(tmp) / "src" / f"{course}-{version}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text("<html>viewer</html>", encoding="utf-8")
    (folder / "lesson.mp4").write_bytes(b"video-bytes")
    (folder / f"{course}-{version}-offline.zip").write_bytes(b"zip")
    if cover:
        (folder / "cover.jpg").write_bytes(b"cover")
    (folder / "build-inputs.json").write_text(json.dumps({
        "schema": 1, "course_sha256": "a" * 64, "pipeline_sha256": "b" * 64,
        "engine": {"page.py": "c" * 64},
    }), encoding="utf-8")
    entry = releases_index.entry_from_folder(folder, course, version, REPO)
    index = releases_index.upsert(releases_index.empty_index(), entry)
    return folder, index, entry


def stage(assets_dir, folder, entry):
    target = Path(assets_dir) / entry["tag"]
    target.mkdir(parents=True, exist_ok=True)
    for name in entry["viewer"].values():
        shutil.copy2(folder / name, target / name)
    return target


class PlayMirrorTest(unittest.TestCase):
    def test_ready_requires_html_video_and_declared_poster_to_match_sha256(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, index, entry = make_release(tmp)
            assets = Path(tmp) / "assets"
            # assets dir exists but is empty -> html missing -> unavailable
            assets.mkdir()
            info = play_mirror.inspect(index, assets)["goblet"]
            self.assertEqual(info["state"], "unavailable")
            self.assertIn("HTML 缺失", info["reason"])

            target = stage(assets, folder, entry)
            info = play_mirror.inspect(index, assets)["goblet"]
            self.assertEqual(info["state"], "ready")
            self.assertEqual(info["roles"]["html"]["status"], "ok")
            self.assertEqual(info["roles"]["video"]["status"], "ok")
            self.assertEqual(info["roles"]["poster"]["status"], "ok")

            # tampered video -> explicit video_missing, never "ready"
            (target / "lesson.mp4").write_bytes(b"tampered")
            info = play_mirror.inspect(index, assets)["goblet"]
            self.assertEqual(info["state"], "video_missing")
            self.assertIn("校验失败", info["reason"])
            (target / "lesson.mp4").unlink()
            info = play_mirror.inspect(index, assets)["goblet"]
            self.assertEqual(info["state"], "video_missing")
            self.assertIn("缺失", info["reason"])

            # corrupted html -> unavailable even if video returns
            shutil.copy2(folder / "lesson.mp4", target / "lesson.mp4")
            (target / "index.html").write_text("other", encoding="utf-8")
            self.assertEqual(play_mirror.inspect(index, assets)["goblet"]["state"], "unavailable")

    def test_legacy_or_missing_viewer_is_unavailable_and_assets_dir_none_degrades(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, index, entry = make_release(tmp)
            assets = Path(tmp) / "assets"
            stage(assets, folder, entry)
            self.assertEqual(play_mirror.inspect(index, None)["goblet"]["state"], "unavailable")
            self.assertIn("未提供", play_mirror.inspect(index, None)["goblet"]["reason"])

            legacy_entry = {key: entry[key] for key in
                            ("course", "version", "tag", "release_url", "receipt", "inputs", "files")}
            legacy = releases_index.validate_index({"schema": 1, "releases": [legacy_entry]})
            info = play_mirror.inspect(legacy, assets)["goblet"]
            self.assertEqual(info["state"], "unavailable")
            self.assertIn("viewer", info["reason"])

    def test_newest_viewer_release_wins_per_course(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, index, entry = make_release(tmp, version="V1")
            folder2, index, entry2 = make_release(tmp, version="V2")
            self.assertEqual(play_mirror.viewer_entries(index)["goblet"]["version"], "V2")

    def test_fetch_downloads_missing_and_rejects_bad_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, index, entry = make_release(tmp)
            assets = Path(tmp) / "assets"
            calls = []

            def fake_download(url, target, timeout=60):
                calls.append(url)
                target = Path(target)
                if url.endswith("lesson.mp4"):
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(b"wrong")
                    return target
                name = url.rsplit("/", 1)[-1]
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(folder / name, target)
                return target

            with mock.patch.object(play_mirror, "download_asset", side_effect=fake_download):
                report = play_mirror.fetch(index, assets)["goblet"]
            self.assertGreaterEqual(len(calls), 3)
            # html + poster verified and kept; bad video removed -> video_missing
            self.assertEqual(report["state"], "video_missing")
            self.assertTrue((assets / entry["tag"] / "index.html").is_file())
            self.assertFalse((assets / entry["tag"] / "lesson.mp4").exists())

    def test_fetch_prefilters_by_site_mirror_budget_before_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _fa, alpha_index, entry_a = make_release(root, course="alpha", version="V1")
            _fb, _beta_index, entry_b = make_release(root, course="beta", version="V1")
            index = releases_index.upsert(alpha_index, entry_b)
            index_path = root / "releases.index.json"
            releases_index.write_index(index_path, index)
            (root / "courses").mkdir()
            (root / "courses" / "paths.json").write_text(json.dumps({
                "paths": [{"title": "p", "courses": ["beta", "alpha"]}],
            }), encoding="utf-8")
            # Each viewer totals 34 bytes; 40-byte budget fits only the first path course (beta).
            (root / "site.json").write_text(json.dumps({
                "practice": {"mirror_budget_mb": 40 / (1024 * 1024)},
                "paths": {"source": "courses/paths.json"},
            }), encoding="utf-8")
            assets = root / "assets"
            calls = []

            def fake_download(url, target, timeout=60):
                calls.append(url)
                target = Path(target)
                name = url.rsplit("/", 1)[-1]
                source = root / "src" / target.parent.name.removeprefix("course-") / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                return target

            from contextlib import redirect_stderr, redirect_stdout
            from io import StringIO
            out, err = StringIO(), StringIO()
            with mock.patch.object(play_mirror, "download_asset", side_effect=fake_download):
                with redirect_stdout(out), redirect_stderr(err):
                    code = play_mirror.main(["--index", str(index_path), "--assets-dir", str(assets),
                                             "--root", str(root), "--fetch", "--json"])
            self.assertEqual(code, 0)
            self.assertIn("skipped (outside Pages mirror budget)", err.getvalue())
            self.assertIn("alpha: outside Pages mirror budget", err.getvalue())
            self.assertEqual(sorted(p.name for p in assets.iterdir()), [entry_b["tag"]])
            self.assertNotIn(entry_a["tag"], [p.name for p in assets.iterdir()])
            self.assertTrue(all(entry_b["tag"] in url for url in calls))

    def test_cli_reports_json_and_strict_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, index, entry = make_release(tmp)
            index_path = Path(tmp) / "releases.index.json"
            releases_index.write_index(index_path, index)
            assets = Path(tmp) / "assets"
            stage(assets, folder, entry)
            from io import StringIO
            from contextlib import redirect_stdout
            buffer = StringIO()
            with redirect_stdout(buffer):
                code = play_mirror.main(["--index", str(index_path), "--assets-dir", str(assets), "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(buffer.getvalue())
            self.assertEqual(payload["goblet"]["state"], "ready")
            (assets / entry["tag"] / "lesson.mp4").unlink()
            code = play_mirror.main(["--index", str(index_path), "--assets-dir", str(assets), "--strict"])
            self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()