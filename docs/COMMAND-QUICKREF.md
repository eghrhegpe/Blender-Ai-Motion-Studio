# 命令速查表（写课用）

[项目首页](../README.md) · [一轮通过的写课要点](FIRST-PASS.md) · [命令参考](COMMANDS.md) · [文档索引](INDEX.md)

> 当前事实源 · 由统一契约 `python3 scripts/doc_contract.py --write`（底层 `scripts/command_quickref.py`）从 `engine/command_catalog.py` 生成，勿手改。
> 本页覆盖引擎全部 67 个动词；写课前读[写课要点](FIRST-PASS.md)、本页和一门最接近的课程源就够，字段全表、历史案例与多步示例见 [COMMANDS.md](COMMANDS.md)。

## 通用口径

- 每步必需 `cmd` 与 `title`；可选 `object`（命名新物体）、`hints`（条数等于按键行数）、`narration`、`view`（`[方位角,俯角]`，如俯视 `[0,90]`、正视 `[0,0]`）、`expect`（见各命令末列）。
- 选择器 `near` 一律是当前网格局部包围盒归一化坐标 `[-1,1]`（最小 / 居中 / 最大 = -1 / 0 / 1）；`VERT` / `EDGE` / `FACE` 的 `near` 可写多目标数组做 Shift 加选。
- 编辑命令夹在 `TAB` 与 `EXIT` 之间；`G` / `S` / `R` / `TOP` / `FRONT` / `MAT` / `PIVOT` 两种模式都可用；其余模式看下表。
- 顶层可选：`cursor`（初始 3D 游标，默认原点）、`materials`（≤8 个 `{name,color}`）、`colors`、`view`、`hero`、`color`、`material`（`satin` / `glaze` / `fabric`）、`number`（课程编号字符串）、`subtitle` / `closing` / `summary`（片头片尾文字）。
- 章节级 `expect` 以物体名为键校验求值网格：`size`、`center`、`tol`（默认 0.01 m）、`frame`（先投影到局部正交系，用于旋转后的物体）、`symmetric`（默认误差 0.005 m）、`waist`、`notch`、`modifiers`、`rays`、`topology`、`form`（完整字段与样例见 [COMMANDS.md](COMMANDS.md)）。 旋转 45° 的方块 `size` 会按世界轴包围盒变大，先用 `frame` 或在 `size` 里写包围盒值；`CYL` 的 `vertices` 多边形（如六边形）也按世界轴写 `size`。
- `catalog-entry.json`（`studio.py new` 生成）：`category` 取 `courses/catalog.json` 的类别 id；`status` 取 `formal` / `baseline` / `experiment`；`hidden: true` 表示不在公开站点展示。

## 原语

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `ADD` | 物体 | `ADD`；立方体边长 2 m，中心在原点 | object 字段命名物体；新 ADD 的 2 m 坯体会盖住已有模型，先 G 移到旁边加工再移回 | — | desk, chair |
| `CYL` | 物体 | `CYL`；半径 1、深 2、32 边，中心在原点 | 步骤字段 vertices 可改边数（非默认边数不自动演示 F9）；vertices=6 时顶点朝 ±Y，X 向宽 2R·cos(π/n) | — | lamp, umbrella |
| `TOR` | 物体 | `TOR`；主半径 1、次半径 0.25，中心在原点 | 紧后可接 RAD [半径] 调整次半径（RAD 不能插别的命令） | — | cup, umbrella |
| `CIRC` | 物体 | `CIRC`；半径 1、32 顶点的无面线框圆环 | 紧后可接 CRAD；用于线框起形（百褶裙） | — | goblet, paired-support |
| `PLANE` | 物体 | `PLANE`；2×2 m 平面，中心在原点 | 不能作首步；首步必须是 ADD、CYL、TOR 或 CIRC | — | bow, cable-tray |
| `RAD` | 物体 | `RAD [半径米]`；不带参数 = 次半径 0.2 m | 必须紧跟 TOR（F9 上一步面板）；可带正数半径，如 RAD 0.015 做细管圆环 | — | cup |
| `CRAD` | 物体 | `CRAD <半径米>`；无（必填，> 0） | 必须紧跟 CIRC（F9 上一步面板） | — | paired-support, skirt |

## 变换

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `G` | 两用 | `G <轴> <米>`；轴 X/Y/Z | 负值反向；编辑模式只移动当前选区；落地用 G Z 高度/2 | — | tshirt-b2, tshirt-b |
| `S` | 两用 | `S <倍率>  或  S <轴\|XY\|XZ\|YZ> <倍率>`；倍率 > 0 | 物体模式等比/沿轴缩放（轴心为物体原点）；编辑模式缩放选中顶点/环；倒角前先 APPLY | selection_world_span_ratio | desk, goblet_cavity |
| `R` | 两用 | `R <轴> <度>`；轴 X/Y/Z | 正负号按右手定则；非原点轴心用顶层 cursor + PIVOT CURSOR | — | mug, fan-linked |
| `D` | 物体 | `D <轴> <米>`；默认复制并移动（Shift+D） | 步骤字段 linked:true 走 Alt+D 关联复制（共用 mesh 数据）；linked 只允许布尔值且只能写在 D 上 | — | louver-copy, fan-linked |
| `I` | 编辑 | `I <宽度米>`；无（必填） | 内插面：先选中目标面 | — | desk, nightstand |
| `E` | 编辑 | `E <轴> <米>`；无（必填），米值可负 | 挤出选中面/边；负值向内 | — | goblet, mug |
| `SOFT` | 编辑 | `SOFT S <轴> <倍率> <半径米>`；无（必填，倍率与半径 > 0） | 比例编辑缩放（SMOOTH 衰减）；示例见 bow 撑回两端 | — | bow |
| `PG` | 编辑 | `PG <轴> <米> <半径米>`；无（必填，位移非零、半径 > 0） | 比例编辑移动；需要先选中顶点 | — | skirt |
| `PS` | 编辑 | `PS <倍率> <半径米>`；无（必填，> 0） | 比例编辑等比缩放（保留比例编辑开关） | — | — |
| `PIVOT` | 两用 | `PIVOT CURSOR\|MEDIAN`；默认 MEDIAN（中点） | 切换轴心点；CURSOR 以顶层 cursor（默认原点）为轴心，影响旋转与缩放 | — | dual-axis-lamp, fan-linked |
| `BEND` | 物体 | `BEND <轴> <角度>`；轴 X/Y/Z，角度 -360..360 且非零 | 追加简易变形（SIMPLE_DEFORM / BEND）修改器；可连续叠放 | — | tshirt-c, tshirt-d |

## 选择与模式

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `TAB` | 物体 | `TAB`；— | 进入编辑模式；编辑命令必须夹在 TAB 与 EXIT 之间 | — | bow, skirt |
| `EXIT` | 编辑 | `EXIT`；— | 退出编辑回到物体模式；课程结束时不能仍在编辑模式 | — | bow, skirt |
| `PRE` | 编辑 | `PRE`；— | 切到边选择并取消全选 | — | bow, chair |
| `VMODE` | 编辑 | `VMODE`；— | 切到顶点选择模式 | — | skirt, umbrella |
| `ALL` | 编辑 | `ALL`；— | 全选当前模式下的元素 | — | bow, paired-support |
| `DESEL` | 编辑 | `DESEL`；— | 仅取消全选并保持当前模式 | — | skirt |
| `CLEAR` | 编辑 | `CLEAR`；— | 取消选择，检查布线 | — | chair, desk |
| `CHECKER` | 编辑 | `CHECKER`；— | F3 间隔式弃选：按极角排序隔一个留一个（百褶裙用） | — | umbrella, skirt |
| `VERT` | 编辑 | `VERT（步骤字段 near）`；near 为局部包围盒归一化 [-1,1] | 选最近顶点；axis 限定朝向；near 可写多目标数组做 Shift 加选 | verts | tshirt-b, tshirt-b2 |
| `EDGE` | 编辑 | `EDGE（步骤字段 near）`；near 为局部包围盒归一化 [-1,1] | 选中点最近的边；axis 限定平行方向；near 可写多目标数组 | edges | bow, cable-tray |
| `FACE` | 编辑 | `FACE（字段 near / normal / normal_tol）`；normal_tol 0.999 | 按局部有向法线 ±X/±Y/±Z 筛面；near 用于绕开遮挡点选目标面；normal_tol∈(0,1] 可选曲面侧片 | — | mug, desk |
| `BOUNDARY` | 编辑 | `BOUNDARY（步骤字段 near，可选 axis）`；near 为局部包围盒归一化 [-1,1] | 从单个选中面切到边选择并选它的边界环；near 指放大位置 | — | chair, desk |
| `LOOP` | 编辑 | `LOOP（步骤字段 near，可选 axis）`；near 为局部包围盒归一化 [-1,1] | 从边沿四价顶点追踪相邻边环，遇极点停止；步骤 expect.edges | edges | skirt, goblet_cavity |
| `RING` | 编辑 | `RING`；— | Ctrl+Alt+左键沿纵向选 Edge Ring；步骤 expect.edges | edges | skirt |
| `FLOOP` | 编辑 | `FLOOP`；— | Alt+左键选整圈面环；步骤 expect.faces | faces | skirt |
| `FADD` | 编辑 | `FADD`；— | Shift+Alt+左键追加相邻面环；步骤 expect.faces | faces | skirt |

## 编辑

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `CUT` | 编辑 | `CUT [n]  或 步骤字段 cuts: 1..5`；默认 1 刀居中；CUT n 可 1..6 | 需 axis + near（种子边，归一化）；一次切多圈；半径/高度按世界坐标 | edges, radius, height | bow, goblet_cavity |
| `BEVEL` | 编辑 | `BEVEL <宽米> <段数>`；0.06 米 / 3 段 | 要求单位缩放（先 APPLY）且选中边；宽度小于相邻面间距一半；段 1..12 | — | chair, desk |
| `FILL` | 编辑 | `FILL`；— | 把选中的单条闭合边界环填成一个 n-gon；顶点与边数不变、面数 +1 | — | goblet, umbrella |
| `DELETE_FACE` | 编辑 | `DELETE_FACE`；— | 只删选中面、保留边环；随后切到边选择并选中留下的边界环；公共边一并清理 | — | mug, lamp |
| `DEL` | 编辑 | `DEL`；— | 删除当前选中面，留下开放口（袖口） | — | tshirt-b, tshirt-b2 |
| `BRIDGE` | 编辑 | `BRIDGE`；— | 桥接恰好两组等边数闭合边界环；新增面数 = 环长；绕序冲突先翻转，仍冲突报错 | — | mug |
| `DUPE` | 编辑 | `DUPE`；— | 原地复制：Shift+D 后右键取消移动，保留副本 | — | skirt |
| `SEP` | 编辑 | `SEP`；— | P → 分离 → 选中项：把选中边拆成新物体，当前物体继续编辑 | — | skirt |
| `SPLIT` | 编辑 | `SPLIT`；— | 把选中的整圈面带分离成新物体（object 命名，默认 裙头）并退出编辑 | — | — |
| `ECREASE` | 编辑 | `ECREASE [权重 0..1]`；1 | Shift+E 给选中边写 crease_edge 折痕 | — | bow |
| `VCREASE` | 编辑 | `VCREASE [权重 0..1]`；1 | F3 顶点折痕：给选中点写 crease_vert | — | bow |
| `CREASE` | 编辑 | `CREASE <权重 0..1>`；无（必填） | 边折痕权重（Shift+E），与 ECREASE 同义但必须带参数 | — | skirt, umbrella |
| `TS` | 编辑 | `TS <系数 0..1>`；无（必填） | Shift+Alt+S To Sphere 球形化 | — | skirt, umbrella-pleat |

## 修改器

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `SUB` | 物体 | `SUB [1\|2\|3]`；2 | 细分曲面修改器（Ctrl+1/2/3）；物体模式 | — | bow, goblet |
| `SMOOTH` | 物体 | `SMOOTH`；— | 右键 → 平滑着色（全部面）；物体模式 | — | lamp, umbrella |
| `MIRROR` | 物体 | `MIRROR [X\|Y\|Z\|XY\|XZ\|YZ\|XYZ] [合并阈值]`；默认只开 X、不合并 | Blender 原生默认开合并（0.001 m），不带阈值时须取消勾选「合并」；MIRROR 0.001 开 X 轴合并；写轴集时用物体局部轴，后接正数阈值 | — | bow, chair |
| `ARRAY` | 物体 | `ARRAY <X\|Y\|Z> <数量 2..128> <恒定偏移米>`；无（必填） | 原生阵列修改器：固定数量含源件、有符号非零偏移、关相对/物体偏移与合并；APPLY 缩放后才等于世界距离 | — | louver-array |
| `ROUND` | 物体 | `ROUND <宽米> <段数>`；0.08 米 / 4 段 | 倒角修改器，30° 限角；段 1..8 | — | lamp, bow |
| `SOLIDIFY` | 物体 | `SOLIDIFY [厚度米]`；0.025 | 实体化修改器：厚度 > 0、偏移 0（原表面两侧居中）、封边；Blender 原生偏移默认 -1，须改 0 | — | bow, tshirt-b |
| `SOLID` | 物体 | `SOLID <厚度米> [偏移]`；偏移默认 -1（与 Blender 原生相同） | 实体化修改器（旧写法）；厚度 > 0；偏移相对表面法线，-1 逆法线、0 居中、+1 顺法线，不必然是向内/外 | — | skirt, cable-tray |
| `BEVMOD` | 物体 | `BEVMOD <宽米> <段数> <角度>`；无（必填） | 倒角修改器；段 1..12、角度 (0,90]；添加后把宽度/段数改成参数值（原生默认 0.1 / 1 段 / 30°） | — | lamp, skirt |
| `SUBLEVEL` | 物体 | `SUBLEVEL <1\|2\|3>`；无（必填） | 改已有细分曲面修改器的视图层级；物体模式 | — | skirt |
| `MODUP` | 物体 | `MODUP`；— | 把最后一个修改器上移一位（例如细分挪到实体化之前） | — | bow, lamp |
| `MODAPPLY` | 物体 | `MODAPPLY`；— | 应用当前物体的全部修改器；没有修改器直接报错 | — | tshirt-c, tshirt-d |
| `APPLY` | 物体 | `APPLY`；— | Ctrl+A → 缩放：应用缩放；倒角等修改器前常需要 | — | lamp, nightstand |

## 材质配色

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `MATNEW` | 两用 | `MATNEW <槽号>`；槽号必填，< 顶层 materials 数 | 材质属性点「新建」，命名为 materials[槽号].name（物体/编辑模式均可）；配 MATCOLOR 设色、MAT 指定 | — | skirt |
| `MATCOLOR` | 两用 | `MATCOLOR <槽号>`；槽号必填，< 顶层 materials 数 | 点「基础色」→十六进制输入 materials[槽号].color 对应的 #RRGGBB→确认（物体/编辑模式均可）；导出写入 Principled BSDF 基础色 | — | skirt |
| `MAT` | 两用 | `MAT <槽号>`；槽号从 0 起，< 顶层 materials 数（最多 8） | 给当前选中对象/面指定材质槽 | — | skirt |
| `LINKMAT` | 物体 | `LINKMAT [槽号]`；默认 1 | Ctrl+L 关联材质：把当前对象全部分配到指定材质槽 | — | skirt |

## 材质、对象与视图

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `PICK` | 物体 | `PICK <物体名>`；无（必填） | 物体模式切换活动物体；后续步骤作用于它 | — | skirt, umbrella |
| `WIRE` | 物体 | `WIRE`；— | Shift+Alt+Z 叠加线框检查 | — | cable-tray, paired-support |
| `TOP` | 两用 | `TOP`；— | 小键盘 . + 7：聚焦并切顶视图；不写 view 时默认 view:[0,90]（俯视） | — | paired-support, skirt |
| `FRONT` | 两用 | `FRONT`；— | 小键盘 1：切正视图检查轮廓；不写 view 时默认 view:[0,0]（正视） | — | cable-tray, paired-support |
