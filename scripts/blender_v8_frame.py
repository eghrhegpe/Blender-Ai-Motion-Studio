#!/usr/bin/env python3
"""Blender 课程接缝：纯视口帧 + 固定 V8 overlay。

不重画任何版式：视口、选区、放大镜全部来自 engine/film.py（chrome=False），
顶栏/键帽/进度条全部来自固定提交的 lesson-visuals.mjs 的 overlay()。
只负责把两边按同一帧尺寸拼起来，并给出可核对的键位事实。

用法：
  python3 scripts/blender_v8_frame.py <课程.json> <步序号> <步内进度0~1> <输出.png>
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = os.environ.get("MOTION_STUDIO_NODE", "node")
SHARP = os.environ.get("MOTION_STUDIO_SHARP",
                       "/opt/vm/preinstall/npm-global/lib/node_modules/sharp")
MODULE = os.environ.get("MOTION_STUDIO_V8", "/tmp/v8/lesson-visuals.mjs")


def dimension(film, step):
    """这一步结束时的几何读数：直接用快照顶点算包络，不引用别的通道。"""
    import numpy as np
    rows = film.data(film.starts[step] + film.duration(film.S[step]["op"]) / 2)[2]
    pts = np.vstack([np.asarray(p)[:, :3].reshape(-1, 3) for p in rows if len(p)])
    size = pts.max(0) - pts.min(0)
    return "尺寸 " + " × ".join("%.4f" % v for v in size) + " m"


def hud(facts, out_png):
    payload = Path(out_png).with_suffix(".facts.json")
    payload.write_text(json.dumps(facts, ensure_ascii=False), encoding="utf-8")
    subprocess.run([NODE, str(ROOT / "scripts/blender_v8_hud.mjs"), str(payload), str(out_png)],
                   check=True, env={**os.environ, "MOTION_STUDIO_SHARP": SHARP, "MOTION_STUDIO_V8": MODULE},
                   cwd=ROOT)


def main():
    course, step, frac, out = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
    sys.argv = [sys.argv[0], "--", course]
    sys.path.insert(0, str(ROOT / "engine"))
    import film  # noqa: E402  —— 由 -- 传入的课程源驱动

    from PIL import Image, ImageFilter

    t = film.starts[step] + frac * film.duration(film.S[step]["op"]) / 2
    raw = film.frame(t, chrome=False)          # 接缝：模型/选区/细节已画完，旧栏未落笔
    raw.save(Path(out).with_suffix(".raw.png"))

    W, H = 1440, 810
    band = W - raw.width
    canvas = Image.new("RGB", (W, H))
    canvas.paste(raw.crop((0, 0, 2, H)).resize((band // 2, H)).filter(ImageFilter.GaussianBlur(10)), (0, 0))
    canvas.paste(raw, (band // 2, 0))
    canvas.paste(raw.crop((raw.width - 2, 0, raw.width, H)).resize((band - band // 2, H))
                 .filter(ImageFilter.GaussianBlur(10)), (band // 2 + raw.width, 0))

    meta = Path(course).parent / "output" / Path(course).stem / "lesson.meta.json"
    if meta.is_file():
        m = json.loads(meta.read_text(encoding="utf-8"))
        keys = m["steps"][step]["keys"].split(" → ")
        hints = m["steps"][step].get("hints") or []
        detail = hints[-2] if len(hints) > 1 else (hints[0] if hints else "")
        fps = m.get("fps", 30)
        last = m["steps"][-1]
        total = last["start"] + last["length"]
        ch = m["steps"][step].get("chapter", 1)
        chapter = m["chapters"][min(max(int(ch), 1), len(m["chapters"])) - 1]
        chapters, seen = [], set()
        for st in m["steps"]:
            if st["chapter"] in seen:
                continue
            seen.add(st["chapter"])
            chapters.append({"phase": st["chapter"], "start": st["start"],
                             "label": "%02d" % st["chapter"]})
    else:
        keys, detail, fps, total, chapter, chapters = [], "", 30, None, "", []
    total = total or int(sum(film.duration(s["op"]) / 2 for s in film.S) * fps) + 2 * fps

    facts = {"W": W, "H": H, "fps": fps, "totalFrames": total,
             "index": int(t * fps), "phase": film.S[step].get("chapter", 1),
             "title": film.L.get("title", ""), "credit": film.L.get("brand", "Blender") + " · 原生视口",
             "chapters": chapters,
             "theme": chapter, "opTitle": film.S[step].get("title", ""),
             "status": "等效按键", "keys": keys,
             # 有键帽时 overlay 把 detail 与 value 画在同一行，二者只留一个
             "detail": detail if keys else "", "value": "" if keys else dimension(film, step)}
    hud(facts, Path(out).with_suffix(".hud.png"))

    final = Image.alpha_composite(canvas.convert("RGBA"),
                                  Image.open(Path(out).with_suffix(".hud.png")).convert("RGBA"))
    final.convert("RGB").save(out)
    print("seam", out, final.size, "keys", keys)


if __name__ == "__main__":
    main()
