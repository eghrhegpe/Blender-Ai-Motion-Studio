# test-suite: unit order=43
"""Unit tests for tools/worktree_audit.py on a synthetic git repository.

Builds a repo with: an active branch (+1 unique commit), a merged branch
(--no-ff merge), an absorbed branch (cherry-picked to master, so `git cherry`
reports no `+`), one clean worktree on the merged branch and one dirty
worktree on the absorbed branch.  Verifies the read-only classification and
that the conservative suggestion rules never touch active/dirty/main entries.

Run alone: ``python -m unittest tests.test_worktree_audit``.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import worktree_audit as wa  # noqa: E402


def _git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True,
                          capture_output=True, text=True, encoding="utf-8").stdout


def _commit(repo, name, text):
    (repo / name).write_text(text, encoding="utf-8")
    _git(repo, "add", name)
    _git(repo, "commit", "-qm", f"add {name}")


class WorktreeAuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = base / "main"
        self.root.mkdir()
        _git(self.root, "init", "-q", "-b", "master")
        _git(self.root, "config", "user.email", "audit@example.invalid")
        _git(self.root, "config", "user.name", "audit")
        _commit(self.root, "a.txt", "A\n")

        _git(self.root, "checkout", "-qb", "active")
        _commit(self.root, "b.txt", "B\n")
        _git(self.root, "checkout", "-q", "master")

        _git(self.root, "checkout", "-qb", "merged")
        _commit(self.root, "c.txt", "C\n")
        _git(self.root, "checkout", "-q", "master")
        _git(self.root, "merge", "-q", "--no-ff", "merged", "-m", "merge merged")

        _git(self.root, "checkout", "-qb", "absorbed")
        _commit(self.root, "d.txt", "D\n")
        _git(self.root, "checkout", "-q", "master")
        _git(self.root, "cherry-pick", "absorbed")
        _git(self.root, "commit", "-q", "--amend", "-m", "absorbed (picked)")

        self.wt_merged = base / "wt-merged"
        self.wt_dirty = base / "wt-dirty"
        _git(self.root, "worktree", "add", "-q", str(self.wt_merged), "merged")
        _git(self.root, "worktree", "add", "-q", str(self.wt_dirty), "absorbed")
        (self.wt_dirty / "scratch.txt").write_text("uncommitted\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_classifies_branches_and_worktrees(self):
        report = wa.audit(self.root, base="master")
        by_branch = {row["branch"]: row for row in report["branches"]}
        self.assertEqual(by_branch["active"]["landing"], "active")
        self.assertEqual(by_branch["active"]["state"], "active")
        self.assertEqual(by_branch["active"]["unique_commits"], 1)
        self.assertEqual(by_branch["merged"]["landing"], "merged")
        self.assertEqual(by_branch["merged"]["state"], "current")
        self.assertEqual(by_branch["absorbed"]["landing"], "absorbed")
        self.assertEqual(by_branch["absorbed"]["state"], "current")
        self.assertEqual(report["summary"]["active_branches"], 1)
        self.assertEqual(report["summary"]["worktrees"], 3)
        self.assertEqual(report["summary"]["external_worktrees"], 2)
        self.assertEqual(report["summary"]["dirty_worktrees"], 1)

    def test_suggestions_respect_safety_rules(self):
        report = wa.audit(self.root, base="master")
        sug = report["suggestions"]
        removed_paths = {Path(item["path"]).resolve() for item in sug["worktree_remove"]}
        self.assertEqual(removed_paths, {self.wt_merged.resolve()})
        self.assertNotIn(self.root.resolve(), removed_paths)
        self.assertNotIn(self.wt_dirty.resolve(), removed_paths)
        skipped_paths = {Path(item["path"]).resolve() for item in sug["skipped"] if item.get("path")}
        self.assertIn(self.wt_dirty.resolve(), skipped_paths)
        after = {item["branch"] for item in sug["branch_delete_after_worktree_removal"]}
        self.assertEqual(after, {"merged"})
        self.assertNotIn("active", {item["branch"] for item in sug["branch_delete"]})
        self.assertNotIn("master", {item["branch"] for item in sug["branch_delete"]})
        json.dumps(report)  # must stay serialisable for --json-out

    def test_cli_runs_and_reports_json(self):
        out = Path(self.tmp.name) / "report.json"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "worktree_audit.py"),
             "--root", str(self.root), "--base", "master",
             "--print-commands", "--json-out", str(out)],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("git worktree remove", proc.stdout)
        self.assertIn("git branch -D", proc.stdout)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["base"], "master")


if __name__ == "__main__":
    unittest.main()