"""Validate share layouts for every step before expensive rendering.

The compiler path is intentionally isolated in a temporary copy: importing ``scene`` /
``timeline`` derives steps, key caps, cues and frame counts exactly as the real page step does,
without starting Blender or writing into the repository's course output directory.

CLI:
    python engine/layout_preflight.py courses/goblet/goblet.json --only all
    python engine/layout_preflight.py courses/goblet/goblet.json --only square --theme classroom

Library:
    preflight(meta, only="all", measure=..., pixel_size=...) -> summary dict
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import render_plan

ONLY_SURFACES = {
    "all": ("compact", "vertical", "square"),
    "gif": ("compact",),
    "vertical": ("vertical",),
    "square": ("square",),
}

_COMPILE_CODE = r"""
import json, sys
engine_dir, course_path = sys.argv[1], sys.argv[2]
sys.path.insert(0, engine_dir)
sys.argv = ["layout_preflight", course_path]
import scene, timeline
steps = []
for i, st in enumerate(scene.S):
    steps.append(dict(
        index=i, chapter=st["chapter"], title=st["title"], op=st["op"],
        keys=st["keys"], hints=st["hints"],
        start=int(timeline.starts12[i]), length=int(timeline.counts[i]),
        cues=[[int(c.frame), int(c.row), str(c.text)] for c in timeline.events[i]],
    ))
meta = dict(
    title=scene.L["title"], number=scene.L.get("number", "01"),
    subtitle=scene.L.get("subtitle", ""), closing=scene.L.get("closing", ""),
    summary=scene.L.get("summary", ""), color=scene.L["color"], fps=timeline.FPS,
    chapters=[r["title"] for r in scene.R], steps=steps,
)
print(json.dumps(meta, ensure_ascii=False))
"""


def compile_meta(source):
    """Compile a course JSON into page.py-shaped step metadata without Blender."""
    source = Path(source).resolve()
    if not source.is_file():
        raise ValueError(f"course file not found: {source}")
    with tempfile.TemporaryDirectory(prefix="layout-preflight-") as tmp:
        copied = Path(tmp) / source.name
        shutil.copy2(source, copied)
        proc = subprocess.run(
            [sys.executable, "-c", _COMPILE_CODE, str(Path(__file__).resolve().parent), str(copied)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        lines = [line.strip() for line in (proc.stderr or "").splitlines() if line.strip()]
        detail = lines[-1] if lines else f"exit code {proc.returncode}"
        raise ValueError(detail)
    return json.loads(proc.stdout)


def sample_locals(step):
    """Distinct layout states for a step: start, end and every cue boundary."""
    length = max(1, int(step.get("length", 1)))
    points = {0, length - 1}
    for cue in step.get("cues", ()):
        frame = int(cue[0])
        points.add(max(0, min(length - 1, frame)))
    return sorted(points)


def preflight(meta, only="all", theme_doc=None, measure=None, pixel_size=None):
    """Validate target share layouts for every step and return a compact summary.

    Raises render_plan.LayoutError with the first failing step / local frame / surface.
    """
    if only not in ONLY_SURFACES:
        raise ValueError(f"unknown share format {only!r}; choose one of {', '.join(ONLY_SURFACES)}")
    surfaces = ONLY_SURFACES[only]
    steps = meta.get("steps") or []
    if not steps:
        raise ValueError("course has no steps to preflight")
    pixel_size = pixel_size or (lambda size, bold=True: size)
    total = len(steps)
    samples = 0
    for step in steps:
        for local in sample_locals(step):
            samples += 1
            try:
                if "compact" in surfaces:
                    render_plan.compact_layout(
                        step, local, total, render_plan.SHARE_GIF_WIDTH,
                        geo=render_plan.compact_geometry(render_plan.SHARE_GIF_WIDTH),
                        measure=measure, pixel_size=pixel_size, meta=meta)
                if "vertical" in surfaces:
                    render_plan.vertical_layout(step, local, total, meta,
                                                measure=measure, pixel_size=pixel_size)
                if "square" in surfaces:
                    render_plan.square_layout(step, local, total, meta,
                                              measure=measure, pixel_size=pixel_size)
            except render_plan.LayoutError as exc:
                frame = int(step.get("start", 0)) + int(local)
                raise render_plan.LayoutError(
                    f"step {int(step.get('index', 0)) + 1:02d} '{step.get('title', '')}' "
                    f"local={local} (movie frame {frame}): {exc}") from exc
    return {
        "title": meta.get("title", ""),
        "steps": total,
        "state_samples": samples,
        "surfaces": list(surfaces),
    }


def _course_theme(source):
    try:
        return json.loads(Path(source).read_text(encoding="utf-8-sig")).get("theme")
    except (OSError, json.JSONDecodeError, AttributeError):
        return None


def main(argv=None):
    cli = argparse.ArgumentParser(description="Preflight share layouts before rendering a course.")
    cli.add_argument("course", help="path to courses/<id>/<id>.json")
    cli.add_argument("--only", choices=list(ONLY_SURFACES), default="all")
    cli.add_argument("--theme", help="theme preset or JSON path (default: env / course / studio)")
    args = cli.parse_args(argv)
    try:
        import theme
        import share
        doc = theme.active(spec=args.theme, course=_course_theme(args.course))
        meta = compile_meta(args.course)
        share.set_theme(doc)
        stats = preflight(meta, args.only, theme_doc=doc,
                          measure=share._measure, pixel_size=share._pixel_size)
    except render_plan.LayoutError as exc:
        print(f"LayoutError: {exc}", file=sys.stderr, flush=True)
        return 1
    except Exception as exc:  # theme/JSON/course compile errors stay one readable line
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 1
    print(f"layout preflight OK: {stats['title']} — {stats['steps']} steps, "
          f"{stats['state_samples']} state samples; surfaces: {', '.join(stats['surfaces'])}",
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
