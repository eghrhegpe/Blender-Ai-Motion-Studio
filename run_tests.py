"""Cross-platform test runner: the same commands on Windows, macOS and Linux.

    python run_tests.py               # default: core gates (blocking) + audits (warn-only), offline
    python run_tests.py --strict      # promote audits (docs, performance contracts) to blocking
    python run_tests.py --browser     # also build a tiny synthetic course and exercise it in a real browser
    python run_tests.py --full        # also run tests/test_lessons.py: full builds of cup/chair/desk/bow (slow)
    python run_tests.py --share       # also run tests/test_share.py (optional share assets, ~2.5 min)
    python run_tests.py --research    # also run tests/test_bow_transfer.py + tests/test_bow_repair.py (~3 min)
    python run_tests.py --all         # release pass: --browser --full --share --research --strict
    python run_tests.py --fast        # CI fast gate: docs, static site and pure-Python unit tests only (no Blender)
    python run_tests.py --geometry    # narrow gate for vessel/geometry changes: pure-Python proof suite only (~15 s)
    python run_tests.py --changed [BASE]  # incremental gate: pick suites from changed-path domains (default BASE: origin/master)
    python run_tests.py --plan        # with --changed: print selected domains/suites without running them
    python run_tests.py --evidence PATH  # write JSON evidence (SHA, changed files, suites, result, environment)
    python run_tests.py --keep-going  # report independent suites after failure; still exit nonzero
    python run_tests.py --blender /path/to/blender --browser-path /path/to/chrome

Gate responsibilities (three tiers):
    gate    - the core tutorial promise (build, replay, publish). Blocking; stops at first failure unless --keep-going.
    audit   - engineering hygiene (docs links, performance contracts). Runs by default, warns only;
              --strict, --strict-docs, --strict-site or --strict-perf makes it blocking.
    opt-in  - slow, optional-feature or research suites; runs only with its flag.

Tool lookup goes through engine/toolchain.py (PATH -> MOTION_STUDIO_BLENDER / MOTION_STUDIO_BROWSER ->
standard install locations), so no test hard-codes a Windows or Linux path.
"""
import argparse
import fnmatch
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, BROWSER_ENV, find_blender, browser_launch_options

# Audits never stop the run unless promoted; the third field names the argparse flag that promotes them.
AUDITS = (
    ("test_docs.py", [sys.executable, "tests/test_docs.py"], "strict_docs"),
    ("test_site_build.py", [sys.executable, "tests/test_site_build.py"], "strict_site"),
    ("test_perf_contract.py", [sys.executable, "tests/test_perf_contract.py"], "strict_perf"),
    ("test_terminal_render", [sys.executable, "-m", "unittest", "tests.test_terminal_render"], "strict_perf"),
    ("test_perf_verdict", [sys.executable, "-m", "unittest", "tests.test_perf_verdict"], "strict_perf"),
)

# Core gates: if one fails, stop and return non-zero. Keep this list small and about lesson delivery.
FAST_AUDITS = ("test_docs.py", "test_site_build.py")
FAST_GATES = ("unit tests",)

# Narrow change-scoped gate: keep geometry/measurement proof runnable in seconds
# without rerunning unrelated slow Blender suites.  Every module here must stay
# pure Python and deterministic (no Blender, browser, or timing thresholds).
GEOMETRY_UNIT_TESTS = (
    "tests.test_geometry_math",
    "tests.test_geometry_structure",
    "tests.test_vessel_geometry",
    "tests.test_vessel_rim_generalization",
    "tests.test_vessel_stress_generalization",
    "tests.test_geometry_intent",
    "tests.test_auto_intent_mutations",
    "tests.test_semantics_ledger",
)
# Modules listed here are optional until their branch lands.
GEOMETRY_UNIT_TESTS = tuple(t for t in GEOMETRY_UNIT_TESTS
                            if (ROOT / (t.replace(".", "/") + ".py")).is_file())

GATES = (
    ("unit tests", [sys.executable, "-m", "unittest", "tests.test_publish", "tests.test_publish_crash",
                    "tests.test_course_library", "tests.test_releases_index", "tests.test_release_check", "tests.test_play_mirror",
                    "tests.test_course_artifacts", "tests.test_course_tag", "tests.test_build_identity",
                    "tests.test_toolchain", "tests.test_run_tests",
                    "tests.test_camera_track", "tests.test_native_signature", "tests.test_web_track",
                    "tests.test_render_feed", "tests.test_course_lock", "tests.test_geometry_pool",
                    "tests.test_snapshot_rows", "tests.test_cage_motion", "tests.test_cage_surface",
                    "tests.test_intent_mutations", "tests.test_native_calibration",
                    "tests.test_geometry_math", "tests.test_geometry_structure",
                    "tests.test_vessel_geometry", "tests.test_vessel_rim_generalization",
                    "tests.test_vessel_stress_generalization",
                    "tests.test_geometry_intent",
                    "tests.test_auto_intent_mutations",
                    "tests.test_repo_layout", "tests.test_dependency_boundary", "tests.test_tool_convergence", "tests.test_bench_viewer",
                    "tests.test_semantics_ledger", "tests.test_novel_defect_bench", "tests.test_vessel_evidence_core",
                    "tests.test_bench_viewer_geometry", "tests.test_render_dependency",
                    "tests.test_render_trace", "tests.test_render_scope_probe",
                    "tests.test_overlay_plan",
                    "tests.test_method_selection", "tests.test_loop_probe",
                    "tests.test_judgment_cards",
                    "tests.test_theme", "tests.test_theme_preview", "tests.test_preferences", "tests.test_render_plan",
                    "tests.test_layout_preflight", "tests.test_share_batch", "tests.test_composition_shadow",
                    "tests.test_errors", "tests.test_studio_cli", "tests.test_studio_timing"]),
    ("test_edits.py", [sys.executable, "tests/test_edits.py"]),
    ("test_topology_ops.py", [sys.executable, "tests/test_topology_ops.py"]),
    ("test_primitives_stress.py", [sys.executable, "tests/test_primitives_stress.py"]),
    ("test_tshirt_d.py", [sys.executable, "tests/test_tshirt_d.py"]),
    ("test_native_replay.py", [sys.executable, "tests/test_native_replay.py"]),
    ("test_bow_intent.py", [sys.executable, "tests/test_bow_intent.py"]),
    ("test_bow_variants.py", [sys.executable, "tests/test_bow_variants.py"]),
    ("test_bow_composite.py", [sys.executable, "tests/test_bow_composite.py"]),
    ("test_goblet_intent.py", [sys.executable, "tests/test_goblet_intent.py"]),
    ("test_goblet_mutations.py", [sys.executable, "tests/test_goblet_mutations.py"]),
    ("test_goblet_variants.py", [sys.executable, "tests/test_goblet_variants.py"]),
    ("test_course.py", [sys.executable, "tests/test_course.py"]),
)


FULL_LABELS = tuple(a[0] for a in AUDITS) + ("unit tests",) + tuple(g[0] for g in GATES[1:])
BLENDER_GATE_LABELS = set(g[0] for g in GATES[1:]) | {"test_share.py"}

# Change-domain rules: first matching rule wins per path (so README under a
# course stays docs-only, while its JSON/probe files trigger the course tests).
# None means "escalate to the complete default gate"; unmatched paths do the same.
DOMAIN_RULES = (
    ("shared-core", (
        "run_tests.py", "tests/test_run_tests.py", "tests/test_dependency_boundary.py",
        "tests/test_tool_convergence.py",
        "engine/geometry_math.py", "engine/geometry_structure.py", "engine/geometry_pool.py",
        "engine/topology_math.py", "engine/lesson_ir.py", "engine/check.py", "engine/export.py",
        "engine/native_replay.py", "engine/scene.py", "engine/mesh_ops.py", "engine/cut.py",
        "engine/timeline.py", "engine/contract_ledger.py",
        "tests/test_edits.py", "tests/test_topology_ops.py", "tests/test_primitives_stress.py",
        "tests/test_native_replay.py", "tests/test_native_signature.py",
        "tests/test_native_calibration.py", "tests/test_course.py",
        "requirements*.txt", "pyproject.toml", "pytest.ini", "setup.cfg"), None),
    ("site-layout", (
        "site.json", "scripts/site_build.py", "tests/test_site_build.py",
        "tools/verify_home_reading.py", "tools/verify_narrow_pages.py", "docs/media/**"),
     ("test_docs.py", "test_site_build.py")),
    ("docs", ("*.md", "docs/**"), ("test_docs.py",)),
    ("cli-diagnostics", (
        "engine/errors.py", "studio.py", "tests/test_errors.py",
        "tests/test_studio_cli.py", "tests/test_studio_timing.py"),
     ("test_docs.py", "unit tests")),
    ("geometry-vessel", (
        "engine/vessel_geometry.py", "engine/vessel_probe.py", "engine/vessel_evidence_core.py",
        "engine/geometry_intent.py", "courses/goblet/vessel_probe.py",
        "courses/goblet_cavity/vessel_probe.py", "scripts/geo_generalization_*.py"),
     ("test_docs.py", "test_site_build.py", "unit tests", "test_goblet_intent.py",
      "test_goblet_mutations.py", "test_goblet_variants.py")),
    ("geometry-fast", (
        "tests/synthetic_vessels.py", "tests/test_geometry_*.py", "tests/test_vessel_*.py",
        "tests/test_auto_intent_mutations.py", "tests/test_intent_mutations.py",
        "tests/test_semantics_ledger.py", "tests/test_novel_defect_bench.py",
        "tests/test_bench_viewer_geometry.py"),
     ("test_docs.py", "test_site_build.py", "unit tests")),
    ("render-share", ("engine/share.py", "tests/test_share.py"), ("unit tests", "test_share.py")),
    ("render-layout", (
        "engine/render_plan.py", "engine/presentation.py", "engine/theme.py", "engine/themes/**",
        "engine/overlay.py", "engine/op_hud.py", "engine/viewer.css", "engine/viewer.js",
        "engine/assist.js", "engine/camera.js", "engine/playback.js", "engine/transfer.html",
        "engine/film.py", "engine/page.py", "engine/render.py", "tests/test_render_plan.py",
        "tests/test_render_trace.py", "tests/test_render_scope_probe.py", "tests/test_theme.py",
        "tests/test_theme_preview.py", "tests/test_overlay_plan.py", "tests/test_preferences.py",
        "tests/test_render_dependency.py"),
     ("test_docs.py", "test_site_build.py", "unit tests")),
    ("course-goblet", (
        "courses/goblet/**", "courses/goblet_cavity/**", "tests/test_goblet_*.py"),
     ("test_docs.py", "unit tests", "test_goblet_intent.py", "test_goblet_mutations.py",
      "test_goblet_variants.py")),
    ("course-bow", (
        "courses/bow/**", "tests/test_bow_intent.py", "tests/test_bow_variants.py",
        "tests/test_bow_composite.py"),
     ("test_docs.py", "unit tests", "test_bow_intent.py", "test_bow_variants.py",
      "test_bow_composite.py")),
    ("course-tshirt", (
        "courses/tshirt-d/**", "tests/test_tshirt_d.py"),
     ("test_docs.py", "unit tests", "test_tshirt_d.py")),
    ("course-generic", ("courses/**",), ("test_docs.py", "unit tests", "test_course.py")),
)


def _path_matches(path, pattern):
    """Match repo-relative POSIX paths; '<dir>/**' also matches nested files."""
    if pattern.endswith("/**"):
        base = pattern[:-3]
        return path == base or path.startswith(base + "/")
    return fnmatch.fnmatchcase(path, pattern)


def _ordered_labels(labels):
    order = list(FULL_LABELS) + ["geometry proof tests", "test_share.py"]
    wanted = set(labels)
    return [label for label in order if label in wanted]


def select_domains(paths):
    """Map changed repo paths to domain names and runner suite labels (first rule wins)."""
    domains, labels, unmatched = [], [], []
    escalated = False
    for path in sorted(set(paths)):
        rule = next((r for r in DOMAIN_RULES
                     if any(_path_matches(path, pattern) for pattern in r[1])), None)
        if rule is None:
            unmatched.append(path)
            escalated = True
            continue
        domain, _patterns, rule_labels = rule
        if domain not in domains:
            domains.append(domain)
        if rule_labels is None:
            escalated = True
        else:
            labels.extend(rule_labels)
    if escalated:
        domains.append("full-gate")
        return {"domains": domains, "labels": list(FULL_LABELS),
                "escalated_full_gate": True, "unmatched": unmatched}
    return {"domains": domains, "labels": _ordered_labels(labels),
            "escalated_full_gate": False, "unmatched": []}


def _git_output(root, *args):
    proc = subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True)
    if proc.returncode != 0:
        message = (proc.stderr or proc.stdout or "git failed").strip().splitlines()
        raise RuntimeError(message[-1] if message else "git failed")
    return proc.stdout


def collect_changed_paths(ref, root=ROOT):
    """Changed paths in BASE...HEAD plus staged/unstaged worktree changes."""
    if ".." in ref:
        paths = set(_git_output(root, "diff", "--name-only", ref).splitlines())
    else:
        paths = set(_git_output(root, "diff", "--name-only", f"{ref}...HEAD").splitlines())
    paths.update(_git_output(root, "diff", "--name-only").splitlines())
    paths.update(_git_output(root, "diff", "--cached", "--name-only").splitlines())
    return sorted(p.strip() for p in paths if p.strip())


def build_scope_suites(labels, *, full_gate, strict=False, audit_promotions=None):
    """Instantiate suites for selected labels; audits block unless full_gate keeps legacy advisory mode."""
    promotions = audit_promotions or {}
    wanted = set(labels)
    suites = []
    for label, command, flag in AUDITS:
        if label in wanted:
            required = bool(strict or promotions.get(flag)) if full_gate else True
            suites.append((label, command, required))
    for label, command in GATES:
        if label in wanted:
            suites.append((label, command, True))
    if "geometry proof tests" in wanted:
        suites.append(("geometry proof tests",
                       [sys.executable, "-m", "unittest", *GEOMETRY_UNIT_TESTS], True))
    if "test_share.py" in wanted:
        suites.append(("test_share.py", [sys.executable, "tests/test_share.py"], True))
    return suites


def _git_value(root, *args):
    try:
        return _git_output(root, *args).strip()
    except Exception:
        return None


def write_evidence(path, record):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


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
            dict(cmd="ADD", title="添加方块"), dict(cmd="S Z 0.3", title="压薄方块")])])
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
                        help="CI fast gate: docs, static site and pure-Python unit tests only (no Blender)")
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
    if args.changed is not None:
        try:
            changed_paths = collect_changed_paths(args.changed, ROOT)
        except RuntimeError as exc:
            parser.error(f"--changed: {exc}")
        changed_info = select_domains(changed_paths)
        changed_info["base"] = args.changed
        changed_info["changed_files"] = changed_paths
        print(f"Change-scoped gate (base={args.changed}): {len(changed_paths)} changed path(s)", flush=True)
        if not changed_paths:
            print("No changed paths; nothing to verify.")
            return 0
        print("Domains: " + (", ".join(changed_info["domains"]) or "none"))
        for path in changed_paths:
            print(f"  changed: {path}")
        print("Selected suites: " + ", ".join(changed_info["labels"]))
        if changed_info["escalated_full_gate"]:
            print("Escalated to full default gate (shared core contract or unmatched path).")
        if args.plan:
            return 0

    blender = None
    needs_blender = (args.changed is None
                     or bool(set((changed_info or {}).get("labels", ())) & BLENDER_GATE_LABELS))
    if args.geometry:
        print("Geometry gate: pure-Python geometry/vessel proof suite (no Blender/docs/site)", flush=True)
    elif args.fast:
        print("Fast gate: docs, static site and pure-Python unit tests (no Blender/browser/perf probes)", flush=True)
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
                                    strict=args.strict, audit_promotions=promotions)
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
        suites.extend((label, command, True) for label, command in GATES)
        if args.browser:
            suites.append(("browser smoke", None, True))
        if args.full:
            command = [sys.executable, "tests/test_lessons.py"]
            if args.browser:
                command.append("--browser")
            suites.append(("full lessons", command, True))
        if args.share:
            suites.append(("test_share.py", [sys.executable, "tests/test_share.py"], True))
        if args.research:
            suites.append(("test_bow_transfer.py", [sys.executable, "tests/test_bow_transfer.py"], True))
            suites.append(("test_bow_repair.py", [sys.executable, "tests/test_bow_repair.py"], True))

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
    if args.evidence:
        status = {label: ("warn" if ok is None else "pass" if ok else "fail")
                  for label, ok in results}
        status.update({label: "not-run" for label in not_reached})
        record = {
            "schema": 1,
            "command": [str(part) for part in [Path(sys.argv[0]).name, *sys.argv[1:]]],
            "head": _git_value(ROOT, "rev-parse", "HEAD"),
            "dirty": bool(_git_value(ROOT, "status", "--porcelain")),
            "mode": ("changed" if args.changed is not None else
                     "geometry" if args.geometry else "fast" if args.fast else
                     "all" if args.all else "default"),
            "base": (changed_info or {}).get("base"),
            "changed_files": (changed_info or {}).get("changed_files"),
            "domains": (changed_info or {}).get("domains"),
            "escalated_full_gate": (changed_info or {}).get("escalated_full_gate"),
            "suites": [{
                "label": label,
                "command": [str(part) for part in command] if command is not None else None,
                "required": required,
                "status": status.get(label, "not-run"),
            } for label, command, required in suites],
            "result": "fail" if failed else "pass",
            "environment": {
                "python": sys.version.split()[0],
                "platform": sys.platform,
                "blender": blender if blender is not None else os.environ.get(BLENDER_ENV),
            },
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        write_evidence(args.evidence, record)
        print(f"Evidence written: {args.evidence}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())