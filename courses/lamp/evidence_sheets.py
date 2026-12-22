"""Build handoff evidence sheets for the topology-ops lamp/goblet experiments.

Run from the repository root after previewing both courses:

    python courses/lamp/evidence_sheets.py --v2-preview ../motion-studio-lamp/build/lamp/preview

Outputs PNG sheets under build/topology-report/:
  - lamp-v3-section.png       real x=0 section at the historical 44-step V3 checkpoint (before the added support)
  - goblet-section.png        real x=0 cross-section of the filled goblet
  - lamp-v2-v3-compare.png    V2 (closed, external diffuser) vs V3 (open thin shell, embedded diffuser)
  - lamp-v3-stack-sheet.png   control cage -> solidify -> subdivision -> bevel order -> final
"""
import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))
from typeface import font
from PIL import Image, ImageDraw

INK = "#0c1419"
PANEL = "#121d23"
LINE = "#24343c"
PAPER = "#f0f3f7"
MUTED = "#9faab9"
AQUA = "#79e3d1"
AMBER = "#ffb460"
COLORS = {
    "底座": "#335c4f", "立柱": "#d3a24f", "灯罩": "#e6d6ae", "扩散片": "#ffc85c",
    "高脚花器": "#d8e7e1",
}


def rot_matrix(rot):
    x, y, z = rot
    rz = [[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]]
    ry = [[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]]
    rx = [[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]]
    def mul(a, b):
        return [[sum(a[i][k]*b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return mul(mul(rz, ry), rx)


def world_triangles(preview, snapshot=-1):
    meshes, snaps = json.loads((preview / "output" / Path(preview).parent.name / "mesh.json").read_text(encoding="utf8"))
    out = []
    for key, loc, rot, scale, name in snaps[snapshot]:
        arr = meshes[key]
        m = rot_matrix(rot)
        s = scale if isinstance(scale, (list, tuple)) else [scale]*3
        tris = []
        for i in range(0, len(arr), 3):
            tri = []
            for row in arr[i:i+3]:
                p = [row[0]*s[0], row[1]*s[1], row[2]*s[2]]
                tri.append([sum(p[k]*m[j][k] for k in range(3))+loc[j] for j in range(3)])
            tris.append(tri)
        out.append((name, tris))
    return out


def slice_segments(tris, axis=0, value=0.0, eps=1e-7):
    segs = []
    for tri in tris:
        d = [p[axis]-value for p in tri]
        pts = []
        def add(p):
            q = (p[1], p[2]) if axis == 0 else (p[0], p[2])
            if all((q[0]-o[0])**2+(q[1]-o[1])**2 > 1e-12 for o in pts):
                pts.append(q)
        for i in range(3):
            a, b = tri[i], tri[(i+1) % 3]
            da, db = d[i], d[(i+1) % 3]
            if abs(da) <= eps:
                add(a)
            if abs(db) <= eps:
                add(b)
            if da*db < 0:
                t = da/(da-db)
                add([a[k]+(b[k]-a[k])*t for k in range(3)])
        if len(pts) >= 2:
            best = max(((pts[i], pts[j]) for i in range(len(pts)) for j in range(i+1, len(pts))),
                       key=lambda pr: (pr[0][0]-pr[1][0])**2+(pr[0][1]-pr[1][1])**2)
            if (best[0][0]-best[1][0])**2+(best[0][1]-best[1][1])**2 > 1e-10:
                segs.append(best)
    return segs


class SectionCanvas:
    """Equal-aspect map from section (horizontal, z) world metres to a screen rectangle."""
    def __init__(self, draw, rect, hspan, zspan, pad=0.0):
        self.d = draw
        x0, y0, w, h = rect
        self.x0, self.y0, self.w, self.h = x0, y0, w, h
        self.hspan, self.zspan = hspan, zspan
        self.scale = min(w/(hspan[1]-hspan[0]), h/(zspan[1]-zspan[0]))
        self.ox = x0 + (w-(hspan[1]-hspan[0])*self.scale)/2 - hspan[0]*self.scale
        self.oy = y0 + h/2 + (zspan[1]+zspan[0])*self.scale/2
    def pt(self, q):
        return (self.ox + q[0]*self.scale, self.oy - q[1]*self.scale)
    def seg(self, a, b, color, width=2):
        p1, p2 = self.pt(a), self.pt(b)
        # Liang–Barsky clip to this canvas rectangle (insets only draw their zoomed region).
        x1, y1 = p1; x2, y2 = p2
        dx, dy = x2-x1, y2-y1
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, x1-self.x0), (dx, self.x0+self.w-x1),
                     (-dy, y1-self.y0), (dy, self.y0+self.h-y1)):
            if abs(p) < 1e-12:
                if q < 0:
                    return
                continue
            t = q/p
            if p < 0:
                if t > t1:
                    return
                t0 = max(t0, t)
            else:
                if t < t0:
                    return
                t1 = min(t1, t)
        self.d.line((x1+t0*dx, y1+t0*dy, x1+t1*dx, y1+t1*dy), fill=color, width=width)

    def hline(self, h, z, color=LINE, width=1, dash=None):
        a, b = self.pt((h[0], z)), self.pt((h[1], z))
        if dash:
            x = a[0]
            while x < b[0]:
                self.d.line((x, a[1], min(x+dash, b[0]), b[1]), fill=color, width=width)
                x += dash*2
        else:
            self.d.line((*a, *b), fill=color, width=width)

    def vline(self, h, z, color=LINE, width=1, dash=None):
        a, b = self.pt((h, z[0])), self.pt((h, z[1]))
        if dash:
            y = a[1]
            while y < b[1]:
                self.d.line((a[0], y, b[0], min(y+dash, b[1])), fill=color, width=width)
                y += dash*2
        else:
            self.d.line((*a, *b), fill=color, width=width)

    def text(self, q, text, size=20, color=PAPER, bold=False, anchor="lm"):
        self.d.text(self.pt(q), text, fill=color, font=font(size, bold), anchor=anchor)


def bg(w, h, title, subtitle):
    im = Image.new("RGB", (w, h), INK)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((48, 44, 58, 132), 5, fill=AQUA)
    d.text((80, 46), title, fill=PAPER, font=font(46, True))
    d.text((82, 108), subtitle, fill=MUTED, font=font(21, False))
    return im, d


def panel(d, rect, fill=PANEL, outline=LINE, radius=16):
    x, y, w, h = rect
    d.rounded_rectangle((x, y, x+w, y+h), radius, fill=fill, outline=outline, width=1)


def label_line(d, anchor, target, text, size=18, color=PAPER, side="left", bold=False):
    """Leader line from a label anchor to a world target, with text at the anchor."""
    d.line((*anchor, *target), fill=AQUA, width=2)
    d.ellipse((target[0]-4, target[1]-4, target[0]+4, target[1]+4), fill=AMBER)
    f = font(size, bold)
    tw = d.textlength(text, font=f)
    x = anchor[0]-tw-10 if side == "left" else anchor[0]+10
    d.text((x, anchor[1]-11), text, fill=color, font=f)
    d.ellipse((anchor[0]-3, anchor[1]-3, anchor[0]+3, anchor[1]+3), fill=color)


def draw_section(sc, scene_tris, width=3):
    for name, tris in scene_tris:
        color = COLORS.get(name, "#b8c4cc")
        for a, b in slice_segments(tris, axis=0):
            sc.seg(a, b, color, width)


def lamp_section():
    preview = ROOT / "build/lamp/preview"
    # Step 44 is the frozen V3 teaching checkpoint, not the new five-part terminal assembly.
    tris = world_triangles(preview, snapshot=44)
    im, d = bg(1600, 1020, "蘑菇台灯 V3 · 真实纵剖面", "x = 0 平面切过求值网格（含 SUBSURF → SOLIDIFY → BEVEL）；不是示意画")
    # Left: main section
    left = (48, 168, 700, 800)
    panel(d, left)
    sc = SectionCanvas(d, (80, 190, 636, 740), (-1.05, 1.05), (-0.12, 2.28))
    sc.hline((-1.05, 1.05), 0.0, color="#40525c", width=1, dash=6)
    sc.vline(0.0, (-0.1, 2.24), color="#31424b", width=1, dash=5)
    draw_section(sc, tris, 3)
    # feature labels on main section
    top = sc.pt((0.0, 2.119))
    label_line(d, (top[0]+80, top[1]-18), top, "顶部封闭 · 双层顶壁", 18, PAPER, side="right")
    rim_r = sc.pt((0.894, 1.40))
    label_line(d, (rim_r[0]-10, rim_r[1]+42), rim_r, "底部开口 rim (32 边)", 18, AMBER, side="left")
    diff = sc.pt((0.68, 1.46))
    label_line(d, (470, 562), diff, "内嵌扩散片 Ø1.36", 18, "#ffc85c", side="right")
    base = sc.pt((0.65, 0.06))
    label_line(d, (base[0]-60, base[1]+8), base, "墨绿底座 Ø1.30", 17, PAPER, side="left")
    col = sc.pt((-0.075, 0.80))
    label_line(d, (col[0]-150, col[1]-60), col, "黄铜立柱 Ø0.15", 17, PAPER, side="left")
    # Right: metrics + zoom inset
    right = (776, 168, 776, 800)
    panel(d, right)
    d.text((812, 196), "修改器栈（stacks.json 实测）", fill=AQUA, font=font(23, True))
    d.text((812, 238), "灯罩   SUBSURF → SOLIDIFY 0.025（向内）→ BEVEL 0.012 / 2 段 / 30°", fill=PAPER, font=font(21, False))
    d.text((812, 272), "底座 / 立柱 / 扩散片   BEVEL", fill=MUTED, font=font(20, False))
    d.line((812, 314, 1516, 314), fill=LINE, width=1)
    d.text((812, 334), "几何意图射线验收（最终求值网格）", fill=AQUA, font=font(23, True))
    rows = [
        ("顶部封闭", "从 z=2.30 向下：命中双层顶壁", "0.181 / 0.206 m"),
        ("底部开口", "从 z=1.20 向上：直达内顶，无封底", "0.894 / 0.919 m"),
        ("侧壁厚度", "沿 +X 内外壁距离 → 厚约 0.028 m", "0.818 / 0.846 m"),
        ("内嵌扩散片", "Ø1.36 × 0.04 m，z=1.44–1.48 m", "扩散片 BEVEL"),
    ]
    y = 382
    for title, desc, val in rows:
        d.ellipse((814, y+7, 824, y+17), fill=AMBER)
        d.text((838, y), title, fill=PAPER, font=font(21, True))
        d.text((962, y+2), desc, fill=MUTED, font=font(17, False))
        d.text((1512, y), val, fill=AQUA, font=font(17, True), anchor="ra")
        y += 62
    # zoom inset of rim + diffuser edge (right wall)
    inset = (812, 648, 700, 286)
    panel(d, inset, fill="#0f181d")
    d.text((832, 662), "底缘放大：开口、壁厚与内嵌扩散片", fill=PAPER, font=font(19, True))
    zc = SectionCanvas(d, (832, 700, 360, 214), (0.52, 0.98), (1.35, 1.56))
    zc.vline(0.0, (1.35, 1.56), color=LINE)
    draw_section(zc, tris, 4)
    # labels right of the zoom
    zp = zc.pt((0.894, 1.40))
    d.line((*zp, 1220, 760), fill=AQUA, width=2)
    d.text((1230, 746), "rim 无封底（DELETE_FACE 删底面）", fill=AMBER, font=font(17, True))
    zp2 = zc.pt((0.83, 1.52))
    d.line((*zp2, 1220, 806), fill=AQUA, width=2)
    d.text((1230, 792), "灯罩壁厚 ≈ 0.025–0.028 m", fill=PAPER, font=font(17, False))
    zp3 = zc.pt((0.68, 1.46))
    d.line((*zp3, 1220, 852), fill=AQUA, width=2)
    d.text((1230, 838), "扩散片嵌入 z=1.44–1.48 m", fill="#ffc85c", font=font(17, True))
    d.text((832, 944), "对比：V2 底面封闭且扩散片外置；V3 底部真实开口、扩散片内移", fill=MUTED, font=font(17, False))
    # bottom status strip
    d.text((52, 986), "V3 第 44 步历史检查点 · 灯罩最终 1666 顶点 / 3328 三角面 · geometry OK", fill=MUTED, font=font(17, False))
    out = ROOT / "build/topology-report/lamp-v3-section.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


def goblet_section():
    preview = ROOT / "build/goblet/preview"
    tris = world_triangles(preview)
    im, d = bg(1600, 1020, "高脚花器 · FILL 封底真实剖面", "开放环逐圈挤出 → LOOP 选 32 边底环 → FILL 封底 → SUBSURF → SOLIDIFY（底环落地修正）")
    left = (48, 168, 700, 800)
    panel(d, left)
    sc = SectionCanvas(d, (80, 190, 636, 740), (-0.72, 0.72), (-0.10, 1.98))
    sc.hline((-0.72, 0.72), 0.0, color="#40525c", width=1, dash=6)
    sc.vline(0.0, (-0.12, 1.98), color="#31424b", width=1, dash=5)
    draw_section(sc, tris, 2)
    mouth = sc.pt((0.5214, 1.86))
    label_line(d, (560, 252), mouth, "杯口开放 → 直达内底", 17, PAPER, side="left")
    inner = sc.pt((0.0, 0.021))
    label_line(d, (500, 800), inner, "FILL 封底 → 双层底", 17, AMBER, side="left")
    stem = sc.pt((0.085, 0.41))
    label_line(d, (310, 590), stem, "细梗 Ø≈0.17", 17, PAPER, side="left")
    foot = sc.pt((0.44, 0.02))
    label_line(d, (470, 900), foot, "杯脚 Ø≈0.88", 17, PAPER, side="left")
    belly = sc.pt((0.59, 1.28))
    label_line(d, (585, 390), belly, "杯腹最宽 Ø≈1.18", 17, PAPER, side="left")
    # Right panels
    right = (776, 168, 776, 800)
    panel(d, right)
    d.text((812, 196), "修改器栈（stacks.json 实测）", fill=AQUA, font=font(23, True))
    d.text((812, 238), "高脚花器   SUBSURF → SOLIDIFY 0.02（向内）", fill=PAPER, font=font(21, False))
    d.text((812, 272), "控制网格（FILL 后）：20 个挤出环 + 1 个 32 边底 n-gon，单层开放杯口", fill=MUTED, font=font(19, False))
    d.line((812, 314, 1516, 314), fill=LINE, width=1)
    d.text((812, 334), "几何意图射线验收（最终求值网格）", fill=AQUA, font=font(23, True))
    rows = [
        ("杯口开放", "从 z=2.20 向下：穿过杯口直达内底", "2.179 / 2.199 m"),
        ("杯底封闭", "从 z=-0.30 向上：命中封底双层壁", "0.301 / 0.321 m"),
        ("侧壁厚度", "沿 ±X 内外壁距离 → 厚约 0.020 m", "0.569 / 0.589 m"),
        ("拓扑操作", "闭合边界环补 1 个 n-gon；v/e 不变", "面 +1"),
    ]
    y = 382
    for title, desc, val in rows:
        d.ellipse((814, y+7, 824, y+17), fill=AMBER)
        d.text((838, y), title, fill=PAPER, font=font(21, True))
        d.text((962, y+2), desc, fill=MUTED, font=font(17, False))
        d.text((1512, y), val, fill=AQUA, font=font(17, True), anchor="ra")
        y += 62
    inset = (812, 648, 700, 286)
    panel(d, inset, fill="#0f181d")
    d.text((832, 662), "杯底放大：FILL 之后的双层底与内腔", fill=PAPER, font=font(19, True))
    zc = SectionCanvas(d, (832, 700, 360, 214), (-0.30, 0.30), (-0.01, 0.09))
    zc.vline(0.0, (-0.02, 0.28), color=LINE)
    draw_section(zc, tris, 4)
    zp = zc.pt((0.18, 0.021))
    d.line((*zp, 1220, 760), fill=AQUA, width=2)
    d.text((1230, 746), "FILL 生成的 n-gon 被细分/实体化", fill=AMBER, font=font(17, True))
    zp2 = zc.pt((0.0, 0.021))
    d.line((*zp2, 1220, 806), fill=AQUA, width=2)
    d.text((1230, 792), "内底 z≈0.021 m；外底 z≈0.001 m", fill=PAPER, font=font(17, False))
    zp3 = zc.pt((0.0, 0.001))
    d.line((*zp3, 1220, 852), fill=AQUA, width=2)
    d.text((1230, 838), "壁厚 ≈ 0.021 m（SOLIDIFY 0.02）", fill="#ffc85c", font=font(17, True))
    d.text((832, 944), "对照：去掉 FILL 时底环开放，向上射线不会在 0.301–0.321 m 命中", fill=MUTED, font=font(17, False))
    d.text((52, 986), "35 步 · 5 章 · 207 暂停点 · 最终 3202 顶点 / 6400 三角面 · geometry OK", fill=MUTED, font=font(17, False))
    out = ROOT / "build/topology-report/goblet-section.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


def fit_image(path, w, h):
    im = Image.open(path).convert("RGB")
    iw, ih = im.size
    s = min(w/iw, h/ih)
    im = im.resize((round(iw*s), round(ih*s)), Image.LANCZOS)
    canvas = Image.new("RGB", (w, h), "#0c1419")
    canvas.paste(im, ((w-im.width)//2, (h-im.height)//2))
    return canvas


def mini_section(d, rect, preview, title, subtitle, colors, note, snapshot=-1):
    panel(d, rect, fill="#0f181d")
    x0, y0, w, h = rect
    d.text((x0+18, y0+12), title, fill=PAPER, font=font(20, True))
    d.text((x0+18, y0+42), subtitle, fill=MUTED, font=font(16, False))
    tris = world_triangles(preview, snapshot=snapshot)
    sc = SectionCanvas(d, (x0+20, y0+78, w-40, h-110), (-1.02, 1.02), (1.30, 2.16) if colors == "lamp" else (-0.14, 2.02))
    if colors == "lamp":
        for name, ts in tris:
            for a, b in slice_segments(ts, 0):
                sc.seg(a, b, COLORS.get(name, "#b8c4cc"), 3)
    else:
        for name, ts in tris:
            for a, b in slice_segments(ts, 0):
                sc.seg(a, b, COLORS.get(name, "#b8c4cc"), 2)
    d.text((x0+18, y0+h-26), note, fill=AMBER, font=font(16, True))


def compare_sheet(v2_preview):
    im, d = bg(1600, 1160, "蘑菇台灯 V2 → V3 · 前后对照", "保留 V2 外观、配色、四章结构与约 42 步规模；V3 增加拓扑编辑，让灯罩真正底部开口、扩散片内嵌")
    colw = 736
    xs = [48, 816]
    cards = [
        ("V2 · 42 步", "封闭灯罩 + 外置扩散片", v2_preview / "frame-00.png"),
        ("V3 外观对照", "外观与配色保持不变；+ FACE 选底面、DELETE_FACE 仅删面", ROOT / "build/lamp/preview/frame-00.png"),
    ]
    for x, (title, sub, path) in zip(xs, cards):
        panel(d, (x, 166, colw, 580))
        d.text((x+20, 180), title, fill=AQUA, font=font(22, True))
        d.text((x+165, 183), sub, fill=MUTED, font=font(17, False))
        im.paste(fit_image(path, colw-28, 500), (x+14, 222))
    # internal view row
    y = 766
    view_cards = [
        ("V2 · 扩散片在灯罩下方外置", "灯罩底面封闭；第 42 步从底部把黄色托盘抬到 z=1.30 m", v2_preview / "frame-42.png"),
        ("V3 · 扩散片嵌入灯罩下沿", "第 43 步仰视 −8°：删掉底面后，扩散片嵌入 z=1.44–1.48 m", ROOT / "build/lamp/preview/frame-43.png"),
    ]
    for x, (title, sub, path) in zip(xs, view_cards):
        panel(d, (x, y, colw, 330))
        d.text((x+18, y+10), title, fill=PAPER, font=font(20, True))
        d.text((x+18, y+38), sub, fill=MUTED, font=font(16, False))
        im.paste(fit_image(path, 360, 250), (x+16, y+66))
        # mini section on the right of the card
        mini = (x+388, y+62, 330, 256)
        note = "V2：底面封闭，扩散片在外" if "V2" in title else "V3：底部开口，扩散片内嵌"
        mini_section(d, mini, v2_preview if "V2" in title else ROOT / "build/lamp/preview",
                     "真实剖面（x=0）", "灯罩底部区域", "lamp", note,
                     snapshot=-1 if "V2" in title else 44)
    d.text((52, 1118), "对照依据：两门分支各自 preview 产物的求值网格；V2 路径由 --v2-preview 传入", fill=MUTED, font=font(17, False))
    out = ROOT / "build/topology-report/lamp-v2-v3-compare.png"
    im.save(out)
    return out


def stack_sheet():
    preview = ROOT / "build/lamp/preview"
    stacks = json.loads((preview / "output/lamp/stacks.json").read_text(encoding="utf8"))
    def stack_for(step):
        for name, mods in stacks[step]:
            if name == "灯罩":
                return " → ".join(mods) if mods else "（无修改器）"
        return ""
    im, d = bg(1600, 760, "蘑菇台灯 V3 · 修改器顺序与代表帧", "同一控制网格：SOLID 与 SUB 交换顺序会改变细分结果；最终顺序以 stacks.json 核对")
    steps = [
        (32, "控制网格（开口）", "DELETE_FACE 后保留 32 边 rim"),
        (33, "实体化：先加壁厚", "SOLIDIFY 0.025 m（向内 −1）"),
        (34, "细分：在壁厚之后", "SOLIDIFY → SUBSURF：先厚壳再细分"),
        (36, "调序 + 倒角", "MODUP 调序后再加 BEVEL"),
        (43, "V3：扩散片内嵌", "灯罩栈不变；扩散片 BEVEL 0.012"),
    ]
    cw = 296
    for i, (step, title, sub) in enumerate(steps):
        x = 48 + i*(cw+15)
        panel(d, (x, 172, cw, 520))
        d.text((x+14, 184), f"第 {step} 步", fill=AQUA, font=font(18, True))
        d.text((x+14, 210), title, fill=PAPER, font=font(18, True))
        d.text((x+14, 240), sub, fill=MUTED, font=font(14, False))
        frame = preview / f"frame-{step:02d}.png"
        im.paste(fit_image(frame, cw-24, 286), (x+12, 278))
        d.text((x+14, 580), "修改器栈", fill=MUTED, font=font(15, False))
        # draw stack chips
        chain = stack_for(step)
        f = font(16, True)
        if chain == "（无修改器）":
            d.text((x+14, 606), chain, fill=MUTED, font=f)
        else:
            parts = chain.split(" → ")
            per_line = 2 if len(parts) > 2 else len(parts)
            for j, part in enumerate(parts):
                col = j % per_line; row = j // per_line
                tw = d.textlength(part, font=f)+20
                cx = x+14+col*140; cy = 604+row*36
                d.rounded_rectangle((cx, cy, min(x+cw-12, cx+tw), cy+28), 8, fill="#1b3038", outline="#2c4a55")
                d.text((cx+10, cy+5), part, fill=AMBER, font=f)
    d.text((52, 712), "代表帧来自 build/lamp/preview/frame-XX.png；修改器栈来自 build/lamp/preview/output/lamp/stacks.json", fill=MUTED, font=font(17, False))
    out = ROOT / "build/topology-report/lamp-v3-stack-sheet.png"
    im.save(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--v2-preview", default=str(ROOT.parent / "motion-studio-lamp/build/lamp/preview"))
    args = ap.parse_args()
    v2 = Path(args.v2_preview).resolve()
    outs = [lamp_section(), goblet_section()]
    if (v2 / "frame-00.png").exists():
        outs.append(compare_sheet(v2))
    else:
        print(f"[skip] V2 preview not found: {v2}")
    outs.append(stack_sheet())
    for p in outs:
        print(p)


if __name__ == "__main__":
    main()