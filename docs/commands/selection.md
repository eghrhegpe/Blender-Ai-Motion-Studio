# 命令分组 · 选择与变换

[项目首页](../../README.md) · [命令入口](../COMMAND-QUICKREF.md) · [写课入口](../FIRST-PASS.md)

> 当前事实源 · 从 `engine/command_catalog.py` 生成，勿手改。适用：选择顶点/边/面，移动旋转缩放与模式切换。
> 需要完整契约与示例可运行 `python3 scripts/command_quickref.py --show <命令>`；共 29 个命令。

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `G` | 两用 | `G <轴> <米>`；轴 X/Y/Z | 负值反向；编辑模式只移动当前选区；落地用 G Z 高度/2 | — | study-scene, tshirt-b2 |
| `S` | 两用 | `S <倍率>  或  S <轴\|XY\|XZ\|YZ> <倍率>`；倍率 > 0 | 物体等比/沿轴缩放（轴心为原点）；编辑缩放选中点/环；倒角前先 APPLY | selection_world_span_ratio | study-scene, boot-sole |
| `R` | 两用 | `R <轴> <度>`；轴 X/Y/Z | 正负号按右手定则；非原点轴心用顶层 cursor + PIVOT CURSOR | — | mug, fan-linked |
| `D` | 物体 | `D <轴> <米>`；默认复制并移动（Shift+D） | linked:true 走 Alt+D 关联复制（共用 mesh）；仅布尔值且只能写在 D 上 | — | louver-copy, fan-linked |
| `I` | 编辑 | `I <宽度米>`；无（必填） | 内插面：先选中目标面 | — | desk, nightstand |
| `E` | 编辑 | `E <轴> <米>`；无（必填），米值可负 | 挤出选中面/边；负值向内。按键为 E → Esc → G → 轴 → 值：E 的模态默认锁在面法线上，紧接着按轴键是解除约束（真机 E,Z,-0.075 得到 -X 75 mm） | — | boot-sole, goblet |
| `SOFT` | 编辑 | `SOFT S <轴> <倍率> <半径米>`；无（必填，倍率与半径 > 0） | 比例编辑缩放（原生 Smooth 衰减，半径米；O 开启后缩放，滚轮调半径，默认 1.0 m） | — | bow |
| `PG` | 编辑 | `PG <轴> <米> <半径米>`；无（必填，位移非零、半径 > 0） | 比例编辑移动（Smooth 衰减，半径米）；先选顶点；O 开启，滚轮调半径 | — | skirt |
| `PGF` | 编辑 | `PGF <米> <半径米>`；无（必填，位移非零、半径 > 0） | 比例编辑法向推挤（Shrink/Fatten，Smooth 衰减，半径米）；先选顶点；O 开启，滚轮调半径 | — | — |
| `PS` | 编辑 | `PS <倍率> <半径米>`；无（必填，> 0） | 比例编辑等比缩放（Smooth 衰减，半径米）；O 开启，滚轮调半径 | — | — |
| `PIVOT` | 两用 | `PIVOT CURSOR\|MEDIAN`；默认 MEDIAN（中点） | 切换轴心点；CURSOR 以顶层 cursor（默认原点）为轴心，影响旋转与缩放 | — | dual-axis-lamp, fan-linked |
| `SPIN` | 编辑 | `SPIN <角度°> <段数> <中心X> <中心Y> <中心Z> <轴X\|Y\|Z>`；角度 -360..360 且非零；段数 1..128；中心按物体局部坐标；只扫掠当前选中截面 | 调用 Blender 原生 Spin；Use Duplicates 与 Auto Merge 关闭，生成连续网格 | — | tap |
| `BEND` | 物体 | `BEND <轴> <角度>`；轴 X/Y/Z，角度 -360..360 且非零 | 追加简易变形（SIMPLE_DEFORM / BEND）修改器；可连续叠放 | — | tshirt-c, tshirt-d |
| `TAB` | 物体 | `TAB`；— | 进入编辑模式；编辑命令必须夹在 TAB 与 EXIT 之间 | — | study-scene, study-chair |
| `EXIT` | 编辑 | `EXIT`；— | 退出编辑回到物体模式；课程结束时不能仍在编辑模式 | — | study-scene, study-chair |
| `PRE` | 编辑 | `PRE`；— | 切到边选择并取消全选 | — | bow, chair |
| `VMODE` | 编辑 | `VMODE`；— | 切到顶点选择模式 | — | skirt, umbrella |
| `ALL` | 编辑 | `ALL`；— | 全选当前模式下的元素 | — | bow, paired-support |
| `DESEL` | 编辑 | `DESEL`；— | 仅取消全选并保持当前模式 | — | skirt |
| `CLEAR` | 编辑 | `CLEAR`；— | 取消选择，检查布线 | — | study-scene, chair |
| `CHECKER` | 编辑 | `CHECKER [步长]`；默认 2；显式步长 2..32 | 按极角隔点保留；带步长需完整闭合等分环，F9 改数量/偏移核对相位 | verts | skirt, umbrella |
| `VERT` | 编辑 | `VERT（步骤字段 near）`；near 为局部包围盒归一化 [-1,1] | 选最近顶点；axis 限定朝向；near 可写多目标数组做 Shift 加选 | verts | boot-sole, tshirt-b |
| `EDGE` | 编辑 | `EDGE（步骤字段 near 或 where）`；near 为局部包围盒归一化 [-1,1] | 最近边；axis 限定平行；near 可写多目标数组 | edges | bow, cable-tray |
| `FACE` | 编辑 | `FACE（字段 near / normal / normal_tol）`；normal_tol 0.999 | 按局部法线 ±X/±Y/±Z 筛面；near 绕开遮挡；normal_tol∈(0,1] 可选曲面侧片 | — | mug, study-scene |
| `BOUNDARY` | 编辑 | `BOUNDARY（步骤字段 near，可选 axis）`；near 为局部包围盒归一化 [-1,1] | 从单个选中面切到边选择并选它的边界环；near 指放大位置 | — | study-scene, boot-sole |
| `LOOP` | 编辑 | `LOOP（near 或 where；可选 axis / boundary）`；near 为局部包围盒归一化 [-1,1] | 沿边环追踪；where 免坐标：boundary-top/bottom 最高/最低边界、boundary-all 全部边界、open-chains 开放边环链（步骤字段 every 每 N 条取 1） | edges | skirt, goblet_cavity |
| `RING` | 编辑 | `RING`；— | Ctrl+Alt+左键沿纵向选 Edge Ring；步骤 expect.edges | edges | skirt |
| `FLOOP` | 编辑 | `FLOOP`；— | Alt+左键选整圈面环；步骤 expect.faces | faces | boot-sole, skirt |
| `FADD` | 编辑 | `FADD`；— | Shift+Alt+左键追加相邻面环；步骤 expect.faces | faces | skirt |
