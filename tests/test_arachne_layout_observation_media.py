"""Observation encoding proofs, independent of source grouping policy."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import arachne_layout_observation_media as media


def as_bytes(value):
    return json.dumps(value,sort_keys=True).encode()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class MediaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.original = self.folder/"original.mp4"
        self.summary = self.folder/"observation.mp4"
        self.make_movie(self.original, "testsrc2", 72)
        self.source = as_bytes({"schema":"arachne-full-derived-v1", "steps":[{},{},{}]})
        self.manifest = as_bytes({"schema":"arachne-native-v8-merged-v1","mode":"full","complete":True,
                                  "source":{"stepsSha256":media.digest(self.source)},
                                  "totalSteps":3,"fps":24,"renderedSteps":3,
                                  "frames":[{"step":i,"visible":i} for i in range(1,4)],
                                  "width":64,"height":48,"encodedFrameCount":72,
                                  "video":{"file":self.original.name,"sha256":media.sha(self.original),
                                           "bytes":self.original.stat().st_size}})
        self.manifest_sha = media.digest(self.manifest)
        self.plan = {"schema":"layout-observation-proof-sampling-v2", "fps":24,"sourceRange":[1,3],
                     "sourceStepsSha256":media.digest(self.source),"sourceManifestSha256":self.manifest_sha,
                     "sampledSequence":[{"step":1,"sourceFrame":12,"holdFrames":24,"startFrame":0,"endFrame":24},
                                        {"step":3,"sourceFrame":60,"holdFrames":6,"startFrame":24,"endFrame":30}],
                     "encodedFrameCount":30,"complete":False}
        self.patcher = patch.object(media,"build_observation",return_value=self.plan)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    @staticmethod
    def make_movie(path, source, frames):
        subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-f","lavfi",
                        "-i",f"{source}=size=64x48:rate=24","-frames:v",str(frames),
                        "-pix_fmt","yuv420p","-c:v","libx264","-crf","0","-an","-y",str(path)],
                       check=True)

    def args(self):
        return (self.source,self.manifest,self.original,self.manifest_sha,self.summary)

    def test_exact_source_frame_mapping_round_trip(self):
        receipt = media.build_media(*self.args())
        self.assertEqual(receipt["exactDecodedFrames"],30)
        self.assertFalse(receipt["publicReleaseEligible"])
        self.assertEqual(receipt["decodedSamples"][0]["sourceFrame"],12)
        self.assertEqual(receipt["decodedSamples"][1]["outputFrameRange"],[24,30])
        self.assertNotEqual(*[x["decodedYuvSha256"] for x in receipt["decodedSamples"]])
        self.assertEqual(media.verify_media(*self.args(),receipt),receipt)

    def test_rejects_tampered_source_manifest_video_and_mapping(self):
        receipt = media.build_media(*self.args())
        wrong = copy.deepcopy(receipt)
        wrong["plan"]["sampledSequence"][0]["sourceFrame"] = 13
        with self.assertRaisesRegex(ValueError,"candidate"):
            media.verify_media(*self.args(),wrong)
        with self.assertRaisesRegex(ValueError,"source manifest SHA"):
            media.verify_media(self.source,self.manifest,self.original,"0"*64,self.summary,receipt)
        with self.assertRaisesRegex(ValueError,"manifest source SHA"):
            media.verify_media(self.source+b" ",self.manifest,self.original,self.manifest_sha,self.summary,receipt)
        self.original.write_bytes(self.original.read_bytes()+b"changed")
        with self.assertRaisesRegex(ValueError,"original video SHA"):
            media.verify_media(*self.args(),receipt)

    def test_web_mode_revalidates_standard_profile_and_rejects_forged_pixels(self):
        scratch = self.folder / "metrics [test],dir"
        scratch.mkdir()
        with patch.object(tempfile, "tempdir", str(scratch)):
            receipt = media.build_media(*self.args(), profile="web")
        self.assertEqual(receipt["codecProfile"],"h264-high-yuv420p")
        self.assertNotIn("exactDecodedFrames",receipt)
        self.assertEqual(receipt["pixelVerification"]["framesCompared"],30)
        self.assertEqual(media.verify_media(*self.args(),receipt,profile="web"),receipt)
        with self.assertRaises(ValueError):
            media.verify_media(*self.args(),receipt)
        subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-f","lavfi","-i",
                        "color=size=64x48:rate=24","-frames:v","30","-pix_fmt","yuv420p",
                        "-c:v","libx264","-profile:v","high","-qp","1","-an","-y",str(self.summary)],
                       check=True)
        receipt["outputVideo"].update(sha256=media.sha(self.summary),bytes=self.summary.stat().st_size)
        with self.assertRaisesRegex(ValueError,"decoded web output frame"):
            media.verify_media(*self.args(),receipt,profile="web")

    def test_pixel_tamper_rejected_even_when_receipt_hash_recomputed(self):
        receipt = media.build_media(*self.args())
        self.make_movie(self.summary,"color",30)
        receipt["outputVideo"].update(sha256=media.sha(self.summary),bytes=self.summary.stat().st_size)
        with self.assertRaisesRegex(ValueError,"decoded output frame"):
            media.verify_media(*self.args(),receipt)


if __name__=="__main__":
    unittest.main()
