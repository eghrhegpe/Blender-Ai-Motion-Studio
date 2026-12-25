"""Read-only-first retention planner for old GitHub Release course packages.

Asset safety: course releases are immutable and each course keeps its newest versions while
older full packages (hundreds of MB each) accumulate on GitHub Releases.  This planner keeps:

* the newest ``--keep`` versions per course (semantic version order, default 2), and
* every tag currently referenced by ``releases.index.json`` (never prune a live manifest entry).

Non-course tags, drafts and prereleases are never candidates.  ``--apply`` deletes only the
GitHub Release object via ``gh release delete <tag> --yes``; git tags stay in place for audit
and deterministic version planning.  Default is dry-run.

Usage:
    python scripts/release_retention.py --root . --releases-json releases-api.json
    python scripts/release_retention.py --root . --releases-json releases-api.json --keep 2 --json
    python scripts/release_retention.py --root . --releases-json releases-api.json --apply
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import releases_index  # noqa: E402

API_TAG = re.compile(
    r"^course-(?P<course>[A-Za-z0-9][A-Za-z0-9_-]*?)-(?P<version>V[0-9]+(?:\.[0-9]+)*)$"
)


def normalize_releases(payload):
    """Flatten GitHub API payload variants into {tag, draft, prerelease, assets_bytes, raw}."""
    rows = []

    def visit(node):
        if isinstance(node, list):
            for item in node:
                visit(item)
        elif isinstance(node, dict):
            if isinstance(node.get("releases"), list):
                visit(node["releases"])
                return
            tag = node.get("tag_name") or node.get("tagName")
            if not isinstance(tag, str) or not tag:
                return
            assets = node.get("assets") if isinstance(node.get("assets"), list) else []
            total = 0
            for asset in assets:
                if isinstance(asset, dict):
                    size = asset.get("size")
                    if isinstance(size, int) and not isinstance(size, bool) and size > 0:
                        total += size
            rows.append({
                "tag": tag,
                "draft": bool(node.get("draft", node.get("isDraft", False))),
                "prerelease": bool(node.get("prerelease", node.get("isPrerelease", False))),
                "assets_bytes": total,
                "release_url": node.get("html_url") or node.get("url") or "",
            })

    visit(payload)
    deduped = {}
    for row in rows:
        deduped.setdefault(row["tag"], row)
    return list(deduped.values())


def index_tags(root, index_path=None):
    """Tags currently referenced by releases.index.json (must never be pruned)."""
    root = Path(root)
    index_file = Path(index_path) if index_path else root / releases_index.INDEX
    if not index_file.is_file():
        return set()
    try:
        data = releases_index.load_index(index_file)
    except ValueError:
        return set()
    return ({item["tag"] for item in data.get("releases", [])}
            | {item["source"]["tag"] for item in data.get("artifacts", [])}
            | {item["tag"] for item in data.get("arachne_full", [])})


def plan(release_rows, keep=2, protected_tags=()):
    """Compute keep/prune lists per course; pure function, never deletes anything."""
    if isinstance(keep, bool) or not isinstance(keep, int) or keep < 1:
        raise ValueError("keep must be a positive integer")
    protected = set(protected_tags)
    grouped = {}
    ignored = []
    for row in release_rows:
        tag = row.get("tag", "")
        if row.get("draft") or row.get("prerelease"):
            ignored.append({"tag": tag, "reason": "draft or prerelease"})
            continue
        match = API_TAG.fullmatch(tag)
        if not match:
            ignored.append({"tag": tag, "reason": "not a course release tag"})
            continue
        course = match.group("course")
        version = match.group("version")
        try:
            key = releases_index.version_key(version)
        except ValueError:
            ignored.append({"tag": tag, "reason": "invalid version"})
            continue
        grouped.setdefault(course, []).append({
            "tag": tag,
            "course": course,
            "version": version,
            "assets_bytes": int(row.get("assets_bytes") or 0),
            "release_url": row.get("release_url", ""),
            "_key": key,
        })
    kept = []
    pruned = []
    for course in sorted(grouped):
        versions = sorted(grouped[course], key=lambda row: row["_key"])
        newest = versions[-keep:]
        newest_tags = {row["tag"] for row in newest}
        for row in versions:
            clean = {key: value for key, value in row.items() if key != "_key"}
            if row["tag"] in newest_tags:
                clean["reason"] = f"newest {keep} version(s)"
                kept.append(clean)
            elif row["tag"] in protected:
                clean["reason"] = "referenced by releases.index.json"
                kept.append(clean)
            else:
                clean["reason"] = f"older than newest {keep} version(s)"
                pruned.append(clean)
    kept.sort(key=lambda row: (row["course"], releases_index.version_key(row["version"])))
    pruned.sort(key=lambda row: (row["course"], releases_index.version_key(row["version"])))
    prune_bytes = sum(row["assets_bytes"] for row in pruned)
    return {
        "policy": {"keep_per_course": keep, "protected_index_tags": sorted(protected)},
        "keep": kept,
        "prune": pruned,
        "ignored": ignored,
        "prune_bytes": prune_bytes,
        "keep_bytes": sum(row["assets_bytes"] for row in kept),
    }


def apply_plan(retention_plan, runner=subprocess.run):
    """Delete GitHub Release objects for prune candidates; git tags are kept."""
    deleted = []
    failed = []
    for row in retention_plan.get("prune", []):
        tag = row["tag"]
        try:
            result = runner(
                ["gh", "release", "delete", tag, "--yes"],
                capture_output=True, text=True, timeout=120,
            )
            code = result.returncode
        except Exception as error:  # pragma: no cover - defensive subprocess wrapper
            failed.append({"tag": tag, "error": str(error)})
            continue
        if code == 0:
            deleted.append({"tag": tag, "assets_bytes": row.get("assets_bytes", 0)})
        else:
            failed.append({"tag": tag, "error": (getattr(result, "stderr", "") or "").strip() or f"exit {code}"})
    return {
        "deleted": deleted,
        "failed": failed,
        "freed_bytes": sum(row["assets_bytes"] for row in deleted),
    }


def _mb(value):
    return f"{value / (1024 * 1024):.1f} MB"


def render_summary(result, applied=None):
    policy = result["policy"]
    lines = [
        "## Release retention plan",
        "",
        f"- Policy: keep newest **{policy['keep_per_course']}** version(s) per course",
        f"- Protected live index tags: {len(policy['protected_index_tags'])}",
        f"- Keep: {len(result['keep'])} release(s), {_mb(result['keep_bytes'])}",
        f"- Prune candidates: {len(result['prune'])} release(s), {_mb(result['prune_bytes'])}",
        "",
    ]
    if result["prune"]:
        lines += ["| Course | Version | Tag | Size |", "| --- | --- | --- | ---: |"]
        for row in result["prune"][:30]:
            lines.append(f"| {row['course']} | {row['version']} | `{row['tag']}` | {_mb(row['assets_bytes'])} |")
        if len(result["prune"]) > 30:
            lines.append(f"| ... | | {len(result['prune']) - 30} more | |")
        lines.append("")
    else:
        lines += ["No releases need pruning.", ""]
    if applied is not None:
        lines += [
            f"- Applied: deleted {len(applied['deleted'])} release(s), freed {_mb(applied['freed_bytes'])}",
            "",
        ]
        if applied["failed"]:
            lines += ["### Failed deletions", ""]
            for row in applied["failed"]:
                lines.append(f"- `{row['tag']}`: {row['error']}")
            lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--index", type=Path, help="releases index path (default: <root>/releases.index.json)")
    parser.add_argument("--releases-json", type=Path, required=True,
                        help="JSON from `gh api --paginate --slurp repos/OWNER/REPO/releases?per_page=100`")
    parser.add_argument("--keep", type=int, default=2, help="newest versions kept per course (default: 2)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--github-summary", action="store_true")
    parser.add_argument("--apply", action="store_true",
                        help="delete planned-release objects with gh release delete (tags remain)")
    args = parser.parse_args(argv)
    if args.keep < 1:
        parser.error("--keep must be >= 1")
    try:
        payload = json.loads(args.releases_json.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        parser.error(f"cannot read --releases-json: {error}")
    rows = normalize_releases(payload)
    protected = index_tags(args.root, args.index)
    result = plan(rows, keep=args.keep, protected_tags=protected)
    applied = None
    if args.apply:
        if not (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")):
            parser.error("--apply requires GH_TOKEN or GITHUB_TOKEN")
        applied = apply_plan(result)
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
    if applied and applied["failed"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())