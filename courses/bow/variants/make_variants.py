"""Generate bow structural variants from one parameterised bow skeleton.

Every variant uses the same command vocabulary and the same 5-chapter order as
courses/bow/bow.json.  What changes is the structure a learner has to recognise:

  bow_wide_flat   wider and flatter wings; support loops follow wing-span ratios
  bow_offset      waist/band assembly moved off the world origin
  bow_asym        two independently built streamers with different lengths,
                  swings and swallowtail depths (no mirror modifier)
  bow_extra_rings one extra static support ring per wing (9 rings instead of 7);
                  normalised `near` anchors still pick the intended loops

Geometry parameters live here.  Expected outcomes are reviewed and frozen in
contracts.json (static, never derived from a fresh export by this script).
"""
import copy
import json
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASE = json.loads((ROOT / "courses/bow/bow.json").read_text(encoding="utf-8"))
CONTRACTS = json.loads((HERE / "contracts.json").read_text(encoding="utf-8")) if (HERE / "contracts.json").exists() else {}


def f(x):
    return f"{round(float(x), 4):g}"


@dataclass
class RibbonSpec:
    name: str
    x0: float
    z0: float = -0.25
    width: float = 0.3
    y: float = 0.1
    segments: list = field(default_factory=lambda: [(0.35, -0.15), (0.35, -0.12), (0.35, -0.08)])
    bottom_scale: float = 1.3
    notch: float = 0.15
    bend_row: int = 2
    bend_y: float = -0.1
    solidify: float = 0.025
    mirror: bool = False


BASE_RIBBON = RibbonSpec(name="飘带", x0=-0.17, mirror=True)
LEFT_RIBBON = RibbonSpec(
    name="飘带左", x0=-0.17,
    segments=[(0.35, -0.15), (0.35, -0.12), (0.35, -0.10), (0.35, -0.07)],
    bottom_scale=1.3, notch=0.28, bend_y=-0.1,
)
RIGHT_RIBBON = RibbonSpec(
    name="飘带右", x0=0.17,
    segments=[(0.35, 0.12), (0.35, 0.08)],
    bottom_scale=1.2, notch=0.06, bend_y=-0.08,
)


def ribbon_steps(spec, dx=0.0, dz=0.0):
    """Build one streamer's edit steps; near anchors are recomputed from the row model.

    A mirrored ribbon stays in local X=0 coordinates so the mirror modifier keeps its
    symmetry; the off-origin placement is applied to the object after EXIT instead.
    """
    mx, mz = (0.0, 0.0) if spec.mirror else (dx, dz)
    hw = spec.width / 2
    rows = [(spec.x0 + mx, spec.z0 + mz + hw, spec.width),
            (spec.x0 + mx, spec.z0 + mz - hw, spec.width)]
    for drop, shift in spec.segments:
        c, z, w = rows[-1]
        rows.append((c + shift, z - drop, w))
    c, z, w = rows[-1]
    rows[-1] = (c, z, w * spec.bottom_scale)
    xlo = min(c - w / 2 for c, _, w in rows)
    xhi = max(c + w / 2 for c, _, w in rows)
    zhi, zlo = rows[0][1], rows[-1][1]

    def nx(x):
        return round(2 * (x - (xlo + xhi) / 2) / (xhi - xlo), 4)

    def nz(v):
        return round(2 * (v - (zlo + zhi) / 2) / (zhi - zlo), 4)

    bx, bz, bw = rows[-1]
    notch_z = bz + spec.notch
    bend_c, bend_z, bend_w = rows[spec.bend_row]
    steps = [
        {"cmd": "PLANE", "title": "添加平面", "object": spec.name},
        {"cmd": "TAB", "title": "进入编辑模式"},
        {"cmd": "ALL", "title": "全选顶点"},
        {"cmd": "R X 90", "title": "立起来"},
        {"cmd": f"S {f(hw)}", "title": f"缩小到 {f(spec.width)} 米"},
        {"cmd": f"G X {f(spec.x0 + mx)}", "title": "移到束带一侧"},
        {"cmd": f"G Z {f(spec.z0 + mz)}", "title": "放到束带下方"},
        {"cmd": f"G Y {f(spec.y)}", "title": "贴近束带"},
        {"cmd": "PRE", "title": "切换到边选择"},
        {"cmd": "EDGE", "title": "选中底边", "near": [0, -1, -1], "axis": "X"},
    ]
    for i, (drop, shift) in enumerate(spec.segments, 1):
        side = "向左" if shift < 0 else "向右"
        steps.append({"cmd": f"E Z -{f(drop)}", "title": f"向下挤出第{i}段"})
        steps.append({"cmd": f"G X {f(shift)}", "title": f"{side}摆第{i}下"})
    steps += [
        {"cmd": f"S X {f(spec.bottom_scale)}", "title": "末端放宽"},
        {"cmd": "EXIT", "title": "返回物体模式"},
    ]
    if spec.mirror and (dx or dz):
        # Object-mode placement keeps the mirror plane at local X=0, i.e. world x=dx.
        steps += [{"cmd": f"G X {f(dx)}", "title": "把飘带整体移到束带位置"},
                  {"cmd": f"G Z {f(dz)}", "title": "把飘带整体抬到束带高度"}]
    if spec.mirror:
        steps.append({"cmd": "MIRROR", "title": "镜像修改器"})
    steps += [
        {"cmd": f"SOLIDIFY {f(spec.solidify)}", "title": f"实体化 {f(spec.solidify)} 米"},
        {"cmd": "TAB", "title": "进入编辑模式"},
        {"cmd": "CUT", "title": "纵向环切一刀", "near": [nx(bx), 0, -1], "expect": {"edges": len(rows) - 1}},
        {"cmd": "VERT", "title": "选中底边中点", "near": [nx(bx), -1, -1], "expect": {"verts": 1}},
        {"cmd": f"G Z {f(spec.notch)}", "title": "向上剪出燕尾"},
        {"cmd": "VERT", "title": "选中中间一排",
         "near": [[nx(bend_c - bend_w / 2), -1, nz(bend_z)],
                  [nx(bend_c), -1, nz(bend_z)],
                  [nx(bend_c + bend_w / 2), -1, nz(bend_z)]], "expect": {"verts": 3}},
        {"cmd": f"G Y {f(spec.bend_y)}", "title": "让飘带弯出弧线"},
        {"cmd": "EXIT", "title": "返回物体模式"},
        {"cmd": "SUB 2", "title": "二级细分"},
        {"cmd": "MODUP", "title": "细分曲面上移"},
        {"cmd": "SMOOTH", "title": "平滑着色"},
        {"cmd": "TAB", "title": "进入编辑模式"},
        {"cmd": "EDGE", "title": "选中燕尾两条斜边",
         "near": [[nx(bx - bw / 4), -1, nz(zlo + spec.notch / 2)],
                  [nx(bx + bw / 4), -1, nz(zlo + spec.notch / 2)]], "expect": {"edges": 2}},
        {"cmd": "ECREASE 1", "title": "边折痕"},
        {"cmd": "VERT", "title": "选中燕尾三个顶点",
         "near": [[nx(bx - bw / 2), -1, -1],
                  [nx(bx), -1, nz(notch_z)],
                  [nx(bx + bw / 2), -1, -1]], "expect": {"verts": 3}},
        {"cmd": "VCREASE 1", "title": "顶点折痕"},
        {"cmd": "EXIT", "title": "返回物体模式"},
    ]
    return steps


def build(name, *, half_span=1.5, half_height=0.6, half_thickness=0.15,
          waist_scale=0.25, cut_outer=0.5, cut_inner=0.25,
          push_outer=0.8, push_inner=0.2, fold_scale=1.6,
          soft_radius=None, offset=(0.0, 0.0), extra_cut=None,
          band=(0.2, 0.2, 0.28), ribbons=None,
          title, subtitle, closing, summary, prep, result):
    hs, hh, ht = half_span, half_height, half_thickness
    ws = waist_scale
    dx, dz = offset
    radius = soft_radius if soft_radius is not None else 0.8 * hs / 1.5
    extra_cuts = 0 if extra_cut is None else 2  # one per wing
    columns = 7 + extra_cuts

    ch0 = [
        {"cmd": "ADD", "title": "添加立方体", "object": "蝴蝶结"},
        {"cmd": "TAB", "title": "进入编辑模式"},
        {"cmd": "ALL", "title": "全选顶点"},
    ]
    if dx or dz:
        ch0 += [{"cmd": f"G X {f(dx)}", "title": "把整只蝴蝶结移到束带位置"},
                {"cmd": f"G Z {f(dz)}", "title": "抬到束带高度"}]
    ch0 += [
        {"cmd": f"S Y {f(ht)}", "title": "压薄厚度"},
        {"cmd": f"S Z {f(hh)}", "title": "压低高度"},
        {"cmd": f"S X {f(hs)}", "title": "拉长宽度"},
        {"cmd": "PRE", "title": "切换到边选择"},
        {"cmd": "CUT", "title": "中间环切一圈", "axis": "X", "near": [0, -1, 1], "expect": {"edges": 4}},
        {"cmd": f"S Z {f(ws)}", "title": "中间收腰",
         "expect": {"selection_world_span_ratio": {"Y": 1.0, "Z": ws}}},
        {"cmd": "EXIT", "title": "返回物体模式"},
        {"cmd": "SUB 2", "title": "二级细分"},
        {"cmd": "SMOOTH", "title": "平滑着色"},
    ]

    ch1 = [{"cmd": "TAB", "title": "进入编辑模式"}, {"cmd": "PRE", "title": "切换到边选择"}]
    cuts = [(1, cut_outer, "右翼加一圈"), (1, cut_inner, "右翼内侧再加一圈"),
            (-1, cut_outer, "左翼加一圈"), (-1, cut_inner, "左翼内侧再加一圈")]
    for side, frac, label in cuts:
        ch1.append({"cmd": "CUT", "title": label,
                    "near": [round(side * frac, 4), -1, round(ws + (1 - ws) * frac, 4)],
                    "expect": {"edges": 4}})
    if extra_cut is not None:
        for side, label in ((1, "右翼补一条静止支撑线"), (-1, "左翼补一条静止支撑线")):
            ch1.append({"cmd": "CUT", "title": label,
                        "near": [round(side * extra_cut, 4), -1, round(ws + (1 - ws) * extra_cut, 4)],
                        "expect": {"edges": 4}})
    for side, frac, push, label in (
            (1, cut_outer, push_outer, "右端外圈"), (1, cut_inner, push_inner, "右翼内圈"),
            (-1, cut_outer, push_outer, "左端外圈"), (-1, cut_inner, push_inner, "左翼内圈")):
        delta = side * (push - frac) * hs
        ch1.append({"cmd": "LOOP", "title": f"选中{label}",
                    "near": [round(side * frac, 4), -1, 0], "expect": {"edges": 4}})
        ch1.append({"cmd": f"G X {f(delta)}",
                    "title": "把端圈撑开" if push > frac else "内圈靠向中间"})
    ch1.append({"cmd": "EXIT", "title": "返回物体模式"})

    ch2 = [
        {"cmd": "TAB", "title": "进入编辑模式"},
        {"cmd": "PRE", "title": "切换到边选择"},
        {"cmd": "CUT", "title": "横向环切 3 圈", "axis": "Z", "cuts": 3, "expect": {"edges": 6 * columns}},
        {"cmd": "LOOP", "title": "选中中间一圈", "near": [round(0.1 * 1.5 / hs, 4), -1, 0],
         "expect": {"edges": 2 * columns}},
        {"cmd": "S Y 0.5", "title": "压出凹槽"},
        {"cmd": "VERT", "title": "选中两端中点",
         "near": [[1, -1, 0], [1, 1, 0], [-1, -1, 0], [-1, 1, 0]], "expect": {"verts": 4}},
        {"cmd": f"SOFT S Y {f(fold_scale)} {f(radius)}", "title": "比例编辑撑回两端"},
        {"cmd": "EXIT", "title": "返回物体模式"},
    ]

    bx, by, bz = band
    ch3 = [{"cmd": "ADD", "title": "添加束带立方体", "object": "束带"},
           {"cmd": f"S X {f(bx)}", "title": "束带宽度"},
           {"cmd": f"S Y {f(by)}", "title": "包住前后"},
           {"cmd": f"S Z {f(bz)}", "title": "束带高度"}]
    if dx or dz:
        ch3 += [{"cmd": f"G X {f(dx)}", "title": "移到收腰位置"},
                {"cmd": f"G Z {f(dz)}", "title": "抬到收腰高度"}]
    ch3 += [{"cmd": "APPLY", "title": "应用缩放"},
            {"cmd": "ROUND 0.08 4", "title": "倒角修改器"},
            {"cmd": "SMOOTH", "title": "平滑着色"}]

    specs = ribbons if ribbons is not None else [BASE_RIBBON]
    ch4 = []
    for rs in specs:
        ch4 += ribbon_steps(rs, dx, dz)

    lesson = {
        "title": title, "number": BASE.get("number"), "subtitle": subtitle,
        "closing": closing, "summary": summary,
        "color": BASE["color"], "material": BASE["material"],
        "view": BASE["view"], "hero": BASE["hero"],
        "chapters": [
            {"title": "压出长方形并收腰", "prep": prep[0], "result": result[0], "steps": ch0},
            {"title": "加支撑线", "prep": prep[1], "result": result[1], "steps": ch1},
            {"title": "压出褶皱", "prep": prep[2], "result": result[2], "steps": ch2},
            {"title": "束带", "prep": prep[3], "result": result[3], "steps": ch3},
            {"title": "飘带", "prep": prep[4], "result": result[4], "steps": ch4},
        ],
    }
    contract = CONTRACTS.get(name)
    if contract:
        for idx, expect in contract["chapters"].items():
            lesson["chapters"][int(idx)]["expect"] = expect
    return lesson


def variants():
    yield "bow_wide_flat", build(
        "bow_wide_flat",
        half_span=2.0, half_height=0.45, half_thickness=0.15,
        cut_outer=0.5, cut_inner=0.25, push_outer=0.8, push_inner=0.2,
        fold_scale=1.6, soft_radius=0.8 * 2.0 / 1.5,
        band=(0.4 * 2.0 / 1.5 / 2, 0.2, 0.56 * 0.45 / 0.6 / 2),
        title="蝴蝶结 · 更宽更扁（结构变体）", subtitle="支撑线跟着翼展与高度走",
        closing="支撑线由比例决定",
        summary="翼展 4.0、高 0.9：支撑圈位置按半展比例换算，比例编辑半径随翼展缩放",
        prep=[
            "从空场景创建立方体：先把控制笼压成 4.0×0.3×0.9 米（X×Y×Z），表示更宽、更扁的蝶翼。"
            "在 X=0 中央环切一圈并把该圈高度收到原来的 25%，两端展开、只收中央。",
            "沿 X 轴在左右翼各切两圈支撑线。切口位置不写死：定在半展的 50% 与 25%（x=±1.0、±0.5），"
            "顶层斜边的竖向锚点仍由“腰部半高 +（端部半高 − 腰部半高）× 切口比例”得到。"
            "外圈推到半展的 80%（x=±1.6，位移 +0.6），内圈收到 20%（x=±0.4，位移 −0.1）。",
            "沿 Z 轴对竖边做 3 段环切，中间一圈沿 Y 缩到 0.5 倍压出凹槽；选两翼最外端 z=0 的前后 4 个中点，"
            "用比例编辑沿 Y 放大到 1.6 倍。半径按翼展同比缩放：0.8×(2.0/1.5)≈1.0667 米，保持外端过渡范围不变。",
            "新建独立束带立方体：宽按翼展缩到 0.533 米、厚 0.4 米、高按高度缩到 0.42 米，"
            "包住中央收腰（前后略厚、上下只盖中部）；应用缩放后倒角 0.08 米、4 段。",
            "在束带左后方建 0.3 米宽平面并移到束带下方，沿底边向下挤出三段并逐段左摆，末端放宽 1.3 倍；"
            "镜像、实体化 0.025 米，纵切底边、把中点抬高 0.15 米剪出燕尾，中间一排向 −Y 弯 0.1 米，"
            "细分曲面放在实体化之前，给燕尾斜边和三个顶点加折痕。",
        ],
        result=[
            "得到 4.0×0.3×0.9 米控制笼、中央半高为 0.1125 米的宽扁蝶翼基础形；"
            "二级细分后关于 X、Y、Z 中心面对称，中央高度比例由几何契约验收。",
            "7 圈支撑线位于 x=-2.0、-1.6、-0.4、0、0.4、1.6、2.0；外圈撑开、内圈靠拢后腰线清楚，"
            "评估后的外形尺寸与收腰比例由章节契约验收。",
            "中央与内侧 z=0 环保持前后凹槽，两翼外端被撑回；最大厚度落在翼端上下圈，"
            "比例编辑半径随翼展放大后过渡范围与原课一致。",
            "束带 0.533×0.4×0.42 米居中原点，倒角 0.08 米、4 段，只在 Y 方向前后凸出。",
            "两条对称飘带按原比例挂在束带下方：燕尾缺口深度、总高与宽度由章节契约验收。",
        ],
    )
    yield "bow_offset", build(
        "bow_offset",
        offset=(0.6, 0.45),
        title="蝴蝶结 · 束带离原点（结构变体）", subtitle="位置变了，锚点跟着包围盒走",
        closing="锚点不写死在原点",
        summary="整只蝴蝶结与束带移到 (x=0.6, z=0.45)：near 仍按当前包围盒归一化，绝对位移保持相对腰部",
        prep=[
            "从空场景创建立方体，进入编辑模式后先把整只蝴蝶结平移到 x=0.6、z=0.45——收腰平面不再过世界原点；"
            "再压成 3×0.3×1.2 米，在自身包围盒中央（x=0.6）环切一圈并收到 25% 高度。",
            "在自身包围盒的 ±50%、±25% 处各切一圈支撑线，再分别按半展的 ±30% 与 ∓5% 撑开/收拢；"
            "所有 near 都相对当前局部包围盒归一化，因此不需要写死世界坐标 x=±0.75。",
            "沿 Z 轴做 3 段环切；中间一圈 near 指向包围盒中心高度（z=0.45），沿 Y 缩 0.5 倍；"
            "选两翼最外端中点，用半径 0.8 米的平滑比例编辑撑回。",
            "新建束带立方体 0.4×0.4×0.56 米，整体移到 (x=0.6, z=0.45) 与收腰重合，应用缩放后倒角 0.08 米、4 段。",
            "在束带左后方（x=0.43、z=0.2）建平面并挤出三段左摆飘带，镜像、实体化、在底边中点抬高 0.15 米剪出燕尾；"
            "飘带自己的 near 也相对自身包围盒归一化。",
        ],
        result=[
            "控制笼 3×0.3×1.2 米、中心在 (0.6, 0, 0.45)，细分后关于 x=0.6、y=0、z=0.45 三个中心面对称。",
            "7 圈支撑线在局部坐标内与标准课一致，整体平移后外形尺寸不变、中心仍在 (0.6, 0, 0.45)。",
            "褶皱与凹槽按相对位置作用在包围盒中心；求值网格关于 x=0.6、z=0.45 中心面对称。",
            "束带 0.4×0.4×0.56 米，世界中心 (0.6, 0, 0.45)，与蝴蝶结收腰重合。",
            "飘带关于 x=0.6 对称，燕尾缺口深度约 0.11 米，整体中心随束带抬高并右移。",
        ],
    )
    yield "bow_asym", build(
        "bow_asym",
        ribbons=[LEFT_RIBBON, RIGHT_RIBBON],
        title="蝴蝶结 · 不对称飘带（结构变体）", subtitle="左右两条各自建模，燕尾深浅不同",
        closing="左右飘带各自成证",
        summary="去掉镜像：左飘带四段、燕尾深 0.28 米；右飘带两段、燕尾浅 0.06 米；对称契约改为逐条验收",
        prep=[
            "与前两章相同的 3×0.3×1.2 米蝶翼与收腰；本章只改飘带，左右不再互为镜像。",
            "支撑线、褶皱与标准课一致：7 圈支撑线，中央 z=0 环压出凹槽，两翼外端用半径 0.8 米比例编辑撑回。",
            "保持左右对称的蝶翼与褶皱不变；束带仍是居中原点的 0.4×0.4×0.56 米倒角立方体。",
            "新建「束带」立方体 0.4×0.4×0.56 米并倒角。",
            "左右飘带分开建模，不使用镜像修改器：左飘带从 x≈−0.17 起挤出 4 段（每段下降 0.35 米，向左摆 0.15/0.12/0.10/0.07 米），"
            "末端放宽 1.3 倍，底边中点抬高 0.28 米剪出深燕尾；右飘带从 x≈+0.17 起只挤出 2 段（向右摆 0.12/0.08 米），"
            "末端放宽 1.2 倍，底边中点抬高 0.06 米剪出浅燕尾。两条各自纵切、弯弧、实体化、加折痕，纵向缺口契约各用自己的底边中心。",
        ],
        result=[
            "控制笼 3×0.3×1.2 米，求值外形关于 X、Y、Z 中心面对称，中央收腰比例为 0.817。",
            "7 圈支撑线撑开后外形与原课一致，中央段收腰更明显。",
            "褶皱后中央凹槽与两端厚褶保留，求值尺寸符合对称契约。",
            "束带 0.4×0.4×0.56 米居中原点，倒角 0.08 米、4 段。",
            "左飘带更长更深（4 段、缺口深约 0.2 米）、右飘带更短更浅（2 段、缺口深约 0.04 米）；"
            "两物体都不再要求 X 对称，分别用各自的尺寸、中心与缺口中心验收。",
        ],
    )
    yield "bow_extra_rings", build(
        "bow_extra_rings",
        extra_cut=0.375,
        title="蝴蝶结 · 加密支撑环（结构变体）", subtitle="拓扑变了，near 选区照样归位",
        closing="选区按空间锚点重定位",
        summary="左右翼各补一条静止支撑环（7 圈→9 圈）：near 锚点不变，只有边数契约从 42/14 更新为 54/18",
        prep=[
            "标准 3×0.3×1.2 米蝶翼：中央环切收腰到 25%，细分平滑。",
            "在标准 4 圈支撑线之外，左右翼再各补一条静止支撑环：切口位于半展的 37.5%（x=±0.5625），"
            "不移动它，形成 9 圈拓扑（x=-1.5、-1.2、-0.5625、-0.3、0、0.3、0.5625、1.2、1.5）。"
            "外层与内层 4 圈的 near 锚点仍按半展比例给出，不因新增环线而改变。",
            "沿 Z 轴对全部 18 条竖边做 3 段环切（选中 54 条边），中间一圈现在是 18 条边；"
            "沿 Y 缩 0.5 倍后，仍用 ±1 的归一化 near 选中两翼最外端 4 个中点并撑回。",
            "标准 0.4×0.4×0.56 米倒角束带。",
            "标准镜像双飘带：纵切底边、中点抬高 0.15 米剪出燕尾，弯弧、细分上移、折痕。"
            "飘带拓扑未改，near 锚点与边数契约不变。",
        ],
        result=[
            "控制笼 3×0.3×1.2 米，细分后尺寸与收腰比由章节契约验收。",
            "9 圈支撑线：新增的静止环保持切割时的高度，不影响外圈撑开与内圈收拢的轮廓规则。",
            "拓扑加密后求值外形与原课接近但略有差异；中间环选区由 14 条边变为 18 条边，"
            "near 锚点仍准确落在 z=0 的整圈上。",
            "束带尺寸、居中与倒角不变。",
            "飘带与原课相同：缺口深度约 0.11 米，关于 X=0 对称。",
        ],
    )


def main():
    for name, lesson in variants():
        path = HERE / f"{name}.json"
        path.write_text(json.dumps(lesson, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(name, sum(len(c["steps"]) for c in lesson["chapters"]), "steps")


if __name__ == "__main__":
    main()