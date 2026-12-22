"""Auto-discovered change-domain rules for ``run_tests.py``.

Why this package exists
-----------------------
Suite scheduling is metadata-driven: test modules declare their tier with a
``# test-suite: ...`` directive (see ``run_tests.discover_suites``).  Change
routing, however, still maps file paths to domains and labels.  Keeping one big
tuple in ``run_tests.py`` made parallel branches conflict on that same block, so
domain rules live in small ``parts/*.py`` modules loaded automatically in
filename order.

Validation is intentionally strict: duplicate domain names, duplicate path
patterns, and exact paths shadowed by an earlier wildcard rule raise
``ValueError`` while the plan loads.  A broken or redundant routing table fails
loudly instead of silently selecting the wrong suites.
"""
from __future__ import annotations

import importlib.util
import fnmatch
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARTS_DIR = HERE / "parts"
REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_parts(parts_dir):
    results = []
    for index, path in enumerate(sorted(Path(parts_dir).glob("*.py"))):
        if path.name.startswith("_"):
            continue
        name = f"_motion_test_plan_{index}_{path.stem}"
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ValueError(f"cannot load test-plan part {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        results.append((path.name, module))
    return results


def path_matches(path, pattern):
    """Match repo-relative POSIX paths; ``<dir>/**`` also matches nested files."""
    if pattern.endswith("/**"):
        base = pattern[:-3]
        return path == base or path.startswith(base + "/")
    if any(ch in pattern for ch in "*?["):
        return fnmatch.fnmatchcase(path, pattern)
    return path == pattern


def validate_domain_rules(rules):
    """Raise ``ValueError`` for duplicate domains/patterns or shadowed exact paths."""
    errors = []
    seen_domains = {}
    seen_patterns = {}
    for index, (domain, patterns, _labels) in enumerate(rules):
        if domain in seen_domains:
            errors.append(f"duplicate change domain {domain!r} ({seen_domains[domain]} and part {index})")
        seen_domains[domain] = index
        for pattern in patterns:
            if pattern in seen_patterns:
                errors.append(f"duplicate path pattern {pattern!r} in {seen_patterns[pattern]} and {domain}")
            seen_patterns[pattern] = domain
            if any(ch in pattern for ch in "*?["):
                continue
            for earlier_domain, earlier_patterns, _ in rules[:index]:
                for earlier in earlier_patterns:
                    if earlier == pattern or not any(ch in earlier for ch in "*?["):
                        continue
                    if path_matches(pattern, earlier):
                        errors.append(
                            f"path pattern {pattern!r} in {domain} is shadowed by "
                            f"{earlier!r} in {earlier_domain}"
                        )
    if errors:
        raise ValueError("invalid change-domain plan:\n  - " + "\n  - ".join(errors))


def load_domain_rules(root=None, parts_dir=None):
    """Load and validate domain rules from ``parts/*.py`` in filename order."""
    # ``root`` is accepted for symmetry with tests/fixtures that build temp repos.
    if root is not None and parts_dir is None:
        candidate = Path(root) / "engine" / "test_plan" / "parts"
        if candidate.is_dir():
            parts_dir = candidate
    parts_dir = Path(parts_dir) if parts_dir is not None else PARTS_DIR
    rules = []
    for _name, module in _load_parts(parts_dir):
        for value in getattr(module, "DOMAIN_RULES", ()):
            rules.append((value[0], tuple(value[1]), None if value[2] is None else tuple(value[2])))
    validate_domain_rules(rules)
    return tuple(rules)