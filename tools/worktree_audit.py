#!/usr/bin/env python3
"""Read-only inventory of git worktrees and local branches, with cleanup suggestions.

The studio repo accumulates one worktree per experiment.  Many of those
branches are already merged or patch-equivalent to the base branch, but the
worktrees and branches stay behind and make ``git worktree list`` and branch
audits noisy.  This tool never deletes anything: it classifies every local
branch and worktree and prints (or JSON-serialises) the exact commands a human
or a follow-up cleanup can run.

Landing classification for each local branch relative to ``--base`` (default
``origin/master``):

* ``active``   — ``git cherry <base> <branch>`` reports at least one ``+``
                 commit (work that is NOT in the base branch);
* ``merged``   — ``git branch --merged <base>`` lists it;
* ``absorbed`` — no unique commits, but not an ancestor of base (the same
                 patch landed via rebase/cherry-pick, so git cannot say
                 "merged").

A branch checked out in any worktree is reported with ``state="current"`` and
``landing`` set to one of the three above.

Safety rules for suggestions:
  * never suggest removing the main worktree (``--root``);
  * never suggest removing a dirty worktree (uncommitted changes);
  * never suggest removing/deleting a branch with landing ``active``;
  * never suggest deleting the base branch itself;
  * branch deletion for a branch held by a removable worktree is listed under
    ``branch_delete_after_worktree_removal`` (phase two), not mixed with
    branches that can be deleted right away.

Run::

    python3 tools/worktree_audit.py
    python3 tools/worktree_audit.py --print-commands
    python3 tools/worktree_audit.py --json-out /tmp/worktree-audit.json
"""
import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
from pathlib import Path


def _git(root, *args, check=True):
    proc = subprocess.run(["git", "-C", str(root), *args], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, encoding="utf-8")
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def parse_worktrees(text):
    """Parse ``git worktree list --porcelain`` into a list of dicts."""
    entries, current = [], None
    for line in text.splitlines():
        if not line.strip():
            if current:
                entries.append(current)
            current = None
            continue
        if current is None:
            current = {"path": None, "branch": None, "detached": False, "bare": False, "sha": None}
        key, _, value = line.partition(" ")
        if key == "worktree":
            current["path"] = value
        elif key == "HEAD":
            current["sha"] = value
        elif key == "branch":
            current["branch"] = value[len("refs/heads/"):] if value.startswith("refs/heads/") else value
        elif key == "detached":
            current["detached"] = True
        elif key == "bare":
            current["bare"] = True
    if current:
        entries.append(current)
    return entries


def _unique_commits(root, base, branch):
    out = _git(root, "cherry", base, branch, check=False)
    return [line[2:].strip() for line in out.splitlines() if line.startswith("+ ")]


def _dirty(path):
    if not Path(path).is_dir():
        return None
    return bool(_git(path, "status", "--porcelain", check=False).strip())


def audit(root, base="origin/master"):
    root = Path(root).resolve()
    if _git(root, "rev-parse", "--verify", "--quiet", base, check=False).strip() == "":
        raise ValueError(f"base ref {base!r} not found; pass --base explicitly")
    worktrees = parse_worktrees(_git(root, "worktree", "list", "--porcelain"))
    branches = [b for b in _git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads").splitlines() if b]
    merged = {b for b in _git(root, "branch", "--merged", base, "--format=%(refname:short)").splitlines() if b}

    checked_out = {}
    for wt in worktrees:
        wt_path = Path(wt["path"]).resolve() if wt["path"] else None
        wt["path"] = str(wt_path) if wt_path else wt["path"]
        wt["is_main"] = wt_path == root
        wt["external"] = bool(wt_path) and wt_path != root
        if wt.get("branch"):
            checked_out[wt["branch"]] = wt["path"]

    # Subprocess-bound work (56 worktree status scans + one `git cherry` per
    # branch) dominates wall time; run it concurrently.
    workers = min(16, (os.cpu_count() or 4) * 2)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        dirty_futures = {wt["path"]: pool.submit(_dirty, wt["path"]) for wt in worktrees if wt["path"]}
        unique_futures = {b: pool.submit(_unique_commits, root, base, b) for b in branches}
        for wt in worktrees:
            wt["dirty"] = dirty_futures[wt["path"]].result() if wt["path"] in dirty_futures else None
        unique_by_branch = {b: f.result() for b, f in unique_futures.items()}

    branch_rows, landing = [], {}
    for branch in sorted(branches):
        unique = unique_by_branch[branch]
        if unique:
            state = "active"
        elif branch in merged:
            state = "merged"
        else:
            state = "absorbed"
        landing[branch] = state
        branch_rows.append({
            "branch": branch,
            "state": "current" if branch in checked_out else state,
            "landing": state,
            "unique_commits": len(unique),
            "checked_out_at": checked_out.get(branch),
        })

    for wt in worktrees:
        branch = wt.get("branch")
        wt["landing"] = landing.get(branch, "detached" if wt.get("detached") else "unknown")

    # Suggestions are conservative: clean, non-main worktrees whose branch has
    # nothing unique; and branches with nothing unique that are not held by a
    # worktree that stays.
    worktree_remove, branch_delete, branch_delete_after, skipped = [], [], [], []
    removable_paths = set()
    for wt in worktrees:
        if wt["is_main"]:
            continue
        if wt["landing"] not in ("merged", "absorbed"):
            continue
        if wt["dirty"]:
            skipped.append({"path": wt["path"], "branch": wt.get("branch"), "reason": "dirty worktree"})
            continue
        removable_paths.add(wt["path"])
        worktree_remove.append({"path": wt["path"], "branch": wt.get("branch"),
                                "command": f"git worktree remove {wt['path']!r}"})
    base_short = base.split("/")[-1]
    for row in branch_rows:
        if row["landing"] not in ("merged", "absorbed") or row["branch"] == base_short:
            continue
        if row["state"] == "current":
            where = row["checked_out_at"]
            if where in removable_paths:
                branch_delete_after.append({"branch": row["branch"], "state": row["landing"],
                                            "command": f"git branch -D {row['branch']}"})
            else:
                skipped.append({"branch": row["branch"], "reason": f"checked out at {where}"})
            continue
        branch_delete.append({"branch": row["branch"], "state": row["landing"],
                              "command": f"git branch -D {row['branch']}"})

    return {
        "schema": 1,
        "root": str(root),
        "base": base,
        "summary": {
            "worktrees": len(worktrees),
            "external_worktrees": sum(1 for w in worktrees if w["external"]),
            "dirty_worktrees": sum(1 for w in worktrees if w["dirty"]),
            "branches": len(branch_rows),
            "active_branches": sum(1 for r in branch_rows if r["landing"] == "active"),
            "merged_branches": sum(1 for r in branch_rows if r["landing"] == "merged"),
            "absorbed_branches": sum(1 for r in branch_rows if r["landing"] == "absorbed"),
            "current_branches": sum(1 for r in branch_rows if r["state"] == "current"),
        },
        "worktrees": worktrees,
        "branches": branch_rows,
        "suggestions": {
            "worktree_remove": worktree_remove,
            "branch_delete": branch_delete,
            "branch_delete_after_worktree_removal": branch_delete_after,
            "skipped": skipped,
        },
    }


def _print_summary(report):
    s = report["summary"]
    print(f"base: {report['base']}   root: {report['root']}")
    print(f"worktrees: {s['worktrees']} total, {s['external_worktrees']} outside root, {s['dirty_worktrees']} dirty")
    print(f"branches: {s['branches']} total — active {s['active_branches']}, merged {s['merged_branches']}, "
          f"absorbed {s['absorbed_branches']}, current {s['current_branches']}")
    if s["active_branches"]:
        print("active (has commits not in base — review/merge/drop before deleting):")
        for row in report["branches"]:
            if row["landing"] == "active":
                print(f"  {row['branch']}  (+{row['unique_commits']})")
    sug = report["suggestions"]
    print(f"suggested: remove {len(sug['worktree_remove'])} worktree(s), delete {len(sug['branch_delete'])} branch(es) now, "
          f"{len(sug['branch_delete_after_worktree_removal'])} after worktree removal; skipped {len(sug['skipped'])}")
    for item in sug["skipped"]:
        print(f"  skip {item}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--base", default="origin/master")
    parser.add_argument("--json-out", help="write the full JSON report here")
    parser.add_argument("--print-commands", action="store_true",
                        help="print the suggested git commands (does not execute them)")
    args = parser.parse_args(argv)
    report = audit(args.root, args.base)
    _print_summary(report)
    if args.print_commands:
        sug = report["suggestions"]
        for item in sug["worktree_remove"]:
            print(item["command"])
        for item in sug["branch_delete"]:
            print(item["command"])
        for item in sug["branch_delete_after_worktree_removal"]:
            print(item["command"])
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"json: {out}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError) as exc:
        print(f"worktree_audit: {exc}", file=sys.stderr)
        sys.exit(2)