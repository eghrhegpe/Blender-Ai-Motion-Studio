"""Read-only-first retention planner for ephemeral GitHub Actions caches.

Managed cache classes (all other caches are left untouched):

* ``pages-course-assets-*`` — rolling Pages asset cache; keep the newest ``--pages-keep`` entries.
* ``course-release-state-v1-*`` — resumable per-BuildID release build/pack cache; keep the newest
  ``--release-state-keep`` entries.

Toolchain caches (``blender-*``, ``fonts-*``, pip etc.) are never candidates.  Default is
dry-run; ``--apply --repo OWNER/REPO`` calls ``gh api -X DELETE repos/OWNER/REPO/actions/caches/<id>``
only for prune candidates.

Usage:
    python scripts/cache_retention.py --caches-json actions-caches.json
    python scripts/cache_retention.py --caches-json actions-caches.json --pages-keep 2 --release-state-keep 10 --json
    python scripts/cache_retention.py --caches-json actions-caches.json --repo OWNER/REPO --apply
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

PAGES_PREFIX = "pages-course-assets-"
RELEASE_STATE_PREFIX = "course-release-state-v1-"
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def normalize_caches(payload):
    """Flatten GitHub Actions caches API payloads into normalized cache rows."""
    rows = []

    def visit(node):
        if isinstance(node, list):
            for item in node:
                visit(item)
        elif isinstance(node, dict):
            if isinstance(node.get("actions_caches"), list):
                visit(node["actions_caches"])
                return
            if isinstance(node.get("caches"), list):
                visit(node["caches"])
                return
            key = node.get("key")
            cache_id = node.get("id")
            if not isinstance(key, str) or not key or not isinstance(cache_id, int) or isinstance(cache_id, bool):
                return
            size = node.get("size_in_bytes", node.get("sizeInBytes", 0))
            try:
                size = int(size or 0)
            except (TypeError, ValueError):
                size = 0
            rows.append({
                "id": cache_id,
                "key": key,
                "size_bytes": max(size, 0),
                "created_at": str(node.get("created_at") or node.get("createdAt") or ""),
                "last_accessed_at": str(node.get("last_accessed_at") or node.get("lastAccessedAt") or ""),
                "ref": str(node.get("ref") or ""),
            })

    visit(payload)
    deduped = {}
    for row in rows:
        deduped.setdefault(row["id"], row)
    return list(deduped.values())


def cache_class(key):
    if key.startswith(PAGES_PREFIX):
        return "pages"
    if key.startswith(RELEASE_STATE_PREFIX):
        return "release_state"
    return "unmanaged"


def plan(caches, pages_keep=2, release_state_keep=10, protected_keys=()):
    """Keep newest N caches in each managed class; return keep/prune and untouched keys."""
    for name, value in (("pages_keep", pages_keep), ("release_state_keep", release_state_keep)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    protected = set(protected_keys)
    groups = {"pages": [], "release_state": []}
    unmanaged = []
    for row in caches:
        kind = cache_class(row["key"])
        if kind == "unmanaged":
            unmanaged.append(row)
        else:
            groups[kind].append(row)
    limits = {"pages": pages_keep, "release_state": release_state_keep}
    kept = []
    pruned = []
    for kind in ("pages", "release_state"):
        ordered = sorted(groups[kind], key=lambda row: (row.get("created_at", ""), row["id"]), reverse=True)
        newest_ids = {row["id"] for row in ordered[:limits[kind]]}
        for row in ordered:
            clean = dict(row)
            clean["class"] = kind
            if row["id"] in newest_ids:
                clean["reason"] = f"newest {limits[kind]} {kind} cache(s)"
                kept.append(clean)
            elif row["key"] in protected:
                clean["reason"] = "protected key"
                kept.append(clean)
            else:
                clean["reason"] = f"older than newest {limits[kind]} {kind} cache(s)"
                pruned.append(clean)
    kept.sort(key=lambda row: (row["class"], row["key"], row["id"]))
    pruned.sort(key=lambda row: (row["class"], row["key"], row["id"]))
    unmanaged.sort(key=lambda row: (row["key"], row["id"]))
    return {
        "policy": {
            "pages_keep": pages_keep,
            "release_state_keep": release_state_keep,
            "protected_keys": sorted(protected),
        },
        "keep": kept,
        "prune": pruned,
        "unmanaged": [
            {"id": row["id"], "key": row["key"], "size_bytes": row["size_bytes"]}
            for row in unmanaged
        ],
        "prune_bytes": sum(row["size_bytes"] for row in pruned),
        "keep_bytes": sum(row["size_bytes"] for row in kept),
    }


def apply_plan(retention_plan, repo, runner=subprocess.run):
    """Delete prune candidates through the GitHub Actions caches API."""
    if not isinstance(repo, str) or not REPO_RE.fullmatch(repo):
        raise ValueError("repo must be OWNER/REPO")
    deleted = []
    failed = []
    for row in retention_plan.get("prune", []):
        try:
            result = runner(
                ["gh", "api", "-X", "DELETE", f"repos/{repo}/actions/caches/{row['id']}"],
                capture_output=True, text=True, timeout=120,
            )
            code = result.returncode
        except Exception as error:  # pragma: no cover - defensive subprocess wrapper
            failed.append({"id": row["id"], "key": row["key"], "error": str(error)})
            continue
        if code == 0:
            deleted.append({"id": row["id"], "key": row["key"], "size_bytes": row.get("size_bytes", 0)})
        else:
            failed.append({
                "id": row["id"], "key": row["key"],
                "error": (getattr(result, "stderr", "") or "").strip() or f"exit {code}",
            })
    return {
        "deleted": deleted,
        "failed": failed,
        "freed_bytes": sum(row["size_bytes"] for row in deleted),
    }


def _mb(value):
    return f"{value / (1024 * 1024):.1f} MB"


def render_summary(result, applied=None):
    policy = result["policy"]
    lines = [
        "## Actions cache retention plan",
        "",
        f"- Policy: pages keep **{policy['pages_keep']}**, release-state keep **{policy['release_state_keep']}**",
        f"- Keep managed: {len(result['keep'])} cache(s), {_mb(result['keep_bytes'])}",
        f"- Prune candidates: {len(result['prune'])} cache(s), {_mb(result['prune_bytes'])}",
        f"- Unmanaged caches left untouched: {len(result['unmanaged'])}",
        "",
    ]
    if result["prune"]:
        lines += ["| Class | Key | ID | Size |", "| --- | --- | ---: | ---: |"]
        for row in result["prune"][:30]:
            lines.append(f"| {row['class']} | `{row['key']}` | {row['id']} | {_mb(row['size_bytes'])} |")
        if len(result["prune"]) > 30:
            lines.append(f"| ... | {len(result['prune']) - 30} more | | |")
        lines.append("")
    else:
        lines += ["No managed caches need pruning.", ""]
    if applied is not None:
        lines += [
            f"- Applied: deleted {len(applied['deleted'])} cache(s), freed {_mb(applied['freed_bytes'])}",
            "",
        ]
        if applied["failed"]:
            lines += ["### Failed deletions", ""]
            for row in applied["failed"]:
                lines.append(f"- `{row['key']}` (id {row['id']}): {row['error']}")
            lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--caches-json", type=Path, required=True,
                        help="JSON from `gh api --paginate --slurp repos/OWNER/REPO/actions/caches?per_page=100`")
    parser.add_argument("--pages-keep", type=int, default=2)
    parser.add_argument("--release-state-keep", type=int, default=10)
    parser.add_argument("--protect-key", action="append", default=[],
                        help="additional cache key to protect (repeatable)")
    parser.add_argument("--repo", help="OWNER/REPO, required for --apply")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--github-summary", action="store_true")
    parser.add_argument("--apply", action="store_true",
                        help="delete planned caches via gh api")
    args = parser.parse_args(argv)
    if args.pages_keep < 0 or args.release_state_keep < 0:
        parser.error("--pages-keep and --release-state-keep must be >= 0")
    try:
        payload = json.loads(args.caches_json.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        parser.error(f"cannot read --caches-json: {error}")
    result = plan(
        normalize_caches(payload), pages_keep=args.pages_keep,
        release_state_keep=args.release_state_keep, protected_keys=args.protect_key,
    )
    applied = None
    if args.apply:
        if not (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")):
            parser.error("--apply requires GH_TOKEN or GITHUB_TOKEN")
        if not args.repo:
            parser.error("--apply requires --repo OWNER/REPO")
        try:
            applied = apply_plan(result, args.repo)
        except ValueError as error:
            parser.error(str(error))
        result["applied"] = applied
    if args.github_summary:
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if not summary_path:
            parser.error("--github-summary requires GITHUB_STEP_SUMMARY in the environment")
        with open(summary_path, "a", encoding="utf-8") as stream:
            stream.write(render_summary(result, applied) + "\n")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(render_summary(result, applied))
    return 1 if applied and applied["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())