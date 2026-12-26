"""The public site may mirror a derived summary only from its canonical release."""
import hashlib,json,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"scripts"),str(ROOT/"engine")]
import arachne_release_index as index
from tests.test_arachne_layout_observation import fixture,bind

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
class SiteObservationTests(unittest.TestCase):
    def test_real_stage_and_reject_stale_tampered_projection(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            raw,m=bind(fixture());(folder/"steps.json").write_bytes(raw)
            original=folder/"fixture-full-landscape.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=64x48:rate=24",
                            "-frames:v",str(m["encodedFrameCount"]),"-c:v","libx264","-pix_fmt","yuv420p","-an",str(original)],check=True)
            m.update(width=64,height=48,video={"file":original.name,"bytes":original.stat().st_size,"sha256":index.file_hash(original)})
            manifest=folder/"frame-manifest.json";manifest.write_text(json.dumps(m))
            row={"scene":"fixture","format":"landscape","video":m["video"],"manifestSHA256":index.file_hash(manifest)}
            r=index.stage_layout_observation(row,folder,index.MAX_LAYOUT_OBSERVATION_BYTES)
            shown=index.inspect_layout_observation(row,folder,r)
            self.assertEqual(shown["plan"]["chapter"],2)
            self.assertFalse(shown["plan"]["complete"])
            self.assertEqual(index.file_hash(shown["mirror"]),r["video"]["sha256"])
            self.assertIsNone(index.inspect_layout_observation(row,folder,None))
            # Recompute receipt SHA after altering the plan; source plan independently re-derived.
            p=shown["receipt"];old=p.read_bytes()
            proof=json.loads(old)
            self.assertEqual(proof["codecProfile"],"h264-high-yuv420p")
            self.assertLessEqual(proof["pixelVerification"]["maxDecodedMse"]["y"],0.25)
            wrong=json.loads(old);wrong["pixelVerification"]["maxDecodedMse"]["y"]=1
            p.write_text(json.dumps(wrong))
            with self.assertRaisesRegex(ValueError,"mobile codec verification"):
                index.inspect_layout_observation(row,folder,{**r,"receiptSha256":index.file_hash(p)})
            changed=json.loads(old);changed["plan"]["sampledSequence"][0]["sourceFrame"]+=1
            p.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError,"wrong observation timing"):
                index.inspect_layout_observation(row,folder,{**r,"receiptSha256":index.file_hash(p)})
            p.write_bytes(old)
            with shown["mirror"].open("ab") as f:f.write(b"corrupt")
            with self.assertRaisesRegex(ValueError,"observation file digest"):
                index.inspect_layout_observation(row,folder,r)
