# test-suite: unit order=94
"""Incremental render keys for the L0 code film - no Blender, no render, no frames.

These assert the property the cache is supposed to have, not the numbers: an edit late in
the film must not invalidate anything before it, an edit early must invalidate everything
after, and a key that looks reusable must still be refused when a file is missing or its
bytes changed.
"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workbench" / "l0-code-film"))

import l0_incremental  # noqa: E402

SIGNATURE = "engine-under-test"


def part(label, line, tris, low, high):
    return dict(label=label, line=line, tris=tris, low=low, high=high)


def frames_for(step, distance):
    """Twelve frames of a fictitious event: the camera only moves when `distance` moves."""
    return [dict(frame=step * 12 + i, close=False, weight=0.0, target=[0, 0, 0],
                 distance=distance, location=[distance, 0, 1]) for i in range(12)]


def keys_for(parts, distances):
    return [l0_incremental.segment_key(SIGNATURE, parts[i], i + 1, frames_for(i, distances[i]))
            for i in range(len(parts))]


class SegmentKeyTests(unittest.TestCase):
    def setUp(self):
        self.parts = [part("chassis", 20, 12, [0, 0, 0], [1, 1, 1]),
                      part("wheels", 30, 424, [0, 0, 0], [2, 2, 2]),
                      part("bed", 40, 700, [0, 0, 0], [3, 3, 3])]
        self.distances = [12.0, 12.5, 13.0]

    def test_key_is_stable_for_identical_input(self):
        self.assertEqual(keys_for(self.parts, self.distances),
                         keys_for(list(self.parts), list(self.distances)))

    def test_editing_the_last_part_leaves_earlier_keys_alone(self):
        before = keys_for(self.parts, self.distances)
        edited = list(self.parts)
        edited[2] = part("bed", 40, 704, [0, 0, 0], [3.1, 3, 3])
        after = keys_for(edited, self.distances)
        self.assertEqual(before[:2], after[:2])
        self.assertNotEqual(before[2], after[2])

    def test_editing_the_first_part_moves_every_later_shot(self):
        before = keys_for(self.parts, self.distances)
        edited = list(self.parts)
        edited[0] = part("chassis", 20, 12, [0, 0, 0], [1.4, 1, 1])
        # The running bounding box grows, so every later shot re-frames.
        after = keys_for(edited, [12.0, 14.2, 15.1])
        self.assertNotEqual(before[1], after[1])
        self.assertNotEqual(before[2], after[2])

    def test_a_line_number_change_invalidates_from_that_part_on(self):
        before = keys_for(self.parts, self.distances)
        edited = list(self.parts)
        edited[1] = part("wheels", 31, 424, [0, 0, 0], [2, 2, 2])
        after = keys_for(edited, self.distances)
        self.assertEqual(before[0], after[0])
        self.assertNotEqual(before[1], after[1])

    def test_engine_change_invalidates_everything(self):
        before = keys_for(self.parts, self.distances)
        after = [l0_incremental.segment_key("other-engine", self.parts[i], i + 1,
                                            frames_for(i, self.distances[i]))
                 for i in range(len(self.parts))]
        self.assertEqual(len(set(before) & set(after)), 0)


class ReuseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.key = "a" * 64
        self.folder = Path(l0_incremental.segment_folder(self.root, self.key))
        self.folder.mkdir(parents=True)
        self.frames = []
        for index in range(12):
            name = "%04d.png" % index
            (self.folder / name).write_bytes(b"frame-%d" % index)
            self.frames.append(dict(file=name,
                                    sha256=l0_incremental.digest_bytes(b"frame-%d" % index)))
        self.entry = dict(step=0, key=self.key, frames=self.frames)

    def tearDown(self):
        self.tmp.cleanup()

    def test_identical_key_and_intact_files_reuse(self):
        got = l0_incremental.plan_reuse(self.entry, self.key, self.folder)
        self.assertEqual(got, self.frames)

    def test_unknown_key_does_not_reuse(self):
        self.assertIsNone(l0_incremental.plan_reuse(None, self.key, self.folder))
        self.assertIsNone(l0_incremental.plan_reuse(self.entry, "b" * 64, self.folder))

    def test_missing_frame_does_not_reuse(self):
        (self.folder / self.frames[5]["file"]).unlink()
        self.assertIsNone(l0_incremental.plan_reuse(self.entry, self.key, self.folder))

    def test_truncated_frame_does_not_reuse(self):
        (self.folder / self.frames[0]["file"]).write_bytes(b"half a png")
        self.assertIsNone(l0_incremental.plan_reuse(self.entry, self.key, self.folder))

    def test_empty_frame_list_does_not_reuse(self):
        self.assertIsNone(l0_incremental.plan_reuse(dict(key=self.key, frames=[]), self.key,
                                                    self.folder))


if __name__ == "__main__":
    unittest.main()