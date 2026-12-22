"""Render the knowledge-center interactive basic-key lab assets.

Each demo is a tiny course JSON executed by Blender (engine/export.py). From the
lesson renderer (engine/cut.py) we capture only two 3D viewport stills: before
the key operation and after it. The lab page (lab.html + lab.js) turns those
stills into a keyboard-driven exercise, so no animated GIF/WebP is produced.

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
STILL_SIZE = (406, 405)
VIEWPORT_FRACTION = 0.567   # left 3D viewport of the 1440x810 lesson shell

DEMOS = {
    "extrude": {
        "label": "挤出",
        "meaning": "选中一个面，按 E 沿轴拉出新几何。",
        "tokens": [{"label": "E"}, {"label": "Z"}, {"label": "0.7", "chars": True}, {"label": "回车"}],
        "key": "E",
        "lessons": {
            "title": "挤出 E",
            "subtitle": "选中一个面，按 E 沿轴拉出新几何",
            "color": [0.86, 0.62, 0.42],
            "chapters": [{
                "title": "挤出一个面",
                "steps": [
                    {"cmd": "ADD", "title": "添加立方体"},
                    {"cmd": "TAB", "title": "进入编辑模式", "view": [32, 28]},
                    {"cmd": "FACE", "title": "选中顶面", "normal": "+Z"},
                    {"cmd": "E Z 0.7", "title": "按 E 沿 Z 向上挤出"},
                    {"cmd": "EXIT", "title": "退出编辑模式"},
                ],
            }],
        },
    },
    "loopcut": {
        "label": "环切",
        "meaning": "按 Ctrl+R 在物体中间加一圈边，用来增加可调整的结构线。",
        "tokens": [{"label": "Ctrl+R"}, {"label": "左键", "click": True}, {"label": "右键", "click": True}],
        "key": "Ctrl+R",
        "lessons": {
            "title": "环切 Ctrl+R",
            "subtitle": "在物体中间加一圈可调整的边",
            "color": [0.72, 0.68, 0.46],
            "chapters": [{
                "title": "加一圈边",
                "steps": [
                    {"cmd": "ADD", "title": "添加立方体"},
                    {"cmd": "TAB", "title": "进入编辑模式", "view": [32, 28]},
                    {"cmd": "PRE", "title": "切到边选择"},
                    {"cmd": "CUT", "title": "按 Ctrl+R 居中环切", "axis": "Z",
                     "near": [1, -1, 0], "expect": {"edges": 4}},
                    {"cmd": "EXIT", "title": "退出编辑模式"},
                ],
            }],
        },
    },
    "inset": {
        "label": "内插",
        "meaning": "选中顶面按 I，向内缩出一圈新面。",
        "tokens": [{"label": "I"}, {"label": "0.3", "chars": True}, {"label": "回车"}],
        "key": "I",
        "lessons": {
            "title": "内插 I",
            "subtitle": "把选中的顶面向内缩出一圈面",
            "color": [0.58, 0.72, 0.8],
            "chapters": [{
                "title": "内插顶面",
                "steps": [
                    {"cmd": "ADD", "title": "添加立方体"},
                    {"cmd": "TAB", "title": "进入编辑模式", "view": [32, 28]},
                    {"cmd": "FACE", "title": "选中顶面", "normal": "+Z"},
                    {"cmd": "I 0.3", "title": "按 I 向内缩出顶面"},
                    {"cmd": "EXIT", "title": "退出编辑模式"},
                ],
            }],
        },
    },
    "bevel": {
        "label": "倒角",
        "meaning": "按 Ctrl+B 把硬边切成小斜面，让边缘更自然。",
        "tokens": [{"label": "Ctrl+B"}, {"label": "滚轮 ×2 段", "click": True}, {"label": "0.12", "chars": True}, {"label": "回车"}],
        "key": "Ctrl+B",
        "lessons": {
            "title": "倒角 Ctrl+B",
            "subtitle": "把硬边切成一小条斜面",
            "color": [0.82, 0.55, 0.52],
            "chapters": [{
                "title": "倒角顶面边缘",
                "steps": [
                    {"cmd": "ADD", "title": "添加立方体"},
                    {"cmd": "TAB", "title": "进入编辑模式", "view": [32, 28]},
                    {"cmd": "FACE", "title": "选中顶面", "normal": "+Z"},
                    {"cmd": "BOUNDARY", "title": "选中顶面四边", "near": [0, -1, 1]},
                    {"cmd": "BEVEL 0.12 2", "title": "按 Ctrl+B 给边缘倒角"},
                    {"cmd": "EXIT", "title": "退出编辑模式"},
                ],
            }],
        },
    },
    "proportional": {
        "label": "比例编辑",
        "meaning": "按 O 开启比例编辑，再缩放时周围顶点会按距离平滑跟随。",
        "tokens": [{"label": "O"}, {"label": "S"}, {"label": "X"}, {"label": "1.2", "chars": True}, {"label": "回车"}],
        "key": "O",
        "lessons": {
            "title": "比例编辑 O",
            "subtitle": "移动或缩放时，按距离平滑影响周围顶点",
            "color": [0.68, 0.62, 0.84],
            "chapters": [{
                "title": "比例缩放腰线",
                "steps": [
                    {"cmd": "ADD", "title": "添加立方体"},
                    {"cmd": "TAB", "title": "进入编辑模式", "view": [32, 28]},
                    {"cmd": "PRE", "title": "切到边选择"},
                    {"cmd": "CUT", "title": "先加一圈中间边", "axis": "Z",
                     "near": [1, -1, 0], "expect": {"edges": 4}},
                    {"cmd": "SOFT S X 1.2 0.6", "title": "按 O 比例缩放腰线"},
                    {"cmd": "EXIT", "title": "退出编辑模式"},
                ],
            }],
        },
    },
}

def render_frames(course, prefix):
    """Child-process entry: capture before/after 3D stills for one lab demo."""
    from PIL import Image

    course = Path(course).resolve()
    prefix = Path(prefix).resolve()
    sys.argv[:] = [sys.argv[0], str(course)]
    sys.path.insert(0, str(ROOT / "engine"))
    from cut import S, at, lengths, shot  # noqa: E402

    # The key operation is second to last; the last step is only EXIT.
    index = len(S) - 2
    start, length = at[index], lengths[index]
    finish = start + length
    moments = (start + length * 0.03, finish - 0.04)

    prefix.parent.mkdir(parents=True, exist_ok=True)
    for suffix, moment in zip(("before", "after"), moments):
        im = shot(float(moment))
        w, h = im.size
        left = im.crop((0, 0, int(round(w * VIEWPORT_FRACTION)), h)).resize(STILL_SIZE)
        left.save(prefix.with_name(prefix.name + f"-{suffix}.webp"), quality=82, method=6)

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
        prefix = output_dir / demo_id
        env = dict(os.environ)
        subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--render", str(course), str(prefix)],
            check=True, cwd=str(ROOT), env=env,
        )
        sizes = [(prefix.with_name(prefix.name + f"-{suffix}.webp").stat().st_size // 1024)
                 for suffix in ("before", "after")]
        print(f"[basic-ops] {demo_id}: before/after WebP {sizes[0]}/{sizes[1]} KB", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default=os.environ.get("BLENDER", "blender"),
                        help="Blender executable (5.2.5 LTS used for checked-in demos)")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "media" / "basic-ops")
    parser.add_argument("--only", choices=sorted(DEMOS), action="append",
                        help="Render only the named demo(s); default: all")
    parser.add_argument("--render", nargs=2, metavar=("COURSE_JSON", "OUT_PREFIX"),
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
    payload = [{
        "id": demo_id,
        "key": spec["key"],
        "label": spec["label"],
        "meaning": spec["meaning"],
        "tokens": spec["tokens"],
        "before": f"{demo_id}-before.webp",
        "after": f"{demo_id}-after.webp",
    } for demo_id, spec in DEMOS.items()]
    data_js = "window.BASIC_OPS=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n"
    (args.out / "lab-data.js").write_text(data_js, encoding="utf-8")


if __name__ == "__main__":
    main()