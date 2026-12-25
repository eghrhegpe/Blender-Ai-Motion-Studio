# test-suite: unit order=94
"""Incremental render keys for the L0 code film - no Blender, no render, no frames.

These assert the property the cache is supposed to have, not the numbers: an edit late in
the film must not invalidate anything before it, an edit early must invalidate everything
after, and a key that looks reusable must still be refused when a file is missing or its
bytes changed.
"""

import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workbench" / "l0-code-film"))

import l0_incremental  # noqa: E402

SIGNATURE = "engine-under-test"


def part(label, line, tris, low, high, geo=None):
    """`geo` stands for the geometry digest: vertices, triangles, materials.

    `low`/`high`/`tris` are what the bounding box and the running triangle count say - the
    numbers that are cheap to read and, on their own, do not identify a mesh.
    """
    return dict(label=label, line=line, tris=tris, low=low, high=high, geo=geo or label + "-geo")


def frames_for(step, distance):
    """Twelve frames of a fictitious event: the camera only moves when `distance` moves."""
    return [dict(frame=step * 12 + i, close=False, weight=0.0, target=[0, 0, 0],
                 distance=distance, location=[distance, 0, 1]) for i in range(12)]


def keys_for(parts, distances):
    scenes = l0_incremental.scene_signatures([item["geo"] for item in parts])
    return [l0_incremental.segment_key(SIGNATURE, parts[i], i + 1, frames_for(i, distances[i]),
                                       scene=scenes[i])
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

    def test_geometry_change_inside_the_same_box_invalidates_later_keys(self):
        """A wheel rebuilt in place: same box, same triangle count, same camera, new mesh.

        Every later frame still shows that wheel, so every later key has to move. This is the
        case a bounding-box signature silently gets wrong.
        """
        before = keys_for(self.parts, self.distances)
        edited = list(self.parts)
        edited[0] = part("chassis", 20, 12, [0, 0, 0], [1, 1, 1], geo="chassis-geo-rebuilt")
        after = keys_for(edited, self.distances)
        self.assertNotEqual(before[1], after[1])
        self.assertNotEqual(before[2], after[2])

    def test_scene_signature_depends_on_order(self):
        one = l0_incremental.scene_signatures(["a", "b"])
        two = l0_incremental.scene_signatures(["b", "a"])
        self.assertNotEqual(one[1], two[1])

    def test_scene_signature_changes_only_from_the_edited_part_on(self):
        before = l0_incremental.scene_signatures(["a", "b", "c"])
        after = l0_incremental.scene_signatures(["a", "b", "d"])
        self.assertEqual(before[:2], after[:2])
        self.assertNotEqual(before[2], after[2])

    def test_engine_change_invalidates_everything(self):
        before = keys_for(self.parts, self.distances)
        after = [l0_incremental.segment_key("other-engine", self.parts[i], i + 1,
                                            frames_for(i, self.distances[i]))
                 for i in range(len(self.parts))]
        self.assertEqual(len(set(before) & set(after)), 0)


def make_png(pixel, text=None, shape=(1, 1), channels=3, row_filter=0):
    """A minimal PNG, optionally carrying a tEXt chunk like Blender's.

    `row_filter` is written verbatim: the digest hashes decompressed row data as it is, so a
    different filter byte is a different digest even for the same picture.
    """
    width, height = shape
    unit = bytes((tuple(pixel) * channels)[:channels])
    raw = b"".join(bytes([row_filter]) + unit * width for _ in range(height))
    colour = {3: 2, 4: 6}[channels]

    def chunk(kind, body):
        return (struct.pack(">I", len(body)) + kind + body
                + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, colour, 0, 0, 0)
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
    if text:
        out += chunk(b"tEXt", text)
    return out + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


class PixelDigestTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def write(self, name, data):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def test_same_picture_with_different_metadata_hashes_the_same(self):
        """Blender writes a tEXt Time chunk: rerenders differ on disk, not on screen."""
        one = self.write("a.png", make_png((10, 20, 30), b"Time\x0000:00:00:01"))
        two = self.write("b.png", make_png((10, 20, 30), b"Time\x0000:00:00:09"))
        self.assertNotEqual(l0_incremental.digest_file(one), l0_incremental.digest_file(two))
        self.assertEqual(l0_incremental.digest_pixels(one), l0_incremental.digest_pixels(two))

    def test_one_changed_pixel_changes_the_digest(self):
        one = self.write("a.png", make_png((10, 20, 30)))
        two = self.write("b.png", make_png((10, 20, 31)))
        self.assertNotEqual(l0_incremental.digest_pixels(one), l0_incremental.digest_pixels(two))

    def test_same_row_bytes_different_shape_does_not_collide(self):
        """4x1 RGB and 3x1 RGBA both decompress to 13 zero bytes. Without the header in the
        digest, two different pictures would look identical to the cache."""
        flat = self.write("a.png", make_png((0, 0, 0), shape=(4, 1), channels=3))
        deep = self.write("b.png", make_png((0, 0, 0), shape=(3, 1), channels=4))
        self.assertNotEqual(l0_incremental.digest_pixels(flat),
                            l0_incremental.digest_pixels(deep))

    def test_row_filters_are_hashed_as_is(self):
        """The filter byte is not decoded, so the same picture saved with a different filter
        hashes differently. That direction is safe: extra work, never a wrong reuse."""
        plain = self.write("a.png", make_png((10, 20, 30), row_filter=0))
        filtered = self.write("b.png", make_png((10, 20, 30), row_filter=1))
        self.assertNotEqual(l0_incremental.digest_pixels(plain),
                            l0_incremental.digest_pixels(filtered))

    def test_not_a_png_is_refused(self):
        path = self.write("x.png", b"half a png")
        with self.assertRaises(ValueError):
            l0_incremental.digest_pixels(path)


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

    def test_truncated_first_frame_does_not_reuse(self):
        (self.folder / self.frames[0]["file"]).write_bytes(b"half a png")
        self.assertIsNone(l0_incremental.plan_reuse(self.entry, self.key, self.folder))

    def test_truncated_later_frame_does_not_reuse(self):
        """Checking only frame 0 would let this through: the file exists, it is just short."""
        (self.folder / self.frames[7]["file"]).write_bytes(b"half a png")
        self.assertIsNone(l0_incremental.plan_reuse(self.entry, self.key, self.folder))

    def test_empty_frame_list_does_not_reuse(self):
        self.assertIsNone(l0_incremental.plan_reuse(dict(key=self.key, frames=[]), self.key,
                                                    self.folder))


if __name__ == "__main__":
    unittest.main()