# test-suite: unit order=10
"""Tests for change-impact classification (course production vs site vs fast gate)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import course_impact  # noqa: E402

SCRIPT = ROOT / "scripts" / "course_impact.py"


class ImpactTest(unittest.TestCase):
    def test_parent_segment_cannot_hide_shared_engine_change(self):
        report = course_impact.classify(
            ROOT, ["courses/../engine/mesh_ops.py"]
        )
        self.assertEqual(report["changed"], ["engine/mesh_ops.py"])
        self.assertTrue(report["shared_production_changed"])
        self.assertEqual(report["production_courses"], sorted(self.courses))

    def test_windows_separators_are_normalized_for_production_and_site(self):
        report = course_impact.classify(
            ROOT, [".\\courses\\goblet\\goblet.json", ".\\docs\\SITE.md"]
        )
        self.assertEqual(report["changed"], ["courses/goblet/goblet.json", "docs/SITE.md"])
        self.assertEqual(report["production_courses"], ["goblet"])
        self.assertEqual(report["site_files"], ["courses/goblet/goblet.json", "docs/SITE.md"])

    def test_hidden_directory_keeps_its_leading_dot(self):
        report = course_impact.classify(ROOT, [r".\.github\README.md", ".github/README.md"])
        self.assertEqual(report["site_files"], [".github/README.md"])
        self.assertFalse(report["fast_only"])

    def test_git_diff_keeps_unicode_site_and_engine_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            def git(*args):
                return subprocess.check_output(["git", "-C", tmp, *args]).strip().decode()

            git("init", "-q")
            base = git("write-tree")
            paths = ["docs/课程 说明.md", "engine/模型.py"]
            for name in paths:
                path = Path(tmp) / name
                path.parent.mkdir()
                path.write_bytes(b"sample")
            git("add", ".")
            changed = course_impact.changed_between(tmp, base, git("write-tree"))
            self.assertEqual(changed, paths)
            report = course_impact.classify(ROOT, changed)
            self.assertTrue(report["shared_production_changed"])
            self.assertEqual(report["site_files"], paths[:1])

    def setUp(self):
        self.courses = course_impact.course_sources(ROOT)
        self.hidden = course_impact.hidden_courses(ROOT)

    def test_docs_only_requires_site_rebuild_not_production(self):
        report = course_impact.classify(ROOT, ["README.md", "docs/SITE.md"])
        self.assertEqual(report["production_courses"], [])
        self.assertTrue(report["site_changed"])
        self.assertFalse(report["fast_only"])

    def test_course_gate_registration_is_not_a_site_or_production_input(self):
        report = course_impact.classify(ROOT, ["courses/chair/course-gate.json"])
        self.assertFalse(report["site_changed"])
        self.assertEqual(report["production_courses"], [])
        self.assertFalse(report["fast_only"])
        self.assertEqual(report["course_gate_files"], ["courses/chair/course-gate.json"])
        self.assertIn("Fast CI does not execute Blender gates", course_impact.render_summary(report))


    def test_media_frame_cursor_is_presentation_only(self):
        for path in ("scripts/media_frame_cursor.js", "scripts/arachne_full_player.js",
                     "scripts/arachne_full_player.py", "tools/build_procedural_player.py",
                     "tools/procedural_player_template.html"):
            with self.subTest(path=path):
                report = course_impact.classify(ROOT, [path])
                self.assertTrue(report["site_changed"])
                self.assertEqual(report["production_courses"], [])

    def test_course_projects_changes_do_not_rebuild_course_video(self):
        for path in ("courses/goblet/projects.json", "scripts/course_projects.py"):
            report = course_impact.classify(ROOT, [path])
            self.assertTrue(report["site_changed"])
            self.assertEqual(report["production_courses"], [])

    def test_markdown_renderer_only_affects_site(self):
        for path in ("scripts/site_markdown.py", "scripts/site_home.py",
                     "scripts/site_styles.py", "scripts/site_common.py"):
            with self.subTest(path=path):
                report = course_impact.classify(ROOT, [path])
                self.assertTrue(report["site_changed"])
                self.assertEqual(report["production_courses"], [])

    def test_catalog_sidecar_changes_site_not_blender_production(self):
        report = course_impact.classify(ROOT, ["courses/goblet/catalog-entry.json"])
        self.assertTrue(report["site_changed"])
        self.assertEqual(report["production_courses"], [])

    def test_single_course_source_only_bluilds_that_course(self):
        report = course_impact.classify(ROOT, ["courses/goblet/goblet.json"])
        self.assertEqual(report["production_courses"], ["goblet"])
        self.assertEqual(report["visible_production_courses"], ["goblet"])
        self.assertTrue(report["site_changed"])
        self.assertFalse(report["shared_production_changed"])

    def test_shared_engine_change_affects_all_courses_not_site_by_default(self):
        report = course_impact.classify(ROOT, ["engine/mesh_ops.py"])
        self.assertEqual(report["production_courses"], sorted(self.courses))
        self.assertTrue(report["shared_production_changed"])
        self.assertFalse(report["site_changed"])
        self.assertFalse(report["fast_only"])

    def test_split_player_inputs_are_also_live_site_inputs(self):
        for path in ("engine/viewer_shell.py", "engine/viewer_split.py",
                     "engine/viewer.css", "engine/viewer.js", "engine/playback.js",
                     "scripts/split_viewer.py", "scripts/course_artifacts.py"):
            with self.subTest(path=path):
                self.assertTrue(course_impact.classify(ROOT, [path])["site_changed"])


    def test_site_only_manifest_change_does_not_rebuild_courses(self):
        # engine/** is part of build_identity's engine_sha256, so theme file changes do
        # affect production identity; pure site manifests do not.
        report = course_impact.classify(ROOT, ["site.json", "artifacts.index.json"])
        self.assertEqual(report["production_courses"], [])
        self.assertTrue(report["site_changed"])

    def test_engine_theme_change_counts_as_shared_production_input(self):
        report = course_impact.classify(ROOT, ["engine/themes/studio.json"])
        self.assertEqual(report["production_courses"], sorted(self.courses))
        self.assertTrue(report["site_changed"])

    def test_unrelated_code_change_is_fast_gate_only(self):
        report = course_impact.classify(ROOT, ["tests/test_site_build.py", "tools/audit_site_dedup.py"])
        self.assertEqual(report["production_courses"], [])
        self.assertFalse(report["site_changed"])
        self.assertTrue(report["fast_only"])

    def test_hidden_courses_are_reported_separately(self):
        report = course_impact.classify(ROOT, ["engine/mesh_ops.py"])
        self.assertEqual(set(report["hidden_production_courses"]), set(self.hidden))
        self.assertFalse(set(report["visible_production_courses"]) & self.hidden)
        self.assertEqual(
            sorted(report["visible_production_courses"] + report["hidden_production_courses"]),
            sorted(report["production_courses"]),
        )

    def test_cli_files_json_and_github_summary(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--files", "courses/lamp/lamp.json", "--json"],
            capture_output=True, text=True, check=True,
        )
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["production_courses"], ["lamp"])
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary.md"
            env = {**os.environ, "GITHUB_STEP_SUMMARY": str(summary)}
            subprocess.run(
                [sys.executable, str(SCRIPT), "--files", "README.md", "--github-summary"],
                capture_output=True, text=True, check=True, env=env,
            )
            text = summary.read_text(encoding="utf-8")
            self.assertIn("## Course production impact", text)
            self.assertIn("Site rebuild needed: yes", text)


if __name__ == "__main__":
    unittest.main()
