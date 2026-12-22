"""Aggregate explicitly enabled, course-owned project cards; do not publish files."""
import argparse
import json
from pathlib import Path
import re

import course_catalog


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"projects: duplicate JSON key {key!r}")
        out[key] = value
    return out


def assemble(root, data):
    """Return compatible projects data and precisely the fragment paths consumed."""
    flag = data.get("discover_course_projects", False)
    if not isinstance(flag, bool):
        raise ValueError("projects: invalid discover_course_projects flag")
    root = Path(root)
    base = root / "courses"
    sources = {p.parent.name for p in course_catalog.source_paths(base)}
    fragments = tuple(p for p in sorted(base.glob("*/projects.json"))
                      if p.parent.name in sources)
    if not flag:
        if fragments:
            raise ValueError("projects: course-local fragments require discovery; refusing mixed ownership")
        return data, ()
    if data.get("projects") != []:
        raise ValueError("projects: use either central rows or course-local rows, not both")
    meta = course_catalog.read(base).get("courses", {})
    paths, entries, ids = [], [], set()
    for path in fragments:
        owner = path.parent.name
        key = path.relative_to(root).as_posix()
        if (base.is_symlink() or path.parent.is_symlink() or path.is_symlink()
                or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", owner)
                or owner not in sources or (isinstance(meta, dict) and meta.get(owner, {}).get("hidden"))):
            raise ValueError(f"projects: invalid fragment owner {key}")
        try:
            fragment = json.loads(path.read_text(encoding="utf8"), object_pairs_hook=_unique)
        except (OSError, UnicodeError, ValueError) as exc:
            raise ValueError(f"projects: unreadable {key}: {exc}") from exc
        if (not isinstance(fragment, dict) or set(fragment) != {"schema", "projects"}
                or type(fragment["schema"]) is not int or fragment["schema"] != 1
                or not isinstance(fragment["projects"], list) or not fragment["projects"]):
            raise ValueError(f"projects: invalid fragment {key}")
        for row in fragment["projects"]:
            if not isinstance(row, dict) or row.get("course") != owner:
                raise ValueError(f"projects: row does not belong to {owner}: {key}")
            pid, order = row.get("id"), row.get("order")
            if not isinstance(pid, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", pid) or pid in ids:
                raise ValueError(f"projects: invalid or duplicate id in {key}: {pid!r}")
            if type(order) is not int or order < 0:
                raise ValueError(f"projects: invalid order in {key}: {order!r}")
            ids.add(pid)
            entries.append((order, pid, {k: v for k, v in row.items() if k != "order"}))
        paths.append(key)
    # Same priority is allowed for independent authors. The id provides a
    # deterministic tie-break, so concurrent additions need no shared counter.
    return {**data, "projects": [row for _, _, row in sorted(entries, key=lambda item: item[:2])]}, tuple(paths)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    data = json.loads((args.root / "courses/projects.json").read_text(encoding="utf8"),
                      object_pairs_hook=_unique)
    print(json.dumps(assemble(args.root, data)[0]["projects"], ensure_ascii=False, indent=2))
