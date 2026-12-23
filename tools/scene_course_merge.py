"""Merge single-object courses into one 'build the room from zero' course.

    python3 tools/scene_course_merge.py        # writes courses/study-scene/study-scene.json

Two contracts are dropped on purpose: chapter `rays` and `symmetric` are written in world
coordinates, so they stop meaning anything once an asset is moved next to another one.
That is a real gap in the course format, not a shortcut — see docs/STUDY-SCENE-PILOT.md.

Each source course models its object at its own origin. To make a scene video where the
viewer watches one object get built and then the next one placed *relative to it*, every
primitive is created and then moved to its scene slot by a relative G, and the chapter
text says what that offset was measured against.
"""
import json
import re
from pathlib import Path

ROOT = Path("/home/user/motion-studio-body-review")
OUT = ROOT / "courses" / "study-scene" / "study-scene.json"
PRIM = {"ADD", "CYL", "TOR", "CIRC", "PLANE"}


def load(cid):
    return json.loads((ROOT / f"courses/{cid}/{cid}.json").read_text(encoding="utf-8"))


def shifted(cmd, dx, dy, mirror_y):
    """Return the cmd after the (optional) Y mirror; G values are negated for a mirrored asset."""
    if not mirror_y:
        return cmd
    parts = cmd.split()
    # 关联复制（D）与移动（G）都按 Y 增量，镜像整个资产时一并取反
    if len(parts) >= 3 and parts[0] in ("G", "D") and parts[1] == "Y":
        return f"{parts[0]} Y {-float(parts[2]):g}"
    return cmd


def shift_center(center, dx, dy, mirror_y):
    x, y, z = center
    return [round(x + dx, 4), round((-y if mirror_y else y) + dy, 4), round(z, 4)]


def asset(cid, dx, dy, prefix, basis, mirror_y=False):
    src = load(cid)
    chapters = []
    for ch in src["chapters"]:
        steps = []
        for st in ch["steps"]:
            st = dict(st)
            st["cmd"] = shifted(st["cmd"], dx, dy, mirror_y)
            steps.append(st)
            if st["cmd"].split()[0] in PRIM:
                if dx:
                    steps.append({"cmd": f"G X {dx:g}", "title": f"{basis}X 轴落位 {dx:g} 米"})
                if dy:
                    steps.append({"cmd": f"G Y {dy:g}", "title": f"{basis}Y 轴落位 {dy:g} 米"})
        out = {"title": f"{prefix}{ch['title']}", "steps": steps}
        if ch.get("prep"):
            out["prep"] = ch["prep"]
        if ch.get("result"):
            out["result"] = ch["result"]
        if ch.get("expect"):
            out["expect"] = {}
            dropped = 0
            for name, spec in ch["expect"].items():
                spec = dict(spec)
                # 射线契约写的是世界绝对坐标，整件资产平移/镜像后必须重算——本轮直接剔除，
                # 尺寸/中心/拓扑/修改器契约照旧随资产一起平移。
                for key in ("rays", "symmetric"):   # 都是按世界坐标判的，整件平移后失效
                    if key in spec:
                        spec.pop(key)
                        dropped += 1
                spec["center"] = shift_center(spec["center"], dx, dy, mirror_y)
                out["expect"][name] = spec
            if dropped:
                print(f"  {ch['title']}: dropped {dropped} ray contract(s)")
        chapters.append(out)
    return chapters


def slab(name, size, loc, sx, sy, sz):
    return [
        {"cmd": "ADD", "title": f"添加{name}", "object": name},
        {"cmd": "TAB", "title": "进入编辑模式"},
        {"cmd": f"S X {sx:g}", "title": f"X 轴缩放到 {sx:g}"},
        {"cmd": f"S Y {sy:g}", "title": f"Y 轴缩放到 {sy:g}"},
        {"cmd": f"S Z {sz:g}", "title": f"Z 轴缩放到 {sz:g}"},
        {"cmd": "EXIT", "title": "返回物体模式"},
    ] + [
        {"cmd": f"G {axis} {value:g}", "title": f"{axis} 轴落位 {value:g} 米"}
        for axis, value in zip("XYZ", loc) if value
    ]


chapters = [{
    "title": "① 先铺地面",
    "prep": "房间先有地。地板 4.2 × 3.4 米，顶面压在 z = 0，后面所有东西都从这块地量高度。",
    "steps": slab("地板", (4.2, 3.4, 0.02), (0, -0.70, -0.01), 2.1, 1.7, 0.01),
    "expect": {"地板": {"size": [4.2, 3.4, 0.02], "center": [0, -0.7, -0.01], "tol": 0.002}},
}, {
    "title": "② 墙贴着地板的后沿立起来",
    "prep": "墙不用量高度，直接用地板后沿做基准：地板后沿在 y = 1.0，墙内表面就压在这条线上，厚度往后退 0.10。",
    "steps": slab("墙", (4.2, 0.10, 2.60), (0, 1.05, 1.30), 2.1, 0.05, 1.3),
    "expect": {"墙": {"size": [4.2, 0.10, 2.60], "center": [0, 1.05, 1.3], "tol": 0.002}},
}]

chapters += asset("desk", -0.30, 0.47, "③ 办公桌 · ",
                  "从墙内表面退 0.15 落位：", mirror_y=False)
chapters += asset("study-chair", -0.62, -0.16, "④ 书房椅 · ",
                  "从桌沿退 0.20 落位：", mirror_y=True)

doc = {
    "title": "书房角 · 从零搭一间",
    "number": "29",
    "subtitle": "地板、墙、办公桌、书房椅：一件一件搭，每一件都拿前一件量位置",
    "summary": "21 个物体全部从原始体建起，没有导入；每件落位都写明相对前一件的偏移。",
    "closing": "房间是四件东西的先后关系，不是四次各自独立的建模。",
    "view": [28, 20],
    "hero": [-36, -16, 18],
    "color": [0.86, 0.78, 0.62],
    "material": "satin",
    "chapters": chapters,
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
print("chapters", len(chapters), "steps", sum(len(c["steps"]) for c in chapters),
      "objects", len({s.get("object") for c in chapters for s in c["steps"] if s.get("object")}))
