"""Render the knowledge-center basic-operation demos with the real lesson pipeline.

Each demo is a tiny course JSON executed by Blender (engine/export.py), then
sampled with the same lesson renderer used for lesson videos (engine/cut.py).
The output is an animated WebP, not a Blender UI screen recording.

Usage (from repo root, on a headless Linux box):
    xvfb-run -a python3 docs/media/render_basic_ops.py \
        --blender /path/to/blender --out docs/media/basic-ops
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRAME_SIZE = (720, 405)
FRAME_MS = 120

# Sample within each step: the menu/key phase, the action, and the result.
STEP_SAMPLES = (0.2, 0.55, 0.88)

DEMOS = {
    "extrude": {
        "key": "E",
        "lessons": {
            "title": "挤出 E",
            "subtitle": "选中一个面，沿方向拉出新几何",
            "color": [0.86, 0.62, 0.42],
            "chapters": [{
                "title": "挤出一个面",
                "steps": [
                    {"cmd": "ADD", "title": "添加立方体"},
                    {"cmd": "S Z 0.25", "title": "压成底座"},
                    {"cmd": "APPLY", "title": "应用缩放"},
                    {"cmd": "TAB", "title": "进入编辑模式", "view": [32, 28]},
                    {"cmd": "FACE", "title": "选中顶面", "normal": "+Z"},
                    {"cmd": "E Z 0.9", "title": "沿 Z 向上挤出"},
                    {"cmd": "EXIT", "title": "退出编辑模式"},
                ],
            }],
        },
    },
    "loopcut": {
        "key": "Ctrl+R",
        "lessons": {
            "title": "环切 Ctrl+R",
            "subtitle": "沿一圈加边，为模型增加可调整的结构线",
            "color": [0.72, 0.68, 0.46],
            "chapters": [{
                "title": "环切后调整新环",
                "steps": [
                    {"cmd": "ADD", "title": "添加立方体"},
                    {"cmd": "S Z 0.35", "title": "压扁立方体"},
                    {"cmd": "APPLY", "title": "应用缩放"},
                    {"cmd": "TAB", "title": "进入编辑模式", "view": [32, 28]},
                    {"cmd": "PRE", "title": "切到边选择"},
                    {"cmd": "CUT", "title": "沿厚度居中环切", "axis": "Z",
                     "near": [1, -1, 0], "expect": {"edges": 4}},
                    {"cmd": "S 0.72", "title": "用新环收紧腰线"},
                    {"cmd": "EXIT", "title": "退出编辑模式"},
                ],
            }],
        },
    },
    "inset": {
        "key": "I",
        "lessons": {
            "title": "内插 I",
            "subtitle": "把选中的面向内缩进，留出一圈新面",
            "color": [0.58, 0.72, 0.8],
            "chapters": [{
                "title": "内插顶面",
                "steps": [
                    {"cmd": "ADD", "title": "添加立方体"},
                    {"cmd": "S Z 0.28", "title": "压成方块"},
                    {"cmd": "APPLY", "title": "应用缩放"},
                    {"cmd": "TAB", "title": "进入编辑模式", "view": [32, 28]},
                    {"cmd": "FACE", "title": "选中顶面", "normal": "+Z"},
                    {"cmd": "I 0.35", "title": "内插顶面 0.35 米"},
                    {"cmd": "EXIT", "title": "退出编辑模式"},
                ],
            }],
        },
    },
    "bevel": {
        "key": "Ctrl+B",
        "lessons": {
            "title": "倒角 Ctrl+B",
            "subtitle": "把硬边切成小斜面，让边缘更自然",
            "color": [0.82, 0.55, 0.52],
            "chapters": [{
                "title": "倒角顶面边缘",
                "steps": [
                    {"cmd": "ADD", "title": "添加立方体"},
                    {"cmd": "S Z 0.35", "title": "压成方块"},
                    {"cmd": "APPLY", "title": "应用缩放"},
                    {"cmd": "TAB", "title": "进入编辑模式", "view": [32, 28]},
                    {"cmd": "FACE", "title": "选中顶面", "normal": "+Z"},
                    {"cmd": "BOUNDARY", "title": "选中顶面四边", "near": [0, -1, 1]},
                    {"cmd": "BEVEL 0.18 3", "title": "倒角顶面边缘"},
                    {"cmd": "EXIT", "title": "退出编辑模式"},
                ],
            }],
        },
    },
    "proportional": {
        "key": "O",
        "lessons": {
            "title": "比例编辑 O",
            "subtitle": "移动或缩放一圈时，按距离平滑影响周围顶点",
            "color": [0.68, 0.62, 0.84],
            "chapters": [{
                "title": "撑开模型腰部",
                "steps": [
                    {"cmd": "ADD", "title": "添加立方体"},
                    {"cmd": "S Z 0.35", "title": "压扁立方体"},
                    {"cmd": "APPLY", "title": "应用缩放"},
                    {"cmd": "TAB", "title": "进入编辑模式", "view": [32, 28]},
                    {"cmd": "PRE", "title": "切到边选择"},
                    {"cmd": "CUT", "title": "沿厚度居中环切", "axis": "Z",
                     "near": [1, -1, 0], "expect": {"edges": 4}},
                    {"cmd": "SOFT S X 1.5 0.8", "title": "比例编辑撑开腰部"},
                    {"cmd": "EXIT", "title": "退出编辑模式"},
                ],
            }],
        },
    },
}


def render_frames(course, output):
    """Child-process entry: sample the exported lesson and write animated WebP."""
    from PIL import Image

    course = Path(course).resolve()
    output = Path(output).resolve()
    sys.argv[:] = [sys.argv[0], str(course)]
    sys.path.insert(0, str(ROOT / "engine"))
    from cut import S, at, last, lengths, shot  # noqa: E402

    times = []
    for index in range(len(S)):
        start, length = at[index], lengths[index]
        times.extend(start + length * fraction for fraction in STEP_SAMPLES)
    # Hold the finished model instead of cutting to the outro title card.
    finish = at[-1] + lengths[-1]
    times.extend((finish - 0.25, finish - 0.05))
    frames = []
    with tempfile.TemporaryDirectory(prefix="basic-ops-frames-") as folder:
        for index, moment in enumerate(times):
            path = Path(folder) / f"{index:03d}.png"
            shot(float(moment)).resize(FRAME_SIZE).save(path)
            frames.append(Image.open(path).convert("RGB"))
        output.parent.mkdir(parents=True, exist_ok=True)
        frames[0].save(output, save_all=True, append_images=frames[1:],
                       duration=FRAME_MS, loop=0, quality=50, method=6)
    for image in frames:
        image.close()


def build_one(demo_id, spec, blender, output_dir):
    with tempfile.TemporaryDirectory(prefix=f"basic-ops-{demo_id}-") as folder:
        work = Path(folder)
        course = work / f"{demo_id}.json"
        course.write_text(json.dumps(spec["lessons"], ensure_ascii=False, indent=2), encoding="utf-8")
        subprocess.run(
            [blender, "-b", "--factory-startup", "--python-exit-code", "1",
             "--python", str(ROOT / "engine" / "export.py"), "--", str(course)],
            check=True, cwd=str(ROOT),
        )
        output = output_dir / f"{demo_id}.webp"
        env = dict(os.environ)
        subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--render", str(course), str(output)],
            check=True, cwd=str(ROOT), env=env,
        )
        print(f"[basic-ops] {demo_id}: {output} ({output.stat().st_size // 1024} KB)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default=os.environ.get("BLENDER", "blender"),
                        help="Blender executable (5.2.5 LTS used for checked-in demos)")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "media" / "basic-ops")
    parser.add_argument("--only", choices=sorted(DEMOS), action="append",
                        help="Render only the named demo(s); default: all")
    parser.add_argument("--render", nargs=2, metavar=("COURSE_JSON", "OUT_WEBP"),
                        help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.render:
        render_frames(*args.render)
        return
    if shutil.which(args.blender) is None and not Path(args.blender).is_file():
        parser.error(f"Blender not found: {args.blender}")
    ids = args.only or list(DEMOS)
    for demo_id in ids:
        build_one(demo_id, DEMOS[demo_id], args.blender, args.out)


if __name__ == "__main__":
    main()