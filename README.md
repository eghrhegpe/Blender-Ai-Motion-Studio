# Blender AI Motion Studio

**AI 能做出一个蝴蝶结。但它到底是怎么把腰收出来的？**

![真实 Blender 课程节选：立方体压薄拉长、中央环切、收腰细分，最后亮出带燕尾的蝴蝶结。](docs/media/bow-preview.gif)

*蝴蝶结课约 10 秒节选。画面根据 Blender 实际执行后的快照重绘，中间步骤有跳切。*

[看完整 78 步课程源](courses/bow/bow.json) · [在 Blender 里重跑这个蝴蝶结](#复现这个蝴蝶结)

Motion Studio 把 AI 编写的建模步骤做成可复现的 Blender 跟练课程。它交付的不只是一份 `.blend`：浏览器里能看到每一步按了什么键、选了哪里、模型怎么变；离线包里还有独立回放脚本，能让 Blender 按原步骤重新生成可编辑模型。

- **想学建模：**解压离线包，打开 `index.html`。可以逐帧回看、旋转视角、切换线框，对照操作前后的几何与拓扑，再回 Blender 跟做。
- **想复现或继续改：**打开 `model.blend` 继续编辑，或用 `replay.py` 在 Blender 中从空场景重跑。正式构建与独立回放使用同一份冻结的课程步骤和执行代码。

演示画面由 Blender 执行后的快照重绘，不是原生界面录屏；跟练页也不会读取你在 Blender 里的操作。

**本页结构：** [一、看课与跟练](#一看课与跟练) · [二、写课程](#二写课程) · [三、构建、发布与维护](#三构建发布与维护) · [四、项目原则与致谢](#四项目原则与致谢)

**按任务找入口：**[逐帧跟练](#逐帧跟练) · [课程库](#查看与存放课程) · [原生重放](#复现这个蝴蝶结) · [写课程](#写一节课) · [命令参考](#命令和显示) · [构建与打包](#构建与打包课程) · [生成分享素材](#分享素材) · [派生静态站](#静态站)。

**按角色找文档：**

| 角色 | 先看 |
| --- | --- |
| 学课程、跟练 | [逐帧跟练](#逐帧跟练) · [查看与存放课程](#查看与存放课程) · [START.txt](docs/START.txt) |
| 写或改课程 | [写一节课](#写一节课) · [命令和显示](#命令和显示) · [建模提示词](docs/MODELING.md) · [课程工作流 Skill](.agents/skills/motion-studio-course/SKILL.md) |
| 改引擎、渲染或测试 | [架构边界](docs/ARCHITECTURE.md) · [性能显微镜（性能哨兵）与复现](docs/PERFORMANCE.md) · [回归测试](#回归测试) · [贡献指南](.github/CONTRIBUTING.md) |
| 发布、维护与交接 | [课程节奏与成片记录](docs/COURSE-PACING.md) · [拓扑原语交接](docs/TOPOLOGY_OPS_HANDOFF.md) · [云主机交接](docs/CLOUD_DEV.md) · [素材出处](docs/SOURCES.md) · [静态站](docs/SITE.md) · [许可范围](docs/LICENSE-SCOPE.md) |

给 AI 编写、验证或交付课程时，可使用仓库里的 [课程工作流 Skill](.agents/skills/motion-studio-course/SKILL.md)。命令参数、查看器操作和技术约定仍以本文档为准。

**仓库布局：**根目录只保留入口脚本和仓库级说明：`studio.py`（预览、构建、打包）、`run_tests.py`（回归测试总入口）、`README.md` 与 `LICENSE`。其余文件按职责收拢：`.github/` 放贡献指南、安全策略、行为准则等 GitHub 社区文件与 Pages 工作流，`tests/` 放测试与夹具，`scripts/` 放课程库与静态站生成器，`perf/` 放性能探针、基准脚本与契约，`engine/` 放执行与渲染引擎，`courses/` 放课程源，`docs/` 放建模、架构、许可范围与交接文档。根目录白名单由 `tests/test_repo_layout.py` 阻塞门禁守住；新增顶层条目需同步更新白名单与本段说明。

**许可：**项目自有源码按 [MIT](LICENSE) 授权；课程、独立文档、图片、视频等不在本次授权内，见[许可范围](docs/LICENSE-SCOPE.md)。

## 一、看课与跟练

### 查看与存放课程

运行 `python scripts/course_library.py`，然后双击 `releases/index.html`。课程库按题材分组、组内按操作量从少到多排列（操作量 = 步数 + 数值输入字符数：≤100 入门、≤200 进阶、>200 挑战），每个课程再按数字版本列出跟练页、离线 ZIP、可编辑模型和独立回放。题材只记在 `courses/catalog.json`，不挪动课程目录、也不改课程 JSON，已有构建回执不会失效；同名课程可用 `catalog.json` 里的 `display` 字段给学员侧显示名加后缀（如「高脚花器（薄壳版）」），源文件标题保持不变；`status` 标 `formal` / `baseline` / `experiment`，非正式课在课程库里标注「对照基线 / 实验版 · 已由 <课程> 取代」并排在正式课之后，`hidden: true` 的中间实验不进入课程库和站点课程目录（课程源仍保留，可单独 `preview` / `build`）；没登记的课程归到「未分类」。用过 `studio.py pack --dest` 的话，生成索引时也传同一个 `--dest`。增删版本后重新运行；索引和版本子目录一起移动时仍可离线访问。

- `courses/` 是可复现的课程源，随 Git 保存；`courses/catalog.json` 只供课程库分组，不参与构建和回执校验。
- `build/` 是工作区，日常跟练和分发不要依赖它。
- `releases/<课程>-<版本>/` 是正式成品，单独备份；跨机器分享用对应的离线 ZIP。查看器本身不联网、不搬文件，索引不代替回执或内容校验。

### 逐帧跟练

解压后用支持 WebGL 2 的浏览器打开 index.html。左侧为操作过程，右侧根据视频呈现帧显示 Blender 快照和教学插值，片头预览成品。可用步骤目录、横向步骤卡或共享进度条跳转。拖动进度条会暂停，点步骤卡会从本步开头播放。

左键旋转、滚轮缩放、右键平移、双击复位。线框叠加 Blender 原始边，单独看只显示当前操作对象。切换步骤保留视角，切换单独查看时重新取景。几何数据内嵌在页面里，无需联网。旧构建需要重新导出 wire.json 才能生成新版页面。

左右方向键或 ±1 帧可暂停并逐帧检查。操作前、操作后分别跳到当前步骤首帧和末帧。视频原生控件和下拉菜单获得焦点时保留各自的键盘行为。帧号从 0 开始。推荐用办公桌第 35 步观察抽屉推进，第 62 步检查倒角。

#### Lesson IR v1

Blender 导出几何与拓扑。engine/lesson_ir.py 将整数帧映射到步骤、按键、动作相位和场景时间，snapshot 选择 Blender 快照。视频和 web_track.py 共用该采样器和 film.data。教学插值只影响显示。网页按视频呈现时间查找最近的状态，缺少视频帧回调时按播放时钟估算。片头片尾展示成品，视频转场、指针、材质与相机不绑定到自由观察视图。

构建目录的 lesson.ir.json 含 steps 和稀疏 track。记录按 [起始帧, 从零计的步骤, 快照号, 活动物体世界坐标覆盖或 null, 顶点边面选区] 排列，快照 0 是空场景。页面内嵌轨道和几何库。修改器导致编辑笼与求值网格计数不同时跳过选区。运行 python tests/test_sync.py build/desk/desk.json 对照所有帧的三角形位置和适用选区，浏览器回归见 tests/test_lessons.py --edge。

### 自动运镜

右侧「自动聚焦」依据 Blender 选区和目标点取景。普通过渡 22 帧，倒角推近 30 帧，退出编辑模式用 36 帧恢复全景和周围物体的不透明度。镜头按视频帧号采样，支持反向定位。启用系统减少动态效果时直接切换机位。

拖动可接管角度，滚轮和右键可调整缩放及平移，双击复位并恢复自动朝向。用办公桌第 24–25、61–64 步检查转场。执行 `python -m pip install --group dev` 后运行 python tests/test_focus.py releases/desk-V19/index.html 可用 Edge 复测镜头和交互。

### 复现这个蝴蝶结

想直接得到可编辑的模型？在项目根目录运行：

```sh
python engine/native_replay.py courses/bow/bow.json --out bow-replay.py
blender -b --factory-startup --python-exit-code 1 --python bow-replay.py -- --output bow-replay-out
```

在 Blender 里打开 `bow-replay-out/model.blend`。生成的 `bow-replay.py` 可单独带走。想看完整跟练页，按下面的构建要求准备环境后，运行 `python studio.py build bow`，再打开 `build/bow/output/bow/index.html`。

## 二、写课程

### 写一节课

建立 courses/block/block.json，目录名和文件名相同，使用英文字母、数字和短横线。保存为 UTF-8。新课程在 `courses/catalog.json` 的 `courses` 里补一条分类（`categories` 先定义 id），否则课程库会先归到「未分类」。下面是可直接运行的完整脚本。

~~~json
{
  "title": "方块",
  "chapters": [{
    "title": "形状",
    "steps": [
      {"cmd":"ADD","title":"添加方块"},
      {"cmd":"S Z 0.3","title":"压薄方块"}
    ]
  }]
}
~~~

运行 python studio.py build block。课程自动发现，无需登记。python tests/test_course.py 在临时目录用这两步测试完整链路和错误处理。

### 命令和显示

- 首步 ADD、CYL、TOR 分别添加立方体、圆柱、圆环。object 可命名新物体。始终操作最后添加或复制的对象。
- G X 1 移动，S 0.5 等比缩放，S Z 2 单轴缩放，R X -15 旋转，D Y -1.6 复制后移动。轴用全局 X、Y、Z，距离用米，角度用度。数值使用普通十进制，缩放为正。
- 每步用 cmd 与 title。按键、提示、数值前缀、暂停点自动生成。hints 可逐行覆盖提示，长度与操作行数一致。view 如 [71,14] 指定方位角与仰角，从本步延续到下次变更。
- 顶层 number 为字符串，subtitle、closing、summary 控制片头片尾。hero 为起始方位、结束方位、俯角。color 为三个 0–1 色值，material 可选 satin、用于圆柱的 glaze，或降低镜面高光、拉宽高光衰减以表现棉布的 fabric。colors 可选，把物体名映射到三个 0–1 色值，片头片尾按物体分别上色，未列出的物体沿用 color。材质仅作视频预览。
- 后台 Blender 通过 bpy 和 BMesh 执行几何操作，保存网格快照和 model.blend。视频按快照重绘视口、鼠标轨迹和按键，画面不代表原生界面的点击命中测试。跟练页按预设时间暂停，不读取学员的 Blender 操作。成品带提示音，无旁白。

### 编辑模式：环切与倒角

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

- TAB 至 EXIT 作用在当前物体，可在一节课中反复使用。APPLY 在物体模式下应用缩放。BEVEL 参数为米和段数，要求单位缩放、有效的边选择，宽度由作者根据相邻面间距决定。
- near 使用当前网格的局部包围盒，最小值、中心、最大值依次为 -1、0、1。VERT 取最近顶点，EDGE 取中点最近的边，可用 axis 限定平行方向。FACE 按局部有向法线筛选（默认阈值 0.999，可用 normal_tol 设为 0–1 之间的值以选中曲面侧片），缺少 near 时选最外面的面；FACE 写 near 时，点击点落在该面平面内映射点（位于凸多边形内时采用），用于绕开立柱等遮挡选目标面。VERT、EDGE、FACE 的 near 还可传坐标数组，按多个目标做 Shift 加选（如整列顶点或相邻面片）。near 尽量对准目标边中点，避免等距。检查器会从相机方向检测鼠标落点是否被三角面遮住。步骤级 `expect` 可在 `CUT`（`edges` 校验新选中边数，`radius` 与 `height` 校验世界坐标下距 Z 轴的半径和切线高度）、`LOOP` / `EDGE`（`edges` 校验选中边数）、`VERT`（`verts` 校验选中顶点数）以及编辑模式 `S`（`selection_world_span_ratio` 校验同一选区沿世界轴的跨度比）上声明；数量或比例不符时检查器直接报出第几步、期望值与实际值，见 `courses/bow/bow.json` 与 `cup.json`。
- `FILL`（F）把选中的单条闭合边界环填成一个 n-gon，要求编辑模式、选中边全部是边界边且每个顶点恰好连接两条选中边；顶点与边数量不变、面数 +1。`DELETE_FACE`（X → 仅面）只删除选中面并保留顶点与边，随后切到边选择模式并选中留下的边界环。两者只允许编辑模式，失败时直接报错，不猜测选区。示例见 `courses/lamp/lamp.json`（删底面开口）与 `courses/goblet/goblet.json`（F 封底）。
- `DEL`（X → F）删除当前选中面，删掉挤出端面即可留下开放袖口（示例见 `courses/tshirt-b/tshirt-b.json`、`courses/tshirt-d/tshirt-d.json`）。
- 章节级 `expect` 写在课程 JSON 的每个章节对象下，以物体名为键，在章节最后一步完成后对 Blender 求值网格（世界坐标，含修改器）检查：`size` / `center` 与 `tol`（默认 0.01 米）校验包围盒尺寸与中心，`symmetric` 列出 `X`/`Y`/`Z`（镜像最近点最大误差不超过 0.005 米），`waist` 用 `across`/`along`/`ratio`/`tol` 校验跨 `across` 轴中央 1% 薄片沿 `along` 轴的跨度比，`notch` 用 `across`/`along`/`depth`/`tol` 校验左右半底部带中线缺口深度，`modifiers` 精确比较按顺序的修改器类型列表（如 `["SUBSURF","SOLIDIFY","BEVEL"]`），`rays` 对求值网格做射线求交（每项含 `from`/`dir`/`hits`，可选 `name`/`tol`；`hits` 为排序去重的正距离列表，`[]` 表示期望不命中），`topology` 是通用拓扑契约，可含 `components`（连通分量数）、`boundaries`（开放边界环数）、`euler`（V−E+F 欧拉示性数）、`nonmanifold_edges`（被超过两个三角面共享的边数）、`degenerate_faces`（面积不大于 1e-12 平方米的三角面数）、`self_intersections`（不共享顶点的三角面相交对数），边界必须由闭合环组成（例如实体化前开放衣身可断言 4 个开口环、实体化后可断言闭合单连通）。修改器栈按步骤写入 `build/<id>/output/<id>/stacks.json`。检查失败会报出章节号、物体名、实际值与期望值；它只校验结果，不增加学员操作，也不改变步骤、按键或暂停点。
- CUT 从种子边沿四边面的对边扩展，执行一次居中环切。LOOP 沿四价顶点追踪不共享面的相邻边，遇到极点停止。BOUNDARY 从单个选中面切换到边选择，near 指定放大位置。三角面、复杂极点、多面区域和自交情况不保证与交互式 Blender 一致。
- `PIVOT CURSOR` / `PIVOT MEDIAN` 切换变换轴心点（按键 `. → 3D 游标` / `. → 中点`），影响物体模式与编辑模式的旋转与缩放；`PIVOT CURSOR` 时以 3D 游标为轴心（导出设置 `transform_pivot_point`，无头 Blender 的 `transform.resize/rotate` 额外通过 `center_override` 按游标定位）。顶层可选 `"cursor":[x,y,z]` 指定初始 3D 游标（默认世界原点）；`tests/test_primitives_stress.py` 覆盖原点/非原点游标、物体与编辑模式、对象平移旋转、轴心恢复。
- `BEND <axis> <angle>` 在物体模式给当前物体添加简易变形（`SIMPLE_DEFORM`，`deform_method='BEND'`）修改器：轴仅接受 `X/Y/Z`，角度为 −360..360 的非零数；按键 `扳手 → 添加修改器 → 简易变形 → 角度 <angle>`。`tests/test_primitives_stress.py` 验证 X/Y/Z 三轴、负角度、连续叠放两次弯曲以及带对象平移旋转的弯曲。
- `MODAPPLY` 在物体模式执行 `Ctrl+A → 应用修改器`，按修改器顺序应用当前物体的全部修改器；没有修改器时直接报错，不会静默空转。
- I 0.1 和 E Z -1.8 分别示范内插和轴向挤出。RAD 紧跟 TOR。CYL 默认 32 边，vertices 可用于变更几何测试，非默认边数不会自动演示 F9。网格变化使用实际 Blender 快照，中间帧采用插值。选区和鼠标根据当前步骤的几何坐标生成。
- G/S/R 在编辑模式下也可用，只作用于当前选中的顶点/边/环线（如 LOOP 之后 G X 0.3 把环线推远，S Z 1.2 把环线撑高）。物体态快照取修改器求值后的网格，SUB 1..3 添加细分曲面修改器（Ctrl+1/2/3），SMOOTH 对当前物体全部面开启平滑着色（右键 → 平滑着色）。二者只允许在物体模式。示例见 courses/bow/bow.json（蝴蝶结 V2：压扁→居中环切收腰→二级细分→多刀环切撑翼与褶皱→压槽与比例编辑→束带倒角→飘带挤出镜像实体化纵切弯弧→折痕，共 78 步 5 章）。
- python tests/test_edits.py 测试不同边数、重复切割、单边倒角、无效命令、PIVOT/BEND/MODAPPLY 通用原语，以及步骤/章节 expect 的失败反例（选择数量不符、尺寸实测、不对称、字段非法、连通/边界/欧拉数/退化面/自相交拓扑契约）。python tests/test_primitives_stress.py 覆盖通用原语压力矩阵；python tests/test_tshirt_d.py 校验正式 T 恤 D 的 49 步/240 暂停点、拓扑与原生重放；python tests/test_topology_ops.py 端到端验证 DELETE_FACE / FILL 的网格、拓扑、封闭性与非法用法，以及 chapter expect 的 modifiers / rays 正反例；python tests/test_cage_surface.py 对比当前带回退的分格最近面投影与原全批次参考循环。python tests/test_course.py 测试独立构建与打包。build/<id>/output/<id>/topology.json 按步骤索引记录几何、选区和鼠标目标，stacks.json 记录每步各对象的修改器顺序。

### 进阶建模命令：蝴蝶结案例

蝴蝶结第 8–9 步：选中中央一圈后，沿 Z 收到原高度的 25%，Y 向厚度不变。课程用 `expect.selection_world_span_ratio` 声明这个几何预期，`engine/check.py` 从同一选区的前后快照核对，不从指令反推。如果把 Z 误写成 Y，即使四个顶点全选对，也会报错。

第 64–66 步可用 `python courses/bow/notch_evidence.py <模型输出目录>/topology.json` 查看只读证据：新切出的飘带底边中点、两端顶点和抬升量。它检查编辑网格，不拿镜像、细分后的外观替代选点验证。两处都可用 `python tests/test_bow_intent.py --blender <路径>` 复测正确样本和跑得完却选错轴/顶点的负例。

研究用途：[燕尾几何迁移盲测](courses/bow/TRANSFER.md)可选择运行，不属于课程。


按真实教程结构重写 `courses/bow/bow.json`（78 步、5 章、3 个物体、288 个暂停点），并在引擎里补齐它用到的命令。不复用这些命令的既有课程产物不变。

- `PLANE`：Shift+A → 网格 → 平面（2×2 m），进入 `primitives` 菜单与提示。
- `CUT` 可选 `cuts: 1..5`（悬停竖边滚动滚轮多段环切）：一次切出多圈。`mesh_ops.cut` 先沿条带边（方向归一到坐标字典序，保证跨面两端分数 t 一致）细分，再取「两端都在新顶点上且 t 相同」的跨面新边作为选中环；CLOSED 条带得到若干圈，开放条带（如飘带燕尾纵切）得到开放链。check 的新顶点数断言放宽为 `新顶点 − 旧顶点 ≥ 新选中边数 > 0`。
- `VERT` / `EDGE` 的 `near` 可写嵌套列表（如 `[[-0.3,-1,0.04],[0.14,-1,0.04]]`）依次点选多个目标，仅这两种选择器支持。鼠标落点与可见性取第一个目标，其余选中元素一起高亮。
- `MIRROR`（镜像修改器，只开 X；默认不合并，`MIRROR 0.001` 开启按阈值焊接中线）、`ROUND w n`（倒角修改器，宽度 w 米、n 段、角度限制 30°）、`SOLIDIFY t`（实体化修改器，厚度 t 米、偏移 0、封边）、`MODUP`（把最后一个修改器上移一位，用于细分曲面挪到实体化之前）。四者只允许物体模式，时间轴给三键菜单流程，快照在相位 0.55 切换。
- `ECREASE w`（Shift+E 边折痕，默认 1）、`VCREASE w`（F3 顶点折痕，默认 1）：在当前选边/选点写入 Blender 5 的 `crease_edge` / `crease_vert` 浮点属性；新建属性层后重新读取 bmesh 再赋值。`ECREASE` 按键 3 行、`VCREASE` 4 行，沿用 Enter 类通用时间轴（任意长度按键列表都能逐行亮起）。
- `SOFT S Y 1.6 0.8`：比例编辑缩放，参数为 `S 轴 倍率 半径(米)`，对应 `use_proportional_edit=True, proportional_edit_falloff='SMOOTH', proportional_size=半径`；形变插值复用 origins 机制，细分后的求值网格按最近控制笼顶点的位移跟随。
- 可见性检查放宽：同一物体的三角面只有在目标后方不超过 5 厘米时才忽略（实体化薄壳包住控制笼、细分求值面略缩），其他物体与更大深度的自遮挡仍报 Hidden target；test_edits 的反例照旧拦截。
- 蝴蝶结 V2 流程：立方体编辑模式压成 3×0.3×1.2 并居中环切收腰→二级细分平滑→4 刀环切出 7 圈支撑线并撑开两端、内圈收拢→TAB 后沿竖边 3 段环切，选中间一圈 `S Y 0.5` 压出凹槽，选两端 4 个中点 `SOFT S Y 1.6 0.8` 撑回→束带立方体缩放应用后倒角 0.08 米 4 段→平面立起缩小挤出三段并逐段左摆，镜像、实体化 0.025 米，纵切一刀把底边中点 `G Z 0.15` 剪出燕尾，中间一排 `G Y -0.1` 弯出弧线，细分上移到实体化之前，最后对燕尾两斜边 `ECREASE 1`、三个顶点 `VCREASE 1`。材质为单一酒红缎面（`color`），不再使用 `colors`。
- 蝴蝶结教学与几何检查：5 章 `prep` / `result` 说明 X 左右、Y 前后、Z 上下的空间意图、对称面、需要变形与保留的部位及实测尺寸；全部 `CUT`、`LOOP`、关键 `EDGE` / `VERT` 选择带步骤级 `expect`，每章末尾用章节级 `expect` 校验蝴蝶结/束带/飘带的求值包围盒、XYZ（飘带仅 X）对称、中央收腰比例与燕尾缺口深度。提示细化集中在 CUT / LOOP / SOFT（并修正 VERT 选点提示），与按键逐行对应，不改变 78 步、288 个暂停点和学员操作。

### 圆环与线框课程（courses/skirt）

`python studio.py build skirt` 构建 JK 百褶裙（76 步 9 章，从基础轮廓、三维挤出、裙摆渐变分段、To Sphere 褶皱深度、独立裙腰、细分与边折痕、深蓝材质与 4 圈环切双白线，到比例编辑裙摆微起伏）。下面是这节课用到的主要能力。

- `CIRC` 添加 32 顶点、半径 1 m、无填充的圆环（线框）。`CRAD 0.16` 紧跟 CIRC，演示 F9「添加圆环」把半径改为 0.16 m；数值自动写入按键和提示。线框网格在 mesh.json 中以「每顶点重复 3 次」的退化三角形保存，导出末端的流形检查放宽为允许边界边（开放曲面）。
- 无面线框在视口里用浅色线 + 金色选中线绘制，并在物体模式显示；进入编辑模式后照常按「黑线金点」叠加。
- `TOP`（小键盘. 小键盘7）、`FRONT`（小键盘1）只切视角，可放在任意模式。仰角 90° 为顶视、0° 为正视；仰角接近 0° 时着色器自动关闭地面网格、红绿轴线与投影。
- `VMODE`（1）顶点选择模式、`ALL`（A）全选、`DESEL`（Alt+A）仅取消全选并保持当前模式、`CHECKER`（F3 间隔式弃选 Enter）按极角排序隔一个留一个，F3 搜索框在右栏按键高亮前后显示。
- 编辑模式下的 `S 0.85`、`S 1.65` 缩放当前选中的顶点（轴心为选中顶点中点），与物体模式 S 共用命令；`S XY 1.08` 通过 `Shift+Z` 排除 Z 轴，仅缩放 XY，插值复用 origins 机制。
- 取景 `fit` 对包围盒最大边小于 1 m 的物体不再套用 227 的上限，取景由画布边距约束；大尺寸课程取景不变；线框网格没有三角面时，导出与 check 用顶点重复的退化三角形对齐 origins/triangles，check 额外断言 CHECKER 后选区减半且无边、面被选中。
- `CUT` 与 `CUT 3`（Ctrl+R 后滚轮指定条数再左键）支持一次环切多条边，`LOOP` 支持 `Alt+左键` 选整圈边/面环；`RING`（Ctrl+Alt+左键）沿纵向选 Edge Ring，`FLOOP`（Alt+左键）选一圈面环，`FADD`（Shift+Alt+左键）追加相邻面环。
- `TS 1` 用 `Shift+Alt+S` 做 To Sphere（球形化系数 0–1），`CREASE 0.8` 用 `Shift+E` 设置边折痕权重，`PG Z 0.008 0.13` 开启 `O` 比例编辑后沿 Z 移动并给出影响半径（米），视口叠加影响半径圆环。
- `DUPE` 用 `Shift+D` 原地复制并保留原网格（右键取消移动），`SEP` 用 `P → 分离 → 选中项` 把选中的裙腰拆成独立物体（新物体复用步骤的 object 名，原对象保持编辑模式），`PICK 裙身` 在物体模式切换活动物体。
- `SOLID 0.004 0` 在物体模式添加实体化修改器（厚度与偏移，偏移 0 居中对称），`BEVMOD 0.001 2 30` 添加带 2 段、角度限制 30° 的倒角修改器，`SUBLEVEL 2` 修改已有细分曲面修改器的视图层级。
- 顶层 `materials` 声明最多 8 个材质槽（name + 0–1 的 color）；`MAT 1` 给选中对象/面指定材质槽，`LINKMAT 1`（Ctrl+L 关联材质）把当前对象全部分配到指定材质槽。导出 mesh.json 第 7 列写面材质索引，GPU 用单独一趟 `matgeo` 材质索引纹理 + `mats[8]` 调色板逐面着色；与原 per-object `colors` 的 `tint[8]` 共存：物体色作底，面材质槽非 0 时覆盖。
- `PS 0.86 0.45` 保留比例编辑缩放（`O` 开启、`S` 加数值、第二参数为影响半径）；`SPLIT`/`WIRE` 仍可继续作为旧课程可选能力使用。

### 短袖 T 恤正式版 D（courses/tshirt-d）

`python studio.py build tshirt-d` 构建正式版 D（49 步 6 章，240 个暂停点，章节步数 9/7/17/11/4/1）：以 C 的通用建模方法为主线——平面按弧长 0.4398 m 定宽、5+4 次环切得到 42 顶点控制网格，`BEND Z 180` + `MODAPPLY` 整体弯成半圆，`S Y 0.571` 压出椭圆纵深，`PIVOT CURSOR` 以世界原点为轴心收出下摆/腰线/肩线/领围后再 `PIVOT MEDIAN`——完整继承 B2 造型：肩线上抬、`E Z 0.016` 连续挤出领边、前领 4+2 点局部 `VERT` 压低成前低后高圆领、肩侧三段 `E X` 挤出并累计下垂的自然垂袖、`DEL` 留袖口、`MIRROR 0.001` 焊接、`SUB 2`、`SMOOTH`、`SOLIDIFY 0.003` 与顶层 `fabric` 材质。禁止逐列搬点和手工中线补偿，无 T 恤专用宏。

- 验收（`tests/test_tshirt_d.py`，已列入 `run_tests.py` 默认门禁）：49 步 / 240 暂停点；数值字面量 31 token / 135 字符；VERT 仅 2 步共 6 点；第 3 章无 `G X`。实体化前 1734v/1664f、1 分量、4 边界环（48+48+24+24 边）、Euler −2；最终 3468v/3472f、1 分量、Euler −4、非流形 0、自相交 0、体积 0.002985 m³、壁厚中位 2.87 mm（p90 2.97 mm）。原生重放与 preview 表面 Hausdorff 1.37e-7 m；D 与 B2 表面 Hausdorff 0.000248 m（0.25 mm，来自 `0.4398/0.571` 三位小数裁剪）。
- 通用能力：`PIVOT CURSOR|MEDIAN`、`BEND <axis> <angle>`、`MODAPPLY`、顶层可选 `"cursor":[x,y,z]`；`tests/test_primitives_stress.py` 覆盖原点/非原点游标、物体与编辑模式、对象平移旋转、X/Y/Z 三轴、负角度、连续弯曲、轴心恢复与 MODAPPLY 无修改器报错。`FILL` / `DELETE_FACE` 与既有 `DEL` 并存；章节 `expect` 同时支持 `topology`、`modifiers`、`rays`。
- 完整构建与离线包：`build tshirt-d` 真实渲染 4363 帧、145.4 s H.264/AAC 成片（1440×810，30 fps），`ffmpeg -xerror` 全量解码通过；`pack tshirt-d --version V4` 生成 `releases/tshirt-d-V4/tshirt-d-V4-offline.zip`（9.63 MB），完整解压后 `lesson.mp4` 解码、`verify_web.py`（真实 MP4 `readyState=4`、新原语与 DEL 等 11 个代表步骤 HUD 标题/按键逐项一致、无横向溢出）和 `tests/test_viewer_keyboard.py` 均通过；解压出的 `replay.py` 在全新 Blender 5.2.5 重放 49 步无 `.incomplete`。HUD 截断通过缩短第 2 章缩放标题为「压出 0.16 米椭圆纵深」修复，截图见 `courses/tshirt-d/evidence/web_hud_d.png`。
- 对照与证据：[courses/tshirt-d/REPORT.md](courses/tshirt-d/REPORT.md)、`courses/tshirt-d/evidence/`（B/B2/C/D 同机位八类视图拼图 `compare_B_B2_C_D_views.png` 与 `compare_B_B2_C_D_details.png`、审计、指标、性能探针、构建/打包/浏览器验证记录）。
- 复现：`python run_tests.py --keep-going --blender <blender>`；`python studio.py build tshirt-d --blender <blender>`；`python studio.py pack tshirt-d --version V4`；`python courses/tshirt-d/tools/verify_web.py build/tshirt-d/output/tshirt-d/index.html /tmp/webcheck --chromium <chromium>`。


### 短袖 T 恤历史对照（已由正式版 D 取代）

学员入口只保留正式版 D。以下三版保留在仓库和 `courses/catalog.json` 里作为可复现对照，不再作为正式课程推荐：B 是逐列搬点的对照基线，仍在课程库显示并标注「已由 tshirt-d 取代」；B2、C 是中间实验，`hidden: true` 不进学员课程库与站点课程目录。

#### 方案 B：逐列搬点对照基线（courses/tshirt-b）

`python studio.py preview tshirt-b` 检查连续服装拓扑草案（64 步 7 章，376 个暂停点）：从一张半身平面网格起步，用两次环切分成 7 列 × 6 排，逐列弯成半圈衣身；逐排缩放并补偿中位枢轴位移，收出下摆、腰线、胸围、肩胸过渡与领围；在肩侧选中两块面，向外挤出袖筒并删除端面留下袖口；新增领口前后差章节，下挖前领中点 4.5 cm、前领两侧过渡点 1.2 cm，后领保持高位；随后 `MIRROR 0.001` 镜像并焊接中线，`SUB 2` 细分，`SOLIDIFY 0.002` 实体化 2 mm 布料厚度。实体化前 1 连通分量、4 个边界环（领口、两个袖口、下摆）、Euler χ = -2；最终 1 个闭合壳、边界边 0、非流形 0、退化面 0、自相交 0、Euler χ = -4。

- 方案 B 用到的通用原语：`FACE` 支持多个 `near` 目标与 `normal_tol` 法线容差、`DEL` 删除选中面、`MIRROR <阈值>` 开启合并焊接；均为通用建模操作，没有 T 恤专用命令。
- 方案 A 保留在 `course-tshirt` 分支作为对照（84 步 6 章，`courses/tshirt/tshirt.json`）；A/B 对照结论、逐条静态审核核验与核查数据见 `courses/tshirt-b/REPORT.md`，截图在 `courses/tshirt-b/evidence/`。
- 复现预览：`/opt/python3.12/bin/python studio.py preview tshirt-b --blender <blender>`；拓扑审计脚本为 `courses/tshirt-b/tools/audit_blend.py`，对照截图脚本为 `courses/tshirt-b/tools/render_evidence.py`，合成图版脚本为 `courses/tshirt-b/tools/compose_evidence.py`。


#### 方案 C：整体弯曲与原点轴心实验（courses/tshirt-c）

`python studio.py preview tshirt-c` 检查建模方法优化草案（42 步 6 章，188 个暂停点）：几何目标与方案 B 等价，但把第二章 19 步逐列六位小数搬点压缩为 7 步整体弯曲——平面先按目标半椭圆弧长定宽 0.8796 m，`BEND Z 180` + `MODAPPLY` 弯成半圆，再 `S Y 0.571429` 压成 0.32 m 纵深；第三章把 5 次 `G X` 轴心补偿改为开头 `PIVOT CURSOR`、结尾 `PIVOT MEDIAN`，直接以世界原点为轴心缩放。袖部、镜像焊接、细分与实体化沿用 B 的通用原语。

- 新增通用原语：`PIVOT CURSOR|MEDIAN`、`BEND <axis> <angle>`、`MODAPPLY`；没有 T 恤专用宏命令，也没有隐藏真实 Blender 操作。
- 验收：最终 3084 顶点 / 3088 面、1 个连通闭合壳、Euler −4、非流形 0、自相交 0、体积 0.003827 m³，与 B 的 native replay 最大顶点差为 0；实体化前 4 个边界环（领口、下摆、左右袖口）；`MIRROR`/`SUB`/`SOLIDIFY` 与 B 相同。
- 多端一致性与性能：`courses/tshirt-c/REPORT.md`、`courses/tshirt-c/evidence/`（审计、同机位三方案对照、浏览器新操作回放记录与 L0/L1 性能探针）。


#### 方案 B2：造型优化实验（courses/tshirt-b2）

`python studio.py preview tshirt-b2` 检查造型优化草案（64 步 6 章，382 个暂停点，保留 B 的连续分支拓扑）：沿用 7 列 × 6 排半身控制网格与肩侧挤出袖子，只调整控制点与局部步骤——领围收至 0.36 并 `E Z 0.016` 挤出集成领边、`S Y 0.94` 内收；前领中央 4 点下降 0.065 m、两侧 2 点下降 0.030 m 形成前低后高圆领；肩线排上抬 0.035 m；袖子沿 +X 分段挤出并累计下垂约 0.063 m，末端 `S YZ 0.96` 后 `DEL` 留袖口；`MIRROR 0.001` 焊接、`SUB 2`、`SMOOTH`、`SOLIDIFY 0.003` 生成 3 mm 布料厚度。顶层 `material: "fabric"` 走通用低高光织物着色路径（`engine/gpu.py` 的可选 uniform，不改默认 satin/glaze 外观）。

- 验收：实体化前 1 个连通分量、4 个边界环（领口 48 边、下摆 48 边、左右袖口各 24 边）、Euler −2、自相交 0；最终 1 个连通闭合壳、Euler −4、非流形 0、自相交 0、厚度中位数 2.87 mm。第 3、4 章移除 Y 轴完全对称断言；第 5、6 章只保留 X 对称（真实前低后高领口）。
- 对照与证据：[courses/tshirt-b2/REPORT.md](courses/tshirt-b2/REPORT.md)、`courses/tshirt-b2/evidence/`（同机位 B/B2/C 视图、审计、性能探针与浏览器回放记录）。
- 复现：`python studio.py preview tshirt-b2 --blender <blender>`；`courses/tshirt-b2/tools/audit_blend.py` 与 `render_evidence.py` 可复算审计和截图。


### 高脚花器 FILL 正式版（courses/goblet）

`python studio.py preview goblet` 预览 35 步 5 章的高脚花器正式版（1 个物体，207 个暂停点，37 张预览帧）：32 边开放圆环起底，`E Z` + `S XY` 逐圈挤出杯脚、细梗、杯腹与杯口，`LOOP` 选 32 边底部边界环后 `FILL` 补 1 个 n-gon 封底，再 `SUB 1` → `SOLID 0.02 -1` → `SMOOTH` 得到均匀 20 mm 薄壳。第 1 章 `G Z 0.02` 使求值外底落在 z≈0.001 m；第 4 章用 `expect.modifiers []` 与三条射线验证“杯口开放、杯底封闭、控制网格单层杯壁”，第 5 章用 `expect.modifiers ['SUBSURF','SOLIDIFY']` 与四条射线验证双层底、±X 壁厚与开口到底。

- 几何意图验收与对照记录：[courses/goblet/README.md](courses/goblet/README.md)。`python courses/goblet/vessel_probe.py` 实测：闭合、亏格 0、自相交 0、内底 z≈0.021 m / 外底 z≈0.001 m（腔深 1.839 m）、杯腔容积 891.1 L、径向壁厚 19.9–20.3 mm、最小内外表面距离精确 tri-tri 11.64 mm（面中心采样 13.82 mm）、杯脚 15 mm 接触半径 0.46 m、杯脚高差 11.71 mm、13 组控制环 / 8 个语义环匹配。`python courses/goblet/compare_candidates.py` 生成同条件剖面 / 成片 / 证据对照图。
- `python tests/test_goblet_intent.py` 用真实 Blender 跑 FILL 正例与去掉 `FILL` 的负例，并同时复验保留的 cavity 基线（正例 + 去掉挖腔的实体 + 旧开口管草案）；`tests/test_goblet_mutations.py`（19 个证据/真实模型反例，拒绝率 19/19）与 `tests/test_goblet_variants.py`（两变体可见性/契约/原生回放）也已列入 `run_tests.py` 核心门禁。
- 保留对照：[courses/goblet_cavity](courses/goblet_cavity/README.md) 完整保存 44 步 / 228 暂停点的 cavity 挖腔方案及其探针、证据、负例、高脚杯 / 高脚果盘 / 口沿折痕变体与比例迁移表。两版同条件实测：FILL 用少 20.5% 步骤得到更均匀壁厚、更平杯脚与完整内腔，代价是求值面数约为 cavity 的 1.7 倍（3200 面对 1856 面）。
- 保留对照：[courses/goblet_cavity](courses/goblet_cavity/README.md) 完整保存 44 步 / 228 暂停点的 cavity 挖腔方案及其探针、证据、负例、高脚杯 / 高脚果盘 / 口沿折痕变体与比例迁移表。cavity 探针已升级 schema 2：连通泛洪内表面分类、15 个真实拓扑控制环 / 10 个语义环、三口径壁厚（面中心采样 19.66 mm / 法向射线最小 20.06 mm / 精确 tri-tri 真实最小 12.42 mm）与带唯一杯口封盖的杯腔体积 572.9 L（射线交叉校验差 0.01%）；旧报告 6.21 mm 与 586.3 L 分别误把 rim 顶面和唇部算入。两变体第 7 步 `CUT 5` 已补 `near` 并通过 `check.py` 可见性 + 独立 `contracts.json` 验收（高脚杯 266.7 L / 真实最小壁厚 13.33 mm；高脚果盘 415.5 L / 12.33 mm），`CREASE 0.5 / 1.0` 复核后真实最小壁厚反而降至 6.71 / 1.40 mm，已撤回旧「+129%」结论。FILL 探针已升级为同一精确 tri-tri 口径：FILL 11.64 mm（面中心采样 13.82 mm）、cavity 12.42 mm（面中心采样 19.66 mm），可直接比较；求值面数约为 cavity 的 1.7 倍（3200 对 1856）。

### 拓扑编辑课程（courses/lamp 与 courses/goblet）

`python studio.py preview lamp` 预览 44 步 4 章的蘑菇台灯 V3（196 个暂停点）：保留 V2 外观、配色与材质，灯罩在顶面逐圈挤出后用 `FACE` 选底面、`DELETE_FACE` 仅删面留下 32 边开口，再按 `SUBSURF → SOLIDIFY 0.025 → BEVEL 0.012` 得到真实薄壳，并把薄圆柱扩散片嵌入灯罩下沿（z=1.44–1.48 m）。灯罩与花器都用章节级 `expect.rays` 验证“开口/封闭/壁厚”几何意图，用 `expect.modifiers` 验证修改器顺序。

`python courses/lamp/evidence_sheets.py --v2-preview <V2 preview 目录>` 从两份 preview 的求值网格生成 x=0 真实剖面、V2/V3 前后对照与修改器顺序拼图，写到 `build/topology-report/`。改动清单、测试结果、性能拆解与剩余风险见[拓扑原语交接](docs/TOPOLOGY_OPS_HANDOFF.md)。

### 脱离 Motion Studio 重放

从仓库生成单个 Python 文件，然后可把它拷到另一台只装有 Blender 的机器：

```sh
python engine/native_replay.py courses/cup/cup.json --out cup-replay.py
blender --background --factory-startup --python-exit-code 1 --python cup-replay.py -- --output cup-native
```

把 `cup` 换成 `skirt` 可重放百褶裙。不需要课程 JSON、仓库、Node.js、FFmpeg 或另外安装的 Python 包。脚本内嵌生成时的课程和现有建模引擎，不重新实现一份操作解释器。从新开的 Blender 后台进程执行；不要在正在编辑的 Blender 窗口运行。输出目录必须不存在，回放失败不会替换已有成品。

输出包含可编辑的 `model.blend`、逐步几何和选区记录 `mesh.json`、`wire.json`、`topology.json`，以及带实际 Blender 版本和输入摘要的 `replay.json`。如果留下 `.incomplete`，不要使用那份未完成的目录。这个入口验证几何重放，不代替视频、跟练页验收，也不保证对应的 Blender 界面快捷键、选区初始锚点及参数完全等价。

`python tests/test_native_replay.py --blender <路径> --other-blender <第二版路径>` 对照原生导出与独立重放，核对两课的各步几何、选区身份和重新打开成品后的对象；顶点坐标按 5e-6 m 容差做多重集匹配（吸收 Blender 求值约 1 ULP 的浮点抖动），选区和材质计数保持精确，不把顶点索引、三角剖分顺序或 `.blend` 字节作为跨版一致性的标准。

百褶裙第 6 步的原生对照：以圆环 **+X 顶点为活动顶点**，间隔式弃选的间隔设为一选一跳、偏移设为 **1**。在已核对的两版中，偏移 0 也选 16 点，但选中的恰好是另一半。此结论来自原生操作器实测，不是逐鼠标跟练验收。

## 三、构建、发布与维护

### 构建与打包课程
在项目根目录运行，支持 Windows、macOS 与无窗口 Linux。需要 Python 3.12+、Blender 5.2、中文字体（Windows 微软雅黑；Linux Noto Sans CJK SC；macOS 苹方/冬青黑体）、OpenGL 3.3、FFmpeg、Node.js。默认依次从环境变量 `MOTION_STUDIO_BLENDER`、PATH、标准安装位置寻找 Blender，也可用 `--blender` 指定 exe 或命令。Python 依赖声明在 `pyproject.toml` 的 `[dependency-groups]` 中（PEP 735，`pip >= 25.1` 支持 `--group`）：`runtime` 是运行、构建与打包课程所需，`dev` 在其上追加浏览器回归测试用的 Playwright。云主机（Linux）的固定位置、环境清单与复现步骤见 [docs/CLOUD_DEV.md](docs/CLOUD_DEV.md)。

    python -m pip install --group runtime      # 只构建与打包课程
    python -m pip install --group dev          # 额外安装 Playwright，跑浏览器回归
    python studio.py preview chair
    python studio.py build chair
    python studio.py pack chair --version V14.1

把 chair 换成 cup 即可构建杯子。preview 重新导出并在 build/<id>/preview/ 生成封面、每步结束帧和片尾。build 从空场景调用 Blender，检查网格和暂停点，再生成 MP4、静音版、跟练页、封面和可编辑白模。结果在 build/<id>/output/<id>/，静音版在 build/<id>/silent.mp4。加 `--share` 会额外生成每步与整课合并版 GIF/WebP 及竖屏短片，见「分享素材」。pack 检查脚本摘要、解码视频并打包到 releases/<id>-<version>/，同名版本拒绝覆盖。改过引擎后也要重新 build。历史 courses/cup/output/ 文件不参与构建。

只检查几帧时可运行 `python studio.py frames skirt --frame 30 3000 5675`（0 起算、30 fps）。图像与成片共用原分辨率和转场，不编码视频。首次先导出与校验；只改课程、章节、步骤标题或片头片尾文字，再运行会复用已经验证的草稿快照和取景。建模指令、其他课程字段或引擎变化会重新生成。PNG 在 `build/<课程>/draft-frames/`，不会替换正式构建或用于 `pack`。同目录的 `frames.json` 记录渲染器、选中帧的出图和 PNG 写入耗时、原始 RGB 摘要，方便用相同帧号复测；不把这组样本外推成整课耗时。

构建日志会分别显示 Blender 导出、几何校验、渲染、网页、视频解码和 ZIP 的耗时。整课取景轨迹由几何校验算一次，渲染和网页只在同一个构建运行目录内复用；轨迹不会进入成品或跨构建复用。

#### 怎么选命令（先看这张表）

| 想做的事 | 命令 | 已知耗时口径 |
| --- | --- | --- |
| 只改文案/标题，或只看几帧 | `python studio.py frames <id> --frame ...` | 裙课首次约 64 s（导出+校验），同快照复用约 5.3 s；不产正式成品 |
| 看封面和每步样张 | `python studio.py preview <id>` | 杯课实测 12.8 s（llvmpipe 云主机，Blender 5.2.5） |
| 正式出成片、跟练页、离线包 | `python studio.py build <id>` 后 `pack` | 高脚花器 44 步 cavity 版历史记录 4 分 27 秒（其中渲染 250.8 s）；裙课 76 步 7,205 帧另一台机器 Blender 4.3.2 记录 9 分 34 秒（优化前 18 分 13 秒） |
| 追加分享素材 | `build <id> --share` | 约 2.5 分钟；只在需要时开 |
| 性能回归（不跑整课） | `python tests/test_perf_contract.py` / `python perf/perf_probe.py` | 约 8 s / L0+L1 约 15–18 s（硬预算 ≤60 s） |

- 以上数字只用于同一台机器前后对比，不能跨机器、跨 Blender 版本相加；软件光栅下主导是“帧数 × 分辨率”，不是 JSON 解析或模型面数。
- 裙课当前版（76 步 / 5,717 帧）单独成片阶段实测 226.12 s（不含 Blender 导出、几何校验、网页与打包，见 [docs/PERFORMANCE.md](docs/PERFORMANCE.md) §8）。
- 尚无完整 build 计时的课程：chair、desk、nightstand、lamp、当前 `goblet`（35 步 FILL）与当前 skirt 版本；`build` 日志会按阶段打印耗时，可用本机实测补齐。
- 拆解与提速边界见 [docs/PERFORMANCE.md](docs/PERFORMANCE.md)（§6 实测、§7 风险与决策表、§8 裙课改稿反馈）。

新构建的离线包包含 `replay.py`、`replay.json` 和 `build-inputs.json`。构建先冻结课程与引擎，再用**同一份**独立脚本驱动 Blender 生成成品。打包不会重新生成回放；课程或引擎有变动、成品与凭据不符，或旧构建没凭据时，先重新 build。静音版仍只放在发布目录，不放进离线 ZIP。

发布过程中如果程序被强制终止，下次对同一课程运行 `preview`、`build` 或 `pack` 时会先恢复。静音版替换前，恢复上一版；替换后，保留整套新版。若仍提示文件被占用，关闭正在打开发布目录或成品的应用后再运行同一命令。可用 `python -m unittest tests.test_publish tests.test_publish_crash` 复现进程终止与二次恢复；测试模拟目录被锁，不等于真实 Windows 或断电验证。

字体会按平台自动选择：Windows 用微软雅黑，Linux 用 Noto Sans CJK SC（字体合集自动挑简体字面），macOS 用苹方/冬青黑体。OpenGL 在无窗口 Linux 上默认后端失败时会自动回退到 EGL。仍可用 `MOTION_STUDIO_FONT`、`MOTION_STUDIO_FONT_BOLD` 指定中文字体文件，`MOTION_STUDIO_FONT_INDEX` 选字面，`MOTION_STUDIO_GL_BACKEND` 强制 GL 后端。

### 分享素材

    python studio.py build cup --share
    python studio.py build cup --share gif
    python studio.py build cup --share vertical

`--share` 在 build 的 page 之后调用 engine/share.py，把分享衍生物写进 output/<课程>/share/，与主产物在同一次原子发布里切换；pack 会把 share/ 一并收进 releases/<课程>-<版本>/ 和 offline.zip。预览、打包和普通 build 不受影响，`--share` 只允许用于 build。`--share gif` 只生成论坛动图（单步 + 合并版），`--share vertical` 只生成竖屏短片（单步 + 合并版）。

历史样片的时长与体积见 [课程节奏与成片记录](docs/COURSE-PACING.md#v21-分享素材体积)。

单步版（按步骤切条）：

- `step-NN.gif`：480×537、12fps、无限循环。上方 480×405 是主视频左侧 960×810 视口的等比缩小（指针、按键浮层、×6 放大镜与模式栏已在主视频里烘焙，直接复用）；下方 132px 在目标分辨率原生排版：步骤标题、`NN / 总数`、按键帽（当前键琥珀色、已按过水绿、未按灰）与当前按键提示。适合传统论坛、贴吧、IM 内嵌。
- `step-NN.webp`：同帧同版式的动画 WebP（q72），支持 WebP 的现代论坛优先发它。
- `vertical/step-NN.mp4`：1080×1920、30fps、H.264 yuv420p + AAC 48kHz，每步一条。版式：章节头、进度条、视口放大 1.125× 到 1080×911、68px 标题、最多两行按键帽与当前提示；顶部约 140px、底部 1640px 以下留空，避开平台状态栏与按钮文案。

合并版（整门课的步骤按顺序连成一条，只含步骤段、不含片头片尾；进度条与 `NN / 总数` 一路走到最后一步）：

- `full.gif`：与单步同版式的 480×537、12fps 无限循环 GIF，体积通常比 WebP 大，适合存档、大图平台或支持外链的场合；发帖看整段流程时优先用 `full.webp`，或把 `step-NN.gif` 分楼发。
- `full.webp`：与 full.gif 同帧同版式的动画 WebP（q72），是体积受限论坛发「整课合并版」的首选。
- `vertical/full.mp4`：整门课的 1080×1920、30fps、H.264 yuv420p + AAC 48kHz + faststart 竖屏教学视频，时长等于各步之和，音轨取自 lesson.mp4 同一区间。适合竖屏平台整课投稿；单条时长会超过平台上限（如 Shorts 3 分钟）的课程，仍用 `vertical/step-NN.mp4` 分步发。
- `manifest.json`：`steps` 记录每步 `gif / webp / vertical`，`merged` 记录合并版的 `gif / webp / vertical` 文件名、字节数、帧数与总时长。`使用说明.txt` 给拿到离线包的人看。
- 横屏完整课仍是 `lesson.mp4`（1440×810、30fps、H.264 + AAC + faststart，含片头片尾），已满足 B 站开放平台投稿规范（MP4、yuv420 8bit、关键帧 ≤10 秒、音频 ≤320kbps / 48kHz），直接上传即可。

share.py 只读 lesson.mp4、lesson.ir.json 和 page.py 新写出的 lesson.meta.json（步骤标题、按键、提示、每个 cue 的帧号与行号），只用 ffmpeg 与 Pillow，不创建 OpenGL 上下文。主视频的逐帧渲染、1440×810 契约与页面完全没动；换版式只需改 share.py 里的 compact_frame / vertical_frame；单步与合并版共用同一套 `encode_gif` / `encode_vertical`（传入一段或多段步骤计划）。`python tests/test_share.py` 在临时目录用三步课验证单步与合并版 GIF/WebP/1080×1920 竖屏/清单、pack 收录与两种 `--only` 模式；它属于 `run_tests.py --share` 按需套件（约 2.5 分钟），不占默认套件时间。

### 并发

- 同一课程的 preview、build、pack 用 build/<课程>/.lock 加上系统文件锁，同一时刻只跑一个；第二个进程立刻报 Another studio run is using <课程> 并退出，不会互相覆盖。进程异常退出时锁由系统自动释放。
- build 每次在 build/<课程>/runs/<日期-时间-进程号>/ 里从头跑完，完成后在锁内先切换 output，再替换 silent.mp4。后一步成功即提交。普通异常触发回滚，进程中断后由下一次 preview、build 或 pack 在锁内恢复。保留含 .publishing 标记的运行目录及其内容，直到恢复完成。绕过锁直接读 build 可能看到切换中的状态，对外分发请用 pack。
- 如果系统因目录占用而拒绝改名，发布会尝试逐文件替换：先记录恢复清单，旧文件备份到 runs/<…>/file-backup/，再以 silent.mp4 的替换为提交点。关闭仍占用文件的应用后，可通过下一次课程命令恢复。实际 Windows 锁定场景尚未实测。
- 不同课程之间完全独立（各自的 build/<课程>/ 与锁）。同一课程也不要手改 build/ 下的文件来"修复"产物，重新 build 即可。
- 多人或多个代理同时改 engine/ 时，用 git worktree 各开独立文件夹：git worktree add ../motion-studio-<名字> -b <分支>，在各自目录里 build、test，完成后再合回 master。releases/、archive/、build/ 不在 Git 里，每个 worktree 各有一份；要统一收进发布目录时用 pack --dest <主目录>/releases。

### 静态站

    python scripts/site_build.py                 # 从仓库源派生 _site/（不入 Git）
    python scripts/site_build.py --check         # 与现有 _site/ 逐字节比对，过期返回非零
    python scripts/site_build.py --no-releases   # 公开 / 云端构建：忽略本机 releases/

站点不保存第二份内容：文档页来自 `site.json` 列出的 Markdown，课程目录与课程页来自 `courses/` 课程源，被引用的图片等文件按原相对路径拷贝；产物全部是相对链接、无脚本、无外部资源，可离线打开。输出目录带 `site-manifest.json` 回执（输入输出 SHA-256，无时间戳），重复构建逐字节一致。`python tests/test_site_build.py` 校验确定性、内部链接与锚点、课程页派生、排除规则与 `--check`；`run_tests.py` 默认把它当审计项，`--strict-site` 或 `--strict` 升级为门禁。声明字段、排除规则与 Pages 部署见 [docs/SITE.md](docs/SITE.md)。

### 开发与备份

engine/scene.py 编译脚本，mesh_ops.py 处理拓扑选择，export.py 在 Blender 导出，timeline.py 和 pointer.py 编排输入，film.py、gpu.py、overlay.py、cut.py 绘制，render.py 与 page.py 输出。engine/check.py 对照 Blender 快照验证操作结果。build/ 可重建。releases/ 和 archive/ 不在 Git 中，需要另行备份。

### 回归测试

- 跨平台一键入口：`python run_tests.py` 分三层。**核心门禁**默认跑且失败即停：单元测试（发布、课程库、工具链发现、根目录布局）、`tests/test_edits.py`、`tests/test_native_replay.py`、`tests/test_bow_intent.py`、`tests/test_goblet_intent.py`、`tests/test_goblet_mutations.py`、`tests/test_goblet_variants.py`、`tests/test_course.py`。**审计项**默认也跑，但失败只打印 `WARN`、不挡后面的测试：`tests/test_docs.py`、`tests/test_site_build.py`、`tests/test_perf_contract.py`、`test_perf_verdict`；加 `--strict`（或各自的 `--strict-docs` / `--strict-site` / `--strict-perf`）才升级为门禁。**按需套件**只在给开关时运行：`--browser`（两步合成课的浏览器键盘与回放冒烟）、`--full`（`tests/test_lessons.py`：cup、chair、desk、bow 四门课的完整构建）、`--share`（分享素材，约 2.5 分钟）、`--research`（蝴蝶结迁移研究基准）；`--all` 等于发布前全开并升级审计项。可用 `--blender`、`--browser-path` 指定程序路径。
- `python tests/test_publish.py` 用临时目录注入文件占用错误和关键改名后的进程退出，覆盖首次构建与已有成品两种情况。`python tests/test_toolchain.py` 覆盖 Blender、浏览器、字体与 GL 后端的跨平台发现规则。
- `python tests/test_docs.py` 是文档区检查（约 0.5 s，不需要 Blender 或浏览器）：检查全部 Markdown 的相对链接与图片、页内锚点、`docs/` 是否链回 README、README 角色入口是否覆盖所有文档，以及文档中提到的脚本入口是否存在。`run_tests.py` 默认把它当审计项（失败只打印 `WARN`，不阻塞后面的引擎与课程套件）；加 `--strict-docs` 或 `--strict` 才作为硬门禁。
- `python tests/test_perf_contract.py` 是性能哨兵：在合成夹具上校验 `perf/contracts.json` 里的 L0 操作次数契约（上传、全屏绘制、字体加载、历史扫描、快照解析），并主动注入五类性能缺陷验证哨兵确实会失败。`run_tests.py` 默认把它当审计项（失败只警告；`--strict-perf` 或 `--strict` 才当门禁）。`python perf/perf_probe.py` 运行 L0 + 八个带硬时间预算的 L1 探针，详见 [docs/PERFORMANCE.md](docs/PERFORMANCE.md)。
- `python tests/test_edits.py` 还会重开四步 EXIT 样例，检查对象模式和网格。将指定 Blender 所在目录放到 PATH 开头可切换版本。
- `python tests/test_lessons.py` 在临时副本内完整构建 cup、chair、desk、bow 四门课（课程源共 9 门，其余课程不在此套件），重开模型并全量解码有声、静音视频。可加 `--blender <exe绝对路径>`。课程变更后复核脚本中的预期步数、暂停点和对象数。
- 浏览器回归测试先执行 `python -m pip install --group dev`。默认 Windows 驱动系统 Edge（`channel="msedge"`），Linux/macOS 自动寻找系统 Chromium/Chrome/Edge，也可用 `MOTION_STUDIO_BROWSER` 指定可执行文件或 channel；不需要再执行 `playwright install`。`python tests/test_lessons.py --browser`（旧参数 `--edge` 仍可用）检查全部暂停点的顺序与范围，并抽测逐键暂停、下一步、重播、变速及跳至末步播放结束；加 `--existing .` 可只检查当前目录已有的构建结果，跳过重建。同一组依赖还供 `tests/test_focus.py`、`tests/test_transfer.py`、`tests/test_practice.py`、`tests/test_viewer_keyboard.py` 使用，把生成的 `index.html` 路径作为参数。

## 四、项目原则与致谢

### 明确五条禁区：

不要把 Motion Studio 做成 Blender 的竞争者，而要做成 Blender 缺少的那一层——能够把三维建模过程变成可交互、可解释、可重复学习的内容。

禁区	原因
不自研完整网格编辑内核	Blender 已经做得很好
不自研通用曲线算法库	直接复用 Blender
不自研完整骨骼系统	没有必要
不为每个模型开发专属动画引擎	避免课程分裂
不把所有教学过程烘焙成视频	保留交互能力
真正值得自研的只有教学编排、状态记录、视觉解释和交互播放。

### 社区与许可

项目自有源码采用 [MIT 许可证](LICENSE)，课程、独立文档、图片、视频等素材不在该授权内，详见[许可范围](docs/LICENSE-SCOPE.md) 与[素材出处](docs/SOURCES.md)。参与贡献前请阅读 [贡献指南](.github/CONTRIBUTING.md) 与 [行为准则](.github/CODE_OF_CONDUCT.md)；安全漏洞请按 [安全策略](.github/SECURITY.md) 私下报告；无障碍目标、已知障碍与反馈方式见 [无障碍声明](.github/ACCESSIBILITY.md)（这几篇都附了简短英文版）。

### 灵感来源

项目受 [AI All-Round Bench 的几何建模任务](https://github.com/Wendystar0628/AI-All-Round-Bench)及[相关演示视频](<https://www.bilibili.com/video/BV1aAyFzjEjT/?spm_id_from=333.788.recommend_more_video.-1&trackid=web_related_0.router-related-2479604-9kkcc.1797861597973.670>)启发。
