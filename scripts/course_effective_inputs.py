"""Read-only effective dependencies for the scheduled course-production scan.

The existing full build receipt remains the integrity contract for actual replay/pack.
For *planning* only, project both receipts onto the reachable production stages. A new
unreferenced research Python module does not invalidate a film. Dynamic/relative
imports or a missing source root fall back to the complete map. All browser and
unknown data assets stay included, except unselected built-in theme presets.
"""
import ast
import hashlib
import json
from pathlib import Path

# The ordinary share=none release stages in studio.py, plus the optional segment
# scheduler (runner config may enable it). Native replay's embedded SOURCES and
# other statically named resources are discovered from the AST.
STAGES = ("native_replay", "export", "check", "render", "page", "film_segments",
          "course_check")


def _scan(path, modules):
    result = set()
    unsupported = False
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level and not (node.level == 1 and path.parent.name == "engine"
                                   and (node.module or "") in modules):
                unsupported = True
            names = [node.module or ""]
            if node.module == "engine":
                names.extend("engine." + alias.name for alias in node.names)
        else:
            names = []
        for name in names:
            parts = name.split(".")
            name = parts[1] if len(parts) > 1 and parts[0] == "engine" else parts[0]
            if name in modules:
                result.add(name)
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            # Native replay embeds literal filenames instead of importing its modules.
            name = Path(node.value).name
            if name.endswith(".py") and name[:-3] in modules and "\\n" not in node.value:
                result.add(name[:-3])
        if isinstance(node, ast.Call):
            fn = node.func
            if ((isinstance(fn, ast.Name) and fn.id in ("__import__", "import_module", "exec", "eval"))
                    or (isinstance(fn, ast.Attribute) and fn.attr == "import_module")):
                unsupported = True
            if isinstance(fn, ast.Name) and fn.id == "call" and len(node.args) > 1:
                target = node.args[1]
                if isinstance(target, ast.Constant) and target.value in modules:
                    result.add(target.value)
                elif not isinstance(target, ast.Constant):
                    unsupported = True
    return result, unsupported


def _selected_theme(root, source):
    """Follow the course's preset and JSON base chain; unknown paths stay conservative."""
    try:
        doc = json.loads(source.read_text(encoding="utf-8-sig"))
        name = doc.get("theme", "studio")
        themes = root / "engine/themes"
        selected = set()
        while isinstance(name, str) and name and Path(name).name == name:
            rel = f"themes/{name}.json"
            if rel in selected:
                return None
            path = root / "engine" / rel
            data = json.loads(path.read_text(encoding="utf-8"))
            selected.add(rel)
            name = data.get("base")
            if not name:
                return selected
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return None


def dependencies(root, course, engine_names):
    root = Path(root)
    engine = root / "engine"
    modules = {p.stem: p for p in engine.glob("*.py")}
    names = set(engine_names)
    # Unusual fixtures or future incomplete stage tables fail closed.
    if not set(STAGES) <= modules.keys():
        return sorted(names), "full-map fallback: missing stage root"
    try:
        extra, unsupported = _scan(root / "studio.py", modules)
        pending = set(STAGES) | extra
        seen = set()
        while pending:
            name = pending.pop()
            if name in seen:
                continue
            seen.add(name)
            deps, unsafe = _scan(modules[name], modules)
            unsupported = unsupported or unsafe
            pending.update(deps - seen)
        if unsupported:
            return sorted(names), "full-map fallback: dynamic/relative dependency"
    except (OSError, SyntaxError, ValueError):
        return sorted(names), "full-map fallback: unreadable dependency"
    # Keep all data/browser resources and nested Python (unknown loading route).
    # Only an unreachable, standalone Python file is proven outside this graph.
    selected = {n for n in names if "/" in n or not n.endswith(".py") or n[:-3] in seen}
    theme = _selected_theme(root, root / "courses" / course / f"{course}.json")
    if theme:
        # Only known standalone presets are alternatives. Keep arbitrary theme
        # resources (including relative fonts) and future unknown presets.
        alternatives = {"themes/studio.json", "themes/classroom.json", "themes/minimal.json"}
        selected = {n for n in selected if n not in alternatives or n in theme}
    return sorted(selected), "production stage import closure"


def fingerprint(inputs, selected):
    # Missing old dependency is represented by null, never mistaken for a match.
    core = {"course_sha256": inputs.get("course_sha256"),
            "pipeline_sha256": inputs.get("pipeline_sha256"),
            "engine": {n: inputs.get("engine", {}).get(n) for n in selected}}
    if inputs.get("presentation") is not None:
        core["presentation"] = inputs["presentation"]
    return hashlib.sha256(json.dumps(core, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
