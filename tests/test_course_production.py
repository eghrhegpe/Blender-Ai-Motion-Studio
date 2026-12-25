# test-suite: unit order=11
"""Tests for the read-only incremental course-production planner."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import course_production  # noqa: E402
import release_check  # noqa: E402


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class CourseProductionPlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write(self.root / "studio.py", "# studio\n")
        write(self.root / "engine" / "mesh_ops.py", "# engine\n")
        catalog = {"courses": {"alpha": {}, "beta": {}, "hidden": {"hidden": True}}}
        write(self.root / "courses" / "catalog.json", json.dumps(catalog))
        for cid in ("alpha", "beta", "hidden"):
            write(self.root / f"courses/{cid}/{cid}.json", json.dumps({"title": cid}))

    def tearDown(self):
        self.tmp.cleanup()

    def index_entry(self, course, version):
        inputs = release_check.current_inputs(self.root, course)
        tag = f"course-{course}-{version}"
        return {
            "course": course, "version": version, "tag": tag,
            "release_url": f"https://github.com/o/r/releases/tag/{tag}",
            "receipt": True,
            "inputs": inputs,
            "files": {"index.html": f"https://github.com/o/r/releases/download/{tag}/index.html"},
        }

    def write_index(self, entries):
        write(self.root / "releases.index.json",
              json.dumps({"schema": 1, "releases": entries}, ensure_ascii=False))

    def test_matching_release_is_skipped_and_stale_course_gets_next_major(self):
        self.write_index([self.index_entry("alpha", "V2"), self.index_entry("beta", "V1")])
        # beta source diverges from its recorded release receipt; alpha stays reusable.
        write(self.root / "courses" / "beta" / "beta.json", json.dumps({"title": "beta", "edited": True}))
        result = course_production.plan(
            self.root,
            ["courses/alpha/alpha.json", "courses/beta/beta.json",
             "courses/hidden/hidden.json", "README.md"],
        )
        self.assertEqual(result["candidates"], ["alpha", "beta"])  # hidden excluded
        self.assertEqual(result["matrix"], [{"course": "beta", "version": "V2"}])
        self.assertEqual([item["course"] for item in result["skipped"]], ["alpha"])
        self.assertEqual(result["skipped"][0]["release"], "alpha-V2")

    def test_shared_engine_change_rebuilds_all_visible_courses_without_hidden(self):
        self.write_index([self.index_entry("alpha", "V1"), self.index_entry("beta", "V1")])
        write(self.root / "engine" / "mesh_ops.py", "# engine changed\n")
        result = course_production.plan(self.root, ["engine/mesh_ops.py"])
        self.assertTrue(result["impact"]["shared_production_changed"])
        self.assertEqual(result["candidates"], ["alpha", "beta"])
        self.assertEqual(result["matrix"], [
            {"course": "alpha", "version": "V2"},
            {"course": "beta", "version": "V2"},
        ])
        self.assertEqual(result["skipped"], [])

    def test_registered_procedural_source_is_site_only(self):
        write(self.root / "courses" / "proc" / "proc.json",
              json.dumps({"kind": "procedural", "title": "Recorded build"}))
        write(self.root / "courses" / "catalog.json",
              json.dumps({"courses": {"alpha": {}, "beta": {}, "hidden": {"hidden": True}, "proc": {}}}))
        result = course_production.plan(self.root, ["courses/proc/proc.json"])
        self.assertEqual(result["matrix"], [])
        self.assertTrue(result["impact"]["site_changed"])
        shared = course_production.plan(self.root, ["engine/mesh_ops.py"])
        self.assertNotIn("proc", shared["candidates"])

    def test_readme_only_produces_nothing(self):
        self.write_index([self.index_entry("alpha", "V1")])
        result = course_production.plan(self.root, ["README.md", "docs/SITE.md"])
        self.assertEqual(result["candidates"], [])
        self.assertEqual(result["matrix"], [])
        self.assertTrue(result["impact"]["site_changed"])

    def test_next_version_handles_minor_and_unsorted_versions(self):
        self.assertEqual(course_production.next_version([]), "V1")
        self.assertEqual(course_production.next_version(["V1", "V10", "V2.1"]), "V11")
        self.assertEqual(course_production.next_version(["V3.1"]), "V4")

    def test_github_output_emits_compact_matrix(self):
        import io
        import os
        from contextlib import redirect_stdout
        from unittest.mock import patch

        output = self.root / "gh-output.txt"
        summary = self.root / "gh-summary.md"
        args = ["--root", str(self.root), "--files", "courses/beta/beta.json",
                "--github-output", "--github-summary"]
        with patch.dict(os.environ, {"GITHUB_OUTPUT": str(output), "GITHUB_STEP_SUMMARY": str(summary)}), \
                redirect_stdout(io.StringIO()):
            rc = course_production.main(args)
        self.assertEqual(rc, 0)
        text = output.read_text(encoding="utf-8")
        self.assertIn('matrix={"include":[{"course":"beta","version":"V1"}]}', text)
        self.assertIn("count=1", text)
        self.assertIn("Courses to produce", summary.read_text(encoding="utf-8"))


    def test_first_release_pilot_never_upgrades_or_retries(self):
        import subprocess
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write_index([])
        write(self.root / "artifacts.index.json", '{"schema":1,"artifacts":[]}')
        self.assertEqual(course_production.plan_first_releases(self.root, ("alpha", "beta", "hidden"))["matrix"],
                         [{"course": "alpha", "version": "V1"}, {"course": "beta", "version": "V1"}])
        # A tag is a reservation: even a failed/incomplete release must not become V2.
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "--allow-empty", "-qm", "fixture"], check=True)
        subprocess.run(["git", "-C", str(self.root), "tag", "course-beta-V1"], check=True)
        self.write_index([self.index_entry("alpha", "V1")])
        write(self.root / "engine" / "mesh_ops.py", "# changed engine")
        result = course_production.plan_first_releases(self.root, ("alpha", "beta", "hidden"))
        self.assertEqual(result["matrix"], [])
        self.assertIn("manually", result["excluded"][1]["reason"])

    def test_first_release_pilot_respects_artifact_index_and_fails_closed(self):
        import subprocess
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write_index([])
        manifest = {"schema": 1, "artifacts": [{
            "course": "alpha", "version": "V1",
            "source": {"kind": "git-branch", "ref": "ci-artifacts", "path": "course-alpha-V1"},
            "assets": {name: {"size": 3, "sha256": "a" * 64} for name in ("index.html", "lesson.mp4")},
            "viewer": {"html": "index.html", "video": "lesson.mp4"},
        }]}
        write(self.root / "artifacts.index.json", json.dumps(manifest))
        result = course_production.plan_first_releases(self.root, ("alpha", "beta"))
        self.assertEqual(result["matrix"], [{"course": "beta", "version": "V1"}])
        write(self.root / "artifacts.index.json", "{}")
        with self.assertRaises(ValueError):
            course_production.plan_first_releases(self.root, ("alpha", "beta"))

    def test_first_release_pilot_excludes_procedural_and_fails_on_tag_query_error(self):
        import subprocess
        from unittest.mock import patch
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write_index([])
        write(self.root / "artifacts.index.json", '{"schema":1,"artifacts":[]}')
        write(self.root / "courses" / "alpha" / "alpha.json", '{"kind":"procedural"}')
        result = course_production.plan_first_releases(self.root, ("alpha", "beta"))
        self.assertEqual(result["matrix"], [{"course": "beta", "version": "V1"}])
        with patch.object(course_production.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "git")):
            with self.assertRaises(subprocess.CalledProcessError):
                course_production.plan_first_releases(self.root, ("alpha", "beta"))


class BatchWorkflowContractTest(unittest.TestCase):
    def test_batch_release_uses_one_workflow_with_bounded_matrix_and_one_pages_dispatch(self):
        path = ROOT / ".github/workflows/course-production.yml"
        self.assertTrue(path.is_file(), "batch release workflow is missing")
        self.assertFalse((ROOT / ".github/workflows/course-batch-release.yml").exists(),
                         "batch release must live in the single Course production workflow entry")
        text = path.read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("schedule:", text)
        self.assertIn("--first-release-pilot", text)
        self.assertIn("github.event_name == 'schedule'", text)
        self.assertIn('"batch-release-*"', text)
        self.assertIn("max-parallel: 2", text)
        self.assertIn("uses: ./.github/workflows/course-release.yml", text)
        self.assertIn('dispatch_pages: "false"', text)
        self.assertIn("Publish finished courses incrementally", text)
        self.assertIn("contents/releases.index.json?ref=master", text)
        self.assertIn("needs.rolling-pages.result != 'success'", text)
        self.assertEqual(text.count("actions/workflows/pages.yml/dispatches"), 2)
        self.assertNotIn("gh workflow run course-release.yml", text)

    def test_rolling_pages_dispatch_accepts_204_but_get_remains_strict(self):
        # Execute the actual inline Python helper without launching CI or making
        # a request. The server's dispatch success has no JSON response body.
        import ast
        import io
        import textwrap
        import urllib.request
        from unittest.mock import patch

        text = (ROOT / ".github/workflows/course-production.yml").read_text(encoding="utf-8")
        rolling = text.split("\n  rolling-pages:", 1)[1].split("\n  refresh-pages:", 1)[0]
        code = textwrap.dedent(rolling.split("python3 - <<'PY'\n", 1)[1].split("\n          PY", 1)[0])
        nodes = [node for node in ast.parse(code).body
                 if isinstance(node, ast.FunctionDef) and node.name in ("api", "dispatch_pages")]
        self.assertEqual(len(nodes), 2)
        ns = {"json": json, "urllib": urllib, "headers": {}, "repo": "owner/repo"}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "rolling-pages", "exec"), ns)

        def response(status, body):
            stream = io.BytesIO(body)
            stream.status = status
            return stream

        with patch("urllib.request.urlopen", return_value=response(204, b"")) as call:
            self.assertIsNone(ns["dispatch_pages"]())
            req = call.call_args.args[0]
            self.assertEqual(req.get_method(), "POST")
            self.assertEqual(req.full_url, "https://api.github.com/repos/owner/repo/actions/workflows/pages.yml/dispatches")
            self.assertEqual(json.loads(req.data), {"ref": "master"})
        with patch("urllib.request.urlopen", return_value=response(200, b'{"sha":"ok"}')):
            self.assertEqual(ns["api"]("/manifest"), {"sha": "ok"})
        for status, body in ((204, b""), (200, b""), (200, b"not-json")):
            with self.subTest(status=status, body=body):
                with patch("urllib.request.urlopen", return_value=response(status, body)):
                    with self.assertRaises(json.JSONDecodeError):
                        ns["api"]("/manifest")

    def test_reusable_release_can_defer_pages_dispatch_to_batch_coordinator(self):
        text = (ROOT / ".github/workflows/course-release.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_call:", text)
        self.assertIn("dispatch_pages:", text)
        self.assertIn("inputs.dispatch_pages != 'false'", text)
        self.assertIn("inputs.course == ''", text)


if __name__ == "__main__":
    unittest.main()