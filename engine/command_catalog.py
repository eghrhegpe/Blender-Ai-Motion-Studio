"""Single source of truth for the course DSL command quick reference.

A course is a JSON list of modelling steps (``courses/<id>/<id>.json``).  This
module describes every verb the course compiler understands: syntax, defaults,
operating mode, pitfalls and the step-level ``expect`` fields.  It never runs
Blender and never imports from ``courses/``, ``scripts/`` or ``tools/``.

Consumers:
* ``scripts/command_quickref.py --write`` renders ``docs/COMMAND-QUICKREF.md``.
* ``tests/test_command_quickref.py`` checks that this catalog covers exactly the
  verbs ``engine/scene.py`` accepts and that the recorded markdown matches the
  generator.

When you teach ``engine/scene.py`` a new verb, add its entry here in the same
change; the drift test fails closed otherwise.
"""

MODE_OBJECT = "物体"
MODE_EDIT = "编辑"
MODE_BOTH = "两用"

# Ordered groups used by the rendered quick reference.
GROUPS = ("原语", "变换", "选择与模式", "编辑", "修改器", "材质配色", "材质、对象与视图")

# Author-facing six-topic layer above the finer internal GROUPS.  A group doc is
# loaded only when the author knows which capability family the task needs.
CATEGORIES = (
    {"id": "geometry", "title": "几何建模", "groups": ("原语", "编辑"),
     "when": "从空场景起形、挤出/倒角/环切/桥接等几何编辑"},
    {"id": "materials", "title": "材质编辑", "groups": ("材质配色",),
     "when": "新建材质、设基础色与粗糙度/金属度、指定材质槽"},
    {"id": "selection", "title": "选择与变换", "groups": ("变换", "选择与模式"),
     "when": "选择顶点/边/面，移动旋转缩放与模式切换"},
    {"id": "modifiers", "title": "修改器", "groups": ("修改器",),
     "when": "细分、镜像、阵列、实体化、倒角修改器与应用变换"},
    {"id": "objects", "title": "物体管理", "verbs": ("PICK",),
     "when": "切换活动物体与多物体流程"},
    {"id": "inspection", "title": "检查验收", "verbs": ("WIRE", "TOP", "FRONT"),
     "when": "线框检查、顶视/正视轮廓与验收画面"},
)


def _cmd(name, group, mode, syntax, defaults, note, expect=""):
    return {"name": name, "group": group, "mode": mode, "syntax": syntax,
            "defaults": defaults, "note": note, "expect": expect}


CATALOG = (
    # ---------------------------------------------------------------- 原语
    _cmd("ADD", "原语", MODE_OBJECT, "ADD", "立方体边长 2 m，中心在原点",
         "object 命名；新 2 m 坯体会盖住已有模型，先 G 到旁边加工再移回"),
    _cmd("CYL", "原语", MODE_OBJECT, "CYL", "半径 1、深 2、32 边，中心在原点",
         "步骤 vertices 改边数：非默认时按键补 F9 面板把「顶点数」改成该值；vertices=6 顶点朝 ±Y，X 宽 2R·cos(π/n)"),
    _cmd("TOR", "原语", MODE_OBJECT, "TOR", "主半径 1、次半径 0.25，中心在原点",
         "紧后可接 RAD [半径] 调整次半径（RAD 不能插别的命令）"),
    _cmd("CIRC", "原语", MODE_OBJECT, "CIRC", "半径 1、32 顶点线框圆环；`vertices` 改点数",
         "紧后可接 CRAD；用于线框起形（百褶裙）"),
    _cmd("PLANE", "原语", MODE_OBJECT, "PLANE", "2×2 m 平面，中心在原点",
         "不能作首步；首步必须是 ADD、CYL、TOR 或 CIRC"),
    _cmd("RAD", "原语", MODE_OBJECT, "RAD [半径米]", "不带参数 = 次半径 0.2 m",
         "必须紧跟 TOR（F9 上一步面板）；可带正数半径，如 RAD 0.015 做细管圆环"),
    _cmd("CRAD", "原语", MODE_OBJECT, "CRAD <半径米>", "无（必填，> 0）",
         "紧跟 CIRC（F9 面板）；`vertices` 缺省继承 CIRC"),

    # ---------------------------------------------------------------- 变换
    _cmd("G", "变换", MODE_BOTH, "G <轴> <米>", "轴 X/Y/Z",
         "负值反向；编辑模式只移动当前选区；落地用 G Z 高度/2"),
    _cmd("S", "变换", MODE_BOTH, "S <倍率>  或  S <轴|XY|XZ|YZ> <倍率>", "倍率 > 0",
         "物体等比/沿轴缩放（轴心为原点）；编辑缩放选中点/环；倒角前先 APPLY",
         "selection_world_span_ratio"),
    _cmd("R", "变换", MODE_BOTH, "R <轴> <度>", "轴 X/Y/Z",
         "正负号按右手定则；非原点轴心用顶层 cursor + PIVOT CURSOR"),
    _cmd("D", "变换", MODE_OBJECT, "D <轴> <米>", "默认复制并移动（Shift+D）",
         "linked:true 走 Alt+D 关联复制（共用 mesh）；仅布尔值且只能写在 D 上"),
    _cmd("I", "变换", MODE_EDIT, "I <宽度米>", "无（必填）",
         "内插面：先选中目标面"),
    _cmd("E", "变换", MODE_EDIT, "E <轴> <米>", "无（必填），米值可负",
         "挤出选中面/边；负值向内。按键为 E → Esc → G → 轴 → 值：E 的模态默认锁在面法线上，"
         "紧接着按轴键是解除约束（真机 E,Z,-0.075 得到 -X 75 mm）"),
    _cmd("SOFT", "变换", MODE_EDIT, "SOFT S <轴> <倍率> <半径米>", "无（必填，倍率与半径 > 0）",
         "比例编辑缩放（原生 Smooth 衰减，半径米；O 开启后缩放，滚轮调半径，默认 1.0 m）"),
    _cmd("PG", "变换", MODE_EDIT, "PG <轴> <米> <半径米>", "无（必填，位移非零、半径 > 0）",
         "比例编辑移动（Smooth 衰减，半径米）；先选顶点；O 开启，滚轮调半径"),
    _cmd("PGF", "变换", MODE_EDIT, "PGF <米> <半径米>", "无（必填，位移非零、半径 > 0）",
         "比例编辑法向推挤（Shrink/Fatten，Smooth 衰减，半径米）；先选顶点；O 开启，滚轮调半径"),
    _cmd("PS", "变换", MODE_EDIT, "PS <倍率> <半径米>", "无（必填，> 0）",
         "比例编辑等比缩放（Smooth 衰减，半径米）；O 开启，滚轮调半径"),
    _cmd("PIVOT", "变换", MODE_BOTH, "PIVOT CURSOR|MEDIAN", "默认 MEDIAN（中点）",
         "切换轴心点；CURSOR 以顶层 cursor（默认原点）为轴心，影响旋转与缩放"),
    _cmd("SPIN", "变换", MODE_EDIT, "SPIN <角度°> <段数> <中心X> <中心Y> <中心Z> <轴X|Y|Z>",
         "角度 -360..360 且非零；段数 1..128；中心按物体局部坐标；只扫掠当前选中截面",
         "调用 Blender 原生 Spin；Use Duplicates 与 Auto Merge 关闭，生成连续网格"),
    _cmd("BEND", "变换", MODE_OBJECT, "BEND <轴> <角度>", "轴 X/Y/Z，角度 -360..360 且非零",
         "追加简易变形（SIMPLE_DEFORM / BEND）修改器；可连续叠放"),

    # ---------------------------------------------------------- 选择与模式
    _cmd("TAB", "选择与模式", MODE_OBJECT, "TAB", "—",
         "进入编辑模式；编辑命令必须夹在 TAB 与 EXIT 之间"),
    _cmd("EXIT", "选择与模式", MODE_EDIT, "EXIT", "—",
         "退出编辑回到物体模式；课程结束时不能仍在编辑模式"),
    _cmd("PRE", "选择与模式", MODE_EDIT, "PRE", "—",
         "切到边选择并取消全选"),
    _cmd("VMODE", "选择与模式", MODE_EDIT, "VMODE", "—",
         "切到顶点选择模式"),
    _cmd("ALL", "选择与模式", MODE_EDIT, "ALL", "—",
         "全选当前模式下的元素"),
    _cmd("DESEL", "选择与模式", MODE_EDIT, "DESEL", "—",
         "仅取消全选并保持当前模式"),
    _cmd("CLEAR", "选择与模式", MODE_EDIT, "CLEAR", "—",
         "取消选择，检查布线"),
    _cmd("CHECKER", "选择与模式", MODE_EDIT, "CHECKER [步长]", "默认 2；显式步长 2..32",
         "按极角隔点保留；带步长需完整闭合等分环，F9 改数量/偏移核对相位", "verts"),
    _cmd("VERT", "选择与模式", MODE_EDIT, "VERT（步骤字段 near）", "near 为局部包围盒归一化 [-1,1]",
         "选最近顶点；axis 限定朝向；near 可写多目标数组做 Shift 加选", "verts"),
    _cmd("EDGE", "选择与模式", MODE_EDIT, "EDGE（步骤字段 near 或 where）", "near 为局部包围盒归一化 [-1,1]",
         "最近边；axis 限定平行；near 可写多目标数组", "edges"),
    _cmd("FACE", "选择与模式", MODE_EDIT, "FACE（字段 near / normal / normal_tol）", "normal_tol 0.999",
         "按局部法线 ±X/±Y/±Z 筛面；near 绕开遮挡；normal_tol∈(0,1] 可选曲面侧片"),
    _cmd("BOUNDARY", "选择与模式", MODE_EDIT, "BOUNDARY（步骤字段 near，可选 axis）", "near 为局部包围盒归一化 [-1,1]",
         "从单个选中面切到边选择并选它的边界环；near 指放大位置"),
    _cmd("LOOP", "选择与模式", MODE_EDIT, "LOOP（near 或 where；可选 axis / boundary）", "near 为局部包围盒归一化 [-1,1]",
         "沿边环追踪；where 免坐标：boundary-top/bottom 最高/最低边界、boundary-all 全部边界、open-chains 开放边环链（步骤字段 every 每 N 条取 1）", "edges"),
    _cmd("RING", "选择与模式", MODE_EDIT, "RING", "—",
         "Ctrl+Alt+左键沿纵向选 Edge Ring；步骤 expect.edges", "edges"),
    _cmd("FLOOP", "选择与模式", MODE_EDIT, "FLOOP", "—",
         "Alt+左键选整圈面环；步骤 expect.faces", "faces"),
    _cmd("FADD", "选择与模式", MODE_EDIT, "FADD", "—",
         "Shift+Alt+左键追加相邻面环；步骤 expect.faces", "faces"),

    # ---------------------------------------------------------------- 编辑
    _cmd("CUT", "编辑", MODE_EDIT, "CUT [n]  或 步骤字段 cuts: 1..5", "默认 1 刀居中；CUT n 可 1..6",
         "需 axis + near（种子边，归一化）；一次切多圈；半径/高度按世界坐标", "edges, radius, height"),
    _cmd("BEVEL", "编辑", MODE_EDIT, "BEVEL <宽米> <段数> [VERT]", "0.06 米 / 3 段",
         "单位缩放（先 APPLY）；默认选边 Ctrl+B；VERT 选顶点 Ctrl+Shift+B；段 1..12，宽度须适合邻边"),
    _cmd("SUBDIVIDE", "编辑", MODE_EDIT, "SUBDIVIDE <切割数>", "—",
         "选边，右键细分，F9 切割数 1..32；原生无平滑位移"),
    _cmd("FILL", "编辑", MODE_EDIT, "FILL", "—",
         "把选中单条闭合边界环填成 n-gon；顶点/边数不变、面数+1"),
    _cmd("DELETE_FACE", "编辑", MODE_EDIT, "DELETE_FACE", "—",
         "只删选中面留边环，转边模式选剩余边界环；公共边清理"),
    _cmd("DEL", "编辑", MODE_EDIT, "DEL", "—",
         "删除当前选中面，留下开放口（袖口）"),
    _cmd("BRIDGE", "编辑", MODE_EDIT, "BRIDGE", "—",
         "桥接恰好两组等边数闭合边界环；新增面数=环长；绕序冲突先翻转，再报错"),
    _cmd("DUPE", "编辑", MODE_EDIT, "DUPE", "—",
         "原地复制：Shift+D 后右键取消移动，保留副本"),
    _cmd("SEP", "编辑", MODE_EDIT, "SEP", "—",
         "P → 分离 → 选中项：把选中边拆成新物体，当前物体继续编辑"),
    _cmd("SPLIT", "编辑", MODE_EDIT, "SPLIT", "—",
         "把选中整圈面带分离成新物体（object 命名，默认 裙头）并退出编辑"),
    _cmd("ECREASE", "编辑", MODE_EDIT, "ECREASE [权重 0..1]", "1",
         "Shift+E 给选中边写 crease_edge 折痕"),
    _cmd("VCREASE", "编辑", MODE_EDIT, "VCREASE [权重 0..1]", "1",
         "F3 顶点折痕：给选中点写 crease_vert"),
    _cmd("CREASE", "编辑", MODE_EDIT, "CREASE <权重 0..1>", "无（必填）",
         "边折痕权重（Shift+E），与 ECREASE 同义但必须带参数"),
    _cmd("TS", "编辑", MODE_EDIT, "TS <系数 0..1>", "无（必填）",
         "Shift+Alt+S To Sphere 球形化"),

    # -------------------------------------------------------------- 修改器
    _cmd("SUB", "修改器", MODE_OBJECT, "SUB [1|2|3]", "2",
         "细分曲面修改器（Ctrl+1/2/3）；物体模式"),
    _cmd("SMOOTH", "修改器", MODE_OBJECT, "SMOOTH", "—",
         "右键 → 平滑着色（全部面）；物体模式"),
    _cmd("MIRROR", "修改器", MODE_OBJECT, "MIRROR [X|Y|Z|XY|XZ|YZ|XYZ] [合并阈值]", "默认只开 X、不合并",
         "原生默认合并 0.001 m，不带阈值须取消合并；MIRROR 0.001 开 X 合并；轴集用局部轴+正阈值"),
    _cmd("ARRAY", "修改器", MODE_OBJECT, "ARRAY [RADIAL|SPIRAL] <X|Y|Z> <数量 2..128> <偏移|每级角> [升高]",
         "无（必填）",
         "线性=恒定偏移；RADIAL/SPIRAL=物体偏移(Object Offset)+空物体轴心；APPLY 后才等世界距离"),
    _cmd("ROUND", "修改器", MODE_OBJECT, "ROUND <宽米> <段数>", "0.08 米 / 4 段",
         "倒角修改器，30° 限角；段 1..8"),
    _cmd("SOLIDIFY", "修改器", MODE_OBJECT, "SOLIDIFY [厚度米]", "0.025",
         "实体化：厚度>0、偏移 0、封边；原生偏移默认 -1，须改 0"),
    _cmd("SOLID", "修改器", MODE_OBJECT, "SOLID <厚度米> [偏移]", "偏移默认 -1（与 Blender 原生相同）",
         "实体化（旧写法）；厚度>0；偏移 -1 逆法线、0 居中、+1 顺法线"),
    _cmd("BEVMOD", "修改器", MODE_OBJECT, "BEVMOD <宽米> <段数> <角度>", "无（必填）",
         "倒角：段 1..12、角度 (0,90]；添加后改为参数值（原生 0.1 / 1 段 / 30°）"),
    _cmd("SUBLEVEL", "修改器", MODE_OBJECT, "SUBLEVEL <1|2|3>", "无（必填）",
         "改已有细分曲面修改器的视图层级；物体模式"),
    _cmd("MODUP", "修改器", MODE_OBJECT, "MODUP", "—",
         "把最后一个修改器上移一位（例如细分挪到实体化之前）"),
    _cmd("MODAPPLY", "修改器", MODE_OBJECT, "MODAPPLY", "—",
         "应用当前物体的全部修改器；没有修改器直接报错"),
    _cmd("APPLY", "修改器", MODE_OBJECT, "APPLY", "—",
         "Ctrl+A → 缩放：应用缩放；倒角等修改器前常需要"),

    # ------------------------------------------------ 材质配色（新建/设色/指定）
    _cmd("MATNEW", "材质配色", MODE_BOTH, "MATNEW <槽号|材质名>", "槽号或 materials[].name 必填",
         "材质属性→新建→命名 materials[槽号].name；两用；配 MATCOLOR/MATPROP 设色、MAT 指定"),
    _cmd("MATCOLOR", "材质配色", MODE_BOTH, "MATCOLOR <槽号|材质名>", "槽号或 materials[].name 必填",
         "点「基础色」→Hex `#RRGGBB`（materials[槽号].color 换算）→确认；两用；导出写 Principled 基础色"),
    _cmd("MATPROP", "材质配色", MODE_BOTH, "MATPROP <槽号|材质名>", "槽号或材质名必填；对应材质需含 roughness、metallic（0..1）",
         "点粗糙度/金属度数值框并输入→确认；两用；导出写 Principled 对应参数"),
    _cmd("MAT", "材质配色", MODE_BOTH, "MAT <槽号|材质名>", "槽号从 0 起或写稳定材质名（最多 8）",
         "给选中对象/面指定材质槽"),
    _cmd("LINKMAT", "材质配色", MODE_OBJECT, "LINKMAT [槽号|材质名]", "默认槽 1",
         "Ctrl+L：先选目标再 Shift 加选源（活动物体槽复制给目标）；引擎把当前物体全部面指定到槽 k"),

    # ------------------------------------------------------ 材质、对象与视图
    _cmd("PICK", "材质、对象与视图", MODE_OBJECT, "PICK <物体名>", "无（必填）",
         "物体模式切换活动物体；后续步骤作用于它"),
    _cmd("WIRE", "材质、对象与视图", MODE_OBJECT, "WIRE", "—",
         "Shift+Alt+Z 叠加线框检查"),
    _cmd("TOP", "材质、对象与视图", MODE_BOTH, "TOP", "—",
         "小键盘 . + 7：聚焦并切顶视图；不写 view 时默认 view:[0,90]（俯视）"),
    _cmd("FRONT", "材质、对象与视图", MODE_BOTH, "FRONT", "—",
         "小键盘 1：切正视图检查轮廓；不写 view 时默认 view:[0,0]（正视）"),
)

BY_NAME = {row["name"]: row for row in CATALOG}


def names():
    """Return catalog command names in catalog order."""
    return tuple(row["name"] for row in CATALOG)


def grouped():
    """Yield (group, rows) in GROUPS order."""
    for group in GROUPS:
        yield group, tuple(row for row in CATALOG if row["group"] == group)

def category_rows(category_id):
    """Catalog rows belonging to one author-facing CATEGORIES entry, in catalog order."""
    spec = next((item for item in CATEGORIES if item["id"] == category_id), None)
    if spec is None:
        raise KeyError(category_id)
    groups = set(spec.get("groups", ()))
    verbs = set(spec.get("verbs", ()))
    return tuple(row for row in CATALOG if row["group"] in groups or row["name"] in verbs)


def category_of(verb):
    """Return the CATEGORIES entry that owns ``verb`` (or None)."""
    for item in CATEGORIES:
        if any(row["name"] == verb for row in category_rows(item["id"])):
            return item
    return None
