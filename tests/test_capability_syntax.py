# test-suite: unit
"""Syntax contracts for the three engine capability experiments.

A. 重复变换: ARRAY RADIAL / ARRAY SPIRAL (Blender Array + Object Offset)
B. 共享网格: linked edit 由回放层传播（行为测试见 tests/test_ability_experiments.py）
C. 结构选择: CHECKER n / LOOP|EDGE where boundary-*|open-chains / CIRC vertices
"""
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import command_catalog as catalog  # noqa: E402


def compile_rows(rows, first='ADD'):
    steps = [{'cmd': first, 'title': 'seed'}] + [{'cmd': r.split('|')[0], 'title': 'step', **(
        json.loads(r.split('|')[1]) if '|' in r else {})} for r in rows]
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'fixture.json'
        path.write_text(json.dumps({'title': 'capability fixture', 'chapters': [
            {'title': 'fixture', 'steps': steps}]}), encoding='utf-8')
        with patch.object(sys, 'argv', ['scene.py', str(path)]):
            return runpy.run_path(str(ROOT / 'engine/scene.py'))['S']


class RepeatedTransformSyntaxTest(unittest.TestCase):
    def test_radial_and_spiral_compile(self):
        steps = compile_rows(['ARRAY RADIAL Z 6 60', 'ARRAY SPIRAL Z 12 30 0.2'])
        radial, spiral = steps[1], steps[2]
        self.assertEqual(radial['op'], 'ARRAY')
        self.assertEqual(radial['args'], ['RADIAL', 'Z', '6', '60'])
        self.assertEqual(len(radial['keys'].split(' → ')), len(radial['hints']))
        self.assertEqual(spiral['args'], ['SPIRAL', 'Z', '12', '30', '0.2'])
        self.assertEqual(len(spiral['keys'].split(' → ')), len(spiral['hints']))

    def test_linear_array_form_is_unchanged(self):
        step = compile_rows(['ARRAY Z 12 0.1'])[1]
        self.assertEqual(step['args'], ['Z', '12', '0.1'])

    def test_radial_and_spiral_reject_bad_arguments(self):
        bad = [
            'ARRAY RADIAL Z 1 60', 'ARRAY RADIAL Z 129 60', 'ARRAY RADIAL W 6 60',
            'ARRAY RADIAL Z 6 0', 'ARRAY RADIAL Z 6 400', 'ARRAY RADIAL Z 6',
            'ARRAY SPIRAL Z 6 60', 'ARRAY SPIRAL Z 6 60 0', 'ARRAY SPIRAL Z 6 0 0.2',
            'ARRAY RADIAL X 6 60 0.2',
        ]
        for cmd in bad:
            with self.subTest(cmd=cmd):
                with self.assertRaises(ValueError):
                    compile_rows([cmd])

    def test_catalog_documents_repeated_forms(self):
        row = catalog.BY_NAME['ARRAY']
        for token in ('RADIAL', 'SPIRAL', '物体偏移', 'Object Offset'):
            self.assertIn(token, row['syntax'] + ' ' + row['note'])


class StructuralSelectionSyntaxTest(unittest.TestCase):
    def test_checker_takes_optional_step(self):
        self.assertEqual(compile_rows(['TAB', 'CHECKER', 'EXIT'])[2]['args'], [])
        step = compile_rows(['TAB', 'CHECKER 4', 'EXIT'])[2]
        self.assertEqual(step['args'], ['4'])
        self.assertIn('F9', step['keys'])
        self.assertEqual(len(step['keys'].split(' → ')), len(step['hints']))
        for bad in ('CHECKER 0', 'CHECKER 1', 'CHECKER 33', 'CHECKER 2.5', 'CHECKER 4 2', 'CHECKER x'):
            with self.subTest(cmd=bad):
                with self.assertRaises(ValueError):
                    compile_rows(['TAB', bad, 'EXIT'])

    def test_loop_and_edge_where(self):
        rows = [
            'TAB', 'LOOP|{"where": "boundary-top"}', 'LOOP|{"where": "boundary-bottom"}',
            'LOOP|{"where": "boundary-all"}', 'LOOP|{"where": "open-chains"}',
            'EDGE|{"where": "boundary-all"}', 'EXIT',
        ]
        steps = compile_rows(rows)
        self.assertEqual(steps[2]['where'], 'boundary-top')
        self.assertEqual(steps[5]['where'], 'open-chains')
        for step in (steps[2], steps[5], steps[6]):
            self.assertEqual(len(step['keys'].split(' → ')), len(step['hints']))

    def test_where_validation(self):
        for bad in (
            'TAB|{"where": "boundary-top"}',  # where only on selectors
            'TAB', 'LOOP|{"where": "top"}', 'EXIT',
            'TAB', 'LOOP|{"where": "open-chains", "near": [0, 0, 1]}', 'EXIT',
            'TAB', 'FACE|{"where": "boundary-all"}', 'EXIT',
        ):
            with self.subTest(cmds=bad):
                with self.assertRaises(ValueError):
                    compile_rows([bad])

    def test_circle_accepts_vertices(self):
        step = compile_rows(['CIRC|{"vertices": 40}'])[1]
        self.assertEqual(step['segments'], 40)
        for bad in (2, 257, 40.0, '40', True):
            with self.subTest(vertices=bad):
                with self.assertRaises(ValueError):
                    compile_rows(['CIRC|{"vertices": %s}' % json.dumps(bad)])


class NativeSpinSyntaxTest(unittest.TestCase):
    def test_spin_compiles_native_operation_parameters(self):
        step = compile_rows(['TAB', 'SPIN 180 24 0.09 0 0.22 Y', 'EXIT'])[2]
        self.assertEqual(step['op'], 'SPIN')
        self.assertEqual(step['args'], ['180', '24', '0.09', '0', '0.22', 'Y'])
        self.assertEqual(len(step['keys'].split(' → ')), len(step['hints']))
        self.assertIn('关闭 Use Duplicates', step['keys'])

    def test_spin_rejects_unsafe_or_ambiguous_values(self):
        for cmd in (
            'SPIN 0 24 0.09 0 0.22 Y', 'SPIN 361 24 0.09 0 0.22 Y',
            'SPIN 180 0 0.09 0 0.22 Y', 'SPIN 180 129 0.09 0 0.22 Y',
            'SPIN 180 24 nan 0 0.22 Y', 'SPIN 180 24 0.09 0 0.22 W',
            'SPIN 180 24 0.09 0 0.22', 'SPIN 180 24 0.09 0 0.22 Y extra',
        ):
            with self.subTest(cmd=cmd):
                with self.assertRaises(ValueError):
                    compile_rows(['TAB', cmd, 'EXIT'])

    def test_spin_catalog_documents_local_coordinates(self):
        row = catalog.BY_NAME['SPIN']
        self.assertIn('中心按物体局部坐标', row['defaults'])
        self.assertIn('Blender 原生 Spin', row['note'])


if __name__ == '__main__':
    unittest.main()
