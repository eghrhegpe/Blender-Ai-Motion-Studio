"""Workflow contract tests: runner, cache key, manifests and build arguments.

These read the workflow files themselves (no second hand-maintained registry):
runner placement is a runtime fact of the YAML, and the Pages cache key / build
arguments must stay aligned with the manifests they actually consume.
"""
import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def read(name):
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def runs_on_values(text):
    return [line.split("runs-on:", 1)[1].strip() for line in text.splitlines()
            if "runs-on:" in line]


def line_with(text, needle):
    matches = [line.strip() for line in text.splitlines()
               if needle in line and not line.lstrip().startswith("#")]
    if not matches:
        raise AssertionError(f"expected a line containing {needle!r}")
    return matches


def one_line_with(text, needle):
    matches = line_with(text, needle)
    if len(matches) != 1:
        raise AssertionError(f"expected exactly one line containing {needle!r}, got {len(matches)}")
    return matches[0]


class PagesWorkflowContractTest(unittest.TestCase):
    def setUp(self):
        self.text = read("pages.yml")

    def test_pages_runs_on_github_hosted_ubuntu_and_deploys_site(self):
        values = runs_on_values(self.text)
        self.assertTrue(values)
        self.assertEqual(set(values), {"ubuntu-latest"})
        self.assertNotIn("self-hosted", self.text)
        self.assertIn("actions/upload-pages-artifact@v3", self.text)
        self.assertIn("actions/deploy-pages@v4", self.text)
        self.assertIn("path: _site", self.text)

    def test_pages_cache_key_uses_only_artifacts_index(self):
        cache_lines = line_with(self.text, "pages-course-assets-v1-")
        self.assertTrue(any("${{ hashFiles('artifacts.index.json') }}" in line for line in cache_lines))
        for line in cache_lines:
            self.assertNotIn("releases.index.json", line)

    def test_pages_stages_artifacts_and_fetches_release_assets_separately(self):
        self.assertIn("course_artifacts.py stage --manifest artifacts.index.json", self.text)
        self.assertIn("course_artifacts.py verify --manifest artifacts.index.json", self.text)
        self.assertIn("play_mirror.py --index releases.index.json --assets-dir release-assets --fetch",
                      self.text)

    def test_pages_builds_public_site_without_local_releases(self):
        build_line = one_line_with(self.text, "scripts/site_build.py")
        self.assertIn("--no-releases", build_line)
        self.assertIn("--release-assets release-assets", build_line)
        self.assertNotIn("--root", build_line)

    def test_pages_runs_site_and_workflow_contract_tests(self):
        for script in ("tests/test_docs.py", "tests/test_repo_layout.py",
                       "tests/test_releases_index.py", "tests/test_play_mirror.py",
                       "tests/test_course_artifacts.py", "tests/test_site_build.py",
                       "tests/test_workflow_contracts.py"):
            self.assertIn(script, self.text)


class CourseReleaseWorkflowContractTest(unittest.TestCase):
    def setUp(self):
        self.text = read("course-release.yml")

    def test_formal_release_builds_on_hosted_ubuntu(self):
        values = runs_on_values(self.text)
        self.assertIn("ubuntu-24.04", values)
        self.assertFalse(any("self-hosted" in value for value in values))

    def test_tag_trigger_and_idempotent_release_registration(self):
        self.assertIn('"course-*-V*"', self.text)
        self.assertIn("gh release create", self.text)
        self.assertIn("scripts/releases_index.py add", self.text)
        self.assertIn("scripts/course_tag.py validate", self.text)

    def test_build_resume_uses_build_id_and_actions_cache_not_disk(self):
        cache_lines = line_with(self.text, "course-release-state-v1-")
        self.assertGreaterEqual(len(cache_lines), 2)
        for cache_key in cache_lines:
            self.assertIn("${{ steps.identity.outputs.build_id }}", cache_key)
        self.assertIn("actions/cache/restore@v4", self.text)
        self.assertIn("actions/cache/save@v4", self.text)
        self.assertIn("scripts/build_identity.py reuse", self.text)
        self.assertIn("clean: false", self.text)
        # cross-run state must be restored from cache, not assumed from a persistent host disk
        self.assertIn("steps.state_cache.outputs.cache-hit != 'true'", self.text)

    def test_release_build_uses_xvfb_and_stamps_identity(self):
        self.assertIn("xvfb-run -a", self.text)
        self.assertIn("python3 studio.py build \"$COURSE\"", self.text)
        self.assertIn("python3 studio.py pack \"$COURSE\"", self.text)
        self.assertIn("scripts/build_identity.py stamp", self.text)
        self.assertIn("scripts/build_identity.py verify", self.text)

    def test_release_assets_and_dispatches_pages(self):
        self.assertIn("releases/$COURSE-$VERSION", self.text)
        self.assertIn("pages.yml/dispatches", self.text)


class CourseArtifactsWorkflowContractTest(unittest.TestCase):
    def setUp(self):
        self.text = read("course-artifacts.yml")

    def test_online_artifacts_uses_self_hosted_runner_and_no_release(self):
        values = runs_on_values(self.text)
        self.assertEqual(values, ["[self-hosted, linux]"])
        self.assertIn("workflow_dispatch:", self.text)
        self.assertNotIn("gh release create", self.text)
        self.assertNotIn("releases.index.json", self.text)

    def test_online_artifacts_publishes_ci_branch_and_records_manifest(self):
        self.assertIn("ci-artifacts", self.text)
        self.assertIn("scripts/course_artifacts.py record", self.text)
        self.assertIn("artifacts.index.json", self.text)
        self.assertIn("python3 studio.py build \"$COURSE\"", self.text)


class CiWorkflowContractTest(unittest.TestCase):
    def test_fast_gate_is_hosted_and_runs_fast_suite(self):
        text = read("ci.yml")
        self.assertEqual(set(runs_on_values(text)), {"ubuntu-latest"})
        self.assertIn("python run_tests.py --fast", text)
        self.assertIn("fetch-depth: 0", text)
        self.assertIn("scripts/course_impact.py", text)
        self.assertIn("--github-summary", text)


if __name__ == "__main__":
    unittest.main()