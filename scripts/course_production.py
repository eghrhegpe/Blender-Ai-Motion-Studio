"""Incremental course-production planner for post-merge automation.

Given a base commit and the current checkout, classify changed paths with
``course_impact.py``, then verify every affected visible course against its
existing online release inputs with ``release_check.collect``.  Courses whose
current inputs still match a release in ``releases.index.json`` are skipped;
only truly stale/missing courses get a new version and a matrix entry for the
``Course production`` workflow.

The planner is read-only.  It never builds, tags, uploads or deletes anything;
``--github-output`` only emits the GitHub Actions matrix for the caller.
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
import asset_budget  # noqa: E402
import course_artifacts  # noqa: E402
import course_impact  # noqa: E402
import release_check  # noqa: E402
import releases_index  # noqa: E402

# Pilot only: expand explicitly after validating the two full releases.
FIRST_RELEASE_PILOT = ("study-chair", "study-scene")

VERSION_RE = re.compile(r"^V(?P<major>\d+)(?:\.\d+)*$")


def existing_versions(root, course, index_path=None):
    """Collect release versions for a course from releases.index.json and local git tags."""
    versions = set()
    index_file = Path(index_path) if index_path else Path(root) / releases_index.INDEX
    if index_file.is_file():
        try:
            data = releases_index.load_index(index_file)
        except ValueError:
            data = releases_index.empty_index()
        for item in data["releases"]:
            if item["course"] == course:
                versions.add(item["version"])
    proc = subprocess.run(
        ["git", "-C", str(root), "tag", "-l", f"course-{course}-V*"],
        capture_output=True, text=True, timeout=30,
    )
    if proc.returncode == 0:
        prefix = f"course-{course}-"
        for tag in proc.stdout.splitlines():
            tag = tag.strip()
            if not tag.startswith(prefix):
                continue
            version = tag[len(prefix):]
            if releases_index.VERSION.fullmatch(version):
                versions.add(version)
    return sorted(versions, key=releases_index.version_key)


def next_version(versions):
    """Return the next major release version, e.g. [] -> V1, V1/V3 -> V4, V2.1 -> V3."""
    majors = []
    for version in versions:
        match = VERSION_RE.fullmatch(version)
        if match:
            majors.append(int(match.group("major")))
    return f"V{max(majors, default=0) + 1}"


def plan(root, changed, index_path=None):
    root = Path(root).resolve()
    impact = course_impact.classify(root, changed)
    candidates = list(impact["visible_production_courses"])
    matrix = []
    skipped = []
    for course in candidates:
        # Fresh CI runners have no local build/releases; compare only against the committed index.
        check = release_check.collect(
            root, course,
            releases_dir=root / ".course-production-no-local-releases",
            index_path=index_path,
        )
        if check["reusable"]:
            skipped.append({"course": course, "reason": "matches existing release",
                            "release": check["reusable"]})
            continue
        versions = existing_versions(root, course, index_path=index_path)
        version = next_version(versions)
        matrix.append({"course": course, "version": version})
    budget = asset_budget.measure(root, index_path=index_path)
    by_course = {row["course"]: row for row in budget["courses"]}
    release_count = max(budget["release_count"], 1)
    avg_viewer = budget["viewer_total_bytes"] / release_count
    avg_release = budget["release_total_bytes"] / release_count
    planned_courses = [item["course"] for item in matrix]
    # A new version replaces the course's entry in releases.index.json (mirror stays one per course),
    # while GitHub Releases keep old versions, so Release storage grows by a full course package.
    planned_release_growth = sum(
        by_course[cid]["release_bytes"] if cid in by_course else avg_release
        for cid in planned_courses
    )
    planned_pages_growth = sum(0 if cid in by_course else avg_viewer for cid in planned_courses)
    pages_after = budget["pages_estimate_bytes"] + planned_pages_growth
    budget["plan"] = {
        "planned_courses": len(planned_courses),
        "planned_release_growth_bytes": round(planned_release_growth),
        "planned_pages_growth_bytes": round(planned_pages_growth),
        "estimated_pages_after_bytes": round(pages_after),
        "pages_over_warn_after": pages_after >= budget["warn_pages_bytes"],
        "pages_over_limit_after": pages_after >= budget["max_pages_bytes"],
    }
    return {
        "impact": impact,
        "candidates": candidates,
        "matrix": matrix,
        "skipped": skipped,
        "budget": budget,
    }


def plan_first_releases(root, courses=FIRST_RELEASE_PILOT):
    """Build each pilot course at most once; a reserved tag blocks automatic retry.

    Unlike incremental production this ignores engine changes and never upgrades an
    existing release. Missing/corrupt indexes or failed tag queries fail closed.
    Checkout must have all tags (fetch-depth: 0 in the production workflow).
    """
    root = Path(root).resolve()
    release_rows = releases_index.load_index(root / releases_index.INDEX)["releases"]
    artifact_rows = course_artifacts.load_manifest(root / course_artifacts.INDEX)["artifacts"]
    registered = {row["course"] for row in release_rows + artifact_rows}
    visible = set(course_impact.course_sources(root)) - course_impact.hidden_courses(root)
    tags = subprocess.run(
        ["git", "-C", str(root), "tag", "--list", "course-*-V*"],
        check=True, capture_output=True, text=True, timeout=30,
    ).stdout.splitlines()
    eligible, excluded = [], []
    for cid in dict.fromkeys(courses):
        if cid not in visible:
            excluded.append({"course": cid, "reason": "not a visible Blender course"})
        elif cid in registered:
            excluded.append({"course": cid, "reason": "already registered"})
        elif any(tag.startswith(f"course-{cid}-V") for tag in tags):
            excluded.append({"course": cid, "reason": "existing release tag; review/retry the same version manually"})
        else:
            eligible.append(cid)
    result = plan(root, [f"courses/{cid}/{cid}.json" for cid in eligible])
    if any(item["version"] != "V1" for item in result["matrix"]):
        raise ValueError("first-release pilot must never allocate a version other than V1")
    if result["budget"]["plan"]["pages_over_limit_after"]:
        raise ValueError("first-release pilot would exceed the estimated Pages budget")
    result["first_release_pilot"] = True
    result["excluded"] = excluded
    return result


def render_summary(result):
    impact = result["impact"]
    lines = [
        "## Course production plan",
        "",
        f"- Changed files: {len(impact['changed'])}",
        f"- Shared production input changed: {'yes' if impact['shared_production_changed'] else 'no'}",
        f"- Visible courses affected: {', '.join(result['candidates']) or '无'}",
        f"- Site rebuild needed: {'yes' if impact['site_changed'] else 'no'}",
    ]
    budget = result.get("budget")
    if budget:
        plan_budget = budget["plan"]
        lines += [
            f"- Asset budget: Pages mirror ~{budget['viewer_total_bytes'] / (1024 * 1024):.1f} MB now, "
            f"~{plan_budget['estimated_pages_after_bytes'] / (1024 * 1024):.1f} MB after plan "
            f"(warn {budget['warn_pages_bytes'] / (1024 * 1024):.0f} MB / limit {budget['max_pages_bytes'] / (1024 * 1024):.0f} MB); "
            f"Release archive {budget['release_total_bytes'] / (1024 * 1024):.1f} MB, "
            f"planned growth ~{plan_budget['planned_release_growth_bytes'] / (1024 * 1024):.1f} MB",
        ]
        if plan_budget["pages_over_limit_after"]:
            lines.append("- **资产超限警告**：本计划可能使 Pages 超过容量预算，建议只发布到 GitHub Release，不加入 Pages 镜像。")
        elif plan_budget["pages_over_warn_after"]:
            lines.append("- **资产预警**：本计划将使 Pages 接近/超过预警线，发布前请确认是否只保留精选镜像。")
    else:
        lines.append("")
    if result["matrix"]:
        lines.append("### Courses to produce")
        lines.append("")
        lines.append("| Course | Next version |")
        lines.append("| --- | --- |")
        for item in result["matrix"]:
            lines.append(f"| {item['course']} | {item['version']} |")
        lines.append("")
    else:
        lines.append("No course needs a new Blender build.")
        lines.append("")
    if result["skipped"]:
        lines.append("### Reused existing releases")
        lines.append("")
        for item in result["skipped"]:
            lines.append(f"- {item['course']}: {item['release']}")
        lines.append("")
    if result.get("first_release_pilot"):
        lines.append("### First-release pilot (no automatic retries or upgrades)")
        for item in result["excluded"]:
            lines.append(f"- {item['course']}: {item['reason']}")
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--base")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--files", nargs="*", help="explicit changed paths (for tests/diagnostics)")
    parser.add_argument("--first-release-pilot", action="store_true",
                        help="plan only never-published, unreserved study-chair/study-scene V1")
    parser.add_argument("--index", type=Path, help="releases index path (default: <root>/releases.index.json)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--github-summary", action="store_true",
                        help="append the markdown plan to $GITHUB_STEP_SUMMARY")
    parser.add_argument("--github-output", action="store_true",
                        help="write matrix/count outputs to $GITHUB_OUTPUT")
    args = parser.parse_args(argv)
    if args.first_release_pilot:
        if args.files is not None or args.base or args.index:
            parser.error("--first-release-pilot is independent of changed files/custom indexes")
        result = plan_first_releases(args.root)
    else:
        if args.files is not None:
            changed = args.files
        elif args.base:
            changed = course_impact.changed_between(args.root, args.base, args.head)
        else:
            parser.error("pass --files or --base")
        result = plan(args.root, changed, index_path=args.index)
    if args.github_summary:
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if not summary_path:
            parser.error("--github-summary requires GITHUB_STEP_SUMMARY in the environment")
        with open(summary_path, "a", encoding="utf-8") as stream:
            stream.write(render_summary(result) + "\n")
    if args.github_output:
        output_path = os.environ.get("GITHUB_OUTPUT")
        if not output_path:
            parser.error("--github-output requires GITHUB_OUTPUT in the environment")
        with open(output_path, "a", encoding="utf-8") as stream:
            stream.write("matrix=" + json.dumps({"include": result["matrix"]}, separators=(",", ":")) + "\n")
            stream.write(f"count={len(result['matrix'])}\n")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(render_summary(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())