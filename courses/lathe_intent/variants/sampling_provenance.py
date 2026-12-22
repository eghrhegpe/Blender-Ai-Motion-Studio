"""Dependency closure for the P0 sampling-contract study.

The study runs Python logic, two dynamically loaded planner/measurement modules,
and real Blender scripts launched as subprocesses.  Explicitly maintained hash
lists silently drift when a new import or helper appears, so this module builds
the closure from source instead:

* static Python imports are discovered recursively with ``ast``;
* string references to local ``*.py`` files (e.g. subprocess entrypoints) are
  discovered and followed as well;
* ``importlib.util.spec_from_file_location`` dynamic loads are *not* blindly
  trusted: every dynamic loader call site and literal target must be registered
  in ``DYNAMIC_LOAD_REGISTRY``;
* if runtime module objects expose a repo-local Python dependency that was not
  discovered statically or registered explicitly, closure construction raises
  ``ProvenanceError`` (and the study refuses to emit a certificate).
"""
import ast
import hashlib
import json
from pathlib import Path
from types import ModuleType

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

STUDY_ENTRY = "courses/lathe_intent/variants/sampling_contract_study.py"
PLANNER_ENTRY = "courses/lathe_intent/variants/lathe_intent.py"

# Only runtime-called dynamic imports live here.  Static imports and local
# script string references are auto-discovered and must not be listed here.
DYNAMIC_LOAD_REGISTRY = (
    {
        "path": "courses/goblet/variants/plan_vessel.py",
        "loader": "courses/lathe_intent/variants/lathe_intent.py",
        "attribute": "planner",
    },
    {
        "path": "courses/goblet/variants/measure_contracts.py",
        "loader": "courses/lathe_intent/variants/lathe_intent.py",
        "attribute": "measure_mod",
    },
)


class ProvenanceError(RuntimeError):
    """Study dependency identity could not be established safely."""


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rel(path, repo_root):
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(Path(repo_root).resolve()).as_posix()
    except ValueError:
        return None


def _repo_path(value, repo_root):
    path = (Path(repo_root) / value).resolve()
    try:
        path.relative_to(Path(repo_root).resolve())
    except ValueError:
        raise ProvenanceError(f"dependency path escapes repository: {value}")
    return path


def _parse(path):
    try:
        return ast.parse(Path(path).read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as exc:
        raise ProvenanceError(f"cannot parse dependency {path}: {exc}") from exc


def _call_name(node):
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return None


def _has_call(tree, name):
    return any(isinstance(node, ast.Call) and _call_name(node) == name
               for node in ast.walk(tree))


DYNAMIC_CALL_NAMES = ("spec_from_file_location", "__import__", "import_module")


def _literal_basename(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        value = node.value.strip()
        if value.endswith(".py"):
            return Path(value).name
        if value and all(part.isidentifier() for part in value.split(".")):
            return value.split(".")[-1] + ".py"
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return _literal_basename(node.right)
    return None


def _has_dynamic_call(tree):
    return any(isinstance(node, ast.Call) and _call_name(node) in DYNAMIC_CALL_NAMES
               for node in ast.walk(tree))


def _dynamic_literal_hints(tree):
    """Basenames passed to dynamic loaders (``spec_from_file_location`` / importlib helpers)."""
    hints = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _call_name(node) not in (
                "_load",) + DYNAMIC_CALL_NAMES:
            continue
        for arg in reversed(node.args):
            base = _literal_basename(arg)
            if base:
                hints.add(base)
                break
    return hints


def _repo_python_index(repo_root):
    """Map of repo-relative Python paths and basenames; avoids repeated stat calls."""
    repo_root = Path(repo_root).resolve()
    paths = list(repo_root.glob("*.py"))
    for folder in ("engine", "courses/lathe_intent/variants", "courses/goblet/variants", "tools"):
        base = repo_root / folder
        if base.is_dir():
            paths.extend(base.rglob("*.py"))
    files = set()
    by_stem = {}
    for path in paths:
        parts = path.relative_to(repo_root).parts
        if any(part in (".git", "__pycache__", ".venv", "node_modules") for part in parts):
            continue
        rel = path.relative_to(repo_root).as_posix()
        files.add(rel)
        by_stem.setdefault(path.name, []).append(rel)
    top_entries = {p.name for p in repo_root.iterdir()}
    return files, by_stem, top_entries, set()


def _module_candidates(module_name, current_rel, repo_root, index):
    if not module_name:
        return []
    files, by_stem, top_entries, missing = index
    repo_root = Path(repo_root).resolve()
    parts = module_name.split(".")
    basename = parts[-1] + ".py"
    relative_candidates = [
        "/".join(parts) + ".py",
        "/".join(parts) + "/__init__.py",
    ]
    if parts:
        current_parent = Path(current_rel).parent.as_posix()
        relative_candidates.extend([
            (Path(current_parent) / basename).as_posix(),
            f"engine/{basename}",
            f"courses/lathe_intent/variants/{basename}",
            f"courses/goblet/variants/{basename}",
        ])
        matched = by_stem.get(basename, [])
        if len(matched) == 1:
            relative_candidates.append(matched[0])
    result = []
    for rel in relative_candidates:
        rel = str(rel).lstrip("./")
        if rel not in files:
            if rel in missing or rel.split("/", 1)[0] not in top_entries:
                continue
            if not (repo_root / rel).is_file():
                missing.add(rel)
                continue
            files.add(rel)
        if repo_root / rel not in result:
            result.append(repo_root / rel)
    return result


def _import_targets(tree, current_rel, repo_root, index):
    files = index[0]
    repo_root = Path(repo_root).resolve()
    targets = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                targets.extend(_module_candidates(alias.name, current_rel, repo_root, index))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_dir = Path(current_rel).parent
                for _ in range(node.level - 1):
                    base_dir = base_dir.parent
                relative_parts = list(base_dir.parts)
                if node.module:
                    relative_parts.extend(node.module.split("."))
                base_rel = "/".join(relative_parts)
                for candidate in (base_rel + ".py", base_rel + "/__init__.py"):
                    if candidate in files:
                        targets.append(repo_root / candidate)
                for alias in node.names:
                    candidate = (Path(base_rel) / (alias.name + ".py")).as_posix()
                    if candidate in files:
                        targets.append(repo_root / candidate)
            elif node.module:
                targets.extend(_module_candidates(node.module, current_rel, repo_root, index))
                for alias in node.names:
                    targets.extend(_module_candidates(
                        f"{node.module}.{alias.name}", current_rel, repo_root, index))
    return targets


def _script_references(tree, current_rel, repo_root, index):
    """Local Python files referenced by path-like string constants."""
    files, _, top_entries, missing = index
    repo_root = Path(repo_root).resolve()
    refs = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and node.value.endswith(".py")):
            continue
        value = node.value
        candidates = [value.replace("\\", "/").lstrip("./")]
        parent = Path(current_rel).parent
        candidates.append((parent / value).as_posix())
        for rel in candidates:
            rel = rel.lstrip("./")
            if rel not in files:
                if rel in missing or rel.split("/", 1)[0] not in top_entries:
                    continue
                if not (repo_root / rel).is_file():
                    missing.add(rel)
                    continue
                files.add(rel)
            refs.append(repo_root / rel)
            break
    return refs


def runtime_module_files(modules, repo_root=ROOT):
    """Repo-local Python files reachable from runtime module objects (attributes too)."""
    repo_root = Path(repo_root).resolve()
    seen = set()
    files = set()
    pending = [module for module in modules if isinstance(module, ModuleType)]
    while pending:
        module = pending.pop()
        if id(module) in seen:
            continue
        seen.add(id(module))
        path = getattr(module, "__file__", None)
        rel = _rel(path, repo_root) if path else None
        if rel and rel.endswith(".py"):
            files.add(rel)
        for value in vars(module).values():
            if not isinstance(value, ModuleType):
                continue
            value_path = getattr(value, "__file__", None)
            if value_path and _rel(value_path, repo_root) and str(value_path).endswith(".py"):
                pending.append(value)
    return files


def build_dependency_closure(repo_root=ROOT, entry_files=None, dynamic_registry=None,
                             runtime_modules=None):
    repo_root = Path(repo_root).resolve()
    entries = tuple(entry_files or (STUDY_ENTRY,))
    registry = tuple(dynamic_registry if dynamic_registry is not None
                     else DYNAMIC_LOAD_REGISTRY)

    normalized_registry = []
    loader_basenames = {}
    for entry in registry:
        path = _repo_path(entry["path"], repo_root)
        loader = _repo_path(entry["loader"], repo_root)
        if not path.is_file():
            raise ProvenanceError(f"registered dynamic dependency is missing: {entry['path']}")
        if not loader.is_file():
            raise ProvenanceError(f"dynamic loader is missing: {entry['loader']}")
        rel_path = _rel(path, repo_root)
        rel_loader = _rel(loader, repo_root)
        normalized_registry.append({**entry, "path": rel_path, "loader": rel_loader})
        loader_basenames.setdefault(rel_loader, set()).add(path.name)

    index = _repo_python_index(repo_root)
    pending = [repo_root / rel for rel in entries]
    pending.extend(repo_root / entry["path"] for entry in normalized_registry)
    seen = set()
    trees = {}
    script_refs = set()
    while pending:
        path = Path(pending.pop()).resolve()
        rel = _rel(path, repo_root)
        if rel is None or rel in seen or rel not in index[0]:
            continue
        seen.add(rel)
        tree = _parse(path)
        trees[rel] = tree
        for target in _import_targets(tree, rel, repo_root, index):
            if _rel(target, repo_root) not in seen:
                pending.append(target)
        for target in _script_references(tree, rel, repo_root, index):
            target_rel = _rel(target, repo_root)
            script_refs.add(target_rel)
            if target_rel not in seen:
                pending.append(target)

    registered_loaders = {entry["loader"] for entry in normalized_registry}
    dynamic_call_files = sorted(rel for rel, tree in trees.items()
                                if _has_dynamic_call(tree))
    unregistered_dynamic = [rel for rel in dynamic_call_files
                            if rel not in registered_loaders]
    if unregistered_dynamic:
        raise ProvenanceError(
            "unregistered dynamic loader call site(s): " + ", ".join(unregistered_dynamic))

    for loader in sorted(registered_loaders):
        tree = trees.get(loader)
        if tree is None:
            raise ProvenanceError(f"dynamic loader is outside dependency closure: {loader}")
        hints = _dynamic_literal_hints(tree)
        registered = loader_basenames.get(loader, set())
        if hints and hints != registered:
            missing = sorted(hints - registered)
            stale = sorted(registered - hints)
            raise ProvenanceError(
                f"dynamic registry mismatch for {loader}: unregistered={missing}, stale={stale}")

    runtime_files = runtime_module_files(runtime_modules, repo_root) if runtime_modules else set()
    unregistered_runtime = sorted(runtime_files - seen)
    if unregistered_runtime:
        raise ProvenanceError(
            "unregistered runtime Python dependency(ies): " + ", ".join(unregistered_runtime))

    result = {
        "entry_files": sorted(_rel(_repo_path(rel, repo_root), repo_root) for rel in entries),
        "files": sorted(seen),
        "script_references": sorted(script_refs),
        "dynamic_loads": normalized_registry,
        "runtime_files": sorted(runtime_files),
        "source_hashes": {rel: sha256_file(repo_root / rel) for rel in sorted(seen)},
    }
    return result


def study_dependency_closure(repo_root=ROOT, runtime_modules=None):
    return build_dependency_closure(
        repo_root=repo_root, entry_files=(STUDY_ENTRY,), runtime_modules=runtime_modules)


def planner_dependency_closure(repo_root=ROOT):
    return build_dependency_closure(repo_root=repo_root, entry_files=(PLANNER_ENTRY,))


def closure_hash(source_hashes):
    payload = json.dumps(source_hashes, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()