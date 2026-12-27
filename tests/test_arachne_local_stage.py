"""Small offline staging fixture; native evidence validation is covered in integration."""
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import arachne_full as full
from arachne_local_stage import stage, pin, lesson_members
import arachne_preview as preview


def archive(path, entries):
    with zipfile.ZipFile(path, "w") as z:
        for name, raw in entries.items():
            z.writestr(name, raw)


def plan_fixture(annex=False):
    steps, chapters = [], [{"index": 0, "title": "empty", "partCount": 0,
                           "endPartCount": 0, "revision": 0}]
    for i in (1, 2):
        steps.append({"node": i - 1, "chapter": i, "chapterTitle": str(i), "name": str(i),
                      "params": {}, "provenance": {"historicalRevision": i},
                      "gui": {"status": "candidate-not-executed", "menu": None,
                              "material": {"status": "not-verified"}}, "status": "derived"})
        chapters.append({"index": i, "title": str(i), "partCount": 1,
                         "endPartCount": i, "revision": i})
    return {"scene": "draft", "title": "fixture", "steps": steps, "chapters": chapters,
            "glassAnnex": {"chapter": 3, "chapterTitle": "glass", "kind": "material-transform",
                           "nodeIndices": [1], "derivedMaterial": {"name": "Glass"},
                           "status": "derived"} if annex else None}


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

    def test_stage_plans_reuse_validation_and_match_separate_read_only_plans(self):
        data = plan_fixture(annex=True)
        seen = []
        def fake_derive(root, scene, out):
            seen.append(out)
            out.mkdir()
            (out / "steps.json").write_bytes(full.json_bytes(data))
            return self.proof

        originals = {p: p.read_bytes() for p in (self.source, self.arcd, self.lesson)}
        with patch.object(full, "derive", side_effect=fake_derive) as derive, \
             patch.object(subprocess, "run", side_effect=AssertionError("forbidden renderer/runtime call")) as run:
            got = stage(self.source, self.arcd, self.lesson, self.out, "draft", plan_chapters=[1, 3])
            derive.assert_called_once()
            baseline = [preview.inspect_plan(self.out, "draft", chapter=i) for i in (1, 3)]
            self.assertEqual([full.json_bytes(x) for x in got["previewPlans"]],
                             [full.json_bytes(x) for x in baseline])
            self.assertEqual(derive.call_count, 3)
            run.assert_not_called()
        self.assertTrue(all(not path.exists() for path in seen))
        self.assertFalse((self.out / "verified").exists())
        self.assertTrue(all(p.read_bytes() == raw for p, raw in originals.items()))

    def test_invalid_stage_plan_cleans_own_output(self):
        data = plan_fixture()
        def fake_derive(root, scene, out):
            out.mkdir()
            (out / "steps.json").write_bytes(full.json_bytes(data))
            return self.proof
        with patch.object(full, "derive", side_effect=fake_derive):
            with self.assertRaisesRegex(ValueError, "unknown chapter"):
                stage(self.source, self.arcd, self.lesson, self.out, "draft", plan_chapters=[1, 99])
        self.assertFalse(self.out.exists())

    def test_traversal(self):
        archive(self.lesson, {**self.members, "../escaped.json": b"{}"})
        with self.assertRaisesRegex(full.EvidenceError, "unsafe ZIP"):
            self.run_stage()
        self.assertFalse(self.out.exists())

    def test_corrupt_lesson_member_crc_is_rejected(self):
        archive(self.lesson, {**self.members, "inputs/001.json": b"original payload"})
        raw = bytearray(self.lesson.read_bytes())
        marker = b"original payload"
        raw[raw.index(marker)] = ord("X")
        self.lesson.write_bytes(raw)
        with zipfile.ZipFile(self.lesson) as package:
            self.assertEqual(package.testzip(), "inputs/001.json")
        with patch.object(zipfile.ZipFile, "testzip",
                          side_effect=AssertionError("ZIP must not be decompressed twice")), \
             self.assertRaisesRegex(full.EvidenceError,
                                    r"invalid ZIP member: inputs/001\.json .*CRC"):
            self.run_stage()
        self.assertFalse(self.out.exists())

    def test_deflate_error_names_the_member(self):
        with zipfile.ZipFile(self.lesson, "w", zipfile.ZIP_DEFLATED) as package:
            package.writestr("lesson.json", b"{}")
        raw = bytearray(self.lesson.read_bytes())
        # A fresh local header has no extra fields. Block type 3 is reserved.
        raw[30 + len("lesson.json")] |= 0b110
        self.lesson.write_bytes(raw)
        with self.assertRaisesRegex(full.EvidenceError, r"invalid ZIP member: lesson\.json"):
            self.run_stage()
        self.assertFalse(self.out.exists())

    def test_zip_recheck_covers_unselected_members_without_reinflating(self):
        def mutate_zip(*args):
            with zipfile.ZipFile(self.lesson, "a") as package:
                package.writestr("ignored.txt", b"changed")
            return self.proof

        with patch.object(full, "derive", side_effect=mutate_zip), \
             patch("arachne_local_stage.lesson_members", wraps=lesson_members) as read, \
             self.assertRaisesRegex(full.EvidenceError, "changed during staging"):
            self.run_stage()
        read.assert_called_once()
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
