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

    def test_package_initializers_and_transitive_imports_invalidate_cache(self):
        package = self.root / "helpers"
        package.mkdir()
        init = package / "__init__.py"
        init.write_text("from . import settings\n", encoding="utf-8")
        settings = package / "settings.py"
        settings.write_text("VALUE = 1\n", encoding="utf-8")
        (package / "child.py").touch()
        (self.root / "tests/test_fake.py").write_text("import helpers.child\n", encoding="utf-8")
        base = self.key_for()
        settings.write_text("VALUE = 2\n", encoding="utf-8")
        changed = self.key_for()
        self.assertNotEqual(base["key"], changed["key"])
        init.write_text("from . import settings\nFLAG = True\n", encoding="utf-8")
        self.assertNotEqual(changed["key"], self.key_for()["key"])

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

    def test_skipped_tests_are_never_cached_and_rerun_when_enabled(self):
        run_tests.ROOT = self.root
        run_tests._CACHE_ENABLED = True
        run_tests._CACHE_MANIFEST = None
        run_tests._CACHE_HASHES = {}
        run_tests._CACHE_EVENTS = {}
        run_tests._PENDING_CACHE = []
        run_tests._RUN_WORKERS = 2
        marker = self.root / "ran.txt"
        test_path = self.root / "tests" / "test_skip.py"
        test_path.write_text(
            "# test-suite: unit\nimport os, unittest\nfrom pathlib import Path\n"
            "class T(unittest.TestCase):\n"
            "    @unittest.skipUnless(os.environ.get('GATE_CACHE_PROBE'), 'optional tool absent')\n"
            "    def test_needs_tool(self):\n"
            "        Path('ran.txt').write_text('yes')\n", encoding="utf-8")
        command = [sys.executable, "-m", "unittest", "tests.test_skip"]
        os.environ.pop("GATE_CACHE_PROBE", None)
        self.assertTrue(run_tests.run("unit tests", command, cwd=self.root))
        self.assertFalse(marker.exists())
        self.assertEqual(run_tests._PENDING_CACHE, [])
        event = run_tests._CACHE_EVENTS["unit tests"]
        self.assertFalse(event["cacheable"])
        self.assertEqual(event["tests_skipped"], 1)
        self.assertEqual(event["uncacheable_modules"], ["tests.test_skip"])
        state = event["modules"]["tests.test_skip"]
        self.assertFalse(state["cacheable"])
        self.assertEqual(state["skip_reason"], "unittest skipped")
        # Once the skip condition clears, the test must execute again instead of
        # reusing a cached "pass" from the skipped run.
        os.environ["GATE_CACHE_PROBE"] = "1"
        try:
            run_tests._CACHE_MANIFEST = None
            run_tests._CACHE_HASHES = {}
            run_tests._PENDING_CACHE = []
            self.assertTrue(run_tests.run("unit tests", command, cwd=self.root))
            self.assertTrue(marker.exists())
            self.assertEqual(len(run_tests._PENDING_CACHE), 1)
        finally:
            os.environ.pop("GATE_CACHE_PROBE", None)

    def test_docs_audit_rechecks_dynamic_link_targets(self):
        run_tests.ROOT = self.root
        run_tests._CACHE_ENABLED = True
        run_tests._CACHE_EVENTS = {}
        run_tests._PENDING_CACHE = []
        target = self.root / "LICENSE"
        target.touch()
        (self.root / "README.md").write_text("[license](LICENSE)", encoding="utf8")
        (self.root / "tests/test_docs.py").write_text(
            "from pathlib import Path\n"
            "link = Path('README.md').read_text().split('(')[1].rstrip(')')\n"
            "raise SystemExit(int(not Path(link).exists()))\n", encoding="utf8")
        command = [sys.executable, "tests/test_docs.py"]
        for expected in (True, False):
            run_tests._CACHE_HASHES = {}
            run_tests._CACHE_MANIFEST = None
            self.assertEqual(run_tests.run("test_docs.py", command, cwd=self.root), expected)
            if expected:
                for _, provenance, elapsed in run_tests._PENDING_CACHE:
                    cache.store(provenance, elapsed, source_identity="clean")
                target.unlink()
        self.assertFalse(run_tests._PENDING_CACHE)
        self.assertFalse(run_tests._CACHE_EVENTS["test_docs.py"]["cacheable"])

    def test_whole_unittest_suite_with_skips_is_not_cached(self):
        run_tests.ROOT = self.root
        run_tests._CACHE_ENABLED = True
        run_tests._CACHE_MANIFEST = None
        run_tests._CACHE_HASHES = {}
        run_tests._CACHE_EVENTS = {}
        run_tests._PENDING_CACHE = []
        (self.root / "tests" / "test_site_skip.py").write_text(
            "# test-suite: unit\nimport unittest\nclass T(unittest.TestCase):\n"
            "    @unittest.skip('not available')\n"
            "    def test_skip(self): pass\n", encoding="utf-8")
        command = [sys.executable, "-m", "unittest", "tests.test_site_skip"]
        self.assertTrue(run_tests.run("site unit tests", command, cwd=self.root))
        self.assertEqual(run_tests._PENDING_CACHE, [])
        event = run_tests._CACHE_EVENTS["site unit tests"]
        self.assertFalse(event["cacheable"])
        self.assertEqual(event["tests_skipped"], 1)

    def test_installed_package_metadata_upgrade_changes_key(self):
        site = Path(self._tmp.name) / "site-packages"
        site.mkdir()
        dist = site / "probe_dep-1.0.dist-info"
        dist.mkdir()
        sys.path.insert(0, str(site))
        cache._installed_packages_digest.cache_clear()
        try:
            before = self.key_for()
            dist.rename(site / "probe_dep-2.0.dist-info")
            cache._installed_packages_digest.cache_clear()
            after = self.key_for()
        finally:
            sys.path.remove(str(site))
            cache._installed_packages_digest.cache_clear()
        self.assertNotEqual(before["environment"]["python_packages"],
                            after["environment"]["python_packages"])
        self.assertNotEqual(before["key"], after["key"])

    def test_evidence_distinguishes_reused_cache_from_executed_tests(self):
        from types import SimpleNamespace
        args = SimpleNamespace(changed=None, geometry=False, fast=True, all=False)
        run_tests._CACHE_EVENTS = {"unit tests": {
            "status": "hit", "evidence": "reused_cache", "executed_this_run": False}}
        hit = run_tests._evidence_record(args, None, {}, [("unit tests", ["x"], True)],
                                         {"unit tests": "pass"}, "pass", {"dirty": False})
        self.assertEqual(hit["evidence_origin"], "reused_cache")
        self.assertFalse(hit["tests_executed_this_run"])
        self.assertEqual(hit["cache"]["reused"], 1)
        self.assertEqual(hit["cache"]["executed"], 0)
        run_tests._CACHE_EVENTS = {
            "unit tests": {"status": "hit", "evidence": "reused_cache", "executed_this_run": False},
            "lamp.py": {"status": "miss", "evidence": "executed", "executed_this_run": True,
                        "cacheable": True},
        }
        mixed = run_tests._evidence_record(args, None, {}, [("unit tests", ["x"], True),
                                                              ("lamp.py", ["y"], True)],
                                             {"unit tests": "pass", "lamp.py": "pass"}, "pass",
                                             {"dirty": False})
        self.assertEqual(mixed["evidence_origin"], "mixed")
        self.assertTrue(mixed["tests_executed_this_run"])
        self.assertEqual(mixed["cache"]["reused"], 1)
        self.assertEqual(mixed["cache"]["executed"], 1)
        # A partially cached unit suite is mixed even though the suite event is a miss.
        run_tests._CACHE_EVENTS = {"unit tests": {
            "status": "miss", "hits": 151, "misses": 1, "executed_this_run": True,
            "modules": {}}}
        partial = run_tests._evidence_record(args, None, {}, [("unit tests", ["x"], True)],
                                             {"unit tests": "pass"}, "pass", {"dirty": False})
        self.assertEqual(partial["evidence_origin"], "mixed")
        self.assertTrue(partial["tests_executed_this_run"])
        self.assertEqual(partial["cache"]["module_hits"], 151)
        self.assertEqual(partial["cache"]["module_misses"], 1)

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
