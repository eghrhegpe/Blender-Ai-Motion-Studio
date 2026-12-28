# test-suite: unit
"""Standalone negative controls for tests/runner/cache.py key soundness.

The fixtures live in a temporary directory, use an explicit manifest (no git
subprocess), and never touch the network.  Each positive control asserts that a
relevant change invalidates the key; the unrelated-file control asserts that
irrelevant changes do not poison the key.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.runner import cache


class CacheControlTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix=".cache-controls-")
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(cache._parse_imports_cached.cache_clear)
        self.addCleanup(cache._read_cached.cache_clear)
        cache._read_cached.cache_clear()
        cache._parse_imports_cached.cache_clear()
        self.root = Path(self._tmp.name) / "repo"
        self.root.mkdir()
        self.cache_env = {cache.ENV_DIR: str(Path(self._tmp.name) / "cache")}
        self.env = {"PATH": os.environ.get("PATH", ""), **self.cache_env}
        self.write("tests/test_alpha.py", "import unittest\nVALUE = 1\n")

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def manifest(self):
        paths = [p.relative_to(self.root).as_posix()
                 for p in self.root.rglob("*") if p.is_file()]
        return sorted(paths)

    def key_for(self, module="tests.test_alpha", env=None, label=None, command=None,
                blender=None, blender_version="not-probed"):
        label = label or f"unit tests::{module}"
        command = command or [sys.executable, "-m", "unittest", module]
        return cache.build_key(
            label, command, self.root, manifest=self.manifest(), env=env or self.env,
            blender=blender, blender_version=blender_version)

    def test_split_resource_paths_and_course_registries(self):
        cases = (
            ('ROOT / "docs" / "media" / "data.json"', "docs/media/data.json"),
            ("ROOT / 'workbench' / 'probe.py'", "workbench/probe.py"),
            ('ROOT / "courses" / "catalog.json"', "courses/catalog.json"),
            ('ROOT / "courses/projects.json"', "courses/projects.json"),
            ('ROOT / "courses/paths.json"', "courses/paths.json"),
        )
        for expression, rel in cases:
            with self.subTest(rel=rel):
                self.write("tests/test_alpha.py", "INPUT = " + expression)
                self.write(rel, "old")
                before = self.key_for()
                self.write(rel, "new")
                self.assertNotEqual(before["key"], self.key_for()["key"])
                self.assertIn(rel, before["dependencies"])

    def test_reviewed_resource_unit_keeps_fixed_inputs(self):
        resources = ("docs/media/evidence/demo/data.json", "docs/demo.md",
                     "workbench/r-experiments/probe.py", "courses/demo/demo.json")
        self.write("tests/test_alpha.py", "INPUTS = " + repr(resources))
        for rel in (*resources, "docs/media/evidence/demo/view.png", "scripts/other.py"):
            self.write(rel, "old")
        closure = cache._closure(["tests/test_alpha.py"], self.root, self.manifest())
        digest = cache._closure_digest(self.root, closure)
        with patch.dict(cache._REVIEWED_UNITS, {"tests.test_alpha": digest}):
            before = self.key_for()
            self.assertIsNotNone(before["key"])
            self.write("scripts/other.py", "new")
            self.assertEqual(before["key"], self.key_for()["key"])
            # The image is a sibling of the JSON, not a literal in the source.
            for rel in (*resources, "docs/media/evidence/demo/view.png"):
                with self.subTest(rel=rel):
                    self.assertIn(rel, before["dependencies"])
                    self.write(rel, "new")
                    self.assertNotEqual(before["key"], self.key_for()["key"])
                    self.write(rel, "old")

    def test_reviewed_unit_keeps_runner_scripts_and_falls_back_on_drift(self):
        self.write("run_tests.py", "from scripts import gates\n")
        self.write("scripts/gates.py", "from scripts import helper\n")
        self.write("scripts/helper.py", "VALUE = 1\n")
        self.write("scripts/child.py", "VALUE = 1\n")
        self.write("tests/test_alpha.py", "import tests.local\n")
        self.write("tests/local.py", "VALUE = 1\n")
        closure = cache._closure(["tests/test_alpha.py"], self.root, self.manifest())
        digest = cache._closure_digest(self.root, closure)
        with patch.dict(cache._REVIEWED_UNITS, {"tests.test_alpha": digest}):
            before = self.key_for()
            self.assertNotIn("scripts/child.py", before["dependencies"])
            self.write("scripts/child.py", "VALUE = 2\n")
            self.assertEqual(before["key"], self.key_for()["key"])
            self.write("scripts/helper.py", "VALUE = 2\n")
            self.assertNotEqual(before["key"], self.key_for()["key"])
            self.assertIn("scripts/child.py", self.key_for(label="site unit tests")["dependencies"])
            for source in (
                "from scripts import child",
                "import subprocess, sys\nsubprocess.run([sys.executable, 'scripts/child.py'])",
                "from pathlib import Path\n(Path('scripts') / ('chi' + 'ld.py')).read_text()",
                "VALUE = 2",  # Even a harmless edit requires fresh review.
            ):
                with self.subTest(source=source):
                    self.write("tests/local.py", source + "\n")
                    self.write("scripts/child.py", "VALUE = 1\n")
                    changed = self.key_for()
                    self.assertIn("scripts/child.py", changed["dependencies"])
                    self.write("scripts/child.py", "VALUE = 2\n")
                    self.assertNotEqual(changed["key"], self.key_for()["key"])

    def test_media_only_import_ignores_only_root_readme(self):
        self.write("tests/test_alpha.py", "from tests import media\n")
        self.write("tests/media.py", "BASE = 'docs/media/arachne'\n")
        self.write("README.md", "old")
        self.write("courses/demo/README.md", "lesson")
        self.write("docs/media/arachne/catalog.json", "{}")
        before = self.key_for()
        self.assertNotIn("README.md", before["dependencies"])
        self.assertIn("courses/demo/README.md", before["dependencies"])
        self.write("README.md", "new")
        self.assertEqual(before["key"], self.key_for()["key"])
        self.write("docs/media/arachne/catalog.json", "[]")
        self.assertNotEqual(before["key"], self.key_for()["key"])

    def test_media_path_does_not_mask_readme_consumers(self):
        self.write("tests/test_alpha.py", "import tests.media\nBASE = 'docs/media/demo'\n")
        for reader in ("'README.md'", "'site.json'", "'docs/INDEX.md'",
                       "root.glob('*.md')", "import docs_index"):
            with self.subTest(reader=reader):
                self.write("tests/media.py", reader + "\n")
                self.write("README.md", "old")
                before = self.key_for()
                self.write("README.md", "new")
                self.assertNotEqual(before["key"], self.key_for()["key"])

    def test_input_test_source_edit_changes_key_and_misses_cache(self):
        before = self.key_for()
        self.assertIsNotNone(cache.store(before, 0.1, root=self.cache_env))
        self.assertIsNotNone(cache.lookup(
            before["key"], before["label"], before["command"], root=self.cache_env))
        self.write("tests/test_alpha.py", "import unittest\nVALUE = 2\n")
        after = self.key_for()
        self.assertNotEqual(before["key"], after["key"])
        self.assertIsNone(cache.lookup(
            after["key"], after["label"], after["command"], root=self.cache_env))

    def test_referenced_non_python_test_input_changes_key(self):
        self.write("tests/fixtures/input.json", '{"value": 1}\n')
        self.write("tests/test_alpha.py",
                   "import unittest\nFIXTURE = 'tests/fixtures/input.json'\n")
        before = self.key_for()
        self.assertIn("tests/fixtures/input.json", before["dependencies"])
        self.write("tests/fixtures/input.json", '{"value": 2}\n')
        after = self.key_for()
        self.assertNotEqual(before["key"], after["key"])

    def test_referenced_course_input_changes_key(self):
        self.write("courses/demo/demo.json", '{"value": 1}\n')
        self.write("tests/test_alpha.py",
                   "import unittest\nCOURSE = 'courses/demo/demo.json'\n")
        before = self.key_for()
        self.assertIn("courses/demo/demo.json", before["dependencies"])
        self.write("courses/demo/demo.json", '{"value": 2}\n')
        after = self.key_for()
        self.assertNotEqual(before["key"], after["key"])

    def test_direct_and_transitive_python_dependencies_change_key(self):
        self.write("lib/__init__.py", "")
        self.write("lib/leaf.py", "VALUE = 1\n")
        self.write("lib/dep.py", "from lib import leaf\n")
        self.write("tests/test_alpha.py", "from lib import dep\nimport unittest\n")
        before = self.key_for()
        self.assertIn("lib/dep.py", before["dependencies"])
        self.assertIn("lib/leaf.py", before["dependencies"])
        self.write("lib/dep.py", "from lib import leaf\nVALUE = 2\n")
        direct = self.key_for()
        self.assertNotEqual(before["key"], direct["key"])
        self.write("lib/leaf.py", "VALUE = 2\n")
        transitive = self.key_for()
        self.assertNotEqual(direct["key"], transitive["key"])

    def test_same_size_same_mtime_import_edit_does_not_reuse_stale_parse(self):
        new_text = "from lib import dep\nimport unittest\n"
        old_text = "# " + "x" * (len(new_text) - len("\nimport unittest\n") - 2) + \
            "\nimport unittest\n"
        self.assertEqual(len(old_text), len(new_text))
        self.write("lib/__init__.py", "")
        self.write("lib/dep.py", "VALUE = 1\n")
        test_path = self.write("tests/test_alpha.py", old_text)
        self.key_for()  # Warm the metadata-keyed read/AST caches on the old text.
        stat = test_path.stat()
        test_path.write_text(new_text, encoding="utf-8")
        os.utime(test_path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        after_edit = self.key_for()
        self.assertIn("lib/dep.py", after_edit["dependencies"])
        self.write("lib/dep.py", "VALUE = 2\n")
        after_dep = self.key_for()
        self.assertNotEqual(after_edit["key"], after_dep["key"])

    def test_tool_signature_and_command_changes_invalidate(self):
        base = self.key_for()
        same = self.key_for(blender="/opt/blender/blender", blender_version="Blender 5.2")
        self.assertEqual(
            same["key"],
            self.key_for(blender="/opt/blender/blender", blender_version="Blender 5.2")["key"])
        self.assertNotEqual(base["key"], same["key"])
        moved = self.key_for(blender="/opt/blender-alt/blender", blender_version="Blender 5.2")
        self.assertNotEqual(same["key"], moved["key"])
        upgraded = self.key_for(blender="/opt/blender/blender", blender_version="Blender 5.3")
        self.assertNotEqual(same["key"], upgraded["key"])
        env_tool = dict(self.env, MOTION_STUDIO_BLENDER="/opt/other/blender")
        self.assertNotEqual(same["key"], self.key_for(env=env_tool, blender="/opt/blender/blender",
                                                     blender_version="Blender 5.2")["key"])
        other_command = [sys.executable, "-m", "unittest", "tests.test_alpha", "-v"]
        self.assertNotEqual(base["key"], self.key_for(command=other_command)["key"])

    def test_unrelated_file_changes_do_not_change_key(self):
        base = self.key_for()
        self.write("notes/unrelated.txt", "first\n")
        after_add = self.key_for()
        self.assertEqual(base["key"], after_add["key"])
        self.write("notes/unrelated.txt", "second\n")
        self.assertEqual(base["key"], self.key_for()["key"])
        self.write("lib/unused.py", "VALUE = 99\n")
        self.assertEqual(base["key"], self.key_for()["key"])

    def test_skipped_or_mismatched_cache_entry_is_rejected(self):
        prov = self.key_for()
        cache.store(prov, 0.1, root=self.cache_env)
        path = cache.entry_path(prov["key"], self.cache_env)
        entry = json.loads(path.read_text(encoding="utf-8"))
        entry["tests_skipped"] = 1
        path.write_text(json.dumps(entry), encoding="utf-8")
        self.assertIsNone(cache.lookup(
            prov["key"], prov["label"], prov["command"], root=self.cache_env))
        entry["tests_skipped"] = 0
        entry["status"] = "fail"
        path.write_text(json.dumps(entry), encoding="utf-8")
        self.assertIsNone(cache.lookup(
            prov["key"], prov["label"], prov["command"], root=self.cache_env))


if __name__ == "__main__":
    unittest.main(verbosity=2)
