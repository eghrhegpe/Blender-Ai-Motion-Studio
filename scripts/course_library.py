"""Generate a portable, local index of versioned Motion Studio release folders."""
import argparse
from collections import defaultdict
from html import escape
import json
import math
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import quote

import course_catalog

ROOT = Path(__file__).resolve().parents[1]
RELEASE = re.compile(r"(?P<course>[A-Za-z0-9][A-Za-z0-9-]*)-V(?P<version>[0-9]+(?:\.[0-9]+)*)")
MARKER = "<!-- Motion Studio course_library.py -->"
FILES = (
    ("index.html", "打开跟练"),
    ("{package}", "离线 ZIP"),
    ("lesson.mp4", "观看成片"),
    ("model.blend", "Blender 模型"),
    ("replay.py", "独立重放"),
    ("silent.mp4", "静音成片"),
    ("share/full.webp", "整课 WebP"),
    ("share/full.gif", "整课 GIF"),
    ("share/vertical/full.mp4", "整课竖屏"),
    ("SHA256SUMS.txt", "校验清单"),
)


def local_file(folder, relative):
    path = folder
    for part in relative.split("/"):
        path /= part
        if path.is_symlink():
            return False
    return path.is_file()


def release_entry(folder, version):
    """Structured facts for one release folder; release_row() and site_build.py share this."""
    package = folder.name + "-offline.zip"
    found = {path.format(package=package): label for path, label in FILES
             if local_file(folder, path.format(package=package))}
    if not {"index.html", "lesson.mp4", package} <= found.keys():
        status = "文件不齐"
    elif local_file(folder, "build-inputs.json"):
        try:
            receipt = json.loads((folder / "build-inputs.json").read_text(encoding="utf-8"))
            if receipt["schema"] != 1 or not isinstance(receipt["artifacts"], dict):
                raise ValueError("unsupported receipt")
            if not {"model.blend", "replay.py", "index.html", "lesson.mp4"} <= receipt["artifacts"].keys():
                raise ValueError("incomplete receipt")
            if not {"model.blend", "replay.py"} <= found.keys() or not local_file(folder, "replay.json"):
                status = "文件不齐"
            else:
                status = "附构建回执 · 未重验"
        except (OSError, UnicodeError, ValueError, TypeError, KeyError):
            status = "构建回执无法识别"
    else:
        status = "旧版或未附构建回执"
    return {"folder": folder.name, "version": version, "status": status, "files": found}


def release_row(folder, version):
    entry = release_entry(folder, version)
    links = " ".join(f'<a href="{quote(entry["folder"])}/{quote(p)}">{label}</a>'
                     for p, label in entry["files"].items())
    return f'<li><strong>V{version}</strong> <small>{entry["status"]}</small><nav>{links}</nav></li>'


CATALOG = course_catalog.CATALOG
SELECTION_FILE = "selection.json"
JUDGMENT_FILE = "judgment.json"
UNCATEGORIZED = ("uncategorized", "未分类", "")


def load_catalog(courses, extra=()):
    """Read optional category metadata; missing or broken files fall back to 未分类."""
    data = course_catalog.read(courses, extra=extra)
    try:
        if data.get("schema") not in (1, 2):
            raise ValueError("unsupported catalog schema")
        categories = []
        for item in data["categories"]:
            cid, title, description = item["id"], item["title"], item.get("description", "")
            if not (isinstance(cid, str) and cid and isinstance(title, str) and title.strip()):
                raise ValueError("invalid category")
            if not isinstance(description, str) or any(cid == known[0] for known in categories):
                raise ValueError("invalid category description or duplicate id")
            categories.append((cid, title, description))
        valid = {cid for cid, _, _ in categories}
        assignments, displays, metas = {}, {}, {}
        statuses = {"formal": 0, "baseline": 1, "experiment": 2}
        for course, entry in data["courses"].items():
            if entry["category"] not in valid:
                raise ValueError("unknown category")
            assignments[course] = entry["category"]
            display = entry.get("display")
            if isinstance(display, str) and display.strip():
                displays[course] = display.strip()
            status = entry.get("status", "formal")
            if status not in statuses:
                raise ValueError("unknown course status")
            meta = {"status": status, "rank": statuses[status], "hidden": False, "superseded_by": ""}
            if "subtitle" in entry:
                subtitle = entry["subtitle"]
                if not isinstance(subtitle, str) or not subtitle.strip():
                    raise ValueError("invalid course subtitle")
                meta["subtitle"] = subtitle.strip()
            if "closing" in entry:
                closing = entry["closing"]
                if not isinstance(closing, str) or not closing.strip():
                    raise ValueError("invalid course closing display")
                meta["closing"] = closing.strip()
            hidden = entry.get("hidden", False)
            if not isinstance(hidden, bool):
                raise ValueError("invalid hidden flag")
            meta["hidden"] = hidden
            superseded = entry.get("superseded_by")
            if superseded is not None:
                if not isinstance(superseded, str) or not superseded.strip():
                    raise ValueError("invalid superseded_by")
                meta["superseded_by"] = superseded.strip()
            # A baseline superseded by another course is a comparison artefact, not a
            # course of its own: keep its page readable but stop it from taking a
            # catalog card next to the version it was superseded by.
            if status == "baseline" and not meta["superseded_by"]:
                raise ValueError("baseline course must name superseded_by")
            meta["archived"] = status == "baseline" and bool(meta["superseded_by"])
            metas[course] = meta
        return categories, assignments, displays, metas
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError):
        return [], {}, {}, {}


def status_label(meta):
    """Learner-facing note for a course that is not the formal version."""
    status = meta.get("status", "formal")
    if status == "formal":
        return ""
    label = "对照基线" if status == "baseline" else "实验版"
    if meta.get("superseded_by"):
        label += f" · 已由 {meta['superseded_by']} 取代"
    return label


def difficulty(load):
    """Tier by practice load (steps + typed numeric characters), not step count alone."""
    if load <= 100:
        return "入门"
    if load <= 200:
        return "进阶"
    return "挑战"


NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def numeric_input_chars(lesson):
    """Count characters typed for numeric arguments (e.g. 0.4398 -> 6)."""
    total = 0
    chapters = lesson.get("chapters") if isinstance(lesson, dict) else None
    if not isinstance(chapters, list):
        return 0
    for chapter in chapters:
        steps = chapter.get("steps") if isinstance(chapter, dict) else None
        if not isinstance(steps, list):
            continue
        for step in steps:
            if not isinstance(step, dict):
                continue
            parts = str(step.get("cmd", "")).split()[1:]
            total += sum(len(part) for part in parts if NUMBER.fullmatch(part))
    return total


def source_meta(path):
    """Return (title, steps, practice load = steps + typed numeric characters)."""
    title, steps, load = path.stem, 0, 0
    try:
        lesson = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return title, steps, load
    if not isinstance(lesson, dict):
        return title, steps, load
    if isinstance(lesson.get("title"), str) and lesson["title"].strip():
        title = lesson["title"]
    if lesson.get("kind") == "procedural":
        # These are recorded build events, not manual keypress training load.
        return title, int(lesson.get("source", {}).get("steps", 0)), 0
    chapters = lesson.get("chapters")
    if isinstance(chapters, list):
        steps = sum(len(chapter["steps"]) for chapter in chapters
                    if isinstance(chapter, dict) and isinstance(chapter.get("steps"), list))
    load = steps + numeric_input_chars(lesson)
    return title, steps, load


def selection_stats(lesson):
    """Practice-load numbers derived from one lesson source (never hand-copied).

    steps / numeric chars share the same definitions as source_meta;
    manual picks are VERT steps and their expected vertex-target counts.
    """
    steps = []
    chapters = lesson.get("chapters") if isinstance(lesson, dict) else None
    for chapter in chapters if isinstance(chapters, list) else ():
        if isinstance(chapter, dict) and isinstance(chapter.get("steps"), list):
            steps += [step for step in chapter["steps"] if isinstance(step, dict)]
    vert = [step for step in steps if str(step.get("cmd", "")).split()[:1] == ["VERT"]]
    targets = 0
    for step in vert:
        expect = step.get("expect")
        if isinstance(expect, dict) and isinstance(expect.get("verts"), int) and not isinstance(expect["verts"], bool):
            targets += expect["verts"]
    numeric = numeric_input_chars(lesson)
    return {"steps": len(steps), "numeric_chars": numeric, "load": len(steps) + numeric,
            "vert_steps": len(vert), "vert_targets": targets}


def _selection_text(value):
    return isinstance(value, str) and bool(value.strip())


def load_selection(courses_dir, cid):
    """Read and shape-check ``courses/<cid>/selection.json``; None when the file is absent.

    Optional method-selection teaching lives beside the lesson source so the lesson
    JSON (and the built video / offline receipts derived from it) stay untouched.
    Raises ValueError on a malformed file: a broken teaching source must not vanish
    silently from the learner-facing page.
    """
    path = Path(courses_dir) / cid / SELECTION_FILE
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1 or data.get("course") != cid:
        raise ValueError("selection.json: schema must be 1 and course must match its folder")
    if not _selection_text(data.get("title")) or not _selection_text(data.get("lead")):
        raise ValueError("selection.json: title and lead are required")
    if not _selection_text(data.get("entry")) or not _selection_text(data.get("combine")):
        raise ValueError("selection.json: entry (index label) and combine (non-exclusive note) are required")
    methods = data.get("methods")
    if not isinstance(methods, list) or not methods:
        raise ValueError("selection.json: methods must be a non-empty list")
    ids = []
    for method in methods:
        if not isinstance(method, dict) or not all(_selection_text(method.get(k)) for k in ("id", "name", "verdict", "check")):
            raise ValueError("selection.json: each method needs id, name, verdict and check")
        for field in ("when", "avoid"):
            items = method.get(field)
            if not (isinstance(items, list) and items and all(_selection_text(x) for x in items)):
                raise ValueError(f"selection.json: method {method['id']} needs non-empty {field} items")
        if "course" in method and method["course"] is not None and not _selection_text(method["course"]):
            raise ValueError(f"selection.json: method {method['id']} course must be null or a course id")
        if "recommended" in method and not isinstance(method["recommended"], bool):
            raise ValueError(f"selection.json: method {method['id']} recommended must be a boolean")
        ids.append(method["id"])
    if len(set(ids)) != len(ids):
        raise ValueError("selection.json: duplicate method id")
    recommended = [method for method in methods if method.get("recommended") is True]
    if len(recommended) != 1 or recommended[0].get("course") != cid:
        raise ValueError("selection.json: exactly one recommended method must point at this course")
    decisions = data.get("decisions")
    if not isinstance(decisions, list) or not decisions:
        raise ValueError("selection.json: decisions must be a non-empty list")
    for row in decisions:
        if not isinstance(row, dict) or not _selection_text(row.get("question")) or not _selection_text(row.get("then")) \
                or row.get("method") not in ids:
            raise ValueError("selection.json: each decision needs question, then and a known method id")
    return data


def judgment_coverage(lesson, judgment):
    """How many lesson chapters carry a judgment card (the expert-layer coverage number)."""
    chapters = lesson.get("chapters") if isinstance(lesson, dict) else None
    chapters = chapters if isinstance(chapters, list) else []
    if not isinstance(judgment, dict):
        return {"chapters": len(chapters), "cards": 0, "covered": 0, "coverage": 0.0,
                "mutants": 0}
    total = len(chapters)
    covered = {card["chapter"] for card in judgment["cards"] if 1 <= card["chapter"] <= total}
    mutants = {failure["mutant"] for card in judgment["cards"] for failure in card["failures"]}
    return {"chapters": total, "cards": len(judgment["cards"]), "covered": len(covered),
            "coverage": round(len(covered) / total, 4) if total else 0.0, "mutants": len(mutants)}


def _axis_name(value, where):
    if value not in ("X", "Y", "Z"):
        raise ValueError(f"judgment.json: {where} must be X, Y or Z")


def _positive(value, where):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not value > 0:
        raise ValueError(f"judgment.json: {where} must be a positive finite number")


def _positive_int(value, where):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"judgment.json: {where} must be a positive integer")


def _axis_map(value, where):
    if not isinstance(value, dict) or not value or set(value) - {"X", "Y", "Z"}:
        raise ValueError(f"judgment.json: {where} must map X/Y/Z to numbers")
    for axis, number in value.items():
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
            raise ValueError(f"judgment.json: {where}.{axis} must be a finite number")


def _load_probes(probes):
    """Shape-check the shared probe table (keys mirror scripts/loop_probe.py)."""
    if not isinstance(probes, dict) or not probes:
        raise ValueError("judgment.json: probes must be a non-empty object")
    for pid, probe in probes.items():
        where = f"probe {pid}"
        if not isinstance(pid, str) or not pid or not isinstance(probe, dict):
            raise ValueError("judgment.json: each probe needs an id and an object")
        allowed = {"after_chapter", "object", "components", "seam", "loops", "waist", "thickness"}
        if set(probe) - allowed:
            raise ValueError(f"judgment.json: {where} has unsupported fields {sorted(set(probe) - allowed)}")
        _positive_int(probe.get("after_chapter"), f"{where}.after_chapter")
        if not _selection_text(probe.get("object")):
            raise ValueError(f"judgment.json: {where}.object must be text")
        kinds = [k for k in ("components", "seam", "loops", "waist", "thickness") if k in probe]
        if not kinds:
            raise ValueError(f"judgment.json: {where} needs at least one check (components/seam/loops/waist/thickness)")
        if "components" in probe:
            _positive_int(probe["components"], f"{where}.components")
        if "seam" in probe:
            seam = probe["seam"]
            if not isinstance(seam, dict) or set(seam) - {"axis", "band", "min", "max"} or "axis" not in seam or "band" not in seam:
                raise ValueError(f"judgment.json: {where}.seam needs axis, band and optional min/max")
            _axis_name(seam["axis"], f"{where}.seam.axis")
            _positive(seam["band"], f"{where}.seam.band")
            for key in ("min", "max"):
                if key in seam:
                    if isinstance(seam[key], bool) or not isinstance(seam[key], int) or seam[key] < 0:
                        raise ValueError(f"judgment.json: {where}.seam.{key} must be a non-negative integer")
            if "min" in seam and "max" in seam and seam["min"] > seam["max"]:
                raise ValueError(f"judgment.json: {where}.seam.min must not exceed max")
        if "loops" in probe:
            loops = probe["loops"]
            if not isinstance(loops, list) or not loops:
                raise ValueError(f"judgment.json: {where}.loops must be a non-empty list")
            names = set()
            for sig in loops:
                if not isinstance(sig, dict) or set(sig) - {"name", "edges", "count", "span", "center", "tol",
                                                              "normal", "twist"}:
                    raise ValueError(f"judgment.json: {where}.loops has invalid fields")
                if not _selection_text(sig.get("name")) or sig["name"] in names:
                    raise ValueError(f"judgment.json: {where}.loops needs unique non-empty names")
                names.add(sig["name"])
                if isinstance(sig.get("edges"), bool) or not isinstance(sig.get("edges"), int) or sig["edges"] < 3:
                    raise ValueError(f"judgment.json: {where}.loops[{sig['name']}].edges must be an integer >= 3")
                if "count" in sig:
                    _positive_int(sig["count"], f"{where}.loops[{sig['name']}].count")
                if "span" not in sig:
                    raise ValueError(f"judgment.json: {where}.loops[{sig['name']}] needs a span object")
                _axis_map(sig["span"], f"{where}.loops[{sig['name']}].span")
                if "center" in sig:
                    _axis_map(sig["center"], f"{where}.loops[{sig['name']}].center")
                _positive(sig.get("tol"), f"{where}.loops[{sig['name']}].tol")
                if "normal" in sig:
                    normal = sig["normal"]
                    if not isinstance(normal, dict) or set(normal) - {"X", "Y", "Z", "tol"} \
                            or not (set(normal) & {"X", "Y", "Z"}) or "tol" not in normal:
                        raise ValueError(f"judgment.json: {where}.loops[{sig['name']}].normal needs X/Y/Z and tol")
                    for axis in ("X", "Y", "Z"):
                        if axis in normal:
                            number = normal[axis]
                            if isinstance(number, bool) or not isinstance(number, (int, float)) \
                                    or not math.isfinite(number) or abs(number) > 1.0 + 1e-9:
                                raise ValueError(f"judgment.json: {where}.loops[{sig['name']}].normal.{axis} "
                                                 "must be a finite unit-vector component")
                    _positive(normal["tol"], f"{where}.loops[{sig['name']}].normal.tol")
                if "twist" in sig:
                    twist = sig["twist"]
                    if not isinstance(twist, dict) or set(twist) != {"ref", "deg", "tol"}:
                        raise ValueError(f"judgment.json: {where}.loops[{sig['name']}].twist needs ref, deg and tol")
                    _axis_name(twist["ref"], f"{where}.loops[{sig['name']}].twist.ref")
                    if isinstance(twist["deg"], bool) or not isinstance(twist["deg"], (int, float)) \
                            or not math.isfinite(twist["deg"]):
                        raise ValueError(f"judgment.json: {where}.loops[{sig['name']}].twist.deg must be finite")
                    _positive(twist["tol"], f"{where}.loops[{sig['name']}].twist.tol")
        if "waist" in probe:
            waist = probe["waist"]
            if not isinstance(waist, dict) or set(waist) != {"across", "band", "hem_below", "along", "ratio", "tol"}:
                raise ValueError(f"judgment.json: {where}.waist needs across, band, hem_below, along, ratio and tol")
            _axis_name(waist["across"], f"{where}.waist.across")
            _axis_name(waist["along"], f"{where}.waist.along")
            if waist["across"] == waist["along"]:
                raise ValueError(f"judgment.json: {where}.waist across and along must differ")
            band = waist["band"]
            if not (isinstance(band, list) and len(band) == 2
                    and all(not isinstance(x, bool) and isinstance(x, (int, float)) and math.isfinite(x) for x in band)
                    and band[0] < band[1]):
                raise ValueError(f"judgment.json: {where}.waist.band must be [low, high] with low < high")
            if isinstance(waist["hem_below"], bool) or not isinstance(waist["hem_below"], (int, float)) \
                    or not math.isfinite(waist["hem_below"]):
                raise ValueError(f"judgment.json: {where}.waist.hem_below must be a finite number")
            _positive(waist["ratio"], f"{where}.waist.ratio")
            _positive(waist["tol"], f"{where}.waist.tol")
        if "thickness" in probe:
            th = probe["thickness"]
            if not isinstance(th, dict) or set(th) != {"reference_after_chapter", "median", "tol"}:
                raise ValueError(f"judgment.json: {where}.thickness needs reference_after_chapter, median and tol")
            _positive_int(th["reference_after_chapter"], f"{where}.thickness.reference_after_chapter")
            if th["reference_after_chapter"] >= probe["after_chapter"]:
                raise ValueError(f"judgment.json: {where}.thickness.reference_after_chapter must precede after_chapter")
            _positive(th["median"], f"{where}.thickness.median")
            _positive(th["tol"], f"{where}.thickness.tol")
    return probes


def load_judgment(courses_dir, cid):
    """Read and shape-check ``courses/<cid>/judgment.json``; None when the file is absent.

    Judgment cards are the expert layer beside the lesson source: for a chapter they
    record the precondition gate, the observable signals, the decision (plus rejected
    alternatives) and the failure -> diagnosis -> repair rows. Each failure names a
    negative mutant that ``scripts/judgment_gate.py`` must catch; each card may point
    at a shared probe in ``probes`` (boundary-loop signatures, connected components,
    seam density, waist ratio, shell thickness — see ``scripts/loop_probe.py``).
    Optional: a course without the file stays unchanged; a malformed file raises ValueError.
    """
    path = Path(courses_dir) / cid / JUDGMENT_FILE
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1 or data.get("course") != cid:
        raise ValueError("judgment.json: schema must be 1 and course must match its folder")
    if not _selection_text(data.get("title")) or not _selection_text(data.get("lead")):
        raise ValueError("judgment.json: title and lead are required")
    probes = _load_probes(data.get("probes"))

    def text_list(value, where):
        if not (isinstance(value, list) and value and all(_selection_text(x) for x in value)):
            raise ValueError(f"judgment.json: {where} must be a non-empty list of text items")

    cards = data.get("cards")
    if not isinstance(cards, list) or not cards:
        raise ValueError("judgment.json: cards must be a non-empty list")
    ids, chapters, used_probes = set(), set(), set()
    for card in cards:
        if not isinstance(card, dict) or not all(_selection_text(card.get(k)) for k in ("id", "chapter_title")):
            raise ValueError("judgment.json: each card needs id and chapter_title")
        where = f"card {card['id']}"
        if card["id"] in ids:
            raise ValueError("judgment.json: duplicate card id")
        ids.add(card["id"])
        chapter = card.get("chapter")
        if isinstance(chapter, bool) or not isinstance(chapter, int) or chapter < 1:
            raise ValueError(f"judgment.json: {where} chapter must be a positive integer")
        if chapter in chapters:
            raise ValueError(f"judgment.json: chapter {chapter} has more than one card")
        chapters.add(chapter)
        for field in ("gate", "signal", "transfer"):
            text_list(card.get(field), f"{where} {field}")
        decisions = card.get("decisions")
        if not isinstance(decisions, list) or not decisions:
            raise ValueError(f"judgment.json: {where} needs non-empty decisions")
        for row in decisions:
            if not isinstance(row, dict) or not all(_selection_text(row.get(k)) for k in ("if", "then", "why")):
                raise ValueError(f"judgment.json: {where} each decision needs if, then and why")
        alternatives = card.get("alternatives")
        if not isinstance(alternatives, list) or not alternatives:
            raise ValueError(f"judgment.json: {where} needs non-empty alternatives")
        for row in alternatives:
            if not isinstance(row, dict) or not all(_selection_text(row.get(k)) for k in ("alternative", "rejected")):
                raise ValueError(f"judgment.json: {where} each alternative needs alternative and rejected")
        failures = card.get("failures")
        if not isinstance(failures, list) or not failures:
            raise ValueError(f"judgment.json: {where} needs non-empty failures")
        seen_mutants = set()
        for row in failures:
            if not isinstance(row, dict) or not all(_selection_text(row.get(k)) for k in ("mutant", "symptom", "diagnose", "repair")):
                raise ValueError(f"judgment.json: {where} each failure needs mutant, symptom, diagnose and repair")
            if row["mutant"] in seen_mutants:
                raise ValueError(f"judgment.json: {where} duplicate mutant {row['mutant']}")
            seen_mutants.add(row["mutant"])
        if "probe" in card:
            if not isinstance(card["probe"], str) or card["probe"] not in probes:
                raise ValueError(f"judgment.json: {where} probe must name a probe in probes")
            used_probes.add(card["probe"])
    unreferenced = sorted(set(probes) - used_probes)
    if unreferenced:
        raise ValueError("judgment.json: probe(s) not referenced by any card: " + ", ".join(unreferenced))
    return data


def resolved_selection(courses_dir, cid, displays=None, metas=None):
    """Selection source plus stats / display names derived from the course files.

    Every number is recomputed here from the referenced course JSON
    (``selection_stats``); the selection source itself never carries counts, so it
    cannot drift from the lesson files. Returns None when the course has no
    selection.json. Raises if a referenced course source is missing or malformed.
    """
    selection = load_selection(courses_dir, cid)
    if selection is None:
        return None
    displays = displays or {}
    metas = metas or {}
    courses_dir = Path(courses_dir)
    resolved = dict(selection)
    rows = []
    for method in selection["methods"]:
        row = dict(method)
        target = method.get("course")
        if target:
            path = courses_dir / target / f"{target}.json"
            lesson = json.loads(path.read_text(encoding="utf-8"))
            row["stats"] = selection_stats(lesson)
            title = lesson.get("title")
            row["display"] = displays.get(target) or (title.strip() if isinstance(title, str) and title.strip() else target)
            row["visible"] = not metas.get(target, {}).get("hidden", False) and not metas.get(target, {}).get("archived", False)
        rows.append(row)
    resolved["methods"] = rows
    return resolved


def selection_contrast(resolved):
    """Recommended method vs the first repository-backed alternative (for entry cards)."""
    methods = resolved.get("methods") if isinstance(resolved, dict) else None
    if not isinstance(methods, list):
        return None
    recommended = next((m for m in methods if m.get("recommended") is True), None)
    alternative = next((m for m in methods
                        if m.get("course") and m.get("recommended") is not True and isinstance(m.get("stats"), dict)), None)
    if recommended is None or alternative is None or not isinstance(recommended.get("stats"), dict):
        return None
    return {"recommended": recommended, "alternative": alternative}


def contrast_sentence(contrast):
    """Plain-text 'A 49 步 · 手动选点 2 步 6 点；B 64 步 · 手动选点 9 步 44 点' phrase."""
    if not contrast:
        return ""
    bits = []
    for method in (contrast["recommended"], contrast["alternative"]):
        stats = method["stats"]
        bits.append(f'{method["name"]} {stats["steps"]} 步 · 手动选点 {stats["vert_steps"]} 步 {stats["vert_targets"]} 点')
    return "；".join(bits)


def release_folders(dest):
    """Map course id -> [(version key, version, folder)] sorted newest first."""
    versions = defaultdict(list)
    for folder in dest.iterdir() if dest.is_dir() else ():
        match = RELEASE.fullmatch(folder.name)
        if not match or folder.is_symlink() or not folder.is_dir():
            continue
        course, version = match.group("course", "version")
        versions[course].append((tuple(map(int, version.split("."))), version, folder))
    return {course: sorted(rows, reverse=True) for course, rows in versions.items()}


def render(courses, dest):
    catalog, categories_of, displays, metas = load_catalog(courses)
    sources = {}
    procedural_courses = set()
    for path in course_catalog.source_paths(courses):
        sources[path.stem] = source_meta(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            data = {}
        if isinstance(data, dict) and data.get("kind") == "procedural":
            procedural_courses.add(path.stem)
    versions = release_folders(dest)

    grouped = defaultdict(list)
    for course in sources.keys() | versions.keys():
        meta = metas.get(course, {"status": "formal", "rank": 0, "hidden": False,
                                  "superseded_by": "", "archived": False})
        # This local library page inventories files, so comparison versions stay listed
        # with their status label; only the learner-facing catalog drops them.
        if meta["hidden"]:
            continue
        rows = [release_row(folder, ver) for _, ver, folder in versions.get(course, ())]
        body = f"<ul>{''.join(rows)}</ul>" if rows else "<p>尚无本地发布包，可从课程源构建。</p>"
        origin = "有课程源" if course in sources else "仅本地存档"
        title, steps, load = sources.get(course, (course, 0, 0))
        title = displays.get(course, title)
        bits = [course]
        if course in procedural_courses:
            bits += [f"{steps} 个记录事件", "程序化回放（非按键跟练）"]
        elif steps:
            bits += [difficulty(load), f"{steps} 步", f"操作量 {load}"]
        note = status_label(meta)
        if note:
            bits.append(note)
        bits.append(origin)
        grouped[categories_of.get(course, UNCATEGORIZED[0])].append(
            (steps, meta["rank"], load, course, f'<article><small>{escape(" · ".join(bits))}</small>'
                                               f'<h2>{escape(title)}</h2>{body}</article>'))
    sections = []
    for cid, title, description in [*catalog, UNCATEGORIZED]:
        items = grouped.get(cid)
        if not items:
            continue
        cards = "".join(card for *_, card in sorted(items, key=lambda item: (item[0] == 0, item[1], item[2], item[3])))
        intro = f"<p>{escape(description)}</p>" if description else ""
        sections.append(f'<section class="group"><h2>{escape(title)} <small>{len(items)} 门</small></h2>'
                        f'{intro}{cards}</section>')
    content = "".join(sections) or "<p>没有找到课程源或本地发布包。</p>"
    return f'''<!doctype html>
{MARKER}
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>课程库 · Motion Studio</title>
<style>
:root{{color-scheme:dark;background:#10171e;color:#e9f2f4;font:16px/1.55 system-ui,sans-serif}}
body{{margin:0;padding:clamp(1rem,5vw,4rem)}}main{{max-width:64rem;margin:auto}}
article{{border:1px solid #32434c;background:#17222a;border-radius:1rem;padding:1.1rem;margin-bottom:1rem}}
h1,h2,p{{margin:.3rem 0 .6rem}}small{{color:#a7b8c1}}
ul{{list-style:none;padding:0;margin:0}}li{{border-top:1px solid #32434c;padding:.65rem 0}}
nav{{display:flex;flex-wrap:wrap;gap:.45rem .8rem;margin-top:.4rem}}a{{color:#8ce4db}}a:focus-visible{{outline:2px solid currentColor}}
.group{{margin-bottom:2rem}}.group>h2{{font-size:1.35rem;margin:1.6rem 0 .2rem}}.group>h2 small{{font-weight:normal}}.group>p{{color:#a7b8c1;margin:0 0 .8rem}}
</style>
<main><header><small>MOTION STUDIO / BLENDER</small><h1>本地课程库</h1>
<p>按题材分组、组内按操作量从少到多排列（操作量 = 步数 + 数值输入字符数：≤100 入门、≤200 进阶、&gt;200 挑战），找跟练页、可编辑模型和离线包。这里只检查文件是否在本地，不验证内容或来源。</p></header>
{content}</main></html>
'''


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--courses", type=Path, default=ROOT / "courses")
    cli.add_argument("--dest", type=Path, default=ROOT / "releases",
                     help="The same directory passed to studio.py pack --dest.")
    options = cli.parse_args()
    target = options.dest / "index.html"
    if not options.courses.is_dir():
        cli.error("Course source directory does not exist")
    if target.is_symlink() or (target.exists() and MARKER not in target.read_text(encoding="utf-8")[:120]):
        cli.error("Refusing to replace an index.html not written by course_library.py")
    html = render(options.courses, options.dest)
    options.dest.mkdir(parents=True, exist_ok=True)
    file = NamedTemporaryFile("w", encoding="utf-8", errors="backslashreplace",
                              dir=options.dest, delete=False)
    stage = Path(file.name)
    try:
        with file:
            file.write(html)
        stage.replace(target)
    finally:
        stage.unlink(missing_ok=True)
    print(target)


if __name__ == "__main__":
    main()
