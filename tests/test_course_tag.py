# test-suite: unit order=8
"""Contract tests for course_tag.py: strict tag syntax, commit ancestry and course source."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import course_tag  # noqa: E402

SCRIPT = SCRIPTS / "course_tag.py"


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def make_repo(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-b", "master")
    git(root, "config", "user.name", "Test Bot")
    git(root, "config", "user.email", "test@example.invalid")
    source = root / "courses/goblet/goblet.json"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text('{"id": "goblet"}\n', encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-m", "add goblet")
    return git(root, "rev-parse", "HEAD")


class ParseTagTest(unittest.TestCase):
    def test_accepts_course_and_version_shapes(self):
        self.assertEqual(course_tag.parse_tag("course-goblet-V3"),
                         {"tag": "course-goblet-V3", "course": "goblet", "version": "V3"})
        self.assertEqual(course_tag.parse_tag("course-tshirt-d-V2.1"),
                         {"tag": "course-tshirt-d-V2.1", "course": "tshirt-d", "version": "V2.1"})
        self.assertEqual(course_tag.parse_tag("course-goblet-V10")["version"], "V10")
        self.assertEqual(course_tag.parse_tag("course-goblet_cavity-V1")["course"], "goblet_cavity")

    def test_rejects_non_release_tag_forms(self):
        for bad in [
            "", "v3", "release-goblet-V3", "course-goblet", "course-goblet-latest",
            "course-goblet-V3-test", "course-goblet-v3", "course--V1",
            "course-go--blet-V1", "course-goblet-V", "course-goblet-V3.0.0.0-bad",
        ]:
            with self.subTest(tag=bad):
                with self.assertRaises(ValueError):
                    course_tag.parse_tag(bad)

    def test_cli_parse_json_reports_ok_or_error_with_exit_code(self):
        ok = subprocess.run([sys.executable, str(SCRIPT), "parse", "course-bow-V2", "--json"],
                            capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        payload = json.loads(ok.stdout)
        self.assertEqual(payload, {"ok": True, "tag": "course-bow-V2", "course": "bow", "version": "V2"})
        bad = subprocess.run([sys.executable, str(SCRIPT), "parse", "course-bow-latest", "--json"],
                             capture_output=True, text=True)
        self.assertEqual(bad.returncode, 1)
        self.assertFalse(json.loads(bad.stdout)["ok"])


class ValidateTagTest(unittest.TestCase):
    def test_validates_annotated_tag_on_master_with_course_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            head = make_repo(root)
            git(root, "tag", "-a", "course-goblet-V3", "-m", "Release goblet V3")
            info = course_tag.validate_tag("course-goblet-V3", root, master_ref="master",
                                           require_annotated=True)
            self.assertEqual(info["course"], "goblet")
            self.assertEqual(info["version"], "V3")
            self.assertEqual(info["source_commit"], head)
            self.assertEqual(info["tag_type"], "tag")
            self.assertEqual(info["course_source"], "courses/goblet/goblet.json")

    def test_explicit_commit_requires_existing_tag_to_point_to_same_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            first = make_repo(root)
            for annotated in (True, False):
                tag = f"course-goblet-V{1 if annotated else 2}"
                args = ("-a", tag, "-m", "Release") if annotated else (tag,)
                git(root, "tag", *args)

            git(root, "commit", "--allow-empty", "-m", "New master commit")
            head = git(root, "rev-parse", "HEAD")
            for tag in ("course-goblet-V1", "course-goblet-V2"):
                with self.subTest(tag=tag):
                    info = course_tag.validate_tag(tag, root, master_ref="master", commit=first)
                    self.assertEqual(info["source_commit"], first)
                    with self.assertRaisesRegex(ValueError, "does not match requested source commit"):
                        course_tag.validate_tag(tag, root, master_ref="master", commit=head)

            absent = course_tag.validate_tag("course-goblet-V3", root, master_ref="master",
                                             commit=head)
            self.assertEqual(absent["source_commit"], head)
            self.assertIsNone(absent["tag_type"])

    def test_rejects_missing_course_source_and_non_master_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            head = make_repo(root)
            git(root, "tag", "-a", "course-chair-V1", "-m", "wrong course")
            with self.assertRaisesRegex(ValueError, "does not contain course source"):
                course_tag.validate_tag("course-chair-V1", root, master_ref="master")
            git(root, "checkout", "-b", "feature")
            (root / "notes.txt").write_text("feature\n", encoding="utf-8")
            git(root, "add", ".")
            git(root, "commit", "-m", "feature commit")
            feature = git(root, "rev-parse", "HEAD")
            git(root, "tag", "-a", "course-goblet-V4", "-m", "feature tag")
            with self.assertRaisesRegex(ValueError, "not in the history"):
                course_tag.validate_tag("course-goblet-V4", root, master_ref="master")
            info = course_tag.validate_tag("course-goblet-V4", root, master_ref="master",
                                           require_master=False, commit=feature)
            self.assertEqual(info["source_commit"], feature)

    def test_rejects_lightweight_tags_when_annotated_required_and_cli_validate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            head = make_repo(root)
            git(root, "tag", "course-goblet-V5")
            with self.assertRaisesRegex(ValueError, "annotated tag"):
                course_tag.validate_tag("course-goblet-V5", root, master_ref="master",
                                        require_annotated=True)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "validate", "course-goblet-V5",
                 "--root", str(root), "--master-ref", "master", "--require-annotated", "--json"],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("annotated tag", json.loads(result.stdout)["error"])
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "validate", "course-goblet-V5",
                 "--root", str(root), "--master-ref", "master", "--json"],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["source_commit"], head)


if __name__ == "__main__":
    unittest.main()