# test-suite: unit order=11
"""Exercise the real release tag step against a local bare remote."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/course-release.yml"
TAG = "course-goblet-V5"
TAG_REF = f"refs/tags/{TAG}"


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=True,
    ).stdout.strip()


def pinned_script():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    step = re.search(
        r"(?ms)^      - name: PINNED[^\n]*\n(.*?)(?=^      - name:|\Z)", workflow,
    )
    if step is None:
        raise AssertionError("Course release has no provenance pinning step")
    match = re.search(r"(?m)^        run: \|[+-]?\n", step[1])
    if match is None:
        raise AssertionError("Tag pinning step has no inline Bash script")
    lines = step[1][match.end():].splitlines()
    script = []
    for line in lines:
        if line and not line.startswith("          "):
            break
        script.append(line[10:])
    return "\n".join(script) + "\n"


@unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "needs Git and Bash")
class CourseReleaseTagWorkflowTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "work"
        self.root.mkdir()
        self.remote = Path(temp.name) / "origin.git"
        git(self.root, "init", "--initial-branch=master")
        git(self.root, "config", "user.name", "Workflow Fixture")
        git(self.root, "config", "user.email", "workflow@example.invalid")
        git(self.root, "commit", "--allow-empty", "-m", "built course source")
        self.source = git(self.root, "rev-parse", "HEAD")
        git(self.root, "commit", "--allow-empty", "-m", "master advanced during build")
        self.new_tip = git(self.root, "rev-parse", "HEAD")
        git(self.root, "init", "--bare", str(self.remote))
        git(self.root, "remote", "add", "origin", str(self.remote))
        git(self.root, "push", "origin", "master")

    def pin(self, existing_release=False, *, event="workflow_dispatch", ref_name="master"):
        return subprocess.run(
            ["bash", "-s"], cwd=self.root, input=pinned_script(),
            env={**os.environ, "TAG": TAG, "COURSE": "goblet", "VERSION": "V5",
                 "SOURCE_COMMIT": self.source, "GITHUB_EVENT_NAME": event,
                 "GITHUB_REF_NAME": ref_name,
                 "EXISTING_RELEASE": "true" if existing_release else "false"},
            capture_output=True, text=True,
        )

    def make_remote_tag(self, commit, *, annotated):
        mode = ["-a", "-m", "existing release tag"] if annotated else []
        git(self.root, "tag", *mode, TAG, commit)
        git(self.root, "push", "origin", TAG_REF)

    def assert_pin_succeeds(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(git(self.remote, "rev-parse", f"{TAG_REF}^{{commit}}"), self.source)

    def test_missing_tag_is_annotated_and_pins_source_not_master(self):
        self.assert_pin_succeeds(self.pin())
        self.assertEqual(git(self.remote, "cat-file", "-t", TAG_REF), "tag")
        self.assertEqual(git(self.remote, "rev-parse", "refs/heads/master"), self.new_tip)

    def test_batch_push_does_not_recreate_missing_precreated_tag(self):
        result = self.pin(event="push", ref_name="batch-release-base")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(git(self.remote, "tag", "--list", TAG), "")

    def test_course_tag_push_does_not_recreate_deleted_tag(self):
        result = self.pin(event="push", ref_name=TAG)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(git(self.remote, "tag", "--list", TAG), "")

    def test_remote_query_error_does_not_create_a_local_tag(self):
        git(self.root, "remote", "set-url", "origin", str(self.root / "missing-remote"))
        result = self.pin()
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(git(self.root, "tag", "--list", TAG), "")

    def test_matching_annotated_tag_is_reused_unchanged(self):
        self.make_remote_tag(self.source, annotated=True)
        old_tag = git(self.remote, "rev-parse", TAG_REF)
        self.assert_pin_succeeds(self.pin(existing_release=True))
        self.assertEqual(git(self.remote, "rev-parse", TAG_REF), old_tag)

    def test_matching_legacy_lightweight_tag_is_reused(self):
        self.make_remote_tag(self.source, annotated=False)
        self.assert_pin_succeeds(self.pin(existing_release=True))
        self.assertEqual(git(self.remote, "cat-file", "-t", TAG_REF), "commit")

    def test_wrong_annotated_tag_rejects_without_overwrite(self):
        self.make_remote_tag(self.new_tip, annotated=True)
        old_tag = git(self.remote, "rev-parse", TAG_REF)
        result = self.pin()
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(git(self.remote, "rev-parse", TAG_REF), old_tag)

    def test_existing_release_with_no_tag_rejects_without_fabricating_tag(self):
        result = self.pin(existing_release=True)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(git(self.remote, "tag", "--list", TAG), "")


class CourseReleaseWorkflowOrderTest(unittest.TestCase):
    def test_failed_build_preserves_only_diagnostic_logs(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        diagnostic = workflow[workflow.index("- name: DIAGNOSTIC"):]
        self.assertIn("if: failure()", diagnostic)
        self.assertIn("uses: actions/upload-artifact@v4", diagnostic)
        self.assertIn("retention-days: 3", diagnostic)
        self.assertIn("if-no-files-found: ignore", diagnostic)
        self.assertEqual(re.findall(r"(?m)^ +build/.*$", diagnostic), [
            "            build/${{ env.COURSE }}/runs/*/studio-error.log",
            "            build/${{ env.COURSE }}/studio-error.log",
        ])
        self.assertNotIn("gh release", diagnostic)

    def test_verified_build_is_pinned_before_upload(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        checked = workflow.index("- name: VERIFIED")
        pinned = workflow.index("- name: PINNED")
        published = workflow.index("- name: PUBLISHED")
        self.assertLess(checked, pinned)
        self.assertLess(pinned, published)
        upload = workflow[published:workflow.index("- name: REGISTERED", published)]
        self.assertIn("--verify-tag", upload)
        self.assertRegex(workflow, r"(?m)^          ref: \$\{\{ needs\.prepare\.outputs\.source_commit \}\}$")
        self.assertRegex(workflow, r"(?m)^      source_commit:\s*$")


if __name__ == "__main__":
    unittest.main()
