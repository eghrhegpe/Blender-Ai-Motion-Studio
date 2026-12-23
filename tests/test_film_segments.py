# test-suite: unit order=92
"""Chapter-segment rendering: frame ranges and prefix content keys are pure functions."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import film_segments


class ChapterFrameRangesTest(unittest.TestCase):
    def test_ranges_cover_the_film_from_zero_to_total(self):
        # 4 chapters of 4/8/1/2 steps, step starts every 100 frames from frame 60.
        starts = [60 + 100 * i for i in range(15)]
        ranges = film_segments.chapter_frame_ranges([4, 8, 1, 2], starts, 1660)
        self.assertEqual(ranges, [(0, starts[4]), (starts[4], starts[12]),
                                  (starts[12], starts[13]), (starts[13], 1660)])

    def test_intro_is_charged_to_the_first_chapter_and_tail_to_the_last(self):
        ranges = film_segments.chapter_frame_ranges([1, 1], [60, 600], 1200)
        self.assertEqual(ranges[0][0], 0)
        self.assertEqual(ranges[-1][1], 1200)

    def test_empty_chapters_are_dropped_without_shifting_later_ranges(self):
        starts = [0, 100, 200, 300]
        ranges = film_segments.chapter_frame_ranges([1, 0, 2, 1], starts, 400)
        self.assertEqual(ranges, [(0, 100), (100, 300), (300, 400)])


class SegmentKeyTest(unittest.TestCase):
    def test_key_depends_on_the_prefix_not_only_the_chapter(self):
        chapters = [dict(title="a"), dict(title="b"), dict(title="c")]
        keys = film_segments.segment_keys(chapters, "engine", "salt")
        edited = [dict(chapters[0]), dict(title="b2"), dict(chapters[2])]
        moved = film_segments.segment_keys(edited, "engine", "salt")
        # Editing chapter 2 keeps chapter 1 and invalidates 2 and 3.
        self.assertEqual(keys[0], moved[0])
        self.assertNotEqual(keys[1], moved[1])
        self.assertNotEqual(keys[2], moved[2])

    def test_engine_or_encoder_changes_invalidate_every_segment(self):
        chapters = [dict(title="a"), dict(title="b")]
        base = film_segments.segment_keys(chapters, "engine", "salt")
        self.assertNotEqual(base, film_segments.segment_keys(chapters, "engine2", "salt"))
        self.assertNotEqual(base, film_segments.segment_keys(chapters, "engine", "salt2"))

    def test_keys_are_unique_per_chapter(self):
        chapters = [dict(title="a"), dict(title="b")]
        keys = film_segments.segment_keys(chapters, "engine", "salt")
        self.assertEqual(len(set(keys)), 2)


if __name__ == "__main__":
    unittest.main()