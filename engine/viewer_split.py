"""Legacy viewer extraction and split-viewer assembly (stdlib + local engine only).

Split viewers pair the latest player shell with a versioned lesson payload:
  window.MOTION_LESSON_DATA = {schema, title, chapters, steps, stops, total, start_hint, geometry}
The published video/poster remain untouched; neither Blender nor a video encoder is used.
"""
from html.parser import HTMLParser
import expect_contract
from pathlib import Path
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile

import geometry_pool
import render_plan
import viewer_shell

SCHEMA = viewer_shell.SCHEMA


class _LegacyParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.h1 = ""
        self.chapters = []
        self.steps = []
        self.footer = ""
        self._in_aside = False
        self._in_footer = False
        self._capture = None
        self._buffer = []
        self._step = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "aside":
            self._in_aside = True
        elif tag == "footer":
            self._in_footer = True
        elif tag == "h1":
            self._capture, self._buffer = "h1", []
        elif tag in ("h2", "h3") and self._in_aside:
            self._capture, self._buffer = tag, []
        elif tag == "button" and self._in_aside and "data-at" in attrs and "data-d" in attrs:
            self._step = {"at": float(attrs["data-at"]), "d": float(attrs["data-d"]),
                          "title": "", "keys": attrs.get("data-keys", "").strip(),
                          "chapter": len(self.chapters) - 1}
            if "data-evidence-level" in attrs:
                self._step["evidenceLevel"]=attrs["data-evidence-level"]
            if "data-recorded-command" in attrs:
                self._step["recordedCommand"]=attrs["data-recorded-command"]
        elif self._step is not None and tag in ("span", "small"):
            self._capture, self._buffer = tag, []

    def handle_endtag(self, tag):
        if tag == "aside":
            self._in_aside = False
        elif tag == "footer":
            self._in_footer = False
        elif tag == "h1" and self._capture == "h1":
            self.h1 = "".join(self._buffer).strip()
            self._capture, self._buffer = None, []
        elif tag in ("h2", "h3") and self._capture == tag:
            text = "".join(self._buffer).strip()
            self.chapters.append(re.sub(r"^\s*\d+\s*", "", text))
            self._capture, self._buffer = None, []
        elif self._step is not None and tag in ("span", "small") and self._capture == tag:
            self._step["title" if tag == "span" else "keys"] = "".join(self._buffer).strip()
            self._capture, self._buffer = None, []
        elif tag == "button" and self._step is not None:
            self.steps.append(self._step)
            self._step = None

    def handle_data(self, data):
        if self._capture:
            self._buffer.append(data)
        elif self._in_footer:
            self.footer += data


def _validate_chunk_manifest(data):
    """Schema 2 split payloads must carry a complete, content-addressed chunk manifest."""
    chunks = data.get("chunks")
    steps = data.get("steps") if isinstance(data.get("steps"), list) else []
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("schema=2 lesson data needs a non-empty chunks list")
    policy = data.get("chunk_policy")
    if not isinstance(policy, dict) or policy.get("kind") != "r7-progressive" or not policy.get("id"):
        raise ValueError("schema=2 lesson data needs a valid chunk_policy")
    nxt = 0
    for index, chunk in enumerate(chunks):
        if not isinstance(chunk, dict) or chunk.get("index") != index:
            raise ValueError("chunk manifest indexes must be contiguous")
        span = chunk.get("steps")
        if not isinstance(span, list) or len(span) != 2 or span != [nxt, span[1]] or span[1] <= nxt:
            raise ValueError("chunk manifest step ranges must be contiguous")
        if span[1] > len(steps):
            raise ValueError("chunk manifest step range exceeds lesson steps")
        if not chunk.get("embedded") and not (isinstance(chunk.get("file"), str) and chunk["file"]):
            raise ValueError("external chunk manifest entries need a file path")
        if chunk.get("embedded") and index != 0:
            raise ValueError("only the opening chunk may be embedded")
        nxt = span[1]
    if nxt != len(steps):
        raise ValueError("chunk manifest must cover every lesson step")


def validate_lesson_data(data):
    """Pure-Python mirror of the browser's schema guard; raises ValueError with a clear reason."""
    if not isinstance(data, dict) or data.get("schema") not in (SCHEMA, 2):
        raise ValueError("lesson data needs schema=1 or 2")
    if data.get("schema") == 2:
        _validate_chunk_manifest(data)
    if not isinstance(data.get("title"), str) or not data["title"].strip():
        raise ValueError("lesson data needs a non-empty title")
    chapters = data.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        raise ValueError("lesson data needs a non-empty chapters list")
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("lesson data needs a non-empty steps list")
    stops = data.get("stops")
    if not isinstance(stops, list) or not all(isinstance(x, (int, float)) and math.isfinite(x) for x in stops):
        raise ValueError("lesson data needs a numeric stops list")
    total = data.get("total")
    if isinstance(total, bool) or not isinstance(total, (int, float)) or not math.isfinite(total) or total <= 0:
        raise ValueError("lesson data needs a positive total duration")
    materials = data.get("materials")
    if materials is not None:
        if not isinstance(materials, list) or len(materials) > 8:
            raise ValueError("lesson data materials must be a list of at most 8 entries")
        for entry in materials:
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"].strip():
                raise ValueError("each lesson material needs a name")
            color = entry.get("color")
            if not isinstance(color, list) or len(color) != 3 or any(
                    isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1 for v in color):
                raise ValueError(f"lesson material {entry['name']!r} needs color[r,g,b] in [0,1]")
            for key in ("roughness", "metallic"):
                if key in entry and (isinstance(entry[key], bool) or not isinstance(entry[key], (int, float))
                                     or not math.isfinite(entry[key]) or not 0 <= entry[key] <= 1):
                    raise ValueError(f"lesson material {entry['name']!r} {key} must be in [0,1]")
    geometry = data.get("geometry")
    if not isinstance(geometry, list) or len(geometry) not in (3, 4):
        raise ValueError("lesson data needs geometry=[pieces, frames, timeline] or a packed pool")
    if len(geometry) == 4:
        refs, frames, timeline, pool = geometry
        if not isinstance(refs, dict) or not isinstance(frames, list) or not isinstance(pool, list):
            raise ValueError("lesson data packed geometry needs [refs, frames, timeline, pool]")
        for name, row in refs.items():
            if not isinstance(row, list) or len(row) != 3 or any(
                    type(index) is not int or not 0 <= index < len(pool) or not isinstance(pool[index], list)
                    for index in row):
                raise ValueError(f"lesson data packed geometry has invalid piece refs for {name!r}")
    else:
        timeline = geometry[2]
    geometry_pool.validate_vertex_pool(timeline)
    selection_pool = timeline.get("selection_pool")
    if selection_pool is not None:
        if not isinstance(selection_pool, list) or any(not isinstance(item, list) for item in selection_pool):
            raise ValueError("lesson data selection_pool must be a list of arrays")
        track = timeline.get("track")
        for pose in track if isinstance(track, list) else []:
            if isinstance(pose, list) and len(pose) > 4 and type(pose[4]) is int:
                if not 0 <= pose[4] < len(selection_pool):
                    raise ValueError("lesson data has an invalid selection reference")
    if not isinstance(timeline, dict) or not isinstance(timeline.get("fps"), (int, float)) or timeline["fps"] <= 0:
        raise ValueError("lesson timeline needs a positive fps")
    timeline_steps = timeline.get("steps")
    if not isinstance(timeline_steps, list) or len(timeline_steps) != len(steps):
        raise ValueError("lesson steps do not match timeline steps")
    if any(isinstance(s,dict) and "evidenceLevel" in s for s in steps) and not all(isinstance(s,dict) and "evidenceLevel" in s for s in steps):
        raise ValueError("incomplete teaching evidence grades")
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"step {index} must be an object")
        if isinstance(step.get("chapter"), bool) or not isinstance(step.get("chapter"), int) or not 0 <= step["chapter"] < len(chapters):
            raise ValueError(f"step {index} has an invalid chapter")
        if not isinstance(step.get("title"), str) or not step["title"].strip():
            raise ValueError(f"step {index} needs a title")
        if not isinstance(step.get("keys"), str):
            raise ValueError(f"step {index} needs keys")
        if not isinstance(step.get("hints", []), list):
            raise ValueError(f"step {index} hints must be a list")
        level=step.get("evidenceLevel")
        if level is not None and level not in ("recorded-programmatic","equivalent-derived"):
            raise ValueError("invalid teaching evidence grade")
        if level=="recorded-programmatic" and (step["keys"] or step.get("hints") or not step.get("recordedCommand")):
            raise ValueError("recorded step claims keys or lacks source command")
        if level!="recorded-programmatic" and "recordedCommand" in step:
            raise ValueError("recorded command lacks applicable grade")
        for field in ("at", "d"):
            value = step.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"step {index} needs a numeric {field}")
        if isinstance(timeline_steps[index], dict):
            ts = timeline_steps[index]
            fps = timeline["fps"]
            if not math.isclose(step["at"], ts["start"] / fps, abs_tol=2e-3):
                raise ValueError(f"step {index} start time does not match timeline")
            if not math.isclose(step["d"], ts["length"] / fps, abs_tol=2e-3):
                raise ValueError(f"step {index} duration does not match timeline")
    return data


def extract_legacy_data(html, course_steps=None):
    """Recover a versioned lesson payload from a published monolithic viewer HTML."""
    parser = _LegacyParser()
    parser.feed(html)
    geometry = geometry_pool.read_stored_geometry(html)
    timeline = geometry[2]
    fps = timeline.get("fps")
    if not isinstance(fps, (int, float)) or fps <= 0:
        raise ValueError("legacy viewer geometry has no valid fps")
    stops_match = re.search(r"\bconst stops=(\[[^\n]*\])", html)
    if not stops_match:
        raise ValueError("legacy viewer has no stops list")
    stops = json.loads(stops_match.group(1))
    total_match = re.search(r"\bslider\.max=([0-9]+(?:\.[0-9]+)?)", html)
    total = float(total_match.group(1)) if total_match else timeline["length"] / fps
    footer_parts = re.split(r"\s*·\s*", parser.footer.strip())
    start_hint = footer_parts[1] if len(footer_parts) > 1 and footer_parts[1] else "从空场景和原点游标开始"
    title = parser.h1 or parser.title
    if not title:
        raise ValueError("legacy viewer has no h1 title")
    if not parser.chapters:
        raise ValueError("legacy viewer has no chapter headings")
    if not parser.steps:
        raise ValueError("legacy viewer has no step buttons")
    if len(parser.steps) != len(timeline["steps"]):
        raise ValueError("legacy viewer step buttons do not match its timeline")

    steps = []
    for index, raw in enumerate(parser.steps):
        chapter = raw["chapter"]
        if not 0 <= chapter < len(parser.chapters):
            raise ValueError(f"legacy step {index + 1} is outside the chapter list")
        keys = raw["keys"]
        hints = []
        narration = ""
        if course_steps is not None:
            if index >= len(course_steps):
                raise ValueError(f"course source has fewer than {len(parser.steps)} steps")
            source = course_steps[index]
            level=raw.get("evidenceLevel")
            if level=="recorded-programmatic":
                command=" ".join([source["op"],*source["args"]])
                if raw.get("recordedCommand")!=command:
                    raise ValueError("published recorded command differs from supplied course source")
                expected_keys=""
            else:
                expected_keys = str(source["keys"]).replace("Enter", "回车")
            if source["title"] != raw["title"] or expected_keys != keys or source["chapter"] != chapter:
                raise ValueError(f"published step {index + 1} does not match the supplied course source")
            hints = [str(hint) for hint in (source.get("hints") or [])]
            narration = str(source.get("narration") or "")
            if level=="recorded-programmatic":
                hints=[]
                narration="程序化操作 · "+command+"（未验证手动操作路线，仅复盘实际结果）"
        entry = {
            "index": index,
            "chapter": chapter,
            "title": raw["title"],
            "keys": keys,
            "hints": hints,
            "at": raw["at"],
            "d": raw["d"],
        }
        for field in ("evidenceLevel","recordedCommand"):
            if field in raw:entry[field]=raw[field]
        if narration:
            entry["narration"] = narration
        if course_steps is not None and course_steps[index].get("material"):
            entry["material"] = course_steps[index]["material"]
        steps.append(entry)
    # Latest-player shells read step metadata from the geometry timeline; keep
    # authored spatial notes there too so split viewers can show hover text.
    timeline_steps = timeline["steps"]
    for index, step in enumerate(steps):
        if step.get("narration"):
            timeline_steps[index]["narration"] = step["narration"]
    data = {
        "schema": SCHEMA,
        "title": title,
        "chapters": parser.chapters,
        "steps": steps,
        "stops": stops,
        "total": total,
        "start_hint": start_hint,
        "geometry": geometry,
    }
    return validate_lesson_data(data)


def player_assets():
    """Latest shared viewer CSS/JS and their content fingerprint."""
    css = viewer_shell.shared_css()
    js = viewer_shell.split_player_js()
    fingerprint = hashlib.sha256((css + "\0" + js).encode("utf8")).hexdigest()[:12]
    return {"fingerprint": fingerprint, "css": css, "js": js}


def split_document(data, player_base="."):
    """Render the latest player shell around a validated lesson payload."""
    validate_lesson_data(data)
    plan = render_plan.web_layout_plan()
    base = player_base.rstrip("/")
    head = f'<link rel="stylesheet" href="{base}/viewer.css">'
    scripts = (f'<script src="lesson.data.js"></script>\n'
               f'<script src="{base}/player.js"></script>')
    return viewer_shell.viewer_document(
        title=data["title"], chapters=data["chapters"], steps=data["steps"],
        at=[step["at"] for step in data["steps"]],
        lengths=[step["d"] for step in data["steps"]],
        start_hint=data["start_hint"], layout_id=plan.id, layout_fp=plan.fingerprint[:16],
        head=head, body_scripts=scripts, hydrate=True,
    )


def _pack_geometry(geometry):
    """Repack legacy expanded geometry, repeated selections and vertex frames when smaller."""
    if len(geometry) != 3:
        return geometry
    pieces, frames, ir = geometry
    plain_len = len(json.dumps(geometry, ensure_ascii=False, separators=(",", ":")))
    try:
        best = geometry_pool.encode_pool(pieces, frames, ir)
    except (TypeError, ValueError):
        return geometry
    if isinstance(ir, dict) and isinstance(ir.get("track"), list):
        def attempt(selections, vertices):
            ir_copy = dict(ir)
            ir_copy["track"] = [list(pose) if isinstance(pose, list) else pose
                                for pose in ir["track"]]
            changed = False
            if selections and geometry_pool.compact_selection_pool(ir_copy):
                changed = True
            if vertices and geometry_pool.compact_vertex_pool(ir_copy):
                changed = True
            if not changed:
                return None
            try:
                return geometry_pool.encode_pool(pieces, frames, ir_copy)
            except (TypeError, ValueError):
                return None

        for selections, vertices in ((True, False), (False, True), (True, True)):
            packed = attempt(selections, vertices)
            if packed is not None and len(packed) < len(best):
                best = packed
    if len(best) >= plain_len:
        return geometry
    return json.loads(best)


def derive_split(course_id, html_text, source_bytes, viewer_base="../_viewer"):
    """Compile a published monolithic viewer into latest-player shell + versioned lesson data."""
    compiled = compile_course_steps(source_bytes, course_id)
    data = extract_legacy_data(html_text, compiled["steps"])
    if compiled["chapters"] != data["chapters"]:
        raise ValueError("published chapter titles do not match the supplied course source")
    data["geometry"] = _pack_geometry(data["geometry"])
    if compiled.get("materials"):
        data["materials"] = compiled["materials"]
    try:
        source = json.loads(source_bytes.decode("utf-8-sig"))
        data["contract"] = expect_contract.export_contract(source.get("chapters") or [])
    except (UnicodeDecodeError, ValueError, TypeError):
        data.pop("contract", None)
    validate_lesson_data(data)
    bundle = player_assets()
    return {
        "data": data,
        "page": split_document(data, f"{viewer_base.rstrip('/')}/{bundle['fingerprint']}"),
        "data_js": viewer_shell.lesson_data_js(data),
        **bundle,
    }


_COMPILE_CODE = r'''
import json, sys
sys.path.insert(0, sys.argv[2])
sys.argv = ["scene.py", sys.argv[1]]
import scene
print(json.dumps({
    "chapters": [row["title"] for row in scene.R],
    "steps": [{"chapter": step["chapter"], "title": step["title"],
               "keys": step["keys"], "hints": step["hints"], "op":step["op"],"args":step["args"],
               "narration": step["narration"],
               **({"material": step["material"]} if step.get("material") else {})}
              for step in scene.S],
    "materials": [m for m in scene.L.get("materials", []) if isinstance(m, dict)],
}, ensure_ascii=False))
'''


def compile_course_steps(course_bytes, course_id, engine_dir=None):
    """Compile keys/hints from a historical course JSON without Blender (pure scene table)."""
    engine_dir = Path(engine_dir) if engine_dir else Path(__file__).parent
    with tempfile.TemporaryDirectory(prefix="split-course-") as temp:
        root = Path(temp)
        source = root / f"{course_id}.json"
        source.write_bytes(course_bytes)
        proc = subprocess.run(
            [sys.executable, "-c", _COMPILE_CODE, str(source), str(engine_dir)],
            cwd=root, capture_output=True, text=True, timeout=60,
        )
        if proc.returncode != 0:
            raise ValueError("could not compile course control table: " +
                             (proc.stderr or proc.stdout).strip().splitlines()[-1])
        return json.loads(proc.stdout)
