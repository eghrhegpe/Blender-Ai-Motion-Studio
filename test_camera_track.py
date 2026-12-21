"""Run-scoped camera reuse must preserve the exact fitted values."""
from pathlib import Path
import io
import tempfile
import unittest
import numpy as np
from engine.camera_track import run_track


class CameraTrackTest(unittest.TestCase):
    def test_build_shares_identical_track_but_standalone_does_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            points = np.arange(12, dtype=np.float64).reshape(4, 3) / 7
            points[0, 0] = -0.0

            def no_fit():
                self.fail("reader recalculated the track")

            cold = run_track(root, "write", len(points), lambda: points.copy())
            for _ in range(2):
                hot = run_track(root, "read", len(points), no_fit)
                self.assertEqual(cold.tobytes(), hot.tobytes())
            standalone = run_track(root, "", 4, lambda: points + 1)
            np.testing.assert_array_equal(standalone, points + 1)
            with tempfile.TemporaryDirectory() as next_run:
                with self.assertRaises(ValueError):
                    run_track(Path(next_run), "read", 4, no_fit)

    def test_integer_fallback_track_retains_dtype(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            points = np.array([[210, 0, 0]])
            run_track(root, "write", 1, lambda: points.copy())
            hot = run_track(root, "read", 1, lambda: self.fail("re-fitted fallback"))
            self.assertEqual((hot.dtype, hot.tobytes()), (points.dtype, points.tobytes()))

    def test_missing_truncated_and_invalid_tracks_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / ".camera-track.npy"
            wrong_inputs = (None, b"\x93NUMPY", np.zeros((3, 3)), np.zeros((4, 3), dtype=np.float32),
                            np.full((4, 3), np.nan), np.full((4, 3), {}, dtype=object))
            for invalid in wrong_inputs:
                with self.subTest(kind=type(invalid), shape=getattr(invalid, "shape", None)):
                    if isinstance(invalid, np.ndarray):
                        data = io.BytesIO()
                        np.save(data, invalid)
                        path.write_bytes(data.getvalue())
                    elif invalid is not None:
                        path.write_bytes(invalid)
                    with self.assertRaises(ValueError):
                        run_track(root, "read", 4, lambda: self.fail("silently rebuilt invalid track"))


if __name__ == "__main__":
    unittest.main()
