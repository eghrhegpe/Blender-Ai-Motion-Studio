#!/usr/bin/env python3
"""Audit how much the repository relies on mature ecosystems vs self-built code.

This complements ``tools/engine_layers_audit.py`` (runtime/tooling/test-only
layering).  It answers a different question: for each external ecosystem, where
is it *really* imported, what is declared in ``pyproject.toml``, which modules
are self-built with no external backend, and how large is that maintenance
surface?

Run::

    python3 tools/dependency_cooperation_audit.py
    python3 tools/dependency_cooperation_audit.py --json-out /tmp/deps.json
    python3 tools/dependency_cooperation_audit.py --check

``--check`` only asserts structural facts that are safe and fast to verify in
CI: watched self-built files exist, engine JS has no npm/CDN imports, and the
scanner resolves local modules rather than misreporting them as third-party.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "__pycache__", "build", "_site", "release-assets", "reports", ".venv", "node_modules"}
AREAS = ("engine", "scripts", "courses", "workbench", "tests", "tools", "releases", "perf", "docs")
BLENDER_BUNDLED = {"bpy", "bmesh", "mathutils"}
DIST_NAME = {
    "PIL": "Pillow", "skimage": "scikit-image", "cv2": "opencv-python",
    "brotli": "Brotli", "yaml": "PyYAML", "dateutil": "python-dateutil",
    "cv2": "opencv-python-headless", "mpl_toolkits": "matplotlib",
}
# Watched maintenance surfaces: answered by the four exit questions in the report.
WATCHED = {
    "geometry_kernel": ["engine/geometry_math.py"],
    "browser_viewer": ["engine/viewer.js", "engine/playback.js", "engine/practice.js"],
    "native_replay": ["engine/native_replay.py", "engine/export.py"],
    "test_scheduler": ["run_tests.py"],
    "body_direct_controls": ["workbench/body-gt/e4_direct_controls.py", "tools/body_sdf/sdf.py"],
}
EXIT_REGISTER = "docs/dependency-exit-register.json"
EXIT_FIELDS = ("external_solved", "unique_value", "independent_judge", "exit_cost", "decision", "revisit_triggers")
JS_THIRD_PARTY = re.compile(r"""(?m)^\s*(?:import\s+[^;]*?from\s+['"]([^'"]+)['"]|import\s+['"]([^'"]+)['"]|(?:const|let|var)\s+[^=\n]+=\s*require\(\s*['"]([^'"]+)['"]\s*\))""")
JS_CDN = re.compile(r"""https?://[^\s'"`)]+""")
GL_CALL = re.compile(r"\bgl\.([A-Za-z_][A-Za-z0-9_]*)\s*\(")


def iter_files(root: Path, suffix: str):
    """Walk only non-skipped directories (rglob still traverses huge _site/build trees)."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith(suffix):
                found.append(Path(dirpath) / name)
    return sorted(found)


def _area(root: Path, path: Path) -> str:
    rel = path.relative_to(root)
    return rel.parts[0] if len(rel.parts) > 1 and rel.parts[0] in AREAS else "root"


def _local_names(root: Path, py_files):
    names = {p.stem for p in py_files}
    # Scripts add engine/, tools/, tools/body_sdf/ etc. to sys.path and import by bare name.
    for path in py_files:
        for parent in path.relative_to(root).parent.parts:
            names.add(parent)
    return names


def _tree_imports(tree):
    """Return imported roots plus full dotted module paths (for local importers)."""
    roots, full = [], []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.append(alias.name.split(".")[0])
                full.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.append(node.module.split(".")[0])
            full.append(node.module)
            if node.module == "engine":
                full.extend("engine." + alias.name for alias in node.names)
    return roots, full


def _declared(root: Path):
    path = root / "pyproject.toml"
    if not path.exists():
        return {}, {}
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10 fallback not needed for repo (>=3.12), keep scanner graceful
        return {}, {}
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    groups = data.get("dependency-groups", {})
    direct, included = {}, {}

    def expand(name, stack=()):
        if name in stack:
            return
        for item in groups.get(name, []):
            if isinstance(item, str):
                dist = re.split(r"[<>=!~;\[\s]", item, maxsplit=1)[0].strip()
                bucket = direct.setdefault(dist.lower(), [])
                if name not in bucket:
                    bucket.append(name)
            elif isinstance(item, dict) and "include-group" in item:
                included.setdefault(item["include-group"].lower(), []).append(name)
                expand(item["include-group"], stack + (name,))

    for group in groups:
        expand(group)
    return direct, included


def _installed_version(dist: str):
    try:
        from importlib import metadata
        return metadata.version(dist)
    except Exception:
        return None


def scan_python(root: Path):
    py_files = list(iter_files(root, ".py"))
    local = _local_names(root, py_files)
    stdlib = set(getattr(sys, "stdlib_module_names", ()))
    stats = defaultdict(lambda: {"files": set(), "areas": Counter()})
    parse_failures = []
    areas = defaultdict(lambda: {"files": 0, "lines": 0})
    geometry_importers = []
    for path in py_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(root).as_posix()
        area = _area(root, path)
        areas[area]["files"] += 1
        areas[area]["lines"] += len(text.splitlines())
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError as exc:
            parse_failures.append({"path": rel, "error": str(exc)})
            continue
        roots, full = _tree_imports(tree)
        if rel != "engine/geometry_math.py" and any(
                name == "geometry_math" or name.endswith(".geometry_math") for name in full):
            geometry_importers.append(rel)
        for name in set(roots):
            if name in stdlib or name in local or name == "__future__":
                continue
            stats[name]["files"].add(rel)
            stats[name]["areas"][area] += 1
    external = {}
    for name, item in sorted(stats.items(), key=lambda kv: (-len(kv[1]["files"]), kv[0])):
        external[name] = {
            "module": name,
            "files": len(item["files"]),
            "areas": dict(sorted(item["areas"].items())),
            "blender_bundled": name in BLENDER_BUNDLED,
        }
    return {
        "python_files": len(py_files),
        "parse_failures": parse_failures,
        "areas": dict(sorted(areas.items(), key=lambda kv: -kv[1]["lines"])),
        "external": external,
        "geometry_math_importers": sorted(geometry_importers),
        "local_module_names": len(local),
    }


def scan_js(root: Path):
    files = list(iter_files(root / "engine", ".js"))
    items, third_party, cdn = [], [], []
    for path in files:
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(root).as_posix()
        items.append({"path": rel, "lines": len(text.splitlines()), "bytes": len(text.encode("utf-8"))})
        for match in JS_THIRD_PARTY.finditer(text):
            third_party.append({"path": rel, "specifier": next(g for g in match.groups() if g)})
        for url in JS_CDN.findall(text):
            cdn.append({"path": rel, "url": url})
    pkg = (root / "package.json").exists()
    return {
        "files": items,
        "total_lines": sum(i["lines"] for i in items),
        "total_bytes": sum(i["bytes"] for i in items),
        "package_json": pkg,
        "node_modules": (root / "node_modules").exists(),
        "third_party_specifiers": third_party,
        "urls": cdn,
    }


def scan_watched(root: Path):
    out = {}
    for key, rels in WATCHED.items():
        entries = []
        for rel in rels:
            path = root / rel
            if not path.exists():
                entries.append({"path": rel, "exists": False})
                continue
            text = path.read_text(encoding="utf-8")
            entry = {"path": rel, "exists": True, "lines": len(text.splitlines()),
                     "bytes": len(text.encode("utf-8"))}
            if path.suffix == ".js":
                entry["gl_calls"] = sorted(set(GL_CALL.findall(text)))
                entry["gl_call_count"] = len(GL_CALL.findall(text))
            entries.append(entry)
        out[key] = entries
    return out


def scan(root: Path = ROOT):
    root = Path(root)
    declared, included = _declared(root)
    py = scan_python(root)
    external_rows = []
    for name, info in py["external"].items():
        dist = DIST_NAME.get(name, name)
        version = None if info["blender_bundled"] else _installed_version(dist)
        external_rows.append({
            **info,
            "distribution": dist,
            "declared_groups": declared.get(dist.lower(), []),
            "included_by": included.get(dist.lower(), []),
            "installed_version": version,
        })
    js = scan_js(root)
    return {
        "schema": 1,
        "python": py,
        "external_dependencies": external_rows,
        "javascript": js,
        "watched": scan_watched(root),
        "declared_groups": {k: sorted(v) for k, v in sorted(declared.items())},
    }


def load_exit_register(root: Path):
    path = Path(root) / EXIT_REGISTER
    if not path.exists():
        return None, [f"exit register missing: {EXIT_REGISTER}"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, [f"exit register unreadable: {exc}"]
    errors = []
    modules = data.get("modules")
    if not isinstance(modules, list) or not modules:
        return None, ["exit register has no modules"]
    seen = set()
    for module in modules:
        mid = module.get("id")
        if not mid:
            errors.append("exit register module without id")
            continue
        if mid in seen:
            errors.append(f"duplicate exit register module: {mid}")
        seen.add(mid)
        for field in EXIT_FIELDS:
            if not module.get(field):
                errors.append(f"exit register {mid} missing {field}")
        for rel in module.get("paths", []):
            if not (Path(root) / rel).exists():
                errors.append(f"exit register {mid} path missing: {rel}")
        for rel in module.get("evidence", []):
            if not (Path(root) / rel).exists():
                errors.append(f"exit register {mid} evidence missing: {rel}")
    for key in WATCHED:
        if key not in seen:
            errors.append(f"watched module absent from exit register: {key}")
    return data, errors


def checks(report):
    errors = []
    for key, entries in report["watched"].items():
        for entry in entries:
            if not entry["exists"]:
                errors.append(f"watched file missing: {entry['path']}")
    js = report["javascript"]
    if js["third_party_specifiers"]:
        errors.append(f"engine JS introduces third-party imports: {js['third_party_specifiers']}")
    if js["urls"]:
        errors.append(f"engine JS references external URLs: {js['urls']}")
    if js["package_json"] or js["node_modules"]:
        errors.append("engine JS unexpectedly depends on npm packaging")
    if report["python"]["parse_failures"]:
        errors.append(f"AST parse failures: {report['python']['parse_failures'][:3]}")
    for row in report["external_dependencies"]:
        if row["module"] in ("body_sdf", "course_common"):
            errors.append(f"local module misclassified as third-party: {row['module']}")
    _, register_errors = load_exit_register(ROOT)
    errors.extend(register_errors)
    return errors


def render(report):
    lines = ["Dependency cooperation audit", "=========================="]
    py = report["python"]
    register, register_errors = load_exit_register(ROOT)
    count = len(register["modules"]) if register else 0
    lines.append(f"Exit register: {count} modules" + (f" ({len(register_errors)} errors)" if register_errors else ""))
    lines.append(f"Python files: {py['python_files']}  areas: " +
                 ", ".join(f"{k}={v['lines']}L/{v['files']}f" for k, v in list(py["areas"].items())[:6]))
    lines.append("Core external imports (files, declared group, installed version):")
    for row in report["external_dependencies"][:16]:
        groups = ",".join(row["declared_groups"]) or ("blender" if row["blender_bundled"] else "UNDECLARED")
        lines.append(f"  {row['module']:<12} {row['files']:>3}f  [{groups}]  v={row['installed_version']}  {row['areas']}")
    js = report["javascript"]
    lines.append(f"Engine JS: {len(js['files'])} files, {js['total_lines']} lines, {js['total_bytes']/1024:.1f} KB; "
                 f"package.json={js['package_json']} node_modules={js['node_modules']} "
                 f"third_party={len(js['third_party_specifiers'])} urls={len(js['urls'])}")
    lines.append(f"geometry_math importers ({len(py['geometry_math_importers'])}): " +
                 ", ".join(py["geometry_math_importers"][:8]) + (" ..." if len(py["geometry_math_importers"]) > 8 else ""))
    return "\n".join(lines)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument("--root", type=Path, default=ROOT)
    cli.add_argument("--json-out", type=Path)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args(argv)
    report = scan(args.root)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(render(report))
    if args.check:
        errors = checks(report)
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        return 1 if errors else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
