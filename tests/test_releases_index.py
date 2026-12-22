# test-suite: unit order=4
"""Contract tests for releases_index.py: manifest schema, asset URLs, ordering and CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import releases_index  # noqa: E402

SCRIPT = SCRIPTS / "releases_index.py"
REPO = "eghrhegpe/Blender-Ai-Motion-Studio"


def write_release(root, course, version, receipt=True, files=None):
    folder = Path(root) / f"{course}-{version}"
    folder.mkdir(parents=True, exist_ok=True)
    names = files if files is not None else ["index.html", "lesson.mp4", f"{course}-{version}-offline.zip"]
    for name in names:
        (folder / name).write_text("x", encoding="utf-8")
    if receipt:
        (folder / "build-inputs.json").write_text(json.dumps({
            "schema": 1,
            "course_sha256": "a" * 64,
            "pipeline_sha256": "b" * 64,
            "engine": {"page.py": "c" * 64, "render.py": "d" * 64},
            "artifacts": {"model.blend": "x", "replay.py": "x", "index.html": "x", "lesson.mp4": "x"},
        }), encoding="utf-8")
    return folder


class ReleasesIndexTest(unittest.TestCase):
    def test_entry_from_folder_maps_uploaded_assets_to_release_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_release(tmp, "goblet", "V1")
            (folder / "share").mkdir()
            (folder / "share/full.webp").write_text("nested", encoding="utf-8")  # nested dirs are not top-level assets
            entry = releases_index.entry_from_folder(folder, "goblet", "V1", REPO)
            self.assertEqual(entry["tag"], "course-goblet-V1")
            self.assertEqual(entry["release_url"], f"https://github.com/{REPO}/releases/tag/course-goblet-V1")
            self.assertTrue(entry["receipt"])
            self.assertEqual(set(entry["files"]), {"build-inputs.json", "goblet-V1-offline.zip", "index.html", "lesson.mp4"})
            self.assertEqual(set(entry["assets"]), set(entry["files"]))
            self.assertEqual(entry["assets"]["index.html"], {"sha256": releases_index.hash_file(folder / "index.html"), "size": 1})
            self.assertEqual(entry["viewer"], {"html": "index.html", "video": "lesson.mp4"})
            for name, url in entry["files"].items():
                self.assertEqual(url, f"https://github.com/{REPO}/releases/download/course-goblet-V1/{name}")
            self.assertEqual(entry["inputs"]["course_sha256"], "a" * 64)
            self.assertEqual(entry["inputs"]["engine"], {"page.py": "c" * 64, "render.py": "d" * 64})
            self.assertEqual(entry["inputs"]["pipeline_sha256"], "b" * 64)

    def test_entry_from_folder_rejects_incomplete_or_unverifiable_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            no_receipt = write_release(tmp, "chair", "V1", receipt=False)
            with self.assertRaises(ValueError):
                releases_index.entry_from_folder(no_receipt, "chair", "V1", REPO)
            incomplete = write_release(tmp, "chair", "V2", files=["index.html"])
            with self.assertRaisesRegex(ValueError, "incomplete"):
                releases_index.entry_from_folder(incomplete, "chair", "V2", REPO)
            good = write_release(tmp, "chair", "V3")
            with self.assertRaisesRegex(ValueError, "must be named"):
                releases_index.entry_from_folder(good, "chair", "V4", REPO)
            with self.assertRaises(ValueError):
                releases_index.entry_from_folder(good, "chair", "3", REPO)
            with self.assertRaises(ValueError):
                releases_index.entry_from_folder(good, "chair", "V3", "not-a-repo")
            (good / "build-inputs.json").write_text("{broken", encoding="utf-8")
            with self.assertRaises(ValueError):
                releases_index.entry_from_folder(good, "chair", "V3", REPO)

    def test_upsert_sorts_by_course_and_numeric_version_and_refuses_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = releases_index.empty_index()
            for course, version in [("chair", "V10"), ("chair", "V9"), ("chair", "V2.1"), ("goblet", "V1")]:
                folder = write_release(tmp, course, version)
                index = releases_index.upsert(index, releases_index.entry_from_folder(folder, course, version, REPO))
            order = [(item["course"], item["version"]) for item in index["releases"]]
            self.assertEqual(order, [("chair", "V2.1"), ("chair", "V9"), ("chair", "V10"), ("goblet", "V1")])
            duplicate = releases_index.entry_from_folder(Path(tmp) / "chair-V9", "chair", "V9", REPO)
            with self.assertRaisesRegex(ValueError, "already registered"):
                releases_index.upsert(index, duplicate)
            duplicate["files"] = {name: url + "?v=2" for name, url in duplicate["files"].items()}
            with self.assertRaises(ValueError):  # tampered asset URLs must not validate
                releases_index.upsert(index, duplicate, replace=True)

    def test_load_index_roundtrip_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "releases.index.json"
            self.assertEqual(releases_index.load_index(path), {"schema": 2, "releases": []})
            folder = write_release(tmp, "goblet", "V1")
            index = releases_index.upsert(releases_index.empty_index(),
                                          releases_index.entry_from_folder(folder, "goblet", "V1", REPO))
            releases_index.write_index(path, index)
            self.assertEqual(releases_index.dump_index(index), path.read_text(encoding="utf-8"))
            self.assertEqual(releases_index.load_index(path), index)

            cases = {
                "schema": {**index, "schema": 3},
                "assets": {**index, "releases": [{**index["releases"][0], "assets": {"index.html": {"sha256": "x", "size": 1}}}]},
                "viewer": {**index, "releases": [{**index["releases"][0], "viewer": {"html": "index.html", "video": "missing.mp4"}}]},
                "duplicate": {**index, "releases": [index["releases"][0], index["releases"][0]]},
                "tag": {**index, "releases": [{**index["releases"][0], "tag": "goblet-V1"}]},
                "url": {**index, "releases": [{**index["releases"][0], "files": {"index.html": "https://example.com/x"}}]},
                "inputs": {**index, "releases": [{**index["releases"][0], "inputs": {"course_sha256": "xyz"}}]},
            }
            for label, broken in cases.items():
                path.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
                with self.assertRaises(ValueError, msg=label):
                    releases_index.load_index(path)
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ValueError):
                releases_index.load_index(path)

    def test_cover_becomes_viewer_poster_and_legacy_schema1_stays_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_release(tmp, "goblet", "V1")
            (folder / "cover.jpg").write_bytes(b"jpeg-bytes")
            entry = releases_index.entry_from_folder(folder, "goblet", "V1", REPO)
            self.assertEqual(entry["viewer"]["poster"], "cover.jpg")
            self.assertEqual(entry["assets"]["cover.jpg"]["size"], len(b"jpeg-bytes"))
            legacy = {
                "schema": 1,
                "releases": [{key: entry[key] for key in ("course", "version", "tag", "release_url", "receipt", "inputs", "files")}],
            }
            validated = releases_index.validate_index(legacy)
            self.assertEqual(validated["schema"], 1)
            # schema-2 entries cannot be mixed into a legacy index
            with self.assertRaises(ValueError):
                releases_index.upsert(legacy, entry)

    def test_cli_add_refuses_duplicate_then_replaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            folder = write_release(tmp / "releases", "goblet", "V1")
            index = tmp / "releases.index.json"
            command = [sys.executable, str(SCRIPT), "add", "--course", "goblet", "--version", "V1",
                       "--repo", REPO, "--folder", str(folder), "--index", str(index)]
            first = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertIn("course-goblet-V1 registered", first.stdout)
            stored = json.loads(index.read_text(encoding="utf-8"))
            self.assertEqual(len(stored["releases"]), 1)
            self.assertEqual(stored["releases"][0]["tag"], "course-goblet-V1")

            again = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(again.returncode, 2)
            self.assertIn("already registered", again.stderr)

            replaced = subprocess.run([*command, "--replace"], capture_output=True, text=True)
            self.assertEqual(replaced.returncode, 0, replaced.stderr)
            self.assertEqual(len(json.loads(index.read_text(encoding="utf-8"))["releases"]), 1)


if __name__ == "__main__":
    unittest.main()