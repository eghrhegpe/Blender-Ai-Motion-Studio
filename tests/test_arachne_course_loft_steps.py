"""loft_to_steps 的纯函数测试：步数、尺寸、退化输入。

这些断言钉住「一条 loft 应该铺成多少步」，因为课程时长直接由步数决定；
步数变了就是课时变了，不能悄悄漂。

    python3 tests/test_arachne_course_loft_steps.py
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'workbench' / 'arachne-course'))

from loft_steps import expected_vert_count, loft_to_steps  # noqa: E402

# n29 百褶裙第一步 loft 的真实参数：11 段，64 边，单位毫米，Y 朝上
SKIRT = {
    'type': 'loft',
    'segments': 64,
    'sections': [
        [0, 0, 0.0, 250.0, 177.0],
        [0, 0, 6.0, 249.0, 176.0],
        [0, 0, 13.0, 247.0, 175.0],
        [0, 0, 19.0, 245.0, 174.0],
        [0, 0, 25.0, 244.0, 173.0],
        [0, 0, 61.0, 232.0, 164.0],
        [0, 0, 133.0, 212.0, 142.0],
        [0, 0, 229.0, 183.0, 114.0],
        [0, 0, 296.0, 163.0, 91.0],
        [0, 0, 328.0, 159.0, 82.0],
        [0, 0, 345.0, 158.0, 80.0],
    ],
}


class LoftSteps(unittest.TestCase):
    def test_skirt_step_count(self):
        r = loft_to_steps(SKIRT)
        # CYL + 缩到顶环 + 压椭圆 = 3 步。其后每段三步：挤出、半径比、椭圆比。
        # 这条裙子 rz/rx 从 0.708 一路变到 0.533，每段都要单独压一次，
        # 所以 11 段铺成 33 步——课时密度是忠实翻译的直接后果。
        self.assertEqual(len(r['steps']), 3 + 3 * (len(SKIRT['sections']) - 1))
        self.assertEqual(r['steps'][0]['cmd'], 'CYL 64')
        self.assertTrue(all(s['cmd'].startswith(('E ', 'S ')) for s in r['steps'][3:]))

    def test_ring_sizes_match_source(self):
        r = loft_to_steps(SKIRT)
        self.assertAlmostEqual(r['rings'][0]['rx'], 0.250, places=6)
        self.assertAlmostEqual(r['rings'][-1]['rx'], 0.158, places=6)
        self.assertAlmostEqual(r['rings'][-1]['y'], 0.345, places=6)
        self.assertEqual(expected_vert_count(r), 64 * 11)

    def test_each_extrude_keeps_ring_width(self):
        r = loft_to_steps(SKIRT)
        ext = [s for s in r['steps'] if s['cmd'].startswith('E ')]
        self.assertEqual(len(ext), len(SKIRT['sections']) - 1)
        # 挤出只动高度，环内顶点数由 CYL 的边数决定，不再变
        for s in ext:
            self.assertTrue(s['cmd'].startswith('E Z '))

    def test_circle_skips_squash(self):
        op = {
            'type': 'loft', 'segments': 32,
            'sections': [[0, 0, 0.0, 100.0, 100.0], [0, 0, 50.0, 120.0, 120.0]],
        }
        r = loft_to_steps(op)
        self.assertFalse(any(s['cmd'].startswith('S Y') for s in r['steps']))
        self.assertEqual(r['notes'], [])

    def test_squash_note_for_ellipse(self):
        r = loft_to_steps(SKIRT)
        self.assertTrue(any('椭圆' in n for n in r['notes']))

    def test_rejects_non_loft(self):
        with self.assertRaises(ValueError):
            loft_to_steps({'type': 'vertexPatch', 'sections': []})

    def test_rejects_short_sections(self):
        with self.assertRaises(ValueError):
            loft_to_steps({'type': 'loft', 'segments': 8, 'sections': [[0, 0, 0, 10, 10]]})

    def test_rejects_thin_segments(self):
        with self.assertRaises(ValueError):
            loft_to_steps({'type': 'loft', 'segments': 2, 'sections': [[0, 0, 0, 1, 1], [0, 0, 1, 1, 1]]})


if __name__ == '__main__':
    unittest.main()