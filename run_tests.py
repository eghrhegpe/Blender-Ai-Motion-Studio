"""Cross-platform test runner: the same commands on Windows, macOS and Linux.

    python run_tests.py             # default tier: offline suite, no browser or prebuilt outputs needed
    python run_tests.py --browser   # also build a tiny synthetic course and exercise it in a real browser
    python run_tests.py --full      # also run test_lessons.py: full builds of cup/chair/desk/bow (slow)
    python run_tests.py --blender /path/to/blender --browser-path /path/to/chrome
    python run_tests.py --strict-docs  # make the advisory docs check fail the run

Tool lookup goes through engine/toolchain.py (PATH -> MOTION_STUDIO_BLENDER / MOTION_STUDIO_BROWSER ->
standard install locations), so no test hard-codes a Windows or Linux path.
"""
import argparse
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
        if not run("browser keyboard smoke", [sys.executable, "test_viewer_keyboard.py", html]):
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
        return run("browser playback smoke", [sys.executable, "-c", probe, ROOT, html.parent])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--browser", action="store_true", help="include the synthetic browser smoke test")
    parser.add_argument("--full", action="store_true", help="include the slow full-lesson suite (test_lessons.py)")
    parser.add_argument("--blender", help=f"Blender executable or command (sets {BLENDER_ENV} for children)")
    parser.add_argument("--browser-path", help=f"browser executable or channel (sets {BROWSER_ENV} for children)")
    parser.add_argument("--strict-docs", action="store_true",
                        help="treat test_docs.py failures as blocking (default: advisory warning, suite continues)")
    args = parser.parse_args()
    if args.blender:
        os.environ[BLENDER_ENV] = args.blender
    if args.browser_path:
        os.environ[BROWSER_ENV] = args.browser_path

    blender = find_blender()
    print("Blender:", blender or "NOT FOUND (pass --blender or set " + BLENDER_ENV + ")")
    if args.browser or args.full:
        try:
            print("Browser launch options:", browser_launch_options())
        except FileNotFoundError as exc:
            parser.error(str(exc))
    if not blender:
        print("warning: Blender-dependent tests will fail until Blender is available", flush=True)

    suites = [("unit tests", [sys.executable, "-m", "unittest", "test_publish", "test_publish_crash",
                              "test_course_library", "test_toolchain", "test_perf_verdict"])]
    for script in ("test_perf_contract.py", "test_edits.py", "test_native_replay.py",
                   "test_bow_intent.py", "test_bow_transfer.py",
                   "test_course.py", "test_share.py"):
        suites.append((script, [sys.executable, script]))
    results = []
    stopped = False
    # Docs checks are advisory by default: a stale link should warn, not block engine/lesson suites.
    docs = run("test_docs.py", [sys.executable, "test_docs.py"], required=args.strict_docs)
    results.append(("test_docs.py", docs))
    if docs is False:
        stopped = True
    for label, command in suites:
        if stopped:
            break
        if not run(label, command):
            results.append((label, False))
            stopped = True
            break
        results.append((label, True))
    if not stopped and args.browser:
        ok = browser_smoke()
        results.append(("browser smoke", ok))
        stopped = not ok
    if not stopped and args.full:
        command = [sys.executable, "test_lessons.py"]
        if args.browser:
            command.append("--browser")
        ok = run("full lessons", command)
        results.append(("full lessons", ok))
        stopped = not ok

    print("\n==== summary ====")
    for label, ok in results:
        state = "WARN" if ok is None else "PASS" if ok else "FAIL"
        print(f"{state}  {label}")
    if any(ok is None for _, ok in results):
        print("Advisory check reported issues (test_docs.py); rerun with --strict-docs to make it blocking.")
    if stopped:
        print("Stopped at the first failure.")
    return 0 if all(ok is not False for _, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())