"""Small/large boundary regression for the real V8 producer and publication gate.

A tiny synthetic already-derived input and synthetic screenshots replace native
geometry and WebGL only. Planning, SHA checks, shard video/proof construction,
ffmpeg decode/parity, concat, the output manifest and publication verification
all run through production helpers. These are pipeline, not native-render tests.
"""
import copy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import arachne_v8_bundle as bundle
import arachne_publish_existing as publication


class SmallBundleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def make_derived(self, folder, count):
        folder.mkdir(parents=True)
        data = {"schema": "arachne-full-derived-v1", "steps": [
            {"node": i, "name": f"part-{i}", "params": {}, "gui": {}}
            for i in range(count)
        ], "glassAnnex": None}
        bundle.save(folder / "steps.json", data)
        (folder / "model.glb").write_bytes(b"synthetic already-derived geometry")
        proof = {
            "scene": "small-scene",
            "parts": count,
            "allOriginalNodeMappingsVerified": True,
            "stepsSha256": bundle.sha(folder / "steps.json"),
            "glbSha256": bundle.sha(folder / "model.glb"),
            "catalogInputs": {
                "source.zip": {"sha256": "b" * 64},
                "scene.arcd": {"sha256": "a" * 64},
                "tutorial.zip": {"sha256": "c" * 64},
            },
        }
        bundle.save(folder / "proof.json", proof)
        return proof

    def test_source_rejects_empty_inconsistent_or_unverified(self):
        folder = self.root / "derived"
        proof = self.make_derived(folder, 0)
        with self.assertRaisesRegex(ValueError, "invalid native source proof"):
            bundle.source(folder)
        good = self.make_derived(self.root / "valid", 1)
        path = self.root / "valid"
        self.assertEqual(bundle.source(path)[2], 1)
        for change in (
            {"parts": -1},
            {"parts": 2},
            {"allOriginalNodeMappingsVerified": False},
        ):
            with self.subTest(change=change):
                bundle.save(path / "proof.json", {**good, **change})
                with self.assertRaisesRegex(ValueError, "invalid native source proof"):
                    bundle.source(path)
        bundle.save(path / "proof.json", {**good, "stepsSha256": "f" * 64})
        with self.assertRaisesRegex(ValueError, "source mismatch"):
            bundle.source(path)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "requires ffmpeg/ffprobe")
    def test_1_3_5_6_full_and_smoke_through_producer(self):
        from PIL import Image
        colors = [
            (32, 96, 160), (224, 96, 32), (96, 192, 64),
            (160, 32, 192), (224, 192, 96), (32, 192, 192),
        ]
        receipt = {"scene": "small-scene", "format": "landscape"}

        for total in (1, 3, 5, 6):
            with self.subTest(total=total):
                # One-state full publication exercises the production
                # landscape resolution. All other producer paths use the
                # verifier's own thumbnail size to keep routine CI cheap.
                width, height = (1280, 720) if total == 1 else (96, 54)
                work = self.root / str(total)
                derived = work / "derived"
                self.make_derived(derived, total)
                catalog = work / "docs/media/arachne"
                catalog.mkdir(parents=True)
                bundle.save(catalog / "catalog.json", {"works": [{"id": "small-scene"}]})
                shards = work / "shards"
                shards.mkdir()

                # Only native derivation is substituted; plan() still derives
                # ranges from the validated source and its original part count.
                def staged_derive(root, scene, out):
                    self.assertEqual(scene, "small-scene")
                    shutil.copytree(derived, out)

                for mode in ("full", "smoke"):
                    with self.subTest(mode=mode):
                        plan_dir = work / mode
                        with patch("arachne_full.derive", side_effect=staged_derive):
                            bundle.plan(SimpleNamespace(root=work,
                                scene="small-scene", mode=mode, layout="landscape",
                                shard_size=3, out=plan_dir))
                        native = plan_dir / "small-scene"
                        _, _, actual_total, digests = bundle.source(native)
                        self.assertEqual(actual_total, total)
                        plan = bundle.load(plan_dir / "plan.json")
                        target = total if mode == "full" else min(total, 5)
                        expected = list(range(1, target + 1))
                        actual = [i for r in plan["ranges"]
                                  for i in range(r["start"], r["end"] + 1)]
                        self.assertEqual(actual, expected)

                        # Reuse exact same synthetic captures for identical
                        # ranges shared by smoke/full, just as immutable shard
                        # evidence is independent of the eventual bundle mode.
                        for r in plan["ranges"]:
                            start, end = r["start"], r["end"]
                            destination = shards / f"v8-shard-{r['id']}-landscape"
                            if destination.exists():
                                continue
                            render = work / f"capture-{start}-{end}"
                            (render / "frames").mkdir(parents=True)
                            records = []
                            for i in range(start, end + 1):
                                file = f"frames/{i:06d}.png"
                                Image.new("RGB", (width, height), colors[i - 1]).save(render / file)
                                digest = bundle.sha(render / file)
                                records.append({"step": i, "file": file, "sha256": digest,
                                    "nativeCaptureSha256": digest, "visible": i,
                                    "node": i - 1, "name": f"part-{i - 1}",
                                    "totalParts": total, "glassApplied": False,
                                    "glassObjects": 0, "glassMaterial": None,
                                    "hasHistoricalKeys": False, "guiCandidate": False})
                            size = len(records)
                            video = render / "lesson.mp4"
                            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                                "-framerate", "1", "-start_number", str(start),
                                "-i", str(render / "frames/%06d.png"), "-vf", "fps=24",
                                "-c:v", "libx264", "-threads", "1", "-preset", "ultrafast",
                                "-crf", "20", "-pix_fmt", "yuv420p", "-an",
                                "-frames:v", str(size * 24), str(video)], check=True)
                            bundle.save(render / "frame-manifest.json", {
                                "schema": "arachne-fixed-part-render-v1", "complete": start == 1 and end == total,
                                "renderer": "arachne-native-v8", "status": "passed",
                                "provenance": {"runtimeVersion": "0.4.0",
                                    "v8Commit": "853a9a6f6cd2e38b01aee0f79e3d8037efdcc359"},
                                "source": digests, "totalParts": total, "totalSteps": total,
                                "range": {"start": start, "end": end},
                                "width": width, "height": height, "fps": 24,
                                "secondsPerPart": 1, "frameCount": size,
                                "renderedSteps": size, "renderedDistinctStates": size,
                                "encodedFrameCount": size * 24, "durationSeconds": size,
                                "video": {"file": "lesson.mp4", "sha256": bundle.sha(video),
                                          "bytes": video.stat().st_size},
                                "frames": records,
                            })
                            bundle.shard(SimpleNamespace(input=native, render=render,
                                out=destination, start=start, end=end, width=width, height=height))

                        output = work / f"bundle-{mode}"
                        bundle.combine(SimpleNamespace(input=native, plan=plan_dir / "plan.json",
                            shards=shards, out=output, scene="small-scene", mode=mode,
                            layout="landscape", width=width, height=height))
                        manifest = bundle.load(output / "frame-manifest.json")
                        self.assertEqual(manifest["complete"], mode == "full")
                        self.assertEqual(manifest["mode"], mode)
                        self.assertEqual(manifest["renderedSteps"], target)
                        self.assertEqual([f["step"] for f in manifest["frames"]], expected)
                        self.assertEqual(manifest["encodedFrameCount"], target * 24)
                        self.assertTrue(manifest["mergedDecodedSampleParity"])
                        self.assertEqual(manifest["sampledFramesPerState"], 2)
                        self.assertEqual(manifest["video"]["file"],
                                         f"small-scene-{mode}-landscape.mp4")
                        if mode == "full" and total == 1:
                            result = publication.verify_bundle(output, native, receipt)
                            self.assertTrue(result["complete"])
                            self.assertEqual(result["renderedSteps"], total)
                        elif mode == "smoke":
                            # Even when <=5, smoke has the same visible-state
                            # count as full but is never publication-eligible.
                            with self.assertRaisesRegex(ValueError, "not the requested complete"):
                                publication.verify_bundle(output, native, receipt)

                if total == 6:
                    full = work / "full"
                    malformed = copy.deepcopy(bundle.load(full / "plan.json"))
                    malformed["ranges"][1]["start"] += 1
                    bad_plan = work / "gap.json"
                    bundle.save(bad_plan, malformed)
                    with self.assertRaisesRegex(ValueError, "gap or overlap"):
                        bundle.combine(SimpleNamespace(input=full / "small-scene",
                            plan=bad_plan, shards=shards, out=work / "bad-bundle",
                            scene="small-scene", mode="full", layout="landscape",
                            width=width, height=height))
                    self.assertFalse((work / "bad-bundle").exists())


if __name__ == "__main__":
    unittest.main()
