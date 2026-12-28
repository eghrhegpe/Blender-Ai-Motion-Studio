# test-suite: unit
"""Validate the frozen first-course source without any native rendering."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from scripts import prepare_native_archive_first as first


class NativeArchiveFirstTests(unittest.TestCase):
    def test_actual_pinned_source_and_literal_projection(self):
        pin = first.pin_for(first.DEFAULT_COURSE)
        raw = first.file(first.ROOT, pin["bundle"]).read_bytes()
        blobs, m, recipe, events, initial = first.unpack(raw, first.DEFAULT_COURSE)
        self.assertEqual(len(events), 58)
        self.assertEqual(len(recipe["steps"]), 58)
        self.assertEqual(recipe["frames"], [])
        self.assertEqual(events[-1]["checkpointSha256"], m["glbSha256"])
        self.assertEqual(initial, json.loads(blobs["native-report.json"])["frames"][0]["inputSha256"])
        self.assertEqual(events[0]["line"], 5)
        self.assertEqual(events[-1]["line"], 62)
        self.assertTrue(all("not historical Python" in e["sourceLineOrigin"] for e in events))
        for bad in (raw[:-1], raw + b"x", raw[:100] + bytes([raw[100] ^ 1]) + raw[101:]):
            with self.assertRaisesRegex(ValueError, "pinned"):
                first.unpack(bad, first.DEFAULT_COURSE)
        with self.assertRaisesRegex(ValueError, "unreviewed"):
            first.unpack(raw, "unreviewed-course")

    def test_stage_and_refuse_changed_source(self):
        with tempfile.TemporaryDirectory() as td:
            original = Path(td) / "originals"
            first.stage(original)
            self.assertEqual(len(first.validate_originals(original, first.DEFAULT_COURSE)[3]), 58)
            with self.assertRaisesRegex(ValueError, "fresh"):
                first.stage(original)
            p = original / "recipe.py"
            p.write_bytes(p.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "staged historical source differs"):
                first.validate_originals(original, first.DEFAULT_COURSE)
