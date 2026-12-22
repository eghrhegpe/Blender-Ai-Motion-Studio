"""Protect the single site audit entry from stale merges and missed helper tests."""
from importlib import import_module
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from collections import Counter

import run_tests
from tests import test_site_build


HERE = Path(__file__).resolve().parent


def ids(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from ids(test)
        else:
            yield test.id()


class SiteSuiteDiscoveryTest(unittest.TestCase):
    def test_audit_runs_every_helper_test_exactly_once(self):
        # Independent inventory: no dependency on the audited aggregator's selection.
        helpers = [p.stem for p in sorted(HERE.glob('test_site_*.py'))
                   if p.read_text(encoding='utf-8').partition('\n')[0].strip() == '# test-suite: helper']
        self.assertTrue({'test_site_home', 'test_site_course', 'test_site_practice',
                         'test_site_manifest', 'test_site_visual'}.issubset(helpers))
        self.assertEqual((HERE / 'test_site_build.py').read_text(encoding='utf-8').splitlines()[0],
                         '# test-suite: audit strict_site script order=2')
        expected = Counter(test_id for name in helpers for test_id in ids(
            unittest.TestLoader().loadTestsFromModule(import_module('tests.' + name))))
        actual = Counter(ids(unittest.TestLoader().loadTestsFromModule(test_site_build)))
        self.assertTrue(expected)
        self.assertTrue(set(helpers) <= set(run_tests.SUITES['manual']))
        self.assertIn('test_site_course_actions', run_tests.SUITES['unit'])
        self.assertEqual(sum(row['module'] == 'test_site_build' for row in run_tests.SUITES['audits']), 1)
        self.assertNotIn('test_site_build', run_tests.SUITES['unit'])
        self.assertEqual(actual, expected)
        self.assertTrue(all(n == 1 for n in actual.values()))
        self.assertFalse(any('test_site_course_actions.' in test_id for test_id in actual))

    def test_new_class_auto_included(self):
        module = import_module('tests.test_site_home')

        class FutureContract(unittest.TestCase):
            def test_future(self):
                pass

        wanted = FutureContract('test_future').id()
        with patch.object(module, 'FutureContract', FutureContract, create=True):
            actual = Counter(ids(unittest.TestLoader().loadTestsFromModule(test_site_build)))
        self.assertEqual(actual[wanted], 1)

    def test_site_scope_includes_discovered_ordinary_unit_modules(self):
        label = 'site unit tests'
        future = 'test_site_future'
        with patch.dict(run_tests.SUITES, {'unit': [*run_tests.SUITES['unit'], future]}):
            for path in ('scripts/site_presentation.py', 'tests/test_site_course_actions.py',
                         f'tests/{future}.py'):
                plan = run_tests.select_domains([path])
                self.assertEqual(plan['labels'], ['test_docs.py', 'test_site_build.py', label])
                self.assertFalse(plan['escalated_full_gate'])
                suites = run_tests.build_scope_suites(plan['labels'], full_gate=False)
                command = next(command for name, command, _ in suites if name == label)
                want = ['tests.' + name for name in run_tests.SUITES['unit']
                        if name.startswith('test_site_')]
                self.assertEqual(command[3:], want)
                self.assertEqual(len(want), len(set(want)))
                self.assertIn('tests.' + future, want)
                self.assertNotIn('tests.test_site_build', want)
                self.assertNotIn('tests.test_site_home', want)

    def test_site_subset_never_duplicates_full_unit_gate_or_discovers_everything(self):
        label = 'site unit tests'
        plan = run_tests.select_domains(['scripts/site_presentation.py', 'engine/share.py'])
        self.assertIn('unit tests', plan['labels'])
        self.assertNotIn(label, plan['labels'])
        calls = run_tests.build_scope_suites(['unit tests', label], full_gate=False)
        self.assertEqual([name for name, _, _ in calls], ['unit tests'])
        with patch.dict(run_tests.SUITES, {'unit': ['test_geometry_math']}):
            self.assertNotIn(label, run_tests.select_domains(['scripts/site_presentation.py'])['labels'])
            self.assertEqual(run_tests.build_scope_suites([label], full_gate=False), [])

    def test_new_helper_discovered_without_editing_aggregator(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name, marker in [('test_site_new.py', '# test-suite: helper'),
                                 ('test_site_fast.py', 'import unittest'),
                                 ('test_other.py', '# test-suite: helper'),
                                 ('test_site_manual.py', '# test-suite: manual')]:
                (folder / name).write_text(marker + '\n', encoding='utf-8')
            self.assertEqual(test_site_build.site_helpers(folder), ['test_site_new'])


if __name__ == '__main__':
    unittest.main()
