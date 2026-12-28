"""Unit tests for tools/verify_frames.py (L3 preview failure frame extraction)."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import verify_frames  # noqa: E402


class VerifyFramesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.render = self.tmp / "render"
        (self.render / "frames").mkdir(parents=True)
        for i in (1, 2, 12, 13, 14, 15, 16, 17):
            (self.render / "frames" / f"{i:06d}.png").write_bytes(b"png-%d" % i)
        self.dest = self.tmp / "evidence" / "preview-frames"

    def test_indices_reported_zero_based_and_deduped(self):
        log = ("ValueError: native detail insufficient projected magnification at step 4, "
               "output frame 0: 1.1x\n"
               "ValueError: chapter native raster reference mismatch at frame 12\n"
               "ValueError: chapter native raster reference mismatch at frame 12\n"
               + str({"outputFrame": 5, "step": 9}))
        self.assertEqual(verify_frames.frame_indices(log), [0, 12, 5])

    def test_indices_limit_and_cap(self):
        log = "\n".join(f"output frame {i}" for i in range(20))
        self.assertEqual(verify_frames.frame_indices(log), [0, 1, 2])
        self.assertEqual(verify_frames.frame_indices(log, limit=2), [0, 1])
        self.assertEqual(verify_frames.frame_indices(log, limit=99), list(range(5)))
        self.assertEqual(verify_frames.frame_indices(log, limit=0), [])
        self.assertEqual(verify_frames.frame_indices("no frame here"), [])
        self.assertEqual(verify_frames.frame_indices(None), [])

    def test_png_is_one_based_and_safe(self):
        png = verify_frames.frame_png(self.render, 12)
        self.assertEqual(png.name, "000013.png")
        self.assertNotEqual(png.name, "000012.png")
        for bad in (-1, 2, 10**6, True, "12", None):
            self.assertIsNone(verify_frames.frame_png(self.render, bad))
        (self.tmp / "outside.png").write_bytes(b"x")
        self.assertIsNone(verify_frames.frame_png(self.tmp / "..", 0))

    def test_collect_copies_correct_frames_and_limits(self):
        log = self.tmp / "L3-preview.log"
        log.write_text("Traceback...\nValueError: ... output frame 12: 1.2x\n", encoding="utf-8")
        self.assertEqual(verify_frames.collect_failed_frames(log, self.render, self.dest),
                         ["000013.png"])
        self.assertEqual((self.dest / "000013.png").read_bytes(), b"png-13")

        log.write_text("output frame 12\nat frame 1\nat frame 11\noutput frame 14\n", encoding="utf-8")
        self.assertEqual(verify_frames.collect_failed_frames(log, self.render, self.dest, limit=3),
                         ["000013.png", "000002.png", "000012.png"])
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()),
                         ["000002.png", "000012.png", "000013.png"])

    def test_indices_ignore_at_frame_inside_words(self):
        log = ("unsupported format frame 99\n"
               "ValueError: chapter native raster reference mismatch at frame 12\n")
        self.assertEqual(verify_frames.frame_indices(log), [12])

    def test_collect_skips_missing_frames_without_spending_limit(self):
        log = self.tmp / "missing-first.log"
        log.write_text("output frame 2\noutput frame 3\noutput frame 4\n"
                       "output frame 5\noutput frame 6\noutput frame 7\n"
                       "output frame 12\noutput frame 13\noutput frame 14\n", encoding="utf-8")
        self.assertEqual(verify_frames.collect_failed_frames(log, self.render, self.dest, limit=2),
                         ["000013.png", "000014.png"])
        self.assertEqual((self.dest / "000013.png").read_bytes(), b"png-13")

    def test_collect_tolerates_missing_log_and_bad_input(self):
        self.assertEqual(verify_frames.collect_failed_frames(self.tmp / "missing.log",
                                                             self.render, self.dest), [])
        log = self.tmp / "bad.log"
        log.write_text("output frame 999\noutput frame ../../outside\noutput frame -1\n",
                       encoding="utf-8")
        self.assertEqual(verify_frames.collect_failed_frames(log, self.render, self.dest), [])
        self.assertFalse(self.dest.exists())

    def test_collect_reads_only_tail_of_large_log(self):
        log = self.tmp / "big.log"
        log.write_bytes(b"noise\n" * 60000 + b"output frame 0\n")
        self.assertEqual(verify_frames.collect_failed_frames(log, self.render, self.dest),
                         ["000001.png"])


if __name__ == "__main__":
    unittest.main()