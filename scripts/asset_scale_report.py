"""Deterministic capacity model for course growth, mirror budget and release retention.

Uses measured averages from the current `releases.index.json` (overridable with CLI flags) to
answer: how many courses fit the 850 MB Pages mirror budget, when do they drop to Release-only,
what does the 950 MB Pages hard guard see, and how much Release storage does `keep=N` save?
Read-only; no network, no deletion.

Usage:
    python scripts/asset_scale_report.py --root .
    python scripts/asset_scale_report.py --root . --courses 12,24,48,60,96 --keep 2 --json
    python scripts/asset_scale_report.py --root . --avg-release-mb 40 --avg-viewer-mb 15 --github-summary
"""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import asset_budget  # noqa: E402
import mirror_budget  # noqa: E402

MB = 1024 * 1024
DEFAULT_AVG_RELEASE_MB = 40.0
DEFAULT_AVG_VIEWER_MB = 15.0
DEFAULT_DOCS_MB = 12.0
DEFAULT_PAGES_HARD_MB = 950.0
DEFAULT_MIRROR_BUDGET_MB = 850.0


def _parse_courses(text):
    values = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        number = int(part)
        if number < 0:
            raise ValueError("course counts must be non-negative integers")
        if number not in values:
            values.append(number)
    if not values:
        raise ValueError("at least one course count is required")
    return sorted(values)


def measure_repo(root, index_path=None):
    """Measure current average Release/viewer size, docs media and mirror budget policy."""
    root = Path(root).resolve()
    budget = asset_budget.measure(root, index_path=index_path)
    count = budget["release_count"]
    if count:
        avg_release = budget["release_total_bytes"] / count
        avg_viewer = budget["viewer_total_bytes"] / count
    else:
        avg_release = DEFAULT_AVG_RELEASE_MB * MB
        avg_viewer = DEFAULT_AVG_VIEWER_MB * MB
    docs_bytes = budget["docs_media_bytes"]
    if not budget["docs_media_bytes"]:
        docs_bytes = int(DEFAULT_DOCS_MB * MB)
    mirror_policy = mirror_budget.load_policy(root)
    budget_bytes = (mirror_policy["budget_bytes"] if mirror_policy
                    else int(DEFAULT_MIRROR_BUDGET_MB * MB))
    return {
        "root": str(root),
        "measured_courses": count,
        "avg_release_bytes": avg_release,
        "avg_viewer_bytes": avg_viewer,
        "docs_bytes": docs_bytes,
        "mirror_budget_bytes": budget_bytes,
        "pages_hard_bytes": int(DEFAULT_PAGES_HARD_MB * MB),
    }


def project(courses, avg_release_bytes, avg_viewer_bytes, docs_bytes, mirror_budget_bytes,
            pages_hard_bytes, history_versions=3, keep=2):
    """Project one scale point. Release history is capped by retention `keep` per course."""
    for name, value in (("courses", courses), ("history_versions", history_versions), ("keep", keep)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    for name, value in (("avg_release_bytes", avg_release_bytes), ("avg_viewer_bytes", avg_viewer_bytes),
                        ("docs_bytes", docs_bytes), ("mirror_budget_bytes", mirror_budget_bytes),
                        ("pages_hard_bytes", pages_hard_bytes)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"{name} must be a non-negative number")
    fit = (int(mirror_budget_bytes // avg_viewer_bytes)
           if avg_viewer_bytes > 0 else courses)
    mirrored = min(courses, fit)
    excluded = courses - mirrored
    mirror_bytes = mirrored * avg_viewer_bytes
    site_bytes = mirror_bytes + docs_bytes
    retained_versions = min(history_versions, keep)
    release_unbounded = courses * history_versions * avg_release_bytes
    release_retained = courses * retained_versions * avg_release_bytes
    return {
        "courses": courses,
        "avg_release_bytes": avg_release_bytes,
        "avg_viewer_bytes": avg_viewer_bytes,
        "history_versions": history_versions,
        "keep": keep,
        "mirrored_courses": mirrored,
        "release_only_courses": excluded,
        "mirror_bytes": mirror_bytes,
        "site_bytes": site_bytes,
        "pages_hard_bytes": pages_hard_bytes,
        "pages_hard_guard_pass": site_bytes < pages_hard_bytes,
        "mirror_budget_hit": excluded > 0,
        "release_unbounded_bytes": release_unbounded,
        "release_retained_bytes": release_retained,
        "retention_saved_bytes": release_unbounded - release_retained,
    }


def _mb(value):
    return f"{value / MB:.1f} MB"


def render_summary(result):
    head = result["inputs"]
    rows = result["rows"]
    lines = [
        "## Asset scale projection",
        "",
        f"- Measured from: `{head['root']}` ({head['measured_courses']} current course release(s))",
        f"- Averages: Release {_mb(head['avg_release_bytes'])}/course, viewer {_mb(head['avg_viewer_bytes'])}/course, docs {_mb(head['docs_bytes'])}",
        f"- Policy: mirror budget {_mb(head['mirror_budget_bytes'])}, Pages hard guard {_mb(head['pages_hard_bytes'])}, "
        f"history {head['history_versions']} version(s)/course retained to keep={head['keep']}",
        "",
        "| Courses | Mirrored | Release-only | Site | Pages guard | Release (retained) | Saved vs no retention |",
        "| ---: | ---: | ---: | ---: | --- | ---: | ---: |",
    ]
    for row in rows:
        guard = "PASS" if row["pages_hard_guard_pass"] else "FAIL"
        if row["mirror_budget_hit"]:
            guard += " (mirror budget hit)"
        lines.append(
            f"| {row['courses']} | {row['mirrored_courses']} | {row['release_only_courses']} | "
            f"{_mb(row['site_bytes'])} | {guard} | {_mb(row['release_retained_bytes'])} | "
            f"{_mb(row['retention_saved_bytes'])} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--index", type=Path, help="releases index path (default: <root>/releases.index.json)")
    parser.add_argument("--courses", default="12,24,48,60,96,120",
                        help="comma-separated course counts to project")
    parser.add_argument("--history-versions", type=int, default=3,
                        help="versions per course before retention (default: 3)")
    parser.add_argument("--keep", type=int, default=2, help="versions kept per course (default: 2)")
    parser.add_argument("--avg-release-mb", type=float)
    parser.add_argument("--avg-viewer-mb", type=float)
    parser.add_argument("--docs-mb", type=float)
    parser.add_argument("--mirror-budget-mb", type=float)
    parser.add_argument("--pages-hard-mb", type=float)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--github-summary", action="store_true")
    args = parser.parse_args(argv)
    try:
        counts = _parse_courses(args.courses)
    except ValueError as error:
        parser.error(str(error))
    base = measure_repo(args.root, index_path=args.index)
    avg_release = (args.avg_release_mb * MB if args.avg_release_mb is not None
                   else base["avg_release_bytes"])
    avg_viewer = (args.avg_viewer_mb * MB if args.avg_viewer_mb is not None
                  else base["avg_viewer_bytes"])
    docs = args.docs_mb * MB if args.docs_mb is not None else base["docs_bytes"]
    mirror_budget_bytes = (args.mirror_budget_mb * MB if args.mirror_budget_mb is not None
                           else base["mirror_budget_bytes"])
    pages_hard_bytes = (args.pages_hard_mb * MB if args.pages_hard_mb is not None
                        else base["pages_hard_bytes"])
    inputs = {
        "root": base["root"],
        "measured_courses": base["measured_courses"],
        "avg_release_bytes": avg_release,
        "avg_viewer_bytes": avg_viewer,
        "docs_bytes": docs,
        "mirror_budget_bytes": mirror_budget_bytes,
        "pages_hard_bytes": pages_hard_bytes,
        "history_versions": args.history_versions,
        "keep": args.keep,
    }
    rows = []
    for count in counts:
        rows.append(project(
            count, avg_release, avg_viewer, docs, mirror_budget_bytes, pages_hard_bytes,
            history_versions=args.history_versions, keep=args.keep,
        ))
    result = {"inputs": inputs, "rows": rows}
    if args.github_summary:
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if not summary_path:
            parser.error("--github-summary requires GITHUB_STEP_SUMMARY in the environment")
        with open(summary_path, "a", encoding="utf-8") as stream:
            stream.write(render_summary(result) + "\n")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(render_summary(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())