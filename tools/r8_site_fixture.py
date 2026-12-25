#!/usr/bin/env python3
"""Build a local R8 player-reliability fixture site from published course assets.

Reuses the same pure-Python pipeline as scripts/site_build.py (viewer_split ->
lesson_chunks.plan_chunks -> lesson_data/chunk JS) but accepts explicit asset
folders so the gate can run offline against already-downloaded release assets.

Asset folder layout expected per course: ``<dir>/index.html`` plus optional
``lesson.mp4`` / ``cover.jpg`` (same as ``release-assets/course-<cid>-<ver>/``).
Missing release assets can be staged with
``python3 scripts/play_mirror.py --index releases.index.json --assets-dir
release-assets --fetch --course <cid>``.

Example:
  python3 tools/r8_site_fixture.py --out /tmp/r8site \
      --course mug=V1=/tmp/mugrel/offline \
      --course tshirt-d=V3=/tmp/tshirtrel \
      --course chair=V2=release-assets/course-chair-V2
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "engine", ROOT / "scripts"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

import lesson_chunks  # noqa: E402
import split_viewer  # noqa: E402
import viewer_shell  # noqa: E402
import viewer_split  # noqa: E402


def parse_course_spec(spec):
    cid, version, asset_dir = spec.split("=", 2)
    return cid.strip(), version.strip(), Path(asset_dir)


def build_fixture(out, courses, strategy="auto", timeout_ms=None, retry_ms=None, chunk_steps=None,
                  max_chunk_bytes=None, single_max_bytes=None, chapter_max_bytes=None):
    """Build split-player pages for ``courses`` (list of (cid, version, asset_dir))."""
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    report = {"courses": {}}
    for cid, version, asset_dir in courses:
        asset_dir = Path(asset_dir)
        if not (asset_dir / "index.html").is_file():
            raise FileNotFoundError(f"{cid} {version}: missing asset folder {asset_dir}/index.html")
        html_text = (asset_dir / "index.html").read_text(encoding="utf-8")
        source_bytes, source_ref = split_viewer.resolve_course_source(cid, version, None, root=ROOT)
        derived = viewer_split.derive_split(cid, html_text, source_bytes, viewer_base="../../_viewer")
        kwargs = {"strategy": strategy}
        if timeout_ms is not None:
            kwargs["timeout_ms"] = int(timeout_ms)
        if retry_ms is not None:
            kwargs["retry_ms"] = int(retry_ms)
        if chunk_steps is not None:
            kwargs["chunk_steps"] = int(chunk_steps)
        if max_chunk_bytes is not None:
            kwargs["max_chunk_bytes"] = int(max_chunk_bytes)
        if single_max_bytes is not None:
            kwargs["single_max_bytes"] = int(single_max_bytes)
        if chapter_max_bytes is not None:
            kwargs["chapter_max_bytes"] = int(chapter_max_bytes)
        chunk_plan = lesson_chunks.plan_chunks(derived["data"], **kwargs)
        base = chunk_plan["base"]
        policy_id = chunk_plan["report"]["policy_id"]
        course_dir = out / "practice" / cid
        course_dir.mkdir(parents=True)
        (course_dir / "index.html").write_text(derived["page"], encoding="utf-8")
        chunk_files = []
        for chunk in chunk_plan["chunks"]:
            if chunk.get("embedded"):
                continue
            fname = f"{cid}-{policy_id}-chunk-{chunk['index']}.js"
            rel = f"chunks/{fname}"
            base["chunks"][chunk["index"]]["file"] = rel
            (course_dir / "chunks").mkdir(exist_ok=True)
            chunk_text = lesson_chunks.chunk_js(chunk["index"], chunk["payload"], policy_id)
            (course_dir / "chunks" / fname).write_text(chunk_text, encoding="utf-8")
            chunk_files.append({"index": chunk["index"], "steps": chunk["steps"],
                                "file": rel, "bytes": len(chunk_text.encode("utf-8"))})
        data_js = viewer_shell.lesson_data_js(base)
        (course_dir / "lesson.data.js").write_text(data_js, encoding="utf-8")
        for media in ("lesson.mp4", "cover.jpg"):
            if (asset_dir / media).is_file():
                shutil.copy(asset_dir / media, course_dir / media)
        viewer_dir = out / "_viewer" / derived["fingerprint"]
        viewer_dir.mkdir(parents=True, exist_ok=True)
        (viewer_dir / "viewer.css").write_text(derived["css"], encoding="utf-8")
        (viewer_dir / "player.js").write_text(derived["js"], encoding="utf-8")
        report["courses"][cid] = {
            "version": version,
            "fingerprint": derived["fingerprint"],
            "strategy": chunk_plan["report"]["strategy"],
            "policy_id": policy_id,
            "steps": chunk_plan["report"]["steps"],
            "chunks": chunk_plan["report"]["chunk_count"],
            "single": chunk_plan["report"]["single"],
            "base_bytes": chunk_plan["report"]["base_bytes"],
            "data_bytes": len(data_js.encode("utf-8")),
            "chunk_bytes": chunk_plan["report"]["chunk_bytes"],
            "max_chunk_bytes": chunk_plan["report"]["max_chunk_bytes"],
            "full_geometry_bytes": chunk_plan["report"]["full_geometry_bytes"],
            "chunk_files": chunk_files,
            "base_chunks": base["chunks"],
            "chunk_policy": base["chunk_policy"],
        }
    (out / "r8-fixture.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--course", action="append", default=[], metavar="CID=VERSION=ASSET_DIR")
    ap.add_argument("--strategy", default="auto")
    ap.add_argument("--timeout-ms", type=int)
    ap.add_argument("--retry-ms", type=int)
    ap.add_argument("--chunk-steps", type=int)
    ap.add_argument("--max-chunk-bytes", type=int)
    ap.add_argument("--single-max-bytes", type=int)
    ap.add_argument("--chapter-max-bytes", type=int)
    args = ap.parse_args()
    specs = [parse_course_spec(x) for x in args.course]
    if not specs:
        # Two versions of the same course can be cached side by side (goblet V3
        # and V4); keep the highest version per cid or the build fails on a
        # duplicate course directory.
        best = {}
        for candidate in sorted((ROOT / "release-assets").glob("course-*-V*")):
            if (candidate / "index.html").is_file():
                cid, ver = candidate.name[len("course-"):].rsplit("-", 1)
                rank = int(ver.lstrip("V") or 0)
                if cid not in best or rank > best[cid][0]:
                    best[cid] = (rank, ver, candidate)
        specs = [(cid, ver, path) for cid, (_, ver, path) in sorted(best.items())]
    if not specs:
        raise SystemExit("no course assets found; pass --course CID=VERSION=ASSET_DIR")
    report = build_fixture(args.out, specs, strategy=args.strategy, timeout_ms=args.timeout_ms,
                           retry_ms=args.retry_ms, chunk_steps=args.chunk_steps,
                           max_chunk_bytes=args.max_chunk_bytes, single_max_bytes=args.single_max_bytes,
                           chapter_max_bytes=args.chapter_max_bytes)
    for cid, info in report["courses"].items():
        print(f"{cid}: strategy={info['strategy']} chunks={info['chunks']} base={info['base_bytes']} "
              f"chunk_bytes={info['chunk_bytes']} max={info['max_chunk_bytes']} fp={info['fingerprint']}")


if __name__ == "__main__":
    main()
