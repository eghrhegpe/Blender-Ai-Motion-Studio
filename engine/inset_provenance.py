"""Build provenance for opt-in Semantic Detail Inset plans.

A shadow report is only a plan: before video encoding starts, the preview entry points
recompute the actual build identity from disk and require the report to carry the exact
same identity.  Missing, malformed or mismatched provenance fails closed before ffmpeg.

The identity reuses the project's existing build-receipt contract: ``build-inputs.json``
records the course source, per-file engine hashes and ``studio.py`` hash produced by
``studio.py``; this module adds actual on-disk hashes for the files the inset planner read
(meta / IR / mesh / topology / master video), plus a runtime check that the current engine
and pipeline still match the identity recorded for the build.
"""
import ast
import hashlib
import json
from pathlib import Path

import detail_inset

SCHEMA = "inset-provenance-v2"
RECEIPT_NAME = "build-inputs.json"
TRACKED_FILES = (
    "lesson.meta.json",
    "lesson.ir.json",
    "mesh.json",
    "topology.json",
    "lesson.mp4",
)
ROOT = Path(__file__).resolve().parents[1]
# Entry points used to generate/validate inset plans and encode share frames.  The
# runtime identity auto-discovers their static import closure inside engine/; unrelated
# research modules in engine/ must not force every course build to be redone.
RUNTIME_ENGINE_ROOTS = (
    "detail_inset",
    "share",
    "layout_preflight",
    "render_plan",
    "theme",
    "typeface",
    "presentation",
    "scene",
    "timeline",
    "composition_shadow",
)
PLANNER_ENTRY = "tools/semantic_inset_shadow.py"


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as fp:
        for chunk in iter(lambda: fp.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def engine_hashes(folder):
    """Mirror studio.py:engine_hashes for the runtime engine/pipeline identity check."""
    result = {}
    folder = Path(folder)
    if not folder.is_dir():
        return result
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if "__pycache__" not in path.parts and path.suffix != ".pyc" and path.is_file():
            result[name] = sha256_file(path)
    return result


def _import_targets(path, namespaces, current_namespace=None):
    """Resolve static import targets into (namespace, module) pairs across tools/ + engine/."""
    tree = ast.parse(Path(path).read_text(encoding="utf8"))
    found = set()

    def resolve_bare(name):
        if current_namespace and name in namespaces.get(current_namespace, {}):
            found.add((current_namespace, name))
            return
        for namespace in ("engine", "tools"):
            if name in namespaces.get(namespace, {}):
                found.add((namespace, name))
                return

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if len(parts) >= 2 and parts[1] in namespaces.get(parts[0], {}):
                    found.add((parts[0], parts[1]))
                elif len(parts) == 1:
                    resolve_bare(parts[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level or not node.module:
                continue  # relative imports are rejected by static_import_violations
            parts = node.module.split(".")
            if len(parts) >= 2 and parts[1] in namespaces.get(parts[0], {}):
                found.add((parts[0], parts[1]))
            elif len(parts) == 1 and parts[0] in namespaces:
                for alias in node.names:
                    if alias.name != "*" and alias.name in namespaces[parts[0]]:
                        found.add((parts[0], alias.name))
            elif len(parts) == 1:
                resolve_bare(parts[0])
    return found


def _engine_import_closure(folder, roots):
    modules = {path.stem: path for path in Path(folder).glob("*.py")}
    namespaces = {"engine": modules}
    seen = set()
    pending = [name for name in roots if name in modules]
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        for namespace, dep in _import_targets(modules[name], namespaces, current_namespace="engine"):
            if namespace == "engine" and dep not in seen:
                pending.append(dep)
    return frozenset(seen)


def runtime_engine_modules(repo_root=ROOT):
    """Auto-discover engine modules reachable from preview/encoding entry points."""
    return _engine_import_closure(Path(repo_root) / "engine", RUNTIME_ENGINE_ROOTS)


def planner_source_files(repo_root=ROOT):
    """Planner entry + auto-discovered tools/engine import closure, path -> sha256."""
    root = Path(repo_root)
    entry = root / PLANNER_ENTRY
    if not entry.is_file():
        raise detail_inset.DetailInsetError("missing inset planner: %s" % entry)
    namespaces = {
        "tools": {path.stem: path for path in (root / "tools").glob("*.py")},
        "engine": {path.stem: path for path in (root / "engine").glob("*.py")},
    }
    seen = {PLANNER_ENTRY}
    pending = list(_import_targets(entry, namespaces, current_namespace="tools"))
    while pending:
        namespace, name = pending.pop()
        if namespace == "engine" and name == "inset_provenance":
            continue  # validator code, not plan-generation logic
        rel = "%s/%s.py" % (namespace, name)
        if rel in seen:
            continue
        path = namespaces.get(namespace, {}).get(name)
        if path is None:
            continue
        seen.add(rel)
        for target in _import_targets(path, namespaces, current_namespace=namespace):
            if target not in ((namespace, name),):
                pending.append(target)
    return {rel: sha256_file(root / rel) for rel in sorted(seen)}


def _unsafe_import_issues(path, rel):
    issues = []
    tree = ast.parse(Path(path).read_text(encoding="utf8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            issues.append("%s:%s: relative import is not covered by static closure" % (rel, node.lineno))
        elif isinstance(node, ast.Call):
            func = node.func
            dynamic = ((isinstance(func, ast.Name) and func.id in ("__import__", "import_module"))
                       or (isinstance(func, ast.Attribute) and func.attr == "import_module"))
            if dynamic:
                issues.append("%s:%s: dynamic import is not covered by static closure" % (rel, node.lineno))
    return issues


def static_import_violations(repo_root=ROOT):
    """Guard the AST closure: reject dynamic or relative imports in planner/runtime files."""
    root = Path(repo_root)
    rels = set(planner_source_files(root))
    rels.update("engine/%s.py" % name for name in runtime_engine_modules(root))
    issues = []
    for rel in sorted(rels):
        issues.extend(_unsafe_import_issues(root / rel, rel))
    return issues


def _planner_sha256(repo_root):
    return hashlib.sha256(canonical(planner_source_files(repo_root))).hexdigest()


def _runtime_engine_subset(engine, repo_root):
    """Pick the receipt's hashes for runtime-relevant modules (fallback: full map)."""
    mods = runtime_engine_modules(repo_root)
    if not mods:
        return dict(engine)
    selected = {name: digest for name, digest in engine.items()
                if "/" not in name and name.endswith(".py") and name[:-3] in mods}
    return selected or dict(engine)


def _hex64(value, name):
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise detail_inset.DetailInsetError("invalid %s in inset provenance" % name)
    return value


def _load_receipt(course_dir, build_inputs):
    if build_inputs is None:
        path = Path(course_dir) / RECEIPT_NAME
        if not path.is_file():
            raise detail_inset.DetailInsetError("missing build-inputs.json: cannot prove inset plan provenance")
        try:
            data = json.loads(path.read_text(encoding="utf8"))
        except (OSError, ValueError) as error:
            raise detail_inset.DetailInsetError("cannot read build-inputs.json: %s" % error)
    elif isinstance(build_inputs, dict):
        data = build_inputs
    else:
        path = Path(build_inputs)
        if not path.is_file():
            raise detail_inset.DetailInsetError("missing build-inputs.json: %s" % path)
        try:
            data = json.loads(path.read_text(encoding="utf8"))
        except (OSError, ValueError) as error:
            raise detail_inset.DetailInsetError("cannot read build-inputs.json: %s" % error)
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise detail_inset.DetailInsetError("build-inputs.json must be a schema 1 receipt")
    return data


def build_provenance(course_dir, build_inputs=None, repo_root=None):
    """Collect actual source/build identities from disk and the build receipt.

    Never trusts a shadow report as proof of its own freshness: tracked files are hashed
    from disk, ``lesson.mp4`` must also agree with the receipt's recorded artifact digest,
    and the engine/pipeline identity comes from the receipt that produced the build.
    """
    course_dir = Path(course_dir)
    receipt = _load_receipt(course_dir, build_inputs)
    course_sha = _hex64(receipt.get("course_sha256"), "course_sha256")
    pipeline_sha = _hex64(receipt.get("pipeline_sha256"), "pipeline_sha256")
    engine = receipt.get("engine")
    if not isinstance(engine, dict) or not engine:
        raise detail_inset.DetailInsetError("build-inputs.json must record engine hashes")
    for name, digest in engine.items():
        if not isinstance(name, str) or not name:
            raise detail_inset.DetailInsetError("invalid engine file name in build-inputs.json")
        _hex64(digest, "engine[%s]" % name)
    artifacts = receipt.get("artifacts")
    if not isinstance(artifacts, dict):
        raise detail_inset.DetailInsetError("build-inputs.json must record artifact hashes")
    recorded_video = _hex64(artifacts.get("lesson.mp4"), "artifacts[lesson.mp4]")

    files = {}
    for name in TRACKED_FILES:
        path = course_dir / name
        if not path.is_file():
            raise detail_inset.DetailInsetError("missing build file for inset provenance: %s" % name)
        files[name] = sha256_file(path)
    if files["lesson.mp4"] != recorded_video:
        raise detail_inset.DetailInsetError(
            "build-inputs.json lesson.mp4 digest disagrees with the actual master video")
    built_sha = course_dir / "built.sha256"
    if built_sha.is_file():
        try:
            built_course = built_sha.read_text(encoding="utf8").strip()
        except OSError as error:
            raise detail_inset.DetailInsetError("cannot read built.sha256: %s" % error)
        if built_course and built_course != course_sha:
            raise detail_inset.DetailInsetError(
                "built.sha256 disagrees with build-inputs.json course_sha256")
    root = Path(repo_root) if repo_root is not None else ROOT
    runtime_engine = _runtime_engine_subset(engine, root)
    return {
        "schema": SCHEMA,
        "course_sha256": course_sha,
        "engine_sha256": hashlib.sha256(canonical(runtime_engine)).hexdigest(),
        "planner_sha256": _planner_sha256(root),
        "pipeline_sha256": pipeline_sha,
        "files": files,
    }


def _validate_identity_shape(identity, where="provenance"):
    if not isinstance(identity, dict):
        raise detail_inset.DetailInsetError("missing or malformed inset %s" % where)
    if identity.get("schema") != SCHEMA:
        raise detail_inset.DetailInsetError("missing or malformed inset %s: wrong schema" % where)
    for key in ("course_sha256", "engine_sha256", "planner_sha256", "pipeline_sha256"):
        _hex64(identity.get(key), "%s.%s" % (where, key))
    files = identity.get("files")
    if not isinstance(files, dict) or set(files) != set(TRACKED_FILES):
        raise detail_inset.DetailInsetError("missing or malformed inset %s.files" % where)
    for name, digest in files.items():
        _hex64(digest, "%s.files[%s]" % (where, name))
    return identity


def validate_provenance(report, current):
    """Require the report's provenance to equal the recomputed current build identity."""
    if not isinstance(report, dict):
        raise detail_inset.DetailInsetError("shadow report must be a JSON object")
    expected = report.get("provenance")
    if not expected:
        raise detail_inset.DetailInsetError("missing inset provenance in shadow report; regenerate the report")
    _validate_identity_shape(expected, "report.provenance")
    _validate_identity_shape(current, "current provenance")
    if expected != current:
        raise detail_inset.DetailInsetError(
            "stale inset plan: report provenance does not match the current course build")
    return True


def runtime_identity(repo_root=ROOT):
    """Current runtime-relevant engine module + pipeline hashes."""
    root = Path(repo_root)
    engine = engine_hashes(root / "engine")
    if not engine:
        raise detail_inset.DetailInsetError("engine directory is empty or missing: %s" % (root / "engine"))
    studio = root / "studio.py"
    if not studio.is_file():
        raise detail_inset.DetailInsetError("studio.py not found: %s" % studio)
    runtime_engine = _runtime_engine_subset(engine, root)
    return {
        "schema": SCHEMA,
        "engine_sha256": hashlib.sha256(canonical(runtime_engine)).hexdigest(),
        "planner_sha256": _planner_sha256(root),
        "pipeline_sha256": sha256_file(studio),
    }


def validate_runtime_identity(provenance, repo_root=ROOT):
    """Reject encoding if the current engine/pipeline differs from the build identity."""
    _validate_identity_shape(provenance, "provenance")
    current = runtime_identity(repo_root)
    if (provenance.get("engine_sha256") != current["engine_sha256"]
            or provenance.get("planner_sha256") != current["planner_sha256"]
            or provenance.get("pipeline_sha256") != current["pipeline_sha256"]):
        raise detail_inset.DetailInsetError(
            "stale inset plan: runtime engine/pipeline/planner differs from the current build provenance")
    return True
