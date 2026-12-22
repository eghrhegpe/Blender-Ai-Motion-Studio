# -*- coding: utf-8 -*-
"""Generate the hidden experiment course courses/boot-sole/boot-sole.json (Route B: boot).

Shares courses/sock-loop/baseline.json (same right-leg / foot coordinate frame).
Design: sole outline (16-pt circle shaped in top view) -> wedge sole -> duplicate the
top rim ring into an independent Boot_Upper object -> grow the shaft -> local vertex
moves turn the foot shape into the ankle collar -> separate heel block + metal buckle.
"""
import json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
baseline = json.loads((ROOT / "courses/sock-loop/baseline.json").read_text(encoding="utf-8"))

def step(cmd, title, narration="", **kw):
    s = {"cmd": cmd, "title": title}
    if narration: s["narration"] = narration
    s.update(kw)
    return s

CX, CY0 = 0.085, -0.050
RX, RY = 0.046, 0.110
N = 16
ANK_Y = baseline["ankle_center_y"]

def outline():
    return [[CX + RX*math.cos(2*math.pi*k/N), CY0 + RY*math.sin(2*math.pi*k/N)] for k in range(N)]

def _clamp(v): return max(-1.0, min(1.0, v))
def nrm(p, box):
    (lx, ly, lz), (hx, hy, hz) = box
    return [_clamp(round((p[0]-(lx+hx)/2)/((hx-lx)/2), 3)),
            _clamp(round((p[1]-(ly+hy)/2)/((hy-ly)/2), 3)),
            _clamp(round((p[2]-(lz+hz)/2)/((hz-lz)/2) if hz > lz else 0.0, 3))]

PTS = outline()
BOX0 = ((CX-RX, CY0-RY, 0.0), (CX+RX, CY0+RY, 0.0))

# ---------------------------------------------------------------- chapter 1: sole outline
ch1 = [
    step("CIRC", "俯视图添加 16 点圆环作鞋底轮廓", "鞋底从俯视轮廓开始：Shift+A → 网格 → 圆环，16 个顶点。", object="Boot_Sole", vertices=16),
    step("CRAD 0.05", "F9 设置半径 0.05 m", "先把圆环半径设为 0.05 米。", vertices=16),
    step("TOP", "切到顶视图", "顶视图下 16 个顶点正好是一圈鞋底轮廓的控制点。"),
    step("TAB", "进入编辑模式"),
    step("S X 0.92", "S X 0.92：左右半宽 0.046", "先沿 X 压到半宽 0.046 米。"),
    step("S Y 2.2", "S Y 2.2：前后半长 0.110", "再沿 Y 拉长到半长 0.110 米，得到 0.092 × 0.220 m 的脚型椭圆。"),
    step("G X 0.085", "G X 0.085：对准右腿中心线", "轮廓中心放到右腿中心线 x=0.085 米。"),
    step("G Y -0.05", "G Y -0.05：前端到脚尖 y=-0.160", "中心放在 y=-0.05，后跟 y=+0.060、脚尖 y=-0.160。"),
]

# heel lift: back 5 vertices up 0.020 -> wedge sole (heel raised)
rear_idx = [2, 3, 4, 5, 6]
ch1.append(step("VERT", "框选后跟 5 个顶点（45°~135°）", "依次 Shift+左键选中后半圈的 5 个顶点。",
                near=[nrm(PTS[k], BOX0) for k in rear_idx], expect={"verts": 5}))
ch1.append(step("G Z 0.02", "G Z 0.02：抬起后跟，形成楔形鞋底", "后跟 5 点抬起 0.020 米，鞋底从前掌着地过渡到后跟抬高，为独立鞋跟留出空间。"))

# paired width edits to turn the ellipse into a last (鞋楦) outline
pairs = [
    ([3, 5], 0.027/0.0176, "后跟两角加宽到半宽 0.027"),
    ([2, 6], 0.030/0.0325, "后跟侧收 0.030"),
    ([1, 7], 0.0315/0.0425, "足弓/腰窝最窄 0.0315"),
    ([0, 8], 0.040/0.046, "中足半宽 0.040"),
    ([15, 9], 0.0445/0.0425, "前掌后段 0.0445"),
    ([14, 10], 0.040/0.0325, "前掌外扩 0.040"),
    ([13, 11], 0.022/0.0176, "趾根收窄 0.022"),
]
for idxs, fac, text in pairs:
    ch1.append(step("VERT", f"选中{text}的一对左右顶点",
                    near=[nrm(PTS[k], BOX0) for k in idxs], expect={"verts": 2}))
    ch1.append(step(f"S X {fac:.3f}".rstrip("0").rstrip("."),
                    f"S X {fac:.3f}：{text}，以这一对左右顶点自身中点为轴"[:60]))

ch2 = [
    step("LOOP", "Alt+左键选中整圈鞋底轮廓（16 条边界边）", "16 个顶点连成一条闭合边界环，LOOP 一次选全。", boundary=True, near=[0.0, 0.0, 0.0], expect={"edges": 16}),
    step("E Z 0.012", "E Z 0.012：沿轮廓拉起一圈鞋底侧壁", "把边界环整体向上挤出 0.012 米，生成 16 个四边面侧壁；新生成的上沿自动选中。"),
    step("FILL", "F 封住上沿（16 边形顶面）", "上沿是封闭边界环，按 F 用一个 16 边形封住，它是外底的顶面。"),
    step("LOOP", "选中最底部边界环（前掌着地的那一圈）", "回到下沿：它现在是只邻接一个面的边界环。", boundary=True, near=[-0.697, -0.815, -1.0], expect={"edges": 16}),
    step("FILL", "F 封住底面（16 边形底面）", "底面虽然是前低后高的楔形，仍是一个 16 边形面。"),
    step("FLOOP", "切换到面选择：选中鞋底顶面", "此时鞋底已闭合，选顶面继续做台阶。", near=[0.0, 0.0, 0.4], expect={"faces": 1}),
    step("I 0.005", "I 0.005：内插收缩出鞋底台阶", "把顶面往内缩 0.005 米，形成外底到沿条的一圈台阶。"),
    step("E Z 0.008", "E Z 0.008：挤出鞋底上层", "再向上挤出 0.008 米，鞋底总厚度 0.020 米（后跟处 0.040 米）。"),
]

# ---------------------------------------------------------------- chapter 3: upper from the sole rim ring
# ring3 (top step rim of the sole) measured from the wire snapshot of chapter 2
RING3 = [
    (0.0625, 0.0478, 0.0397), (0.0850, 0.0548, 0.0396), (0.0600, 0.0274, 0.0400),
    (0.0585, -0.0085, 0.0200), (0.0499, -0.0508, 0.0199), (0.0455, -0.0920, 0.0200),
    (0.0498, -0.1258, 0.0202), (0.0661, -0.1475, 0.0203), (0.0850, -0.1547, 0.0204),
    (0.1039, -0.1475, 0.0203), (0.1202, -0.1258, 0.0202), (0.1245, -0.0920, 0.0200),
    (0.1201, -0.0508, 0.0199), (0.1115, -0.0085, 0.0200), (0.1100, 0.0274, 0.0400),
    (0.1075, 0.0478, 0.0397),
]
AMEAN = sum(q[1] for q in RING3)/16
# ring B = ring3 + 0.032 in z, S X 0.96 / S Y 0.97 about its own median
RINGB = [(CX + (q[0]-CX)*0.96, AMEAN + (q[1]-AMEAN)*0.97, q[2] + 0.032) for q in RING3]
# ring C = ring B + E Z 0.020, G Y (0.022 - AMEAN), S X 0.785, S Y 0.33 (median pivot)
GY_SHIFT = 0.072
RINGC0 = [(CX + (q[0]-CX)*0.871, ANK_Y + (q[1] + GY_SHIFT - ANK_Y)*0.364, q[2] + 0.020) for q in RINGB]
REAR_IDX = [0, 1, 2, 14, 15]
FRONT_IDX = [i for i in range(16) if i not in REAR_IDX]
# actual bbox of Boot_Upper (ring0..ringC) after the ankle-ring shrink, before / after rear lift
BOX_REAR = ((0.0455, -0.1547, 0.0199), (0.1245, 0.0590, 0.092))
BOX_FRONT = ((0.0455, -0.1547, 0.0199), (0.1245, 0.0590, 0.098))

def nn(p, box=BOX_REAR):
    return nrm(p, box)

REARC = [(q[0], q[1], q[2] + 0.006) for q in (RINGC0[k] for k in REAR_IDX)]
FRONTC = [(q[0], q[1], q[2] + 0.026) for q in (RINGC0[k] for k in FRONT_IDX)]
RINGC_FINAL = [None]*16
for k in range(16):
    q = RINGC0[k]
    RINGC_FINAL[k] = (q[0], q[1], q[2] + (0.006 if k in REAR_IDX else 0.026))

ch3 = [
    step("BOUNDARY", "选中最上层 16 边台阶边界环", "鞋底顶面（上一步挤出后仍选中）的边界就是鞋面的起跑线。", near=[0.0, 0.0, 1.0]),
    step("DUPE", "Shift+D 原地复制这一圈边界边", "把边界环复制一份留在原地，用来分件出独立鞋面。"),
    step("SEP", "P → 分离 → 选中项：分离出 Boot_Upper", "复制出来的 16 条边独立成鞋面对象，鞋底保持闭合。", object="Boot_Upper"),
    step("EXIT", "鞋底对象退出编辑模式"),
    step("PICK Boot_Upper", "在大纲中选中鞋面 Boot_Upper"),
    step("TAB", "进入鞋面编辑模式（16 边环已选中）"),
    step("E Z 0.014", "E Z 0.014：从鞋底边缘向上生长第一层鞋面", "鞋底边缘的轮廓环直接决定鞋面底围，鞋面是“长”在鞋底上的。"),
    step("E Z 0.018", "E Z 0.018：第二层鞋面，到脚趾盒高度", "此时鞋面还是脚掌形状的筒，前端在脚尖 y=-0.155、z≈0.052。"),
    step("S X 0.96", "S X 0.96：鞋面底围略收紧", "第二层环左右各收 4%，离开鞋底边缘一点。"),
    step("S Y 0.97", "S Y 0.97：前后略收", "前后各收 3%，形成鞋面底围的收分。"),
    step("E Z 0.02", "E Z 0.02：抬高到脚背 / 踝口过渡层", "这一圈是鞋面最关键的一层：从脚掌形状要收成踝口椭圆。"),
    step("G Y 0.072", "G Y 0.072：把这一圈平移到踝轴 y=0.022 上", "先整圈平移，让它的中心对准踝关节（y=0.022 m）。"),
    step("S X 0.871", "S X 0.871：前掌半宽收到踝宽 0.033", "以环自身中点为轴，把脚掌半宽 0.0379 收到踝口半宽 0.033（比基准踝宽 0.028 留 5 mm 靴壁余量）。"),
    step("S Y 0.364", "S Y 0.364：前后收近 3 倍，脚掌形状收成踝口椭圆", "脚长 0.203 收到 0.074（前后各 0.037）—— 脚掌→脚踝的局部拓扑转换。"),
    step("VERT", "选中后跟 5 个顶点", "后跟 5 点是楔形鞋底的高侧，只需补一点高度。", near=[nn(q, BOX_REAR) for q in (RINGC0[k] for k in REAR_IDX)], expect={"verts": 5}),
    step("G Z 0.006", "G Z 0.006：后跟 5 点补到 z=0.098", "鞋底后跟本来就高 0.02，后跟 5 点只需再补 0.006。"),
    step("VERT", "选中前 11 个顶点", "前 11 点在楔形鞋底的低侧，需要整体抬到同一水平面。", near=[nn(q, BOX_FRONT) for q in (RINGC0[k] for k in FRONT_IDX)], expect={"verts": 11}),
    step("G Z 0.026", "G Z 0.026：前 11 点抬到 z=0.098，踝口放平", "前 11 点抬高 0.026 m，踝口这一圈变成水平椭圆（0.060 × 0.067 m）。"),
    step("LOOP", "Alt+左键：重新选中整圈踝口（16 条边界边）", "局部抬点之后选区只剩被点过的顶点，用边界 LOOP 把整圈 16 边重新选全，准备拉靴筒。", boundary=True, near=nn(RINGC_FINAL[14], BOX_FRONT), expect={"edges": 16}),
]

ch4 = [
    step("E Z 0.01", "E Z 0.010：踝口起第一道边环", "从踝口椭圆开始向上拉靴筒。"),
    step("S X 1.03", "S X 1.03：略放宽"),
    step("S Y 1.03", "S Y 1.03：略放宽"),
    step("E Z 0.008", "E Z 0.008：踝部褶皱（上棱）", "加一组三环做成踝部受压的横向褶皱带。"),
    step("S X 1.04", "S X 1.04：褶皱外扩"),
    step("S Y 1.04", "S Y 1.04：褶皱外扩"),
    step("E Z 0.008", "E Z 0.008：褶皱谷底", "中间一圈略收，前后两圈外扩形成起伏。"),
    step("S X 0.99", "S X 0.99：谷底收"),
    step("S Y 0.99", "S Y 0.99：谷底收"),
    step("E Z 0.01", "E Z 0.01：褶皱下棱", "再外扩一圈，褶皱带完成。"),
    step("S X 1.04", "S X 1.04：褶皱外扩"),
    step("S Y 1.04", "S Y 1.04：褶皱外扩"),
    step("E Z 0.03", "E Z 0.03：往小腿下段", "离开踝部，往小腿下半段走。"),
    step("S X 1.06", "S X 1.06：小腿渐宽"),
    step("S Y 1.06", "S Y 1.06：小腿渐宽"),
    step("E Z 0.03", "E Z 0.03：接近短靴口", "到 z≈0.194（基准袜此处半宽 0.037）。"),
    step("S X 1.09", "S X 1.09：继续渐宽，套过基准袜"),
    step("S Y 1.09", "S Y 1.09：继续渐宽，套过基准袜"),
    step("E Z 0.012", "E Z 0.012：到靴口", "短靴口 z≈0.206。"),
    step("S X 1.04", "S X 1.04：靴口外放"),
    step("S Y 1.04", "S Y 1.04：靴口外放"),
    step("E Z 0.008", "E Z 0.008：翻边外扩", "靴口翻边：再向上挤 8 mm 并外扩 3%。"),
    step("S X 1.03", "S X 1.03：翻边外扩"),
    step("S Y 1.03", "S Y 1.03：翻边外扩"),
    step("E Z 0.006", "E Z 0.006：翻边口沿", "顶口再向上 6 mm。"),
    step("S X 0.96", "S X 0.96：口沿略内卷", "顶口略内卷，翻边要有“卷回来”的口沿。"),
    step("S Y 0.96", "S Y 0.96：口沿略内卷"),
    step("EXIT", "退出鞋面编辑模式"),
    step("MIRROR 0.001", "以角色中心为镜像基准：左右两只靴筒"),
    step("SUB 1", "添加一级细分曲面（皮革的柔和曲面）"),
    step("SMOOTH", "右键 → 平滑着色"),
    step("SOLID 0.003 0", "实体化 0.003 m（皮革壁厚）", "鞋面是开口壳，Solidify 给出 0.003 m 的皮革厚度。"),
]

ch5 = [
    step("ADD", "Shift+A 添加独立立方体作鞋跟块", "鞋跟不与鞋面挤在一起，单独建一个立方体。", object="Boot_Heel"),
    step("S X 0.028", "S X 0.028：鞋跟半宽 0.028", "立方体默认 2 m，先压成 0.056 m 宽。"),
    step("S Y 0.028", "S Y 0.028：鞋跟前半深 0.028", "前后半深 0.028 → 0.056 m 长。"),
    step("S Z 0.019", "S Z 0.019：鞋跟高 0.038", "鞋跟高度 0.038 m，顶面藏在 0.040 m 的鞋底后跟里。"),
    step("APPLY", "Ctrl+A 应用缩放", "倒角前必须先应用缩放。"),
    step("TAB", "进入鞋跟编辑模式"),
    step("G X 0.085", "G X 0.085：移到右腿中心线"),
    step("G Y 0.032", "G Y 0.032：移到后跟下方（y 0.004~0.060）", "鞋跟块位于后跟正下方。"),
    step("G Z 0.019", "G Z 0.019：底面落到地面 z=0", "鞋跟底面与地面 z=0 齐平。"),
    step("BEVEL 0.004 3", "Ctrl+B 0.004 3 段：鞋跟倒角", "三条边的粗跟切成圆角，像叠层皮跟。"),
    step("EXIT", "退出鞋跟编辑模式"),
    step("PICK Boot_Sole", "回到鞋底对象"),
    step("TAB", "进入鞋底编辑模式"),
    step("FACE", "切到底部仰视，选中鞋底底面（法线朝下）", "用 FACE 按法线 -Z 选底面。", normal="-Z", near=[0.0, -0.4, -1.0], normal_tol=0.8, view=[26, -24]),
    step("BOUNDARY", "把底面转成边界环（16 条底边）", "底面边界环就是外底与鞋底侧壁的交线。", near=[0.0, -0.4, -1.0], view=[26, -24]),
    step("BEVEL 0.0015 2", "Ctrl+B 0.0015 2 段：橡胶外底倒角", "外底一圈倒小角，形成橡胶底边。", view=[26, -24]),
    step("EXIT", "回到物体模式"),
    step("ADD", "Shift+A 添加立方体作金属扣件", "靴筒外侧加一块金属扣件，验证金属材质（metallic=1）。", object="Boot_Buckle"),
    step("S X 0.003", "S X 0.003：扣件厚 0.006"),
    step("S Y 0.011", "S Y 0.011：扣件宽 0.022"),
    step("S Z 0.009", "S Z 0.009：扣件高 0.018"),
    step("APPLY", "Ctrl+A 应用缩放"),
    step("TAB", "进入扣件编辑模式"),
    step("G X 0.122", "G X 0.122：贴到靴筒外侧"),
    step("G Y 0.022", "G Y 0.022：对准踝线"),
    step("G Z 0.155", "G Z 0.155：扣件在踝上 z=0.155"),
    step("BEVEL 0.0015 2", "Ctrl+B 0.0015 2 段：扣件小倒角"),
    step("EXIT", "退出扣件编辑模式"),
]

ch6 = [
    step("PICK Boot_Upper", "选中靴筒鞋面 Boot_Upper"),
    step("MATNEW 1", "新建皮革材质 M_Boot_Leather"),
    step("MATCOLOR 1", "设基础色 #693A23"),
    step("MATPROP 1", "设粗糙度 0.40、金属度 0"),
    step("TAB", "进入鞋面编辑模式"),
    step("ALL", "全选鞋面与靴筒"),
    step("MAT 1", "把皮革材质指定给鞋面与靴筒"),
    step("EXIT", "回到物体模式"),
    step("PICK Boot_Sole", "选中鞋底 Boot_Sole"),
    step("MATNEW 2", "新建橡胶材质 M_Boot_Sole"),
    step("MATCOLOR 2", "设基础色 #1A1A1C"),
    step("MATPROP 2", "设粗糙度 0.80、金属度 0"),
    step("TAB", "进入鞋底编辑模式"),
    step("ALL", "全选鞋底"),
    step("MAT 2", "把橡胶材质指定给鞋底"),
    step("EXIT", "回到物体模式"),
    step("PICK Boot_Heel", "选中鞋跟 Boot_Heel"),
    step("TAB", "进入鞋跟编辑模式"),
    step("ALL", "全选鞋跟"),
    step("MAT 2", "鞋跟沿用橡胶材质 M_Boot_Sole"),
    step("EXIT", "回到物体模式"),
    step("MIRROR 0.001", "鞋跟以角色中心镜像：左右两只鞋跟"),
    step("PICK Boot_Buckle", "选中金属扣件 Boot_Buckle"),
    step("MATNEW 3", "新建金属材质 M_Boot_Buckle"),
    step("MATCOLOR 3", "设基础色 #DAB75A"),
    step("MATPROP 3", "设粗糙度 0.30、金属度 1"),
    step("TAB", "进入扣件编辑模式"),
    step("ALL", "全选扣件"),
    step("MAT 3", "把金属材质指定给扣件"),
    step("EXIT", "回到物体模式"),
    step("MIRROR 0.001", "扣件以角色中心镜像：左右各一块"),
]

chapters = [
    {"title": "鞋底轮廓・俯视整形", "prep": "顶视图添加 16 点圆环 → 半径 0.05 m → S X 0.92 / S Y 2.2 拉成 0.092×0.220 m 椭圆 → 移到右腿中心线 → 后跟 5 点抬 0.020 → 7 组左右成对顶点改半宽", "result": "鞋楦轮廓：后跟半宽 0.027、腰窝 0.0315、前掌 0.040、趾根 0.022，后跟抬高 0.020 m", "steps": ch1},
    {"title": "鞋底厚度・台阶与封底", "prep": "LOOP 选轮廓环 → E Z 0.012 拉侧壁 → FILL 封顶 → LOOP 选底环 → FILL 封底 → FLOOP 选顶面 → I 0.005 → E Z 0.008", "result": "闭合楔形鞋底：外底 0.012 + 台阶 0.008 = 0.020 m（后跟侧 0.040 m），顶面内缩 0.005 m 形成沿条台阶", "steps": ch2},
    {"title": "分件：鞋面从鞋底边缘生长", "prep": "BOUNDARY 选顶面边界环 → DUPE 原地复制 → SEP 分离为 Boot_Upper → 拾取鞋面 → E Z 两层 → S 收分 → E Z 0.02 → 平移对齐踝轴后收成踝口 → 局部抬 11 点 / 推后跟 5 点", "result": "鞋面 Boot_Upper：脚掌形状的底围 → 脚背斜升 → 水平踝口椭圆（0.062×0.068 m，z=0.098）", "steps": ch3},
    {"title": "靴筒・踝褶・翻边", "prep": "踝口 E Z 逐圈向上 → 三环褶皱带（1.05 / 0.99 / 1.05）→ 小腿渐宽 → 靴口外放 → 翻边 → MIRROR → SUB 1 → SMOOTH → SOLID 0.003", "result": "靴筒顶 z≈0.220，外半径约 0.043×0.049（内径 ≥ 基准袜截面 + 壁厚），皮革壁厚 0.003 m", "steps": ch4},
    {"title": "独立鞋跟、外底倒角与金属扣件", "prep": "ADD 立方体 → S 0.028/0.028/0.019 → APPLY → 移到后跟下方 → BEVEL 0.004 3 → 鞋底底面 BOUNDARY → BEVEL 0.0015 2 → ADD 扣件 0.006×0.022×0.018 → BEVEL 0.0015 2", "result": "三个分件：橡胶外底（倒角）、粗跟块（0.056×0.056×0.038）、金属扣件（0.006×0.022×0.018，贴靴筒外侧）", "steps": ch5},
    {"title": "材质・皮革橡胶与金属扣件", "prep": "MATNEW/MATCOLOR/MATPROP 1 皮革 → 鞋面整只 MAT 1 → 2 橡胶 → 鞋底、鞋跟 MAT 2 → 3 金属 → 扣件 MAT 3 → 鞋跟、扣件 MIRROR 0.001", "result": "皮革 roughness 0.40 / 橡胶 0.80 / 金属 metallic 1 roughness 0.30；全部左右成对", "steps": ch6},
]

lesson = {
    "title": "短靴 · 鞋底轮廓生长与分件",
    "subtitle": "对照实验 B：先定俯视鞋底轮廓，再让鞋面从鞋底边缘长出来，鞋跟独立成件",
    "closing": "实验版 · 只验证轮廓生长与分件拓扑，未发布为正式课",
    "summary": "16 点鞋底轮廓 → 楔形鞋底 → 复制顶缘环分件出鞋面 → 局部抬脚背 → 靴筒 → 独立鞋跟与金属扣件",
    "color": [0.55, 0.33, 0.22],
    "material": "leather",
    "view": [24, 16],
    "hero": [70, 14, 40],
    "materials": [
        {"name": "未指定", "color": [0.55, 0.33, 0.22]},
        {"name": "M_Boot_Leather", "color": [0.412, 0.227, 0.137], "roughness": 0.40, "metallic": 0},
        {"name": "M_Boot_Sole", "color": [0.102, 0.102, 0.110], "roughness": 0.80, "metallic": 0},
        {"name": "M_Boot_Buckle", "color": [0.855, 0.718, 0.353], "roughness": 0.30, "metallic": 1},
    ],
    "chapters": chapters,
}

out = ROOT / "courses/boot-sole/boot-sole.json"
out.write_text(json.dumps(lesson, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("wrote", out, "steps:", sum(len(c["steps"]) for c in chapters))