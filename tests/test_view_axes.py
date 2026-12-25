# test-suite: unit order=71
"""Teaching film coordinate axes share the viewport basis, not a fixed icon."""
import itertools
import math
from pathlib import Path
import sys
import unittest
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from view_axes import axis_glyphs, draw_axis_gizmo


def camera(az, el):
    c, s = math.cos(math.radians(az)), math.sin(math.radians(az))
    h, g = math.sin(math.radians(el)), math.cos(math.radians(el))
    return (c, s, 0), (-s*h, c*h, g), (s*g, -c*g, h)


class ViewAxesTests(unittest.TestCase):
    def test_every_axis_uses_actual_camera_projection(self):
        # Dense full camera sweep includes the six cardinal orthographic views.
        for az, el in itertools.product(range(-180, 180, 5), range(-90, 91, 5)):
            right, up, eye = camera(az, el)
            glyphs = axis_glyphs(right, up, eye)
            self.assertEqual(''.join(a.axis for a in glyphs), 'XYZ')
            for k, g in enumerate(glyphs):
                self.assertEqual(g.endpoint, (44*right[k], -44*up[k]))
                self.assertEqual(g.depth, eye[k])
                self.assertLessEqual(max(map(abs, g.label)), 54)
            for a, b in itertools.combinations(glyphs, 2):
                self.assertGreaterEqual(math.dist(a.label, b.label), 21)

    def test_orthographic_end_on_depth_and_screen_direction(self):
        for el, expected in ((90, 1), (-90, -1)):
            x, y, z = axis_glyphs(*camera(0, el))
            self.assertTrue(z.end_on)
            self.assertAlmostEqual(z.depth, expected)
            self.assertAlmostEqual(x.endpoint[0], 44)
            self.assertAlmostEqual(y.endpoint[1], -44*expected)
            self.assertGreaterEqual(math.hypot(*z.label), 15)
        front = axis_glyphs(*camera(0, 0))
        self.assertTrue(front[1].end_on)
        self.assertAlmostEqual(front[1].depth, -1)
        self.assertAlmostEqual(front[2].endpoint[1], -44)

    def test_pillow_render_changes_only_existing_corner(self):
        before = Image.new('RGB', (1440, 810), '#272b31')
        font = ImageFont.load_default(size=15)
        from PIL import ImageChops
        for az, el in ((0, 0), (0, 90), (35, 25), (180, -45)):
            after = before.copy()
            draw_axis_gizmo(ImageDraw.Draw(after), *camera(az, el), font)
            bbox = ImageChops.difference(after, before).getbbox()
            self.assertIsNotNone(bbox)
            self.assertGreaterEqual(bbox[0], 883-64)
            self.assertGreaterEqual(bbox[1], 129-64)
            self.assertLessEqual(bbox[2], 883+65)
            self.assertLessEqual(bbox[3], 129+65)
            colors = set(after.crop(bbox).get_flattened_data())
            for color in ((245, 97, 120), (150, 214, 97), (93, 170, 255)):
                self.assertIn(color, colors)


if __name__ == '__main__':
    unittest.main()
