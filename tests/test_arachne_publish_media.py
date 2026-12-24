"""Publication-only sparse pixel checks; actual FFmpeg, no mocked decoder."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from arachne_publish_media import verify_retained_samples
from arachne_v8_bundle import load, save, sha, sums


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
class PublishMediaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def setup_fixture(self, orientation="landscape"):
        self.width, self.height = (1280, 720) if orientation == "landscape" else (720, 1280)
        self.video = self.bundle / f"example-full-{orientation}.mp4"
        self.sources = []
        self.manifest = {
            "scene": "example", "layout": orientation, "complete": True, "mode": "full",
            "width": self.width, "height": self.height, "fps": 24,
            "totalSteps": 3, "renderedSteps": 3, "encodedFrameCount": 72,
            "shards": [{"range": {"start": 1, "end": 3}}],
            "samples": [], "frames": [],
        }
        self.proof = {
            "complete": True, "scene": "example", "format": orientation,
            "width": self.width, "height": self.height, "fps": 24,
            "totalSteps": 3, "renderedSteps": 3, "durationSeconds": 3,
        }
        colors = ((30, 165, 65), (155, 23, 160), (20, 70, 230))
        for step, rgb in enumerate(colors, 1):
            # Generate a real solid-color PNG, not bytes pretending to be one.
            source = self.root / f"raw-{step}.ppm"
            source.write_bytes(f"P6\n{self.width} {self.height}\n255\n".encode()
                               + bytes(rgb) * (self.width * self.height))
            sample = self.bundle / f"sample-{step:06d}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-threads", "1", "-i", str(source),
                            "-frames:v", "1", "-threads", "1", str(sample)],
                           check=True)
            self.sources.append(sample)
            self.manifest["samples"].append({"step": step, "file": sample.name, "sha256": sha(sample)})
            self.manifest["frames"].append({"step": step, "sha256": sha(sample)})
        self.encode([1, 1, 2, 2, 3, 3])

    def encode(self, order):
        inputs = self.root / "encode"
        inputs.mkdir(exist_ok=True)
        for i, step in enumerate(order, 1):
            shutil.copyfile(self.sources[step - 1], inputs / f"frame-{i:06d}.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-threads", "1",
                        "-framerate", "2", "-start_number", "1",
                        "-i", str(inputs / "frame-%06d.png"), "-vf", "fps=24",
                        "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1",
                        "-pix_fmt", "yuv420p", "-an", str(self.video)],
                       check=True)
        self.refresh_proof()

    def refresh_proof(self):
        video = {"file": self.video.name, "sha256": sha(self.video),
                 "bytes": self.video.stat().st_size}
        self.manifest["video"] = self.proof["video"] = video
        path = self.bundle / "frame-manifest.json"
        save(path, self.manifest)
        sums(self.bundle)
        self.proof["manifestSHA256"] = sha(path)
        self.proof["checksumManifestSHA256"] = sha(self.bundle / "SHA256SUMS")

    def verify(self):
        return verify_retained_samples(self.bundle, self.proof)

    def test_real_landscape_and_reordered_same_length(self):
        self.setup_fixture()
        result = self.verify()
        self.assertEqual(result["sampledSteps"], [1, 2, 3])
        self.assertEqual(result["samplesPerState"], 2)
        self.assertLessEqual(result["maxMeanAbsoluteRGB8Error"], 6)
        self.encode([3, 3, 2, 2, 1, 1])
        # Hashes and duration still match their updated metadata.
        with self.assertRaisesRegex(ValueError, "video differs at step 1, sample 0"):
            self.verify()

    def test_midpoint_pixel_change_caught_even_with_correct_first_sample(self):
        self.setup_fixture()
        self.encode([1, 1, 2, 3, 3, 3])
        with self.assertRaisesRegex(ValueError, "video differs at step 2, sample 1"):
            self.verify()

    def test_missing_shard_midpoint_fails_closed(self):
        self.setup_fixture()
        self.manifest["samples"].pop(1)
        self.sources[1].unlink()
        self.refresh_proof()
        with self.assertRaisesRegex(ValueError, "missing retained shard sample"):
            self.verify()

    def test_portrait(self):
        self.setup_fixture("portrait")
        result = self.verify()
        self.assertEqual(result["sampledSteps"], [1, 2, 3])
        self.assertLessEqual(result["maxMeanAbsoluteRGB8Error"], 6)

    def test_detached_manifest_proof(self):
        self.setup_fixture()
        self.proof["manifestSHA256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "not bound"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
