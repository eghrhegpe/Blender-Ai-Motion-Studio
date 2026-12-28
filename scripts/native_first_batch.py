"""Plan first native archive releases from the already reviewed allow-list.

This is inventory/dispatch planning, not an additional release registry.
A verified private source must be explicitly approved and pinned before it
can enter the matrix. No fuzzy discovery, no automatic private publication.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import prepare_native_archive_first as first


def plan(root=ROOT, requested=None, *, index=None):
    root = Path(root).resolve()
    selected = sorted(first.PINS) if requested is None else list(requested)
    first.require(len(selected) == len(set(selected)), "duplicate first archive course")
    for course in selected:
        first.pin_for(course)
    index = first.ri.load_index(root / first.ri.INDEX) if index is None else index
    published = {row["course"] for row in index["artifacts"]}
    include, skipped = [], []
    for course in selected:
        if course in published:
            skipped.append({"course": course, "reason": "already registered; use upgrade path"})
            continue
        pin = first.pin_for(course)
        bundle = first.file(root, pin["bundle"]).read_bytes()
        first.unpack(bundle, course)  # verify the allow-list and full historical chain before any dispatch
        include.append({"course": course, "tag": first.ri.tag_name(course, "V1"),
                        "sha256": pin["sha256"], "operations": pin["operations"]})
    return {"matrix": {"include": include}, "scanned": len(selected), "planned": len(include), "skipped": skipped}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--courses", default="", help="comma-separated approved IDs; empty selects all approved pins")
    p.add_argument("--github-output", action="store_true")
    a = p.parse_args()
    selected = [x.strip() for x in a.courses.split(",")] if a.courses.strip() else None
    result = plan(a.root, selected)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if a.github_output:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8", newline="\n") as out:
            out.write("matrix="+json.dumps(result["matrix"], separators=(",",":"))+"\n")
            out.write(f"count={result['planned']}\n")
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8", newline="\n") as out:
            out.write(f"## Native first archive plan\n\nScanned {result['scanned']}, planned {result['planned']}, skipped {len(result['skipped'])}.\n")
            for row in result["matrix"]["include"]:
                out.write(f"- {row['course']}: {row['operations']} original operations, pin {row['sha256']}\n")
            for row in result["skipped"]:
                out.write(f"- {row['course']}: {row['reason']}\n")


if __name__ == "__main__":
    main()
