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
REVALIDATION_ARTIFACT = "native-package-revalidation-receipt"
MAX_RECEIPT_ZIP = 1_048_576
MAX_RECEIPT_JSON = 65_536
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


# Exact, reviewed transition from the native proof's source tree through
# independent scene-only N20 dense teaching work. These paths are NOT
# generally verifier-only. The only shared archive import, native_detail,
# differs by one return-list entry in usesDenseChapterHud, which neither
# capture.mjs nor arachne_transaction_visual.mjs imports or invokes. Other
# scene files belong to its separate director render/verify entry point.
# Reject any other blob, deletion, non-regular file, or mode change.
REVIEWED_SCENE_TRANSITIONS = {
    "scripts/arachne_director_plan.py": (
        "5844aef0d027dad447b070e118952535299de15c", "92550e620e69b66fd1d1add3630024e39b0a465b"),
    "scripts/arachne_director_verify.py": (
        "d7c811fcb7d641e95412423a65d2e387e0b338f1", "eb6009f389ef977ec18119b48ac1670926be0c0a"),
    "scripts/arachne_native_detail.mjs": (
        "b0f6ce6571405feb3901609c1acf31ce0fabd434", "71d4e02df5f984f24fa6d65073101da2bf763f80"),
    "scripts/arachne_native_render.mjs": (
        "e3252d1326efce7523a688ad745e1f5da9651db1", "2de4c331dd9e3a8f277e7889e263f77b55eb7003"),
    "tests/test_arachne_director_fullframe_verify.py": (
        "1622f7e873cf9a56e79757acaed653f0530dad19", "1da3e4fc0f39a050795b4dbb3beeae5f19ebfa13"),
}


# Exact N31 proof → independently reviewed L1-only sibling commit. None
# denotes a file absent in the producer tree. These six paths are NOT a
# reusable allowlist; the producer and base commit and both endpoint blobs
# must match. The native workflow never calls the L1 runner/cache.
REVIEWED_RUNNER_SOURCE = "80295aed7c394912a3b2b57133b419c9bf5903dd"
REVIEWED_RUNNER_BASE = "661779c3d53de386f76f308669b92f6858806dce"
REVIEWED_RUNNER_TRANSITIONS = {
    "run_tests.py": ("242b0dee45f51fba689056604de1ab5238f614d6", "f9fc10e2e0d7895d6c7c72318cdab9691a4e02ef"),
    "tests/runner/cache.py": ("a42092b46cab49f653eebbcdd17bdb3f374de8db", "c3c9187fea261ade0e7d1fcf22a06799391a8043"),
    "tests/test_cache_controls.py": (None, "fef96d4eb53a642f9b060814b538eb3f37192dd6"),
    "tests/test_gate_perf.py": ("e6bd640e80e04dd6ca1aaed5a205be656a9cb262", "48e18812223f3c8405ea157f252d1446a5dd40da"),
    "tests/test_verify_runner.py": ("1148773c2e2b60279f258b6e89430c1b6cef609b", "68f7cafdd1498a643e7d7c3f54c038b2860a1e11"),
    "tools/verify.py": ("5d3fcdf7249dc66f4ef7c0d9ba77b8537b6ee7b8", "32147fb82b28dd942634e5bde243499f734ef99c"),
}


def verify_proof_history(root, source, publication, *, allow_reviewed_scene=False):
    require(SHA.fullmatch(source) and SHA.fullmatch(publication), "invalid proof commit")
    if source == publication:
        return
    root = Path(root).resolve()
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root)
    require(subprocess.run(["git", "merge-base", "--is-ancestor", source, publication],
                           cwd=root).returncode == 0, "proof source is not a publication ancestor")
    paths = set(git("diff", "--no-renames", "--name-only", "-z", source, publication).decode("utf-8").split("\0")) - {""}
    runner_transition = source == REVIEWED_RUNNER_SOURCE and subprocess.run(
        ["git", "merge-base", "--is-ancestor", REVIEWED_RUNNER_BASE, publication],
        cwd=root).returncode == 0
    for path in paths - VERIFIER_ONLY:
        runner_pair = REVIEWED_RUNNER_TRANSITIONS.get(path) if runner_transition else None
        pair = runner_pair or (REVIEWED_SCENE_TRANSITIONS.get(path) if allow_reviewed_scene else None)
        require(pair is not None, "producer or course inputs changed since the source proof")
        for commit, blob in zip((source, publication), pair, strict=True):
            expected = b"" if blob is None else f"100644 blob {blob}\t{path}\0".encode("utf-8")
            require(git("ls-tree", "-z", commit, "--", path) == expected,
                    "producer or course inputs changed since the source proof (unreviewed runner blob)" if runner_pair else
                    "producer or course inputs changed since the source proof (unreviewed scene blob)")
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
        verify_proof_history(root, source_commit, commit, allow_reviewed_scene=revalidate_failed_check)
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


def read_producer_output(path):
    keys = {"source_run", "source_commit", "publication_commit", "artifact_id", "artifact_sha256", "artifact_bytes"}
    pairs = [line.split("=", 1) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    require(all(len(p) == 2 for p in pairs) and len(pairs) == len(keys) and {p[0] for p in pairs} == keys,
            "invalid original producer receipt")
    obj = dict(pairs)
    require(all(re.fullmatch(r"[1-9][0-9]*", obj[k]) for k in ("source_run", "artifact_id", "artifact_bytes"))
            and SHA.fullmatch(obj["source_commit"]) and SHA.fullmatch(obj["publication_commit"])
            and re.fullmatch(r"[0-9a-f]{64}", obj["artifact_sha256"]), "invalid producer receipt values")
    return obj


def exact_json(raw):
    def unique(pairs):
        out = {}
        for k, v in pairs:
            require(k not in out, "duplicate revalidation receipt key")
            out[k] = v
        return out
    return json.loads(raw, object_pairs_hook=unique)


def resolve_revalidation(repo, revalidation_run, current_run, commit, master, workflow, run,
                         jobs_pages, artifact_pages, source, old_tag, version, receipt_zip, *, root):
    """A failed checker can authorize publication only with a separate official passing receipt."""
    require(repo == REPO and SHA.fullmatch(commit) and master == commit
            and source["publication_commit"] == commit and type(revalidation_run) is int
            and revalidation_run > 0 and revalidation_run not in (int(source["source_run"]), current_run),
            "invalid revalidation publication identity")
    require(workflow["path"] == REVALIDATION_WORKFLOW and run["id"] == revalidation_run
            and run["workflow_id"] == workflow["id"] and run["path"] == REVALIDATION_WORKFLOW
            and run["event"] == "workflow_dispatch" and run["head_branch"] == "master"
            and SHA.fullmatch(run["head_sha"]) and run["status"] == "completed"
            and run["conclusion"] == "success" and run["run_attempt"] == 1,
            "not a successful first-attempt official revalidation")
    verifier = run["head_sha"]
    rid = run["repository"]["id"]
    require(type(rid) is int and rid > 0 and run["repository"]["full_name"] == repo
            and run["head_repository"]["id"] == rid and run["head_repository"]["full_name"] == repo,
            "revalidation from another repository")
    verify_proof_history(root, source["source_commit"], verifier)
    verify_proof_history(root, verifier, commit, allow_reviewed_scene=True)
    def wf(rev):
        return subprocess.check_output(["git", "show", rev + ":" + REVALIDATION_WORKFLOW], cwd=root)
    require(wf(verifier) == wf(commit), "revalidation workflow changed since successful proof")
    jobs = pages(jobs_pages, "jobs")
    require(len(jobs) == 1 and jobs[0]["name"] == "revalidate" and jobs[0]["run_id"] == revalidation_run
            and jobs[0].get("run_attempt", 1) == 1 and jobs[0]["head_sha"] == verifier
            and jobs[0]["status"] == "completed" and jobs[0]["conclusion"] == "success",
            "detached or unsuccessful revalidation job")
    arts = pages(artifact_pages, "artifacts")
    require(len(arts) == 1 and arts[0]["name"] == REVALIDATION_ARTIFACT,
            "revalidation receipt artifact missing/ambiguous")
    a = arts[0]
    ar = a["workflow_run"]
    require(ar["id"] == revalidation_run and ar["head_sha"] == verifier and ar["head_branch"] == "master"
            and ar["repository_id"] == rid and ar["head_repository_id"] == rid
            and type(a["id"]) is int and a["id"] > 0 and a["expired"] is False
            and type(a["size_in_bytes"]) is int and 0 < a["size_in_bytes"] <= MAX_RECEIPT_ZIP
            and isinstance(a.get("digest"), str) and DIGEST.fullmatch(a["digest"]),
            "detached or invalid revalidation artifact metadata")
    receipt_zip = Path(receipt_zip)
    require(receipt_zip.stat().st_size == a["size_in_bytes"], "receipt ZIP size differs")
    with receipt_zip.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == a["digest"].removeprefix("sha256:"),
                "receipt ZIP digest differs")
    with zipfile.ZipFile(receipt_zip) as z:
        infos = z.infolist()
        require(len(infos) == 1, "unexpected revalidation receipt ZIP inventory")
        info = infos[0]
        require(info.filename == info.orig_filename == "receipt.json" and not info.is_dir()
                and not info.flag_bits & 1 and stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG)
                and 0 < info.file_size <= MAX_RECEIPT_JSON, "unsafe revalidation receipt ZIP member")
        receipt = exact_json(z.read(info))
    expected = {"schema": "bams-native-package-revalidation-v1", "status": "passed",
                "source_conclusion": "failure", "source_attempt": 1, "source_prepare_native": "success",
                "source_check_native": "failure", "verifier_attempt": 1, "published": False,
                "old_tag": old_tag, "version": version, "source_run": source["source_run"],
                "source_commit": source["source_commit"], "artifact_id": source["artifact_id"],
                "artifact_sha256": source["artifact_sha256"], "artifact_bytes": source["artifact_bytes"],
                "verifier_run": str(revalidation_run), "verifier_commit": verifier}
    require(isinstance(receipt, dict) and set(receipt) == set(expected) | {"entry_sha256"}
            and all(type(receipt[k]) is type(v) and receipt[k] == v for k, v in expected.items())
            and isinstance(receipt["entry_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", receipt["entry_sha256"]),
            "revalidation receipt does not bind original package and publication identity")
    return {"revalidation_run": revalidation_run, "revalidation_commit": verifier,
            "revalidation_receipt_artifact_id": a["id"],
            "revalidation_receipt_artifact_sha256": a["digest"].removeprefix("sha256:"),
            "entry_sha256": receipt["entry_sha256"]}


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
    v = sub.add_parser("verify-revalidation")
    for name in ("repo", "commit", "master", "old-tag", "version"):
        v.add_argument("--" + name, required=True)
    for name in ("revalidation-run", "current-run"):
        v.add_argument("--" + name, type=int, required=True)
    for name in ("workflow", "run", "jobs", "artifacts", "source", "receipt-zip", "root", "output"):
        v.add_argument("--" + name, type=Path, required=True)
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
    elif a.action == "verify-revalidation":
        row = resolve_revalidation(a.repo, a.revalidation_run, a.current_run, a.commit, a.master,
                                   read(a.workflow), read(a.run), read(a.jobs), read(a.artifacts),
                                   read_producer_output(a.source), a.old_tag, a.version, a.receipt_zip, root=a.root)
        with a.output.open("a", encoding="utf-8") as f:
            for k, v in row.items():
                print(f"{k}={v}", file=f)
    else:
        extract(a.archive, a.out, a.size, a.digest)


if __name__ == "__main__":
    main()
