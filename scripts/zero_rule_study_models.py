"""Shared course-export auto-discovery for zero-rule research scripts.

Replaces hard-coded /tmp round roots and per-script export helpers:
  * scans env ZERO_RULE_EXPORT_ROOTS, explicit roots, /tmp/zero_round* and
    /tmp/zero-rule-* plus the shared temp cache;
  * reads course catalog metadata to classify known vs unseen cohorts;
  * exports a missing course on demand through Blender into the cache.
Study scripts and tests share this module instead of editing each other.
"""
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE_ROOT = Path(tempfile.gettempdir()) / "zero_rule_exports"


def _dedupe(paths):
    seen, out = set(), []
    for p in paths:
        try:
            rp = Path(p).expanduser().resolve()
        except OSError:
            continue
        if rp.is_dir() and str(rp) not in seen:
            seen.add(str(rp)); out.append(rp)
    return out


def discover_export_roots(extra_roots=()):
    """Auto-detect candidate export roots without hard-coded round directories."""
    candidates = []
    env = os.environ.get("ZERO_RULE_EXPORT_ROOTS", "")
    candidates += [p for p in env.split(os.pathsep) if p.strip()]
    candidates += [p for p in extra_roots if p]
    tmp = Path(tempfile.gettempdir())
    candidates += sorted(tmp.glob("zero_round*"))
    candidates += sorted(tmp.glob("zero-rule-*"))
    candidates.append(CACHE_ROOT)
    return _dedupe(candidates)


def discover_exported_models(extra_roots=()):
    """Return {course: {mesh_dir, export_root}} found under discovered roots."""
    mapping = {}
    for root in discover_export_roots(extra_roots):
        for mesh in sorted(root.glob("*/output/*/mesh.json")):
            course = mesh.parent.name
            if course not in mapping:
                mapping[course] = {"course": course, "mesh_dir": mesh.parent,
                                   "export_root": root}
        for mesh in sorted(root.glob("*/mesh.json")):
            course = mesh.parent.name
            if course not in mapping:
                mapping[course] = {"course": course, "mesh_dir": mesh.parent,
                                   "export_root": root}
    return mapping


def course_catalog(root=ROOT):
    """Auto-detect catalog layout: per-course catalog-entry.json (schema 2+)
    with legacy courses/catalog.json["courses"] fallback."""
    root = Path(root)
    entries = {}
    for path in sorted((root / "courses").glob("*/catalog-entry.json")):
        try:
            entries[path.parent.name] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    if entries:
        return entries
    path = root / "courses" / "catalog.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data.get("courses", {}) if isinstance(data, dict) else {}


def course_cohort(course, catalog=None):
    """Auto-classify cohort from catalog metadata: hidden/experiment => unseen."""
    catalog = course_catalog() if catalog is None else catalog
    meta = catalog.get(course, {})
    if meta.get("hidden") or meta.get("status") == "experiment":
        return "unseen_models"
    return "known_courses"


def ensure_export(course, extra_roots=(), cache_root=None, blender=None):
    """Resolve an already exported model or export it automatically on demand."""
    found = discover_exported_models(extra_roots)
    if course in found:
        return found[course]["mesh_dir"]
    source = ROOT / "courses" / course / f"{course}.json"
    if not source.is_file():
        raise FileNotFoundError(f"no exported model and no source course json for {course!r}")
    if blender is None:
        try:
            from engine.toolchain import find_blender
        except ImportError:
            from toolchain import find_blender
        blender = find_blender()
    root = Path(cache_root) if cache_root is not None else CACHE_ROOT
    root.mkdir(parents=True, exist_ok=True)
    try:
        from scripts.zero_rule_experiment import export_course
    except ImportError:
        from zero_rule_experiment import export_course
    return Path(export_course(blender, source, root))


def load_course_parts(course, extra_roots=()):
    """Auto-discover + load model parts (exports via Blender only if absent)."""
    mesh_dir = ensure_export(course, extra_roots=extra_roots)
    try:
        from scripts.zero_rule_shadow import load_output_parts
    except ImportError:
        from zero_rule_shadow import load_output_parts
    return load_output_parts(mesh_dir), mesh_dir


def discover_cohorts(extra_roots=()):
    """Group all auto-discovered exported models by catalog cohort."""
    catalog = course_catalog()
    groups = {"known_courses": [], "unseen_models": []}
    for course in sorted(discover_exported_models(extra_roots)):
        groups.setdefault(course_cohort(course, catalog), []).append(course)
    return groups
