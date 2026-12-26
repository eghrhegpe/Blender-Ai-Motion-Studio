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
import hashlib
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
import course_catalog  # noqa: E402
import course_effective_inputs  # noqa: E402
import presentation_identity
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


def presentation_candidates(root, impact, index_path=None):
    """Include mode-specific changes without turning them into a global rebuild.

    The classifier deliberately treats most catalog sidecars as website metadata.
    A presentation switch is exceptional: compare its latest published selection
    as well as the current one so a switch *back* to legacy cannot be missed.
    The actual strict receipt check still runs for every candidate.
    """
    changed = set(impact["changed"])
    if not any(p.endswith("/catalog-entry.json") or p.startswith(("scripts/", "tools/"))
               for p in changed):
        return set()
    index_file = Path(index_path) if index_path else root / releases_index.INDEX
    rows = releases_index.load_index(index_file)["releases"] if index_file.is_file() else []
    latest = {}
    for row in rows:
        cid = row["course"]
        if cid not in latest or releases_index.version_key(row["version"]) > releases_index.version_key(latest[cid]["version"]):
            latest[cid] = row
    candidates = set()
    for cid in course_impact.course_sources(root):
        old = latest.get(cid, {}).get("inputs", {}).get("presentation")
        shared = presentation_identity.selection(root, cid) == "shared"
        if not (shared or old):
            continue
        sidecar = f"courses/{cid}/catalog-entry.json"
        if sidecar in changed:
            candidates.add(cid)
            continue
        # The same declaration used to record real build inputs. Do not maintain
        # a second, potentially drifting list of shared-render files.
        paths = set(presentation_identity.declaration(root)[0]) if shared else set()
        if old:
            paths.update(old["dependencies"])
        if paths & changed:
            candidates.add(cid)
    return candidates


def plan(root, changed, index_path=None):
    root = Path(root).resolve()
    impact = course_impact.classify(root, changed)
    extra = presentation_candidates(root, impact, index_path)
    if extra:
        hidden = course_impact.hidden_courses(root)
        production = set(impact["production_courses"]) | extra
        impact.update(production_courses=sorted(production),
                      visible_production_courses=sorted(production - hidden),
                      hidden_production_courses=sorted(production & hidden),
                      presentation_production_courses=sorted(extra), fast_only=False)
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
        reusable = check["reusable"]
        if course in extra:
            # Reverting presentation can match an older historical version,
            # while Pages still serves the newest release. Only that latest
            # registered version may suppress a presentation-triggered build.
            latest = next((row for row in check["candidates"] if row["kind"] == "index"), None)
            reusable = latest["name"] if latest and latest["matches"] else None
        if reusable:
            skipped.append({"course": course, "reason": "matches existing release",
                            "release": reusable})
            continue
        versions = existing_versions(root, course, index_path=index_path)
        version = next_version(versions)
        matrix.append({"course": course, "version": version})
    budget = production_budget(root, matrix, index_path=index_path)
    return {
        "impact": impact,
        "candidates": candidates,
        "matrix": matrix,
        "skipped": skipped,
        "budget": budget,
    }


def production_budget(root, matrix, index_path=None):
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
    return budget


def plan_first_releases(root, courses=FIRST_RELEASE_PILOT):
    """Build each pilot course at most once; a reserved tag blocks automatic retry.

    Unlike incremental production this ignores engine changes and never upgrades an
    existing release. Missing/corrupt indexes or failed tag queries fail closed.
    Checkout must have all tags (fetch-depth: 0 in the production workflow).
    """
    root = Path(root).resolve()
    release_rows = releases_index.load_index(root / releases_index.INDEX)["releases"]
    artifact_rows = course_artifacts.load_public_manifest(root)["artifacts"]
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


def read_release_inventory(path):
    """Parse paginated gh api --slurp output; malformed API responses fail closed."""
    pages = json.loads(Path(path).read_text(encoding="utf-8"))
    if (not isinstance(pages, list) or not pages
            or not all(isinstance(page, list) and len(page) <= 100 for page in pages)
            or any(len(page) != 100 for page in pages[:-1])):
        raise ValueError("invalid GitHub release inventory")
    rows = {}
    for page in pages:
        for row in page:
            if (not isinstance(row, dict) or not isinstance(row.get("tag_name"), str)
                    or type(row.get("draft")) is not bool or not isinstance(row.get("assets"), list)):
                raise ValueError("invalid GitHub release inventory row")
            for asset in row["assets"]:
                if (not isinstance(asset, dict) or not isinstance(asset.get("name"), str)
                        or not isinstance(asset.get("state"), str) or type(asset.get("size")) is not int
                        or asset["size"] < 0 or (asset.get("digest") is not None
                        and not isinstance(asset["digest"], str))):
                    raise ValueError("invalid GitHub release inventory asset")
            name = row["tag_name"]
            if name in rows:
                raise ValueError("duplicate GitHub release tag")
            rows[name] = row
    return rows


def complete_release(row, inventory=None):
    if row.get("receipt") is not True:
        return False
    required = {"index.html", "lesson.mp4", "cover.jpg", "model.blend", "build-inputs.json",
                f'{row["course"]}-{row["version"]}-offline.zip'}
    if row.get("inputs", {}).get("presentation"):
        required.update(("cover-source.png", "shared-render-proof.json", "silent.mp4"))
    assets = row.get("assets") or {}
    # The registry is the immutable inventory. Required role checks catch an
    # incomplete pack; verify every additional registered asset too. Unregistered
    # remote files do not affect completeness of this published version.
    if set(assets) != set(row.get("files") or {}):
        return False
    if any(name not in assets or assets[name].get("size", 0) <= 0 for name in required):
        return False
    if inventory is None:  # offline diagnostic, never advertised as remote verification
        return True
    live = inventory.get(row["tag"])
    if live is None or live["draft"]:
        return False
    for name in assets:
        matches = [item for item in live["assets"] if item.get("name") == name]
        if len(matches) != 1:
            return False
        item, bound = matches[0], assets[name]
        if (item.get("state") != "uploaded" or item.get("size") != bound["size"]
                or item.get("digest") != "sha256:" + bound["sha256"]):
            return False
    return True


def plan_daily(root, inventory=None):
    """Every formal visible Blender course; all stale/missing candidates, no batch quota.

    Existing versions and reserved/failed tags allocate the next major version,
    rather than permanently excluding the course. Actual rendering stays bounded
    by workflow max-parallel. No mutation happens in this planner.
    """
    root = Path(root).resolve()
    if not (root / releases_index.INDEX).is_file():
        raise ValueError("daily planning requires the release index")
    rows = releases_index.load_index(root / releases_index.INDEX)["releases"]
    artifacts = course_artifacts.load_public_manifest(root)["artifacts"]
    if rows and inventory is not None and not inventory:
        raise ValueError("empty remote inventory conflicts with registered releases; verify API before production")
    catalog = course_catalog.read(root / "courses").get("courses", {})
    if not isinstance(catalog, dict) or not catalog:
        raise ValueError("daily planning requires a valid course catalog")
    candidates = [cid for cid in course_impact.course_sources(root)
                  if cid in catalog and catalog[cid].get("status", "formal") == "formal"
                  and not catalog[cid].get("hidden") and not catalog[cid].get("superseded_by")]
    tags = subprocess.run(["git", "-C", str(root), "tag", "--list", "course-*-V*"],
                          check=True, capture_output=True, text=True, timeout=30).stdout.splitlines()
    tags = set(tags) | set(inventory or {})
    engine = release_check.engine_hashes(root / "engine")
    pipeline_raw=(root/"studio.py").read_bytes()
    pipeline = hashlib.sha256(pipeline_raw).hexdigest()
    historical_pipeline_cache={}
    matrix, skipped, decisions = [], [], []
    for cid in candidates:
        published = sorted((r for r in rows if r["course"] == cid),
                           key=lambda r: releases_index.version_key(r["version"]), reverse=True)
        current = {"course_sha256": release_check.digest(root / "courses" / cid / f"{cid}.json"),
                   "engine": engine, "pipeline_sha256": pipeline}
        selected_presentation = presentation_identity.selected_inputs(root, cid)
        if selected_presentation is not None:
            current["presentation"] = selected_presentation
        latest = published[0] if published else None
        selected, mode = course_effective_inputs.dependencies(root, cid, engine)
        # An absent historical file might have been a live dependency; removal
        # cannot be proven harmless from a graph built solely from the new tree.
        if latest:
            selected = sorted(set(selected) | (set(latest["inputs"]["engine"]) - set(engine)))
        projected=current
        if latest and latest["inputs"].get("pipeline_sha256")!=pipeline:
            if course_effective_inputs.historical_pipeline_equivalent(root,pipeline_raw,latest["tag"],
                    latest["inputs"].get("pipeline_sha256"),historical_pipeline_cache):
                # Only the reuse comparison ignores the verified nonproduction
                # change; formal build/pack continues hashing full studio.py.
                projected={**current,"pipeline_sha256":latest["inputs"]["pipeline_sha256"]}
                mode+="; verified nonproduction CLI equivalence"
        fingerprint = course_effective_inputs.fingerprint(projected, selected)
        registered_versions = {r["version"] for r in published}
        registered_versions.update(r["version"] for r in artifacts if r["course"] == cid)
        prefix = f"course-{cid}-"
        versions = registered_versions | {tag[len(prefix):] for tag in tags
                                            if tag.startswith(prefix) and releases_index.VERSION.fullmatch(tag[len(prefix):])}
        matching = latest is not None and course_effective_inputs.fingerprint(latest["inputs"], selected) == fingerprint
        if latest and matching and complete_release(latest, inventory):
            skipped.append({"course": cid, "reason": "complete and effective inputs match", "release": latest["tag"]})
            decisions.append({"course": cid, "action": "reuse", "version": latest["version"],
                              "fingerprint": fingerprint, "dependencies": len(selected), "mode": mode})
            continue
        reason = ("missing first publication" if not latest and not versions
                  else "missing/incomplete publication or reserved failed version"
                  if not latest or not complete_release(latest, inventory)
                  else "effective construction inputs changed")
        version = next_version(versions)
        matrix.append({"course": cid, "version": version})
        decisions.append({"course": cid, "action": "produce", "version": version, "reason": reason,
                          "fingerprint": fingerprint, "dependencies": len(selected), "mode": mode})
    # New first releases move first, but no existing stale course is dropped.
    matrix.sort(key=lambda item: (item["version"] != "V1", item["course"]))
    if len(matrix) > 256:
        raise ValueError("GitHub Actions matrix platform limit exceeded; split batches, never drop candidates")
    return {"impact": course_impact.classify(root, [f"courses/{cid}/{cid}.json" for cid in candidates]),
            "candidates": candidates, "matrix": matrix, "skipped": skipped, "daily_production": True,
            "decisions": decisions, "remote_inventory_checked": inventory is not None,
            "budget": production_budget(root, matrix)}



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
    if result.get("daily_production"):
        lines += ["### Daily content production",
                  f"- Formal Blender courses scanned: {len(result['candidates'])}",
                  f"- Need production: {len(result['matrix'])}",
                  f"- Complete current matches: {len(result['skipped'])}",
                  f"- Remote release inventory checked: {result['remote_inventory_checked']}",
                  "", "| Course | Version | Decision | Effective dependencies |",
                  "| --- | --- | --- | ---: |"]
        for row in result["decisions"]:
            lines.append(f"| {row['course']} | {row['version']} | {row.get('reason', 'reuse complete current release')} | {row['dependencies']} |")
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
    parser.add_argument("--daily-production", action="store_true",
                        help="scan all formal courses, plan missing/stale/incomplete versions")
    parser.add_argument("--release-inventory", type=Path,
                        help="paginated GitHub release inventory from gh api --slurp (daily mode)")
    parser.add_argument("--index", type=Path, help="releases index path (default: <root>/releases.index.json)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--github-summary", action="store_true",
                        help="append the markdown plan to $GITHUB_STEP_SUMMARY")
    parser.add_argument("--github-output", action="store_true",
                        help="write matrix/count outputs to $GITHUB_OUTPUT")
    args = parser.parse_args(argv)
    if args.daily_production:
        if args.first_release_pilot or args.files is not None or args.base or args.index:
            parser.error("--daily-production is independent of changed files/custom indexes")
        result = plan_daily(args.root, read_release_inventory(args.release_inventory) if args.release_inventory else None)
    elif args.first_release_pilot:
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
            stream.write(f"scanned={len(result['candidates'])}\n")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(render_summary(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())