"""Verify (and optionally fetch) the viewer assets that `site_build.py` mirrors into GitHub Pages.

Release assets stay authoritative: this module never invents content. For every course in
`releases.index.json` that declares a `viewer` pointer, it checks the three files (HTML, video,
poster) in a local asset directory against the manifest's SHA-256 + size, and reports one of:

    ready          html + video (+ poster if declared) present and verified -> full online lesson
    video_missing  html (+ poster) verified but video missing/mismatched    -> explicit degraded page
    unavailable    no viewer pointer, or html missing/mismatched, or assets dir unset -> degraded page

Degradation is rendered by `site_build.py`: a page that names the missing piece and links the
Release downloads / retry instructions instead of pretending the lesson is complete.

Commands (stdlib only):

    python scripts/play_mirror.py --index releases.index.json --assets-dir release-assets
    python scripts/play_mirror.py --index releases.index.json --assets-dir release-assets --fetch
    python scripts/play_mirror.py --index releases.index.json --assets-dir release-assets --json
"""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import mirror_budget  # noqa: E402
import releases_index  # noqa: E402

ROLE_LABELS = {"html": "跟练页 HTML", "video": "演示视频 lesson.mp4", "poster": "封面 cover.jpg"}
ROLE_FILES = {"html": "index.html", "video": "lesson.mp4", "poster": "cover.jpg"}


def _latest(entries):
    return sorted(entries, key=lambda item: releases_index.version_key(item["version"]))[-1]


def viewer_entries(index_data):
    """course id -> newest release entry that declares a viewer pointer."""
    grouped = {}
    for entry in index_data.get("releases", []):
        if isinstance(entry.get("viewer"), dict):
            grouped.setdefault(entry["course"], []).append(entry)
    return {course: _latest(rows) for course, rows in grouped.items()}


def _latest_any(index_data):
    grouped = {}
    for entry in index_data.get("releases", []):
        grouped.setdefault(entry["course"], []).append(entry)
    return {course: _latest(rows) for course, rows in grouped.items()}


def verify_file(path, meta):
    """Return 'ok', 'missing' or 'mismatch' for one asset against its manifest sha256+size."""
    path = Path(path)
    if not path.is_file():
        return "missing"
    expected_size = meta.get("size")
    if isinstance(expected_size, int) and path.stat().st_size != expected_size:
        return "mismatch"
    if releases_index.hash_file(path) != meta.get("sha256"):
        return "mismatch"
    return "ok"


def mirror_entries(index_data):
    """course id -> entry that drives the mirror (viewer entries win over legacy ones)."""
    if not index_data:
        return {}
    viewed = viewer_entries(index_data)
    latest_any = _latest_any(index_data)
    combined = {course: latest_any[course] for course in latest_any}
    combined.update(viewed)
    return combined


def inspect_entries(entries, assets_dir):
    """Per-course mirror state for normalized entries (Release or Pages artifact entries)."""
    report = {}
    for course in sorted(entries):
        entry = entries[course]
        if not isinstance(entry.get("viewer"), dict):
            report[course] = {
                "course": course, "version": entry["version"], "tag": entry["tag"],
                "release_url": entry.get("release_url", ""), "entry": entry, "state": "unavailable",
                "reason": "发布清单未声明 viewer 资产（旧版清单或成片未包含封面）",
                "roles": {},
            }
            continue
        assets = entry.get("assets") or {}
        viewer = entry["viewer"]
        files = entry.get("files") or {}
        roles = {}
        base = Path(assets_dir) / entry["tag"] if assets_dir else None
        for role in ("html", "video", "poster", "geometry", "intro"):
            name = viewer.get(role)
            if not name:
                continue
            path = base / name if base is not None else None
            status = verify_file(path, assets.get(name, {})) if path is not None else "missing"
            roles[role] = {
                "name": name,
                "status": status,
                "sha256": assets.get(name, {}).get("sha256", ""),
                "size": assets.get(name, {}).get("size", 0),
                "path": str(path) if path is not None and status == "ok" else "",
                "url": files.get(name, ""),
            }
        html_ok = roles.get("html", {}).get("status") == "ok"
        video_ok = roles.get("video", {}).get("status") == "ok"
        poster_ok = roles.get("poster", {}).get("status") == "ok" if "poster" in roles else True
        if html_ok and video_ok and poster_ok:
            state, reason = "ready", ""
        elif html_ok and poster_ok and not video_ok:
            state = "video_missing"
            state_of_video = roles.get("video", {}).get("status", "missing")
            reason = ("演示视频缺失" if state_of_video == "missing"
                      else "演示视频校验失败（SHA-256/大小不匹配）")
        else:
            state = "unavailable"
            if assets_dir is None:
                reason = "未提供跟练资产目录（尚未执行镜像）"
            elif not html_ok:
                state_of_html = roles.get("html", {}).get("status", "missing")
                reason = ("跟练页 HTML 缺失" if state_of_html == "missing" else "跟练页 HTML 校验失败")
            else:
                reason = "封面缺失或校验失败"
        report[course] = {
            "course": course, "version": entry["version"], "tag": entry["tag"],
            "release_url": entry.get("release_url", ""), "entry": entry, "state": state,
            "reason": reason, "roles": roles,
        }
    return report


def inspect(index_data, assets_dir):
    """Per-course mirror state. Pure read-only; returns {course: info} sorted by course id."""
    return inspect_entries(mirror_entries(index_data), assets_dir)


def download_asset(url, target, timeout=60):
    """Stream one asset to `target` atomically; raises OSError/HTTPError on failure."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    request = Request(url, headers={"User-Agent": "motion-studio-play-mirror"})
    fd, tmp = tempfile.mkstemp(prefix=target.name + ".", suffix=".part", dir=target.parent)
    try:
        with urlopen(request, timeout=timeout) as response:
            with open(fd, "wb") as handle:
                shutil.copyfileobj(response, handle, length=1 << 20)
        Path(tmp).replace(target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return target


def fetch(index_data, assets_dir, course=None, log=None, allowed_courses=None):
    """Download missing/mismatched viewer assets from Release URLs into `assets_dir`; re-inspect.

    ``allowed_courses`` optionally limits downloads to the selected Pages mirror budget set;
    courses outside it are skipped with a clear log line (an explicit ``course`` still overrides).
    """
    say = log or (lambda _msg: None)
    assets_dir = Path(assets_dir)
    viewed = viewer_entries(index_data)
    allowed = set(allowed_courses) if allowed_courses is not None else None
    for cid in sorted(viewed):
        if course and cid != course:
            continue
        entry = viewed[cid]
        if allowed is not None and not course and cid not in allowed:
            say(f"{entry['tag']}: skipped (outside Pages mirror budget)")
            continue
        assets = entry.get("assets") or {}
        folder = assets_dir / entry["tag"]
        for role in ("html", "video", "poster", "geometry", "intro"):
            name = entry["viewer"].get(role)
            if not name:
                continue
            status = verify_file(folder / name, assets.get(name, {}))
            if status == "ok":
                say(f"{entry['tag']}/{name}: cached")
                continue
            url = entry["files"].get(name)
            if not url:
                continue
            try:
                download_asset(url, folder / name)
            except (HTTPError, URLError, OSError) as error:
                say(f"{entry['tag']}/{name}: download failed ({error})")
                (folder / name).unlink(missing_ok=True)
                continue
            after = verify_file(folder / name, assets.get(name, {}))
            if after == "ok":
                say(f"{entry['tag']}/{name}: downloaded + verified")
            else:
                say(f"{entry['tag']}/{name}: downloaded but {after}; removed")
                (folder / name).unlink(missing_ok=True)
    return inspect(index_data, assets_dir)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verify/fetch viewer assets for the Pages mirror")
    parser.add_argument("--index", type=Path, default=SCRIPT_DIR.parent / releases_index.INDEX)
    parser.add_argument("--assets-dir", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true", help="download missing/mismatched assets first")
    parser.add_argument("--course", help="limit --fetch to one course id (explicit override ignores budget)")
    parser.add_argument("--root", type=Path, help="repo root holding site.json (default: index parent)")
    parser.add_argument("--json", action="store_true", help="print machine-readable report")
    parser.add_argument("--strict", action="store_true", help="exit 1 if any viewer is not ready")
    args = parser.parse_args(argv)
    index = releases_index.load_index(args.index)
    if args.fetch:
        viewed = viewer_entries(index)
        try:
            selected, excluded = mirror_budget.select_for_root(viewed, args.root or args.index.resolve().parent)
        except ValueError as error:
            parser.error(str(error))
        for cid in sorted(excluded):
            print(f"{cid}: outside Pages mirror budget", file=sys.stderr)
        allowed = set(selected) if excluded else None
        report = fetch(index, args.assets_dir, args.course, log=lambda msg: print(msg, file=sys.stderr),
                       allowed_courses=allowed)
    else:
        report = inspect(index, args.assets_dir)
    if args.json:
        slim = {cid: {key: value for key, value in info.items() if key != "entry"}
                for cid, info in report.items()}
        print(json.dumps(slim, ensure_ascii=False, indent=2))
    else:
        if not report:
            print("no online releases declared")
        for cid, info in report.items():
            extra = f" ({info['reason']})" if info["reason"] else ""
            print(f"{cid}: {info['version']} {info['state']}{extra}")
    if args.strict and any(info["state"] != "ready" for info in report.values()):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())