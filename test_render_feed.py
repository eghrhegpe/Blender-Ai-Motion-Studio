"""Frame-feed diagnostics are independent of Blender and FFmpeg processes."""
import io
import unittest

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


if __name__ == "__main__":
    unittest.main()
