"""Classify changed files into course production, site rebuild and fast-gate work.

The dependency truth stays in code: course production inputs are exactly the
course source JSON plus ``studio.py`` and ``engine/**`` (see
``scripts/build_identity.py``); everything else is site input or fast-gate-only.

Usage:
    python scripts/course_impact.py --base origin/master~1 --head HEAD
    python scripts/course_impact.py --files README.md courses/goblet/goblet.json --json
    python scripts/course_impact.py --base A --head B --github-summary
"""
import argparse
import json
import os
import posixpath
import subprocess
import sys
from pathlib import Path

import course_catalog
from course_gates import is_manifest_path, discover_course_gates, retired_course_gates

ROOT = Path(__file__).resolve().parents[1]

# Files consumed by scripts/site_build.py without triggering Blender production.
SITE_EXACT = {
    "README.md",
    "site.json",
    "artifacts.index.json",
    "releases.index.json",
    "courses/catalog.json",
    "courses/attribution.json",
    "scripts/course_attribution.py",
    "scripts/attribution_display.py",
    "courses/manifest.json",
    "tools/build_procedural_player.py",
    "tools/procedural_player_template.html",
    "scripts/media_frame_cursor.js",
    "scripts/arachne_full_player.js",
    "scripts/arachne_full_player.py",
    "engine/procedural_contract.py",
    "courses/paths.json",
    "courses/projects.json",
    "scripts/course_projects.py",
    "scripts/course_catalog.py",
    "scripts/course_library.py",
    "scripts/mirror_budget.py",
    "scripts/split_viewer.py",
    "scripts/course_artifacts.py",
    "scripts/play_mirror.py",
    "engine/viewer_split.py",
    "engine/viewer_shell.py",
    "engine/geometry_pool.py",
    "engine/render_plan.py",
    "engine/viewer.css",
    "engine/viewer.js",
    "engine/camera.js",
    "engine/assist.js",
    "engine/moves.js",
    "engine/playback.js",
    "engine/presentation.py",
    "engine/theme.py",
    "engine/typeface.py",
    ".github/ACCESSIBILITY.md",
    ".github/CODE_OF_CONDUCT.md",
    ".github/CONTRIBUTING.md",
    ".github/SECURITY.md",
}
SITE_PREFIXES = ("docs/", "engine/themes/", "scripts/site_")


def course_sources(root):
    root = Path(root)
    # The normal production matrix is for DSL/Blender courses only.
    # Procedural records already bind a separately rendered film.
    out = []
    for path in course_catalog.source_paths(root / "courses"):
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if data.get("kind") != "procedural":
            out.append(path.stem)
    return out


def hidden_courses(root):
    rows = course_catalog.read(Path(root) / "courses").get("courses", {})
    return {cid for cid, entry in rows.items()
            if isinstance(entry, dict) and entry.get("hidden")} if isinstance(rows, dict) else set()


def is_shared_production(path):
    return path == "studio.py" or path.startswith("engine/")


def is_course_source(path):
    parts = path.split("/")
    return (len(parts) == 3 and parts[0] == "courses" and parts[1]
            and parts[2] == f"{parts[1]}.json")


def is_site_input(path):
    if path in SITE_EXACT or path.startswith(SITE_PREFIXES):
        return True
    parts = path.split("/")
    if len(parts) >= 3 and parts[0] == "courses" and parts[1]:
        if len(parts) == 3 and parts[-1] == "course-gate.json":
            return False  # declarative test registration is not a site input
        if parts[-1].endswith((".json", ".webp", ".jpg", ".jpeg", ".png")):
            return True
    if path.startswith(".github/") and path.endswith(".md"):
        return True
    return False


def classify(root, changed):
    root = Path(root)
    changed = sorted({posixpath.normpath(p.replace("\\", "/"))
                      for p in changed if p})
    courses = course_sources(root)
    hidden = hidden_courses(root)
    shared_changed = any(is_shared_production(path) for path in changed)
    course_hits = []
    for path in changed:
        if is_course_source(path):
            cid = path.split("/")[1]
            if cid in courses:
                course_hits.append(cid)
    production = sorted(set(courses) if shared_changed else set(course_hits))
    visible = [cid for cid in production if cid not in hidden]
    hidden_production = [cid for cid in production if cid in hidden]
    site_files = [path for path in changed if is_site_input(path)]
    site_changed = bool(site_files)
    gate_files = [path for path in changed if is_manifest_path(path)]
    fast_only = not production and not site_changed and not gate_files
    return {
        "changed": changed,
        "shared_production_changed": shared_changed,
        "production_courses": production,
        "visible_production_courses": visible,
        "hidden_production_courses": hidden_production,
        "site_changed": site_changed,
        "site_files": site_files,
        "fast_only": fast_only,
        "course_gate_files": gate_files,
    }


def changed_between(root, base, head):
    proc = subprocess.run(
        ["git", "-C", str(root), "diff", "--name-only", "-z", "--no-renames", base, head],
        capture_output=True, encoding="utf-8", errors="surrogateescape", timeout=60,
    )
    if proc.returncode != 0:
        raise SystemExit(f"git diff failed: {proc.stderr.strip() or proc.returncode}")
    return [path for path in proc.stdout.split("\0") if path]


def render_summary(report):
    def fmt(items):
        return ", ".join(items) if items else "无"
    lines = [
        "## Course production impact",
        "",
        f"- Changed files: {len(report['changed'])}",
        f"- Shared production input changed (`studio.py` / `engine/**`): "
        f"{'yes' if report['shared_production_changed'] else 'no'}",
        f"- Visible courses to rebuild ({len(report['visible_production_courses'])}): "
        f"{fmt(report['visible_production_courses'])}",
        f"- Hidden courses affected ({len(report['hidden_production_courses'])}): "
        f"{fmt(report['hidden_production_courses'])}",
        f"- Site rebuild needed: {'yes' if report['site_changed'] else 'no'}"
        + (f" ({len(report['site_files'])} file(s))" if report['site_files'] else ""),
        f"- Fast gate only: {'yes' if report['fast_only'] else 'no'}",
        "",
    ]
    if report.get("course_gate_files"):
        lines += ["- Declared Blender gate changes: " + fmt(report["course_gate_files"]),
                  "- Fast CI does not execute Blender gates; run `python run_tests.py --changed BASE` locally before integration.", ""]
    if report.get("retired_course_gates"):
        lines += ["- WARNING: prior course gates removed: " + fmt(report["retired_course_gates"])
                  + ". Review intentional retirement; the current full suite cannot recover them.", ""]
    if report["visible_production_courses"]:
        lines += [
            "Suggested next step: run course production for the visible courses above "
            "(one tag per course; do not rebuild unrelated courses).",
            "",
        ]
    elif report["site_changed"]:
        lines += ["Suggested next step: rebuild/deploy the site only; no Blender build.", ""]
    elif report.get("course_gate_files"):
        lines += ["Suggested next step: targeted Blender gate review; no course production or site rebuild.", ""]
    else:
        lines += ["Suggested next step: fast gate only; no Blender build and no site rebuild.", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--base")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--files", nargs="*", help="explicit changed paths (for tests/diagnostics)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--github-summary", action="store_true",
                        help="append the markdown summary to $GITHUB_STEP_SUMMARY")
    args = parser.parse_args(argv)
    if args.files is not None:
        changed = args.files
    elif args.base:
        changed = changed_between(args.root, args.base, args.head)
    else:
        parser.error("pass --files or --base")
    report = classify(args.root, changed)
    if args.base and report["course_gate_files"]:
        report["retired_course_gates"] = retired_course_gates(
            args.root, args.base, changed, discover_course_gates(args.root))

    if args.github_summary:
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if not summary_path:
            parser.error("--github-summary requires GITHUB_STEP_SUMMARY in the environment")
        with open(summary_path, "a", encoding="utf-8") as stream:
            stream.write(render_summary(report) + "\n")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(render_summary(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
