# test-suite: unit order=42
"""Engine layering gate: runtime closure stays free of research prototypes.

``tools/engine_layers_audit.py`` splits ``engine/`` into runtime (reachable
from ``studio.py`` + the stage scripts it spawns), tooling (reachable from
``scripts/``/``tools/`` only) and test-only modules.  The gate enforced here:

* no runtime-reachable module may import a ``zero_rule_*`` research prototype;
* every stage script named by ``studio.py`` must exist in ``engine/`` and be
  part of the runtime closure (so new stages cannot silently bypass the audit).

Run alone: ``python -m unittest tests.test_engine_layering``.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import engine_layers_audit as ela  # noqa: E402


class EngineLayeringTest(unittest.TestCase):
    def test_runtime_closure_never_imports_research(self):
        report = ela.scan(ROOT)
        self.assertEqual(report["missing_stages"], [])
        self.assertEqual(report["violations"], [])
        self.assertTrue(report["gate"]["ok"])

    def test_studio_stages_exist_and_are_runtime_reachable(self):
        report = ela.scan(ROOT)
        runtime = set(report["layers"]["runtime"]["modules"])
        expected = {"check", "cut", "export", "layout_preflight", "native_replay", "page", "render", "share"}
        self.assertTrue(expected <= set(report["stages"]), report["stages"])
        self.assertTrue(set(report["stages"]) <= runtime, sorted(set(report["stages"]) - runtime))

    def test_research_is_isolated_and_from_engine_imports_resolve(self):
        report = ela.scan(ROOT)
        runtime = set(report["layers"]["runtime"]["modules"])
        tooling = set(report["layers"]["tooling"]["modules"])
        research = set(report["research"]["modules"])
        self.assertIn("zero_rule_l1", research)
        self.assertFalse(research & runtime)
        # `from engine import geometry_intent` in scripts/ must count as tooling.
        self.assertIn("geometry_intent", tooling)
        self.assertIn("viewer_split", tooling)

    def test_detects_runtime_to_research_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "engine").mkdir()
            (root / "studio.py").write_text("import cli\n", encoding="utf-8")
            (root / "engine" / "cli.py").write_text(
                "from engine import zero_rule_probe\n", encoding="utf-8")
            (root / "engine" / "zero_rule_probe.py").write_text("X = 1\n", encoding="utf-8")
            report = ela.scan(root)
            self.assertFalse(report["gate"]["ok"])
            self.assertEqual(len(report["violations"]), 1)
            self.assertIn("cli imports research module zero_rule_probe", report["violations"][0])
            self.assertEqual(report["research_in_runtime"], ["zero_rule_probe"])

    def test_detects_missing_stage_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "engine").mkdir()
            (root / "studio.py").write_text(
                'def call(work, script, *extra): pass\n'
                'call(work, "render")\n'
                '# subprocess stages: "export.py" and "layout_preflight.py"\n',
                encoding="utf-8")
            (root / "engine" / "render.py").write_text("X = 1\n", encoding="utf-8")
            (root / "engine" / "export.py").write_text("X = 1\n", encoding="utf-8")
            report = ela.scan(root)
            self.assertEqual(report["missing_stages"], ["layout_preflight"])
            self.assertFalse(report["gate"]["ok"])

    def test_cli_check_passes_on_repository(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "engine_layers_audit.py"), "--check"],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("gate: PASS", proc.stdout)


if __name__ == "__main__":
    unittest.main()