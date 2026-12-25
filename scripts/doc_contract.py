#!/usr/bin/env python3
"""Single generation contract for the command registry and generated teaching references.

The command registry (``engine/command_catalog.py``), the one-page quick reference
and the cross-course semantics ledger used to be refreshed by separate commands,
so adding a verb or a course contract often left one snapshot stale.  This module
is the one entry point CI and authors use:

  python3 scripts/doc_contract.py --write   # refresh all generated snapshots
  python3 scripts/doc_contract.py --check   # fail if any snapshot or registry is stale

Generated outputs are deterministic and contain no timestamps.  Course discovery
goes through ``courses/manifest.json``; pass repeatable ``--extra-course ID`` to
render an experiment course on top of the manifest without committing it.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT / "scripts", ROOT / "tools", ROOT / "engine"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
import command_catalog  # noqa: E402
import command_quickref  # noqa: E402
import course_catalog  # noqa: E402
import semantics_ledger  # noqa: E402

GENERATORS = {
    "command-quickref": {
        "owner": "scripts/command_quickref.py",
        "source": "engine/command_catalog.py",
        "outputs": command_quickref.OUTPUTS,
    },
    "semantics-ledger": {
        "owner": "tools/semantics_ledger.py",
        "source": "courses/manifest.json",
        # Derived on demand, never committed: the ledger is a view over course
        # sources, so a new course must not require refreshing repository files.
        "outputs": (),
        "emit": "python3 scripts/doc_contract.py --emit <dir>",
    },
}


def course_verbs(root=ROOT, extra=()):
    verbs = set()
    for path in course_catalog.source_paths(Path(root) / "courses", extra=extra):
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        for chapter in data.get("chapters", []) if isinstance(data, dict) else []:
            for step in chapter.get("steps", []) if isinstance(chapter, dict) else []:
                cmd = step.get("cmd") if isinstance(step, dict) else None
                if isinstance(cmd, str) and cmd.split():
                    verbs.add(cmd.split()[0])
    return verbs


def registry_problems(root=ROOT, extra=()):
    problems = []
    names = list(command_catalog.names())
    if len(names) != len(set(names)):
        problems.append("engine/command_catalog.py contains duplicate verb names")
    missing = sorted(course_verbs(root, extra) - set(names))
    if missing:
        problems.append("courses use verbs missing from the catalog: " + ", ".join(missing))
    return problems


def artifacts(root=ROOT, extra=()):
    """Return the generated files that must live in the repository."""
    return command_quickref.render_artifacts(root=Path(root), extra=extra)


def reports(root=ROOT, extra=()):
    """Return the derived semantics ledger, which is emitted on demand only.

    It is a view over course sources (steps, declared semantics, contracts), so
    keeping it in Git would force every new course to refresh repository files
    that already exist in the sources. Readers that need a file use ``--emit``.
    """
    ledger = semantics_ledger.build_ledger(root=Path(root), extra_courses=extra)
    return {
        "semantics-ledger.json": json.dumps(ledger, ensure_ascii=False, indent=2) + "\n",
        "SEMANTICS-LEDGER.md": semantics_ledger.render_markdown(ledger),
    }


def check(root=ROOT, extra=(), generated=None):
    """Return a list of human-readable drift problems; empty means in sync."""
    root = Path(root)
    problems = registry_problems(root, extra)
    for rel, expected in (artifacts(root, extra) if generated is None else generated).items():
        path = root / rel
        if not path.is_file():
            problems.append(f"missing generated file: {rel}")
        elif path.read_text(encoding="utf-8") != expected:
            problems.append(f"stale generated file: {rel}")
    return problems


def write(root=ROOT, extra=(), generated=None):
    root = Path(root)
    problems = registry_problems(root, extra)
    if problems:
        raise ValueError("; ".join(problems))
    written = []
    for rel, content in (artifacts(root, extra) if generated is None else generated).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        written.append(rel)
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--write", action="store_true", help="refresh all generated snapshots")
    parser.add_argument("--check", action="store_true", help="fail when the registry or a snapshot is stale")
    parser.add_argument("--extra-course", action="append", default=[], metavar="ID",
                        help="render an experiment course outside courses/manifest.json (repeatable)")
    parser.add_argument("--json", action="store_true", help="print a machine-readable summary")
    parser.add_argument("--emit", type=Path, default=None, metavar="DIR",
                        help="also write the derived semantics ledger into DIR (never the repository)")
    args = parser.parse_args(argv)
    try:
        generated = artifacts(args.root, args.extra_course)
        if args.write:
            written = write(args.root, args.extra_course, generated)
        else:
            written = []
        problems = check(args.root, args.extra_course, generated)
        if args.emit is not None:
            args.emit.mkdir(parents=True, exist_ok=True)
            for name, content in reports(args.root, args.extra_course).items():
                (args.emit / name).write_text(content, encoding="utf-8")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    summary = {"generators": GENERATORS, "written": written,
               "outputs": sorted(generated),
               "reports": "on-demand" if args.emit is None else str(args.emit)}
    print(json.dumps(summary, ensure_ascii=False, indent=2 if not args.json else None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
