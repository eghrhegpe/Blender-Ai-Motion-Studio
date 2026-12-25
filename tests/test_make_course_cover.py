# test-suite: unit
"""A cover is an exact film frame, never a second typography pipeline."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from PIL import Image
from tools.make_course_cover import make_cover,digest,decode_frame


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"media tools required")
class FilmCoverTest(unittest.TestCase):
    def test_exact_lossless_frame_and_negative_controls(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);film=root/'source.mp4';out=root/'cover.webp'
            subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','testsrc2=size=160x90:rate=24','-frames:v','3','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',str(film)],check=True,timeout=30)
            binding={'course':'fixture','release':'V1','source_video_sha256':digest(film),'frame':1}
            report=make_cover(film,out,**binding)
            self.assertEqual(report['frame'],1)
            with Image.open(out) as cover:
                self.assertEqual(cover.convert('RGB').tobytes(),decode_frame(film,1).tobytes())
            self.assertEqual(make_cover(film,out,**binding,check=True),report)
            with self.assertRaisesRegex(ValueError,'SHA-256'):
                make_cover(film,out,**{**binding,'source_video_sha256':'0'*64},check=True)
            with self.assertRaisesRegex(ValueError,'pixels differ'):
                make_cover(film,out,**{**binding,'frame':0},check=True)
            # Same dimensions but wrong image must fail, not be tolerated as a title frame.
            Image.new('RGB',(1200,675),'red').save(out,'WEBP',lossless=True)
            with self.assertRaisesRegex(ValueError,'pixels differ'):
                make_cover(film,out,**binding,check=True)
