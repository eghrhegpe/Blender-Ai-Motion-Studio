"""A cover-only upgrade must preserve all original media and bind the final frame."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import prepare_procedural_cover as pc


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class ProceduralCoverRelease(unittest.TestCase):
    def test_verified_upgrade_and_negative_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cid = "quarry-procedural"
            source = root / "courses" / cid / f"{cid}.json"
            source.parent.mkdir(parents=True)
            source.write_text(json.dumps({"kind": "procedural", "film": {"frames": 2}}))
            original = root / "old"
            original.mkdir()
            (original / "index.html").write_text("<html>original</html>")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "testsrc2=s=160x90:r=2", "-frames:v", "2", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-threads", "1", str(original / "lesson.mp4")], check=True)
            old = dict(course=cid, version="V1", source=dict(kind="github-release", repo=pc.REPO,
                       tag=f"course-{cid}-V1"), publication_kind="procedural", course_sha256=pc.meta(source)["sha256"],
                       viewer=dict(html="index.html", video="lesson.mp4"),
                       assets={p.name: pc.meta(p) for p in original.iterdir()})
            idx = {"artifacts": [old]}
            folder = root / "new"
            with patch.object(pc.ri, "load_index", return_value=idx), patch.object(pc, "verify_public"), \
                 patch.object(pc, "download", side_effect=lambda tag, name: (original / name).read_bytes()), \
                 patch.object(pc, "load_bound"):
                item = pc.prepare(old["source"]["tag"], "V2", folder, root=root)
                self.assertEqual(item["cover_provenance"]["frame"], 1)
                self.assertEqual(item["cover_provenance"]["frame_role"], "completion")
                for name, digest in old["assets"].items():
                    self.assertEqual(item["assets"][name], digest)
                    self.assertEqual(pc.meta(folder / name), digest)
                self.assertEqual(item, pc.prepare(old["source"]["tag"], "V2", folder, root=root, check=True))
                side = folder / "completion-frame.webp.json"
                good = side.read_bytes()
                data = json.loads(good)
                data["frame_role"] = "intro"
                side.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, "provenance"):
                    pc.prepare(old["source"]["tag"], "V2", folder, root=root, check=True)
                side.write_bytes(good)
                extra = folder / "extra.txt"
                extra.write_text("not registered")
                with self.assertRaisesRegex(ValueError, "inventory"):
                    pc.prepare(old["source"]["tag"], "V2", folder, root=root, check=True)
                extra.unlink()
                video = folder / "lesson.mp4"
                raw = bytearray(video.read_bytes())
                raw[-1] ^= 1
                video.write_bytes(raw)
                with self.assertRaisesRegex(ValueError, "checksum"):
                    pc.prepare(old["source"]["tag"], "V2", folder, root=root, check=True)


if __name__ == "__main__":
    unittest.main()
