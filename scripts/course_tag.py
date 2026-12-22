"""Recognise and validate `course-<course>-V<version>` release tags.

A release tag is the explicit release intent for one course version. It names a commit;
the tag's target commit must already be reachable from the release branch and must contain
that course's source file. This module is intentionally read-only: it never creates, moves
or deletes tags, never builds anything, and never publishes a release.

Commands (stdlib only):

    python scripts/course_tag.py parse course-goblet-V3 --json
    python scripts/course_tag.py validate course-goblet-V3 --root . --master-ref origin/master --json
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import releases_index  # noqa: E402

TAG_PATTERN = r"^course-(?P<course>[a-z0-9][a-z0-9_-]*)-(?P<version>V[0-9]+(?:\.[0-9]+)*)$"
TAG_RE = re.compile(TAG_PATTERN)


def _git(root, *args, timeout=30):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=timeout)


def _git_text(root, *args):
    proc = _git(root, *args)
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError(detail[-1] if detail else f"git {' '.join(args)} failed")
    return proc.stdout.decode("utf-8", "replace").strip()


def parse_tag(tag):
    """Return {tag, course, version} for a strict course release tag, else raise ValueError."""
    if not isinstance(tag, str) or not tag:
        raise ValueError("release tag must be a non-empty string")
    match = TAG_RE.fullmatch(tag)
    if not match:
        raise ValueError(
            f"not a course release tag: {tag!r} (expected course-<course>-V<version>, "
            "for example course-goblet-V3 or course-tshirt-d-V2.1)"
        )
    course = match.group("course")
    version = match.group("version")
    if course.endswith("-") or "--" in course:
        raise ValueError(f"not a course release tag: {tag!r} (invalid course id {course!r})")
    if not releases_index.COURSE.fullmatch(course) or not releases_index.VERSION.fullmatch(version):
        raise ValueError(f"not a course release tag: {tag!r}")
    return {"tag": tag, "course": course, "version": version}


def _resolve_tag_commit(root, tag):
    proc = _git(root, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
    if proc.returncode != 0:
        raise ValueError(f"tag {tag!r} does not exist in this repository")
    return proc.stdout.decode("utf-8", "replace").strip()


def validate_tag(tag, root=".", commit=None, master_ref="origin/master",
                 require_master=True, require_source=True, require_annotated=False):
    """Validate tag syntax, target commit, master ancestry and course source presence."""
    info = parse_tag(tag)
    root = Path(root)
    requested_commit = commit or _resolve_tag_commit(root, tag)
    try:
        source_commit = _git_text(root, "rev-parse", "--verify", f"{requested_commit}^{{commit}}")
    except ValueError as error:
        raise ValueError(f"cannot resolve commit {requested_commit!r}: {error}") from error

    info["source_commit"] = source_commit
    info["course_source"] = f"courses/{info['course']}/{info['course']}.json"
    info["tag_type"] = None
    proc = _git(root, "cat-file", "-t", f"refs/tags/{tag}")
    if proc.returncode == 0:
        info["tag_type"] = proc.stdout.decode("utf-8", "replace").strip()
        if commit:
            tag_commit = _resolve_tag_commit(root, tag)
            if tag_commit != source_commit:
                raise ValueError(
                    f"tag {tag!r} points at {tag_commit}, which does not match "
                    f"requested source commit {source_commit}"
                )

    if require_annotated and info["tag_type"] != "tag":
        raise ValueError(
            f"tag {tag!r} must be an annotated tag (create it with: git tag -a {tag} -m ...)"
        )
    if require_source:
        probe = _git(root, "cat-file", "-e", f"{source_commit}:{info['course_source']}")
        if probe.returncode != 0:
            raise ValueError(
                f"commit {source_commit} does not contain course source {info['course_source']}"
            )
    if require_master:
        probe = _git(root, "merge-base", "--is-ancestor", source_commit, master_ref)
        if probe.returncode != 0:
            raise ValueError(
                f"source commit {source_commit} is not in the history of {master_ref!r}; "
                "release tags must point at a commit on the release branch"
            )
    return info


def main(argv=None):
    parser = argparse.ArgumentParser(description="Parse and validate course release tags")
    commands = parser.add_subparsers(dest="command", required=True)
    parse_cmd = commands.add_parser("parse")
    parse_cmd.add_argument("tag")
    parse_cmd.add_argument("--json", action="store_true")
    validate_cmd = commands.add_parser("validate")
    validate_cmd.add_argument("tag")
    validate_cmd.add_argument("--root", type=Path, default=SCRIPT_DIR.parent)
    validate_cmd.add_argument("--commit", help="commit-ish the tag points to (defaults to refs/tags/<tag>)")
    validate_cmd.add_argument("--master-ref", default="origin/master")
    validate_cmd.add_argument("--allow-non-master", action="store_true")
    validate_cmd.add_argument("--no-source-check", action="store_true")
    validate_cmd.add_argument("--require-annotated", action="store_true")
    validate_cmd.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "parse":
            info = parse_tag(args.tag)
        else:
            info = validate_tag(
                args.tag, args.root, commit=args.commit, master_ref=args.master_ref,
                require_master=not args.allow_non_master,
                require_source=not args.no_source_check,
                require_annotated=args.require_annotated,
            )
    except ValueError as error:
        if args.json:
            print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        else:
            print(f"error: {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"ok": True, **info}, ensure_ascii=False))
    else:
        print(f"{info['tag']}: course={info['course']} version={info['version']}"
              + (f" commit={info['source_commit']}" if "source_commit" in info else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())