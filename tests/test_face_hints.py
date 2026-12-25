# test-suite: unit
"""FACE 提示必须说清点哪个面。

同一个 `FACE` 在顶面和底面上是两次完全不同的操作，而它们生成的按键都是
`3 → 单击面`。如果提示也只写「单击目标面」，学员在第二章再遇到它时就无法
判断这次该点哪一面——迭代加一章底面圈足时就会暴露。
"""
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))


def compile_rows(rows):
    steps = [{'cmd': 'ADD', 'title': 'seed'}, {'cmd': 'TAB', 'title': 'edit'}]
    steps += [{'cmd': cmd, 'title': 'step', **extra} for cmd, extra in rows]
    steps.append({'cmd': 'EXIT', 'title': 'leave edit'})
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'fixture.json'
        path.write_text(json.dumps({'title': 'face fixture', 'chapters': [
            {'title': 'fixture', 'steps': steps}]}), encoding='utf-8')
        with patch.object(sys, 'argv', ['scene.py', str(path)]):
            return runpy.run_path(str(ROOT / 'engine/scene.py'))['S']


class FaceHintTest(unittest.TestCase):
    def test_top_and_bottom_faces_get_different_hints(self):
        top = compile_rows([('FACE', {'normal': '+Z'})])[2]
        bottom = compile_rows([('FACE', {'normal': '-Z'})])[2]
        self.assertEqual(len(top['keys'].split(' → ')), len(top['hints']))
        self.assertEqual(len(bottom['keys'].split(' → ')), len(bottom['hints']))
        self.assertNotEqual(top['hints'], bottom['hints'])
        self.assertIn('顶面', top['hints'][-1])
        self.assertIn('底面', bottom['hints'][-1])

    def test_every_signed_axis_names_itself(self):
        for axis in ('+X', '-X', '+Y', '-Y', '+Z', '-Z'):
            step = compile_rows([('FACE', {'normal': axis})])[2]
            self.assertIn(axis, step['hints'][-1], axis)
            self.assertEqual(len(step['keys'].split(' → ')), len(step['hints']))

    def test_near_without_normal_still_says_where(self):
        step = compile_rows([('FACE', {'near': [0.5, 0, 1]})])[2]
        self.assertIn('near', step['hints'][-1])

    def test_explicit_hints_still_win(self):
        step = compile_rows([('FACE', {'normal': '+Z', 'hints': ['自定义一', '自定义二']})])[2]
        self.assertEqual(step['hints'], ['自定义一', '自定义二'])

    def test_repo_course_separates_its_two_faces(self):
        """八角笔筒里有两次 FACE（顶面 + 底面），提示必须能区分。"""
        source = ROOT / 'courses/hex-cup-v2/hex-cup-v2.json'
        if not source.exists():
            self.skipTest('fixture course missing')
        data = json.loads(source.read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'hex-cup-v2.json'
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            with patch.object(sys, 'argv', ['scene.py', str(path)]):
                steps = runpy.run_path(str(ROOT / 'engine/scene.py'))['S']
        hinted = [s['hints'][-1] for s in steps if s['op'] == 'FACE']
        self.assertEqual(len(hinted), 2)
        self.assertNotEqual(hinted[0], hinted[1])


if __name__ == '__main__':
    unittest.main()