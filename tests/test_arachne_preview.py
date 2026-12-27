"""The daily preview wrapper must never escalate a plan into a full render."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import subprocess
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import arachne_preview as preview


def fixture(annex=False):
    steps, chapters = [], [{"index": 0, "title": "empty", "partCount": 0, "endPartCount": 0, "revision": 0}]
    for chapter, n in ((1, 8), (2, 4)):
        for i in range(n):
            index = len(steps) + 1
            menu = ["Shift+A", "网格", "立方体"] if i % 2 else None
            steps.append({"node": index - 1, "chapter": chapter, "chapterTitle": f"Chapter {chapter}",
                          "name": f"part-{index}", "params": {"size": [1, 1, 1]},
                          "provenance": {"historicalRevision": chapter},
                          "gui": {"status": "candidate-not-executed", "menu": menu,
                                  "material": {"status": "not-verified"}},
                          "status": "derived-from-native-batch; not original individual capture or verified GUI"})
        chapters.append({"index": chapter, "title": f"Chapter {chapter}", "partCount": n,
                         "endPartCount": len(steps), "revision": chapter, "chapterCue": "复用真几何"})
    glass = {"chapter": 3, "chapterTitle": "Glass derivation", "kind": "material-transform-not-native-part-add",
             "nodeIndices": [3, 4], "derivedMaterial": {"name": "Glass"},
             "status": "not verified UI edit"} if annex else None
    proof = {"stepsSha256": "step-sha", "glbSha256": "glb-sha",
             "catalogInputs": {"scene.arcd": {"sha256": "arc-sha"}}}
    return {"scene": "n21" if annex else "n19", "title": "fixture", "steps": steps,
            "chapters": chapters, "glassAnnex": glass}, proof


def fixture_png_header(i, plan):
    # Minimal byte fixture for manifest/header verification, not a rendered PNG.
    return (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" +
            struct.pack(">II", plan["renderBudget"]["width"], plan["renderBudget"]["height"]) +
            b"\x08\x06\x00\x00\x00\x00\x00\x00\x00" + str(i).encode())


def manifest(plan):
    start, end = [plan["selection"][k] for k in ("firstStep", "lastStep")]
    count = end - start + 1
    return {"status": "passed", "range": {"start": start, "end": end}, "complete": False,
            "frames": [{"step": i, "file": f"frames/{i:06d}.png", "sha256": preview.full.sha(fixture_png_header(i, plan))} for i in range(start, end + 1)],
            "frameCount": count, "renderedDistinctStates": count, "renderedSteps": count,
            "encodedFrameCount": plan["renderBudget"]["encodedFrameCount"],
            **{k: plan["renderBudget"][k] for k in ("width", "height", "fps")},
            "source": {"stepsSha256": "step-sha", "glbSha256": "glb-sha", "archiveSha256": "arc-sha"},
            "video": {"file": "lesson.mp4", "bytes": 9, "sha256": preview.full.sha(b"dummy-mp4")}}


class ArachnePreviewTest(unittest.TestCase):
    def test_default_inspect_has_no_renderer_or_persistent_outputs(self):
        data, proof = fixture()
        seen = []
        def fake_derive(root, scene, out):
            self.assertEqual(scene, "n19")
            seen.append(out)
            out.mkdir()
            (out / "steps.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return proof
        with patch.object(preview.full, "derive", side_effect=fake_derive) as derive,              patch.object(subprocess, "run", side_effect=AssertionError("forbidden renderer/runtime call")) as run:
            plan = preview.inspect_plan(ROOT, "n19")
            derive.assert_called_once()
            run.assert_not_called()
        self.assertFalse(seen[0].exists())
        self.assertTrue(plan["noRenderingPerformed"])
        self.assertEqual([s["step"] for s in plan["selection"]["steps"]], list(range(1, 6)))
        self.assertEqual(plan["selection"]["guiCounts"], {"direct-entry-unsupported": 3, "direct-menu-candidate": 2})
        self.assertEqual(plan["renderBudget"]["exactSamplePlaybackSeconds"], 5)
        self.assertEqual(plan["renderBudget"]["estimatedSampleSecondsBeforeEncoding"], 110)

    def test_multi_chapter_cli_plans_use_one_derivation_and_match_single_plans(self):
        data, proof = fixture(annex=True)
        seen = []
        def fake_derive(root, scene, out):
            seen.append(out)
            out.mkdir()
            (out / "steps.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return proof

        def main_plan(args):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(preview.main(["--root", str(ROOT), "--scene", "n21", *args]), 0)
            return json.loads(output.getvalue())

        with patch.object(preview.full, "derive", side_effect=fake_derive) as derive, \
             patch.object(subprocess, "run", side_effect=AssertionError("forbidden renderer/runtime call")) as run:
            with patch.object(preview, "gui_kind", wraps=preview.gui_kind) as classify:
                many = main_plan(["--chapter", "1", "--chapter", "2", "--chapter", "3"])
                self.assertEqual(classify.call_count, len(data["steps"]))
            derive.assert_called_once()
            self.assertEqual(
                [preview.full.json_bytes(x) for x in many],
                [preview.full.json_bytes(main_plan(["--chapter", str(i)])) for i in (1, 2, 3)])
            self.assertEqual(derive.call_count, 4)
            run.assert_not_called()
        self.assertTrue(all(not path.exists() for path in seen))
        self.assertTrue(all(p["noRenderingPerformed"] for p in many))
        self.assertTrue(all(not p["limits"]["guiVerified"] for p in many))
        self.assertEqual(many[-1]["selection"]["steps"][0]["guiStatus"], "direct-material-edit-unsupported")

    def test_repeated_chapters_do_not_share_mutable_state(self):
        data, proof = fixture()
        with tempfile.TemporaryDirectory() as tmp, patch.object(preview.full, "derive", return_value=proof):
            (Path(tmp) / "steps.json").write_bytes(preview.full.json_bytes(data))
            a, b = preview.derive_plans(ROOT, "n19", tmp, chapters=[2, 2])
        expected = preview.full.json_bytes(a)
        a["selection"]["steps"][0]["params"]["size"].clear()
        a["selection"]["allSceneGuiCounts"].clear()
        a["chapters"][1]["suggestedRanges"].clear()
        a["sourceProof"]["catalogInputs"].clear()
        self.assertEqual(preview.full.json_bytes(b), expected)

    def test_multi_chapter_rejects_ambiguous_range_and_sample_before_derivation(self):
        with patch.object(preview.full, "derive", side_effect=AssertionError("forbidden derivation")) as derive, \
             patch.object(subprocess, "run", side_effect=AssertionError("forbidden renderer/runtime call")) as run, \
             contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                preview.main(["--scene", "n19", "--chapter", "1", "--chapter", "2", "--start", "1"])
            with self.assertRaises(SystemExit):
                preview.main(["--scene", "n19", "--sample", "--chapter", "1", "--chapter", "2",
                              "--out", "/tmp/forbidden", "--runtime", "/tmp/forbidden", "--v8-dir", "/tmp/forbidden"])
            derive.assert_not_called()
            run.assert_not_called()

    def test_chapter_absolute_range_and_annex_stay_separate(self):
        data, proof = fixture(annex=True)
        plan = preview.build_plan(data, proof, chapter=2, seconds=.5)
        self.assertEqual(plan["totalRevealStates"], 13)
        self.assertEqual(plan["selection"]["firstStep"], 9)
        self.assertEqual(plan["selection"]["lastStep"], 12)
        self.assertEqual(plan["chapters"][1]["suggestedRanges"], {
            "beginning": [1, 5], "middle": [2, 6], "end": [4, 8]})
        self.assertEqual(plan["renderBudget"]["encodedFrameCount"], 48)
        glass = preview.build_plan(data, proof, chapter=3)
        g = glass["selection"]["steps"][0]
        self.assertEqual((g["step"], g["affectedNodes"], g["guiStatus"]), (13, 2, "direct-material-edit-unsupported"))
        self.assertFalse(g["guiVerified"])
        self.assertEqual(glass["chapters"][-1]["endPartCount"], 12)
        with self.assertRaisesRegex(ValueError, "empty-project"):
            preview.build_plan(data, proof, chapter=0)
        with self.assertRaisesRegex(ValueError, "allowed 9..12"):
            preview.build_plan(data, proof, chapter=2, start=8, end=10)
        with self.assertRaisesRegex(ValueError, "requires --start"):
            preview.build_plan(data, proof, end=8)
        with self.assertRaisesRegex(ValueError, "full-scene"):
            preview.build_plan(data, proof, start=1, end=13)
        with self.assertRaisesRegex(ValueError, "exceeds 24"):
            preview.resolve_range(100, [], start=2, end=26)
        with self.assertRaisesRegex(ValueError, "positive multiple"):
            preview.build_plan(data, proof, seconds=.1)
        with self.assertRaisesRegex(ValueError, "even integers"):
            preview.build_plan(data, proof, width=961)

    def test_scratch_isolated_and_sample_invokes_only_shared_bounded_renderer(self):
        data, proof = fixture()
        plan = preview.build_plan(data, proof, start=4, end=6, width=540, height=960)
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            v8 = t / "v8"
            v8.mkdir()
            (v8 / "lesson-visuals.mjs").touch()
            runtime = t / "runtime"
            runtime.mkdir()
            explicit = t / "node.exe"
            explicit.touch()
            desc = {"resources": str(runtime), "node": str(explicit), "nodeSource": "external",
                    "nodeVersion": "24.22.3", "platform": "windows-x64", "version": "0.4.0"}
            derived = t / "verified"
            derived.mkdir()
            out = preview.fresh_scratch(ROOT, t / "sample")
            with self.assertRaisesRegex(ValueError, "outside the repository"):
                preview.fresh_scratch(ROOT, ROOT / "scratch")
            with self.assertRaisesRegex(ValueError, "already exists"):
                preview.fresh_scratch(ROOT, runtime)
            def fake_render(cmd, check):
                self.assertTrue(check)
                self.assertEqual(cmd[0], str(explicit))
                self.assertTrue(cmd[1].endswith("arachne_native_render.mjs"))
                flags = dict(zip(cmd[2::2], cmd[3::2]))
                self.assertEqual(flags["--mode"], "legacy-fixed")
                self.assertEqual((flags["--start"], flags["--end"]), ("4", "6"))
                self.assertEqual(flags["--runtime"], str(runtime))
                self.assertEqual(flags["--v8-dir"], str(v8.resolve()))
                self.assertEqual((flags["--width"], flags["--height"]), ("540", "960"))
                self.assertEqual(json.loads(Path(flags["--runtime-descriptor"]).read_text(encoding="utf-8")), desc)
                self.assertTrue(Path(flags["--archive"]).as_posix().endswith("n19/scene.arcd"))
                r = Path(flags["--out"])
                r.mkdir()
                m = manifest(plan)
                (r / "frames").mkdir()
                for f in m["frames"]:
                    (r / f["file"]).write_bytes(fixture_png_header(f["step"], plan))
                (r / "lesson.mp4").write_bytes(b"dummy-mp4")
                (r / "frame-manifest.json").write_text(json.dumps(m))
            with patch("arachne_runtime.resolve_runtime", return_value=desc) as resolve, \
                 patch.object(subprocess, "run", side_effect=fake_render) as run, \
                 patch.object(preview, "verify_original_inputs") as immutable:
                result = preview.render_sample(ROOT, "n19", derived, out, runtime, v8, plan, node_path=explicit)
                resolve.assert_called_once_with(runtime, node=explicit)
                run.assert_called_once()
                self.assertEqual(immutable.call_count, 2)
            self.assertEqual(result["renderedStates"], 3)
            self.assertTrue(result["sourceArchivesUnchanged"])
            self.assertEqual(json.loads((out / "preview-result.json").read_text(encoding="utf-8"))["status"], "passed")
            r = out / "render"
            m = json.loads((r / "frame-manifest.json").read_bytes())
            f = m["frames"][0]
            wrong = fixture_png_header(f["step"], {"renderBudget": {"width": 960, "height": 540}})
            (r / f["file"]).write_bytes(wrong)
            f["sha256"] = preview.full.sha(wrong)
            (r / "frame-manifest.json").write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError, "PNG extent mismatch"):
                preview.verify_sample_manifest(r, plan)
            # Failure is recorded once, never retried with broader/full sample.
            failout = t / "failed"
            with patch("arachne_runtime.resolve_runtime", return_value=desc), \
                 patch.object(preview, "verify_original_inputs"), \
                 patch.object(subprocess, "run", side_effect=subprocess.CalledProcessError(1, ["native"])) as run:
                with self.assertRaises(subprocess.CalledProcessError):
                    preview.render_sample(ROOT, "n19", derived, failout, runtime, v8, plan)
                run.assert_called_once()
            self.assertEqual(json.loads((failout / "preview-result.json").read_text(encoding="utf-8"))["status"], "failed")

    def test_unknown_and_unsafe_scene_fail_before_runtime_or_render(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            t = Path(tmp)
            out = t / "sample"
            common = ["--root", str(ROOT), "--sample", "--out", str(out), "--runtime", str(t / "runtime"),
                      "--v8-dir", str(t / "v8"), "--node", str(t / "node.exe")]
            # Generic valid syntax reaches catalog validation; unsafe path
            # syntax fails at parse. Neither may call the runtime or renderer.
            with patch.object(subprocess, "run", side_effect=AssertionError("unexpected child process")) as run:
                for sid in ("unpublished-fixture-scene", "../unsafe"):
                    with self.assertRaises(SystemExit) as err:
                        preview.main(common + ["--scene", sid])
                    self.assertEqual(err.exception.code, 2)
                    self.assertFalse(out.exists())
                run.assert_not_called()

    def test_source_archive_immutability_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            base = t / preview.full.BASE / "n19"
            base.mkdir(parents=True)
            raw = b"original-artwork"
            (base / "scene.arcd").write_bytes(raw)
            proof = {"catalogInputs": {"scene.arcd": {"sha256": preview.full.sha(raw), "size": len(raw)}}}
            preview.verify_original_inputs(t, "n19", proof)
            (base / "scene.arcd").write_bytes(raw + b"changed")
            with self.assertRaisesRegex(ValueError, "original archive changed"):
                preview.verify_original_inputs(t, "n19", proof)

    def test_manifest_rejects_wrong_resolution(self):
        data, proof = fixture()
        plan = preview.build_plan(data, proof, start=3, end=5, width=540, height=960)
        bad = manifest(plan)
        bad.update(width=960, height=540)
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            (r / "frame-manifest.json").write_text(json.dumps(bad))
            with self.assertRaisesRegex(ValueError, "resolution/FPS"):
                preview.verify_sample_manifest(r, plan)

    def test_manifest_rejects_empty_encoded_video(self):
        data, proof = fixture()
        plan = preview.build_plan(data, proof, start=3, end=5)
        bad = manifest(plan)
        bad["video"].update(bytes=0, sha256=preview.full.sha(b""))
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            (r / "frames").mkdir()
            for frame in bad["frames"]:
                (r / frame["file"]).write_bytes(fixture_png_header(frame["step"], plan))
            (r / "lesson.mp4").write_bytes(b"")
            (r / "frame-manifest.json").write_text(json.dumps(bad))
            with self.assertRaisesRegex(ValueError, "video is empty"):
                preview.verify_sample_manifest(r, plan)

    def test_manifest_rejects_extra_step(self):
        data, proof = fixture()
        plan = preview.build_plan(data, proof, start=3, end=5)
        bad = manifest(plan)
        bad["frames"].append({"step": 6})
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            (r / "frame-manifest.json").write_text(json.dumps(bad))
            with self.assertRaisesRegex(ValueError, "frame indices"):
                preview.verify_sample_manifest(r, plan)


if __name__ == "__main__":
    unittest.main()
