# 命令参考与课程用法

[项目首页](../README.md) · [文档索引](INDEX.md) · [架构边界](ARCHITECTURE.md) · [课程工作流](../.agents/skills/motion-studio-course/SKILL.md) · [报错与诊断](ERRORS.md) · [命令速查表](COMMAND-QUICKREF.md)

本页承接 README 的详细命令语义：JSON 字段、`expect` 契约、编辑模式、通用原语与基础课案例。写课前先看一页[命令速查表](COMMAND-QUICKREF.md)（全部动词的写法、默认、模式与要点）和[写课要点](FIRST-PASS.md)；任务入口和快速上手见 [README](../README.md)；外观主题（`--theme studio|classroom|minimal` 或 JSON 路径）与跟练页「播放设置」见 [README 的外观主题与播放设置](../README.md#外观主题与播放设置)。

## 课程 JSON 与通用命令

- 首步 ADD、CYL、TOR 分别添加立方体、圆柱、圆环，另有 PLANE 平面、CIRC 线框圆环。默认尺寸（米）：ADD 立方体边长 2（x/y/z ∈ [-1,1]），CYL 半径 1、深 2、32 边，TOR 主半径 1、次半径 0.25，PLANE 2×2，CIRC 半径 1、32 顶点。新原语几何中心在原点：ADD 后 `S X 0.24` 得到 X 总宽 0.48 m；要落地需 `G Z 高度/2`。object 可命名新物体。始终操作最后添加或复制的对象。新 ADD 的 2 m 坯体会盖住已有模型：教学上先把坯体 `G` 移到旁边加工，完成后再 `G` 回目标位置（先例见 `courses/nightstand/nightstand.json`、`courses/shelf/shelf.json`）。
- G X 1 移动，S 0.5 等比缩放，S Z 2 单轴缩放，R X -15 旋转，D Y -1.6 复制后移动。轴用全局 X、Y、Z，距离用米，角度用度。数值使用普通十进制，缩放为正。
- `D` 步骤可加 `"linked": true` 走 `Alt+D` 关联复制：副本是独立对象但共用同一份 mesh 数据与修改器堆栈，改任一副本的网格其他副本同步；缺省（或 `false`）仍是 `Shift+D` 各存一份。该标记只接受布尔值且只允许出现在 `D` 上，写在其他步骤或非布尔值会直接报错。示例见 `courses/chair/chair.json` 的「关联复制出前两条腿」。
- 每步用 cmd 与 title。按键、提示、数值前缀、暂停点自动生成。hints 可逐行覆盖提示，长度与操作行数一致。可选 narration 用一两句纯文本说明这一步改变了什么、相对哪个轴或方向、前后空间关系如何；它只进入跟练页的状态区播报与对应步骤按钮的悬停文本，不生成常驻空面板，不改变几何或视频。view 如 [71,14] 指定方位角与仰角，从本步延续到下次变更。
- 顶层 number 为字符串，subtitle、closing、summary 控制片头片尾。hero 为起始方位、结束方位、俯角。color 为三个 0–1 色值，material 可选 satin、用于圆柱的 glaze，或降低镜面高光、拉宽高光衰减以表现棉布的 fabric。colors 可选，把物体名映射到三个 0–1 色值，片头片尾按物体分别上色，未列出的物体沿用 color。材质仅作视频预览。
- 后台 Blender 通过 bpy 和 BMesh 执行几何操作，保存网格快照和 model.blend。视频按快照重绘视口、鼠标轨迹和按键，画面不代表原生界面的点击命中测试。跟练页按预设时间暂停，不读取学员的 Blender 操作。成品带提示音，无旁白。

## 编辑模式：环切与倒角

以坐面为例，在缩放、移动之后插入下列 steps。靠背把环切轴改为 Y，near 改为 [1,0,1]，选面 normal 改为 -Y，倒角命令改为 BEVEL 0.04 4。

~~~json
[
  {"cmd":"APPLY","title":"应用缩放"},
  {"cmd":"TAB","title":"进入编辑模式"},
  {"cmd":"PRE","title":"切到边选择并取消全选"},
  {"cmd":"CUT","axis":"Z","near":[1,-1,0],"title":"沿厚度环切"},
  {"cmd":"FACE","normal":"+Z","title":"选择顶面"},
  {"cmd":"BOUNDARY","near":[0,-1,1],"title":"选择顶面四边"},
  {"cmd":"BEVEL 0.05 3","title":"坐面倒角"},
  {"cmd":"CLEAR","title":"检查布线"},
  {"cmd":"EXIT","title":"退出编辑模式"}
]
~~~

- TAB 至 EXIT 作用在当前物体，可在一节课中反复使用。APPLY 在物体模式下应用缩放。BEVEL 参数为米和段数，要求单位缩放；默认有效边选择（Ctrl+B），尾部可选 VERT 表示顶点模式与顶点选择（Ctrl+Shift+B），宽度由作者根据相邻边长及面间距决定。
- `SUBDIVIDE <切割数>`：编辑模式选中边，右键细分（Subdivide），F9 设置 Number of Cuts（1..32）；仅调用 Blender 原生选边细分，不进行平滑位移。适用于给长边补点，避免与短边的密度失配。
- **所有**带 near 的选择器（VERT、EDGE、FACE、BOUNDARY、CUT、LOOP、RING、FLOOP、FADD）都使用当前网格的局部包围盒归一化坐标 [-1,1]，最小值、中心、最大值依次为 -1、0、1；`engine/scene.py` 会直接拒绝任一分量超出 [-1,1] 的值。`courses/cup/cup.json` 里 CUT 的 `near:[0.382683,-0.92388,0]` 不是局部真实坐标：初始圆柱半径为 1，归一化坐标在 x/y 上恰好与实际坐标数值重合。VERT 取最近顶点，EDGE 取中点最近的边，可用 axis 限定平行方向。FACE 按局部有向法线筛选（默认阈值 0.999，可用 normal_tol 设为 0–1 之间的值以选中曲面侧片），缺少 near 时选最外面的面；FACE 写 near 时，点击点落在该面平面内映射点（位于凸多边形内时采用），用于绕开立柱等遮挡选目标面。VERT、EDGE、FACE 的 near 还可传坐标数组，按多个目标做 Shift 加选（如整列顶点或相邻面片）。near 尽量对准目标边中点，避免等距。检查器会从相机方向检测鼠标落点是否被三角面遮住。步骤级 `expect` 可在 `CUT`（`edges` 校验新选中边数，`radius` 与 `height` 校验世界坐标下距 Z 轴的半径和切线高度）、`LOOP` / `EDGE`（`edges` 校验选中边数）、`VERT`（`verts` 校验选中顶点数）以及编辑模式 `S`（`selection_world_span_ratio` 校验同一选区沿世界轴的跨度比）上声明；数量或比例不符时检查器直接报出第几步、期望值与实际值，见 `courses/bow/bow.json` 与 `cup.json`。
- `FILL`（F）把选中的单条闭合边界环填成一个 n-gon，要求编辑模式、选中边全部是边界边且每个顶点恰好连接两条选中边；顶点与边数量不变、面数 +1。`DELETE_FACE`（X → 仅面）只删除选中面并保留顶点与边界边，随后切到边选择模式并选中留下的边界环；多面选区中只被这些面共享的公共边会一并删除，避免留下悬空边（例如连续两片杯壁与杯把封口），`tests/test_topology_ops.py` 与 `courses/mug/mug.json` 覆盖该行为。`BRIDGE`（Ctrl+E → 桥接循环边）把恰好两条闭合边界环、等边数的两组边桥接成连续拓扑：要求编辑模式、选区去重后恰好两组边界环且边数相等，新增面数与环长一致；桥接后做绕序一致性校验，冲突时先整体翻转新增面，仍冲突则直接报错（`BRIDGE produced a non-orientable surface`）——桥接前须让末端环转回面对目标，否则会得到不可定向曲面（克莱因瓶式杯把）。以上三个原语都只允许编辑模式，失败时直接报错，不猜测选区。示例见 `courses/lamp/lamp.json`（删底面开口）、`courses/goblet/goblet.json`（F 封底）与 `courses/mug/mug.json`（六边环双面删除后桥接成一体杯把）。
- `DEL`（X → F）删除当前选中面，删掉挤出端面即可留下开放袖口（示例见 `courses/tshirt-b/tshirt-b.json`、`courses/tshirt-d/tshirt-d.json`）。
- 章节级 `expect` 写在课程 JSON 的每个章节对象下，以物体名为键，在章节最后一步完成后对 Blender 求值网格（世界坐标，含修改器）检查：物体级可选 `frame: {"origin":[x,y,z],"axes":[[x,y,z],[x,y,z],[x,y,z]]}` 先把世界坐标投影到声明的正交局部坐标系（`axes` 为局部 X/Y/Z 在世界中的方向，需单位正交；用于旋转/平移后的目标位姿校验），`size` / `center` 与 `tol`（默认 0.01 米）校验包围盒尺寸与中心（平面或线可声明零跨度，但至少一个轴的跨度须为正），`symmetric` 列出 `X`/`Y`/`Z`（镜像最近点最大误差不超过 0.005 米；可选 `about: [x,y,z]` 指定对称中心面，默认原点），`waist` 用 `across`/`along`/`ratio`/`tol` 校验跨 `across` 轴中央 1% 薄片沿 `along` 轴的跨度比（可选 `at` 指定取样中心坐标，默认取包围盒中心），`notch` 用 `across`/`along`/`depth`/`tol` 校验左右半底部带中线缺口深度（可选 `center` 指定单侧飘带底边中点，只读取该处的缺口深度），`modifiers` 精确比较按顺序的修改器类型列表（如 `["SUBSURF","SOLIDIFY","BEVEL"]`），`rays` 对求值网格做射线求交（每项含 `from`/`dir`/`hits`，可选 `name`/`tol`；`hits` 为排序去重的正距离列表，`[]` 表示期望不命中；声明 `frame` 时射线坐标也在该局部坐标系内），`topology` 是通用拓扑契约，可含 `components`（连通分量数）、`boundaries`（开放边界环数）、`euler`（V−E+F 欧拉示性数）、`nonmanifold_edges`（被超过两个三角面共享的边数）、`degenerate_faces`（面积不大于 1e-12 平方米的三角面数）、`self_intersections`（不共享顶点的三角面相交对数）、`orientation_conflicts`（相邻三角面同向遍历同一条边的冲突边数；0 表示绕序一致，克莱因瓶类不可定向曲面会大于 0），边界必须由闭合环组成（例如实体化前开放衣身可断言 4 个开口环、实体化后可断言闭合单连通）。`form` 是求值网格的造型质量契约（与 `size`/`center` 共用 `frame` 坐标系）：`roundness` 为 `{axis, at, max[, name]}` 数组，在 `axis=at` 平面切出所有闭合截面环，取面积最大的一环做最小二乘圆拟合，`max` 限制最大径向偏差与拟合半径之比（0 为正圆）；`smooth` 为 `{box: [xmin,ymin,zmin,xmax,ymax,zmax], max_dihedral[, name]}` 数组，只统计两端点都落在盒内的相邻三角面边，`max_dihedral` 以度限制相邻面法线夹角的最大值，用于抓硬折痕、方折杯把和根部突变。二者都是几何代理，不替代审美判断；每个正式模型还应跑 `blender -b --factory-startup --python scripts/form_shots.py -- <out_dir> <model.blend>` 输出五视角灰模截图人工复核（示例见 `workbench/mug-v2/form-new/`）。`courses/mug/mug.json` 同时声明拓扑与 form 契约（杯身/杯口圆度与杯把弧段、根部过渡的二面角）。修改器栈按步骤写入 `build/<id>/output/<id>/stacks.json`。检查失败会报出章节号、物体名、实际值与期望值；它只校验结果，不增加学员操作，也不改变步骤、按键或暂停点。
- CUT 从种子边沿四边面的对边扩展，执行一次居中环切。LOOP 沿四价顶点追踪不共享面的相邻边，遇到极点停止。BOUNDARY 从单个选中面切换到边选择，near 指定放大位置。三角面、复杂极点、多面区域和自交情况不保证与交互式 Blender 一致。
- `PIVOT CURSOR` / `PIVOT MEDIAN` 切换变换轴心点（按键 `. → 3D 游标` / `. → 中点`），影响物体模式与编辑模式的旋转与缩放；`PIVOT CURSOR` 时以 3D 游标为轴心（导出设置 `transform_pivot_point`，无头 Blender 的 `transform.resize/rotate` 额外通过 `center_override` 按游标定位）。顶层可选 `"cursor":[x,y,z]` 指定初始 3D 游标（默认世界原点）；`tests/test_primitives_stress.py` 覆盖原点/非原点游标、物体与编辑模式、对象平移旋转、轴心恢复。
- `SPIN <angle°> <steps> <cx> <cy> <cz> <axis>` 在编辑模式调用 Blender 原生 Spin（`bpy.ops.mesh.spin`，`dupli=False`、`use_auto_merge=False`），把当前选中截面绕「物体局部坐标下的中心 + 单轴」扫掠成连续网格；角度 −360..360 且非零，段数 1..128，中心为物体局部坐标（不是世界坐标）。要求进入编辑模式且已有选中顶点/边/面，否则直接报错不猜选区；只校验参数域，不校验几何可行性——段数太少会丢宽度契约、反向扫掠可能自交，由课程 `expect` 与几何证据兜底（对照实测见 `courses/mug/variants/SPIN.md`：4 段失败、8/12/16 段通过、反向 −8 段自交）。示例见 `courses/tap/tap.json` 第 21 步（绕 +Y 扫 −180° 生成弯管，改用 +180° 会穿入阀体）。
- `BEND <axis> <angle>` 在物体模式给当前物体添加简易变形（`SIMPLE_DEFORM`，`deform_method='BEND'`）修改器：轴仅接受 `X/Y/Z`，角度为 −360..360 的非零数；按键 `扳手 → 添加修改器 → 简易变形 → 角度 <angle>`。`tests/test_primitives_stress.py` 验证 X/Y/Z 三轴、负角度、连续叠放两次弯曲以及带对象平移旋转的弯曲。
- `SPIN <角度°> <段数> <中心X> <中心Y> <中心Z> <轴X|Y|Z>` 在编辑模式调用 Blender 原生 Spin 扫掠当前选中截面：角度 −360..360 且非零，段数 1..128，中心按物体局部坐标，Use Duplicates 与 Auto Merge 关闭以生成连续网格；全量参数与要点见 [commands/selection.md](commands/selection.md)。
- `MODAPPLY` 在物体模式执行 `Ctrl+A → 应用修改器`，按修改器顺序应用当前物体的全部修改器；没有修改器时直接报错，不会静默空转。
- I 0.1 和 E Z -1.8 分别示范内插和轴向挤出。RAD 紧跟 TOR，可带次半径参数（如 RAD 0.015；不带参数等价 0.2 m）。CYL 默认 32 边，vertices 可用于变更几何测试，非默认边数不会自动演示 F9。网格变化使用实际 Blender 快照，中间帧采用插值。选区和鼠标根据当前步骤的几何坐标生成。
- G/S/R 在编辑模式下也可用，只作用于当前选中的顶点/边/环线（如 LOOP 之后 G X 0.3 把环线推远，S Z 1.2 把环线撑高）。物体态快照取修改器求值后的网格，SUB 1..3 添加细分曲面修改器（Ctrl+1/2/3），SMOOTH 对当前物体全部面开启平滑着色（右键 → 平滑着色）。二者只允许在物体模式。示例见 courses/bow/bow.json（蝴蝶结 V2：压扁→居中环切收腰→二级细分→多刀环切撑翼与褶皱→压槽与比例编辑→束带倒角→飘带挤出镜像实体化纵切弯弧→折痕，共 78 步 5 章）。
- python tests/test_edits.py 测试不同边数、重复切割、单边倒角、无效命令、PIVOT/BEND/MODAPPLY 通用原语，以及步骤/章节 expect 的失败反例（选择数量不符、尺寸实测、不对称、字段非法、连通/边界/欧拉数/退化面/自相交拓扑契约）。python tests/test_primitives_stress.py 覆盖通用原语压力矩阵；python tests/test_tshirt_d.py 校验正式 T 恤 D 的 49 步/240 暂停点、拓扑与原生重放；python tests/test_topology_ops.py 端到端验证 DELETE_FACE / FILL 的网格、拓扑、封闭性与非法用法，以及 chapter expect 的 modifiers / rays 正反例；python tests/test_bridge.py 无头 Blender 验证 BRIDGE 的 U 形杯把成功路径（闭合、绕序一致）与顶点数不等/单环/非边界边/三环/重复边五条拒绝路径；python tests/test_form_quality.py 用纯 NumPy 验证截面圆度与盒内最大二面角指标（圆形/方形/椭圆截面、共面/90° 折叠、盒过滤与空区域报错）；python tests/test_mug_mutations.py 是《一体式马克杯》的错误对照分支：从正式课程派生两个坏杯把——方折杯把（用一次 90° 下折 + 一次 90° 折回替代八段 22.5° 圆弧，共 38 步）与根部塌陷（出根环缩到 55%、短程回折 0.025 m 再恢复截面，自由段与对照重合，共 58 步），桥接章的 near 提示按变体自身包围盒从 cap 删除后的 12 条边界边重算；两者尺寸/中心与拓扑契约照常通过，最终分别被第五章 form.smooth 的「杯把弧段」（33.93° > 28°）与「杯把根部过渡」（69.50° > 34°）拒绝（对照 24.74°/31.91°），可用 --json 输出报告，约 21 s；python tests/test_cage_surface.py 对比当前带回退的分格最近面投影与原全批次参考循环。python studio.py preview mug 校验《一体式马克杯》55 步/290 暂停点的拓扑与 form 契约（杯身 z=0.9、杯口 z=1.94 圆度，杯身+杯把/弧段/根部最大二面角），失败会报出具体章节与实测值。python tests/test_course.py 测试独立构建与打包。build/<id>/output/<id>/topology.json 按步骤索引记录几何、选区和鼠标目标，stacks.json 记录每步各对象的修改器顺序。构建产物结构、preview 帧命名与画面验收见下节。

## preview 产物与画面验收

- `python studio.py preview <id>` 固定写入 `build/<id>/preview/`；`--dest`、`--version` 只适用于 `pack`，传给 `preview`/`frames`/`build` 会直接报选项错误。`--theme` 可用于 `preview`/`frames`/`build`。
- 预览帧命名：`frame-NN.png` 中 `NN=0` 是片头；`NN=k`（1..步数）是第 k 步结束前 0.6 s 的定格；`NN=步数+1` 是片尾。N 步课程共 N+2 张，例如 31 步生成 `frame-00.png` .. `frame-32.png` 共 33 张，2 步生成 `frame-00..03` 共 4 张。`frames --frame` 使用从 0 开始的视频帧号，输出另写 `build/<id>/draft-frames/.../frame-000030.png`，不替代 preview。
- 几何检查通过不等于画面合格：新 `ADD` 的 2 m 立方体会先盖住已有模型；`preview` 后要逐章至少打开一张 `frame-NN.png` 检查遮挡、取景和细节可见性。遮挡问题无法靠章节 `expect` 或 `topology.json` 发现。
- 运行时依赖 `python -m pip install --group runtime`（Pillow、moderngl、numpy；PEP 735 需要 pip ≥ 25.1）。`preview`/`frames`/`build` 在启动 Blender 前预检这三个模块，缺失时直接报出 `missing Python runtime dependency` 和安装命令；单独运行 `engine/check.py` 缺 numpy 也会给出同样的安装提示。
- `build/<id>/output/<id>/` 产物：`mesh.json` 为 `[meshes, snaps]`，`meshes` 按网格键存渲染行，`snaps` 第 0 项是空场景、之后每步一项对象变换表（每行 `[网格键, 位置, 旋转, 缩放, 对象名]`，共步数+1 项）；`wire.json` 按网格键存 `[顶点, 边, 三角面索引]`；`stacks.json` 第 0 项为空、之后每步记录各对象的修改器类型顺序；`topology.json` 长度等于步数，只记录编辑模式步骤（及 `CIRC`/`CRAD` 线框）的几何、选区和鼠标目标——纯物体模式步骤为 `null`，只有 `TOP`/`FRONT`/`PIVOT` 会沿用上一步的显示记录且不带 origins/triangles。纯物体模式课程的最终几何请重开 `model.blend` 实测包围盒，或看 `engine/check.py` 的章节 `expect`，不要靠 `topology.json`。

## 进阶建模命令：蝴蝶结案例

蝴蝶结第 8–9 步：选中中央一圈后，沿 Z 收到原高度的 25%，Y 向厚度不变。课程用 `expect.selection_world_span_ratio` 声明这个几何预期，`engine/check.py` 从同一选区的前后快照核对，不从指令反推。如果把 Z 误写成 Y，即使四个顶点全选对，也会报错。

第 64–66 步可用 `python courses/bow/notch_evidence.py <模型输出目录>/topology.json` 查看只读证据：新切出的飘带底边中点、两端顶点和抬升量。它检查编辑网格，不拿镜像、细分后的外观替代选点验证。两处都可用 `python tests/test_bow_intent.py --blender <路径>` 复测正确样本和跑得完却选错轴/顶点的负例。

研究用途：[燕尾几何迁移盲测](../courses/bow/TRANSFER.md)可选择运行，不属于课程；[蝴蝶结结构变体](../courses/bow/VARIATIONS.md)给出更宽更扁、束带离原点、不对称飘带、燕尾深浅与加环拓扑四份可执行变体及静态契约，用 `python tests/test_bow_variants.py --blender <路径>` 复测。

复合目标实验：[COMPOSITE.md](../courses/bow/COMPOSITE.md) 只声明整体旋转（绕非原点 3D 游标）/偏移、左右翼跨度与高度不同、左右支撑环数量不同、左右不对称飘带与一条局部增厚环，由 `plan_composite.py` 推导 149 步与坐标 frame 契约；用 `python tests/test_bow_composite.py` 复测导出、几何契约、原生回放、8 个语义反例与局部增厚 A/B。 自主修复闭环：[REPAIR.md](../courses/bow/REPAIR.md) 在上述目标驱动规划后加入真实诊断账本（`engine/contract_ledger.py`）、证据驱动策略修改（`courses/bow/variants/autonomous_repair.py`，仅读目标/当前课程/诊断，不读故障标签与金标准）、Blender 重跑、全量契约回归与有界停止；用 `python tests/test_bow_repair.py` 复测 6 类语义故障、2 类无解目标与六项指标。


按真实教程结构重写 `courses/bow/bow.json`（78 步、5 章、3 个物体、288 个暂停点），并在引擎里补齐它用到的命令。不复用这些命令的既有课程产物不变。

- `PLANE`：Shift+A → 网格 → 平面（2×2 m），进入 `primitives` 菜单与提示。
- `CUT` 可选 `cuts: 1..5`（悬停竖边滚动滚轮多段环切）：一次切出多圈。`mesh_ops.cut` 先沿条带边（方向归一到坐标字典序，保证跨面两端分数 t 一致）细分，再取「两端都在新顶点上且 t 相同」的跨面新边作为选中环；CLOSED 条带得到若干圈，开放条带（如飘带燕尾纵切）得到开放链。check 的新顶点数断言放宽为 `新顶点 − 旧顶点 ≥ 新选中边数 > 0`。
- `VERT` / `EDGE` 的 `near` 可写嵌套列表（如 `[[-0.3,-1,0.04],[0.14,-1,0.04]]`）依次点选多个目标，仅这两种选择器支持。鼠标落点与可见性取第一个目标，其余选中元素一起高亮。
- `ARRAY Z 3 0.49`：物体模式下原生定距阵列，沿局部 X/Y/Z（单轴），固定数量 2–128（含源件），有符号非零恒定偏移（米）；关闭相对偏移、物体偏移和合并。未应用缩放时局部距离随物体缩放，已应用缩放才等于同方向世界距离。适用于等距重复部件，不默认用于独立可动部件。
- `MIRROR`（镜像修改器，旧写法默认只开 X、不合并，`MIRROR 0.001` 开启按阈值焊接中线；`MIRROR XY` 等显式轴集使用物体局部轴，允许 X/Y/Z/XY/XZ/YZ/XYZ，后面可接正数合并阈值（如 `MIRROR XY 0.001`）。用于四腿时保持物体原点在两平面交线，编辑模式移动源网格）、`ROUND w n`（倒角修改器，宽度 w 米、n 段、角度限制 30°）、`SOLIDIFY t`（实体化修改器，厚度 t 米、偏移 0、封边）、`MODUP`（把最后一个修改器上移一位，用于细分曲面挪到实体化之前）。四者只允许物体模式，时间轴给三键菜单流程，快照在相位 0.55 切换。
- 实体化厚度方向：`SOLID t [offset]` 的偏移默认 -1，沿当前表面法线定义；法线朝外时 -1 向内增厚，法线朝内时 -1 则向外增厚。`SOLIDIFY t` 固定偏移 0，使原薄壳位于两层之间；近弯折处实际最短壁厚仍须测量，不能把修改器参数直接当作全局最薄厚度。高脚花器已实测向外增厚、灯罩向内；参见 [真实剖面实验](../courses/goblet/variants/NATIVE-PROFILE.md)。
- `ECREASE w`（Shift+E 边折痕，默认 1）、`VCREASE w`（F3 顶点折痕，默认 1）：在当前选边/选点写入 Blender 5 的 `crease_edge` / `crease_vert` 浮点属性；新建属性层后重新读取 bmesh 再赋值。`ECREASE` 按键 3 行、`VCREASE` 4 行，沿用 Enter 类通用时间轴（任意长度按键列表都能逐行亮起）。
- `SOFT S Y 1.6 0.8`：比例编辑缩放，参数为 `S 轴 倍率 半径(米)`，对应 `use_proportional_edit=True, proportional_edit_falloff='SMOOTH', proportional_size=半径`；形变插值复用 origins 机制，细分后的求值网格按最近控制笼顶点的位移跟随。
- 可见性检查放宽：同一物体的三角面只有在目标后方不超过 5 厘米时才忽略（实体化薄壳包住控制笼、细分求值面略缩），其他物体与更大深度的自遮挡仍报 Hidden target；test_edits 的反例照旧拦截。
- 蝴蝶结 V2 流程：立方体编辑模式压成 3×0.3×1.2 并居中环切收腰→二级细分平滑→4 刀环切出 7 圈支撑线并撑开两端、内圈收拢→TAB 后沿竖边 3 段环切，选中间一圈 `S Y 0.5` 压出凹槽，选两端 4 个中点 `SOFT S Y 1.6 0.8` 撑回→束带立方体缩放应用后倒角 0.08 米 4 段→平面立起缩小挤出三段并逐段左摆，镜像、实体化 0.025 米，纵切一刀把底边中点 `G Z 0.15` 剪出燕尾，中间一排 `G Y -0.1` 弯出弧线，细分上移到实体化之前，最后对燕尾两斜边 `ECREASE 1`、三个顶点 `VCREASE 1`。材质为单一酒红缎面（`color`），不再使用 `colors`。
- 蝴蝶结教学与几何检查：5 章 `prep` / `result` 说明 X 左右、Y 前后、Z 上下的空间意图、对称面、需要变形与保留的部位及实测尺寸；全部 `CUT`、`LOOP`、关键 `EDGE` / `VERT` 选择带步骤级 `expect`，每章末尾用章节级 `expect` 校验蝴蝶结/束带/飘带的求值包围盒、XYZ（飘带仅 X）对称、中央收腰比例与燕尾缺口深度。提示细化集中在 CUT / LOOP / SOFT（并修正 VERT 选点提示），与按键逐行对应，不改变 78 步、288 个暂停点和学员操作。

## 圆环与线框课程（courses/skirt）

`python studio.py build skirt` 构建 JK 百褶裙（85 步 9 章，从基础轮廓、三维挤出、裙摆渐变分段、To Sphere 褶皱深度、独立裙腰、细分与边折痕、深蓝材质与 4 圈环切双白线，到比例编辑裙摆微起伏）。下面是这节课用到的主要能力。

- `CIRC` 添加 32 顶点、半径 1 m、无填充的圆环（线框）。`CRAD 0.16` 紧跟 CIRC，演示 F9「添加圆环」把半径改为 0.16 m；数值自动写入按键和提示。线框网格在 mesh.json 中以「每顶点重复 3 次」的退化三角形保存，导出末端的流形检查放宽为允许边界边（开放曲面）。
- 无面线框在视口里用浅色线 + 金色选中线绘制，并在物体模式显示；进入编辑模式后照常按「黑线金点」叠加。
- `TOP`（小键盘. 小键盘7）、`FRONT`（小键盘1）只切视角，可放在任意模式；步骤不写 `view` 时分别默认 `view:[0,90]`、`[0,0]`，显式 `view` 优先。仰角 90° 为顶视、0° 为正视；仰角接近 0° 时着色器自动关闭地面网格、红绿轴线与投影。
- `VMODE`（1）顶点选择模式、`ALL`（A）全选、`DESEL`（Alt+A）仅取消全选并保持当前模式、`CHECKER`（F3 间隔式弃选 Enter）按极角排序隔一个留一个；完整闭合等分环可用 `CHECKER N`（N=2..32，顶点总数可被 N 整除），原生 F3 一次后 F9 设置选中数量 1、弃选数量 N−1、偏移 N−1，并对齐活动点、核对相位。不要对已断开的选区重复原生 Checker。
- 编辑模式下的 `S 0.85`、`S 1.65` 缩放当前选中的顶点（轴心为选中顶点中点），与物体模式 S 共用命令；`S XY 1.08` 通过 `Shift+Z` 排除 Z 轴，仅缩放 XY，插值复用 origins 机制。
- 取景 `fit` 对包围盒最大边小于 1 m 的物体不再套用 227 的上限，取景由画布边距约束；大尺寸课程取景不变；线框网格没有三角面时，导出与 check 用顶点重复的退化三角形对齐 origins/triangles，check 额外断言 CHECKER 后选区按步长缩减且无边、面被选中。
- `CUT` 与 `CUT 3`（Ctrl+R 后滚轮指定条数再左键）支持一次环切多条边，`LOOP` 支持 `Alt+左键` 选整圈边/面环；`RING`（Ctrl+Alt+左键）沿纵向选 Edge Ring，`FLOOP`（Alt+左键）选一圈面环，`FADD`（Shift+Alt+左键）追加相邻面环。
- `TS 1` 用 `Shift+Alt+S` 做 To Sphere（球形化系数 0–1），`CREASE 0.8` 用 `Shift+E` 设置边折痕权重，`PG Z 0.008 0.13` 开启 `O` 比例编辑后沿 Z 移动并给出影响半径（米），视口叠加影响半径圆环。
- `DUPE` 用 `Shift+D` 原地复制并保留原网格（右键取消移动），`SEP` 用 `P → 分离 → 选中项` 把选中的裙腰拆成独立物体（新物体复用步骤的 object 名，原对象保持编辑模式），`PICK 裙身` 在物体模式切换活动物体。
- `SOLID 0.004 0` 在物体模式添加实体化修改器（厚度与偏移，偏移 0 居中对称），`BEVMOD 0.001 2 30` 添加带 2 段、角度限制 30° 的倒角修改器，`SUBLEVEL 2` 修改已有细分曲面修改器的视图层级。
- 顶层 `materials` 声明最多 8 个材质槽（name + 0–1 的 color，可选 roughness、metallic，均 0–1）；`MATNEW M_Skirt_Navy`（材质属性→新建→命名）、`MATCOLOR M_Skirt_Navy`（基础色→十六进制 `#RRGGBB`→确认）与 `MATPROP M_Skirt_Navy`（粗糙度/金属度→输入→确认）在视频里逐步演示材质属性面板，导出时分别把基础色与粗糙度/金属度写入 Principled BSDF；命令参数可写稳定材质名（如 `M_Skirt_Navy`，编译期解析为调色板/Blender 槽位）或数字槽号（兼容旧课程）。裙课第 7 章用 `MATNEW M_Skirt_Navy → MATCOLOR M_Skirt_Navy → MATPROP M_Skirt_Navy（0.75/0）→ MAT M_Skirt_Navy` 上深蓝裙身，第 8 章在编辑模式选两圈面后 `MATNEW M_Skirt_White → MATCOLOR M_Skirt_White → MATPROP M_Skirt_White（0.70/0）→ MAT M_Skirt_White` 上白线，`MAT` 给选中对象/面指定材质槽，`LINKMAT M_Skirt_Navy`（Ctrl+L 关联材质：先选目标物体，再 Shift 加选源物体，把活动物体材质槽复制给目标；引擎把当前物体全部面指定到对应槽）。导出 mesh.json 第 7 列写面材质索引，GPU 用单独一趟 `matgeo` 材质索引纹理 + `mats[8]` 调色板逐面着色；与原 per-object `colors` 的 `tint[8]` 共存：物体色作底，面材质槽非 0 时覆盖。
- `PS 0.86 0.45` 保留比例编辑缩放（`O` 开启、`S` 加数值、第二参数为影响半径）；`SPLIT`/`WIRE` 仍可继续作为旧课程可选能力使用。
