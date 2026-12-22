"""Shared Pages practice-mirror budget selection (used by site_build and play_mirror).

The policy lives in ``site.json`` under ``practice.mirror_budget_mb`` and is ordered by the
embedded learning paths (``paths.source``), then by course id.  Courses that do not fit the
budget stay downloadable from GitHub Releases but are not fetched/copied as Pages viewer assets.
"""
import json
from pathlib import Path

MB = 1024 * 1024


def viewer_bytes(entry):
    """Total declared viewer asset bytes (html + video + optional poster) for one release entry."""
    assets = entry.get("assets") if isinstance(entry.get("assets"), dict) else {}
    viewer = entry.get("viewer") if isinstance(entry.get("viewer"), dict) else {}
    total = 0
    for name in viewer.values():
        if isinstance(name, str):
            meta = assets.get(name)
            if isinstance(meta, dict):
                total += int(meta.get("size", 0) or 0)
    return total


def load_policy(root):
    """Read budget/order/hidden policy from a repo root; None when no mirror budget is configured."""
    root = Path(root)
    site_file = root / "site.json"
    if not site_file.is_file():
        return None
    try:
        site = json.loads(site_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return None
    if not isinstance(site, dict):
        return None
    practice = site.get("practice") if isinstance(site.get("practice"), dict) else {}
    value = practice.get("mirror_budget_mb")
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError("site.json: practice.mirror_budget_mb must be a positive number")
    order_prefix = []
    paths_conf = site.get("paths") if isinstance(site.get("paths"), dict) else {}
    source = paths_conf.get("source")
    if isinstance(source, str) and source:
        paths_file = root / source
        if paths_file.is_file():
            try:
                paths_data = json.loads(paths_file.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError):
                paths_data = {}
            for row in paths_data.get("paths", []) if isinstance(paths_data, dict) else []:
                if not isinstance(row, dict):
                    continue
                for cid in row.get("courses", []) if isinstance(row.get("courses"), list) else []:
                    if isinstance(cid, str) and cid not in order_prefix:
                        order_prefix.append(cid)
    hidden = set()
    catalog_file = root / "courses" / "catalog.json"
    if catalog_file.is_file():
        try:
            catalog = json.loads(catalog_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            catalog = {}
        courses = catalog.get("courses") if isinstance(catalog, dict) else {}
        if isinstance(courses, dict):
            hidden = {cid for cid, info in courses.items()
                      if isinstance(info, dict) and info.get("hidden")}
    return {
        "budget_bytes": int(value * MB),
        "order_prefix": order_prefix,
        "hidden": hidden,
    }


def order_courses(entries, order_prefix=()):
    """Path order first, then remaining course ids sorted deterministically."""
    ordered = []
    for cid in list(order_prefix) + sorted(entries):
        if cid in entries and cid not in ordered:
            ordered.append(cid)
    return ordered


def select(entries, budget_bytes, order_prefix=(), hidden=()):
    """Greedily keep entries in path order within budget; returns (selected_ids, excluded dict)."""
    hidden = set(hidden)
    selected = []
    excluded = {}
    used = 0
    for cid in order_courses(entries, order_prefix):
        if cid in hidden:
            continue
        size = viewer_bytes(entries[cid])
        if used + size <= budget_bytes:
            selected.append(cid)
            used += size
        else:
            excluded[cid] = {
                "size_bytes": size,
                "reason": f"over mirror budget ({budget_bytes / MB:g} MB)",
            }
    return selected, excluded


def select_for_root(entries, root):
    """Apply site.json policy to entries; without a configured budget all entries are selected."""
    policy = load_policy(root)
    if policy is None:
        return sorted(entries), {}
    return select(entries, policy["budget_bytes"], policy["order_prefix"], policy["hidden"])