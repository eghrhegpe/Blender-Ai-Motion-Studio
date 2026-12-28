"""Black-box checks for the verification CLI without starting the real gates recursively."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class VerificationCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "build/verification"
        (self.root / "tools").mkdir()
        shutil.copy(Path(__file__).resolve().parents[1] / "tools/verify.py", self.root / "tools")

    def invoke(self, *args, ok=True):
        p = subprocess.run([sys.executable, "tools/verify.py", *args], cwd=self.root,
                           capture_output=True, timeout=20)
        self.assertEqual(p.returncode == 0, ok, p.stderr + p.stdout)
        return p

    def test_failure_then_success(self):
        runner = self.root / "run_tests.py"
        runner.write_text("print('broken fixture'); raise SystemExit(7)")
        self.invoke("--tier", "L1", ok=False)
        summary = (self.out / "latest.md").read_text(encoding="utf-8")
        self.assertIn("broken fixture", summary)
        self.assertIn(".log", summary)
        runner.write_text("""
import json, sys
with open(sys.argv[sys.argv.index('--evidence')+1], 'w') as f:
    json.dump(dict(result='pass', suites=[dict(label='unit tests', status='pass')]), f)
""")
        self.invoke("--tier", "L1")
        runs = list((self.out / "runs").iterdir())
        self.assertEqual(len(runs), 2)
        for run in runs:
            for name in ("manifest", "timings", "test-results", "render-results", "video-results"):
                json.loads((run / (name + ".json")).read_text(encoding="utf-8"))
            for folder in ("logs", "evidence"):
                self.assertTrue((run / folder).is_dir())

    def test_plan_does_not_replace_evidence(self):
        self.out.mkdir(parents=True)
        latest = self.out / "latest.md"
        latest.write_text("preserve")
        self.invoke("--all", "--dry-run")
        self.assertEqual(latest.read_text(), "preserve")
        self.invoke("--tier", "L2", "--all", ok=False)

    def test_changed_keeps_scope_and_warns(self):
        (self.root / "run_tests.py").write_text("""
import json, sys
assert sys.argv[sys.argv.index('--changed')+1] == 'HEAD~2'
with open(sys.argv[sys.argv.index('--evidence')+1], 'w') as f:
    json.dump(dict(result='pass', domains=['docs'], changed_files=['README.md'],
                   suites=[dict(label='test_docs.py', status='warn')]), f)
""")
        self.invoke("--changed", "HEAD~2")
        md = (self.out / "latest.md").read_text(encoding="utf-8")
        for token in ("docs", "warn", "test_docs.py"):
            self.assertIn(token, md.lower())

    def test_missing_evidence_is_not_success(self):
        (self.root / "run_tests.py").write_text("pass")
        self.invoke("--tier", "L1", ok=False)

    def test_partial_render_arguments_are_rejected(self):
        self.invoke("--tier", "L3", "--render", "missing", ok=False)
        self.assertFalse(self.out.exists())
