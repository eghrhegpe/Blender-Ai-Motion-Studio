# -*- coding: utf-8 -*-
"""Generate the hidden experiment course courses/sock-loop/sock-loop.json.

All ring dimensions live in one table (metres, Z up, -Y toward the toe, right foot).
The shared leg/foot benchmark for all three experiments is in courses/sock-loop/baseline.json.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
baseline = json.loads((ROOT / "courses/sock-loop/baseline.json").read_text(encoding="utf-8"))

def r4(x): return f"{x:.4f}".rstrip("0").rstrip(".")

def step(cmd, title, narration="", **kw):
    s = {"cmd": cmd, "title": title}
    if narration: s["narration"] = narration
    s.update(kw)
    return s

FRONT = -1  # -Y is toward the toe

# (name, z or ring-center, cy, rx, ry)  -- vertical rings in the XY plane
verts = [
    ("cuff_top",  0.400, 0.022, 0.0425, 0.0455),
    ("cuff_band", 0.378, 0.022, 0.0450, 0.0480),
    ("calf_up",   0.340, 0.022, 0.0465, 0.0495),
    ("calf_max",  0.300, 0.022, 0.0480, 0.0515),
    ("calf_low",  0.230, 0.022, 0.0410, 0.0445),
    ("shin_low",  0.155, 0.022, 0.0330, 0.0365),
    ("ankle_up",  0.100, 0.022, 0.0285, 0.0330),
    ("ankle",     0.078, 0.022, 0.0280, 0.0325),
]

steps = []
# --- Chapter 1: 16-point ring at the cuff top -----------------------------------------
n0 = verts[0]
r0 = 0.044
steps.append(step("CIRC", "添加 16 点圆环起形", "在原点添加一圈 16 个顶点的圆环，俯视看是一条封闭的圆环线——它就是袜口的第一个截面环。", object="Sock_R", vertices=16))
steps.append(step("CRAD 0.044", "F9 设置半径 0.044 m", "在「调整上一步操作」里把半径定为 0.044 米，顶点数保持 16。", vertices=16))
steps.append(step("TOP", "切到顶视图"))
steps.append(step("TAB", "进入编辑模式"))
steps.append(step("S X "+r4(n0[3]/r0), "S X 压成椭圆：袜口半宽 0.0425", "沿 X 缩放整个圆环，定下袜口左右方向的半宽。"))
steps.append(step("S Y "+r4(n0[4]/r0), "S Y 压成椭圆：袜口半深 0.0455", "沿 Y 缩放到前后方向的半深，截面变成贴合小腿的椭圆。"))
steps.append(step("G X 0.085", "把圆环移到右腿中心线 x=0.085", "右腿中心线放在 x=0.085 米，另一条腿留给最后的镜像修改器。"))
steps.append(step("G Y 0.022", "G Y 0.022：对准脚踝中心", "脚踝中心在 y=0.022 米，袜口的圆心要和它对齐。"))
steps.append(step("G Z 0.400", "G Z 0.400：抬到袜口高度", "袜口顶部在 z=0.400 米，约在膝下。"))

# --- Chapters 2-3: extrude straight down the calf -------------------------------------
def grow(prev, cur, dz, chapter_steps):
    chapter_steps.append(step(f"E Z {r4(dz)}", f"沿 -Z 挤出到 {cur[0]} (z={r4(cur[2])})", "选中刚才那一圈，沿腿的方向挤出下一圈截面。"))
    chapter_steps.append(step("S X "+r4(cur[3]/prev[3]), f"S X {cur[0]}：半宽 {prev[3]} → {cur[3]}"))
    chapter_steps.append(step("S Y "+r4(cur[4]/prev[4]), f"S Y {cur[0]}：半深 {prev[4]} → {cur[4]}"))

ch2 = []
grow(verts[0], verts[1], verts[1][1]-verts[0][1], ch2)   # cuff band
grow(verts[1], verts[2], verts[2][1]-verts[1][1], ch2)
grow(verts[2], verts[3], verts[3][1]-verts[2][1], ch2)

ch3 = []
grow(verts[3], verts[4], verts[4][1]-verts[3][1], ch3)
grow(verts[4], verts[5], verts[5][1]-verts[4][1], ch3)
grow(verts[5], verts[6], verts[6][1]-verts[5][1], ch3)
grow(verts[6], verts[7], verts[7][1]-verts[6][1], ch3)

# --- Chapter 4: ankle bend around a 0.045 m arc ---------------------------------------
R = baseline["bend_radius"]  # 0.045
cy0, cz0 = verts[7][2], verts[7][1]
# arc centre C_y = cy0 - R, C_z = cz0 ; from theta=0 (top) to theta=-90 (forward)
dy1 = R*0.70710678 - R   # C_y + R cos45 - cy0  (negative)
dz1 = -R*0.70710678      # C_z + R sin(-45) - cz0
bend9 = (0.0285, 0.0340)  # rx, ry at the 45-degree ring
bend10 = (0.0300, 0.0310)
ch4 = []
ch4.append(step("E Z "+r4(dz1), "E Z 走到转折段的 45° 位置", "从脚踝圈继续向下挤出 0.0318 米，作为转折弧的中点截面。"))
ch4.append(step("S X "+r4(bend9[0]/verts[7][3]), f"S X 脚踝转折半宽 {verts[7][3]} → {bend9[0]}"))
ch4.append(step("S Y "+r4(bend9[1]/verts[7][4]), f"S Y 脚踝转折半深 {verts[7][4]} → {bend9[1]}"))
ch4.append(step("G Y "+r4(dy1), "G Y 前移到转折弧中点", "沿 Y 前移 0.0132 米，让圆心落在脚踝前下方 0.045 米处。"))
ch4.append(step("R X -45", "R X -45：让截面朝向脚背", "绕 X 轴在原地把这一圈转 45°，截面的法线由朝下转向脚尖方向。"))
ch4.append(step("E Y -0.0318", "E Y -0.0318：转到脚跟下方", "继续沿脚尖方向挤出，来到转折弧的末端。"))
ch4.append(step("G Z -0.0132", "G Z -0.0132：压到脚掌中心高度", "再向下 0.0132 米，截面中心落到脚掌中心线 z≈0.033 米。"))
ch4.append(step("R X -45", "R X -45：截面转成竖直朝前", "再转 45°，这一圈现在正对脚尖——脚掌的每一个截面都是这个朝向（局部半深轴变成了世界 Z）。"))
ch4.append(step("S X "+r4(bend10[0]/bend9[0]), f"S X 脚跟截面半宽 {bend9[0]} → {bend10[0]}"))
ch4.append(step("S Z "+r4(bend10[1]/bend9[1]), f"S Z 脚跟截面半高 {bend9[1]} → {bend10[1]}", "截面已经转成竖直，按世界 Z 改半高。"))

# --- Chapter 5: foot rings toward the toe ---------------------------------------------
foot = [
    # y, cy, rz, rx, cz
    ("instep", -0.063, 0.033, 0.0290, 0.0410, 0.033),
    ("ball",   -0.106, 0.033, 0.0250, 0.0435, 0.029),
    ("toe_base", -0.142, 0.033, 0.0190, 0.0360, 0.024),
    ("toe_tip", -0.160, 0.033, 0.0125, 0.0235, 0.0205),
]
ch5 = []
prev = dict(y=-0.023, rz=bend10[1], rx=bend10[0], cz=0.033)
for name, y, cy_anchor, rz, rx, cz in foot:
    dy = y - prev["y"]
    ch5.append(step(f"E Y {r4(dy)}", f"E Y {r4(dy)}：挤出 {name} 截面 (y={y})", "沿 -Y 向脚尖挤出下一圈截面。"))
    ch5.append(step("S X "+r4(rx/prev["rx"]), f"S X {name}：半宽 {prev['rx']} → {rx}"))
    ch5.append(step("S Z "+r4(rz/prev["rz"]), f"S Z {name}：半高 {prev['rz']} → {rz}"))
    dz = cz - prev["cz"]
    if abs(dz) > 1e-9:
        ch5.append(step(f"G Z {r4(dz)}", f"G Z {r4(dz)}：截面中心压到 z={cz}", "把这一圈的中心上下挪到脚掌中心线。"))
    prev = dict(y=y, rz=rz, rx=rx, cz=cz)

# --- Chapter 6: cap, thickness, mirror ------------------------------------------------
ch6 = [
    step("LOOP", "Alt+左键：选中最前端的脚趾边环", "按住 Alt 点脚趾最前端的一条边，选满整圈 16 条边——这是待封闭的开口。", boundary=True, near=[0.0, -1.0, -0.915], expect={"edges": 16}, view=[18, -14]),
    step("FILL", "F 填面封住脚趾", "按 F 用一个 16 边形把脚趾开口封住（原生 Blender 的 Grid Fill 不在本引擎动词表里，这是它的 n-gon 替代）。"),
    step("EXIT", "退出编辑模式"),
    step("MIRROR 0.001", "以角色中心为镜像基准生成另一只脚", "物体原点仍在世界原点 x=0，镜像修改器沿 X 轴翻出左脚，合并 0.001 米（两脚都不在中线上，不会焊在一起）。"),
    step("SUB 1", "添加一级细分曲面", "细分把 16 边环变成圆润的袜筒和脚背曲面。"),
    step("SMOOTH", "右键 → 平滑着色"),
    step("SOLID 0.002 0", "实体化 0.002 m（偏移 0）", "居中等厚加厚出棉袜的薄壳，开口自动封边。"),
]

# --- Chapter 7: materials -------------------------------------------------------------
ch7 = [
    step("MATNEW 1", "新建棉质袜身材质", "在材质属性里点「新建」，命名为 M_Sock_Cotton。"),
    step("MATCOLOR 1", "设基础色 #F2EEE5", "暖白棉色。"),
    step("MATPROP 1", "设粗糙度 0.85、金属度 0", "棉质粗糙度高、不反光。"),
    step("TAB", "进入编辑模式准备指定材质"),
    step("ALL", "全选袜身面"),
    step("MAT 1", "把棉质材质指定给整只袜子"),
    step("FLOOP", "Alt+左键：选中袜口那一排 16 个面", "按住 Alt 单击袜口的一小格面，整圈面环一起选中。", near=[0.0, 0.16, 0.945], expect={"faces": 16}),
    step("MATNEW 2", "新建深蓝袜口材质 M_Sock_Cuff"),
    step("MATCOLOR 2", "设基础色 #2E3A58", "学院风深蓝，和裙课同一色系。"),
    step("MATPROP 2", "设粗糙度 0.90、金属度 0", "袜口罗纹织物更粗糙。"),
    step("MAT 2", "把深蓝材质指定给袜口那圈面"),
    step("EXIT", "退出编辑模式查看双色袜口"),
]

# chapters ---------------------------------------------------------------
chapters = [
    {"title": "袜口起形・16 点截面环", "prep": "Shift+A → 网格 → 圆环，F9 把顶点数设为 16、半径 0.044 m；缩放为椭圆并对齐右腿中心线 x=0.085、y=0.022、z=0.400", "result": "袜口椭圆 0.085×0.091 m，位于 z=0.400 m 的右腿中心线上", "steps": steps},
    {"title": "袜口弹性边到小腿肚", "prep": "E Z 逐圈向下挤出：袜口弹性边、小腿上段、小腿最宽处；每圈用 S X / S Y 只改对应方向的半宽半深", "result": "小腿最宽处 0.096×0.103 m（z=0.300 m）", "steps": ch2},
    {"title": "小腿下段到脚踝收窄", "prep": "继续 E Z 向下挤出：小腿下段、细处、脚踝上方、脚踝；截面逐圈收窄", "result": "脚踝截面 0.056×0.065 m（z=0.078 m）", "steps": ch3},
    {"title": "脚踝转折・倾斜边环", "prep": "E Z 与 G Y 走到转折弧中点，R X -45 让截面转向脚背；再 E Y、G Z、R X -45 把截面转成竖直朝向脚尖", "result": "截面法线从 +Z 连续转到 -Y，转折半径 0.045 m", "steps": ch4},
    {"title": "脚背到脚趾", "prep": "沿 -Y 挤出脚背、前脚掌、趾根、趾尖四个截面，每圈 S X / S Y / G Z 塑形，最后停在脚尖开口", "result": "脚长 0.160+0.055≈0.215 m，前脚掌半宽 0.0435 m，趾尖半宽 0.0235 m", "steps": ch5},
    {"title": "封口・厚度・左右脚", "prep": "Alt+左键选脚趾整圈边 → F 封口 → Tab 退出 → MIRROR 0.001 镜像 → Ctrl+1 细分 → 平滑着色 → SOLID 0.002 0", "result": "一只闭合袜筒 + 另一只镜像脚；细分 → 实体化 0.002 m", "expect": {"Sock_R": {"modifiers": ["MIRROR", "SUBSURF", "SOLIDIFY"], "topology": {"components": 2, "nonmanifold_edges": 0, "degenerate_faces": 0, "self_intersections": 0, "orientation_conflicts": 0}}}, "steps": ch6},
    {"title": "材质・棉质袜身与深蓝袜口", "prep": "新建 M_Sock_Cotton（#F2EEE5，粗糙度 0.85）指定给整只袜子；Alt+单击袜口面环选 16 个面，新建 M_Sock_Cuff（#2E3A58，粗糙度 0.90）指定给这一圈", "result": "袜身棉质粗糙度 0.85 / 袜口罗纹粗糙度 0.90，两个材质槽", "steps": ch7},
]

lesson = {
    "title": "过膝袜 · 连续边环挤出",
    "subtitle": "对照实验 A：从袜口 16 点环一路挤到脚趾，脚踝靠两个 45° 倾斜环转折",
    "closing": "实验版 · 只验证连续边环与转折拓扑，未发布为正式课",
    "summary": "16 点截面的袜筒：袜口 → 小腿 → 脚踝 45° 转折 → 脚背 → 脚趾 n-gon 封口；镜像成双、一级细分、0.002 m 实体化",
    "color": [0.92, 0.90, 0.86],
    "material": "fabric",
    "view": [24, 16],
    "hero": [70, 14, 40],
    "materials": [
        {"name": "未指定", "color": [0.92, 0.90, 0.86]},
        {"name": "M_Sock_Cotton", "color": [0.949, 0.933, 0.898], "roughness": 0.85, "metallic": 0},
        {"name": "M_Sock_Cuff", "color": [0.180, 0.227, 0.345], "roughness": 0.90, "metallic": 0},
    ],
    "chapters": chapters,
}

out = ROOT / "courses/sock-loop/sock-loop.json"
out.write_text(json.dumps(lesson, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("wrote", out, "steps:", sum(len(c["steps"]) for c in chapters))
