"""Checks for per-chapter incremental verification of prepared chapter folders."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import verify_chapter as vc  # noqa: E402

SCRIPT = str(ROOT / "tools/verify_chapter.py")


class ChapterVerificationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "plans"
        self.render = Path(tmp.name) / "render"
        self.root.mkdir()
        self.render.mkdir()

    def prepare(self, name, plan=b'{"frames": []}\n', manifest=None):
        (self.root / name).mkdir(parents=True, exist_ok=True)
        (self.root / name / vc.PLAN_FILE).write_bytes(plan)
        (self.render / name).mkdir(parents=True, exist_ok=True)
        if manifest is None:
            manifest = {"cameraPlanSHA256": hashlib.sha256(plan).hexdigest()}
        (self.render / name / vc.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")

    def test_discovers_every_prepared_chapter_in_name_order(self):
        self.prepare("n20")
        self.prepare("n19")
        self.assertEqual(vc.chapters(root=self.root, render=self.render), ["n19", "n20"])

    def test_explicit_selection_keeps_order_and_drops_duplicates(self):
        for name in ("n19", "n20", "n21"):
            self.prepare(name)
        self.assertEqual(vc.chapters(["n21", "n19", "n21"], self.root, self.render), ["n21", "n19"])
        self.assertEqual(vc.chapters("n20, n19", self.root, self.render), ["n20", "n19"])

    def test_chapter_output_paths_cannot_alias_on_windows(self):
        self.prepare("n19")
        with self.assertRaisesRegex(vc.ChapterError, "conflicting"):
            vc.chapters(["n19", "N19"], self.root, self.render)
        with self.assertRaisesRegex(vc.ChapterError, "invalid"):
            vc.chapters(["n19."], self.root, self.render)

    def test_missing_explicit_chapter_is_refused(self):
        self.prepare("n19")
        with self.assertRaisesRegex(vc.ChapterError, "n99.*missing"):
            vc.chapters(["n19", "n99"], self.root, self.render)

    def test_partial_chapter_is_discovered_then_refused(self):
        self.prepare("n19")
        (self.root / "n20").mkdir()
        (self.root / "n20" / vc.PLAN_FILE).write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(vc.ChapterError, "n20.*missing.*frame-manifest"):
            vc.chapters(root=self.root, render=self.render)
        shutil.rmtree(self.root / "n20")
        (self.render / "n21").mkdir()
        with self.assertRaisesRegex(vc.ChapterError, "n21.*missing.*camera-plan"):
            vc.chapters(root=self.root, render=self.render)

    def test_stale_or_unpinned_manifest_is_refused(self):
        self.prepare("n19")
        (self.root / "n19" / vc.PLAN_FILE).write_text('{"frames": [1]}\n', encoding="utf-8")
        with self.assertRaisesRegex(vc.ChapterError, "n19.*different camera plan"):
            vc.verify_chapter("n19", self.root, self.render)
        self.prepare("n20", manifest={"status": "passed"})
        with self.assertRaisesRegex(vc.ChapterError, "n20.*cameraPlanSHA256"):
            vc.verify_chapter("n20", self.root, self.render)

    def test_pinned_digest_must_be_exactly_64_hex_chars(self):
        good = hashlib.sha256(b'{"frames": []}\n').hexdigest()
        for digest in (good + "\n", good + "\r\n"):
            self.prepare("n20", manifest={"cameraPlanSHA256": digest})
            with self.assertRaisesRegex(vc.ChapterError, "n20.*lacks a valid cameraPlanSHA256"):
                vc.verify_chapter("n20", self.root, self.render)

    def test_bad_json_unsafe_names_and_empty_selection_are_refused(self):
        (self.root / "n19").mkdir()
        (self.root / "n19" / vc.PLAN_FILE).write_text("{not json", encoding="utf-8")
        (self.render / "n19").mkdir()
        (self.render / "n19" / vc.MANIFEST_FILE).write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(vc.ChapterError, "n19.*unreadable"):
            vc.verify_chapter("n19", self.root, self.render)
        for bad in ("../n19", "n19/../n20", "", "n 19", ".hidden"):
            with self.assertRaisesRegex(vc.ChapterError, "invalid chapter name"):
                vc.verify_chapter(bad, self.root, self.render)
        with self.assertRaisesRegex(vc.ChapterError, "no chapters selected"):
            vc.chapters([], self.root, self.render)

    def test_cli_prints_chapter_list_and_fails_on_missing(self):
        self.prepare("n20")
        self.prepare("n19")
        base = [sys.executable, SCRIPT, "--root", str(self.root), "--render", str(self.render)]
        ok = subprocess.run(base, capture_output=True, text=True, timeout=20)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(json.loads(ok.stdout), ["n19", "n20"])
        bad = subprocess.run(base + ["n99"], capture_output=True, text=True, timeout=20)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("n99", bad.stderr)
        self.assertEqual(bad.stdout, "")


if __name__ == "__main__":
    unittest.main()
