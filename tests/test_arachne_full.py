"""Public archived native Arachne source-to-full-lesson contract tests."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import arachne_full as full


class ArachneFullTest(unittest.TestCase):
    def test_only_rgb_conversion_allows_one_float_of_rounding(self):
        expected = dict(baseColorFactor=[0.022173884793387385, 0, 0, 1],
                        metallicFactor=0, roughnessFactor=0.85)
        actual = dict(expected, baseColorFactor=[0.02217388479338738, 0, 0, 1])
        self.assertTrue(full.matches_source_pbr(actual, expected))
        for change in (dict(baseColorFactor=[0.02217388479338737, 0, 0, 1]),
                       dict(baseColorFactor=[0.02217388479338738, 0, 0, 0.9999999999999999]),
                       dict(roughnessFactor=0.8500000000000001), dict(extra=True)):
            self.assertFalse(full.matches_source_pbr({**actual, **change}, expected))

    def test_all_original_scenes_and_determinism(self):
        base = ROOT / full.BASE
        with tempfile.TemporaryDirectory() as tmp:
            for scene, count, chapters, batches, fallback in (
                ("n19", 829, 13, 29, True),
                ("n20", 1195, 16, 37, False),
                ("n21", 1504, 14, 43, False),
            ):
                with self.subTest(scene=scene):
                    out = Path(tmp) / scene
                    p = full.derive(ROOT, scene, out)
                    self.assertEqual((p["parts"], p["chapters"], p["nativeBatches"]), (count, chapters, batches))
                    self.assertEqual(p["sourceSnapshotsVerified"], chapters + 1)
                    self.assertEqual(p["snapshotFallback"], fallback)
                    self.assertFalse(p["individualReplayPerformed"])
                    self.assertFalse(p["individualHistoricalFramesAvailable"])
                    self.assertLess(p["worldTransformMaxAbsoluteError"], 1e-10)
                    self.assertTrue(p["allNonDerivedNumericPBRVerified"])
                    with zipfile.ZipFile(base / scene / "scene.arcd") as archive:
                        self.assertEqual((out / "model.glb").read_bytes(), archive.read("registration/model.glb"))
                    raw = (out / "steps.json").read_bytes()
                    d = json.loads(raw)
                    self.assertEqual(len(d["steps"]), count)
                    self.assertEqual(len({s["node"] for s in d["steps"]}), count)
                    self.assertTrue(all("not original individual capture" in s["status"] for s in d["steps"]))
                    self.assertEqual(d["perPartReplayVerified"], scene != "n21")
                    expected_menus = {"n19": 121, "n20": 876, "n21": 1360}[scene]
                    self.assertEqual(sum(bool(s["gui"]["menu"]) for s in d["steps"]), expected_menus)
                    self.assertEqual(p["teaching"]["menuCandidateCount"], expected_menus)
                    self.assertTrue(all(s["gui"]["status"] == "candidate-not-executed" and "keys" not in s["gui"] for s in d["steps"]))
                    self.assertTrue(all(s["teaching"]["perPartReplayVerified"] == d["perPartReplayVerified"] for s in d["steps"]))
                    with zipfile.ZipFile(base / scene / "scene.arcd") as archive:
                        paint = json.loads(archive.read("editable/manifest.json"))["paint"]
                        self.assertEqual(d["renderCamera"], paint["renderCamera"])
                        self.assertEqual(d["renderLighting"], paint["renderLighting"])
                        self.assertEqual(d["registration"], json.loads(archive.read("registration/registration.json")))
                    with zipfile.ZipFile(base / scene / "tutorial.zip") as tut:
                        guide = json.loads(tut.read("guide-data.json"))
                        parts = {(st["index"], g["part"]["name"]): g for st in guide["stages"] for g in st["parts"]}
                        for step in d["steps"]:
                            old = parts[step["chapter"], step["name"]]
                            self.assertEqual(step["gui"], old["gui"])
                            for key in ("geometry", "tessellation", "singlePartCLI", "commandIndices"):
                                self.assertEqual(step["teaching"][key], old[key])
                    if scene == "n21":
                        annex = d["glassAnnex"]
                        self.assertEqual(len(annex["nodeIndices"]), 192)
                        self.assertEqual(annex["chapter"], chapters + 1)
                        self.assertEqual(annex["opaqueMaterialPbrLinear"]["roughnessFactor"], 0.18)
                        self.assertEqual(annex["derivedMaterial"]["extensions"]["KHR_materials_transmission"]["transmissionFactor"], 0.94)
                    else:
                        self.assertIsNone(d["glassAnnex"])
                    self.assertEqual(full.derive(ROOT, scene, out), p)
                    self.assertEqual((out / "steps.json").read_bytes(), raw)
                    for name, evidence in p["catalogInputs"].items():
                        b = (base / scene / name).read_bytes()
                        self.assertEqual((full.sha(b), len(b)), (evidence["sha256"], evidence["size"]))

    def fixture(self, tmp, scene="n20"):
        base = Path(tmp) / full.BASE
        (base / scene).mkdir(parents=True)
        shutil.copy(ROOT / full.BASE / "catalog.json", base)
        for name in ("source.zip", "scene.arcd", "tutorial.zip"):
            shutil.copy(ROOT / full.BASE / scene / name, base / scene)
        return base

    def test_checked_archive_uses_the_bytes_it_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "draft").mkdir()
            src = base / "draft/source.zip"
            with zipfile.ZipFile(src, "w") as archive:
                archive.writestr("payload", b"verified")
            original = src.read_bytes()
            record = {"size": len(original), "sha256": full.sha(original)}
            work = {"id": "draft", "files": {"source.zip": record}}

            def replace_after_read(data):
                with zipfile.ZipFile(src, "w") as archive:
                    archive.writestr("payload", b"replacement")
                return hashlib.sha256(data).hexdigest()

            with patch.object(full, "sha", side_effect=replace_after_read), \
                 full.checked_archive(base, work, "source.zip") as checked:
                self.assertEqual(checked.read("payload"), b"verified")
            self.assertNotEqual(src.read_bytes(), original)

    def test_untrusted_archive_fails_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = self.fixture(tmp)
            src = base / "n20/source.zip"
            src.write_bytes(src.read_bytes() + b"tampered")
            output = Path(tmp) / "out"
            with self.assertRaisesRegex(full.EvidenceError, "catalog hash/size mismatch"):
                full.derive(tmp, "n20", output)
            self.assertFalse(output.exists())

    def test_catalog_hash_alone_cannot_hide_native_step_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = self.fixture(tmp)
            src = base / "n20/source.zip"
            edited = base / "n20/changed.zip"
            with zipfile.ZipFile(src) as z, zipfile.ZipFile(edited, "w", zipfile.ZIP_DEFLATED) as w:
                t = json.loads(z.read(full.TRAJECTORY + "trajectory.json"))
                member = full.TRAJECTORY + t["stages"][1]["commands"][0]["argv"][-1]
                for info in z.infolist():
                    raw = z.read(info.filename)
                    if info.filename == member:
                        parts = json.loads(raw)
                        parts[0]["rotation"] = [33, 22, 11]
                        raw = full.json_bytes(parts)
                    w.writestr(info.filename, raw)
            edited.replace(src)
            # Deliberate rehash so the internal snapshot contract must catch it.
            cpath = base / "catalog.json"
            catalog = json.loads(cpath.read_text(encoding="utf-8"))
            work = next(x for x in catalog["works"] if x["id"] == "n20")
            work["files"]["source.zip"] = {"sha256": full.sha(src.read_bytes()), "size": src.stat().st_size}
            cpath.write_bytes(full.json_bytes(catalog))
            output = Path(tmp) / "out"
            with self.assertRaisesRegex(full.EvidenceError, "native cumulative snapshot differs|tutorial batch/source receipt mismatch"):
                full.derive(tmp, "n20", output)
            self.assertFalse(output.exists())

    def test_signed_guide_cannot_promote_unverified_gui(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = self.fixture(tmp)
            tut = base / "n20/tutorial.zip"
            edited = base / "n20/guide-changed.zip"
            with zipfile.ZipFile(tut) as z, zipfile.ZipFile(edited, "w", zipfile.ZIP_DEFLATED) as w:
                lesson = json.loads(z.read("lesson.json"))
                guide = json.loads(z.read("guide-data.json"))
                for d in (lesson, guide):
                    d["stages"][1]["parts"][0]["gui"]["status"] = "verified"
                raw = full.json_bytes(lesson)
                guide["sourceLessonSha256"] = full.sha(raw)
                for info in z.infolist():
                    data = raw if info.filename == "lesson.json" else full.json_bytes(guide) if info.filename == "guide-data.json" else z.read(info.filename)
                    w.writestr(info.filename, data)
            edited.replace(tut)
            cpath = base / "catalog.json"
            catalog = json.loads(cpath.read_text(encoding="utf-8"))
            work = next(x for x in catalog["works"] if x["id"] == "n20")
            work["files"]["tutorial.zip"] = {"sha256": full.sha(tut.read_bytes()), "size": tut.stat().st_size}
            cpath.write_bytes(full.json_bytes(catalog))
            output = Path(tmp) / "out"
            with self.assertRaisesRegex(full.EvidenceError, "unsupported GUI evidence promotion"):
                full.derive(tmp, "n20", output)
            self.assertFalse(output.exists())

    def test_rehashed_guide_cannot_promote_unverified_individual_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = self.fixture(tmp, "n21")
            tut = base / "n21/tutorial.zip"
            edited = base / "n21/rehashed.zip"
            with zipfile.ZipFile(tut) as z, zipfile.ZipFile(edited, "w", zipfile.ZIP_DEFLATED) as w:
                self.assertNotIn("micro-replay-report.json", z.namelist())
                guide = json.loads(z.read("guide-data.json"))
                guide["perPartReplayVerified"] = True
                for info in z.infolist():
                    w.writestr(info.filename, full.json_bytes(guide) if info.filename == "guide-data.json" else z.read(info.filename))
            edited.replace(tut)
            cpath = base / "catalog.json"
            catalog = json.loads(cpath.read_text(encoding="utf-8"))
            work = next(x for x in catalog["works"] if x["id"] == "n21")
            work["files"]["tutorial.zip"] = {"sha256": full.sha(tut.read_bytes()), "size": tut.stat().st_size}
            cpath.write_bytes(full.json_bytes(catalog))
            output = Path(tmp) / "out"
            with self.assertRaisesRegex(full.EvidenceError, "historical individual replay status lacks matching passed report"):
                full.derive(tmp, "n21", output)
            self.assertFalse(output.exists())

    def test_unknown_and_traversal_scene_ids_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "out"
            for scene in ("../n19", "n19/other", "n19\\other", "N19", "", "a"*33):
                with self.subTest(scene=scene), self.assertRaisesRegex(full.EvidenceError, "invalid scene id"):
                    full.derive(ROOT, scene, dest)
            with self.assertRaisesRegex(full.EvidenceError, "unknown/duplicate catalog scene"):
                full.derive(ROOT, "new-scene", dest)
            self.assertFalse(dest.exists())

    def test_new_catalog_scene_does_not_need_hardcoded_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = self.fixture(tmp)
            old = base / "n20"
            new = base / "new-scene"
            old.rename(new)
            cpath = base / "catalog.json"
            catalog = json.loads(cpath.read_text(encoding="utf-8"))
            work = next(w for w in catalog["works"] if w["id"] == "n20")
            work["id"] = "new-scene"
            cpath.write_bytes(full.json_bytes(catalog))
            dest = Path(tmp) / "out"
            proof = full.derive(tmp, "new-scene", dest)
            self.assertEqual(proof["scene"], "new-scene")
            self.assertEqual(proof["parts"], 1195)

    def test_bad_native_world_transform_rejected(self):
        n = {"rotation": [0, 0, 0, 1], "scale": [2, 2, 2], "translation": [0, 0, 0]}
        ident = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
        with self.assertRaisesRegex(full.EvidenceError, "world transform mismatch"):
            full.checked_world_matrix(n, ident, "bad scale")


if __name__ == "__main__":
    unittest.main()
