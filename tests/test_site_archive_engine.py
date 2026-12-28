# test-suite: unit
"""An engine badge describes bound source evidence, not optional media readiness."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from scripts import site_build
from engine.procedural_contract import load_bound

ROOT = Path(__file__).resolve().parents[1]
ARCHIVES = ("n22-native-espresso", "n23-native-lamp", "n24-native-radio", "n25-native-fan")


class SiteArchiveEngineTests(unittest.TestCase):
    def test_actual_archive_sources_and_legacy_controls(self):
        for slug in ARCHIVES:
            with self.subTest(slug=slug):
                self.assertEqual(site_build.course_info(ROOT, slug)["engine"], "arachne")
        # Existing direct native-authoring scripts and Blender's procedural
        # quarry retain their previous lightweight classification.
        for slug in ("n26-native-boots", "n28-native-sailor"):
            with self.subTest(slug=slug):
                self.assertEqual(site_build.course_info(ROOT, slug)["engine"], "arachne")
        self.assertEqual(site_build.course_info(ROOT, "quarry-procedural")["engine"], "blender")

    def test_corrupt_local_movie_does_not_change_source_classification(self):
        slug = ARCHIVES[0]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / "courses" / slug
            shutil.copytree(ROOT / "courses" / slug, target)
            course = target / f"{slug}.json"
            movie = root / "build" / slug / "output" / slug / "lesson.mp4"
            movie.parent.mkdir(parents=True)
            movie.write_bytes(b"not the registered movie")
            with self.assertRaisesRegex(ValueError, "film evidence"):
                load_bound(course)
            bound = load_bound(course, source_only=True)
            self.assertFalse(bound["media_verified"])
            self.assertFalse(bound["media_metrics_verified"])
            self.assertIsNone(bound["media_path"])
            self.assertEqual(site_build.course_info(root, slug)["engine"], "arachne")
            with self.assertRaisesRegex(ValueError, "incompatible"):
                load_bound(course, source_only=True, require_media=True)
            with self.assertRaisesRegex(ValueError, "incompatible"):
                load_bound(course, source_only=True, media_path=movie)
            original = course.read_bytes()
            forged = json.loads(original)
            forged["evidence"]["film"]["file"] = "../unexpected.mp4"
            course.write_text(json.dumps(forged), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "film evidence file path"):
                load_bound(course, source_only=True)
            course.write_bytes(original)
            # Source-only still checks containment of the declared movie path.
            movie.unlink()
            try:
                movie.symlink_to(root.parent / "outside-archive-source.mp4")
            except OSError:
                pass  # Windows may disallow symlinks.
            else:
                with self.assertRaisesRegex(ValueError, "escapes repository"):
                    load_bound(course, source_only=True)
                movie.unlink()
            # True source corruption fails closed and cannot be hidden by a
            # valid script or the presence/absence of a movie.
            report = target / "checkpoint-comparison.json"
            report.write_bytes(report.read_bytes()+b"\n")
            self.assertIsNone(site_build.course_info(root, slug)["engine"])

    def test_archive_script_marker_cannot_override_missing_proof(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            path = root / "claimed.py"
            path.write_text("# Arachne, native_studio\ndef archived_recipe():\n    return []\n")
            self.assertEqual(site_build.procedural_engine(root, "claimed.py"), "arachne")
            self.assertIsNone(site_build.procedural_engine(root, "claimed.py",
                                           source_entry="archived_recipe", course_file=root/"missing.json"))
