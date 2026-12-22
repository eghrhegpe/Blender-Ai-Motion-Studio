"""Static cross-course reuse audit (stdlib only).

Scans every course JSON and reports contract coverage, manual selection burden,
duplicated drawer modules, and candidate operations for generic primitives.
Optional Blender measurements are produced separately with tools/audit_blend.py.
"""
import argparse
from collections import Counter
import difflib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANUAL = {"VERT", "PG", "SOFT"}
CANDIDATE = {"PIVOT", "BEND", "MODAPPLY", "DEL"}


def audit(root):
    courses = []
    for path in sorted((root / "courses").glob("*/*.json")):
        if path.parent.name != path.stem:  # sidecars such as selection.json are not lesson sources
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        chapters = data.get("chapters", [])
        steps = [s for c in chapters for s in c["steps"]]
        chapters_without_expect = [c["title"] for c in chapters if not c.get("expect")]
        chapters_without_topology = [
            c["title"] for c in chapters
            if any(isinstance(v, dict) and "topology" not in v for v in (c.get("expect") or {}).values())
            or not c.get("expect")]
        ops = Counter(s["cmd"].split()[0] for s in steps)
        manual_steps = [
            dict(chapter=i + 1, cmd=s["cmd"], title=s.get("title", ""))
            for i, c in enumerate(chapters) for s in c["steps"]
            if s["cmd"].split()[0] in MANUAL]
        courses.append(dict(
            id=path.stem, path=path.relative_to(root).as_posix(), title=data.get("title"),
            steps=len(steps), chapters=len(chapters),
            expect_chapters=len(chapters) - len(chapters_without_expect),
            topology_chapters=len(chapters) - len(chapters_without_topology),
            chapters_without_expect=chapters_without_expect,
            chapters_without_topology=chapters_without_topology,
            manual_steps=len(manual_steps), manual_detail=manual_steps,
            counts={k: ops[k] for k in sorted(ops) if k in (
                "APPLY", "CUT", "LOOP", "D", "E", "S", "G", "R", "MIRROR", "SOLIDIFY", "SOLID", "SUB", "BEVEL")},
            candidate_ops={k: ops[k] for k in sorted(CANDIDATE) if ops[k]},
        ))
    dup = {}
    by_id = {c["id"]: c for c in courses}
    for left, right in (("desk", "nightstand"),):
        if left not in by_id or right not in by_id:
            continue
        a = json.loads((root / "courses" / left / f"{left}.json").read_text(encoding="utf-8"))
        b = json.loads((root / "courses" / right / f"{right}.json").read_text(encoding="utf-8"))
        rows = []
        for i, (ca, cb) in enumerate(zip(a["chapters"], b["chapters"])):
            sa, sb = [s["cmd"] for s in ca["steps"]], [s["cmd"] for s in cb["steps"]]
            sm = difflib.SequenceMatcher(None, sa, sb)
            rows.append(dict(chapter=i + 1, left=ca["title"], right=cb["title"],
                             left_steps=len(sa), right_steps=len(sb),
                             same_command_ratio=round(sm.ratio(), 3),
                             exact_matching_steps=sum(x.size for x in sm.get_matching_blocks())))
        dup[f"{left}/{right}"] = rows
    return dict(courses=courses, duplication=dup)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--json", type=Path, help="write full JSON report")
    args = cli.parse_args()
    report = audit(ROOT)
    print(f"{'course':10} {'steps':>5} {'ch':>3} {'expect':>6} {'topo':>4} {'manual':>6} {'new_ops'}")
    for c in report["courses"]:
        print(f"{c['id']:10} {c['steps']:5} {c['chapters']:3} {c['expect_chapters']:6} "
              f"{c['topology_chapters']:4} {c['manual_steps']:6} {c['candidate_ops']}")
    for pair, rows in report["duplication"].items():
        print(pair, "same-command ratios:", [r["same_command_ratio"] for r in rows])
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
