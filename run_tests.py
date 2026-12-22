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
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, BROWSER_ENV, find_blender, browser_launch_options
from scripts.course_gates import MANIFEST, PHASES, discover_course_gates, retired_course_gates

# Test scheduling is discovery-driven.  Ordinary fast tests need no central registration;
# special tiers (Blender/browser/slow/audit/opt-in) carry a directive comment at the top of
# their module so ownership and metadata stay together.
SUITE_DIRECTIVE_RE = re.compile(r"^\s*#\s*test-suite:\s*(.+?)\s*$")
SUITE_DIRECTIVE_MAX_LINES = 40
AUDIT_FLAGS = {"strict_docs", "strict_site", "strict_perf"}
OPT_IN_FLAGS = {"full", "share", "research"}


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
    reserved = {label for label, _ in GATES} | {label for label, *_ in AUDITS}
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

# Change-domain rules: first shared rule wins per path, with matching course
# registrations unioned unless the path is docs/site-only.
# None means "escalate to the complete default gate"; unmatched paths do the same.
DOMAIN_RULES = (
    ("shared-core", (
        "run_tests.py", "scripts/course_gates.py", "tests/test_run_tests.py", "tests/test_dependency_boundary.py",
        "tests/test_tool_convergence.py",
        "engine/geometry_math.py", "engine/geometry_structure.py", "engine/geometry_pool.py",
        "engine/topology_math.py", "engine/lesson_ir.py", "engine/check.py", "engine/export.py",
        "engine/native_replay.py", "engine/scene.py", "engine/mesh_ops.py", "engine/cut.py",
        "engine/timeline.py", "engine/contract_ledger.py", "studio.py",
        "tests/test_edits.py", "tests/test_topology_ops.py", "tests/test_primitives_stress.py",
        "tests/test_native_replay.py", "tests/test_native_signature.py",
        "tests/test_native_calibration.py", "tests/test_course.py",
        "requirements*.txt", "pyproject.toml", "pytest.ini", "setup.cfg"), None),
    ("site-layout", (
        "site.json", "scripts/site_build.py", "scripts/site_markdown.py", "scripts/course_projects.py", "tests/test_site_build.py",
        "courses/catalog.json", "courses/*/catalog-entry.json", "courses/projects.json", "courses/*/projects.json",
        "tools/verify_home_reading.py", "tools/verify_narrow_pages.py", "docs/media/**"),
     ("test_docs.py", "test_site_build.py")),
    ("docs", ("*.md", "docs/**"), ("test_docs.py",)),
    ("cli-diagnostics", (
        "engine/errors.py", "tests/test_errors.py",
        "tests/test_studio_cli.py", "tests/test_studio_timing.py"),
     ("test_docs.py", "unit tests")),
    ("geometry-vessel", (
        "engine/vessel_geometry.py", "engine/vessel_probe.py", "engine/vessel_evidence_core.py",
        "engine/geometry_intent.py", "engine/teaching_numbers.py", "tests/test_teaching_numbers.py",
        "courses/goblet/vessel_probe.py",
        "courses/goblet_cavity/vessel_probe.py", "scripts/geo_generalization_*.py"),
     ("test_docs.py", "test_site_build.py", "unit tests", "test_goblet_intent.py",
      "test_goblet_mutations.py", "test_goblet_variants.py", "test_goblet_parametric.py",
      "test_goblet_intent_plan.py", "test_lathe_generalization.py", "test_feedback_stability.py",
      "test_feedback_trust.py", "test_expressiveness_audit.py")),
    ("geometry-fast", (
        "tests/synthetic_vessels.py", "tests/test_geometry_*.py", "tests/test_vessel_*.py",
        "tests/test_auto_intent_mutations.py", "tests/test_intent_mutations.py",
        "tests/test_semantics_ledger.py", "tests/test_novel_defect_bench.py",
        "tests/test_bench_viewer_geometry.py"),
     ("test_docs.py", "test_site_build.py", "unit tests")),
    ("render-share", ("engine/share.py", "tests/test_share.py"), ("unit tests", "test_share.py")),
    ("render-runtime", (
        "engine/render.py", "engine/film.py", "engine/page.py", "engine/overlay.py"),
     ("test_docs.py", "test_site_build.py", "unit tests", "test_native_replay.py", "test_course.py")),
    ("player-runtime", (
        "engine/viewer.js", "engine/playback.js", "engine/camera.js", "engine/assist.js"),
     ("test_docs.py", "test_site_build.py", "unit tests", "test_course.py", "test_share.py")),
    ("render-layout", (
        "engine/render_plan.py", "engine/presentation.py", "engine/theme.py", "engine/themes/**",
        "engine/op_hud.py", "engine/viewer.css", "engine/transfer.html",
        "tests/test_render_plan.py", "tests/test_render_trace.py",
        "tests/test_render_scope_probe.py", "tests/test_theme.py",
        "tests/test_theme_preview.py", "tests/test_overlay_plan.py", "tests/test_preferences.py",
        "tests/test_render_dependency.py"),
     ("test_docs.py", "test_site_build.py", "unit tests")),
    ("course-goblet", (
        "courses/goblet/**", "courses/goblet_cavity/**", "tests/test_goblet_*.py"),
     ("test_docs.py", "unit tests", "test_goblet_intent.py", "test_goblet_mutations.py",
      "test_goblet_variants.py", "test_goblet_parametric.py", "test_goblet_intent_plan.py",
      "test_lathe_generalization.py")),
    ("course-lathe-intent", (
        "courses/lathe_intent/**", "tests/test_lathe_generalization.py", "tests/test_feedback_stability.py",
        "tests/test_feedback_trust.py", "tests/test_expressiveness_audit.py"),
     ("test_docs.py", "test_lathe_generalization.py", "test_feedback_stability.py", "test_feedback_trust.py",
      "test_expressiveness_audit.py")),
    ("course-bow", ("courses/bow/**",), ("test_docs.py", "unit tests")),
    ("straight-clearance", ("engine/geometry_clearance.py", "tests/test_geometry_clearance.py"),
     ("unit tests",)),
    ("course-generic", ("courses/**",), ("test_docs.py", "unit tests", "test_course.py")),
)


def _path_matches(path, pattern):
    """Match repo-relative POSIX paths; '<dir>/**' also matches nested files."""
    if pattern.endswith("/**"):
        base = pattern[:-3]
        return path == base or path.startswith(base + "/")
    return fnmatch.fnmatchcase(path, pattern)


def _ordered_labels(labels, course_gates):
    order = list(_full_labels(course_gates)) + ["geometry proof tests"] + list(OPT_IN_SUITES)
    wanted = set(labels)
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


def run(label, command, cwd=ROOT, required=True):
    """Run one suite. Advisory runs (required=False) return None on failure instead of False."""
    print(f"\n=== {label}: {' '.join(map(str, command))}", flush=True)
    started = time.time()
    code = subprocess.run([str(part) for part in command], cwd=cwd).returncode
    elapsed = time.time() - started
    ok = code == 0
    if not ok and not required:
        print(f"=== {label}: ADVISORY (exit {code}) in {elapsed:.1f}s — not blocking", flush=True)
        return None
    print(f"=== {label}: {'PASS' if ok else f'FAIL (exit {code})'} in {elapsed:.1f}s", flush=True)
    return ok


def browser_smoke():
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
        if not run("browser keyboard smoke", [sys.executable, "tests/test_viewer_keyboard.py", html]):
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
        return run("browser transfer cache smoke", [sys.executable, "tests/test_transfer_cache.py"])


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
        "suites": [{
            "label": label,
            "command": [str(part) for part in command] if command is not None else None,
            "required": required,
            "status": status.get(label, "not-run"),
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

    changed_info = None
    check_source = args.changed is not None or bool(args.evidence)
    source_before = capture_source(ROOT) if check_source else None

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
        print("Fast gate: pure-Python unit tests (no Blender/browser/docs/site/perf probes)", flush=True)
    elif args.changed is not None and not needs_blender:
        pass
    else:
        blender = find_blender()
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
    # Only top-level suites are independent. The browser smoke still needs
    # its small course build to succeed before running its browser assertions.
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
