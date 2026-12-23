# test-suite: unit order=65
"""Check production pass selection without initializing GL or a real course."""
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image


class OverlayPlanTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "engine" / "overlay.py"
        spec = importlib.util.spec_from_file_location("overlay_under_test", path)
        scene = types.ModuleType("scene")
        scene.json = json
        scene.out = type("Output", (), {
            "__truediv__": lambda *args: types.SimpleNamespace(read_text=lambda: "[]")
        })()
        scene.S = [{"op": "CUT"}]
        self.overlay = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, scene=scene):
            spec.loader.exec_module(self.overlay)
        self.overlay.topo = [dict(v=[[0., 0., 0.], [1., 0., 0.]], e=[[0, 1]],
                                  f=[], sel=[[], [0], []], mode="WIRE", target=[0, 0, 0])]
        self.points = np.full((2, 3), 7.0)
        self.info = ("FACE", self.points, np.array([[1, 0]]), [[0, 1, 0]], [[], [], [0]])

    def test_cut_preview_interval_uses_current_topology(self):
        for q, mode in [(0.09, "FACE"), (0.090001, "PREVIEW"),
                        (1.119999, "PREVIEW"), (1.12, "FACE")]:
            with self.subTest(q=q):
                args = self.overlay.main_render_args(0, q, self.info, False)
                self.assertEqual(args[-1], mode)
                if mode == "PREVIEW":
                    np.testing.assert_array_equal(args[0], self.overlay.topo[0]["v"])
                    self.assertIs(args[3], self.overlay.topo[0]["sel"])
                else:
                    self.assertIs(args[0], self.points)
                    self.assertEqual(args[3], [[], [], [0]])

    def test_wire_threshold_and_tab_precedence_and_selection(self):
        self.overlay.S[0]["op"] = "CIRC"
        self.assertIsNone(self.overlay.main_render_args(0, .849999, None, False))
        self.assertEqual(self.overlay.main_render_args(0, .85, None, False)[3], [[], [0], []])
        self.assertEqual(self.overlay.main_render_args(0, .85, None, True)[3], [[], [], []])
        self.overlay.S[0]["op"] = "TAB"
        self.assertEqual(self.overlay.main_render_args(0, .01, None, True)[3], [[], [0], []])
        self.overlay.topo[0] = None
        self.assertIsNone(self.overlay.main_render_args(0, 1, None, False))

    def test_object_wire_transform_uses_interpolated_world_positions(self):
        rows = np.repeat(np.array([[2., 3., 4., 0.], [5., 6., 7., 0.]]), 3, axis=0)
        for op in ('S', 'G', 'R', 'APPLY'):
            with self.subTest(op=op):
                self.overlay.S[0]['op'] = op
                args = self.overlay.main_render_args(0, .7, None, False, rows)
                np.testing.assert_array_equal(args[0], rows[::3,:3])
                np.testing.assert_array_equal(args[1], [[0, 1]])
                self.assertEqual(args[3], [[], [0], []])
                self.assertEqual(args[-1], 'EDGE')
        with self.assertRaisesRegex(ValueError, 'wire overlay'):
            self.overlay.main_render_args(0, 1., None, False, rows[:3])

    def test_inset_reads_composited_view_and_preserves_threshold(self):
        im = Image.new("RGB", (960, 810), (15, 25, 35))
        im.paste((43, 222, 74), (438, 368, 502, 432))
        self.overlay.S[0]["op"] = "VERT"
        self.overlay.paint_inset(im, 0, .5, (470, 400), lambda *_: (0, 0))
        self.assertEqual(im.getpixel((825, 544)), (15, 25, 35))
        self.overlay.paint_inset(im, 0, .500001, (470, 400), lambda *_: (0, 0))
        self.assertEqual(im.getpixel((825, 544)), (43, 222, 74))


if __name__ == "__main__":
    unittest.main()
