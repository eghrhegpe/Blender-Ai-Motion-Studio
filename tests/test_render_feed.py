"""Frame-feed diagnostics are independent of Blender and FFmpeg processes."""
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import render_feed

from engine.render_feed import feed_frames


class RenderFeedTest(unittest.TestCase):
    def test_same_bytes_and_order_with_or_without_profiling(self):
        class Frame:
            def __init__(self, n):
                self.n = n

            def tobytes(self):
                return bytes([self.n]) * 3

        def run(stats):
            dest = io.BytesIO()
            progress = []
            feed_frames(Frame, 5, dest, progress.append, interval=2, stats=stats)
            return dest.getvalue(), progress

        old, progress = run(None)
        stats = {}
        new, profiled_progress = run(stats)
        self.assertEqual(old, b"\0\0\0\1\1\1\2\2\2\3\3\3\4\4\4")
        self.assertEqual((new, profiled_progress), (old, progress))
        self.assertEqual(progress, [2, 4, 5])
        self.assertEqual(stats.keys(), {"frame_s", "rgb_bytes_s", "pipe_write_s"})
        self.assertTrue(all(v >= 0 for v in stats.values()))

    def test_early_pipe_error_stays_an_error(self):
        class Frame:
            def tobytes(self):
                return b"abc"

        class FailedPipe:
            def write(self, data):
                raise BrokenPipeError("encoder stopped")

        progress = []
        with self.assertRaisesRegex(BrokenPipeError, "encoder stopped"):
            feed_frames(lambda n: Frame(), 1, FailedPipe(), progress.append, stats={})
        self.assertEqual(progress, [])


    def test_encoder_waits_for_output_after_eof(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "finished.bin"
            fake = [sys.executable, "-c",
                    "import pathlib, sys, time; data = sys.stdin.buffer.read(); "
                    "time.sleep(0.1); pathlib.Path(sys.argv[1]).write_bytes(data)",
                    str(output)]
            stats = {}
            render_feed.feed_encoder(fake, lambda _: memoryview(b"rgb"), 3, lambda _: None, stats=stats)
            self.assertEqual(output.read_bytes(), b"rgbrgbrgb")
            self.assertGreaterEqual(stats["encoder_drain_s"], 0)

    def test_encoder_failure_is_reported(self):
        fake = [sys.executable, "-c", "import sys; sys.stdin.buffer.read(); sys.exit(23)"]
        with self.assertRaises(subprocess.CalledProcessError) as error:
            render_feed.feed_encoder(fake, lambda _: memoryview(b"rgb"), 1, lambda _: None)
        self.assertEqual(error.exception.returncode, 23)

    def test_producer_failure_reaps_encoder(self):
        fake = [sys.executable, "-c", "import time; time.sleep(30)"]
        original_popen = subprocess.Popen
        with original_popen(fake, stdin=subprocess.PIPE) as process:
            failure = ValueError("frame producer failed")

            def fail(_):
                raise failure

            try:
                with patch.object(render_feed.subprocess, "Popen", return_value=process):
                    with self.assertRaises(ValueError) as error:
                        render_feed.feed_encoder(fake, fail, 1, lambda _: None)
                self.assertIs(error.exception, failure)
                self.assertIsNotNone(process.returncode)
                self.assertTrue(process.stdin.closed)
            finally:
                # A broken producer must never leave a slow child behind, even in a failed test.
                if process.poll() is None:
                    process.kill()

    def test_cleanup_pipe_error_preserves_producer_error(self):
        failure = RuntimeError("recipe failed")
        process = Mock()
        process.stdin.close.side_effect = BrokenPipeError("encoding pipe closed")
        process.kill.side_effect = ProcessLookupError("encoder already exited")

        def fail(_):
            raise failure

        with patch.object(render_feed.subprocess, "Popen", return_value=process):
            with self.assertRaises(RuntimeError) as error:
                render_feed.feed_encoder(["fake"], fail, 1, lambda _: None)
        self.assertIs(error.exception, failure)
        process.wait.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
