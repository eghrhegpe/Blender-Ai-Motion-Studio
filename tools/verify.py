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


def plan(a, evidence):
    if a.changed is not None:
        yield Task("changed", ["run_tests.py", "--changed", a.changed], receipt="runner")
        return
    if a.all or a.tier == "L0":
        yield Task("L0-syntax", ["-m", "compileall", "-q", "tools/verify.py", "run_tests.py",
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
            args = ["scripts/arachne_director_verify.py", "--input", a.input,
                    "--render", a.render, "--out", str(evidence / "preview")]
            if a.v8_dir:
                args.extend(["--v8-dir", a.v8_dir])
            yield Task("L3-preview", args, ("render", "video"), "preview")
    if a.all or a.tier == "L4":
        yield Task("L4-browser", ["-c", "import run_tests; raise SystemExit(0 if run_tests.browser_smoke(course_only=True) else 1)"])


def inspect_receipt(task, evidence, row):
    if task.receipt == "runner":
        data = json.loads((evidence / "runner.json").read_text(encoding="utf-8"))
        suites = data["suites"]
        row["domains"] = data.get("domains") or []
        row["suites"] = {s["label"]: s["status"] for s in suites}
        if data["result"] == "no-changes" and task.name == "changed" and not suites:
            return "no-changes"
        if data["result"] != "pass" or not suites or data.get("inputs_stable") is False:
            return "fail"
        states = {s["status"] for s in suites}
        if not states <= {"pass", "warn"}:
            return "fail"
        return "warn" if "warn" in states else "pass"
    if task.receipt == "preview":
        data = json.loads((evidence / "preview/preview-proof.json").read_text(encoding="utf-8"))
        row["preview"] = {k: data[k] for k in ("encodedFrames", "verifiedAnchorFrames", "video")}
        if data["status"] != "passed":
            return "fail"
    return "pass"


def execute(task, run, command):
    log = run / "logs" / (task.name + ".log")
    row = dict(name=task.name, log=str(log.relative_to(ROOT)), status="fail")
    start = time.monotonic()
    with log.open("wb") as stream:
        try:
            p = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT,
                               env=dict(os.environ, PYTHONUTF8="1", PYTHONOPTIMIZE="0"))
            row["exit"] = p.returncode
            if p.returncode == 0 or (task.receipt == "runner" and (run / "evidence/runner.json").exists()):
                status = inspect_receipt(task, run / "evidence", row)
                if p.returncode == 0:
                    row["status"] = status
        except (OSError, ValueError, KeyError, TypeError) as exc:
            stream.write(f"\n{exc}\n".encode())
    row["seconds"] = round(time.monotonic() - start, 3)
    if task.receipt == "runner":
        with log.open("rb") as stream:
            row["skips"] = [line.decode("utf-8", "replace").strip() for line in stream
                            if line.startswith(b"OK (skipped=")]
    if row["status"] == "fail":
        with log.open("rb") as stream:
            stream.seek(max(0, log.stat().st_size - 1600))
            tail = stream.read().decode("utf-8", "replace").strip().splitlines()
            row["tail"] = "\n".join(line[:180] for line in tail[-10:] if line.strip())[-700:]
        with log.open("rb") as stream:
            errors = []
            for line in stream:
                if line.startswith((b"FAIL:", b"ERROR:", b"AssertionError:", b"Traceback ")):
                    errors.append(line[:160].decode("utf-8", "replace").strip())
                    if len(errors) == 4:
                        break
            row["errors"] = errors
    return row


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def publish(run, rows, tasks, commands):
    states = {r["status"] for r in rows}
    status = next((s for s in ("fail", "warn", "no-changes") if s in states), "pass")
    manual = any(r["name"] == "L4-browser" for r in rows)
    report = dict(run=run.name, status=status, manual_review="pending" if manual else "not-run",
                  results=rows)
    dump(run / "manifest.json", dict(run=run.name, commands=commands, status=status))
    dump(run / "timings.json", {r["name"]: r["seconds"] for r in rows})
    for category in ("test", "render", "video"):
        dump(run / (category + "-results.json"),
             [r for t, r in zip(tasks, rows) if category in t.categories])
    lines = [f"# {status.upper()} · {run.name}", "", f"Directory: {run.relative_to(ROOT)}"]
    for r in rows:
        lines.append(f"- {r['name']} **{r['status']}** {r['seconds']}s — {r['log']}")
        if r.get("domains"):
            lines.append("  Scope: " + ", ".join(r["domains"]))
        if "suites" in r:
            lines.append(f"  Suites: {len(r['suites'])} (evidence/runner.json)")
            lines.extend(f"  - {name}: {s}" for name, s in r["suites"].items() if s != "pass")
        if r.get("skips"):
            lines.append("  Skips by group: " + ", ".join(r["skips"][:8]))
        if "preview" in r:
            d = r["preview"]
            lines.append(f"  Frames: {d['encodedFrames']}, anchors: {d['verifiedAnchorFrames']} "
                         "(evidence/preview/preview-proof.json)")
        for error in r.get("errors", []):
            lines.append(f"  - {error}")
        if r.get("tail"):
            lines.extend(["", "```text", r["tail"], "```"])
    if len(rows) < len(tasks):
        lines.append("Not run: " + ", ".join(t.name for t in tasks[len(rows):]))
    if manual:
        lines.append("\nManual review pending: check occlusion, pacing and follow-along usability.")
    dump(run / "summary.json", report)
    (run / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for ext in ("json", "md"):
        tmp = run / ("latest." + ext)
        tmp.write_bytes((run / ("summary." + ext)).read_bytes())
        tmp.replace(OUT / tmp.name)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--changed", nargs="?", const="origin/master", metavar="BASE")
    mode.add_argument("--tier", choices=TIERS)
    mode.add_argument("--all", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--input")
    parser.add_argument("--render")
    parser.add_argument("--v8-dir")
    a = parser.parse_args()
    if any((a.input, a.render, a.v8_dir)) and not (
            a.input and a.render and (a.all or a.tier == "L3")):
        parser.error("--input and --render require each other and L3 or --all")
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
        if row["status"] == "fail":
            break
    status = publish(run, rows, tasks, commands)
    print(status, "build/verification/latest.md", run.name)
    return int(status == "fail")


if __name__ == "__main__":
    sys.exit(main())
