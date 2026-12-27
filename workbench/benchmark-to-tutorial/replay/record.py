"""Capture our Blender solution to the bare flange, then annotate a BAMS lesson."""
import argparse
import json
from pathlib import Path
import sys
import bpy

here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--out", type=Path, required=True, help="new evidence directory; never overwrite the formal course")
args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
args.out.mkdir(parents=True, exist_ok=False)
sys.path.insert(0, str(here.parents[1] / "op-recorder"))
import recorder
from trace_to_lesson import lesson_from_trace

bpy.ops.wm.read_factory_settings(use_empty=True)
recorder.CATEGORIES += ("transform",)
log = recorder.install()
try:
    bpy.ops.mesh.primitive_plane_add()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.transform.resize(value=(.078, 1, 1))
    bpy.ops.transform.resize(value=(1, .053, 1))
    bpy.ops.transform.translate(value=(.066, 0, 0))
    bpy.ops.transform.translate(value=(0, .043, 0))
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0, .012)})
    bpy.ops.object.mode_set(mode='OBJECT')
finally:
    recorder.uninstall()

mesh = bpy.context.object.data
assert all(step['ret']==['FINISHED'] for step in log)
payload = dict(steps=log, vertices_mm=[list(v.co*1000) for v in mesh.vertices],
               faces=[list(p.vertices) for p in mesh.polygons])
lesson = lesson_from_trace(payload, "从评测到教程 · 03 法兰毛坯")
chapter = lesson['chapters'][0]
chapter.update(title="从两端尺寸反求中心", result="底面在 Z=0，毛坯尺寸 156 × 106 × 12 mm")
titles = [
    '从默认边长 2 m 的平面开始',
    '在编辑模式改变网格，保留物体原点',
    '全选四个角点，避免只移动一条边',
    'X 跨度 144 − (−12) = 156 mm，缩放至 0.078 倍',
    'Y 跨度 96 − (−10) = 106 mm，缩放至 0.053 倍',
    '沿 X 移到两端中点 (144 − 12) / 2 = 66 mm',
    '沿 Y 移到两端中点 (96 − 10) / 2 = 43 mm',
    '从底面向上挤出 12 mm，保留 Z=0 基准',
    '返回物体模式，核对三轴尺寸再开孔',
]
for row, title in zip(chapter["steps"], titles, strict=True):
    row["title"] = title

canonical = json.loads((here.parents[2] / "courses/bench-flange/bench-flange.json").read_text(encoding="utf8"))
assert chapter["steps"] == canonical["chapters"][0]["steps"], "recorded operations diverged from the formal course"
(args.out / "trace.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
