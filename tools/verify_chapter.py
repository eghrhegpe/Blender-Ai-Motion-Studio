"""Per-chapter incremental verification: ROOT/<name>/camera-plan.json paired with
RENDER/<name>/frame-manifest.json (whose cameraPlanSHA256 pins the plan bytes).
Missing, stale or half-prepared chapters are refused, never silently skipped.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RENDER = ROOT / "build" / "render"
PLAN_FILE, MANIFEST_FILE = "camera-plan.json", "frame-manifest.json"
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
MAX_REPORTED_ERRORS = 20


class ChapterError(ValueError):
    """A chapter is missing, unreadable, or its render does not match its plan."""


def _load(path, name):
    if not path.is_file():
        raise ChapterError(f"{name}: missing {path}")
    try:
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ChapterError(f"{name}: unreadable {path}: {exc}") from exc
    return data, raw


def verify_chapter(name, root=ROOT, render=RENDER):
    """Validate one prepared chapter and return its name."""
    if not isinstance(name, str) or not _NAME.fullmatch(name) or name.endswith("."):
        raise ChapterError(f"invalid chapter name: {name!r}")
    root, render = Path(root), Path(render)
    _, plan_bytes = _load(root / name / PLAN_FILE, name)
    manifest, _ = _load(render / name / MANIFEST_FILE, name)
    digest = manifest.get("cameraPlanSHA256")
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        raise ChapterError(f"{name}: {MANIFEST_FILE} lacks a valid cameraPlanSHA256")
    if digest != hashlib.sha256(plan_bytes).hexdigest():
        raise ChapterError(f"{name}: render was made from a different camera plan")
    return name


def discover(root=ROOT, render=RENDER):
    """Sorted names of every chapter folder present under either root."""
    root, render = Path(root), Path(render)
    if not root.is_dir() or not render.is_dir():
        raise ChapterError(f"missing chapter root: {root if not root.is_dir() else render}")
    return sorted({p.name for base in (root, render) for p in base.iterdir()
                   if p.is_dir()})


def chapters(names=None, root=ROOT, render=RENDER):
    """Verify selected chapters (None = discover; string = comma-separated) and return their names."""
    if isinstance(names, str):
        names = [part.strip() for part in names.split(",") if part.strip()]
    if names is None:
        chosen = discover(root, render)
    else:
        chosen = list(dict.fromkeys(names))
    if not chosen:
        raise ChapterError("no chapters selected")
    # Chapter names also become log and evidence paths on Windows.
    if len({name.casefold() for name in chosen if isinstance(name, str)}) != len(chosen):
        raise ChapterError("invalid or conflicting chapter names")
    verified, errors = [], []
    for name in chosen:
        try:
            verified.append(verify_chapter(name, root, render))
        except ChapterError as exc:
            errors.append(str(exc))
    if errors:
        shown = errors[:MAX_REPORTED_ERRORS]
        hidden = len(errors) - len(shown)
        lines = [f"{len(errors)} chapter(s) failed verification:"]
        lines.extend(f"  - {msg}" for msg in shown)
        if hidden:
            lines.append(f"  ... and {hidden} more error(s) not shown")
        raise ChapterError("\n".join(lines))
    return verified


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chapters", nargs="*", help="chapter names; omit to discover prepared ones")
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--render", type=Path, default=RENDER)
    a = p.parse_args(argv)
    try:
        found = chapters(a.chapters or None, a.root, a.render)
    except ChapterError as exc:
        p.exit(1, f"verify_chapter: {exc}\n")
    print(json.dumps(found, ensure_ascii=False))


if __name__ == "__main__":
    raise SystemExit(main())
