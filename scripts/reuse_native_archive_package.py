#!/usr/bin/env python3
"""Read-only authorization of one exact official proof-only native package.

No rendering, GitHub mutation, or Release registration takes place here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import zipfile

REPO = "eghrhegpe/Blender-Ai-Motion-Studio"
WORKFLOW = ".github/workflows/procedural-cover-release.yml"
REVALIDATION_WORKFLOW = ".github/workflows/native-package-revalidate.yml"
ARTIFACT = "procedural-cover-package"
SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
MAX_ZIP = 2_000_000_000
MAX_UNPACKED = 4_000_000_000
MAX_MEMBERS = 30_000
# A historical production proof may be reused only for verifier/publication
# revisions. All actual renderer, geometry, input, player and registry bytes
# must remain at their source-commit versions. The workflow producer prefix
# must also match exactly, even though the publication suffix may evolve.
VERIFIER_ONLY = frozenset({WORKFLOW, REVALIDATION_WORKFLOW, "scripts/prepare_native_archive_release.py",
    "scripts/reuse_native_archive_package.py", "tests/test_native_archive_release.py",
    "tests/test_reuse_native_archive_package.py", "workbench/arachne-course/README.md"})


def verify_proof_history(root, source, publication):
    require(SHA.fullmatch(source) and SHA.fullmatch(publication), "invalid proof commit")
    if source == publication:
        return
    root = Path(root).resolve()
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root)
    require(subprocess.run(["git", "merge-base", "--is-ancestor", source, publication],
                           cwd=root).returncode == 0, "proof source is not a publication ancestor")
    paths = set(git("diff", "--no-renames", "--name-only", "-z", source, publication).decode("utf-8").split("\0")) - {""}
    require(paths <= VERIFIER_ONLY, "producer or course inputs changed since the source proof")
    marker = b"\n  validate-reuse:\n"
    older, newer = (git("show", commit + ":" + WORKFLOW) for commit in (source, publication))
    require(older.count(marker) == newer.count(marker) == 1 and older.split(marker)[0] == newer.split(marker)[0],
            "producer workflow definition changed since the source proof")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def read(path):
    return json.loads(Path(path).read_bytes())


def pages(records, key):
    require(isinstance(records, list) and records and isinstance(records[0].get("total_count"), int),
            f"invalid paginated {key} response")
    rows = [x for page in records for x in page[key]]
    require(len(rows) == records[0]["total_count"] and all(
        page["total_count"] == len(rows) for page in records), f"incomplete paginated {key} response")
    return rows


def resolve(repo, source_run, current_run, commit, master, workflow, run, jobs_pages, artifact_pages, *, root=None, revalidate_failed_check=False):
    require(repo == REPO and SHA.fullmatch(commit) and master == commit,
            "package must be published from unchanged exact master")
    require(type(source_run) is int and source_run > 0 and source_run != current_run,
            "invalid or current source package run")
    require(workflow["path"] == WORKFLOW and run["id"] == source_run and
            run["workflow_id"] == workflow["id"] and run["path"] == WORKFLOW,
            "source belongs to another workflow")
    # A failed checker is eligible only for the read-only revalidation workflow.
    # It cannot authorize publication via the default successful-proof path.
    expected_conclusion = "failure" if revalidate_failed_check else "success"
    require(run["event"] == "workflow_dispatch" and run["head_branch"] == "master"
            and SHA.fullmatch(run["head_sha"]) and run["status"] == "completed"
            and run["conclusion"] == expected_conclusion and run["run_attempt"] == 1,
            "source is not an eligible first-attempt manual master run")
    source_commit = run["head_sha"]
    if source_commit != commit:
        require(root is not None, "historical proof requires verifier-only ancestry proof")
        verify_proof_history(root, source_commit, commit)
    # Artifacts are run-bound but their REST metadata is not attempt-bound.
    # A rerun could retain an artifact from a different attempt; require an unambiguous first attempt.
    rid = run["repository"]["id"]
    require(type(rid) is int and rid > 0 and run["repository"]["full_name"] == repo
            and run["head_repository"]["id"] == rid
            and run["head_repository"]["full_name"] == repo,
            "source is not from the original repository")
    expected = dict(zip(("prepare", "prepare-native", "check-native", "publish"),
                        ("skipped", "success", expected_conclusion, "skipped")))
    by_name = {}
    for job in pages(jobs_pages, "jobs"):
        require(job["name"] not in by_name and job["run_id"] == source_run
                and job.get("run_attempt", 1) == 1 and job["head_sha"] == source_commit
                and job["status"] == "completed", "ambiguous or detached source job")
        by_name[job["name"]] = job["conclusion"]
    require(all(by_name.get(name) == result for name, result in expected.items())
            and all(result == "skipped" for name, result in by_name.items() if name not in expected),
            "source was not an eligible native proof-only workflow")
    matches = [a for a in pages(artifact_pages, "artifacts") if a["name"] == ARTIFACT]
    require(len(matches) == 1, "source package artifact missing or ambiguous")
    a = matches[0]
    ar = a["workflow_run"]
    require(ar["id"] == source_run and ar["head_sha"] == source_commit and ar["head_branch"] == "master"
            and ar["repository_id"] == rid and ar["head_repository_id"] == rid,
            "artifact is detached from exact source run")
    require(type(a["id"]) is int and a["id"] > 0 and a["expired"] is False
            and type(a["size_in_bytes"]) is int and 0 < a["size_in_bytes"] <= MAX_ZIP
            and isinstance(a.get("digest"), str) and DIGEST.fullmatch(a["digest"]),
            "source artifact expired or has no valid bounded SHA256 receipt")
    return {"source_run": source_run, "source_commit": source_commit, "publication_commit": commit, "artifact_id": a["id"],
            "artifact_sha256": a["digest"].removeprefix("sha256:"), "artifact_bytes": a["size_in_bytes"]}


def extract(archive, out, size, digest):
    """Check actual GitHub ZIP bytes and reject unsafe members before writing."""
    archive, out = Path(archive), Path(out)
    require(re.fullmatch(r"[0-9a-f]{64}", digest) and 0 < size <= MAX_ZIP and
            archive.stat().st_size == size, "download ZIP length differs from GitHub receipt")
    with archive.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == digest,
                "download ZIP digest differs from GitHub receipt")
    require(not out.exists(), "expected new frozen package directory")
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        require(0 < len(infos) <= MAX_MEMBERS and
                sum(i.file_size for i in infos) <= MAX_UNPACKED,
                "archive member/expanded size limit exceeded")
        names = set()
        for info in infos:
            # Reject separators normalized by Windows and names truncated at NUL.
            require(info.orig_filename == info.filename, "unsafe or duplicate ZIP member")
            name = info.filename
            path = name[:-1] if info.is_dir() else name
            segments = path.split("/")
            typ = stat.S_IFMT(info.external_attr >> 16)
            require(path and not any(part in ("", ".", "..") for part in segments)
                    and not any(c in path for c in ("\\", "\0", ":"))
                    and not PurePosixPath(path).is_absolute()
                    and PurePosixPath(path).parts[0] in ("originals", "preview", "package", "entry.json")
                    and path.casefold() not in names
                    and typ in ((0, stat.S_IFDIR) if info.is_dir() else (0, stat.S_IFREG)),
                    "unsafe or duplicate ZIP member")
            require(not info.flag_bits & 1 and (not info.is_dir() or info.file_size == 0),
                    "encrypted or malformed ZIP member")
            names.add(path.casefold())
        out.mkdir(parents=True, exist_ok=False)
        for info in infos:
            dest = out.joinpath(*PurePosixPath(info.filename).parts)
            if info.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, dest.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
    require((out / "entry.json").is_file() and all((out / d).is_dir() for d in
            ("originals", "preview", "package")), "frozen package stage is incomplete")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    r = sub.add_parser("resolve")
    r.add_argument("--repo", required=True)
    r.add_argument("--source-run", type=int, required=True)
    r.add_argument("--current-run", type=int, required=True)
    r.add_argument("--commit", required=True)
    r.add_argument("--master", required=True)
    for name in ("workflow", "run", "jobs", "artifacts"):
        r.add_argument("--" + name, type=Path, required=True)
    r.add_argument("--output", type=Path, required=True)
    r.add_argument("--root", type=Path, required=True)
    r.add_argument("--revalidate-failed-check", action="store_true",
                   help="Read-only revalidation; never authorizes publishing a failed source.")
    e = sub.add_parser("extract")
    e.add_argument("--archive", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True)
    e.add_argument("--size", type=int, required=True)
    e.add_argument("--digest", required=True)
    a = p.parse_args()
    if a.action == "resolve":
        row = resolve(a.repo, a.source_run, a.current_run, a.commit, a.master,
                      read(a.workflow), read(a.run), read(a.jobs), read(a.artifacts), root=a.root,
                      revalidate_failed_check=a.revalidate_failed_check)
        with a.output.open("a", encoding="utf-8") as f:
            for k, v in row.items():
                print(f"{k}={v}", file=f)
    else:
        extract(a.archive, a.out, a.size, a.digest)


if __name__ == "__main__":
    main()
