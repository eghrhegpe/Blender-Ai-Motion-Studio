"""Black-box checks for the verification CLI without starting the real gates recursively."""
import hashlib
import json
import os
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
                           capture_output=True, timeout=20, env=dict(os.environ, PATH=""))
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

    def test_chapter_cache_and_failure_evidence(self):
        for name in ("cache", "chapter", "frames"):
            module = Path(__file__).resolve().parents[1] / f"tools/verify_{name}.py"
            shutil.copy(module, self.root / "tools")
        scripts = self.root / "scripts"
        scripts.mkdir()
        (scripts / "arachne_director_verify.py").write_text("""
import sys, json, hashlib
from pathlib import Path
args = sys.argv
out = Path(args[args.index('--out')+1])
render = Path(args[args.index('--render')+1])
with open('calls', 'a') as f:
    print(render.name, file=f)
if (render/'bad').exists():
    raise ValueError('capture digest mismatch at output frame 0')
out.mkdir()
(out/'preview-proof.json').write_text(json.dumps(dict(schema='arachne-directed-preview-proof-v1', status='passed', encodedFrames=2,
    verifiedAnchorFrames=1, video='lesson.mp4')))
digest = hashlib.sha256((out/'preview-proof.json').read_bytes()).hexdigest()
(out/'SHA256SUMS').write_text(digest+'  preview-proof.json')
""")
        for chapter in ("n19", "n20"):
            source = self.root / "input" / chapter
            render = self.root / "render" / chapter
            source.mkdir(parents=True)
            (render / "frames").mkdir(parents=True)
            (source / "camera-plan.json").write_text("{}")
            (render / "frame-manifest.json").write_text(json.dumps({
                "cameraPlanSHA256": hashlib.sha256(b"{}").hexdigest()}))
            (render / "frames/000001.png").write_bytes(b"\x89PNG\r\n\x1a\nfixture")
        args = ("--tier", "L3", "--input", "input", "--render", "render", "--incremental")
        self.invoke(*args, "--chapters")
        self.invoke(*args, "--chapters")
        calls = self.root / "calls"
        self.assertEqual(calls.read_text().splitlines(), ["n19", "n20"])
        (self.root / "render/n19/bad").touch()
        self.invoke(*args, "--chapters", ok=False)
        report = json.loads((self.out / "latest.json").read_text())
        self.assertEqual(report["previews"], dict(passed=1, failed=["L3-preview-n19"], hits=1, misses=1))
        self.assertIn("Failed previews: L3-preview-n19",
                      (self.out / "latest.md").read_text(encoding="utf-8"))
        self.assertEqual(calls.read_text().splitlines(), ["n19", "n20", "n19"])
        self.assertEqual(report["results"][1]["cache"], "hit")
        frame = self.root / report["results"][0]["frames"][0]
        self.assertEqual(frame.name, "000001.png")
        self.assertTrue(frame.is_file())
        self.invoke(*args, "--chapter", "../n20", ok=False)
        retry = (*args, "--failed-from", str(self.out / "latest.json"))
        self.invoke(*retry, "--chapters", ok=False)
        (self.root / "render/n19/bad").unlink()
        self.invoke(*retry)
        rerun = json.loads((self.out / "latest.json").read_text(encoding="utf-8"))
        self.assertEqual([r["name"] for r in rerun["results"]], ["L3-preview-n19"])
        self.assertEqual(rerun["results"][0]["cache"], "hit")
        self.invoke(*retry, ok=False)
        for failed in [["L3-preview-../n20"], ["L3-preview"], ["L3-preview-n19", 1]]:
            (self.out / "latest.json").write_text(json.dumps({"previews": {"failed": failed}}))
            self.invoke(*retry, ok=False)
        self.assertEqual(calls.read_text().splitlines(), ["n19", "n20", "n19"])
