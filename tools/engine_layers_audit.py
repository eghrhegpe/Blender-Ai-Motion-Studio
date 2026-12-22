#!/usr/bin/env python3
"""Audit engine/ layering: runtime CLI closure, tooling-only, and research prototypes.

The engine directory mixes three kinds of Python modules:

* **runtime** — statically reachable from ``studio.py`` plus the stage scripts
  it spawns in subprocesses (``export.py`` via Blender, ``layout_preflight.py``
  via ``sys.executable``).  These run for every ``studio.py build/preview/pack``.
* **tooling** — not reachable from runtime, but imported by ``scripts/`` or
  ``tools/`` (quality gates, evidence probes, static-site generation, geometry
  kernel used by course-specific checkers).
* **test-only** — not reachable from runtime or tooling; only tests import them.

Research prototypes are the ``zero_rule_*`` modules (documented in
``docs/ARCHITECTURE.md`` as shadow experiments, not wired into the formal
verdict).  The gate enforced here is isolation:

1. no runtime-reachable module may import a ``zero_rule_*`` module;
2. every stage script named by ``studio.py`` must exist and be in the runtime
   closure (adds a new stage without touching this audit, the check fails and
   tells you the missing name);
3. importing ``engine`` modules from ``scripts/``/``tools/`` (``from engine
   import x``) is resolved the same as bare ``import x`` inside ``engine/``.

Run::

    python3 tools/engine_layers_audit.py            # human summary
    python3 tools/engine_layers_audit.py --check    # non-zero on gate failure
    python3 tools/engine_layers_audit.py --json-out /tmp/engine-layers.json
"""
import argparse
import ast
import json
import re
import sys
from pathlib import Path

RESEARCH_PREFIX = "zero_rule_"
# Stage scripts studio.py runs through subprocess instead of ``call(...)``:
#   studio.py: "--python", frozen/"export.py"          (Blender export)
#   studio.py: root/"engine/layout_preflight.py"       (share layout preflight)
# Each name must still appear as "<name>.py" in studio.py; a rename is caught.
SUBPROCESS_STAGES = ("export", "layout_preflight")
_STUDIO_CALL = re.compile(r'call\(\s*[^,\n]+,\s*"([a-z_][a-z0-9_]*)"')


def _module_names(engine_dir):
    return {path.stem for path in engine_dir.glob("*.py")}


def _imports_of(path, names):
    """Engine module names imported by one Python file (AST, all scopes)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] == "engine" and len(parts) > 1:
                    if parts[1] in names:
                        found.add(parts[1])
                elif parts[0] in names:
                    found.add(parts[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                parts = node.module.split(".")
                if parts[0] == "engine":
                    if len(parts) > 1 and parts[1] in names:
                        found.add(parts[1])
                    else:
                        found.update(a.name for a in node.names if a.name in names)
                elif parts[0] in names:
                    found.add(parts[0])
            elif node.level > 0:
                found.update(a.name for a in node.names if a.name in names)
    return found & names


def _closure(roots, graph):
    seen, stack = set(), [r for r in roots if r in graph]
    while stack:
        mod = stack.pop()
        if mod in seen:
            continue
        seen.add(mod)
        stack.extend(graph[mod] - seen)
    return seen


def _studio_stages(root):
    """Stage module names studio.py invokes, derived from its own source."""
    text = (root / "studio.py").read_text(encoding="utf-8")
    stages = set(_STUDIO_CALL.findall(text))
    for name in SUBPROCESS_STAGES:
        if f'"{name}.py"' in text or f'/{name}.py"' in text or f"{name}.py" in text:
            stages.add(name)
    return stages


def scan(root):
    root = Path(root)
    engine_dir = root / "engine"
    names = _module_names(engine_dir)
    paths = {name: engine_dir / f"{name}.py" for name in names}
    graph = {name: _imports_of(paths[name], names) for name in names}
    loc = {name: len(paths[name].read_text(encoding="utf-8").splitlines()) for name in names}

    stages = _studio_stages(root)
    missing_stages = sorted(s for s in stages if s not in names)
    studio_imports = _imports_of(root / "studio.py", names)
    runtime = _closure(studio_imports | stages, graph)

    tool_roots = set(stages) | studio_imports
    for folder in ("scripts", "tools"):
        for path in sorted((root / folder).glob("*.py")):
            tool_roots |= _imports_of(path, names)
    all_tooling = _closure(tool_roots, graph)
    tooling = all_tooling - runtime
    test_only = set(names) - all_tooling

    research = {m for m in names if m.startswith(RESEARCH_PREFIX)}
    violations = []
    for mod in sorted(runtime):
        for dep in sorted(graph[mod] & research):
            violations.append(f"runtime module {mod} imports research module {dep}")

    def pack(selection):
        return {
            "modules": sorted(selection),
            "count": len(selection),
            "loc": sum(loc[m] for m in selection),
        }

    return {
        "schema": 1,
        "engine": {"modules": len(names), "loc": sum(loc.values())},
        "layers": {
            "runtime": pack(runtime),
            "tooling": pack(tooling),
            "test_only": pack(test_only),
        },
        "research": pack(research),
        "research_in_runtime": sorted(research & runtime),
        "stages": sorted(stages),
        "missing_stages": missing_stages,
        "violations": violations,
        "gate": {
            "ok": not missing_stages and not violations,
            "rules": [
                "runtime closure must not import %s* modules" % RESEARCH_PREFIX,
                "every stage script referenced by studio.py must exist and be runtime-reachable",
            ],
        },
    }


def _print_summary(report):
    e = report["engine"]
    print(f"engine: {e['modules']} modules / {e['loc']} LOC")
    for layer in ("runtime", "tooling", "test_only"):
        item = report["layers"][layer]
        share = item["loc"] / e["loc"] * 100 if e["loc"] else 0
        print(f"  {layer:9s} {item['count']:2d} modules / {item['loc']:5d} LOC ({share:4.1f}%)")
    r = report["research"]
    if r["count"]:
        print(f"  research  {r['count']:2d} modules / {r['loc']:5d} LOC "
              f"(prefix {RESEARCH_PREFIX}*; in runtime: {report['research_in_runtime'] or 'none'})")
    print(f"stages from studio.py: {', '.join(report['stages']) or 'none'}")
    for msg in report["missing_stages"]:
        print(f"GATE FAIL: stage script engine/{msg}.py referenced by studio.py is missing")
    for msg in report["violations"]:
        print(f"GATE FAIL: {msg}")
    print("gate: " + ("PASS" if report["gate"]["ok"] else "FAIL"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--json-out", help="write the full JSON report here")
    parser.add_argument("--check", action="store_true", help="exit 1 when the gate fails")
    args = parser.parse_args(argv)
    report = scan(args.root)
    _print_summary(report)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"json: {out}")
    return 0 if (report["gate"]["ok"] or not args.check) else 1


if __name__ == "__main__":
    sys.exit(main())