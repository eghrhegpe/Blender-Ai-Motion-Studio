"""Plan a complete bow lesson from a declarative target (no operation steps in the target).

`composite_target.json` describes only *what* the bow should be:

  * per-side wing span, height, active support rings and static support rings
  * one static ring may carry a local thickness scale (independent curvature control)
  * band dimensions and two independently built ribbons
  * one rigid placement: rotate about a non-origin 3D cursor pivot, then translate

This planner derives every command, normalised `near` anchor, edge-count expectation
and the final local-frame pose from that target.  Shape outcomes (size / centre /
waist / notch / ray hits) are reviewed and frozen in `composite_contracts.json`;
they are never derived from a fresh export by this script.
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from make_variants import RibbonSpec, ribbon_steps  # noqa: E402

TARGET_PATH = HERE / "composite_target.json"
CONTRACTS_PATH = HERE / "composite_contracts.json"
LESSON_PATH = HERE / "bow_composite.json"
AXES = "XYZ"


def f(x):
    return f"{round(float(x), 4):g}"


def rotation(axis, degrees):
    """Blender/right-handed rotation matrix about a global axis (matches film.matrix)."""
    a = math.radians(float(degrees))
    c, s = math.cos(a), math.sin(a)
    if axis == "X":
        return [[1, 0, 0], [0, c, -s], [0, s, c]]
    if axis == "Y":
        return [[c, 0, s], [0, 1, 0], [-s, 0, c]]
    if axis == "Z":
        return [[c, -s, 0], [s, c, 0], [0, 0, 1]]
    raise ValueError("rotation axis must be X, Y or Z")


def mat_vec(m, v):
    return [sum(m[i][j] * v[j] for j in range(3)) for i in range(3)]


def pose_frame(target):
    """World origin + local axes after rotating about the cursor pivot and translating."""
    placement = target.get("placement", {})
    rotate = placement.get("rotate", {"axis": "Y", "angle": 0, "pivot": [0, 0, 0]})
    axis = rotate.get("axis", "Y")
    angle = float(rotate.get("angle", 0))
    pivot = [float(x) for x in rotate.get("pivot", [0, 0, 0])]
    translate = [float(x) for x in placement.get("translate", [0, 0, 0])]
    if len(pivot) != 3 or len(translate) != 3:
        raise ValueError("pivot and translate need three coordinates")
    r = rotation(axis, angle)
    rp = mat_vec(r, pivot)
    origin = [pivot[i] - rp[i] + translate[i] for i in range(3)]
    axes = [mat_vec(r, [1 if i == j else 0 for j in range(3)]) for i in range(3)]
    return {
        "axis": axis, "angle": angle, "pivot": pivot, "translate": translate,
        "origin": origin, "axes": axes,
    }


def cursor_steps(pivot, title):
    """Cancel Blender's cursor placement for ADD/PLANE so canonical geometry starts at 0."""
    steps = []
    labels = {"X": "X", "Y": "Y", "Z": "Z"}
    for i, key in enumerate(AXES):
        if abs(pivot[i]) > 1e-12:
            steps.append({"cmd": f"G {labels[key]} {f(-pivot[i])}",
                          "title": f"抵消游标偏移：{title} {labels[key]}"})
    return steps


def ring_chapter(target):
    """Derive the per-side support-ring block (chapter 2) from the target."""
    wing = target["wing"]
    left, right = wing["left"], wing["right"]
    ws = float(wing["waist_scale"])
    l_span, r_span = float(left["span"]), float(right["span"])
    l_h, r_h = float(left["half_height"]), float(right["half_height"])
    hh = max(l_h, r_h)
    half = (l_span + r_span) / 2
    mid = (r_span - l_span) / 2
    waist_top = hh * ws

    def nx(x):
        return round((x - mid) / half, 4)

    def nz(z):
        return round(z / hh, 4)

    columns = 2 + 1 + sum(len(side["supports"]) + len(side["static_rings"])
                          for side in (left, right))
    ch1 = [{"cmd": "TAB", "title": "进入编辑模式"}, {"cmd": "PRE", "title": "切换到边选择"}]
    side_specs = ((right, "右翼", r_span, r_h, 1), (left, "左翼", l_span, l_h, -1))

    def ring_top_z(h_side, frac):
        return waist_top + frac * (h_side - waist_top)

    # A midpoint loop cut can only land on dyadic fractions of the current edge
    # segment.  Simulate the splits per wing and order cuts coarse-to-fine; reject a
    # target whose requested ring cannot be reached without adding an unwanted cut.
    pending = [(name, side, span, h_side, sign, ring)
               for side, name, span, h_side, sign in side_specs
               for ring in side["supports"] + side["static_rings"]]
    segments = {name: [(0.0, 1.0)] for _, name, *_ in side_specs}
    ordered = []
    while pending:
        progressed = False
        for item in list(pending):
            name, _spec, _span, _h, _sign, ring = item
            frac = float(ring["frac"])
            for i, (a, b) in enumerate(segments[name]):
                if abs((a + b) / 2 - frac) < 1e-9:
                    ordered.append(item)
                    pending.remove(item)
                    segments[name][i:i + 1] = [(a, frac), (frac, b)]
                    progressed = True
                    break
            if progressed:
                break
        if not progressed:
            raise ValueError("target support rings are not reachable by midpoint loop cuts: "
                             + ", ".join(f"{name}@{ring['frac']}" for name, _spec, *_rest, ring in pending))
    for name, side, span, h_side, sign, ring in ordered:
        frac = float(ring["frac"])
        label = ring.get("name", "支撑线")
        ch1.append({
            "cmd": "CUT", "title": f"{name}{label}",
            "near": [nx(sign * frac * span), -1, nz(ring_top_z(h_side, frac))],
            "expect": {"edges": 4},
        })
    for spec, name, span, h_side, sign in side_specs:
        for ring in spec["supports"]:
            frac, push = float(ring["frac"]), float(ring["push"])
            delta = sign * (push - frac) * span
            ch1 += [
                {"cmd": "LOOP", "title": f"选中{name}{ring.get('name', '支撑线')}",
                 "near": [nx(sign * frac * span), -1, 0], "expect": {"edges": 4}},
                {"cmd": f"G X {f(delta)}", "title": "撑开" if push > frac else "内收"},
            ]
        for ring in spec["static_rings"]:
            frac = float(ring["frac"])
            scale = ring.get("thickness_scale")
            ch1 += [
                {"cmd": "LOOP", "title": f"选中{name}{ring.get('name', '静止支撑环')}",
                 "near": [nx(sign * frac * span), -1, 0], "expect": {"edges": 4}},
            ]
            if scale is not None and abs(float(scale) - 1.0) > 1e-9:
                ch1.append({"cmd": f"S Y {f(scale)}",
                            "title": f"{name}局部增厚（只改这一圈厚度）"})
    ch1.append({"cmd": "EXIT", "title": "返回物体模式"})
    return ch1, columns, waist_top


def ribbon_chapter(target):
    """Derive the asymmetric ribbon block (prefix of chapter 5) from the target."""
    pivot = [float(x) for x in target.get("placement", {}).get("rotate", {}).get("pivot", [0, 0, 0])]
    ribbons = []
    for entry in target["ribbons"]:
        spec = RibbonSpec(
            name=entry["name"], x0=float(entry["x0"]), z0=float(entry.get("z0", -0.25)),
            width=float(entry["width"]),
            y=float(entry["y"]), segments=[tuple(p) for p in entry["segments"]],
            bottom_scale=float(entry["bottom_scale"]), notch=float(entry["notch"]),
            bend_row=int(entry["bend_row"]), bend_y=float(entry["bend_y"]),
            mirror=False,
        )
        steps = ribbon_steps(spec)
        # PLANE is created at the (non-origin) cursor: move the object back to 0 first.
        steps = steps[:1] + cursor_steps(pivot, spec.name) + steps[1:]
        ribbons += steps
    return ribbons


def placement_chapter(target, names=None):
    """Derive the rigid placement suffix (chapter 5) from the target placement."""
    rotate = target["placement"]["rotate"]
    translate = target["placement"]["translate"]
    if names is None:
        names = ["蝴蝶结", "束带"] + [entry["name"] for entry in target["ribbons"]]
    placement_steps = [{"cmd": "PIVOT CURSOR", "title": "变换轴心切到非原点 3D 游标"}]
    for name in names:
        placement_steps.append({"cmd": f"PICK {name}", "title": f"选中{name}并设为活动物体"})
        placement_steps.append({"cmd": f"R {rotate['axis']} {f(rotate['angle'])}",
                                "title": f"绕游标轴心旋转 {rotate['axis']} {f(rotate['angle'])}°"})
        for i, axis in enumerate(AXES):
            if abs(float(translate[i])) > 1e-12:
                placement_steps.append({"cmd": f"G {axis} {f(translate[i])}",
                                        "title": f"整体沿 {axis} 平移"})
    placement_steps.append({"cmd": "PIVOT MEDIAN", "title": "变换轴心恢复中点"})
    return placement_steps


def plan(target, contracts=None):
    wing = target["wing"]
    left, right = wing["left"], wing["right"]
    ws = float(wing["waist_scale"])
    ht = float(wing["half_thickness"])
    fold_scale = float(wing["fold_scale"])
    fold_radius = float(wing["fold_radius"])
    l_span, r_span = float(left["span"]), float(right["span"])
    l_h, r_h = float(left["half_height"]), float(right["half_height"])
    hh = max(l_h, r_h)
    half = (l_span + r_span) / 2
    mid = (r_span - l_span) / 2
    pivot = [float(x) for x in target.get("placement", {}).get("rotate", {}).get("pivot", [0, 0, 0])]
    placement = pose_frame(target)

    def nx(x):
        return round((x - mid) / half, 4)

    def nz(z):
        return round(z / hh, 4)

    waist_near_x = nx(0.0)
    waist_top = hh * ws

    # ---- Chapter 0: cage + waist + unequal wing spans/heights -------------------------
    # Start from a symmetric cage whose half-width equals the longer wing.  That keeps
    # the waist (x=0) at the midpoint where Blender's loop cut lands.  Each shorter wing
    # is then pulled in by moving its four outer corner vertices; lower wings are scaled
    # down the same way.  All near hints are resolved against the current bbox.
    base_span = max(l_span, r_span)
    ch0 = [
        {"cmd": "ADD", "title": "添加立方体", "object": "蝴蝶结"},
        *cursor_steps(pivot, "蝴蝶结"),
        {"cmd": "TAB", "title": "进入编辑模式"},
        {"cmd": "ALL", "title": "全选顶点"},
        {"cmd": f"S Y {f(ht)}", "title": "压薄厚度"},
        {"cmd": f"S Z {f(hh)}", "title": "压低高度"},
        {"cmd": f"S X {f(base_span)}", "title": "按最长翼拉出对称控制笼"},
        {"cmd": "PRE", "title": "切换到边选择"},
        {"cmd": "CUT", "title": "收腰位置环切一圈", "axis": "X",
         "near": [0, -1, 1], "expect": {"edges": 4}},
        {"cmd": f"S Z {f(ws)}", "title": "中间收腰",
         "expect": {"selection_world_span_ratio": {"Y": 1.0, "Z": ws}}},
    ]
    for spec, name, span, h_side, sign in ((left, "左翼", l_span, l_h, -1),
                                             (right, "右翼", r_span, r_h, 1)):
        if abs(span - base_span) > 1e-9:
            shift = sign * (span - base_span)
            ch0 += [
                {"cmd": "VERT", "title": f"选中{name}外端四角",
                 "near": [[sign, -1, -1], [sign, -1, 1], [sign, 1, -1], [sign, 1, 1]],
                 "expect": {"verts": 4}},
                {"cmd": f"G X {f(shift)}", "title": f"把{name}跨度收到 {f(span)} 米"},
            ]
    for spec, name, span, h_side, sign in ((left, "左翼", l_span, l_h, -1),
                                             (right, "右翼", r_span, r_h, 1)):
        ratio = h_side / hh
        if abs(ratio - 1.0) > 1e-9:
            ch0 += [
                {"cmd": "VERT", "title": f"选中{name}外端四角",
                 "near": [[sign, -1, -1], [sign, -1, 1], [sign, 1, -1], [sign, 1, 1]],
                 "expect": {"verts": 4}},
                {"cmd": f"S Z {f(ratio)}", "title": f"调整{name}高度到 {f(h_side)} 米"},
            ]
    ch0 += [
        {"cmd": "EXIT", "title": "返回物体模式"},
        {"cmd": "SUB 2", "title": "二级细分"},
        {"cmd": "SMOOTH", "title": "平滑着色"},
    ]

    # ---- Chapter 1: per-side support rings + local thickness control ------------------
    ch1, columns, waist_top = ring_chapter(target)

    # ---- Chapter 2: transverse rings + fold + end relief ------------------------------
    probe_x = nx(0.1 * half)
    ch2 = [
        {"cmd": "TAB", "title": "进入编辑模式"},
        {"cmd": "PRE", "title": "切换到边选择"},
        {"cmd": "CUT", "title": "横向环切 3 圈", "axis": "Z", "cuts": 3,
         "expect": {"edges": 6 * columns}},
        {"cmd": "LOOP", "title": "选中中间一圈", "near": [probe_x, -1, 0],
         "expect": {"edges": 2 * columns}},
        {"cmd": "S Y 0.5", "title": "压出凹槽"},
        {"cmd": "VERT", "title": "选中两端中点",
         "near": [[1, -1, 0], [1, 1, 0], [-1, -1, 0], [-1, 1, 0]], "expect": {"verts": 4}},
        {"cmd": f"SOFT S Y {f(fold_scale)} {f(fold_radius)}", "title": "比例编辑撑回两端"},
        {"cmd": "EXIT", "title": "返回物体模式"},
    ]

    # ---- Chapter 3: band --------------------------------------------------------------
    band = target["band"]
    bx = float(band["size"][0]) / 2
    by = float(band["size"][1]) / 2
    bz = float(band["size"][2]) / 2
    ch3 = [
        {"cmd": "ADD", "title": "添加束带立方体", "object": "束带"},
        *cursor_steps(pivot, "束带"),
        {"cmd": f"S X {f(bx)}", "title": "束带宽度"},
        {"cmd": f"S Y {f(by)}", "title": "包住前后"},
        {"cmd": f"S Z {f(bz)}", "title": "束带高度"},
        {"cmd": "APPLY", "title": "应用缩放"},
        {"cmd": f"ROUND {f(band['bevel_width'])} {int(band['bevel_segments'])}",
         "title": "倒角修改器"},
        {"cmd": "SMOOTH", "title": "平滑着色"},
    ]

    # ---- Chapter 4: asymmetric ribbons + rigid placement ------------------------------
    ch4 = ribbon_chapter(target) + placement_chapter(target)

    lesson = {
        "title": target.get("title", "蝴蝶结 · 复合结构目标"),
        "number": "03",
        "subtitle": target.get("subtitle", ""),
        "closing": target.get("closing", ""),
        "summary": target.get("summary", ""),
        "cursor": pivot,
        "color": [0.3, 0.55, 0.78],
        "material": "fabric",
        "view": [26, 20],
        "hero": [15, 45, 22],
        "chapters": [
            {"title": "压出长方形并收腰", "prep": f"控制笼覆盖 x∈[-{f(l_span)}, {f(r_span)}]：左翼半高 {f(l_h)} 米、右翼半高 {f(r_h)} 米；在 x=0 收腰到 {f(ws * 100)}%。",
             "result": "左右翼跨度与高度不同，收腰位置仍在局部原点。", "steps": ch0},
            {"title": "加支撑线", "prep": f"左右翼各切自己的支撑环并推到各自半展比例；左翼多一条静止环和一条局部增厚环，共 {columns} 列。",
             "result": "支撑环按翼独立布置；局部增厚环只改变该圈前后厚度，不改变 X/Z 轮廓。", "steps": ch1},
            {"title": "压出褶皱", "prep": f"横向环切 3 圈（选中 {6 * columns} 条边），中间一圈压凹槽，外端比例编辑半径 {f(fold_radius)} 米。",
             "result": "列数契约随支撑环数量自动更新，选区仍按归一化 near 归位。", "steps": ch2},
            {"title": "束带", "prep": f"束带 {f(band['size'][0])}×{f(band['size'][1])}×{f(band['size'][2])} 米，居局部收腰处。",
             "result": "束带与收腰保持同一局部坐标原点。", "steps": ch3},
            {"title": "飘带与整体变换", "prep": "左右飘带分别按各自行模型生成；最后所有物体绕非原点游标旋转并平移。",
             "result": "四个物体共享同一刚体变换；世界坐标由目标帧契约校验。", "steps": ch4},
        ],
    }

    if contracts:
        chapters = contracts.get("chapters", {})
        for idx, expect in chapters.items():
            spec = json.loads(json.dumps(expect))
            if int(idx) == 4:
                for obj in spec.values():
                    obj["frame"] = {"origin": [round(v, 6) for v in placement["origin"]],
                                    "axes": [[round(v, 6) for v in row] for row in placement["axes"]]}
            lesson["chapters"][int(idx)]["expect"] = spec
    return lesson


def load_target(path=TARGET_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_contracts(path=CONTRACTS_PATH):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def generated(target_path=TARGET_PATH, contracts_path=CONTRACTS_PATH):
    target = load_target(target_path)
    return target.get("name", "bow_composite"), plan(target, load_contracts(contracts_path))


def main():
    target = load_target()
    name = target.get("name", "bow_composite")
    out = HERE / f"{name}.json"
    lesson = plan(target, load_contracts())
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(name, sum(len(c["steps"]) for c in lesson["chapters"]), "steps; frame origin",
          [round(v, 4) for v in pose_frame(target)["origin"]])


if __name__ == "__main__":
    main()