"""One course-local metadata owner; schema 2 fails closed on invalid inventory.

Formal builds read ``courses/manifest.json`` so untracked experiment folders in a
developer workspace cannot silently enter release output or generated docs.  An
explicit ``extra`` list (CLI ``--extra-course``) opts experiment courses in for
one invocation; repositories without a manifest keep the legacy glob behavior
for small synthetic fixtures.
"""
import json
import os
from pathlib import Path
import re

CATALOG = "catalog.json"
ENTRY = "catalog-entry.json"
MANIFEST = "manifest.json"
EXTRA_ENV = "MOTION_STUDIO_EXTRA_COURSES"
ID = re.compile(r"[a-z0-9][a-z0-9_-]*")


def _strict_object(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError(f"duplicate JSON property {key!r}")
        data[key] = value
    return data


def _strict_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_strict_object)
    except (OSError, ValueError, UnicodeError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def _extras(extra):
    """Normalize an explicit opt-in list (or CLI/env string) into unique course ids."""
    if extra is None:
        raw = os.environ.get(EXTRA_ENV, "")
        items = [part for part in re.split(r"[\s,]+", raw) if part]
    elif isinstance(extra, str):
        items = [part for part in re.split(r"[\s,]+", extra) if part]
    else:
        items = list(extra)
    out = []
    for item in items:
        if not isinstance(item, str) or not ID.fullmatch(item):
            raise ValueError(f"invalid extra course id: {item!r}")
        if item not in out:
            out.append(item)
    return tuple(out)


def manifest_ids(courses):
    """Return the explicit course-id order, or ``None`` when no manifest exists."""
    courses = Path(courses)
    path = courses / MANIFEST
    if not path.exists() and not path.is_symlink():
        return None
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"{path}: invalid course manifest")
    data = _strict_json(path)
    if (not isinstance(data, dict) or type(data.get("schema")) is not int
            or set(data) != {"schema", "courses"} or data["schema"] != 1
            or not isinstance(data["courses"], list)):
        raise ValueError(f"{path}: invalid course manifest")
    ids = []
    for cid in data["courses"]:
        if not isinstance(cid, str) or not ID.fullmatch(cid) or cid in ids:
            raise ValueError(f"{path}: invalid or duplicate course id {cid!r}")
        ids.append(cid)
    if not ids:
        raise ValueError(f"{path}: course manifest is empty")
    return tuple(ids)


def selected_ids(courses, extra=()):
    """Course ids a formal command should consume, including explicit extras."""
    courses = Path(courses)
    manifest = manifest_ids(courses)
    selected = _extras(extra)
    if manifest is None:
        out = [p.stem for p in source_paths(courses)]
    else:
        out = list(manifest)
    for cid in selected:
        if cid not in out:
            out.append(cid)
    return tuple(out)


def source_paths(courses, extra=()):
    """One canonical source per selected course; variant/manifests are not sources."""
    courses = Path(courses)
    manifest = manifest_ids(courses)
    if manifest is None:
        paths = tuple(p for p in sorted(courses.glob("*/*.json"))
                      if p.stem == p.parent.name and p.is_file()
                      and not p.is_symlink() and not p.parent.is_symlink())
    else:
        paths = []
        for cid in selected_ids(courses, extra):
            path = courses / cid / f"{cid}.json"
            if not path.is_file() or path.is_symlink() or path.parent.is_symlink():
                raise ValueError(f"{courses / MANIFEST}: missing course source for {cid!r}")
            paths.append(path)
        return tuple(paths)
    extras = _extras(extra)
    if extras:
        by_id = {p.parent.name: p for p in paths}
        for cid in extras:
            if cid in by_id:
                continue
            path = courses / cid / f"{cid}.json"
            if not path.is_file() or path.is_symlink() or path.parent.is_symlink():
                raise ValueError(f"missing extra course source for {cid!r}")
            paths.append(path)
        paths = tuple(sorted(paths, key=lambda p: p.parent.name))
    return paths


def read(courses, extra=()):
    courses = Path(courses)
    path = courses / CATALOG
    manifest = manifest_ids(courses)
    all_ids = set(selected_ids(courses, extra)) if manifest is not None else {
        p.parent.name for p in source_paths(courses, extra)}
    entries = sorted(entry for entry in courses.glob(f"*/{ENTRY}")
                     if entry.parent.name in all_ids)
    try:
        legacy = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError) as exc:
        if entries:
            raise ValueError(f"{path}: course sidecars require a valid schema-2 catalog") from exc
        return {}
    if not (isinstance(legacy, dict) and legacy.get("schema") == 2):
        if entries:
            raise ValueError(f"{path}: mixed or unsupported catalog ownership")
        return legacy if isinstance(legacy, dict) else {}
    data = _strict_json(path)
    cats = data.get("categories")
    if (path.is_symlink() or courses.is_symlink() or type(data.get("schema")) is not int
            or set(data) != {"schema", "categories"} or not isinstance(cats, list)):
        raise ValueError(f"{path}: schema 2 owns categories only")
    valid = set()
    for cat in cats:
        if not isinstance(cat, dict):
            raise ValueError(f"{path}: invalid category")
        cid, title, description = cat.get("id"), cat.get("title"), cat.get("description", "")
        if (not isinstance(cid, str) or not cid or cid in valid or not isinstance(title, str)
                or not title.strip() or not isinstance(description, str)):
            raise ValueError(f"{path}: invalid or duplicate category {cid!r}")
        valid.add(cid)
    ids = all_ids
    # Manifest courses must have sidecars; explicitly opted-in experiment courses
    # may be bare sources and fall into 未分类 without breaking the formal catalog.
    required = ({courses / cid / ENTRY for cid in manifest_ids(courses)}
                if manifest is not None else {courses / cid / ENTRY for cid in ids})
    entry_set = set(entries)
    if not required <= entry_set:
        missing = sorted(str(p) for p in required - entry_set)
        raise ValueError(f"{path}: invalid sidecar inventory; missing={missing}; unexpected=[]")
    rows = {}
    for entry in entries:
        cid = entry.parent.name
        if not ID.fullmatch(cid) or entry.is_symlink() or entry.parent.is_symlink():
            raise ValueError(f"{entry}: invalid sidecar path")
        row = _strict_json(entry)
        if (not isinstance(row, dict) or not {"category", "status", "hidden"} <= set(row)
                or set(row)-{"category", "display", "subtitle", "closing", "status", "hidden", "superseded_by", "presentation"}):
            raise ValueError(f"{entry}: invalid sidecar fields")
        if (not isinstance(row.get("category"), str) or row["category"] not in valid
                or row.get("status", "formal") not in ("formal", "baseline", "experiment")
                or row.get("presentation", "legacy") not in ("legacy", "shared")
                or not isinstance(row.get("hidden", False), bool)
                or any(k in row and (not isinstance(row[k], str) or not row[k].strip())
                       for k in ("display", "subtitle", "closing", "superseded_by"))):
            raise ValueError(f"{entry}: invalid course metadata")
        if row.get("superseded_by") and (row["superseded_by"] not in ids or row["superseded_by"] == cid):
            raise ValueError(f"{entry}: invalid superseded_by course")
        if row.get("status") == "baseline" and not row.get("superseded_by"):
            raise ValueError(f"{entry}: baseline must name the course that superseded it")
        rows[cid] = row
    return {"schema": 2, "categories": cats, "courses": rows}
