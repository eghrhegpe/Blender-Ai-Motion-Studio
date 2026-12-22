# test-suite: audit strict_site script order=2
"""Stable site audit entry; each opted-in helper owns its own test classes.

Add a test_site_*.py module with first line ``# test-suite: helper`` to
join this audit. Ordinary test_site_*.py modules still enter the fast gate.
"""
from importlib import import_module
from pathlib import Path
import unittest

if __package__:
    from .site_build_support import ROOT, parse  # legacy names
else:
    from site_build_support import ROOT, parse


def site_helpers(folder):
    """Discover only site audit helpers, in deterministic filename order."""
    names = []
    for path in sorted(Path(folder).glob('test_site_*.py')):
        if path.is_symlink():
            raise ValueError(f'{path.name}: site test module must not be a symlink')
        if path.name == Path(__file__).name or not path.is_file():
            continue
        with path.open(encoding='utf-8') as source:
            if source.readline().strip() == '# test-suite: helper':
                names.append(path.stem)
    return names


def load_tests(loader, tests, pattern):
    if tests.countTestCases():
        raise ValueError('site audit entry must not contain direct test classes')
    for name in site_helpers(Path(__file__).resolve().parent):
        module = import_module(f'{__package__}.{name}' if __package__ else name)
        tests.addTests(loader.loadTestsFromModule(module))
    return tests


if __name__ == '__main__':
    unittest.main()
