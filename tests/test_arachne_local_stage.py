"""Small offline staging fixture; native evidence validation is covered in integration."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import arachne_full as full
from arachne_local_stage import stage, pin


def archive(path, entries):
    with zipfile.ZipFile(path, "w") as z:
        for name, raw in entries.items():
            z.writestr(name, raw)


class LocalStageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="stage-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.source = self.root / "source.zip"
        self.arcd = self.root / "scene.arcd"
        self.lesson = self.root / "lesson.zip"
        self.out = self.root / "output"
        archive(self.source, {full.TRAJECTORY + "trajectory.json": json.dumps(
            {"title": "Fixture", "stages": [{"partCount": 0}, {"partCount": 1}]})})
        archive(self.arcd, {"registration/model.glb": b"fixture only"})
        self.members = {name: b"{}" for name in
                        ("lesson.json", "guide-data.json", "micro-lesson.json", "micro/001.json",
                         "replay-report.json")}
        archive(self.lesson, {**self.members, "arbitrary.py": b"raise RuntimeError"})
        self.proof = {"parts": 1, "chapters": 1, "teaching": {"perPartReplayVerified": False}}

    def run_stage(self, scene="draft", lesson=None, out=None):
        return stage(self.source, self.arcd, lesson or self.lesson, out or self.out, scene)

    def test_two_entries_preserve_bytes(self):
        original = {p: p.read_bytes() for p in (self.source, self.arcd, self.lesson)}
        with patch("arachne_full.derive", return_value=self.proof) as validate:
            got = self.run_stage()
            self.assertEqual(validate.call_args.args[:2], (self.out, "draft"))
            target = self.out / full.BASE / "draft"
            self.assertEqual((target / "source.zip").read_bytes(), original[self.source])
            self.assertEqual((target / "scene.arcd").read_bytes(), original[self.arcd])
            self.assertEqual(got["inputTutorialZip"], pin(original[self.lesson]))
            with zipfile.ZipFile(target / "tutorial.zip") as z:
                self.assertEqual({name: z.read(name) for name in z.namelist()}, self.members)
            self.assertEqual(json.loads((target.parent / "catalog.json").read_bytes())["works"][0]
                             ["files"], got["files"])
            lesson_dir = self.root / "lesson-dir"
            for name, raw in self.members.items():
                p = lesson_dir / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
            self.assertEqual(self.run_stage(lesson=lesson_dir, out=self.root / "second")["files"],
                             got["files"])
            self.assertEqual(validate.call_count, 2)
        self.assertTrue(all(p.read_bytes() == raw for p, raw in original.items()))

    def test_traversal(self):
        archive(self.lesson, {**self.members, "../escaped.json": b"{}"})
        with self.assertRaisesRegex(full.EvidenceError, "unsafe ZIP"):
            self.run_stage()
        self.assertFalse(self.out.exists())

    def test_overwrite(self):
        self.out.mkdir()
        existing = self.out / "existing"
        existing.write_bytes(b"preserve")
        with self.assertRaises(full.EvidenceError):
            self.run_stage()
        self.assertEqual(existing.read_bytes(), b"preserve")

    def test_unsafe_id(self):
        with self.assertRaisesRegex(full.EvidenceError, "invalid scene id"):
            self.run_stage(scene="../escaped")
        self.assertFalse(self.out.exists())

    def test_linked_ancestor(self):
        external = self.root / "external"
        external.mkdir()
        direct = external / "lesson.zip"
        direct.write_bytes(self.lesson.read_bytes())
        link = self.root / "link"
        try:
            link.symlink_to(external, target_is_directory=True)
        except (NotImplementedError, OSError):
            self.skipTest("symbolic links unavailable")
        with self.assertRaisesRegex(full.EvidenceError, "symbolic input"):
            self.run_stage(lesson=link / "lesson.zip")
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
