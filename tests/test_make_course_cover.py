# test-suite: unit
"""A cover is an exact film frame, never a second typography pipeline."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from PIL import Image
from tools.make_course_cover import make_cover,digest,decode_frame,CONTAIN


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

    def test_explicit_contain_preserves_square_and_rejects_crop(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);film=root/'square.mp4';out=root/'cover.webp'
            subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','testsrc2=size=160x160:rate=24','-frames:v','3','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',str(film)],check=True,timeout=30)
            binding={'course':'fixture','release':'V2','source_video_sha256':digest(film),'frame':1}
            with self.assertRaisesRegex(ValueError,'no silent crop'):
                make_cover(film,out,**binding)
            with self.assertRaisesRegex(ValueError,'unsupported'):
                make_cover(film,out,**binding,resize='Pillow LANCZOS, RGB, centered 16:9 safe area')
            report=make_cover(film,out,**binding,resize=CONTAIN)
            self.assertEqual(report['resize'],CONTAIN)
            self.assertEqual(make_cover(film,out,**binding,resize=CONTAIN,check=True),report)
            raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(film),'-map','0:v:0','-vf',r'select=eq(n\,1)','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-threads','1','-'],timeout=30)
            full=Image.frombytes('RGB',(160,160),raw)
            expected=Image.new('RGB',(1200,675),(14,20,24))
            expected.paste(full.resize((675,675),Image.Resampling.LANCZOS),(262,0))
            with Image.open(out) as cover:
                self.assertEqual(cover.convert('RGB').tobytes(),expected.tobytes())
            full.crop((0,35,160,125)).resize((1200,675),Image.Resampling.LANCZOS).save(out,'WEBP',lossless=True)
            with self.assertRaisesRegex(ValueError,'pixels differ'):
                make_cover(film,out,**binding,resize=CONTAIN,check=True)
