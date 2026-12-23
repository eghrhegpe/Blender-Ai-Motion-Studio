# test-suite: unit
"""Contracts for the test-gate cache and parallel unit execution."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

import run_tests
from tests.runner import cache


class GateCacheTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "repo"
        self.root.mkdir()
        self.cache_dir = Path(self._tmp.name) / "cache"
        self.env = dict(os.environ)
        self.env[cache.ENV_DIR] = str(self.cache_dir)
        self._old_env = {k: os.environ.get(k) for k in (cache.ENV_DIR, cache.ENV_DISABLE)}
        os.environ[cache.ENV_DIR] = str(self.cache_dir)
        os.environ.pop(cache.ENV_DISABLE, None)
        self._globals = {name: getattr(run_tests, name) for name in (
            "ROOT", "_CACHE_ENABLED", "_CACHE_MANIFEST", "_CACHE_HASHES", "_CACHE_EVENTS",
            "_PENDING_CACHE", "_RUN_WORKERS", "_RESOLVED_BLENDER", "_BLENDER_VERSION",
            "_BLENDER_VERSION_CHECKED", "_TOP_LEVEL_PARALLEL")}
        (self.root / "engine").mkdir()
        (self.root / "docs").mkdir()
        (self.root / "docs" / "guide.md").write_text("v1\n", encoding="utf-8")
        (self.root / "courses" / "demo").mkdir(parents=True)
        (self.root / "tests").mkdir()
        (self.root / "engine" / "core.py").write_text("VALUE = 1\n", encoding="utf-8")
        (self.root / "courses" / "demo" / "demo.json").write_text('{"x": 1}\n', encoding="utf-8")
        (self.root / "tests" / "test_fake.py").write_text(
            "# test-suite: unit\nimport unittest\nfrom engine import core\n"
            "class T(unittest.TestCase):\n    def test_ok(self): self.assertEqual(core.VALUE, 1)\n",
            encoding="utf-8")

    def tearDown(self):
        for name, value in self._globals.items():
            setattr(run_tests, name, value)
        for key, value in self._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    def key_for(self, label="unit tests::tests.test_fake", command=None):
        command = command or [sys.executable, "-m", "unittest", "tests.test_fake"]
        return cache.build_key(label, command, self.root, env=self.env, blender=None,
                               blender_version="not-probed")

    def test_content_key_binds_dependencies_courses_environment_and_blender(self):
        base = self.key_for()
        self.assertTrue(base["key"])
        self.assertTrue(base["dependencies"])
        # Unrelated environment secrets and unrelated files must not poison the key.
        env2 = dict(self.env, DOUBAO_OFFICE_USER_ACCESS_TOKEN="changed")
        self.assertEqual(cache.build_key(base["label"], base["command"], self.root, env=env2,
                                         blender=None, blender_version="not-probed")["key"], base["key"])
        (self.root / "README.md").write_text("unrelated\n", encoding="utf-8")
        self.assertEqual(self.key_for()["key"], base["key"])
        # Relevant environment, engine, test, referenced course and Blender version all bind.
        self.assertNotEqual(cache.build_key(base["label"], base["command"], self.root,
                                            env=dict(self.env, PYTHONHASHSEED="7"), blender=None,
                                            blender_version="not-probed")["key"], base["key"])
        (self.root / "engine" / "core.py").write_text("VALUE = 2\n", encoding="utf-8")
        cache._parse_imports_cached.cache_clear()
        cache._read_cached.cache_clear()
        after_engine = self.key_for()
        self.assertNotEqual(after_engine["key"], base["key"])
        # Referenced course files are dependency inputs only when the test references them.
        (self.root / "courses" / "demo" / "demo.json").write_text('{"x": 2}\n', encoding="utf-8")
        self.assertEqual(self.key_for()["key"], after_engine["key"])
        test_path = self.root / "tests" / "test_fake.py"
        test_path.write_text(test_path.read_text(encoding="utf-8").replace(
            "from engine import core\n", "from engine import core\nCOURSE = 'courses/demo/demo.json'\nDOC = 'docs/guide.md'\n"),
            encoding="utf-8")
        cache._parse_imports_cached.cache_clear(); cache._read_cached.cache_clear()
        after_ref = self.key_for()
        self.assertNotEqual(after_ref["key"], after_engine["key"])
        (self.root / "courses" / "demo" / "demo.json").write_text('{"x": 3}\n', encoding="utf-8")
        after_course = self.key_for()
        self.assertNotEqual(after_course["key"], after_ref["key"])
        (self.root / "docs" / "guide.md").write_text("v2\n", encoding="utf-8")
        after_docs = self.key_for()
        self.assertNotEqual(after_docs["key"], after_course["key"])
        # Blender version binds Blender suites but not pure unit suites.
        self.assertEqual(cache.build_key(base["label"], base["command"], self.root, env=self.env,
                                         blender="/bin/blender", blender_version="5.2")["key"],
                         cache.build_key(base["label"], base["command"], self.root, env=self.env,
                                         blender="/bin/blender", blender_version="5.2")["key"])
        self.assertNotEqual(cache.build_key(base["label"], base["command"], self.root, env=self.env,
                                            blender="/bin/blender", blender_version="5.2")["key"],
                            cache.build_key(base["label"], base["command"], self.root, env=self.env,
                                            blender="/bin/blender", blender_version="5.3")["key"])

    def test_lookup_is_exact_and_rejects_corruption_or_mismatch(self):
        prov = self.key_for()
        self.assertIsNone(cache.lookup(prov["key"], prov["label"], prov["command"]))
        stored = cache.store(prov, 1.25, source_identity="abc")
        self.assertEqual(stored["status"], "pass")
        self.assertEqual(cache.lookup(prov["key"], prov["label"], prov["command"])["key"], prov["key"])
        self.assertIsNone(cache.lookup(prov["key"], prov["label"], [sys.executable, "-m", "unittest", "tests.other"]))
        self.assertIsNone(cache.lookup(prov["key"], "other", prov["command"]))
        path = cache.entry_path(prov["key"])
        path.write_text("{broken", encoding="utf-8")
        self.assertIsNone(cache.lookup(prov["key"], prov["label"], prov["command"]))
        path.write_text('{"schema":"v1","key":"x","status":"pass"}', encoding="utf-8")
        self.assertIsNone(cache.lookup(prov["key"], prov["label"], prov["command"]))

    def test_unit_suite_hit_skips_execution_failure_is_not_cached_and_edit_invalidates(self):
        run_tests.ROOT = self.root
        run_tests._CACHE_ENABLED = True
        run_tests._CACHE_MANIFEST = None
        run_tests._CACHE_HASHES = {}
        run_tests._CACHE_EVENTS = {}
        run_tests._PENDING_CACHE = []
        run_tests._RUN_WORKERS = 2
        run_tests._RESOLVED_BLENDER = None
        marker = self.root / "ran.txt"
        test_path = self.root / "tests" / "test_fake.py"
        test_path.write_text(
            "# test-suite: unit\nimport unittest\nfrom pathlib import Path\n"
            "from engine import core\nclass T(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        Path('ran.txt').write_text('yes')\n"
            "        self.assertEqual(core.VALUE, 1)\n", encoding="utf-8")
        command = [sys.executable, "-m", "unittest", "tests.test_fake"]
        self.assertTrue(run_tests.run("unit tests", command, cwd=self.root))
        self.assertTrue(marker.exists())
        pending = list(run_tests._PENDING_CACHE)
        self.assertEqual(len(pending), 1)
        cache.store(pending[0][1], 1.0, source_identity="clean")
        marker.unlink()
        run_tests._CACHE_HASHES = {}
        run_tests._CACHE_MANIFEST = None
        self.assertTrue(run_tests.run("unit tests", command, cwd=self.root))
        self.assertFalse(marker.exists(), "cache hit must not execute the unit subprocess")
        self.assertEqual(run_tests._CACHE_EVENTS["unit tests"]["hits"], 1)
        # Any source edit invalidates only its own module key and forces execution again.
        test_path.write_text(test_path.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
        cache._parse_imports_cached.cache_clear(); cache._read_cached.cache_clear()
        run_tests._CACHE_HASHES = {}
        run_tests._CACHE_MANIFEST = None
        run_tests._PENDING_CACHE = []
        self.assertTrue(run_tests.run("unit tests", command, cwd=self.root))
        self.assertTrue(marker.exists())
        # A failing module produces no success evidence.
        test_path.write_text(test_path.read_text(encoding="utf-8").replace(
            "self.assertEqual(core.VALUE, 1)", "self.assertEqual(core.VALUE, 99)"), encoding="utf-8")
        cache._parse_imports_cached.cache_clear(); cache._read_cached.cache_clear()
        run_tests._CACHE_HASHES = {}
        run_tests._CACHE_MANIFEST = None
        run_tests._PENDING_CACHE = []
        sink = io.StringIO()
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            self.assertFalse(run_tests.run("unit tests", command, cwd=self.root))
        self.assertEqual(run_tests._PENDING_CACHE, [])

    def test_parallel_unit_modules_preserve_results_and_are_balanced(self):
        self.assertEqual(run_tests._parse_jobs("auto"), max(1, min(4, os.cpu_count() or 1)))
        self.assertEqual(run_tests._parse_jobs("2"), 2)
        with self.assertRaises(ValueError):
            run_tests._parse_jobs("0")
        self.assertEqual(run_tests._distribute(["a", "b", "c", "d", "e"], 2), [["a", "c", "e"], ["b", "d"]])
        self.assertEqual(run_tests._distribute(["a"], 8), [["a"]])
        (self.root / "tests" / "test_a.py").write_text(
            "import unittest\nclass A(unittest.TestCase):\n    def test_a(self): self.assertTrue(True)\n",
            encoding="utf-8")
        (self.root / "tests" / "test_b.py").write_text(
            "import unittest\nclass B(unittest.TestCase):\n    def test_b(self): self.assertTrue(True)\n",
            encoding="utf-8")
        run_tests.ROOT = self.root
        run_tests._CACHE_ENABLED = False
        run_tests._RUN_WORKERS = 4
        command = [sys.executable, "-m", "unittest", "tests.test_a", "tests.test_b"]
        self.assertTrue(run_tests.run("unit tests", command, cwd=self.root))


if __name__ == "__main__":
    unittest.main()
