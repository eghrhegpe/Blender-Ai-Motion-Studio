"""Cross-platform test runner: the same commands on Windows, macOS and Linux.

    python run_tests.py               # default: core gates (blocking) + audits (warn-only), offline
    python run_tests.py --strict      # promote audits (docs, performance contracts) to blocking
    python run_tests.py --browser     # also build a tiny synthetic course and exercise it in a real browser
    python run_tests.py --full        # also run tests/test_lessons.py: full builds of cup/chair/desk/bow (slow)
    python run_tests.py --share       # also run tests/test_share.py (optional share assets, ~2.5 min)
    python run_tests.py --research    # also run tests/test_bow_transfer.py + tests/test_bow_repair.py (~3 min)
    python run_tests.py --all         # release pass: --browser --full --share --research --strict
    python run_tests.py --fast        # CI fast gate: pure-Python unit tests only (no Blender/docs/site nitpicks)
    python run_tests.py --geometry    # narrow gate for vessel/geometry changes: pure-Python proof suite only (~15 s)
    python run_tests.py --changed [BASE]  # incremental gate: pick suites from changed-path domains (default BASE: origin/master)
    python run_tests.py --plan        # with --changed: print selected domains/suites without running them
    python run_tests.py --evidence PATH  # write JSON evidence (resolved SHAs, inputs, suites, result, environment)
    python run_tests.py --keep-going  # report independent suites after failure; still exit nonzero
    python run_tests.py --blender /path/to/blender --browser-path /path/to/chrome

Change-scoped BASE and evidence rules:
    - feature branch / dev task: BASE = origin/master (or the frozen SHA from the task start)
    - single commit: BASE = <sha>^ (its parent)
    - multi-commit acceptance: BASE = the frozen SHA saved when the round started
    - mainline integration: BASE = the last verified SHA
    Evidence records requested_base, resolved base_sha / merge_base, start and end HEAD,
    dirty/untracked file hashes, source_identity and inputs_stable. result is one of
    pass | fail | no-changes | invalid. Reuse evidence only when source identity and the
    relevant diff are unchanged; dirty evidence must not be treated as a clean-commit proof.
    Boundary snapshots cannot detect mutate-restore races or ignored/external input changes.
    A clean_commit_evidence flag requires every selected suite to PASS (no advisory WARN).

Gate responsibilities (three tiers):
    gate    - the core tutorial promise (build, replay, publish). Blocking; stops at first failure unless --keep-going.
    audit   - engineering hygiene (docs links, performance contracts). Runs by default, warns only;
              --strict, --strict-docs, --strict-site or --strict-perf makes it blocking.
    opt-in  - slow, optional-feature or research suites; runs only with its flag.

Test suite classification lives next to each test module (no central test list):
    - `tests/test_*.py` with no directive is auto-discovered as an ordinary fast unit test;
      adding one requires no change to run_tests.py.
    - Special tiers declare a comment near the top of the module:
          # test-suite: blender [order=N]
          # test-suite: unit geometry [order=N]
          # test-suite: audit strict_docs script [order=N]   (or `module`)
          # test-suite: opt-in share [order=N]               (full / share / research)
          # test-suite: course      (order comes from courses/*/course-gate.json)
          # test-suite: manual      (helpers/standalone scripts outside gates)
      `order=N` is optional and preserves deterministic execution order; new
      unannotated tests run afterwards in alphabetical order.

Tool lookup goes through engine/toolchain.py (PATH -> MOTION_STUDIO_BLENDER / MOTION_STUDIO_BROWSER ->
standard install locations), so no test hard-codes a Windows or Linux path.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, BROWSER_ENV, find_blender, browser_launch_options
from scripts.course_gates import MANIFEST, PHASES, discover_course_gates, retired_course_gates
from tests.runner.registry import load_registry, path_matches
from tests.runner import cache as suite_cache

# Test scheduling is discovery-driven.  Ordinary fast tests need no central registration;
# special tiers (Blender/browser/slow/audit/opt-in) carry a directive comment at the top of
# their module so ownership and metadata stay together.
SUITE_DIRECTIVE_RE = re.compile(r"^\s*#\s*test-suite:\s*(.+?)\s*$")
SUITE_DIRECTIVE_MAX_LINES = 40
AUDIT_FLAGS = {"strict_docs", "strict_site", "strict_perf"}
OPT_IN_FLAGS = {"full", "share", "research"}

# Runtime scheduler/cache state, configured once by main().
_RUN_WORKERS = 1
_CACHE_ENABLED = False
_CACHE_MANIFEST = None
_CACHE_HASHES = {}
_CACHE_EVENTS = {}
_PENDING_CACHE = []
_CACHE_LOCK = threading.Lock()
_CACHE_KEY_LOCK = threading.Lock()
_PRINT_LOCK = threading.Lock()
_RESOLVED_BLENDER = None
_BLENDER_VERSION = None
_BLENDER_VERSION_CHECKED = False


def _suite_directive(path):
    with path.open(encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if index >= SUITE_DIRECTIVE_MAX_LINES:
                break
            match = SUITE_DIRECTIVE_RE.match(line)
            if match:
                return match.group(1).split()
    return []


def _split_suite_order(tokens, path):
    """Split optional ``order=N`` out of a directive; duplicate/invalid values fail closed."""
    order = None
    core = []
    for token in tokens:
        if token.startswith("order="):
            if order is not None:
                raise ValueError(f"{path.name}: duplicate order metadata: {' '.join(tokens)}")
            try:
                order = int(token.split("=", 1)[1])
            except ValueError as exc:
                raise ValueError(f"{path.name}: invalid order metadata: {' '.join(tokens)}") from exc
            if order < 1:
                raise ValueError(f"{path.name}: order must be positive: {' '.join(tokens)}")
        else:
            core.append(token)
    return core, order


def discover_suites(root=ROOT):
    """Discover test modules by convention plus per-module metadata.

    Files without a directive are ordinary fast unit tests.  Special tiers declare
    ``# test-suite: ...`` in the first lines of the module; unknown directives fail
    closed instead of silently joining the fast gate.  Optional ``order=N`` preserves
    deterministic historical execution order; new tests without it run after ordered
    ones in alphabetical order, so adding an ordinary test never edits a central list.
    """
    test_dir = Path(root) / "tests"
    groups = {"unit": [], "blender": [], "geometry": [], "audits": [],
              "opt_in": {}, "course": [], "manual": []}
    if not test_dir.is_dir():
        return groups
    orders = {"unit": {}, "blender": {}, "geometry": {}, "audits": {}, "opt_in": {},
              "course": {}, "manual": {}}
    for path in sorted(test_dir.glob("test_*.py")):
        module = path.stem
        tokens = _suite_directive(path)
        core, order = _split_suite_order(tokens, path)
        if not core or core[0] == "unit":
            extras = core[1:] if core else []
            if any(extra != "geometry" for extra in extras):
                raise ValueError(f"{path.name}: invalid unit directive: {' '.join(tokens)}")
            groups["unit"].append(module)
            orders["unit"][module] = order
            if "geometry" in extras:
                groups["geometry"].append(module)
                orders["geometry"][module] = order
            continue
        kind = core[0]
        if kind == "blender":
            if len(core) != 1:
                raise ValueError(f"{path.name}: invalid blender directive: {' '.join(tokens)}")
            groups["blender"].append(module)
            orders["blender"][module] = order
        elif kind == "geometry":
            if len(core) != 1:
                raise ValueError(f"{path.name}: invalid geometry directive: {' '.join(tokens)}")
            groups["geometry"].append(module)
            orders["geometry"][module] = order
        elif kind == "audit":
            if (len(core) not in (2, 3) or core[1] not in AUDIT_FLAGS
                    or (len(core) == 3 and core[2] not in {"script", "module"})):
                raise ValueError(f"{path.name}: invalid audit directive: {' '.join(tokens)}")
            flag = core[1]
            mode = core[2] if len(core) == 3 else "script"
            label = f"{module}.py" if mode == "script" else module
            command = ([sys.executable, f"tests/{module}.py"] if mode == "script"
                       else [sys.executable, "-m", "unittest", f"tests.{module}"])
            groups["audits"].append({
                "module": module, "label": label, "command": command, "flag": flag,
            })
            orders["audits"][module] = order
        elif kind == "opt-in":
            if len(core) != 2 or core[1] not in OPT_IN_FLAGS:
                raise ValueError(f"{path.name}: invalid opt-in directive: {' '.join(tokens)}")
            groups["opt_in"].setdefault(core[1], []).append(module)
            orders["opt_in"][module] = order
        elif kind == "course":
            if len(core) != 1 or order is not None:
                raise ValueError(f"{path.name}: course directive takes no extra tokens: {' '.join(tokens)}")
            groups["course"].append(module)
            orders["course"][module] = None
        elif kind in {"manual", "helper"}:
            if len(core) != 1:
                raise ValueError(f"{path.name}: invalid manual directive: {' '.join(tokens)}")
            groups["manual"].append(module)
        else:
            raise ValueError(f"{path.name}: unknown test-suite directive: {' '.join(tokens)}")
    key = lambda group, module: (orders[group].get(module) is None,
                                 orders[group].get(module) or 0, module)
    for group in ("unit", "blender", "geometry", "course", "manual"):
        groups[group].sort(key=lambda module, group=group: key(group, module))
    groups["audits"].sort(key=lambda row: key("audits", row["module"]))
    for flag in groups["opt_in"]:
        groups["opt_in"][flag].sort(key=lambda module: key("opt_in", module))
    return groups

SUITES = discover_suites(ROOT)
SITE_UNIT_LABEL = "site unit tests"


def site_unit_modules():
    """Narrow site scope reuses the ordinary unit discovery, never audit helpers."""
    return tuple(f"tests.{module}" for module in SUITES["unit"]
                 if module.startswith("test_site_"))

# Audits never stop the run unless promoted; the third field names the argparse flag that promotes them.
AUDITS = tuple((row["label"], row["command"], row["flag"]) for row in SUITES["audits"])
# Core gates: if one fails, stop and return non-zero. Keep this about lesson delivery.
FAST_AUDITS = ()  # docs/site checks remain local audits; not blocking CI
FAST_GATES = ("unit tests",)
# Narrow change-scoped gate: pure Python proof modules declared with `# test-suite: unit geometry`.
GEOMETRY_UNIT_TESTS = tuple(f"tests.{module}" for module in SUITES["geometry"])
GATES = (
    ("unit tests", [sys.executable, "-m", "unittest",
                    *[f"tests.{module}" for module in SUITES["unit"]]]),
    *((f"{module}.py", [sys.executable, f"tests/{module}.py"])
      for module in SUITES["blender"]),
)
OPT_IN_SUITES = {
    f"{module}.py": [sys.executable, f"tests/{module}.py"]
    for modules in SUITES["opt_in"].values() for module in modules
}

def _discover_course_gates():
    reserved = {label for label, _ in GATES} | {label for label, *_ in AUDITS} | {SITE_UNIT_LABEL}
    reserved.update({"test_share.py", "test_lessons.py", "test_bow_transfer.py",
                     "test_bow_repair.py", "test_viewer_keyboard.py", "test_transfer_cache.py"})
    gates = discover_course_gates(ROOT, reserved, (domain for domain, *_ in DOMAIN_RULES))
    if Path(ROOT).resolve() == Path(__file__).resolve().parent:
        declared = {f"{module}.py" for module in SUITES["course"]}
        discovered = {gate.label for gate in gates}
        if declared != discovered:
            missing = ", ".join(sorted(discovered - declared)) or "none"
            stale = ", ".join(sorted(declared - discovered)) or "none"
            raise ValueError(f"course gate metadata mismatch: unmarked={missing}; stale={stale}")
    return gates


COURSE_GATE_LABELS = {f"{module}.py" for module in SUITES["course"]}
FULL_LABELS = (tuple(a[0] for a in AUDITS) + ("unit tests",)
               + tuple(g[0] for g in GATES[1:]) + tuple(sorted(COURSE_GATE_LABELS)))
BLENDER_GATE_LABELS = (set(g[0] for g in GATES[1:]) | COURSE_GATE_LABELS
                       | {f"{module}.py" for module in SUITES["opt_in"].get("share", [])})


def _gates(course_gates=None):
    if course_gates is None:
        course_gates = _discover_course_gates()
    ordered = []
    anchors = dict(zip(("test_primitives_stress.py", "test_native_replay.py"), PHASES))
    for label, command in GATES:
        ordered.append((label, command))
        if label in anchors:
            ordered.extend((g.label, [sys.executable, g.script])
                           for g in course_gates if g.phase == anchors[label])
    return tuple(ordered)


def _full_labels(course_gates=None):
    return tuple(a[0] for a in AUDITS) + tuple(label for label, _ in _gates(course_gates))

# Change-domain rules are data: one thematic fragment per slice under
# tests/runner/fragments/*.py, auto-discovered here.  First matching rule wins
# per path (see select_domains); tests/runner/** changes escalate the full
# default suite included by the shared-core fragment.
_REGISTRY = load_registry(root=ROOT)
DOMAIN_RULES = _REGISTRY["DOMAIN_RULES"]


def registry_fragments():
    """Auto-discovered runner fragment filenames (for tests/diagnostics)."""
    return _REGISTRY["fragments"]


# Shared with tests/runner/registry.py so rule validation and runtime routing
# can never disagree about which paths a pattern matches.
_path_matches = path_matches


def _ordered_labels(labels, course_gates):
    order = list(_full_labels(course_gates)) + ["geometry proof tests"] + list(OPT_IN_SUITES)
    order.insert(order.index("unit tests") + 1, SITE_UNIT_LABEL)
    wanted = set(labels)
    if "unit tests" in wanted or not site_unit_modules():
        wanted.discard(SITE_UNIT_LABEL)
    return [label for label in order if label in wanted]


def select_domains(paths, course_gates=None):
    """Map paths to legacy domains and union all matching explicit course gates."""
    if course_gates is None:
        course_gates = _discover_course_gates()
    domains, labels, unmatched = [], [], []
    escalated = False

    def include(domain, rule_labels):
        nonlocal escalated
        if domain not in domains:
            domains.append(domain)
        if rule_labels is None:
            escalated = True
        else:
            labels.extend(rule_labels)
            labels.extend(g.label for g in course_gates if domain in g.depends_on)

    for path in sorted(set(paths)):
        rule = next((r for r in DOMAIN_RULES
                     if any(_path_matches(path, pattern) for pattern in r[1])), None)
        matched = [g for g in course_gates if any(_path_matches(path, pattern) for pattern in g.patterns)]
        parts = path.split("/")
        if (len(parts) == 3 and parts[0] == "courses" and parts[2] == MANIFEST
                and not matched):
            unmatched.append(path)
            escalated = True
            continue
        if rule and rule[0] in {"docs", "site-layout"}:
            include(rule[0], rule[2])
            continue
        if rule and (rule[0] != "course-generic" or not matched):
            include(rule[0], rule[2])
        if matched:
            for gate in matched:
                include(gate.domain, ("test_docs.py", "unit tests", gate.label))
                # Course cohort tags preserve the pre-migration union even when
                # the modified file belongs to only one test in the cohort.
                for cohort in gate.depends_on:
                    if cohort.startswith("course-") and cohort not in domains:
                        include(cohort, ("test_docs.py", "unit tests"))
        elif rule is None:
            unmatched.append(path)
            escalated = True
    if escalated:
        domains.append("full-gate")
        return {"domains": domains, "labels": _ordered_labels(list(_full_labels(course_gates)) + labels, course_gates),
                "escalated_full_gate": True, "unmatched": unmatched}
    return {"domains": domains, "labels": _ordered_labels(labels, course_gates),
            "escalated_full_gate": False, "unmatched": []}


def _git_output(root, *args):
    proc = subprocess.run(["git", *args], cwd=str(root), capture_output=True)
    if proc.returncode != 0:
        message = os.fsdecode(proc.stderr or proc.stdout or b"git failed").strip().splitlines()
        raise RuntimeError(message[-1] if message else "git failed")
    return os.fsdecode(proc.stdout)


def _z_paths(output):
    return [part for part in output.split("\0") if part]


def _status_paths(root):
    """Staged, unstaged, deleted, renamed (both sides), and untracked (non-ignored) paths."""
    output = _git_output(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    tokens = output.split("\0")
    paths = []
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        paths.append(path)
        if code[0] in "RC" or code[1] in "RC":
            if i < len(tokens) and tokens[i]:
                paths.append(tokens[i])
                i += 1
    return paths


def resolve_base(ref, root=ROOT):
    """Resolve requested BASE to (base_sha, merge_base_sha, head_sha)."""
    if ".." in ref:
        raise RuntimeError("--changed expects a single BASE, not A..B; check out the intended candidate first")
    base_sha = _git_output(root, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").strip()
    head = _git_output(root, "rev-parse", "--verify", "HEAD^{commit}").strip()
    merge_base = _git_output(root, "merge-base", base_sha, head).strip()
    return base_sha, merge_base, head


def _changed_between(base_sha, head, root=ROOT):
    output = _git_output(root, "diff", "--name-only", "-z", "--no-renames", base_sha, head)
    paths = set(_z_paths(output))
    paths.update(_status_paths(root))
    return sorted(p for p in paths if p)


def collect_change_set(ref, root=ROOT):
    """Resolve BASE once and collect branch + staged/unstaged/untracked changes."""
    base_sha, merge_base, head = resolve_base(ref, root)
    return {
        "requested_base": ref,
        "base_sha": base_sha,
        "merge_base": merge_base,
        "head": head,
        "changed_files": _changed_between(merge_base, head, root),
    }


def collect_changed_paths(ref, root=ROOT):
    """Changed paths in resolved BASE..HEAD plus dirty/staged/untracked worktree changes."""
    return collect_change_set(ref, root)["changed_files"]


def _hash_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_identity(root=ROOT):
    """HEAD + content digest of dirty/untracked files; ignores .gitignored files."""
    head = _git_output(root, "rev-parse", "--verify", "HEAD^{commit}").strip()
    if not _commit_sha(head):
        raise RuntimeError("Git did not return a valid HEAD commit")
    dirty_files = sorted(set(_status_paths(root)))
    file_hashes = {}
    for rel in dirty_files:
        target = Path(root) / rel
        if target.is_symlink():
            file_hashes[rel] = "symlink:" + hashlib.sha256(os.fsencode(os.readlink(target))).hexdigest()
        elif target.is_file():
            file_hashes[rel] = _hash_file(target)
        elif target.exists():
            file_hashes[rel] = "non-file"
        else:
            file_hashes[rel] = "deleted"
    digest = hashlib.sha256()
    for rel in sorted(file_hashes):
        digest.update(rel.encode("utf-8", "surrogateescape") + b"\0")
        digest.update(file_hashes[rel].encode("ascii") + b"\n")
    worktree_digest = digest.hexdigest()
    dirty = bool(dirty_files)
    return {
        "head": head,
        "dirty": dirty,
        "dirty_files": dirty_files,
        "file_hashes": file_hashes,
        "worktree_digest": worktree_digest,
        "identity": head if not dirty else f"{head}+dirty:{worktree_digest}",
    }


def build_scope_suites(labels, *, full_gate, strict=False, audit_promotions=None, course_gates=None):
    """Instantiate suites for selected labels; audits block unless full_gate keeps legacy advisory mode."""
    promotions = audit_promotions or {}
    wanted = set(labels)
    suites = []
    for label, command, flag in AUDITS:
        if label in wanted:
            required = bool(strict or promotions.get(flag)) if full_gate else True
            suites.append((label, command, required))
    if SITE_UNIT_LABEL in wanted and "unit tests" not in wanted:
        modules = site_unit_modules()
        if modules:  # bare unittest would discover unrelated tests
            suites.append((SITE_UNIT_LABEL, [sys.executable, "-m", "unittest", *modules], True))
    for label, command in _gates(course_gates):
        if label in wanted:
            suites.append((label, command, True))
    if "geometry proof tests" in wanted:
        suites.append(("geometry proof tests",
                       [sys.executable, "-m", "unittest", *GEOMETRY_UNIT_TESTS], True))
    for label, command in OPT_IN_SUITES.items():
        if label in wanted:
            suites.append((label, command, True))
    return suites


def _commit_sha(value):
    return (isinstance(value, str) and len(value) in (40, 64)
            and all(c in "0123456789abcdef" for c in value))


def capture_source(root=ROOT):
    """Unavailable source identity is an explicit invalid state, never clean."""
    try:
        snapshot = source_identity(root)
        if not _commit_sha(snapshot.get("head")) or not snapshot.get("identity"):
            raise RuntimeError("missing verified source identity")
        return snapshot
    except (RuntimeError, OSError, UnicodeError) as exc:
        return {"head": None, "identity": None, "dirty": None, "source_error": str(exc)}


def source_matches(before, after):
    return bool(before and after and not before.get("source_error") and not after.get("source_error")
                and _commit_sha(before.get("head")) and before.get("head") == after.get("head")
                and before.get("identity") and before["identity"] == after.get("identity")
                and before.get("dirty") is not None and before.get("dirty") == after.get("dirty"))


def write_evidence(path, record):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    # The caller must choose a new path. Preserve arbitrary Git filename bytes
    # as JSON escapes, and never replace a previous report.
    with target.open("x", encoding="utf-8") as handle:
        json.dump(record, handle, ensure_ascii=True, indent=2)


_TOP_LEVEL_PARALLEL = False


def _suite_uses_blender(label):
    base = label.split("::", 1)[0]
    return base not in ({"unit tests", "site unit tests", "geometry proof tests"}
                        | {row[0] for row in AUDITS})


def _cache_blender_signature():
    global _BLENDER_VERSION, _BLENDER_VERSION_CHECKED
    if not _BLENDER_VERSION_CHECKED:
        _BLENDER_VERSION_CHECKED = True
        if _RESOLVED_BLENDER:
            try:
                proc = subprocess.run([str(_RESOLVED_BLENDER), "--version"], capture_output=True,
                                      text=True, errors="replace", timeout=15)
                lines = (proc.stdout or proc.stderr or "").strip().splitlines()
                _BLENDER_VERSION = lines[0] if lines else "unknown"
            except (OSError, subprocess.SubprocessError):
                _BLENDER_VERSION = "unavailable"
    return _RESOLVED_BLENDER, _BLENDER_VERSION


def _suite_cache_provenance(label, command, cwd):
    global _CACHE_MANIFEST
    if not _CACHE_ENABLED:
        return None
    with _CACHE_KEY_LOCK:
        if _CACHE_MANIFEST is None:
            _CACHE_MANIFEST = suite_cache.manifest_paths(ROOT)
        if _suite_uses_blender(label):
            blender, version = _cache_blender_signature()
        else:
            # Pure-Python suites are defined as not probing Blender; ambient
            # Blender configuration, if set, still binds through the env filter.
            blender, version = None, "not-probed"
        try:
            return suite_cache.build_key(label, command, cwd, manifest=_CACHE_MANIFEST,
                                         hashes=_CACHE_HASHES, env=os.environ,
                                         blender=blender, blender_version=version)
        except Exception:
            # Cache is an optimization only; unknown inputs always fall back to a rerun.
            return None


def _unit_parts(command):
    try:
        marker = [str(part) for part in command].index("-m")
    except ValueError:
        return None
    parts = [str(part) for part in command]
    if marker + 1 >= len(parts) or parts[marker + 1] != "unittest":
        return None
    modules = parts[marker + 2:]
    if not modules or not all(part.startswith("tests.") for part in modules):
        return None
    return parts[:marker + 2], modules


_UNITTEST_SKIP_SUMMARY_RE = re.compile(r"\bOK\s+\([^)]*\bskipped=(\d+)")
_UNITTEST_SKIP_WRAPPER = """\
import json, os, sys, unittest
out = os.environ.get("GATE_SKIP_PROBE")
class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.skipped_ids = []
    def addSkip(self, test, reason):
        self.skipped_ids.append(test.id())
        super().addSkip(test, reason)
runner = unittest.TextTestRunner(resultclass=Result)
result = runner.run(unittest.defaultTestLoader.loadTestsFromNames(sys.argv[1:]))
if out:
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(sorted(result.skipped_ids), handle)
raise SystemExit(0 if result.wasSuccessful() else 1)
"""


def _is_unittest_command(command):
    parts = [str(part) for part in command or []]
    return any(parts[i] == "-m" and i + 1 < len(parts) and parts[i + 1] == "unittest"
               for i in range(len(parts) - 1))


def _unittest_skipped_count(output):
    matches = list(_UNITTEST_SKIP_SUMMARY_RE.finditer(output or ""))
    return int(matches[-1].group(1)) if matches else 0


def _distribute(items, workers):
    count = max(1, min(workers, len(items)))
    return [chunk for chunk in ([items[i::count] for i in range(count)]) if chunk]


def _unit_chunks(command, workers):
    parsed = _unit_parts(command)
    if not parsed:
        return None
    prefix, modules = parsed
    if len(modules) < 2:
        return None
    return prefix, _distribute(modules, workers)


def _run_unit_chunks(label, command, cwd, workers, prefix, chunks, parse_skips=False):
    def one(index, modules):
        started = time.time()
        probe_path = None
        env = None
        if parse_skips:
            fd, probe_path = tempfile.mkstemp(prefix="gate-skips-", suffix=".json")
            os.close(fd)
            env = dict(os.environ)
            env["GATE_SKIP_PROBE"] = probe_path
            cmd = [str(prefix[0]), "-c", _UNITTEST_SKIP_WRAPPER, *modules]
        else:
            cmd = [*prefix, *modules]
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, env=env,
                              text=True, encoding="utf-8", errors="replace")
        elapsed = time.time() - started
        skipped = None
        if parse_skips and proc.returncode == 0:
            try:
                raw = Path(probe_path).read_text(encoding="utf-8")
                skipped = json.loads(raw) if raw.strip() else None
            except (OSError, ValueError):
                skipped = None
            finally:
                try:
                    os.unlink(probe_path)
                except OSError:
                    pass
        return index, proc.returncode, proc.stdout, proc.stderr, elapsed, skipped

    results = [None] * len(chunks)
    with ThreadPoolExecutor(max_workers=len(chunks), thread_name_prefix="unit-chunk") as pool:
        futures = {pool.submit(one, i, chunk): i for i, chunk in enumerate(chunks)}
        for future in as_completed(futures):
            result = future.result()
            results[result[0]] = result
    skip_map = {}
    for index, code, out, err, elapsed, skipped in results:
        with _PRINT_LOCK:
            print(f"=== unit chunk {index + 1}/{len(chunks)}: "
                  f"{'PASS' if code == 0 else f'FAIL (exit {code})'} in {elapsed:.1f}s "
                  f"({len(chunks[index])} modules)", flush=True)
            if out:
                sys.stdout.write(out)
                sys.stdout.flush()
            if err:
                sys.stderr.write(err)
                sys.stderr.flush()
        if parse_skips and code == 0:
            if not isinstance(skipped, list):
                # Fail closed when the skip probe cannot report a reliable result.
                skip_map.update({module: "unittest skip status unavailable"
                                 for module in chunks[index]})
            elif skipped:
                attributed = {}
                unattributed = []
                for test_id in skipped:
                    module = next((name for name in chunks[index]
                                   if test_id == name or test_id.startswith(name + ".")), None)
                    if module:
                        attributed[module] = "unittest skipped"
                    else:
                        unattributed.append(test_id)
                if unattributed:
                    skip_map.update({module: "unittest skipped (unattributed)"
                                     for module in chunks[index]})
                else:
                    skip_map.update(attributed)
    skipped_count = None
    if parse_skips and all(isinstance(result[5], list) for result in results):
        skipped_count = sum(len(result[5]) for result in results)
    return all(result[1] == 0 for result in results), skip_map, skipped_count


def _run_unit_cached(label, command, cwd, started):
    """Cache unit modules individually, then run only misses in parallel chunks."""
    parsed = _unit_parts(command)
    if not parsed:
        return None
    prefix, modules = parsed
    hits = {}
    pending = []
    misses = []
    for module in modules:
        module_label = f"{label}::{module}"
        module_command = [*prefix, module]
        provenance = _suite_cache_provenance(module_label, module_command, cwd)
        entry = None
        if provenance and provenance.get("key"):
            entry = suite_cache.lookup(provenance["key"], module_label, module_command)
        if entry:
            hits[module] = {
                "status": "hit",
                "evidence": "reused_cache",
                "executed_this_run": False,
                "tests_skipped": entry.get("tests_skipped", 0),
                "key": provenance["key"],
                "stored_at": entry.get("stored_at"),
                "stored_source_identity": entry.get("source_identity"),
                "dependencies_digest": provenance.get("dependencies_digest"),
                "dependencies_count": provenance.get("dependencies_count"),
            }
        else:
            misses.append(module)
            pending.append((module, module_label, module_command, provenance))
    module_state = dict(hits)
    for module in misses:
        module_state[module] = {"status": "miss", "evidence": "executed",
                                "executed_this_run": True}
    event = {"status": "hit" if not misses else "miss",
             "evidence": "reused_cache" if not misses else "executed",
             "executed_this_run": bool(misses),
             "hits": len(hits), "misses": len(misses), "modules": module_state}
    with _CACHE_LOCK:
        _CACHE_EVENTS[label] = event
    if not misses:
        with _PRINT_LOCK:
            print(f"=== {label}: CACHE HIT {len(hits)}/{len(modules)} modules in "
                  f"{time.time() - started:.1f}s", flush=True)
        return True
    with _PRINT_LOCK:
        print(f"=== {label}: module cache {len(hits)}/{len(modules)} hit, "
              f"{len(misses)} to run", flush=True)
    workers = 1 if _TOP_LEVEL_PARALLEL else _RUN_WORKERS
    chunks = _distribute(misses, workers)
    ok, skip_map, skipped_count = _run_unit_chunks(
        label, command, cwd, workers, prefix, chunks, parse_skips=True)
    event["tests_skipped"] = skipped_count
    if ok:
        uncacheable = {module: skip_map[module] for module in misses if module in skip_map}
        if uncacheable:
            with _PRINT_LOCK:
                print(f"=== {label}: skipped tests in {len(uncacheable)} module(s); "
                      f"success evidence not cached: {', '.join(sorted(uncacheable))}", flush=True)
        with _CACHE_LOCK:
            for module, module_label, module_command, provenance in pending:
                entry_state = {
                    "status": "miss",
                    "evidence": "executed",
                    "executed_this_run": True,
                    "key": provenance.get("key") if provenance else None,
                    "dependencies_digest": provenance.get("dependencies_digest") if provenance else None,
                    "dependencies_count": provenance.get("dependencies_count") if provenance else None,
                }
                if module in uncacheable:
                    entry_state.update({"cacheable": False,
                                        "skip_reason": uncacheable[module]})
                    module_state[module] = entry_state
                elif provenance and provenance.get("key"):
                    entry_state["cacheable"] = True
                    _PENDING_CACHE.append((module_label, provenance, 0.0))
                    module_state[module] = entry_state
        event["cacheable"] = not uncacheable
        if uncacheable:
            event["uncacheable_modules"] = sorted(uncacheable)
    return ok


def run(label, command, cwd=ROOT, required=True):
    """Run one suite; optional content-cache hit and unit-module chunk parallelism."""
    started = time.time()
    with _PRINT_LOCK:
        print(f"\n=== {label}: {' '.join(map(str, command))}", flush=True)
    if _CACHE_ENABLED and label == "unit tests" and command is not None:
        cached_result = _run_unit_cached(label, command, cwd, started)
        if cached_result is not None:
            elapsed = time.time() - started
            with _PRINT_LOCK:
                print(f"=== {label}: {'PASS' if cached_result else 'FAIL'} in {elapsed:.1f}s", flush=True)
            if not cached_result and not required:
                return None
            return cached_result
    provenance = None
    if _CACHE_ENABLED and command is not None and label == "test_docs.py":
        # Markdown links can target arbitrary paths, including ignored files
        # outside the cache manifest. Always check the live checkout.
        with _CACHE_LOCK:
            _CACHE_EVENTS[label] = {
                "status": "miss", "evidence": "executed", "executed_this_run": True,
                "cacheable": False, "skip_reason": "dynamic documentation targets",
            }
    elif _CACHE_ENABLED and command is not None:
        provenance = _suite_cache_provenance(label, command, cwd)
        if provenance and provenance.get("key"):
            entry = suite_cache.lookup(provenance["key"], label, command)
            if entry:
                elapsed = time.time() - started
                info = {
                    "status": "hit",
                    "evidence": "reused_cache",
                    "executed_this_run": False,
                    "tests_skipped": entry.get("tests_skipped", 0),
                    "key": provenance["key"],
                    "stored_at": entry.get("stored_at"),
                    "stored_source_identity": entry.get("source_identity"),
                    "dependencies_digest": provenance.get("dependencies_digest"),
                    "dependencies_count": provenance.get("dependencies_count"),
                }
                with _CACHE_LOCK:
                    _CACHE_EVENTS[label] = info
                with _PRINT_LOCK:
                    print(f"=== {label}: CACHE HIT in {elapsed:.1f}s "
                          f"(key={provenance['key'][:12]})", flush=True)
                return True
    unit_workers = 1 if _TOP_LEVEL_PARALLEL else _RUN_WORKERS
    prefix_chunks = _unit_chunks(command, unit_workers) if label == "unit tests" and unit_workers > 1 else None
    unittest_suite = _is_unittest_command(command)
    suite_output = ""
    if prefix_chunks:
        prefix, chunks = prefix_chunks
        ok, _, _ = _run_unit_chunks(label, command, cwd, _RUN_WORKERS, prefix, chunks)
        code = 0 if ok else 1
    elif _TOP_LEVEL_PARALLEL and command is not None:
        proc = subprocess.run([str(part) for part in command], cwd=cwd, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        code = proc.returncode
        suite_output = (proc.stdout or "") + (proc.stderr or "")
        with _PRINT_LOCK:
            if proc.stdout:
                sys.stdout.write(proc.stdout)
                sys.stdout.flush()
            if proc.stderr:
                sys.stderr.write(proc.stderr)
                sys.stderr.flush()
    elif unittest_suite and _CACHE_ENABLED and command is not None:
        proc = subprocess.run([str(part) for part in command], cwd=cwd, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        code = proc.returncode
        suite_output = (proc.stdout or "") + (proc.stderr or "")
        with _PRINT_LOCK:
            if proc.stdout:
                sys.stdout.write(proc.stdout)
                sys.stdout.flush()
            if proc.stderr:
                sys.stderr.write(proc.stderr)
                sys.stderr.flush()
    else:
        code = subprocess.run([str(part) for part in command], cwd=cwd).returncode
    elapsed = time.time() - started
    ok = code == 0
    if not ok and not required:
        with _PRINT_LOCK:
            print(f"=== {label}: ADVISORY (exit {code}) in {elapsed:.1f}s — not blocking", flush=True)
        return None
    with _PRINT_LOCK:
        print(f"=== {label}: {'PASS' if ok else f'FAIL (exit {code})'} in {elapsed:.1f}s", flush=True)
    if ok and _CACHE_ENABLED and provenance and provenance.get("key"):
        skipped_count = _unittest_skipped_count(suite_output) if unittest_suite else 0
        event = {
            "status": "miss",
            "evidence": "executed",
            "executed_this_run": True,
            "key": provenance["key"],
            "dependencies_digest": provenance.get("dependencies_digest"),
            "dependencies_count": provenance.get("dependencies_count"),
        }
        if skipped_count:
            event.update({"cacheable": False, "skip_reason": "unittest skipped",
                          "tests_skipped": skipped_count})
            with _PRINT_LOCK:
                print(f"=== {label}: {skipped_count} test(s) skipped; success evidence not cached",
                      flush=True)
        else:
            event["cacheable"] = True
            with _CACHE_LOCK:
                _PENDING_CACHE.append((label, provenance, elapsed))
        with _CACHE_LOCK:
            _CACHE_EVENTS[label] = event
    return ok

def browser_smoke(*, course_only=False):
    """Build a two-step lesson in a temp dir and check keyboard + playback assertions in a browser."""
    with tempfile.TemporaryDirectory(prefix="motion-smoke-") as tmp:
        work = Path(tmp)
        shutil.copytree(ROOT / "engine", work / "engine", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copy2(ROOT / "studio.py", work / "studio.py")
        source = work / "courses/block/block.json"
        source.parent.mkdir(parents=True)
        lesson = dict(title="方块", chapters=[dict(title="形状", steps=[
            dict(cmd="ADD", title="添加方块",
                 narration="方块以原点为中心，在 X、Y、Z 三个方向上等长。"),
            dict(cmd="S Z 0.3", title="压薄方块")])])
        source.write_text(json.dumps(lesson), encoding="utf-8")
        if not run("smoke build", [sys.executable, "studio.py", "build", "block"], cwd=work):
            return False
        html = work / "build/block/output/block/index.html"
        keyboard = [sys.executable, "tests/test_viewer_keyboard.py", html]
        if course_only:
            keyboard.append("--course-only")
        if not run("browser keyboard smoke", keyboard):
            return False
        probe = (
            "import json, sys; from pathlib import Path\n"
            "sys.path.insert(0, sys.argv[1]); import test_lessons\n"
            "from playwright.sync_api import sync_playwright\n"
            "out = Path(sys.argv[2]); meta = json.loads((out/'lesson.meta.json').read_text(encoding='utf8'))\n"
            "with sync_playwright() as pw:\n"
            "    browser = test_lessons.launch_browser(pw)\n"
            "    test_lessons.playback(browser, out/'index.html', len(meta['steps']), sum(len(s['cues']) for s in meta['steps']))\n"
            "    browser.close()\n"
            "print('playback OK')\n")
        if not run("browser playback smoke", [sys.executable, "-c", probe, ROOT / "tests", html.parent]):
            return False
        if course_only:
            return True
        return run("browser transfer cache smoke", [sys.executable, "tests/test_transfer_cache.py"])


def _parse_jobs(value):
    if str(value).strip().lower() == "auto":
        return max(1, min(4, os.cpu_count() or 1))
    try:
        workers = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("--jobs must be a positive integer or 'auto'") from exc
    if workers < 1:
        raise ValueError("--jobs must be >= 1")
    return workers


def _mode_name(args):
    if args.changed is not None:
        return "changed"
    if args.geometry:
        return "geometry"
    if args.fast:
        return "fast"
    return "all" if args.all else "default"


def _evidence_record(args, blender, changed_info, suites, status, result, source_before, source_after=None):
    source_before = source_before or {}
    source_after = source_after if source_after is not None else source_before
    info = changed_info or {}
    cache_events = list(_CACHE_EVENTS.values())
    module_hits = sum(event.get("hits", 0) for event in cache_events if "modules" in event)
    module_misses = sum(event.get("misses", 0) for event in cache_events if "modules" in event)
    suite_hits = sum(1 for event in cache_events if event.get("status") == "hit")
    suite_misses = sum(1 for event in cache_events if event.get("status") == "miss")
    any_reuse = bool(suite_hits or module_hits)
    any_executed = bool(suite_misses or module_misses)
    evidence_origin = ("reused_cache" if any_reuse and not any_executed else
                       "executed" if any_executed and not any_reuse else
                       "mixed" if any_reuse and any_executed else "none")
    return {
        "schema": 1,
        "command": [str(part) for part in [Path(sys.argv[0]).name, *sys.argv[1:]]],
        "mode": _mode_name(args),
        "head": source_before.get("head"),
        "test_start_head": source_before.get("head"),
        "test_end_head": source_after.get("head"),
        "dirty": source_before.get("dirty"),
        "dirty_files": source_before.get("dirty_files", []),
        "file_hashes": source_before.get("file_hashes", {}),
        "worktree_digest": source_before.get("worktree_digest"),
        "source_identity": source_before.get("identity"),
        "inputs_stable": source_matches(source_before, source_after),
        "source_error_start": source_before.get("source_error"),
        "source_error_end": source_after.get("source_error"),
        "clean_commit_evidence": bool(result == "pass" and suites and source_before.get("dirty") is False
                                     and source_matches(source_before, source_after)
                                     and all(status.get(label) == "pass" for label, _, _ in suites)),
        "requested_base": info.get("requested_base"),
        "base_sha": info.get("base_sha"),
        "merge_base": info.get("merge_base"),
        "selected_head": info.get("head"),
        "changed_files": info.get("changed_files"),
        "domains": info.get("domains"),
        "retired_course_gates": info.get("retired_course_gates", []),
        "escalated_full_gate": info.get("escalated_full_gate"),
        "cache": {
            "enabled": bool(_CACHE_ENABLED),
            "hits": suite_hits,
            "misses": suite_misses,
            "reused": suite_hits,
            "executed": suite_misses,
            "module_hits": module_hits,
            "module_misses": module_misses,
            "uncacheable": sum(1 for event in cache_events
                               if event.get("cacheable") is False),
        },
        "evidence_origin": evidence_origin,
        "tests_executed_this_run": any(event.get("executed_this_run")
                                       for event in cache_events),
        "suites": [{
            "label": label,
            "command": [str(part) for part in command] if command is not None else None,
            "required": required,
            "status": status.get(label, "not-run"),
            **({"cache": _CACHE_EVENTS[label]} if label in _CACHE_EVENTS else {}),
        } for label, command, required in suites],
        "result": result,
        "environment": {
            "python": sys.version.split()[0],
            "platform": sys.platform,
            "blender": blender if blender is not None else os.environ.get(BLENDER_ENV),
        },
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--browser", action="store_true", help="include the synthetic browser smoke test")
    parser.add_argument("--full", action="store_true", help="include the slow full-lesson suite (tests/test_lessons.py)")
    parser.add_argument("--share", action="store_true", help="include tests/test_share.py (optional share assets, ~2.5 min)")
    parser.add_argument("--research", action="store_true",
                        help="include tests/test_bow_transfer.py and tests/test_bow_repair.py (research suites, ~3 min)")
    parser.add_argument("--strict", action="store_true", help="treat all audit checks as blocking gates")
    parser.add_argument("--strict-docs", action="store_true",
                        help="treat tests/test_docs.py as blocking (implied by --strict)")
    parser.add_argument("--strict-site", action="store_true",
                        help="treat tests/test_site_build.py as blocking (implied by --strict)")
    parser.add_argument("--strict-perf", action="store_true",
                        help="treat performance audits as blocking (implied by --strict)")
    parser.add_argument("--all", action="store_true",
                        help="release pass: --browser --full --share --research --strict")
    parser.add_argument("--fast", action="store_true",
                        help="CI fast gate: pure-Python unit tests only (no Blender/docs/site nitpicks)")
    parser.add_argument("--geometry", action="store_true",
                        help="narrow pure-Python geometry/vessel proof gate without unrelated slow suites")
    parser.add_argument("--changed", nargs="?", const="origin/master", default=None, metavar="BASE",
                        help="change-scoped gate: pick suites from paths changed vs BASE (default origin/master)")
    parser.add_argument("--plan", action="store_true",
                        help="with --changed: print the selected domains/suites without running tests")
    parser.add_argument("--evidence", metavar="PATH",
                        help="write a JSON evidence record (SHA, changed paths, suites, result, environment)")
    parser.add_argument("--blender", help=f"Blender executable or command (sets {BLENDER_ENV} for children)")
    parser.add_argument("--browser-path", help=f"browser executable or channel (sets {BROWSER_ENV} for children)")
    parser.add_argument("--keep-going", action="store_true",
                        help="run other requested suites after failure without changing the exit status")
    parser.add_argument("--jobs", default="auto", metavar="N|auto",
                        help="worker count for independent suites and unit-test chunks (default: auto, up to 4)")
    parser.add_argument("--no-cache", action="store_true",
                        help="disable content-addressed success evidence cache")
    args = parser.parse_args()
    if args.plan and args.changed is None:
        parser.error("--plan requires --changed")
    if args.plan and args.evidence:
        parser.error("--plan does not run tests; omit --evidence")
    if args.evidence and os.path.lexists(args.evidence):
        parser.error("--evidence must use a new output path")
    if args.fast and (args.all or args.browser or args.full or args.share or args.research):
        parser.error("--fast is the lightweight CI profile and cannot be combined with "
                     "--all/--browser/--full/--share/--research")
    if args.geometry and (args.fast or args.all or args.browser or args.full or args.share or args.research):
        parser.error("--geometry is a narrow profile and cannot be combined with "
                     "--fast/--all/--browser/--full/--share/--research")
    if args.changed is not None and (args.fast or args.geometry or args.all or args.browser
                                     or args.full or args.share or args.research):
        parser.error("--changed is a change-scoped profile and cannot be combined with "
                     "--fast/--geometry/--all/--browser/--full/--share/--research")
    if args.all:
        args.strict = args.strict_docs = args.strict_site = args.strict_perf = True
        args.browser = args.full = args.share = args.research = True
    if args.blender:
        os.environ[BLENDER_ENV] = args.blender
    if args.browser_path:
        os.environ[BROWSER_ENV] = args.browser_path

    global _RUN_WORKERS, _CACHE_ENABLED, _CACHE_MANIFEST, _CACHE_HASHES
    global _CACHE_EVENTS, _PENDING_CACHE, _RESOLVED_BLENDER, _BLENDER_VERSION
    global _BLENDER_VERSION_CHECKED, _TOP_LEVEL_PARALLEL
    try:
        _RUN_WORKERS = _parse_jobs(args.jobs)
    except ValueError as exc:
        parser.error(str(exc))
    _CACHE_MANIFEST = None
    _CACHE_HASHES = {}
    _CACHE_EVENTS = {}
    _PENDING_CACHE = []
    _RESOLVED_BLENDER = None
    _BLENDER_VERSION = None
    _BLENDER_VERSION_CHECKED = False
    _TOP_LEVEL_PARALLEL = False

    changed_info = None
    check_source = args.changed is not None or bool(args.evidence)
    source_before = capture_source(ROOT) if check_source else None
    cache_before = None
    _CACHE_ENABLED = False
    if suite_cache.enabled() and not args.no_cache and not args.plan:
        cache_before = source_before if check_source else capture_source(ROOT)
        if cache_before and not cache_before.get("source_error"):
            _CACHE_ENABLED = True

    def invalid_source(reason, after, suites=()):
        print(f"ERROR: {reason}; evidence invalidated.", file=sys.stderr)
        if args.evidence:
            record = _evidence_record(args, None, changed_info, suites, {}, "invalid",
                                      source_before, after)
            record["invalid_reason"] = reason
            record["inputs_stable"] = False
            write_evidence(args.evidence, record)
            print(f"Evidence written (invalid): {args.evidence}")
        return 1

    if check_source and not source_matches(source_before, source_before):
        return invalid_source("source identity unavailable before planning", source_before)

    try:
        course_gates = () if args.fast or args.geometry else _discover_course_gates()
    except ValueError as exc:
        parser.error(f"course gate registry: {exc}")

    if args.changed is not None:
        try:
            change_set = collect_change_set(args.changed, ROOT)
        except RuntimeError as exc:
            parser.error(f"--changed: {exc}")
        changed_paths = change_set["changed_files"]
        changed_info = select_domains(changed_paths, course_gates)
        try:
            retired = retired_course_gates(ROOT, change_set["merge_base"], changed_paths, course_gates)
        except (ValueError, subprocess.SubprocessError) as exc:
            return invalid_source(f"cannot compare course gate registry: {exc}", capture_source(ROOT))
        changed_info.update({
            "requested_base": change_set["requested_base"],
            "base_sha": change_set["base_sha"],
            "merge_base": change_set["merge_base"],
            "head": change_set["head"],
            "changed_files": changed_paths,
            "retired_course_gates": retired,
        })
        if retired:
            return invalid_source("course gates removed: " + ", ".join(retired) +
                                  "; review intentional retirement separately", capture_source(ROOT))
        if change_set["head"] != source_before["head"]:
            return invalid_source("selected HEAD differs from initial checkout",
                                  capture_source(ROOT))
        print(f"Change-scoped gate (requested base={args.changed}): {len(changed_paths)} changed path(s)", flush=True)
        print(f"Base SHA: {change_set['base_sha'][:12]} -> merge-base {change_set['merge_base'][:12]}; "
              f"HEAD {change_set['head'][:12]}")
        if not changed_paths:
            snapshot = capture_source(ROOT)
            if not source_matches(source_before, snapshot) or snapshot.get("dirty"):
                return invalid_source("source changed or is dirty despite empty selection", snapshot)
            print("No changed paths; nothing to verify.")
            if args.evidence:
                record = _evidence_record(args, None, changed_info, [], {}, "no-changes",
                                          source_before, snapshot)
                write_evidence(args.evidence, record)
                print(f"Evidence written (no-changes): {args.evidence}")
            return 0
        print("Domains: " + (", ".join(changed_info["domains"]) or "none"))
        for path in changed_paths:
            print(f"  changed: {path}")
        print("Selected suites: " + ", ".join(changed_info["labels"]))
        if changed_info["escalated_full_gate"]:
            print("Escalated to full default gate (shared core contract or unmatched path; specialty suites kept).")
        if args.plan:
            snapshot = capture_source(ROOT)
            if not source_matches(source_before, snapshot):
                return invalid_source("source changed during planning", snapshot)
            return 0

    blender = None
    blender_labels = {label for label, _ in _gates(course_gates)[1:]} | {"test_share.py"}
    needs_blender = (args.changed is None
                     or bool(set((changed_info or {}).get("labels", ())) & blender_labels))
    if args.geometry:
        print("Geometry gate: pure-Python geometry/vessel proof suite (no Blender/docs/site)", flush=True)
    elif args.fast:
        print("Fast gate: pure-Python unit tests (no Blender/browser/docs/site audit/perf probes)", flush=True)
    elif args.changed is not None and not needs_blender:
        pass
    else:
        blender = find_blender()
        _RESOLVED_BLENDER = blender
        print("Blender:", blender or "NOT FOUND (pass --blender or set " + BLENDER_ENV + ")")
        if args.browser or args.full:
            try:
                print("Browser launch options:", browser_launch_options())
            except FileNotFoundError as exc:
                parser.error(str(exc))
        if not blender:
            print("warning: Blender-dependent tests will fail until Blender is available", flush=True)

    if args.changed is not None:
        promotions = {"strict_docs": args.strict_docs, "strict_site": args.strict_site,
                      "strict_perf": args.strict_perf}
        suites = build_scope_suites(changed_info["labels"],
                                    full_gate=changed_info["escalated_full_gate"],
                                    strict=args.strict, audit_promotions=promotions,
                                    course_gates=course_gates)
    elif args.geometry:
        command = [sys.executable, "-m", "unittest", *GEOMETRY_UNIT_TESTS]
        suites = [("geometry proof tests", command, True)]
    elif args.fast:
        # Keep this list small: add a suite here only when it is pure Python, deterministic and fast.
        suites = [(label, command, True) for label, command, flag in AUDITS if label in FAST_AUDITS]
        suites.extend((label, command, True) for label, command in GATES if label in FAST_GATES)
    else:
        suites = [(label, command, args.strict or getattr(args, flag))
                  for label, command, flag in AUDITS]
        suites.extend((label, command, True) for label, command in _gates(course_gates))
        if args.browser:
            suites.append(("browser smoke", None, True))
        if args.full:
            for module in SUITES["opt_in"].get("full", []):
                command = [sys.executable, f"tests/{module}.py"]
                if args.browser:
                    command.append("--browser")
                label = "full lessons" if module == "test_lessons" else f"{module}.py"
                suites.append((label, command, True))
        if args.share:
            for module in SUITES["opt_in"].get("share", []):
                label = f"{module}.py"
                suites.append((label, OPT_IN_SUITES[label], True))
        if args.research:
            for module in SUITES["opt_in"].get("research", []):
                label = f"{module}.py"
                suites.append((label, OPT_IN_SUITES[label], True))

    if check_source:
        pre_execution = capture_source(ROOT)
        if not source_matches(source_before, pre_execution):
            return invalid_source("source changed or unavailable before execution", pre_execution, suites)
    results = []
    not_reached = []
    failed = False
    workers = min(_RUN_WORKERS, max(1, len(suites)))
    parallel_suites = (args.keep_going and workers > 1 and len(suites) > 1
                       and all(command is not None for _, command, _ in suites))
    # Only top-level suites are independent. The browser smoke still needs
    # its small course build to succeed before running its browser assertions.
    if parallel_suites:
        print(f"Parallel suites: {workers} workers", flush=True)
        _TOP_LEVEL_PARALLEL = True
        try:
            def execute(item):
                label, command, required = item
                return browser_smoke() if command is None else run(label, command, required=required)

            by_index = {}
            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="suite") as pool:
                futures = {pool.submit(execute, item): index for index, item in enumerate(suites)}
                for future in as_completed(futures):
                    by_index[futures[future]] = future.result()
            results = [(suites[i][0], by_index[i]) for i in range(len(suites))]
            failed = any(ok is False for _, ok in results)
        finally:
            _TOP_LEVEL_PARALLEL = False
    else:
        for label, command, required in suites:
            if failed and not args.keep_going:
                not_reached.append(label)
                continue
            ok = browser_smoke() if command is None else run(label, command, required=required)
            results.append((label, ok))
            failed |= ok is False

    print("\n==== summary ====")
    for label, ok in results:
        state = "WARN" if ok is None else "PASS" if ok else "FAIL"
        print(f"{state}  {label}")
    for label in not_reached:
        print(f"SKIP  {label}")
    if any(ok is None for _, ok in results):
        print("Audit checks reported issues; rerun with --strict to make them blocking.")
    if not_reached:
        print("Stopped at the first failure.")
    if args.geometry:
        print("Not run (geometry gate): Blender integration, docs/site audits, performance probes and opt-in suites; "
              "run `python run_tests.py --fast` or the default gate when those areas change.")
    elif args.fast:
        print("Not run (fast gate): Blender/browser suites, perf probes and opt-in suites; "
              "run `python run_tests.py --strict --keep-going` locally before release.")
    elif args.changed is not None:
        print("Not run (change-scoped gate): only suites mapped to changed paths were executed; "
              "run `--all` for release and use `--changed` again after relevant changes.")
    else:
        skipped = []
        if not args.browser:
            skipped.append("browser smoke (--browser)")
        if not args.full:
            skipped.append("full lessons (--full)")
        if not args.share:
            skipped.append("test_share.py (--share)")
        if not args.research:
            skipped.append("test_bow_transfer.py + test_bow_repair.py (--research)")
        if skipped:
            print("Not run (opt-in): " + ", ".join(skipped))
    source_after = capture_source(ROOT) if check_source else source_before
    inputs_stable = not check_source or source_matches(source_before, source_after)
    if not inputs_stable:
        print("WARNING: source inputs changed during the test run; evidence invalidated.")
    if _CACHE_ENABLED and _PENDING_CACHE:
        if check_source:
            cache_stable = inputs_stable
            cache_source = (source_after or {}).get("identity")
        else:
            cache_after = capture_source(ROOT)
            cache_stable = source_matches(cache_before, cache_after)
            cache_source = cache_after.get("identity") if cache_after else None
        with _CACHE_LOCK:
            pending = list(_PENDING_CACHE)
        for label, provenance, elapsed in pending:
            if not cache_stable:
                _CACHE_EVENTS[label] = dict(_CACHE_EVENTS.get(label, {}), stored=False,
                                            reason="source changed during run")
                continue
            try:
                suite_cache.store(provenance, elapsed, source_identity=cache_source)
                _CACHE_EVENTS[label] = dict(_CACHE_EVENTS.get(label, {}), stored=True)
            except OSError:
                _CACHE_EVENTS[label] = dict(_CACHE_EVENTS.get(label, {}), stored=False,
                                            reason="cache write failed")
        if not cache_stable:
            print("Cache writes skipped: source changed during run.", flush=True)
    if args.evidence:
        status = {label: ("warn" if ok is None else "pass" if ok else "fail")
                  for label, ok in results}
        status.update({label: "not-run" for label in not_reached})
        result = "invalid" if not inputs_stable else ("fail" if failed else "pass")
        record = _evidence_record(args, blender, changed_info, suites, status, result,
                                  source_before, source_after)
        write_evidence(args.evidence, record)
        print(f"Evidence written: {args.evidence}")
    return 1 if (failed or not inputs_stable) else 0


if __name__ == "__main__":
    sys.exit(main())
