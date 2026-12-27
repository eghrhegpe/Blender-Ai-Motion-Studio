#!/usr/bin/env python3
"""Evidence manifest: the file list under an evidence directory, with sizes and SHA-256.

    python3 scripts/evidence_manifest.py --write docs/media/evidence/body-gt
    python3 scripts/evidence_manifest.py --check docs/media/evidence/body-gt

Why this exists
---------------
Report tests used to assert `docs/media/evidence/body-gt/<name>` by hard-coded
path. That froze the directory layout: moving a process screenshot into
`docs/archive/...` turned nine tests red even though nothing was lost. The
manifest separates two questions:

    which evidence must exist?   -> the manifest
    where does it live today?    -> the manifest entry's `path`

A moved file keeps its entry and gets a `path` pointing at the new location, so
the same assertion still guards it. `--check` also catches a file swapped for a
different image of the same size, which a bare `st_size > 5000` never did.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import sys
from pathlib import Path

MANIFEST_NAME = "manifest.json"
SCHEMA = 1
# Evidence bytes plus their sidecar files; everything else in the tree is ignored.
KEEP_SUFFIXES = {".webp", ".png", ".jpg", ".jpeg", ".gif", ".json"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect(root: Path, keep: set[str] | None = None) -> list[Path]:
    """Files under `root` that belong in the manifest, as relative paths, sorted."""
    keep = keep or KEEP_SUFFIXES
    out = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name == MANIFEST_NAME:
            continue
        if path.suffix.lower() not in keep:
            continue
        out.append(path.relative_to(root))
    return out


# Markdown trees that may cite evidence. build/ and _site/ are copies; counting
# them would make every file look referenced.
MD_SKIP_DIRS = {"build", "_site", ".git", "node_modules", "release-assets"}
ARCHIVE_DIR = "docs/archive"


def _walk(repo: Path, suffix: str):
    """Yield files with `suffix` under `repo`, pruning skipped directories.

    `rglob` descends into `build/` and `_site/`, which hold tens of thousands of
    copies; pruning at the directory level takes this scan from a minute to a
    second.
    """
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = [d for d in dirnames if d not in MD_SKIP_DIRS]
        for name in filenames:
            if name.endswith(suffix):
                yield Path(dirpath) / name


def _normalise(md_path: Path, target: str, repo: Path) -> str | None:
    """Repository-relative path a markdown link points at, or None for external links."""
    target = target.split("#")[0].strip()
    if not target or target.startswith(("http://", "https://", "mailto:", "<")):
        return None
    try:
        resolved = (md_path.parent / target).resolve()
        return resolved.relative_to(repo).as_posix()
    except (ValueError, OSError):
        return None


def _glob_mentions(pattern: str, md: Path, repo: Path, root: Path,
                   wanted: set[str]) -> set[str]:
    """Match evidence-family mentions without treating unrelated globs as citations.

    Explicit paths may be repository-relative or document-relative. A bare
    filename family needs a literal identifier (e.g. e1*_report.json); * by
    itself only describes a file type. An ellipsis is an explicit shorthand
    for an omitted directory, not the root of the filesystem.
    """
    for omitted in ("…/", ".../"):
        if pattern.startswith(omitted):
            pattern = pattern[len(omitted):]
            break
    if "/" not in pattern:
        if not re.search(r"[A-Za-z0-9]", pattern.rsplit(".", 1)[0]):
            return set()
        return {key for key in wanted
                if fnmatch.fnmatchcase(Path(key).name, pattern)}
    if Path(pattern).is_absolute():
        return set()
    # Path.match with an absolute pattern anchors the whole path and does not
    # let a filename star cross into an unrelated directory.
    patterns = {(base / pattern).resolve().as_posix()
                for base in (repo, md.parent)}
    return {key for key in wanted
            if any((root / key).match(p) for p in patterns)}


def scan_usage(root: Path, repo: Path | None = None) -> dict[str, dict[str, list[str]]]:
    """Who cites each evidence file under `root`.

    Three buckets, because "cited" is not one thing:

    - `live`      a markdown link from a document outside `docs/archive/`
    - `archived`  a markdown link from an archived experiment log
    - `mention`   the bare filename appears in prose, inside backticks or a table
    - `tests`     a test or workbench script names the file (tests read json
                  reports directly, so a report with only a `tests` citation is
                  still load-bearing)

    Only `live` means a page actually shows the file. `mention` still counts as
    traceable evidence: `BODY-GT-E3.md` says
    "归档证据：`docs/media/evidence/body-gt/e3_compare.webp`" without an image
    link, and dropping that screenshot would break the record.
    """
    root = Path(root).resolve()
    repo = Path(repo).resolve() if repo is not None else repo_root(root)
    wanted = {rel.as_posix() for rel in collect(root)}
    usage = {rel: {"live": [], "archived": [], "mention": [], "tests": []}
             for rel in wanted}
    by_name = {rel.rsplit("/", 1)[-1]: rel for rel in wanted}
    token = re.compile(r"[A-Za-z0-9_.\-/]+\.(?:webp|png|jpg|jpeg|gif|json)")
    # Docs often list a family instead of each file:
    #   "证据：`e1_metric_grad_colnorm*_report.json`"
    #   "| `x3_A_boot_*.webp` | 各路单图 |"
    glob_pattern = re.compile(r"(?:…/)?[A-Za-z0-9_.\-/]*\*[A-Za-z0-9_.\-/]*\.(?:webp|png|jpg|jpeg|gif|json)")
    prefix = root.relative_to(repo).as_posix() + "/"
    link = re.compile(r"\]\(([^)\s]+)\)")
    for md in sorted(_walk(repo, ".md")):
        rel_md = md.relative_to(repo)
        try:
            text = md.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        bucket = "archived" if rel_md.as_posix().startswith(ARCHIVE_DIR) else "live"
        linked = set()
        for target in link.findall(text):
            resolved = _normalise(md, target, repo)
            if resolved is None or not resolved.startswith(prefix):
                continue
            key = resolved[len(prefix):]
            linked.add(key)
            if key in usage and rel_md.as_posix() not in usage[key][bucket]:
                usage[key][bucket].append(rel_md.as_posix())
        named = {Path(tok).name for tok in token.findall(text)} & by_name.keys()
        mentioned = {by_name[name] for name in named}
        for pattern in glob_pattern.findall(text):
            mentioned |= _glob_mentions(pattern, md, repo, root, wanted)
        for key in mentioned:
            if key in linked:
                continue
            if rel_md.as_posix() not in usage[key]["mention"]:
                usage[key]["mention"].append(rel_md.as_posix())
    for py in sorted(_walk(repo, ".py")):
        rel_py = py.relative_to(repo).as_posix()
        if not (rel_py.startswith("tests/") or rel_py.startswith("workbench/")):
            continue
        try:
            text = py.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        named = {Path(tok).name for tok in token.findall(text)} & by_name.keys()
        for name in named:
            key = by_name[name]
            if rel_py not in usage[key]["tests"]:
                usage[key]["tests"].append(rel_py)
    return dict(sorted(usage.items()))


def build(root: Path, keep: set[str] | None = None, previous: dict | None = None,
          with_usage: bool = True) -> dict:
    """Manifest for `root`.

    Live files are re-hashed. Entries previously marked `archived` survive even
    though the file no longer sits under `root`, so a rebuild never silently
    drops evidence that was moved elsewhere.
    """
    root = Path(root).resolve()
    prev_files = (previous or {}).get("files", {})
    files = {}
    for rel in collect(root, keep):
        # A file back under `root` is live again: no `path` override, no `archived`.
        files[rel.as_posix()] = {"bytes": (root / rel).stat().st_size,
                                 "sha256": sha256_file(root / rel)}
    for rel, old in prev_files.items():
        if rel in files or not old.get("archived"):
            continue
        files[rel] = old
    usage = scan_usage(root) if with_usage else {}
    for rel, entry in files.items():
        cited = usage.get(rel)
        if cited and any(cited.values()):
            entry["used_by"] = cited
    return {
        "schema": SCHEMA,
        "root": root.as_posix(),
        "note": "Generated by scripts/evidence_manifest.py. Entries marked `archived` live "
                "at the repository-relative `path`; everything else sits at root/<key>.",
        "files": dict(sorted(files.items())),
    }


def load(root: Path) -> dict:
    root = Path(root).resolve()
    path = root / MANIFEST_NAME
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA:
        raise ValueError(f"{path}: unsupported schema {data.get('schema')!r}")
    if not isinstance(data.get("files"), dict):
        raise ValueError(f"{path}: files must be an object")
    return data


def repo_root(start: Path) -> Path:
    """Nearest ancestor that looks like the repository root."""
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return start


def resolve(root: Path, rel: str, data: dict | None = None) -> Path:
    """Absolute path of one manifest entry; honours the `path` override.

    A `path` override is repository-relative, so archiving evidence keeps the
    entry (and therefore the assertion) intact.
    """
    data = data if data is not None else load(root)
    entry = data["files"].get(rel)
    if entry is None:
        return root / rel
    override = entry.get("path")
    if not override:
        return root / rel
    override_path = Path(override)
    if override_path.is_absolute():
        return override_path
    return (repo_root(root) / override_path).resolve()


def check(root: Path) -> list[str]:
    root = Path(root).resolve()
    """Problems found: missing files, size drift, digest drift, unlisted extras."""
    data = load(root)
    problems = []
    for rel, entry in data["files"].items():
        path = resolve(root, rel, data)
        if not path.is_file():
            problems.append(f"missing: {rel} (looked at {path})")
            continue
        size = path.stat().st_size
        if size != entry.get("bytes"):
            problems.append(f"size: {rel} is {size}, manifest says {entry.get('bytes')}")
        digest = sha256_file(path)
        if digest != entry.get("sha256"):
            problems.append(f"sha256: {rel} digest changed")
    listed = set(data["files"])
    for rel in collect(root):
        if rel.as_posix() not in listed:
            problems.append(f"unlisted: {rel.as_posix()} exists but is not in the manifest")
    return problems


def archive(root: Path, rel: str, target: str) -> None:
    """Mark one entry as archived at a repository-relative `target`.

    The file itself must already be in place; this only records where it went so
    the assertion in the report tests keeps guarding it.
    """
    data = load(root)
    entry = data["files"].get(rel)
    if entry is None:
        raise SystemExit(f"{rel!r} is not in the manifest")
    target_path = repo_root(root) / target
    if not target_path.is_file():
        raise SystemExit(f"target does not exist: {target_path}")
    entry["archived"] = True
    entry["path"] = target
    entry["bytes"] = target_path.stat().st_size
    entry["sha256"] = sha256_file(target_path)
    (root / MANIFEST_NAME).write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def summary(root: Path) -> dict:
    """How each evidence file is held: live figure, logged, mentioned, or only tested."""
    data = load(root)
    buckets = {"live": [], "archived": [], "mention": [], "tests": [], "uncited": []}
    for rel, entry in data["files"].items():
        cited = {k: v for k, v in (entry.get("used_by") or {}).items() if v}
        if not cited:
            buckets["uncited"].append(rel)
            continue
        # Highest tier wins: a file both shown and logged counts as live.
        for tier in ("live", "archived", "mention", "tests"):
            if cited.get(tier):
                buckets[tier].append(rel)
                break
    return buckets


def orphans(root: Path) -> list[str]:
    """Evidence with no live citation: only archived logs point at it, or nobody does."""
    data = load(root)
    out = []
    for rel, entry in data["files"].items():
        cited = entry.get("used_by") or {}
        if not any(cited.values()):
            out.append(rel)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", metavar="DIR", help="rebuild DIR/manifest.json")
    parser.add_argument("--check", metavar="DIR", help="verify DIR against its manifest")
    parser.add_argument("--orphans", metavar="DIR",
                        help="list evidence nothing cites at all (no link, no mention, no test)")
    parser.add_argument("--summary", metavar="DIR",
                        help="count evidence by how it is held, and list the live figures")
    parser.add_argument("--archive", nargs=2, metavar=("DIR", "REL"),
                        help="mark DIR/REL as archived; requires --to")
    parser.add_argument("--to", metavar="PATH",
                        help="repository-relative location of the archived file")
    args = parser.parse_args(argv)
    if not (args.write or args.check or args.archive or args.orphans or args.summary):
        parser.error("pass --write DIR, --check DIR, --summary DIR, "
                     "--archive DIR REL --to PATH, or --orphans DIR")

    if args.archive:
        if not args.to:
            parser.error("--archive requires --to")
        archive(Path(args.archive[0]), args.archive[1], args.to)
        print(f"archived {args.archive[1]} -> {args.to}")

    if args.write:
        root = Path(args.write)
        if not root.is_dir():
            print(f"not a directory: {root}", file=sys.stderr)
            return 2
        previous = load(root) if (root / MANIFEST_NAME).is_file() else None
        data = build(root, previous=previous)
        (root / MANIFEST_NAME).write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{root / MANIFEST_NAME}: {len(data['files'])} entries")

    if args.summary:
        root = Path(args.summary)
        buckets = summary(root)
        data = load(root)
        total = sum(len(v) for v in buckets.values())
        print(f"{total} entries, by highest tier (exclusive):")
        for tier in ("live", "archived", "mention", "tests", "uncited"):
            print(f"  {tier:<9} {len(buckets[tier])}")
        print("raw citation counts (a file can sit in several):")
        for tier in ("live", "archived", "mention", "tests"):
            n = sum(1 for entry in data["files"].values()
                    if (entry.get("used_by") or {}).get(tier))
            print(f"  {tier:<9} {n}")
        if buckets["live"]:
            print("\nlive (a page shows these):")
            for rel in buckets["live"]:
                print(f"  {rel}")

    if args.orphans:
        root = Path(args.orphans)
        data = load(root)
        rows = orphans(root)
        for rel in rows:
            cited = data["files"][rel].get("used_by") or {}
            marker = (" ".join(f"{k} x{len(v)}" for k, v in cited.items() if v)
                      if cited else "uncited")
            print(f"{rel}\t{marker}")
        print(f"{len(rows)}/{len(data['files'])} entries have no live citation", file=sys.stderr)

    if args.check:
        problems = check(Path(args.check))
        for line in problems:
            print(line, file=sys.stderr)
        print(f"{args.check}: {len(problems)} problem(s)", file=sys.stderr)
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
