# test-suite: unit order=5
"""Contract tests for release_check.py: read-only input identity vs existing receipts."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import release_check  # noqa: E402
import releases_index  # noqa: E402

SCRIPT = SCRIPTS / "release_check.py"
REPO = "eghrhegpe/Blender-Ai-Motion-Studio"


def make_repo(tmp):
    root = Path(tmp)
    (root / "courses/goblet").mkdir(parents=True)
    (root / "courses/goblet/goblet.json").write_text('{"title": "高脚杯", "chapters": []}', encoding="utf-8")
    (root / "engine").mkdir()
    (root / "engine/page.py").write_text("page", encoding="utf-8")
    (root / "engine/sub").mkdir()
    (root / "engine/sub/film.py").write_text("film", encoding="utf-8")
    (root / "engine/__pycache__").mkdir()
    (root / "engine/__pycache__/page.cpython-312.pyc").write_bytes(b"cache")
    (root / "studio.py").write_text("studio", encoding="utf-8")
    return root


def receipt_for(root, course):
    inputs = release_check.current_inputs(root, course)
    return {"schema": 1, **inputs, "artifacts": {"model.blend": "x", "replay.py": "x", "index.html": "x", "lesson.mp4": "x"}}


class ReleaseCheckTest(unittest.TestCase):
    def test_engine_hashes_skip_pycache_and_pyc_like_studio_py(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_repo(tmp)
            inputs = release_check.current_inputs(root, "goblet")
            self.assertEqual(set(inputs["engine"]), {"page.py", "sub/film.py"})
            self.assertEqual(len(inputs["engine"]["page.py"]), 64)
            self.assertEqual(len(inputs["pipeline_sha256"]), 64)
            self.assertEqual(len(inputs["course_sha256"]), 64)

    def test_compare_reports_exactly_what_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_repo(tmp)
            receipt = receipt_for(root, "goblet")
            inputs = release_check.current_inputs(root, "goblet")
            self.assertTrue(release_check.compare(inputs, receipt)["matches"])

            (root / "courses/goblet/goblet.json").write_text('{"title": "高脚杯2"}', encoding="utf-8")
            diff = release_check.compare(release_check.current_inputs(root, "goblet"), receipt)
            self.assertFalse(diff["matches"])
            self.assertEqual(diff["changed"], {"course": True, "pipeline": False, "engine_added": [],
                                               "engine_removed": [], "engine_modified": []})

            receipt = receipt_for(root, "goblet")
            (root / "engine/page.py").write_text("page v2", encoding="utf-8")
            (root / "engine/new.py").write_text("new", encoding="utf-8")
            (root / "engine/sub/film.py").unlink()
            diff = release_check.compare(release_check.current_inputs(root, "goblet"), receipt)
            self.assertEqual(diff["changed"], {"course": False, "pipeline": False, "engine_added": ["new.py"],
                                               "engine_removed": ["sub/film.py"], "engine_modified": ["page.py"]})

            receipt = receipt_for(root, "goblet")
            (root / "studio.py").write_text("studio v2", encoding="utf-8")
            diff = release_check.compare(release_check.current_inputs(root, "goblet"), receipt)
            self.assertEqual(diff["changed"]["pipeline"], True)
            self.assertFalse(diff["matches"])

    def test_collect_prefers_online_index_then_local_release_then_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_repo(tmp)
            receipt = receipt_for(root, "goblet")

            # nothing built yet
            report = release_check.collect(root, "goblet")
            self.assertEqual(report["candidates"], [])
            self.assertIsNone(report["reusable"])

            # matching local build
            build_receipt = root / "build/goblet/output/goblet/build-inputs.json"
            build_receipt.parent.mkdir(parents=True)
            build_receipt.write_text(json.dumps(receipt), encoding="utf-8")

            # stale local release folder (older input)
            stale = root / "releases/goblet-V1"
            stale.mkdir(parents=True)
            old = dict(receipt, engine={**receipt["engine"], "page.py": "0" * 64})
            (stale / "build-inputs.json").write_text(json.dumps(old), encoding="utf-8")

            report = release_check.collect(root, "goblet")
            kinds = [(item["kind"], item["name"], item["matches"]) for item in report["candidates"]]
            self.assertEqual(kinds, [("build", "goblet", True), ("release", "goblet-V1", False)])
            self.assertIsNone(report["reusable"])  # a local build alone is not a distributable release

            # online index matching current inputs wins
            index = releases_index.empty_index()
            index["releases"].append({
                "course": "goblet", "version": "V1", "tag": "course-goblet-V1",
                "release_url": f"https://github.com/{REPO}/releases/tag/course-goblet-V1",
                "receipt": True,
                "inputs": {key: receipt[key] for key in ("course_sha256", "engine", "pipeline_sha256")},
                "files": {
                    "index.html": f"https://github.com/{REPO}/releases/download/course-goblet-V1/index.html",
                    "lesson.mp4": f"https://github.com/{REPO}/releases/download/course-goblet-V1/lesson.mp4",
                },
                "assets": {
                    "index.html": {"sha256": "a" * 64, "size": 1},
                    "lesson.mp4": {"sha256": "b" * 64, "size": 1},
                },
                "viewer": {"html": "index.html", "video": "lesson.mp4"},
            })
            releases_index.write_index(root / "releases.index.json", index)
            report = release_check.collect(root, "goblet")
            self.assertEqual(report["reusable"], "goblet-V1")

            # source changes: every candidate turns stale, listing the engine file
            (root / "engine/page.py").write_text("page v3", encoding="utf-8")
            report = release_check.collect(root, "goblet")
            self.assertIsNone(report["reusable"])
            for item in report["candidates"]:
                self.assertFalse(item["matches"])
                self.assertEqual(item["changed"]["engine_modified"], ["page.py"])

    def test_cli_json_text_strict_and_unknown_course(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_repo(tmp)
            (root / "releases/goblet-V1").mkdir(parents=True)
            (root / "releases/goblet-V1/build-inputs.json").write_text(
                json.dumps(receipt_for(root, "goblet")), encoding="utf-8")
            base = [sys.executable, str(SCRIPT), "--root", str(root)]

            text = subprocess.run([*base, "goblet"], capture_output=True, text=True)
            self.assertEqual(text.returncode, 0, text.stderr)
            self.assertIn("[本机发布 releases/] goblet-V1: 一致（无需重建，可直接复用）", text.stdout)
            self.assertIn("结论：可复用 goblet-V1", text.stdout)

            machine = subprocess.run([*base, "--json", "goblet"], capture_output=True, text=True)
            self.assertEqual(machine.returncode, 0, machine.stderr)
            payload = json.loads(machine.stdout)
            self.assertEqual(payload["reports"][0]["reusable"], "goblet-V1")

            ok = subprocess.run([*base, "--strict", "goblet"], capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0)
            (root / "studio.py").write_text("studio changed", encoding="utf-8")
            stale = subprocess.run([*base, "--strict", "goblet"], capture_output=True, text=True)
            self.assertEqual(stale.returncode, 1)
            self.assertIn("studio.py 变了", stale.stdout)

            unknown = subprocess.run([*base, "nope"], capture_output=True, text=True)
            self.assertEqual(unknown.returncode, 2)
            self.assertIn("unknown course", unknown.stderr)

    def test_cli_reports_invalid_course_manifest_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "courses").mkdir()
            (root / "courses/manifest.json").write_text(
                '{"schema": 1, "courses": ["missing"]}', encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("release_check: ", result.stderr)
            self.assertIn("missing course source", result.stderr)
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
