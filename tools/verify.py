"""Tiered local verification. Run from the repository root, see README.md."""
import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/verification"
TIERS = ("L0", "L1", "L2", "L3", "L4")


@dataclass
class Task:
    name: str
    args: list
    categories: tuple = ("test",)
    receipt: str = ""
    incremental: bool = False

    def option(self, flag):
        return Path(self.args[self.args.index(flag) + 1])


def plan(a, evidence):
    if a.changed is not None:
        yield Task("changed", ["run_tests.py", "--changed", a.changed], receipt="runner")
        return
    if a.all or a.tier == "L0":
        helpers = sorted(p.name for p in (ROOT / "tools").glob("verify_*.py"))
        yield Task("L0-syntax", ["-m", "compileall", "-q", "tools/verify.py",
                                 *("tools/" + name for name in helpers), "run_tests.py",
                                 "engine", "scripts", "tests"])
        yield Task("L0-contract", ["-m", "unittest", "tests.test_expect_contract",
                                   "tests.test_assembly_contract"])
    if a.all or a.tier == "L1":
        yield Task("L1-fast", ["run_tests.py", "--fast"], receipt="runner")
    if a.all or a.tier == "L2":
        yield Task("L2-replay", ["tests/test_native_replay.py"])
    if a.all or a.tier == "L3":
        if a.all or not a.render:
            yield Task("L3-lessons", ["tests/test_lessons.py"], ("render", "video"))
        if a.render:
            for chapter in a.chapters:
                name = "preview" + ("-" + chapter if chapter else "")
                args = ["scripts/arachne_director_verify.py", "--input", str(Path(a.input) / chapter),
                        "--render", str(Path(a.render) / chapter), "--out", str(evidence / name)]
                if a.v8_dir:
                    args.extend(["--v8-dir", a.v8_dir])
                yield Task("L3-" + name, args, ("render", "video"), "preview", a.incremental)
    if a.all or a.tier == "L4":
        yield Task("L4-browser", ["-c", "import run_tests; raise SystemExit(0 if run_tests.browser_smoke(course_only=True) else 1)"])


def inspect_receipt(task, evidence, row):
    if task.receipt == "runner":
        def invalid(message):
            row["receipt_error"] = message
            return "fail"
        try:
            data = json.loads((evidence / "runner.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return invalid(f"Invalid runner receipt: {exc}")
        if not isinstance(data, dict):
            return invalid("Invalid runner receipt: expected a JSON object")
        suites = data.get("suites")
        if not isinstance(suites, list):
            return invalid("Invalid runner receipt: 'suites' must be a list")
        domains = data.get("domains")
        if domains is not None and (not isinstance(domains, list)
                                    or not all(isinstance(d, str) for d in domains)):
            return invalid("Invalid runner receipt: 'domains' must be a list of strings")
        if not isinstance(data.get("result"), str):
            return invalid("Invalid runner receipt: 'result' must be a string")
        if "inputs_stable" in data and not isinstance(data["inputs_stable"], bool):
            return invalid("Invalid runner receipt: 'inputs_stable' must be a boolean")
        states = {}
        first_seen = {}
        for index, suite in enumerate(suites):
            if not isinstance(suite, dict):
                return invalid(f"Invalid runner receipt: suites[{index}] must be an object")
            label, status = suite.get("label"), suite.get("status")
            if not isinstance(label, str) or not label.strip():
                return invalid(f"Invalid runner receipt: suites[{index}].label must be a non-empty string")
            if not isinstance(status, str) or not status:
                return invalid(f"Invalid runner receipt: suites[{index}].status must be a non-empty string")
            if label in states:
                return invalid(f"Duplicate suite label {label!r} at suites[{first_seen[label]}] "
                               f"and suites[{index}]")
            first_seen[label] = index
            states[label] = status
            cache = suite.get("cache")
            if status == "pass" and isinstance(cache, dict) and "modules" in cache:
                modules = cache["modules"]
                if not isinstance(modules, dict) or not modules:
                    return invalid(f"Invalid module cache for {label}")
                counts = {"hit": 0, "miss": 0}
                for name, item in modules.items():
                    state = item.get("status") if isinstance(item, dict) else None
                    if state not in ("hit", "miss") or item.get("executed_this_run") is not (state == "miss"):
                        return invalid(f"Inconsistent execution evidence for {name}")
                    counts[state] += 1
                if (counts["hit"], counts["miss"]) != (cache.get("hits"), cache.get("misses")):
                    return invalid(f"Inconsistent module counts for {label}")
                skipped = cache.get("tests_skipped") if counts["miss"] else 0
                if skipped is not None and (type(skipped) is not int or skipped < 0):
                    return invalid(f"Invalid skip count for {label}")
                row.setdefault("module_counts", {})[label] = {
                    "fresh": counts["miss"], "cached": counts["hit"], "tests_skipped": skipped,
                    "uncacheable": sum(m.get("cacheable") is False for m in modules.values()),
                }
        row["domains"] = domains or []
        row["suites"] = states
        if data["result"] == "no-changes" and task.name == "changed" and not suites:
            return "no-changes"
        if data["result"] != "pass" or not suites or data.get("inputs_stable") is False:
            return "fail"
        if not set(states.values()) <= {"pass", "warn"}:
            return "fail"
        return "warn" if "warn" in states.values() else "pass"
    if task.receipt == "preview":
        proof = task.option("--out") / "preview-proof.json"
        row["proof"] = str(proof.relative_to(ROOT))
        try:
            data = json.loads(proof.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            row["proof_error"] = str(exc)
            return "fail"
        if __package__:
            from .verify_cache import valid_preview
        else:
            from verify_cache import valid_preview
        if not valid_preview(data):
            row["proof_error"] = "Invalid preview schema, frame counts or video metadata"
            return "fail"
        row["preview"] = {k: data[k] for k in ("encodedFrames", "verifiedAnchorFrames", "video")}
        if data.get("status") != "passed":
            return "fail"
    return "pass"


def preview_key(task):
    import shutil
    from verify_cache import content_key, _file_digest
    from importlib.metadata import version, PackageNotFoundError
    try:
        pillow = version("Pillow")
    except PackageNotFoundError:
        pillow = None
    deps = [task.name, sys.version, pillow]
    for name in ("ffmpeg", "ffprobe", "node"):
        binary = shutil.which(name)
        deps.append(_file_digest(binary) if binary else None)
    for path in sorted((ROOT / "scripts").glob("arachne_*.py")):
        deps.extend((path.name, _file_digest(path)))
    v8 = task.option("--v8-dir") if "--v8-dir" in task.args else None
    if v8 and shutil.which("node"):
        sharp = subprocess.run(["node", "-p", "JSON.stringify(require('sharp').versions)"],
                               cwd=ROOT, capture_output=True)
        deps.extend((sharp.returncode, sharp.stdout))
    return content_key(ROOT / task.args[0], task.option("--input"), task.option("--render"), v8, deps)


def execute(task, run, command):
    log = run / "logs" / (task.name + ".log")
    row = dict(name=task.name, log=str(log.relative_to(ROOT)), status="fail")
    start = time.monotonic()
    with log.open("wb") as stream:
        try:
            hit = False
            if task.incremental:
                from verify_cache import reuse, store
                cache = OUT / "cache"
                dest = task.option("--out")
                key = row["key"] = preview_key(task)
                hit = reuse(cache, key, dest) is not None
                row["cache"] = "hit" if hit else "miss"
            if hit:
                stream.write(f"Reused {key}\n".encode())
                row["status"] = inspect_receipt(task, run / "evidence", row)
            else:
                p = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT,
                                   env=dict(os.environ, PYTHONUTF8="1", PYTHONOPTIMIZE="0"))
                row["exit"] = p.returncode
                if p.returncode == 0 or (task.receipt == "runner" and (run / "evidence/runner.json").exists()):
                    status = inspect_receipt(task, run / "evidence", row)
                    if p.returncode == 0:
                        row["status"] = status
            if task.incremental and row["status"] == "pass":
                if key != preview_key(task):
                    raise ValueError("Preview inputs changed during verification")
                if not hit and not store(cache, key, dest):
                    raise ValueError("Incomplete preview checksums")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            row["status"] = "fail"
            stream.write(f"\n{exc}\n".encode())
    row["seconds"] = round(time.monotonic() - start, 3)
    if task.receipt == "runner" and not row.get("module_counts"):
        with log.open("rb") as stream:
            row["skips"] = [line.decode("utf-8", "replace").strip() for line in stream
                            if line.startswith(b"OK (skipped=")]
    if row["status"] == "fail":
        if task.receipt == "preview":
            from verify_frames import collect_failed_frames
            folder = run / "evidence" / (task.name + "-failures")
            try:
                names = collect_failed_frames(log, task.option("--render"), folder)
                row["frames"] = [str((folder / name).relative_to(ROOT)) for name in names]
            except OSError as exc:
                row["frame_error"] = str(exc)
        with log.open("rb") as stream:
            stream.seek(max(0, log.stat().st_size - 1600))
            tail = stream.read(1600).decode("utf-8", "replace").strip().splitlines()
            row["tail"] = "\n".join(line[:180] for line in tail[-10:] if line.strip())[-700:]
        markers = (b"FAIL:", b"ERROR:", b"AssertionError:", b"Traceback ")
        errors = []
        with log.open("rb") as stream:
            while len(errors) < 4:
                line = stream.readline(161)
                if not line:
                    break
                if len(line) == 161 and not line.endswith(b"\n"):
                    while True:
                        rest = stream.readline(65536)
                        if not rest or rest.endswith(b"\n"):
                            break
                    line = line[:160]
                if line.startswith(markers):
                    errors.append(line[:160].decode("utf-8", "replace").strip())
        if not errors:
            errors = [line[:160] for line in row["tail"].splitlines() if line.strip()][-4:]
        row["errors"] = errors
    return row


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def publish(run, rows, tasks, commands):
    states = {r["status"] for r in rows}
    status = next((s for s in ("fail", "warn", "no-changes") if s in states), "pass")
    manual = any(r["name"] == "L4-browser" for r in rows)
    not_run = [t.name for t in tasks[len(rows):]]
    order = ("pass", "warn", "no-changes", "fail")
    counts = {s: sum(r["status"] == s for r in rows) for s in order}
    counts = {s: n for s, n in counts.items() if n}
    total_seconds = round(sum(r["seconds"] for r in rows
                              if isinstance(r.get("seconds"), (int, float))), 3)
    report = dict(run=run.name, status=status, manual_review="pending" if manual else "not-run",
                  totals=dict(counts=counts, not_run=not_run, seconds=total_seconds),
                  results=rows)
    dump(run / "manifest.json", dict(run=run.name, commands=commands, status=status))
    dump(run / "timings.json", {r["name"]: r["seconds"] for r in rows})
    for category in ("test", "render", "video"):
        dump(run / (category + "-results.json"),
             [r for t, r in zip(tasks, rows) if category in t.categories])
    lines = [f"# {status.upper()} · {run.name}", "", f"Directory: {run.relative_to(ROOT)}"]
    slowest = max((r for r in rows if isinstance(r.get("seconds"), (int, float))),
                  key=lambda r: r["seconds"], default=None)
    if slowest and len(rows) > 1:
        lines.append(f"Slowest task: {slowest['name']} ({slowest['seconds']}s)")
    if len(tasks) > 1:
        summary = ", ".join(f"{s} {n}" for s, n in counts.items()) or "none"
        if not_run:
            summary += f" · not run: {len(not_run)}"
        lines.append(f"Totals: {summary} · {total_seconds}s")
    previews = [r for t, r in zip(tasks, rows) if t.receipt == "preview"]
    if previews:
        failed = [r["name"] for r in previews if r["status"] == "fail"]
        hits = sum(r.get("cache") == "hit" for r in previews)
        misses = sum(r.get("cache") == "miss" for r in previews)
        passed = sum(r["status"] == "pass" for r in previews)
        report["previews"] = dict(passed=passed, failed=failed, hits=hits, misses=misses)
        lines.extend(["", f"Previews: {passed}/{len(previews)} passed · cache hits: {hits} · misses: {misses}"])
        if failed:
            lines.append("Failed previews: " + ", ".join(failed))
        lines.append("")
    for r in rows:
        log = r.get("log")
        lines.append(f"- {r['name']} **{r['status']}** {r['seconds']}s" + (f" — {log}" if log else ""))
        if r["status"] == "fail" and not log:
            lines.append("  Failure log: " + str((run / "logs" / (r["name"] + ".log")).relative_to(ROOT)))
        if r.get("cache"):
            lines.append("  Cache: " + r["cache"])
        if "receipt_error" in r:
            lines.append("  " + r["receipt_error"])
        if "proof_error" in r:
            lines.append(f"  {r['proof_error']} ({r['proof']})")
        if "frame_error" in r:
            lines.append("  Extraction failed: " + r["frame_error"])
        for frame in r.get("frames", []):
            lines.append("  Failure frame: " + frame)
        if r.get("domains"):
            lines.append("  Scope: " + ", ".join(r["domains"]))
        if "suites" in r:
            lines.append(f"  Suites: {len(r['suites'])} (evidence/runner.json)")
            lines.extend(f"  - {name}: {s}" for name, s in r["suites"].items() if s != "pass")
        if r.get("skips"):
            lines.append("  Raw log skip lines (may include nested tests): " + ", ".join(r["skips"][:8]))
        for label, counts in r.get("module_counts", {}).items():
            skipped = counts["tests_skipped"]
            lines.append(f"  {label} modules: Fresh {counts['fresh']}, Cached {counts['cached']}, "
                         f"uncacheable among fresh {counts['uncacheable']}. "
                         f"Skipped tests: {skipped if skipped is not None else 'unknown'}")
        if "preview" in r:
            d = r["preview"]
            lines.append(f"  Frames: {d['encodedFrames']}, anchors: {d['verifiedAnchorFrames']} "
                         f"({r['proof']})")
        tail = r.get("tail", "")
        for error in r.get("errors", []):
            if error not in tail:
                lines.append(f"  - {error}")
        if tail:
            lines.extend(["", "```text", tail, "```"])
    if not_run:
        lines.append("Not run: " + ", ".join(not_run))
    if manual:
        lines.append("\nManual review pending: check occlusion, pacing and follow-along usability.")
    dump(run / "summary.json", report)
    (run / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for ext in ("json", "md"):
        tmp = run / ("latest." + ext)
        tmp.write_bytes((run / ("summary." + ext)).read_bytes())
        tmp.replace(OUT / tmp.name)
    return status


def failed_chapters(path):
    """Select names only. Never replay commands or paths from a report."""
    report = json.loads(path.read_text(encoding="utf-8"))
    previews = report.get("previews") if isinstance(report, dict) else None
    failed = previews.get("failed") if isinstance(previews, dict) else None
    prefix = "L3-preview-"
    if not isinstance(failed, list) or not failed or not all(
            isinstance(name, str) and name.startswith(prefix) for name in failed):
        raise ValueError(f"{path}: expected a nonempty list of failed chapter previews")
    return [name[len(prefix):] for name in failed]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--changed", nargs="?", const="origin/master", metavar="BASE")
    mode.add_argument("--tier", choices=TIERS)
    mode.add_argument("--all", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--chapter", action="append", help="select a chapter subdirectory (repeatable)")
    group.add_argument("--chapters", action="store_true", help="discover all chapter subdirectories")
    group.add_argument("--failed-from", type=Path, metavar="SUMMARY_JSON",
                       help="select failed preview chapters from a previous verification report")
    parser.add_argument("--incremental", action="store_true", help="reuse matching successful preview checks")
    parser.add_argument("--input")
    parser.add_argument("--render")
    parser.add_argument("--v8-dir")
    a = parser.parse_args()
    if a.failed_from:
        if a.tier != "L3" or not a.input or not a.render:
            parser.error("--failed-from requires --tier L3, --input and --render")
        try:
            a.chapter = failed_chapters(a.failed_from)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    if any((a.input, a.render, a.v8_dir)) and not (
            a.input and a.render and (a.all or a.tier == "L3")):
        parser.error("--input and --render require each other and L3 or --all")
    if (a.chapter or a.chapters or a.incremental) and not a.render:
        parser.error("chapter selection and incremental checks require preview inputs")
    if a.chapter or a.chapters:
        from verify_chapter import chapters
        try:
            a.chapters = chapters(a.chapter, a.input, a.render)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    else:
        a.chapters = [""]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run = OUT / "runs" / (stamp + "-" + uuid.uuid4().hex[:10])
    evidence = run / "evidence"
    tasks = list(plan(a, evidence))
    commands = {}
    for t in tasks:
        command = [sys.executable, *t.args]
        if t.receipt == "runner":
            command.extend(["--evidence", str(evidence / "runner.json")])
        commands[t.name] = command
    if a.dry_run:
        if a.changed is not None:
            return subprocess.call([sys.executable, "run_tests.py", "--changed", a.changed, "--plan"],
                                   cwd=ROOT)
        for name, command in commands.items():
            print(name, *command)
        return 0
    evidence.mkdir(parents=True)
    (run / "logs").mkdir()
    rows = []
    for t in tasks:
        row = execute(t, run, commands[t.name])
        rows.append(row)
        print(t.name, row["status"], row["seconds"], "s", flush=True)
        if row["status"] == "fail" and t.receipt != "preview":
            break
    status = publish(run, rows, tasks, commands)
    print(status, "build/verification/latest.md", run.name)
    return int(status == "fail")


if __name__ == "__main__":
    sys.exit(main())
