"""Read-only survey of share layouts across real courses (no Blender, no video encoding).

For every step state (start/end/cue frames) run compact/vertical/square layout functions and
report hard LayoutErrors, vertical key-row count, bottom clearances and minimum fonts.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import layout_preflight  # noqa: E402
import render_plan  # noqa: E402
import share  # noqa: E402
import theme  # noqa: E402

DEFAULT_COURSES = ["goblet", "tshirt-d", "skirt", "bow", "lamp", "chair", "desk", "cup",
                   "nightstand", "shelf", "tshirt-b", "tshirt-b2", "tshirt-c", "goblet_cavity"]


def survey_course(course_id):
    source = ROOT / "courses" / course_id / f"{course_id}.json"
    if not source.exists():
        return None
    meta = layout_preflight.compile_meta(source)
    steps = meta["steps"]
    total = len(steps)
    geo = share.compact_geometry(share.GIF_WIDTH)
    issues = {"square": [], "vertical": [], "compact": []}
    stats = {"max_rows": 0, "key_bottom": 0.0, "hint_bottom": 0.0, "min_fonts": {}}
    for step in steps:
        for local in layout_preflight.sample_locals(step):
            checks = (
                ("square", lambda: render_plan.square_layout(
                    step, local, total, meta, measure=share._measure, pixel_size=share._pixel_size)),
                ("vertical", lambda: render_plan.vertical_layout(
                    step, local, total, meta, measure=share._measure, pixel_size=share._pixel_size)),
                ("compact", lambda: render_plan.compact_layout(
                    step, local, total, share.GIF_WIDTH, geo=geo, measure=share._measure,
                    pixel_size=share._pixel_size, meta=meta)),
            )
            for surface, call in checks:
                try:
                    result = call()
                except render_plan.LayoutError as exc:
                    issues[surface].append({"step": step["index"] + 1, "title": step["title"],
                                            "local": local, "error": str(exc)})
                    continue
                if surface == "square":
                    stats["min_fonts"]["sq_title"] = min(stats["min_fonts"].get("sq_title", 999), result.title.font_size)
                    stats["min_fonts"]["sq_key"] = min(stats["min_fonts"].get("sq_key", 999),
                                                       min((k.font_size for k in result.keys), default=999))
                    stats["min_fonts"]["sq_hint"] = min(stats["min_fonts"].get("sq_hint", 999),
                                                        result.hint.font_size if result.hint else 999)
                elif surface == "vertical":
                    rows = len({k.y for k in result.keys})
                    stats["max_rows"] = max(stats["max_rows"], rows)
                    kb = max((k.y + k.height for k in result.keys), default=0.0)
                    hb = result.hint.y + result.hint.font_size * 0.58 if result.hint else 0.0
                    stats["key_bottom"] = max(stats["key_bottom"], kb)
                    stats["hint_bottom"] = max(stats["hint_bottom"], hb)
                    stats["min_fonts"]["v_hint"] = min(stats["min_fonts"].get("v_hint", 999),
                                                       result.hint.font_size if result.hint else 999)
                else:
                    right = max((k.x + k.width for k in result.keys), default=0.0)
                    if right > share.GIF_WIDTH - geo["pad"] + 0.5:
                        issues["compact"].append({"step": step["index"] + 1, "title": step["title"],
                                                  "local": local, "right": right})
    return {
        "title": meta.get("title"), "steps": total,
        "state_samples": sum(len(layout_preflight.sample_locals(s)) for s in steps),
        "issues": {k: len(v) for k, v in issues.items()}, "issue_details": issues,
        "vertical": {k: round(v, 1) if isinstance(v, float) else v for k, v in stats.items()},
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("courses", nargs="*", default=DEFAULT_COURSES)
    cli.add_argument("--json", help="write survey report")
    args = cli.parse_args(argv)
    share.set_theme(theme.load("studio"))
    report = {}
    total_issues = 0
    for cid in args.courses:
        result = survey_course(cid)
        if result is None:
            print(f"{cid}: missing")
            continue
        report[cid] = result
        total_issues += sum(result["issues"].values())
        v = result["vertical"]
        print(f"{cid}: steps={result['steps']} samples={result['state_samples']} issues={result['issues']} "
              f"max_rows={v['max_rows']} key_bottom={v['key_bottom']} hint_bottom={v['hint_bottom']} "
              f"min_fonts={v['min_fonts']}")
        for surface, details in result["issue_details"].items():
            for item in details[:3]:
                print("  ", surface, item)
    print(f"surveyed {len(report)} courses; hard layout issues: {total_issues}")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf8")
    return 0 if total_issues == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
