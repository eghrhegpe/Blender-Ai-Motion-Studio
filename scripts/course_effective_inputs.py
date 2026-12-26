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
import re
import subprocess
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


def _ast_key(node):
    return ast.dump(node, include_attributes=False)


def production_pipeline_projection(raw):
    """Planning-only equivalence for the already existing import-source command.

    We deliberately do NOT slice arbitrary functions or guess which newly added
    code is unreachable. The only removable CLI extension is the exact
    import-source option/group whose branch cannot run for build/pack. Unknown
    parser changes, partial extension or other code remain significant.
    """
    tree=ast.parse(raw.decode("utf-8-sig"))
    normalized=[];found=set()
    offline_arg=_ast_key(ast.parse(
        'cli.add_argument("--offline", action="store_true", help="import-source only: require cached source and npm packages")').body[0])
    offline_guard=_ast_key(ast.parse("""if args.offline and args.action != "import-source":
    usage_error("--offline only applies to import-source")""").body[0])
    condition=_ast_key(ast.parse('args.action == "import-source"',mode="eval").body)
    for node in tree.body:
        key=_ast_key(node)
        kind=None
        if key==offline_arg:
            kind="offline-argument"
        elif key==offline_guard:
            kind="offline-guard"
        elif isinstance(node,ast.If) and not node.orelse and _ast_key(node.test)==condition:
            kind="import-source-branch"
        elif isinstance(node,ast.Expr) and isinstance(node.value,ast.Call):
            call=node.value
            if (isinstance(call.func,ast.Attribute) and isinstance(call.func.value,ast.Name)
                    and call.func.value.id=="cli" and call.func.attr=="add_argument"
                    and len(call.args)==1 and isinstance(call.args[0],ast.Constant)
                    and call.args[0].value=="action"):
                choices=next((k for k in call.keywords if k.arg=="choices"),None)
                if choices and isinstance(choices.value,ast.List):
                    values=choices.value.elts
                    matches=[i for i,v in enumerate(values) if isinstance(v,ast.Constant) and v.value=="import-source"]
                    if len(matches)==1:
                        del values[matches[0]]
                        kind="action-choice"
        if kind:
            if kind in found:
                return None
            found.add(kind)
            if kind!="action-choice":
                continue
        normalized.append(node)
    if found and found!={"offline-argument","offline-guard","import-source-branch","action-choice"}:
        return None
    # AST also ignores comments/formatting while retaining actual code, literals
    # and complete remaining build/pack semantics.
    return _ast_key(ast.Module(body=normalized,type_ignores=tree.type_ignores))


def historical_pipeline_equivalent(root, current_raw, tag, expected_hash, cache=None):
    """Read the historical driver's exact tag bytes and compare production AST.

    Never replace a receipt's raw SHA. If the tag, bytes or projection cannot
    be authenticated, return False and let the normal full hash invalidate it.
    """
    if not isinstance(tag,str) or not re.fullmatch(r"course-[A-Za-z0-9_-]+-V[0-9]+(?:\.[0-9]+)*",tag):
        return False
    if not isinstance(expected_hash,str) or not re.fullmatch(r"[0-9a-f]{64}",expected_hash):
        return False
    try:
        now=production_pipeline_projection(current_raw)
        if now is None:
            return False
        old=cache.get(expected_hash) if cache is not None else None
        if old is None:
            raw=subprocess.run(["git","-C",str(root),"show",f"refs/tags/{tag}:studio.py"],
                               capture_output=True,check=True,timeout=15).stdout
            if hashlib.sha256(raw).hexdigest()!=expected_hash:
                return False
            old=production_pipeline_projection(raw)
            if old is None:
                return False
            if cache is not None:
                cache[expected_hash]=old
        return now==old
    except (OSError,UnicodeError,SyntaxError,ValueError,subprocess.SubprocessError):
        return False


def fingerprint(inputs, selected):
    # Missing old dependency is represented by null, never mistaken for a match.
    core = {"course_sha256": inputs.get("course_sha256"),
            "pipeline_sha256": inputs.get("pipeline_sha256"),
            "engine": {n: inputs.get("engine", {}).get(n) for n in selected}}
    if inputs.get("presentation") is not None:
        core["presentation"] = inputs["presentation"]
    return hashlib.sha256(json.dumps(core, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
