"""Content-addressed success evidence cache for run_tests.py.

The cache is deliberately conservative: a key binds the suite command, runner
and helper files, every Python import reachable from the suite's test files,
all engine files, scripts (except for reviewed units), course directories, documentation inputs
where referenced, installed Python package metadata, and the
Python/Blender/environment signature.  Unknown or unavailable inputs fall back
to a rerun; failed or warning suites, and unittest modules with skipped tests,
are never stored.  Cache entries only hold executed-pass evidence and include
their provenance.
"""
from __future__ import annotations

import ast
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

CACHE_SCHEMA = "v2"
ENV_DISABLE = "MOTION_STUDIO_TEST_CACHE"
ENV_DIR = "MOTION_STUDIO_TEST_CACHE_DIR"
VOLATILE_ENV = {
    "PWD", "OLDPWD", "SHLVL", "_", "TERM", "COLUMNS", "LINES", "RANDOM",
    "SECONDS", "TMPDIR", "TMP", "TEMP", "MOTION_STUDIO_TEST_CACHE",
    "MOTION_STUDIO_TEST_CACHE_DIR", "MOTION_STUDIO_TEST_JOBS",
}
# Only result-relevant configuration participates in the key.  Desktop/session
# secrets and shell bookkeeping change every invocation and must never poison
# cache hits; they also cannot affect the headless test contracts.
ENV_KEYS = {
    "PATH", "PYTHONPATH", "PYTHONHASHSEED", "PYTHONIOENCODING", "PYTHONNOUSERSITE",
    "PYTHONUTF8", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "VIRTUAL_ENV", "CONDA_PREFIX",
}
ENV_PREFIXES = ("MOTION_STUDIO_", "BLENDER", "BROWSER", "PLAYWRIGHT", "PUPPETEER")
COURSE_RE = re.compile(r"courses/([A-Za-z0-9][A-Za-z0-9_-]*)")
GENERIC_COURSE_RE = re.compile(r"[\"']courses[\"']|courses/manifest\.json|course_catalog")


def enabled(env=None):
    env = os.environ if env is None else env
    return str(env.get(ENV_DISABLE, "1")).strip().lower() not in {"0", "false", "off", "no"}


def cache_root(env=None):
    env = os.environ if env is None else env
    explicit = env.get(ENV_DIR)
    if explicit:
        return Path(explicit).expanduser()
    if sys.platform == "win32":
        base = env.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "motion-studio" / "test-gate"
    base = env.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "motion-studio" / "test-gate"


def _sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _sha_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def manifest_paths(root):
    root = Path(root)
    try:
        proc = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=str(root), capture_output=True, timeout=20)
        if proc.returncode == 0:
            paths = {os.fsdecode(x) for x in proc.stdout.split(b"\0") if x}
            return sorted(paths)
    except (OSError, subprocess.SubprocessError):
        pass
    # Fallback for non-git fixtures: walk working tree, skip generated/cache dirs.
    skip = {".git", "build", "releases", "_site", "__pycache__", ".venv"}
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        for name in filenames:
            found.append((Path(dirpath) / name).relative_to(root).as_posix())
    return sorted(found)


def _local_modules(root, manifest):
    """Map dotted and bare import names to every matching local source file."""
    root = Path(root)
    mapping = {}
    for rel in manifest:
        if not rel.endswith(".py") or rel.startswith("courses/"):
            continue
        module = rel[:-3].replace("/", ".")
        mapping.setdefault(module, set()).add(rel)
        if module.endswith(".__init__"):
            mapping.setdefault(module.removesuffix(".__init__"), set()).add(rel)
        stem = Path(rel).stem
        if rel.startswith(("engine/", "tests/", "scripts/", "tools/", "perf/", "workbench/")):
            mapping.setdefault(stem, set()).add(rel)
    return mapping


def _test_files(label, command, root):
    root = Path(root)
    found = []
    for arg in command:
        text = str(arg)
        path = None
        if text.startswith("tests/") and text.endswith(".py"):
            path = root / text
        elif re.fullmatch(r"tests\.[A-Za-z0-9_]+", text):
            path = root / (text.replace(".", "/") + ".py")
        if path and path.is_file():
            found.append(path.relative_to(root).as_posix())
    return sorted(set(found))


@lru_cache(maxsize=4096)
def _read_cached(path_str, mtime_ns, size):
    try:
        return Path(path_str).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _read_text(path):
    try:
        st = path.stat()
    except OSError:
        return None
    return _read_cached(str(path), st.st_mtime_ns, st.st_size)


@lru_cache(maxsize=4096)
def _parse_imports_cached(path_str, root_str, mtime_ns, size):
    path = Path(path_str)
    root = Path(root_str)
    text = _read_cached(path_str, mtime_ns, size)
    if text is None:
        return ()
    try:
        tree = ast.parse(text, filename=path_str)
    except (SyntaxError, ValueError):
        return ()
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                pkg_parts = list(path.relative_to(root).with_suffix("").parts[:-node.level])
                if module:
                    pkg_parts.extend(module.split("."))
                module = ".".join(pkg_parts)
            names.append(module)
            names.extend(f"{module}.{alias.name}" if module else alias.name
                         for alias in node.names if alias.name != "*")
    return tuple(names)


def _imports(path, root):
    try:
        st = path.stat()
    except OSError:
        return []
    return list(_parse_imports_cached(str(path), str(root), st.st_mtime_ns, st.st_size))


def _closure(test_files, root, manifest):
    root = Path(root)
    module_map = _local_modules(root, manifest)
    queue = list(test_files)
    seen = set()
    while queue:
        rel = queue.pop()
        if rel in seen:
            continue
        seen.add(rel)
        # Importing a dotted test or dependency also executes parent packages.
        for parent_path in Path(rel).parents:
            initializer = (parent_path / "__init__.py").as_posix()
            if parent_path.parts and initializer in module_map.get(
                    ".".join(parent_path.parts), ()):
                queue.append(initializer)
        path = root / rel
        if not path.is_file():
            continue
        for name in _imports(path, root):
            if not name:
                continue
            candidates = set(module_map.get(name, ()))
            parent = name.rsplit(".", 1)[0] if "." in name else ""
            if parent:
                candidates.update(module_map.get(parent, ()))
            for candidate in sorted(candidates):
                if candidate not in seen:
                    queue.append(candidate)
    return sorted(seen)


# Reviewed modules independent of scripts/ outside runner imports. Re-audit the entire local import closure
# before updating a digest. Any drift restores full scripts/ coverage.
_REVIEWED_UNITS = {
    "tests.test_geometry_clearance": "5978812129451f3d12be01e3fab77092eabf4e21bb05dccc2c54ce4799745bb3",
    "tests.test_geometry_intent": "004d04d3a15702cfa900147a7b44b4a16c7772033be48c89c6396ed4d9aea569",
    "tests.test_geometry_math": "607a70917b74208b4fd1f44eb801317446f9daa34bba8a0b1730bfe8347ff67d",
    "tests.test_geometry_structure": "2fb2403504b9c5485736db2fc9fbb02a18426088e077bd5c2765380ab1de019d",
    "tests.test_teaching_numbers": "8ac1d4db1bd6753eaa0cd7385e2cf16afe6c80c53baa22b5276c6b1b3bdb6c39",
    "tests.test_vessel_geometry": "e4d766cce6329a4518324827d892ada50f68c2e9d8420d055319b9ba2e473ef1",
    "tests.test_vessel_rim_generalization": "bb12fcdb36da7c265fe9f60407c2c873472ede7d644a48f525f2835d4b0af5e3",
    "tests.test_vessel_stress_generalization": "baf218e571560164e6798c73dafcc157cb3d1067afda4e069786c5d51605b1df",
    "tests.test_zero_rule_l1": "d01aeb7ad3ff2f0dba7761a8910e46cf7e7d633f91758252a69e13d72ba5a65f",
    "tests.test_zero_rule_l2": "02cd23fd0142827d1cb5d67e8880ef52006cf5fb1f382ac3b6015ee26c8806c0",
    # Fixed resource reads only. Keep docs, workbench and course inputs bound.
    "tests.test_character_r9": "9826994b7760c68245bce3b91f16ed031da6b4fcdbe3f5eb365f6d261af58dfe",
    "tests.test_character_r10": "5d27c18ba0aca995ad72ce88d20fc549bc73d668ec50bf00135433c5bbe9451f",
    "tests.test_character_r11": "4c02e9cdde43e2b983df86f9c8a5860eb86b9350ef82c9cacb9606f6563d4951",
    "tests.test_character_r12": "14e63c404986aef520f39e3ccfc120b7772a368b519307feacb0aac2c0cce153",
    "tests.test_face_characters": "7603ddea7c409e3644347128ad9a172e6eb41fecdbbbd1cf9af8cb527b23505c",
    "tests.test_face_shaping": "67bc5aa46cc8bd68066060cf7c0d6b6b643d7a7e05065e38dfe2f991fa905abc",
    "tests.test_face_sliders": "2d0214565c4634f2d369a6ba55d6375c2e27e13da717f458337ec5a7378695c6",
}


def _closure_digest(root, closure):
    sources = {rel: _read_text(root / rel) for rel in closure}
    if not sources or None in sources.values():
        return None
    return hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()


def _reviewed_unit(label, command, root, closure):
    module = label.removeprefix("unit tests::")
    return (module in _REVIEWED_UNITS and label == "unit tests::" + module
            and list(command) == [sys.executable, "-m", "unittest", module]
            and _closure_digest(root, closure) == _REVIEWED_UNITS[module])


def _selected_files(label, command, root, manifest):
    root = Path(root)
    explicit = set()
    tests = _test_files(label, command, root)
    closure = _closure(tests, root, manifest)
    explicit.update(tests)
    explicit.update(closure)

    # Even reviewed tests share the runner's course gate discovery imports.
    reviewed = _reviewed_unit(label, command, root, closure)
    if reviewed:
        explicit.update(_closure(["run_tests.py"], root, manifest))
    explicit.add("studio.py")
    explicit.add("run_tests.py")
    for rel in manifest:
        if rel.startswith(("engine/", "tests/runner/")) or (not reviewed and rel.startswith("scripts/")):
            explicit.add(rel)
        if rel in ("pyproject.toml", "setup.cfg", "pytest.ini", "requirements.txt"):
            explicit.add(rel)

    course_dirs = {Path(rel).parts[1] for rel in manifest
                   if rel.startswith("courses/") and len(Path(rel).parts) >= 3}
    manifest_set = set(manifest)
    course_files = {rel for rel in manifest if rel.startswith("courses/") and rel.count("/") == 1}
    id_pattern = None
    if course_dirs:
        ids = sorted(course_dirs, key=len, reverse=True)
        id_pattern = re.compile(r"(?<![A-Za-z0-9_-])(" + "|".join(re.escape(i) for i in ids)
                                + r")(?![A-Za-z0-9_-])")
    referenced = set()
    exact_courses = set()
    referenced_dirs = set()
    include_docs = label == "test_docs.py"
    include_site = label in {"test_site_build.py", "site unit tests"}
    all_courses = False
    keep_readme = include_docs
    for rel in sorted(set(closure) | set(tests)):
        path = root / rel
        text = _read_text(path)
        if text is None:
            continue
        # A docs/media/ asset path alone doesn't imply a repository-wide
        # Markdown scan. Keep broad coverage for links, globs and indexes.
        if ("docs/" in text.replace("docs/media/", "") or ".md" in text.lower()
                or "README" in text or "glob(" in text):
            keep_readme = True
        if "tests/fixtures/" in text:
            explicit.update(item for item in manifest
                            if item.startswith("tests/fixtures/") and item in text)
        for match in COURSE_RE.findall(text):
            if match in course_dirs:
                referenced.add(match)
            elif f"courses/{match}" in manifest_set:
                exact_courses.add(f"courses/{match}")
        if id_pattern is not None:
            referenced.update(id_pattern.findall(text))
        for part in Path(rel).parts[:2]:
            if rel.startswith("courses/") and part in course_dirs:
                referenced.add(part)
        if GENERIC_COURSE_RE.search(text):
            all_courses = True
        # COURSE_RE only captures the stem of a top-level file like catalog.json.
        exact_courses.update(item for item in course_files if item in text)
        for prefix in ("tools/", "workbench/", "perf/", "docs/"):
            # Also cover Path joins such as ROOT / "docs" / "media".
            if prefix in text or any(q + prefix[:-1] + q in text for q in ("'", '"')):
                referenced_dirs.add(prefix)
        if "docs_index" in text or rel.endswith("test_docs.py"):
            include_docs = keep_readme = True
        if "site.json" in text:
            include_site = True
        for root_file in ("AGENTS.md", "README.md", "pyproject.toml", "requirements.txt"):
            if root_file in text:
                exact_courses.add(root_file)
    # Site pages can include README.md indirectly via site.json.
    if include_docs or "docs/" in referenced_dirs:
        referenced_dirs.add("docs/")
        for rel in manifest:
            if rel == "README.md" and not (keep_readme or include_site):
                continue
            if rel.endswith(".md"):
                explicit.add(rel)
    if all_courses:
        referenced = course_dirs
        exact_courses.update(course_files)
    for cid in sorted(referenced):
        for rel in manifest:
            if rel.startswith(f"courses/{cid}/"):
                explicit.add(rel)
    for rel in sorted(exact_courses):
        if rel in manifest_set:
            explicit.add(rel)
    for prefix in sorted(referenced_dirs):
        for rel in manifest:
            if rel.startswith(prefix):
                explicit.add(rel)
    explicit.add("courses/manifest.json")
    if include_site and "site.json" in manifest_set:
        explicit.add("site.json")
    # Keep only files present in the manifest (tracked or untracked, incl. deletions).
    roots = {rel for rel in explicit if rel in manifest_set}
    return sorted(roots)


def _blender_signature(blender, version_output):
    return {"executable": str(blender) if blender else "missing",
            "version": version_output or "unavailable"}


@lru_cache(maxsize=8)
def _installed_packages_digest(sys_path):
    """Fingerprint installed Python package metadata without importing packages."""
    names = []
    for entry in sys_path:
        if not entry or not os.path.isdir(entry):
            continue
        try:
            with os.scandir(entry) as items:
                for item in items:
                    if item.name.endswith((".dist-info", ".egg-info")):
                        names.append(item.name)
        except OSError:
            continue
    return _sha_bytes("\n".join(sorted(names)).encode("utf-8"))


def _environment_signature(env, sys_extra):
    clean = {}
    for key, value in sorted(env.items()):
        if key in VOLATILE_ENV:
            continue
        if key in ENV_KEYS or key.startswith(ENV_PREFIXES):
            clean[key] = value
    payload = {"python": sys.version.split()[0], "implementation": sys.implementation.name,
               "platform": sys.platform,
               "python_packages": _installed_packages_digest(tuple(sys.path)),
               "env": clean}
    payload.update(sys_extra or {})
    return payload


def build_key(label, command, root, *, manifest=None, hashes=None, env=None,
              blender=None, blender_version=None):
    """Return provenance and content key for one suite run.

    ``hashes`` is an optional shared path->sha256 cache so multiple suites in a
    single run hash each file at most once.  Missing files are bound as
    ``"missing"``; unreadable files fail closed by returning ``key=None``.
    """
    root = Path(root).resolve()
    env = os.environ if env is None else env
    manifest = manifest_paths(root) if manifest is None else manifest
    if hashes is None:
        hashes = {}
    if not hashes:
        # Share parsing within a snapshot only. Checkouts can preserve size and mtime.
        _read_cached.cache_clear()
        _parse_imports_cached.cache_clear()
    dependencies = _selected_files(label, command, root, manifest)
    dep_hashes = {}
    try:
        for rel in dependencies:
            if rel not in hashes:
                target = root / rel
                hashes[rel] = _sha_file(target) if target.is_file() else "missing"
            dep_hashes[rel] = hashes[rel]
    except OSError:
        return {"key": None, "error": "dependency hash unavailable", "label": label}
    command_sig = [str(part) for part in command]
    environment = _environment_signature(env, {
        "blender": _blender_signature(blender, blender_version),
    })
    payload = {
        "schema": CACHE_SCHEMA,
        "label": label,
        "command": command_sig,
        "dependencies": dep_hashes,
        "environment": environment,
    }
    canonical = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    key = _sha_bytes(canonical.encode("utf-8"))
    return {"key": key, "label": label, "command": command_sig,
            "dependencies_digest": _sha_bytes(canonical.encode("utf-8")),
            "dependencies_count": len(dep_hashes),
            "environment": environment,
            "dependencies": dep_hashes}


def entry_path(key, root=None):
    return cache_root(root) / CACHE_SCHEMA / key[:2] / f"{key}.json"


def lookup(key, label=None, command=None, root=None):
    """Return verified pass provenance for ``key`` or None.  Any corruption/mismatch misses."""
    if not key:
        return None
    path = entry_path(key, root)
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(entry, dict):
        return None
    if entry.get("schema") != CACHE_SCHEMA or entry.get("key") != key or entry.get("status") != "pass":
        return None
    if entry.get("execution_evidence") != "executed_pass" or entry.get("tests_skipped") != 0:
        return None
    if label is not None and entry.get("label") != label:
        return None
    if command is not None and entry.get("command") != [str(part) for part in command]:
        return None
    return entry


def store(provenance, elapsed, source_identity=None, root=None, timestamp=None):
    """Atomically store pass evidence; failures never call this."""
    key = provenance.get("key")
    if not key:
        return None
    entry = {
        "schema": CACHE_SCHEMA,
        "key": key,
        "label": provenance.get("label"),
        "command": provenance.get("command"),
        "status": "pass",
        "execution_evidence": "executed_pass",
        "tests_skipped": 0,
        "elapsed": round(float(elapsed), 3),
        "stored_at": timestamp or __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime()),
        "source_identity": source_identity,
        "dependencies_digest": provenance.get("dependencies_digest"),
        "dependencies_count": provenance.get("dependencies_count"),
        "environment": provenance.get("environment"),
        "dependencies": provenance.get("dependencies"),
    }
    path = entry_path(key, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(entry, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return entry
