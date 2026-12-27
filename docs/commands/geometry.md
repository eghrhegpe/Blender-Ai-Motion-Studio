# 命令分组 · 几何建模

[项目首页](../../README.md) · [命令入口](../COMMAND-QUICKREF.md) · [写课入口](../FIRST-PASS.md)

> 当前事实源 · 从 `engine/command_catalog.py` 生成，勿手改。适用：从空场景起形、挤出/倒角/环切/桥接等几何编辑。
> 需要完整契约与示例可运行 `python3 scripts/command_quickref.py --show <命令>`；共 21 个命令。

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `ADD` | 物体 | `ADD`；立方体边长 2 m，中心在原点 | object 命名；新 2 m 坯体会盖住已有模型，先 G 到旁边加工再移回 | — | study-scene, study-chair |
| `CYL` | 物体 | `CYL`；半径 1、深 2、32 边，中心在原点 | 步骤 vertices 改边数：非默认时按键补 F9 面板把「顶点数」改成该值；vertices=6 顶点朝 ±Y，X 宽 2R·cos(π/n) | — | lamp, tap |
| `TOR` | 物体 | `TOR`；主半径 1、次半径 0.25，中心在原点 | 紧后可接 RAD [半径] 调整次半径（RAD 不能插别的命令） | — | cup, umbrella |
| `CIRC` | 物体 | `CIRC`；半径 1、32 顶点线框圆环；`vertices` 改点数 | 紧后可接 CRAD；用于线框起形（百褶裙） | — | tap, boot-sole |
| `PLANE` | 物体 | `PLANE`；2×2 m 平面，中心在原点 | 不能作首步；首步必须是 ADD、CYL、TOR 或 CIRC | — | bench-flange, bow |
| `RAD` | 物体 | `RAD [半径米]`；不带参数 = 次半径 0.2 m | 必须紧跟 TOR（F9 上一步面板）；可带正数半径，如 RAD 0.015 做细管圆环 | — | cup |
| `CRAD` | 物体 | `CRAD <半径米>`；无（必填，> 0） | 紧跟 CIRC（F9 面板）；`vertices` 缺省继承 CIRC | — | tap, boot-sole |
| `CUT` | 编辑 | `CUT [n]  或 步骤字段 cuts: 1..5`；默认 1 刀居中；CUT n 可 1..6 | 需 axis + near（种子边，归一化）；一次切多圈；半径/高度按世界坐标 | edges, radius, height | bow, goblet_cavity |
| `BEVEL` | 编辑 | `BEVEL <宽米> <段数> [VERT]`；0.06 米 / 3 段 | 单位缩放（先 APPLY）；默认选边 Ctrl+B；VERT 选顶点 Ctrl+Shift+B；段 1..12，宽度须适合邻边 | — | boot-sole, study-scene |
| `SUBDIVIDE` | 编辑 | `SUBDIVIDE <切割数>`；— | 选边，右键细分，F9 切割数 1..32；原生无平滑位移 | — | sink |
| `FILL` | 编辑 | `FILL`；— | 把选中单条闭合边界环填成 n-gon；顶点/边数不变、面数+1 | — | boot-sole, breakfast-tray |
| `DELETE_FACE` | 编辑 | `DELETE_FACE`；— | 只删选中面留边环，转边模式选剩余边界环；公共边清理 | — | mug, lamp |
| `DEL` | 编辑 | `DEL`；— | 删除当前选中面，留下开放口（袖口） | — | tshirt-b, tshirt-b2 |
| `BRIDGE` | 编辑 | `BRIDGE`；— | 桥接恰好两组等边数闭合边界环；新增面数=环长；绕序冲突先翻转，再报错 | — | mug |
| `DUPE` | 编辑 | `DUPE`；— | 原地复制：Shift+D 后右键取消移动，保留副本 | — | boot-sole, skirt |
| `SEP` | 编辑 | `SEP`；— | P → 分离 → 选中项：把选中边拆成新物体，当前物体继续编辑 | — | boot-sole, skirt |
| `SPLIT` | 编辑 | `SPLIT`；— | 把选中整圈面带分离成新物体（object 命名，默认 裙头）并退出编辑 | — | — |
| `ECREASE` | 编辑 | `ECREASE [权重 0..1]`；1 | Shift+E 给选中边写 crease_edge 折痕 | — | bow |
| `VCREASE` | 编辑 | `VCREASE [权重 0..1]`；1 | F3 顶点折痕：给选中点写 crease_vert | — | bow |
| `CREASE` | 编辑 | `CREASE <权重 0..1>`；无（必填） | 边折痕权重（Shift+E），与 ECREASE 同义但必须带参数 | — | skirt, umbrella |
| `TS` | 编辑 | `TS <系数 0..1>`；无（必填） | Shift+Alt+S To Sphere 球形化 | — | sink, skirt |
