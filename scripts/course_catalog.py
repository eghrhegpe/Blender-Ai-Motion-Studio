"""One course-local metadata owner; schema 2 fails closed on invalid inventory."""
import json
from pathlib import Path
import re

CATALOG = "catalog.json"
ENTRY = "catalog-entry.json"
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


def source_paths(courses):
    """One canonical source per course; variant/manifests are not course sources."""
    courses = Path(courses)
    return tuple(p for p in sorted(courses.glob("*/*.json"))
                 if p.stem == p.parent.name and p.is_file()
                 and not p.is_symlink() and not p.parent.is_symlink())


def read(courses):
    courses = Path(courses)
    path = courses / CATALOG
    entries = sorted(courses.glob(f"*/{ENTRY}"))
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
    ids = {p.parent.name for p in source_paths(courses)}
    expected = {courses / cid / ENTRY for cid in ids}
    if set(entries) != expected:
        missing = sorted(str(p) for p in expected-set(entries))
        extra = sorted(str(p) for p in set(entries)-expected)
        raise ValueError(f"{path}: invalid sidecar inventory; missing={missing}; unexpected={extra}")
    rows = {}
    for entry in entries:
        cid = entry.parent.name
        if not ID.fullmatch(cid) or entry.is_symlink() or entry.parent.is_symlink():
            raise ValueError(f"{entry}: invalid sidecar path")
        row = _strict_json(entry)
        if (not isinstance(row, dict) or not {"category", "status", "hidden"} <= set(row)
                or set(row)-{"category", "display", "status", "hidden", "superseded_by"}):
            raise ValueError(f"{entry}: invalid sidecar fields")
        if (not isinstance(row.get("category"), str) or row["category"] not in valid
                or row.get("status", "formal") not in ("formal", "baseline", "experiment")
                or not isinstance(row.get("hidden", False), bool)
                or any(k in row and (not isinstance(row[k], str) or not row[k].strip())
                       for k in ("display", "superseded_by"))):
            raise ValueError(f"{entry}: invalid course metadata")
        if row.get("superseded_by") and (row["superseded_by"] not in ids or row["superseded_by"] == cid):
            raise ValueError(f"{entry}: invalid superseded_by course")
        rows[cid] = row
    return {"schema": 2, "categories": cats, "courses": rows}
