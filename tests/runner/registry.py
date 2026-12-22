"""Auto-discovered scheduler fragments.

The runner's test tiers are discovered from per-module ``# test-suite:`` metadata
(see ``run_tests.discover_suites``).  What remains central is the change-domain
policy table: which files trigger which suites.  Each fragment in
``tests/runner/fragments/*.py`` owns one thematic slice of ``DOMAIN_RULES`` and
is discovered automatically; adding a course/experiment domain edits one small
fragment instead of the 700-line runner.

Fragment contract (pure stdlib, no imports needed):
    DOMAIN_RULES = (
        (order, domain, patterns, labels_or_None), ...
    )

* ``order`` is an integer sort key (ascending, ties broken by domain name).
* ``domain`` must be globally unique across fragments.
* ``patterns`` is an iterable of path/glob strings understood by
  ``run_tests._path_matches``.
* ``labels`` is ``None`` (domain only reports) or an iterable of suite labels.
  The special domain ``course-generic`` may receive dynamic course-gate labels
  from the runner; fragments describe the static mapping only.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_fragment(path: Path):
    spec = importlib.util.spec_from_file_location(f"_runner_fragment_{path.stem}", path)
    if spec is None or spec.loader is None:  # pragma: no cover - platform guard
        raise ImportError(f"cannot load runner fragment: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _normalize_rules(module, path: Path):
    raw = getattr(module, "DOMAIN_RULES", None)
    if raw is None:
        return []
    rules = []
    for entry in raw:
        if not isinstance(entry, (tuple, list)) or len(entry) != 4:
            raise ValueError(f"{path.name}: DOMAIN_RULES entries must be (order, domain, patterns, labels)")
        order, domain, patterns, labels = entry
        if not isinstance(order, int) or isinstance(order, bool):
            raise ValueError(f"{path.name}: order must be an int for domain {domain!r}")
        if not isinstance(domain, str) or not domain:
            raise ValueError(f"{path.name}: domain must be a non-empty string")
        patterns = tuple(patterns)
        if not patterns or not all(isinstance(p, str) and p for p in patterns):
            raise ValueError(f"{path.name}: patterns must be non-empty strings for domain {domain!r}")
        if labels is not None:
            labels = None if labels is None else tuple(labels)
            if not all(isinstance(label, str) and label for label in labels):
                raise ValueError(f"{path.name}: labels must be non-empty strings for domain {domain!r}")
        rules.append((order, domain, patterns, labels))
    return rules


def load_registry(root, fragment_dir=None):
    """Load and validate all ``DOMAIN_RULES`` fragments under ``fragment_dir``.

    Returns ``{"DOMAIN_RULES": tuple(...), "fragments": tuple(names)}``.
    Sorting is deterministic: ``order`` first, then ``domain``.  Duplicate
    domains or fragment basenames fail closed so a copy/paste mistake cannot
    silently shadow an existing policy rule.
    """
    root = Path(root)
    folder = Path(fragment_dir) if fragment_dir is not None else root / "tests" / "runner" / "fragments"
    if not folder.is_dir():
        return {"DOMAIN_RULES": (), "fragments": ()}
    files = sorted(p for p in folder.glob("*.py") if not p.name.startswith("_"))
    fragments = []
    rules = []
    seen_domains = {}
    for path in files:
        module = _load_fragment(path)
        for order, domain, patterns, labels in _normalize_rules(module, path):
            if domain in seen_domains:
                raise ValueError(
                    f"duplicate domain {domain!r} in runner fragments: "
                    f"{seen_domains[domain]} and {path.name}")
            seen_domains[domain] = path.name
            rules.append((order, domain, patterns, labels))
        fragments.append(path.name)
    rules.sort(key=lambda row: (row[0], row[1]))
    # Runner-facing shape: (domain, patterns, labels); fragments keep the
    # explicit order key for deterministic merging across files.
    return {"DOMAIN_RULES": tuple((d, pats, labels) for _, d, pats, labels in rules),
            "fragments": tuple(fragments)}
