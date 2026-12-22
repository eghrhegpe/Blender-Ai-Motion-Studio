"""Linked duplication metadata is a strict, operation-scoped Boolean."""
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def parse(row):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'fixture.json'
        path.write_text(json.dumps({'title': 'linked fixture', 'chapters': [{'title': 'fixture', 'steps': [
            {'cmd': 'ADD', 'title': 'cube'}, {'title': 'step', **row}]}]}), encoding='utf-8')
        with patch.object(sys, 'argv', ['scene.py', str(path)]):
            return runpy.run_path(str(ROOT / 'engine/scene.py'))['S'][-1]


class LinkedStepTest(unittest.TestCase):
    def test_valid_duplicate_keys_and_metadata(self):
        for fields, linked in [({}, False), ({'linked': False}, False), ({'linked': True}, True)]:
            with self.subTest(fields=fields):
                step = parse({'cmd': 'D X 1', **fields})
                self.assertIs(step['linked'], linked)
                self.assertEqual(step['keys'], f"{'Alt+D' if linked else 'Shift+D'} → X → 1 → Enter")
                self.assertEqual(len(step['hints']), 4)

    def test_linked_requires_exact_bool(self):
        for value in (None, 0, 0.0, 1, '', 'false', [], {}):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, r'Invalid step 2 \(chapter 1\): linked is only valid on D'):
                    parse({'cmd': 'D X 1', 'linked': value})

    def test_linked_field_on_any_other_command_is_invalid(self):
        for cmd in ('G X 1', 'ADD', 'TAB', 'MIRROR X', 'PIVOT CURSOR', 'PRE'):
            for value in (True, False, None, 0, ''):
                with self.subTest(cmd=cmd, value=value):
                    with self.assertRaisesRegex(ValueError, r'Invalid step 2 \(chapter 1\): linked is only valid on D'):
                        parse({'cmd': cmd, 'linked': value})


if __name__ == '__main__':
    unittest.main()
