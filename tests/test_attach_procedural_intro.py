# test-suite: unit
"""Proof that a concept shot does not displace or recode the original trace."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from attach_procedural_intro import attach, sha, hashes


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg needed for real frame test')
class IntroAttachTest(unittest.TestCase):
    def test_stream_copy_and_wrong_source_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def movie(name, source, frames):
                path=root/name
                subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',source,
                                '-frames:v',str(frames),'-c:v','libx264','-threads','1',
                                '-pix_fmt','yuv420p','-an',str(path)],check=True,timeout=30)
                return path
            intro=movie('intro.mp4','color=red:size=32x32:rate=24',12)
            body=movie('body.mp4','testsrc2=size=32x32:rate=24',24)
            before=sha(body)
            out=root/'bundle'
            report=attach(intro,body,out,fps=24,lead_frames=12,geometry_frames=24,geometry_sha256=before)
            self.assertEqual(report['decodedGeometryFramesIdentical'],24)
            self.assertEqual(hashes(out/'lesson-intro.mp4'),hashes(intro)+hashes(body))
            self.assertEqual(sha(body),before)
            with self.assertRaisesRegex(ValueError,'digest'):
                attach(intro,body,root/'bad',fps=24,lead_frames=12,geometry_frames=24,geometry_sha256='0'*64)
            with self.assertRaisesRegex(ValueError,'time axis'):
                attach(intro,body,root/'bad2',fps=24,lead_frames=13,geometry_frames=24,geometry_sha256=before)
            self.assertFalse((root/'bad').exists()); self.assertFalse((root/'bad2').exists())


if __name__=='__main__': unittest.main()
