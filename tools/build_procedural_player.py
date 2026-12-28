#!/usr/bin/env python3
"""Build an offline procedural-player directory from a verified source-bound course.

This is a thin presentation of real sampled film frames. It neither executes the
build script nor invents the unsampled geometry states. Existing DSL players are
not involved. For an older metadata-only course, obtain its original event log,
composer timeline and film, then re-import with import_build_film.py.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
from engine.procedural_contract import load_bound, verify_media_metrics  # noqa: E402
import theme as theme_engine  # noqa: E402
from scripts.teaching_facts import archive_replay_context, procedural_fact
from scripts.archive_recipe_parameters import archive_recipe_cards
from scripts.archive_replay_measurements import archive_replay_measurements
from scripts.registered_archive_teaching import registered_native_ops
from scripts.film_timing_query import project_procedural_bound  # noqa: E402
from scripts.attribution_display import render_attribution_summary, render_attribution_details  # noqa: E402


def json_script(value):
    # JSON embedded in a raw-text script element must never terminate that element.
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            .replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def copy_bound(source: Path, destination: Path, binding):
    shutil.copyfile(source, destination)
    with destination.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != binding["sha256"] or destination.stat().st_size != binding["bytes"]:
        raise ValueError(f"artifact changed before/during player build: {source.name}")


def player_event(event, script_lines, archive_replay=None):
    """Expose recorded facts, not guessed GUI actions or unrecorded parameters."""
    row = {key: event[key] for key in ("index", "name", "line", "parts", "triangles")}
    row["teachingFact"] = procedural_fact(event, script_lines, archive_replay)
    if isinstance(event.get("nativeType"), str) and event["nativeType"]:
        row["nativeType"] = event["nativeType"]
        revision = event.get("nativeRevision")
        if type(revision) is int and revision >= 0:
            row["nativeRevision"] = revision
        receipt = event.get("receiptSha256")
        if isinstance(receipt, str) and re.fullmatch(r"[0-9a-f]{64}", receipt):
            row["receiptSha256"] = receipt
        direct = event.get("directNativeOperationLine")
        if (type(direct) is int and 1 <= direct <= len(script_lines)
                and event.get("directNativeOperationText") == script_lines[direct-1]):
            row["directLine"] = direct
    # Deltas are informative only when actually recorded, never generated from a
    # source-code guess. Counts may be zero.
    for key in ("addedFaces", "movedFaces", "removedFaces"):
        value = event.get(key)
        if type(value) is int and value >= 0:
            row[key] = value
    return row


def poster_record(path, binding):
    """A cover is presentation evidence distinct from the source-bound movie."""
    if path is None and binding is None:
        return None
    if path is None or not isinstance(binding, dict):
        raise ValueError("poster_path and verified poster_binding must be provided together")
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".jpeg":
        suffix = ".jpg"
    size, digest = binding.get("size"), binding.get("sha256")
    if (suffix not in (".png", ".jpg", ".webp") or type(size) is not int or size <= 0
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("invalid poster binding; expect PNG/JPEG/WebP and sha256/size")
    with path.open("rb") as stream:
        header = stream.read(12)
    if not {".png": header.startswith(b"\x89PNG\r\n\x1a\n"),
            ".jpg": header.startswith(b"\xff\xd8\xff"),
            ".webp": header.startswith(b"RIFF") and header[8:12] == b"WEBP"}[suffix]:
        raise ValueError("poster bytes do not match image format")
    return {"file": "poster" + suffix, "sha256": digest, "size": size}


def intro_record(path, binding, lead_frames, timeline):
    """The optional cut contains a separate presentation prologue and the trace.

    It has an independent binding and frame count. Original event/shot indices
    remain unchanged and never address the prologue.
    """
    if path is None and binding is None and lead_frames is None:
        return None
    if path is None or not isinstance(binding, dict) or type(lead_frames) is not int or lead_frames <= 0:
        raise ValueError("intro_path, verified intro_binding and positive intro_frames must be provided together")
    size, digest = binding.get("size"), binding.get("sha256")
    if (Path(path).suffix.lower() != ".mp4" or type(size) is not int or size <= 0
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("invalid intro binding; expect MP4 and sha256/size")
    source_digest = binding.get("source_sha256")
    if not isinstance(source_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", source_digest):
        raise ValueError("intro binding requires geometry source_sha256")
    frames = timeline["frames"] + lead_frames
    return {"file": "lesson-intro.mp4", "sha256": digest, "size": size,
            "leadFrames": lead_frames, "totalFrames": frames,
            "seconds": frames / timeline["fps"],
            "sourceSha256": source_digest}


def theme_css():
    path = ROOT / "engine" / "themes" / f"{theme_engine.DEFAULT_THEME}.json"
    doc = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(doc, dict) or doc.get("id") != theme_engine.DEFAULT_THEME:
        raise ValueError("invalid default procedural theme id")
    return theme_engine.css_text(theme_engine.validate(doc, base_dir=path.parent))


# Keep the default policy byte-identical to earlier immutable Release players.
# Only Pages opts into the independent presentation of archive-replay metadata.
LEGACY_EVENT_EVIDENCE_POLICY = ''' el("event-evidence").textContent=fact?.granularity==="native-event-record"?"原生事件记录 · GUI 未核验":
  ev?.nativeType?"原生事件 · 证据不完整":"构建事件 · 非 GUI 操作";'''
ARCHIVE_EVENT_EVIDENCE_POLICY = ''' el("event-evidence").textContent=fact?.granularity==="native-archive-replay"?"原生存档复现 · GUI 未核验":
  fact?.granularity==="native-event-record"?"原生事件记录 · GUI 未核验":
  ev?.nativeType?"原生事件 · 证据不完整":"构建事件 · 非 GUI 操作";
 const card=ev?.archiveTeaching;
 if(card&&["native-archive-replay","native-event-record"].includes(fact?.granularity)){
  const measured=card.measurement;
  const spans=measured?.targetNames?.length?[...card.parameters]:[card.operation,...card.parameters];
  const briefNames=names=>names.length<=3?names.join(" / "):names.slice(0,2).join(" / ")+" 等 "+names.length+" 件";
  if(measured?.sourceNames?.length&&measured?.targetNames?.length)
   spans.push(briefNames(measured.sourceNames)+" → "+briefNames(measured.targetNames));
  if(measured?.existingMaterialColor&&!spans.includes(measured.existingMaterialColor))
   spans.push(measured.existingMaterialColor);
  if(measured?.boundsMm&&(["addPrimitive","vertexPatch","loft","retopology"].includes(ev.nativeType)||
    (fact?.granularity==="native-event-record"&&["bridgeEdges","extrudeEdges","deleteElements"].includes(ev.nativeType)))){
   const formatBox=box=>box.map(n=>n.toFixed(1)).join(" × ");
   const after=formatBox(measured.boundsMm);
   const before=["vertexPatch","bridgeEdges","extrudeEdges","deleteElements"].includes(ev.nativeType)&&measured.beforeBoundsMm?formatBox(measured.beforeBoundsMm):null;
   spans.push("世界包围盒（宽×深×高） "+(before&&before!==after?before+" → ":"")+after+" mm");
  }
  el("native-op").textContent=spans.join(" · ");
  // The mobile shortcut is not a second copy of a 35k-character mesh literal.
  // The full, selectable original line remains in the source pane/download.
  const original=d.source[ev.line-1];
  if(original?.length>240)el("mobile-line").textContent=original.slice(0,240)+"…（其余 "+(original.length-240)+" 字符见完整源码）";
 }'''
# The old generated player must remain byte-identical for frozen Release QA.
LEGACY_EVENT_TITLE_POLICY = ' el("event-title").textContent=s.name;'
LEGACY_EVENT_GAP_POLICY = ' el("gap-notice").textContent=stepGap(i);'
ARCHIVE_EVENT_TITLE_POLICY = ''' const archiveCard=eventByIndex.get(s.step)?.archiveTeaching;
 const archiveNames=archiveCard?.measurement?.targetNames;
 el("event-title").textContent=archiveNames?.length&&eventByIndex.get(s.step)?.teachingFact?.granularity==="native-archive-replay"?archiveCard.operation+" · "+archiveNames.join(" / "):s.name;'''
ARCHIVE_EVENT_GAP_POLICY = ''' const gap=stepGap(i);
 el("gap-notice").textContent=archiveNames?.length?
  (gap==="当前为已记录的实际拍摄点。"?"":gap+" ")+"原始记录："+s.name:gap;'''


class ArchiveTeachingEvidenceError(ValueError):
    """Registered teaching archive cannot bind to the course."""


def build_player(course_file, output, media_path=None, course_index_href=None, source_repo_href=None,
                 geometry_path=None, poster_path=None, poster_binding=None,
                 intro_path=None, intro_binding=None, intro_frames=None, attribution=None,
                 display_title=None, display_subtitle=None, release_href=None, geometry_alias=False,
                 archive_replay_projection=False, registered_archive=None, registered_entry=None,
                 require_archive_teaching=False):
    course_file = Path(course_file).resolve(strict=True)
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"player output already exists: {output}")
    bound = load_bound(course_file, media_path=media_path, require_media=True)
    course, script = bound["course"], bound["script"]
    event_data = bound["events"]
    events = event_data["events"] if isinstance(event_data, dict) else event_data
    timeline = bound["timeline"]
    archive_replay = archive_replay_context(course_file, bound) if archive_replay_projection else {}
    native_ops = (registered_native_ops(course_file, bound, registered_archive, registered_entry)
                  if archive_replay_projection and registered_archive is not None
                  and course["source"].get("entry") == "make" else None)
    if require_archive_teaching and course["source"].get("entry") == "make" and not native_ops:
        raise ArchiveTeachingEvidenceError("registered archive teaching evidence missing or invalid")
    archive_cards = archive_recipe_cards(bound, archive_replay, native_ops=native_ops)
    if archive_cards:
        measurements = archive_replay_measurements(course_file, bound, archive_replay,
                                                native_ops=native_ops, registered_entry=registered_entry)
        for index, card in archive_cards.items():
            if index in measurements:
                card["measurement"] = measurements[index]
    timing = project_procedural_bound(bound)
    # The common adapter maps only actual samples. Unknown events retain null,
    # even if their source operation metadata exists and its log is complete.
    sampled_frames = {s["step"]: s["sampleFrames"][0] for s in timing["steps"]}
    media = bound["media_path"]
    poster = poster_record(poster_path, poster_binding)
    intro = intro_record(intro_path, intro_binding, intro_frames, timeline)
    if intro is not None and geometry_path is None:
        raise ValueError("intro cut must retain its original geometry teaching cut")
    if geometry_alias:
        # A first native publication has exactly one source-clock teaching
        # body. The geometry role may name that same asset, not a duplicate.
        if geometry_path is None:
            raise ValueError("geometry alias requires an explicit geometry cut")
        geometry_file = Path(geometry_path)
        with geometry_file.open("rb") as stream:
            geometry_sha = hashlib.file_digest(stream, "sha256").hexdigest()
        source_film = course["evidence"]["film"]
        if geometry_sha != source_film["sha256"] or geometry_file.stat().st_size != source_film["bytes"]:
            raise ValueError("geometry alias differs from bound teaching film")
    script_lines = script.splitlines()
    cuts = ([{"id": "geometry", "label": "原生操作教学" if any(e.get("nativeType") for e in events) else "只看模型",
              "src": "lesson.mp4" if geometry_alias else "lesson-geometry.mp4", "leadFrames": 0}]
            if geometry_path is not None else [])
    if not geometry_alias:
        cuts.append({"id": "full", "label": "原始成片", "src": "lesson.mp4", "leadFrames": 0})
    if intro is not None:
        cuts.insert(0, {"id": "intro", "label": "完整教学（含片头）",
                        "src": intro["file"], "leadFrames": intro["leadFrames"]})
    # Public presentation is independent of the digest-bound original course.
    title = display_title or course["title"]
    subtitle_html = (f'<p class="course-subtitle">{html.escape(display_subtitle)}</p>'
                     if display_subtitle else "")
    original_html = ""
    if display_subtitle or title != course["title"]:
        original_html = (f'<p class="hash">原始课程：{html.escape(str(course["title"]))}</p>'
                         + (f'<p class="hash">{html.escape(str(course["summary"]))}</p>'
                            if course.get("summary") else ""))
    # Only fields that the player consumes; complete original bytes are also bundled.
    data = {
        "title": title,
        "sourceName": Path(course["evidence"]["script"]["file"]).name,
        "scriptSha256": course["evidence"]["script"]["sha256"],
        "source": script_lines,
        "events": [{**player_event(event, script_lines, archive_replay.get(event["index"])),
                    **({"archiveTeaching": archive_cards[event["index"]]} if event["index"] in archive_cards else {}),
                    "sampledFrame": sampled_frames.get(event["index"])} for event in events],
        "poster": poster,
        "intro": intro,
        "shots": [{key: shot[key] for key in ("shot", "frame", "step", "name", "line", "parts", "triangles")}
                  for shot in timeline["shots"]],
        "chapters": course["chapters"],
        "fps": timing["fps"],
        "frames": timing["encodedFrameCount"],
        "seconds": timing["encodedFrameCount"] / timing["fps"],
        "cuts": cuts,
    }
    template = Path(__file__).with_name("procedural_player_template.html").read_text(encoding="utf-8")
    replacements = {"__TITLE__": html.escape(str(title), quote=True),
                    "__SUBTITLE__": subtitle_html,
                    "__ORIGINAL_COURSE__": original_html,
                    "__VIDEO__": html.escape(cuts[0]["src"], quote=True),
                    "__THEME__": theme_css(),
                    "__FRAME_CURSOR__": (ROOT / "scripts" / "media_frame_cursor.js").read_text(encoding="utf-8"),
                    "__ATTRIBUTION_SUMMARY__": render_attribution_summary(attribution, "credit-summary muted"),
                    "__ATTRIBUTION_DETAILS__": render_attribution_details(attribution, "details attribution-details"),
                    "__EVENT_EVIDENCE_POLICY__": (ARCHIVE_EVENT_EVIDENCE_POLICY if (archive_replay or archive_cards) else LEGACY_EVENT_EVIDENCE_POLICY),
                    "__EVENT_TITLE_POLICY__": ARCHIVE_EVENT_TITLE_POLICY if (archive_replay or archive_cards) else LEGACY_EVENT_TITLE_POLICY,
                    "__EVENT_GAP_POLICY__": ARCHIVE_EVENT_GAP_POLICY if (archive_replay or archive_cards) else LEGACY_EVENT_GAP_POLICY,
                    "__PLAYER_DATA__": json_script(data),
                    "__COURSE_NAV__": ('<a href="' + html.escape(course_index_href, quote=True) + '" style="color:var(--accent)">← 返回全部课程</a>'
                                      if course_index_href else ""),
                    "__RELEASE_LINK__": ('<a href="' + html.escape(release_href, quote=True)
                                         + '">正式 Release · 原始产物</a>' if release_href else ""),
                    "__SOURCE_REPO__": ('<a href="' + html.escape(source_repo_href, quote=True) +
                                        '">完整源码目录（含依赖）</a>' if source_repo_href else "")}
    # Replace in a single scan; never reinterpret a marker inside title or source.
    page = re.sub(r"__TITLE__|__SUBTITLE__|__ORIGINAL_COURSE__|__PLAYER_DATA__|__COURSE_NAV__|__SOURCE_REPO__|__RELEASE_LINK__|__VIDEO__|__THEME__|__FRAME_CURSOR__|__ATTRIBUTION_SUMMARY__|__ATTRIBUTION_DETAILS__|__EVENT_EVIDENCE_POLICY__|__EVENT_TITLE_POLICY__|__EVENT_GAP_POLICY__",
                  lambda match: replacements[match.group()], template)
    output.parent.mkdir(parents=True, exist_ok=True)
    geometry_metrics_verified = None
    intro_metrics_verified = None
    with tempfile.TemporaryDirectory(prefix=".procedural-player-", dir=output.parent) as stage:
        folder = Path(stage) / "bundle"
        folder.mkdir()
        root = course_file.parents[2]
        names = {"script": "source.py", "events": "events.json", "timeline": "timeline.json",
                 "film": "lesson.mp4"}
        # A panel-free cut of the same frames. It is a presentation asset, not bound
        # evidence: the bound film stays lesson.mp4 and keeps its recorded SHA-256.
        if geometry_path is not None:
            cut_file = Path(geometry_path) if geometry_alias else folder / "lesson-geometry.mp4"
            if not geometry_alias:
                shutil.copyfile(Path(geometry_path), cut_file)
            geometry_metrics_verified = verify_media_metrics(cut_file, timeline)
            if intro is not None:
                with cut_file.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != intro["sourceSha256"]:
                        raise ValueError("intro source SHA differs from geometry cut")
        if intro is not None:
            intro_file = folder / intro["file"]
            copy_bound(Path(intro_path), intro_file,
                       {"sha256": intro["sha256"], "bytes": intro["size"]})
            intro_metrics_verified = verify_media_metrics(
                intro_file, {**timeline, "frames": intro["totalFrames"], "seconds": intro["seconds"]})
        if poster is not None:
            copy_bound(Path(poster_path), folder / poster["file"],
                       {"sha256": poster["sha256"], "bytes": poster["size"]})
        for role, name in names.items():
            original = media if role == "film" else root / course["evidence"][role]["file"]
            copy_bound(original, folder / name, course["evidence"][role])
        (folder / "index.html").write_text(page, encoding="utf-8")
        (folder / "course.json").write_text(json.dumps(course, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
        if output.exists():
            raise FileExistsError(f"player output already exists: {output}")
        folder.rename(output)
    return {"output": str(output), "events": len(events), "shots": len(data["shots"]),
            "sampled_events": len({shot["step"] for shot in data["shots"]}),
            "source_sha256": data["scriptSha256"], "poster": poster,
            "geometry_metrics_verified": geometry_metrics_verified,
            "intro": ({**intro, "metricsVerified": intro_metrics_verified} if intro is not None else None)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--course", required=True, type=Path)
    parser.add_argument("--mp4", type=Path, help="verified release/local copy of the bound MP4")
    parser.add_argument("--out", required=True, type=Path, help="new directory, never overwritten")
    args = parser.parse_args(argv)
    report = build_player(args.course, args.out, media_path=args.mp4)
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
