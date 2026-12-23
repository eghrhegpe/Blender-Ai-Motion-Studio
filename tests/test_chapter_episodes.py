# test-suite: unit order=93
"""Episode grouping: chapters are never split and every boundary lands on a chapter edge."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import chapter_episodes


def segments(lengths):
    out, start = [], 0
    for number, length in enumerate(lengths, 1):
        out.append(dict(chapter=number, start=start, stop=start + length))
        start += length
    return out


class GroupSegmentsTest(unittest.TestCase):
    def test_every_chapter_lands_in_exactly_one_episode(self):
        rows = segments([400] * 10)
        groups = chapter_episodes.group_segments(rows, 3)
        joined = [s["chapter"] for group in groups for s in group]
        self.assertEqual(joined, [s["chapter"] for s in rows])

    def test_group_lengths_stay_near_the_share(self):
        rows = segments([400] * 10)
        lengths = [sum(s["stop"] - s["start"] for s in group)
                   for group in chapter_episodes.group_segments(rows, 3)]
        self.assertLessEqual(max(lengths) - min(lengths), 400)
        self.assertEqual(sum(lengths), 4000)

    def test_a_long_chapter_is_never_cut(self):
        rows = segments([100, 3000, 100, 100])
        groups = chapter_episodes.group_segments(rows, 2)
        holders = [group for group in groups if any(s["chapter"] == 2 for s in group)]
        self.assertEqual(len(holders), 1)
        chapter = next(s for s in holders[0] if s["chapter"] == 2)
        self.assertEqual(chapter["stop"] - chapter["start"], 3000)

    def test_more_episodes_than_chapters_still_covers_everything(self):
        rows = segments([100, 100])
        groups = chapter_episodes.group_segments(rows, 5)
        self.assertEqual(sum(len(g) for g in groups), 2)


if __name__ == "__main__":
    unittest.main()