# test-suite: unit order=23
"""Frame-feed diagnostics are independent of Blender and FFmpeg processes."""
import io
import os
from pathlib import Path
import subprocess
import sys
import threading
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


    def test_overlapped_writer_keeps_gl_caller_and_order(self):
        caller = threading.get_ident()
        started = threading.Event()
        next_started = threading.Event()
        output = []

        class Pipe(io.BytesIO):
            def write(self, data):
                self_thread = threading.get_ident()
                self.assertion(self_thread != caller)
                if data == b"0":
                    started.set()
                    self.assertion(next_started.wait(3))
                output.append(data)
                return super().write(data)

        pipe = Pipe()
        pipe.assertion = self.assertTrue
        process = Mock(stdin=pipe)
        process.wait.return_value = 0
        progress = []
        stats = {}

        def produce(n):
            self.assertEqual(threading.get_ident(), caller)
            if n == 1:
                self.assertTrue(started.wait(3))
                next_started.set()
            return memoryview(str(n).encode())

        def notify(done):
            self.assertEqual(threading.get_ident(), caller)
            progress.append((done, b"".join(output)))

        with patch.object(render_feed.subprocess, "Popen", return_value=process):
            render_feed.feed_encoder(["fake"], produce, 5, notify, overlap=True, stats=stats)
        self.assertEqual(output, [b"0", b"1", b"2", b"3", b"4"])
        self.assertEqual(progress, [(5, b"01234")])
        self.assertLessEqual(stats["pipe_pending_peak"], 2)
        self.assertTrue(pipe.closed)
        process.wait.assert_called_once_with()



    def test_frame_hashes_are_recorded_in_stream_order_for_both_paths(self):
        import hashlib

        frames = [bytes([n]) * 3 for n in range(5)]
        expected = [hashlib.sha256(raw).hexdigest() for raw in frames]
        for overlap in (False, True):
            with self.subTest(overlap=overlap):
                written = []

                class Sink:
                    closed = False

                    def write(self, data):
                        written.append(bytes(data))
                        return len(data)

                    def close(self):
                        self.closed = True

                process = Mock()
                process.stdin = Sink()
                process.wait.return_value = 0
                recorded = []
                stats = {}
                with patch.object(render_feed.subprocess, "Popen", return_value=process):
                    render_feed.feed_encoder(
                        ["fake"], lambda n: memoryview(frames[n]), len(frames), lambda _: None,
                        stats=stats, overlap=overlap, frame_hashes=recorded)
                self.assertEqual(recorded, expected)
                self.assertEqual(b"".join(written), b"".join(frames))
                self.assertIn("raw_hash_s", stats)

    def test_overlapped_producer_failure_stops_child_before_writer_join(self):
        fake = [sys.executable, "-c", "import time; time.sleep(5)"]
        failure = ValueError("failed drawing next frame")
        writing = threading.Event()
        original_popen = subprocess.Popen
        with original_popen(fake, stdin=subprocess.PIPE) as process:
            stream = process.stdin

            class ObservedPipe:
                def write(self, data):
                    writing.set()
                    return stream.write(data)

                def close(self):
                    return stream.close()

            process.stdin = ObservedPipe()

            def produce(n):
                if n == 0:
                    return memoryview(b"x" * (4 * 1024 * 1024))
                self.assertTrue(writing.wait(3))
                raise failure

            try:
                with patch.object(render_feed.subprocess, "Popen", return_value=process):
                    with self.assertRaises(ValueError) as error:
                        render_feed.feed_encoder(fake, produce, 2, lambda _: None, overlap=True)
                self.assertIs(error.exception, failure)
                self.assertIsNotNone(process.returncode)
                self.assertTrue(stream.closed)
            finally:
                if process.poll() is None:
                    process.kill()

    def test_overlapped_writer_error_and_short_write_reap_before_progress(self):
        for short in (False, True):
            with self.subTest(short=short):
                process = Mock()
                failure = BrokenPipeError("encoder disconnected")
                if short:
                    process.stdin.write.return_value = 0
                else:
                    process.stdin.write.side_effect = failure
                progress = []
                with patch.object(render_feed.subprocess, "Popen", return_value=process):
                    with self.assertRaises(OSError) as error:
                        render_feed.feed_encoder(["fake"], lambda _: memoryview(b"rgb"),
                                                 3, progress.append, overlap=True)
                if not short:
                    self.assertIs(error.exception, failure)
                self.assertEqual(progress, [])
                process.kill.assert_called_once_with()
                process.stdin.close.assert_called_once_with()
                process.wait.assert_called_once_with()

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


    def test_encoder_overlap_is_on_by_default_with_explicit_opt_out(self):
        self.assertTrue(render_feed.encoder_overlap_enabled({}))
        self.assertTrue(render_feed.encoder_overlap_enabled({"MOTION_STUDIO_ENCODER_OVERLAP": "1"}))
        self.assertFalse(render_feed.encoder_overlap_enabled({"MOTION_STUDIO_ENCODER_OVERLAP": "0"}))


    def test_encode_profile_defaults_to_final_and_switches_on_request(self):
        self.assertEqual(render_feed.encode_profile({}), ("veryfast", 15))
        self.assertEqual(render_feed.encode_profile({"MOTION_STUDIO_ENCODE": "fast"}), ("ultrafast", 18))
        # An unknown profile must not fail a render; it falls back to final.
        self.assertEqual(render_feed.encode_profile({"MOTION_STUDIO_ENCODE": "wat"}), ("veryfast", 15))


    def test_encode_profile_allows_single_value_overrides(self):
        self.assertEqual(render_feed.encode_profile({"MOTION_STUDIO_ENCODE": "fast",
                                                     "MOTION_STUDIO_ENCODE_CRF": "21"}), ("ultrafast", 21.0))
        self.assertEqual(render_feed.encode_profile({"MOTION_STUDIO_ENCODE_PRESET": "medium"}), ("medium", 15))
        # A non-numeric CRF is ignored instead of raising mid-render.
        self.assertEqual(render_feed.encode_profile({"MOTION_STUDIO_ENCODE_CRF": "x"}), ("veryfast", 15))


    def test_widen_pipe_is_best_effort_and_opt_out(self):
        read_fd, write_fd = os.pipe()
        try:
            with os.fdopen(write_fd, "wb", buffering=0) as pipe:
                self.assertEqual(render_feed.widen_pipe(pipe, {"MOTION_STUDIO_PIPE_BYTES": "0"}), 0)
                # Linux grants at most /proc/sys/fs/pipe-max-size; either a positive size
                # or 0 (unsupported) is acceptable, but it must never raise.
                self.assertGreaterEqual(render_feed.widen_pipe(pipe, {"MOTION_STUDIO_PIPE_BYTES": str(1 << 20)}), 0)
                self.assertGreaterEqual(render_feed.widen_pipe(pipe, {"MOTION_STUDIO_PIPE_BYTES": "x"}), 0)
        finally:
            os.close(read_fd)


if __name__ == "__main__":
    unittest.main()
