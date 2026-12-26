# test-suite: unit order=39
"""Root layout gate: keep the repository front page on an explicit whitelist.

GitHub shows every tracked top-level entry on the repository home page, so new
scripts, guides, and scratch files belong under an existing directory instead of
the root. This module is part of `run_tests.py`'s blocking unit-test gate so a
misplaced file fails before it reaches master; if an entry truly belongs at the
root, update the whitelist here and the layout paragraph in README.md together.
"""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]

ALLOWED_ROOT_FILES = frozenset({
    ".gitignore",
    "artifacts.index.json",
    "LICENSE",
    "README.md",
    "pyproject.toml",
    "releases.index.json",
    "run_tests.py",
    "site.json",
    "studio.py",
})
ALLOWED_ROOT_DIRS = frozenset({
    ".agents",
    ".github",
    "courses",
    "docs",
    "engine",
    "experiments",
    "perf",
    "scripts",
    "tests",
    "tools",
    "workbench",
})
ALLOWED_ROOT = ALLOWED_ROOT_FILES | ALLOWED_ROOT_DIRS
ALLOWED_ROOT_PY = frozenset({"run_tests.py", "studio.py"})
RUNTIME_IGNORES = frozenset({
    ".git", ".hg", ".svn", ".venv", "__pycache__", ".pytest_cache", "node_modules",
    "build", "releases", "archive", "_site",
})


def root_entries(root=ROOT):
    """Top-level names that are tracked or untracked-but-not-gitignored."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            capture_output=True, check=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return {p.name for p in Path(root).iterdir() if p.name not in RUNTIME_IGNORES}
    names = set()
    for raw in proc.stdout.split(b"\0"):
        if raw:
            names.add(raw.decode("utf-8", "surrogateescape").split("/", 1)[0])
    return names


def layout_errors(entries):
    entries = set(entries)
    errors = []
    unexpected = sorted(entries - ALLOWED_ROOT)
    if unexpected:
        errors.append(
            "根目录出现未登记条目：" + ", ".join(unexpected)
            + "（脚本请放到 tests/、scripts/、perf/ 或 tools/，文档请放到 docs/ 或 .github/；"
              "确需留在根目录时同步更新 tests/test_repo_layout.py 与 README.md）"
        )
    unexpected_py = sorted(e for e in entries if e.endswith(".py") and e not in ALLOWED_ROOT_PY)
    if unexpected_py:
        errors.append("根目录只允许 studio.py 和 run_tests.py 两个 Python 脚本：" + ", ".join(unexpected_py))
    unexpected_docs = sorted(e for e in entries if e.endswith((".md", ".txt")) and e != "README.md")
    if unexpected_docs:
        errors.append("根目录 Markdown/文本只允许 README.md：" + ", ".join(unexpected_docs))
    return errors


class RootLayoutTest(unittest.TestCase):
    def test_root_layout_matches_whitelist(self):
        self.assertEqual(layout_errors(root_entries()), [])

    def test_root_python_scripts_are_limited_to_entry_points(self):
        root_py = sorted(e for e in root_entries() if e.endswith(".py"))
        self.assertEqual(root_py, sorted(ALLOWED_ROOT_PY))

    def test_gate_rejects_synthetic_clutter(self):
        errors = layout_errors({"studio.py", "run_tests.py", "tests", "helper.py", "NOTES.md"})
        self.assertEqual(len(errors), 3, errors)
        self.assertIn("helper.py", errors[0])
        self.assertIn("NOTES.md", errors[0])
        self.assertEqual(layout_errors(ALLOWED_ROOT), [])


if __name__ == "__main__":
    unittest.main()