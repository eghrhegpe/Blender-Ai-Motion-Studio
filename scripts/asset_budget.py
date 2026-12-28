"""Read-only asset budget and growth report for GitHub Releases and GitHub Pages.

Computes how large the course mirror and release archive currently are, lists the
heaviest courses, and estimates whether Planned production would push Pages past
its soft capacity budget.  It does not delete, prune or upload anything.

Usage:
    python scripts/asset_budget.py --root .
    python scripts/asset_budget.py --root . --release-assets release-assets --site _site --github-summary
    python scripts/asset_budget.py --json --strict
"""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import releases_index  # noqa: E402
import course_artifacts  # noqa: E402
import play_mirror  # noqa: E402
import mirror_budget  # noqa: E402

MB = 1024 * 1024
DEFAULT_WARN_PAGES_MB = 600.0
DEFAULT_MAX_PAGES_MB = 850.0


def _bytes(path):
    try:
        return Path(path).stat().st_size
    except OSError:
        return 0


def _dir_bytes(path):
    path = Path(path)
    if not path.is_dir():
        return 0
    total = 0
    for item in path.rglob("*"):
        if item.is_file() and not item.is_symlink():
            total += item.stat().st_size
    return total


def _load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return None


def measure(root, index_path=None, artifacts_path=None, assets_dir=None, site_dir=None,
            warn_pages_mb=DEFAULT_WARN_PAGES_MB, max_pages_mb=DEFAULT_MAX_PAGES_MB):
    """Return a JSON-serializable budget snapshot (all byte fields are exact ints)."""
    root = Path(root).resolve()
    index_file = Path(index_path) if index_path else root / releases_index.INDEX
    artifacts_file = Path(artifacts_path) if artifacts_path else root / "artifacts.index.json"
    index = releases_index.load_index(index_file) if index_file.is_file() else releases_index.empty_index()
    rows = []
    release_total = 0
    viewer_total = 0
    for item in index["releases"]:
        assets = item.get("assets") if isinstance(item.get("assets"), dict) else {}
        viewer = item.get("viewer") if isinstance(item.get("viewer"), dict) else {}
        release_bytes = sum(int(meta.get("size", 0) or 0) for meta in assets.values()
                            if isinstance(meta, dict))
        viewer_bytes = sum(int(assets.get(name, {}).get("size", 0) or 0)
                           for name in viewer.values() if isinstance(name, str) and name)
        if not assets:
            # Schema-1 entries have no size metadata; still count them with zero bytes and mark it.
            release_bytes = viewer_bytes = 0
        release_total += release_bytes
        viewer_total += viewer_bytes
        rows.append({
            "course": item["course"],
            "version": item["version"],
            "release_bytes": release_bytes,
            "viewer_bytes": viewer_bytes,
            "html_bytes": int(assets.get(viewer.get("html"), {}).get("size", 0) or 0)
            if viewer.get("html") else 0,
            "video_bytes": int(assets.get(viewer.get("video"), {}).get("size", 0) or 0)
            if viewer.get("video") else 0,
            "poster_bytes": int(assets.get(viewer.get("poster"), {}).get("size", 0) or 0)
            if viewer.get("poster") else 0,
        })
    rows.sort(key=lambda row: (-row["viewer_bytes"], row["course"]))
    docs_media_bytes = _dir_bytes(root / "docs" / "media")
    assets_dir = Path(assets_dir) if assets_dir else root / "release-assets"
    site_dir = Path(site_dir) if site_dir else root / "_site"
    actual_site_bytes = _dir_bytes(site_dir) if site_dir.is_dir() else None
    artifacts = ({"artifacts": index["artifacts"]} if artifacts_path is None and "artifacts" in index
                 else _load_json(artifacts_file) if artifacts_file.is_file() else None)
    artifacts_total = 0
    artifact_mirror_total = 0
    if isinstance(artifacts, dict) and isinstance(artifacts.get("artifacts"), list):
        for entry in artifacts["artifacts"]:
            files = entry.get("assets") if isinstance(entry, dict) and isinstance(entry.get("assets"), dict) else {}
            viewer = entry.get("viewer") if isinstance(entry, dict) else None
            mirrored = course_artifacts.mirrored_names(entry) if isinstance(viewer, dict) else set(files)
            for name, meta in files.items():
                if isinstance(meta, dict):
                    size = int(meta.get("size", 0) or 0)
                    artifacts_total += size
                    if name in mirrored:
                        artifact_mirror_total += size
    # All registered gallery films are mirrored; only the final site-wide limit
    # is authoritative. Historical standard-course versions are Release-only.
    current_viewers = play_mirror.viewer_entries(index)
    selected, _ = mirror_budget.select_for_root(current_viewers, root)
    current_viewer_bytes = sum(mirror_budget.viewer_bytes(current_viewers[cid]) for cid in selected)
    gallery_video_bytes = sum(row["video"]["bytes"] for row in index.get("arachne_full", []))
    gallery_cover_bytes = sum(row.get("cover", {}).get("bytes", 0) for row in index.get("arachne_full", []))
    pages_estimate = (actual_site_bytes if actual_site_bytes is not None
                      else current_viewer_bytes + docs_media_bytes + artifact_mirror_total + gallery_video_bytes + gallery_cover_bytes)
    warn_bytes = int(warn_pages_mb * MB)
    max_bytes = int(max_pages_mb * MB)
    return {
        "root": str(root),
        "release_count": len(rows),
        "release_total_bytes": release_total,
        "viewer_total_bytes": viewer_total,
        "current_viewer_bytes": current_viewer_bytes,
        "artifacts_total_bytes": artifacts_total,
        "artifact_mirror_bytes": artifact_mirror_total,
        "gallery_video_estimate_bytes": gallery_video_bytes,
        "gallery_cover_estimate_bytes": gallery_cover_bytes,
        "docs_media_bytes": docs_media_bytes,
        "release_assets_dir_bytes": _dir_bytes(assets_dir) if assets_dir.is_dir() else None,
        "site_dir_bytes": actual_site_bytes,
        "pages_estimate_bytes": pages_estimate,
        "warn_pages_bytes": warn_bytes,
        "max_pages_bytes": max_bytes,
        "pages_over_warn": pages_estimate >= warn_bytes,
        "pages_over_limit": pages_estimate >= max_bytes,
        "courses": rows,
    }


def _mb(value):
    return f"{value / MB:.1f} MB"


def render_summary(report):
    lines = [
        "## Asset budget",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| GitHub Release assets (index) | {_mb(report['release_total_bytes'])} ({report['release_count']} 门) |",
        f"| Viewer assets (all historical versions) | {_mb(report['viewer_total_bytes'])} |",
        f"| Pages current standard mirrors | {_mb(report['current_viewer_bytes'])} |",
        f"| Pages current full gallery films | {_mb(report['gallery_video_estimate_bytes'])} |",
        f"| Docs media in repo | {_mb(report['docs_media_bytes'])} |",
        f"| Site size | {_mb(report['pages_estimate_bytes'])} ({'actual _site' if report['site_dir_bytes'] is not None else 'estimate'}) |",
        f"| Pages budget | warn {_mb(report['warn_pages_bytes'])} / limit {_mb(report['max_pages_bytes'])} |",
    ]
    if report["release_assets_dir_bytes"] is not None:
        lines.append(f"| Local release-assets cache | {_mb(report['release_assets_dir_bytes'])} |")
    lines.append("")
    if report["pages_over_limit"]:
        lines.append(f"> **资产超限警告**：站点约 {_mb(report['pages_estimate_bytes'])}，超过 "
                     f"{_mb(report['max_pages_bytes'])} 预算；新增课程应只进 Release 而不再加入 Pages 镜像。")
        lines.append("")
    elif report["pages_over_warn"]:
        lines.append(f"> **资产预警**：站点约 {_mb(report['pages_estimate_bytes'])}，已超过 "
                     f"{_mb(report['warn_pages_bytes'])} 预警线。")
        lines.append("")
    if report["courses"]:
        lines.append("### Largest mirrored courses")
        lines.append("")
        lines.append("| Course | Version | Viewer | Release |")
        lines.append("| --- | --- | ---: | ---: |")
        for row in report["courses"][:5]:
            lines.append(f"| {row['course']} | {row['version']} | {_mb(row['viewer_bytes'])} | {_mb(row['release_bytes'])} |")
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--index", type=Path)
    parser.add_argument("--artifacts-index", type=Path)
    parser.add_argument("--release-assets", type=Path)
    parser.add_argument("--site", type=Path)
    parser.add_argument("--warn-pages-mb", type=float, default=DEFAULT_WARN_PAGES_MB)
    parser.add_argument("--max-pages-mb", type=float, default=DEFAULT_MAX_PAGES_MB)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--github-summary", action="store_true")
    parser.add_argument("--strict", action="store_true",
                        help="exit 1 when the Pages budget limit is exceeded")
    args = parser.parse_args(argv)
    report = measure(
        args.root, index_path=args.index, artifacts_path=args.artifacts_index,
        assets_dir=args.release_assets, site_dir=args.site,
        warn_pages_mb=args.warn_pages_mb, max_pages_mb=args.max_pages_mb,
    )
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
    if args.strict and report["pages_over_limit"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())