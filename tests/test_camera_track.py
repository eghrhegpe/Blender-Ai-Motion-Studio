# test-suite: unit order=20
"""Run-scoped camera reuse must preserve the exact fitted values."""
from pathlib import Path
import io
import math
import random
import sys
import tempfile
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.camera_track import ViewHistory, run_track


class CameraTrackTest(unittest.TestCase):
    def test_view_history_matches_original_across_overlapping_boundaries(self):
        def ease(t):
            t = max(0, min(1, t))
            return t * t * (3 - 2 * t)

        # Includes exact simultaneous starts, overlapping blends and a jump back.
        starts = [0.0, .12, .12, .38, .38000000000000006, .55, 1.0, 24.]
        rng = random.Random(44)
        initial = np.array([-0., 3.125])
        events = [(np.array([rng.uniform(-150, 150), rng.uniform(-75, 75)]), b)
                  for b in starts]
        # 参考实现同样按「已经落定的上一个机位」展开方位角，否则一次跨 ±180°
        # 的机位会被算成绕远——这正是被测行为。
        aims, settled = [], initial.copy()
        for target, _ in events:
            aim = np.array(target, dtype=float)
            delta = aim[0] - settled[0]
            if delta > 180. or delta < -180.:
                aim[0] = settled[0] + ((delta + 180.) % 360. - 180.)
            aims.append(aim)
            settled = settled + (aim - settled) * ease(1.)
        history = ViewHistory(initial, events, ease)
        probes = [-1., 30.] + [i / 30 for i in range(800)]
        for b in starts:
            for f in (b, b + .38):
                probes.extend((math.nextafter(f, -math.inf), f, math.nextafter(f, math.inf)))
        rng.shuffle(probes)
        for t in probes:
            expected = initial.copy()
            for aim, b in zip(aims, starts):
                if t > b:
                    expected += (aim - expected) * ease((t - b) / .38)
            actual, _ = history.sample(t)
            self.assertEqual(actual.tobytes(), expected.tobytes(), t)

    def test_azimuth_crosses_the_seam_the_short_way(self):
        # 179° -> -179°：两度，不是 358 度。轨迹必须经过 ±180 附近，不能穿过 0°。
        ease = lambda u: min(1., max(0., u))
        history = ViewHistory((179., 0.), [((-179., 0.), .0)], ease)
        seen = [history.sample(i / 100)[0][0] for i in range(1, 101)]
        self.assertEqual(seen[-1], 181.0)
        self.assertTrue(all(abs(v) > 90 for v in seen), seen[:5])
        span = max(abs(b - a) for a, b in zip([179.] + seen, seen))
        self.assertLess(span, 5.0)

    def test_unsorted_camera_events_fail_instead_of_silently_dropping_a_view(self):
        for first in (1.0, float("nan"), float("inf")):
            with self.subTest(first=first):
                events = [((90., 0.), first), ((30., 0.), 0.0)]
                with self.assertRaisesRegex(ValueError, "chronological"):
                    ViewHistory((0., 0.), events, lambda u: min(1., max(0., u)))

    def test_settled_and_future_camera_events_are_not_replayed(self):
        events = [(np.array([float(i), 10.0]), .75 * i) for i in range(48)]
        ease = lambda x: min(1., max(0., x))
        initial = np.array([5., 15.])
        history = ViewHistory(initial, events, ease)
        self.assertEqual(history.sample(-1.)[1], 0)
        self.assertEqual(history.sample(100.)[1], 0)
        self.assertEqual(history.sample(15.09)[1], 1)
        value, _ = history.sample(100.)
        value[:] = -999.  # A caller cannot overwrite the prefix used by later seeks.
        np.testing.assert_array_equal(history.sample(100.)[0], events[-1][0])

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
