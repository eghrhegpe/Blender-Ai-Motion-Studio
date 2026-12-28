# Blender AI Motion Studio

**AI 能做出一个蝴蝶结。但它到底是怎么把腰收出来的？**

![真实 Blender 课程节选：立方体压薄拉长、中央环切、收腰细分，最后亮出带燕尾的蝴蝶结。](docs/media/bow-preview.gif)

*蝴蝶结课约 10 秒节选。画面根据 Blender 实际执行后的快照重绘，中间步骤有跳切。*

[看完整 78 步课程源](courses/bow/bow.json) · [在 Blender 里重跑这个蝴蝶结](#复现这个蝴蝶结)

Motion Studio 让 AI 的建模作品与制作过程可以被观察、复现和学习。现有三类入口按学习者需要选择，不要求所有作品使用同一种渲染器：

- **开始跟练：**[Blender 跟练中心](https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/practice/index.html)。课程记录可核查的操作顺序、选区与几何变化，支持浏览器回看及原生 Blender 独立回放。
- **查看制作过程：**[程序化课程示例（水手衫）](https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/n28-native-sailor/index.html)。视频与原始源码、构建事件和采样时间轴绑定；并非快捷键跟练，需保留对应的可编辑项目与复现说明。
- **观看作品成片：**[全部课程 · 原生场景](https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/index.html#cat-scenes)，每件作品有自己的详情页（如 [雨夜书店](https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/arachne/n19/index.html)）。雨夜书店、午夜钟表工坊、玻璃穹顶植物温室等作品的横竖屏影片、真实部件阶段和已登记的原生工程包；成片或派生部件顺序不自动等于原始完整操作历史。

制作规范与发布路径见[发布与 CI](docs/RELEASE-CI.md)，页面入口与显示边界见[静态站](docs/SITE.md)。以下跟练操作说明特指 Blender 课程。

- **想学建模：**解压离线包，打开 `index.html`。可以逐帧回看、旋转视角、切换线框，对照操作前后的几何与拓扑，再回 Blender 跟做。
- **想复现或继续改：**打开 `model.blend` 继续编辑，或用 `replay.py` 在 Blender 中从空场景重跑。正式构建与独立回放使用同一份冻结的课程步骤和执行代码。

演示画面由 Blender 执行后的快照重绘，不是原生界面录屏；跟练页也不会读取你在 Blender 里的操作。

**本页结构：** [一、看课与跟练](#一看课与跟练) · [二、写课程](#二写课程) · [三、构建、发布与维护](#三构建发布与维护) · [四、项目原则与致谢](#四项目原则与致谢)

**按任务找入口：**[逐帧跟练](#逐帧跟练) · [课程库](#查看与存放课程) · [原生重放](#复现这个蝴蝶结) · [写课程](#写一节课) · [命令参考](docs/COMMANDS.md) · [构建与打包](#构建与打包课程) · [生成分享素材](#分享素材) · [派生静态站](#静态站)。

**按角色找文档：**

| 角色 | 先看 |
| --- | --- |
| 学课程、跟练 | [知识中心](docs/LEARN.md) · [逐帧跟练](#逐帧跟练) · [查看与存放课程](#查看与存放课程) · [START.txt](docs/START.txt) |
| 写或改课程 | [写一节课](#写一节课) · [写课要点](docs/FIRST-PASS.md) · [命令速查表](docs/COMMAND-QUICKREF.md) · [命令参考](docs/COMMANDS.md) · [建模提示词](docs/MODELING.md) · [报错与诊断](docs/ERRORS.md) · [课程工作流 Skill](.agents/skills/motion-studio-course/SKILL.md) |
| 改引擎、渲染或测试 | [架构边界](docs/ARCHITECTURE.md) · [RenderPlan 布局契约与阶段 A/B/C/D 进展](docs/RENDER-PLAN.md) · [性能显微镜（性能哨兵）与复现](docs/PERFORMANCE.md) · [报错与诊断](docs/ERRORS.md) · [回归测试](#回归测试) · [贡献指南](.github/CONTRIBUTING.md) |
| 发布、维护与交接 | [课程节奏与成片记录](docs/COURSE-PACING.md) · [拓扑原语交接](docs/TOPOLOGY_OPS_HANDOFF.md) · [云主机交接](docs/CLOUD_DEV.md) · [素材出处](docs/SOURCES.md) · [静态站](docs/SITE.md) · [线上构建与发布](docs/RELEASE-CI.md) · [许可范围](docs/LICENSE-SCOPE.md) · [教学门户设计基线](docs/LEARNING-SITE.md) |
| 找任何文档 | [文档索引与职责边界](docs/INDEX.md)：每份文档的职责、状态与事实源；写文档或搬文件前先查这里 |
| 看人体素体研究实验 | [人体与膝部：E1→R12 的结论与失败记录](docs/BODY-LINE.md)（26 份原文见 `docs/archive/body-line/`） |

给 AI 编写、验证或交付课程时，可使用仓库里的 [课程工作流 Skill](.agents/skills/motion-studio-course/SKILL.md)。命令参数以 [命令参考](docs/COMMANDS.md) 为准；查看器操作、引擎边界与发布约定仍以 README 与 [架构边界](docs/ARCHITECTURE.md) 为准。

[工作台建模能力速查](workbench/MODELING.md) · 原生 Blender 调用示例、单位、装配与 Arachne 截面对账。

[从评测到教程](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/blob/master/workbench/benchmark-to-tutorial/README.md) · 读图建阀壳、玻璃布光、秋庭构图与法兰操作回放。

**仓库布局：**根目录只保留入口脚本和仓库级声明：`studio.py`（静态预检 `check`、预览、构建、打包、`new` 新建课程骨架）、`run_tests.py`（回归测试总入口）、`README.md`、`LICENSE`，以及两份声明清单 `site.json`（静态站）与 `releases.index.json`（唯一正式发布清单，含原生与普通课程）。其余文件按职责收拢：`.github/` 放贡献指南、安全策略、行为准则等 GitHub 社区文件与 Pages / 发版工作流，`tests/` 放测试与夹具，`scripts/` 放课程库、静态站生成器与发布清单工具，`perf/` 放性能探针、基准脚本与契约，`engine/` 放执行与渲染引擎，`courses/` 放课程源，`experiments/` 保留独立 GUI 键鼠及可见性研究的原路径，`workbench/` 放资产制作与复现实验，`docs/` 放建模、架构、许可范围、交接文档与文档索引（`docs/INDEX.md`）。根目录白名单由 `tests/test_repo_layout.py` 阻塞门禁守住；新增顶层条目需同步更新白名单与本段说明。

**许可：**项目自有源码按 [MIT](LICENSE) 授权；课程、独立文档、图片、视频等不在本次授权内，见[许可范围](docs/LICENSE-SCOPE.md)。

## 一、看课与跟练

### 查看与存放课程

想看本机历史归档时，运行 `python scripts/course_library.py`，然后双击 `releases/index.html`。这是**本地归档浏览工具**，不是公开课程库；公开教学门户由 GitHub Pages 发布（见「静态站」与 [docs/RELEASE-CI.md](docs/RELEASE-CI.md)）。本地课程库按题材分组、组内按操作量从少到多排列（操作量 = 步数 + 数值输入字符数：≤100 入门、≤200 进阶、>200 挑战），每个课程再按数字版本列出跟练页、离线 ZIP、可编辑模型和独立回放。题材类别定义在 `courses/catalog.json`，每门课的归属与展示状态只记在自己的 `courses/<id>/catalog-entry.json`，不挪动课程目录、也不改课程 JSON，已有构建回执不会失效；同名课程可用本课 `catalog-entry.json` 里的 `display` 字段给学员侧显示名加后缀（如「高脚花器（薄壳版）」），源文件标题保持不变；`status` 标 `formal` / `baseline` / `experiment`，非正式课在课程库里标注「对照基线 / 实验版 · 已由 <课程> 取代」并排在正式课之后，`hidden: true` 的中间实验不进入课程库和站点课程目录（课程源仍保留，可单独 `preview` / `build`）；正式仓库 schema 2 缺少或损坏本课条目会停止建站，不会误公开隐藏实验。独立的旧 schema 1 库仍保留未分类回退。用过 `studio.py pack --dest` 的话，生成索引时也传同一个 `--dest`。增删版本后重新运行；索引和版本子目录一起移动时仍可离线访问。

- `courses/` 是可复现的课程源，随 Git 保存；`courses/catalog.json` 和本课 `catalog-entry.json` 只供课程库、网站及可见性选择，不参与 Blender 成片 BuildID。
- [外部源码课](scripts/course_sources/) 可用 `python studio.py import-source opus-atelier` 生成本地跟练包，入口位于命令末行输出的 `index.html`。
- [跨课程几何练习](scripts/course_sources/README.md#跨文件识别) 在仓库根目录运行 `npm ci --prefix scripts/course_sources --ignore-scripts`，再运行 `python studio.py compare-sources`。加上 `--check-blender` 可在更新页面前用 Blender 验证练习。打开 `build/source-comparison.html`，可下载四人筏和水轮的 Blender 检查脚本。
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

想看不只一种蝴蝶结：同一套 5 章骨架在更宽更扁、束带离原点、左右飘带不对称（含深浅两种燕尾）、加密支撑环四种结构下怎么改，规则、实测值与可执行变体见 [蝴蝶结结构变体](courses/bow/VARIATIONS.md)；`python tests/test_bow_variants.py` 会导出四份变体、跑几何契约与原生回放，并确认 5 个语义反例被拒绝。 想看不给操作步骤、只给复合目标（绕非原点游标旋转 22° 并偏移、左右翼跨/高/支撑环数量不同、不对称飘带与局部增厚环）由规划器推导 149 步并通过验收，见 [复合目标实验](courses/bow/COMPOSITE.md)，`python tests/test_bow_composite.py` 会跑导出、旋转坐标系契约、原生回放与 8 个语义反例。 想看“做错了能否自己找出原因、改策略并证明改好”，见 [自主修复闭环](courses/bow/REPAIR.md)：注入 6 类语义错误，由真实诊断账本驱动策略修改、Blender 重跑与 38 项契约回归；`python tests/test_bow_repair.py` 输出修复成功率、回归通过率、无关改动、新缺陷、平均轮数与无解停止六项指标。

## 二、写课程

### 写一节课

运行 `python studio.py new block` 可生成 `courses/block/block.json` 骨架和 3 行的 `courses/block/catalog-entry.json`（默认 `furniture` / `experiment` / `hidden`；拒绝覆盖已有目录）。也可以手写：建立 courses/block/block.json，目录名和文件名相同，使用小写英文字母、数字和短横线。保存为 UTF-8。`courses/catalog.json` 仅维护类别定义；先验证再明确决定正式显示状态。写课前先读[一轮通过的写课要点](docs/FIRST-PASS.md)（第一层，约 1.2k tokens）和一门最接近的课程源；命令按主题查[命令速查入口](docs/COMMAND-QUICKREF.md)（第二层），单个命令用 `python3 scripts/command_quickref.py --show <命令>` 查精确契约（第三层）；原语默认尺寸（`ADD` 2 m 立方体、`CYL` 半径 1/深 2、`TOR` 主 1/次 0.25、`PLANE` 2×2 m）与 `near` 统一归一化口径见[命令参考](docs/COMMANDS.md)；`preview` 固定输出到 `build/<id>/preview/`，每章至少打开一张帧检查遮挡。下面是可直接运行的完整脚本。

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

运行 python studio.py check block 可先做 0.2 秒的静态预检（不启动 Blender，报错附合法写法）；再运行 python studio.py build block。Blender 执行器按同名源自动发现，无需登记；网站收录须有本课 catalog-entry.json。python tests/test_course.py 在临时目录用这两步测试完整链路和错误处理。

### 命令和显示

完整命令语义、JSON 字段、`expect` 契约、编辑模式（环切/倒角）、进阶原语与基础课案例见 [命令参考](docs/COMMANDS.md)。最小示例：

```json
{"cmd":"ADD","title":"添加方块"}
{"cmd":"S Z 0.3","title":"压薄方块"}
```

每步用 `cmd` 与 `title`，按键、提示、数值前缀、暂停点自动生成；运行 `python studio.py build block` 即可检查完整链路。

### 正式课程与历史方案

| 课程 | 状态 | 入口 | 说明 |
| --- | --- | --- | --- |
| `tshirt-d` | 当前正式版 | `python studio.py build tshirt-d` · [报告](courses/tshirt-d/REPORT.md) | C 方法 + B2 造型，49 步 / 240 暂停点；闭合单壳、2.87 mm 壁厚。历史方案：[B](courses/tshirt-b/REPORT.md) · [B2](courses/tshirt-b2/REPORT.md) · [C](courses/tshirt-c/REPORT.md)。方法选型（何时整体弯曲、何时不选）：`courses/tshirt-d/selection.json` → 课程目录卡片入口 + 课程页顶部入口 + `#method-selection` 锚点；≤640px 自动改为纵向卡片；`tests/test_method_selection.py` 与 `courses/tshirt-d/tools/verify_selection_reading.py` 对账。专家判断卡（先判断→信号→决策→诊断，4 张卡覆盖第 3–6 章、15 条负样本 + 4 条组合变异）：`courses/tshirt-d/judgment.json`，共享声明式几何探头 `scripts/loop_probe.py`（`loops` 含左右袖口分离、有向环法线与面内主轴扭转，另有 `components`/`seam`/`waist`/`thickness`；判定严格区分 caught/survived/inconclusive），`python3 scripts/judgment_gate.py --course tshirt-d` 实测（`--survey` 跑无卡章节普查：7/7 有效实验被拦、1 个 inconclusive、0 存活），`tests/test_loop_probe.py` 与 `tests/test_judgment_cards.py` 对账；后续探头扩展项（厚度分位数、seam 拓扑、Goblet 方向语义、6/6 补卡、AI 自动卡）已在报告 §13.8 记录为否决关闭，重启须带真实负样本。 |
| `goblet` | 当前正式版 | `python studio.py preview goblet` · [说明](courses/goblet/README.md) | 35 步 FILL 薄壳花器；历史 cavity 基线见 [goblet_cavity](courses/goblet_cavity/README.md)。专家判断卡复用同一套通用探头（只声明 `courses/goblet/judgment.json`，不改 `loop_probe.py`）：`python3 scripts/judgment_gate.py --course goblet` 实测，2 个真实盲区均由通用 `loops` 探头拦住。 |
| `lamp` | 当前正式版 | `python studio.py preview lamp` | 48 步蘑菇台灯，`DELETE_FACE` 开口薄壳 + 内部支撑；见[装配验收](courses/lamp/assembly.md)。 |
| `skirt` 等基础课 | 课程与命令案例 | `python studio.py build skirt` | 百褶裙逐步教程；命令对照与其它基础原语见[命令参考](docs/COMMANDS.md)。 |

T 恤 D 已完成完整构建与离线包验证：4363 帧 / 145.4 s H.264/AAC 成片（1440×810，30 fps）全量解码，`pack tshirt-d --version V4` 生成 9.63 MB 离线 ZIP；解压后真实 MP4 回放、11 个代表步骤 HUD、键盘/WebGL 与独立 `replay.py` 均通过。完整验收入口：`python run_tests.py --keep-going --blender <blender>`。B2 的 `fabric` 材质、C 的 `PIVOT/BEND/MODAPPLY` 与 D 的逐项验收见各课程报告；A/B 阶段背景见[方案 B 报告](courses/tshirt-b/REPORT.md)。

### 脱离 Motion Studio 重放

从仓库生成单个 Python 文件，然后可把它拷到另一台只装有 Blender 的机器：

```sh
python engine/native_replay.py courses/cup/cup.json --out cup-replay.py
blender --background --factory-startup --python-exit-code 1 --python cup-replay.py -- --output cup-native
```

把 `cup` 换成 `skirt` 可重放百褶裙。不需要课程 JSON、仓库、Node.js、FFmpeg 或另外安装的 Python 包。脚本内嵌生成时的课程和现有建模引擎，不重新实现一份操作解释器。从新开的 Blender 后台进程执行；不要在正在编辑的 Blender 窗口运行。输出目录必须不存在，回放失败不会替换已有成品。

输出包含可编辑的 `model.blend`、逐步几何和选区记录 `mesh.json`、`wire.json`、`topology.json`（纯物体模式步骤为 `null`，结构见[命令参考](docs/COMMANDS.md)），以及带实际 Blender 版本和输入摘要的 `replay.json`。如果留下 `.incomplete`，不要使用那份未完成的目录。这个入口验证几何重放，不代替视频、跟练页验收，也不保证对应的 Blender 界面快捷键、选区初始锚点及参数完全等价。

`python tests/test_native_replay.py --blender <路径> --other-blender <第二版路径>` 对照原生导出与独立重放，核对两课的各步几何、选区身份和重新打开成品后的对象；顶点坐标按 5e-6 m 容差做多重集匹配（吸收 Blender 求值约 1 ULP 的浮点抖动），选区和材质计数保持精确，不把顶点索引、三角剖分顺序或 `.blend` 字节作为跨版一致性的标准。

百褶裙第 6 步的原生对照：以圆环 **+X 顶点为活动顶点**，间隔式弃选的间隔设为一选一跳、偏移设为 **1**。在已核对的两版中，偏移 0 也选 16 点，但选中的恰好是另一半。此结论来自原生操作器实测，不是逐鼠标跟练验收。

## 分层验证

从仓库根目录运行。先看 `build/verification/latest.md`，失败时按摘要中的路径打开对应日志。自动化消费者读取 `latest.json`，用 run ID 对应到同一次执行。

多任务摘要显示各状态数量和累计任务耗时。JSON 中的 `totals.counts` 只列出现过的状态，`totals.seconds` 为已执行任务耗时之和，`totals.not_run` 列出未执行任务。测试回执格式异常或套件名重复会标记为失败，摘要中会给出原因。

| 命令 | 范围 |
| --- | --- |
| `python tools/verify.py --changed` | 沿用 run_tests.py 的变更域、未跟踪文件和保守回退规则，默认对比 origin/master。可传 `--changed HEAD~1` 检查最近提交 |
| `python tools/verify.py --tier L0` | Python 语法、步骤断言和装配数据契约 |
| `python tools/verify.py --tier L1` | CI 快速单测，沿用现有并行和缓存策略 |
| `python tools/verify.py --tier L2` | Blender 无头回放、几何对照、重新打开模型 |
| `python tools/verify.py --tier L3` | 四门样例课构建和视频检查。指定已有片段时改为逐帧复核该片段 |
| `python tools/verify.py --tier L4` | 浏览器播放冒烟测试和人工验收清单 |
| `python tools/verify.py --all` | 顺序运行上述五层。原发布门禁仍为 `python run_tests.py --all` |

预演加 `--dry-run`，不覆盖已有报告。复核 Arachne 片段时使用当前计划对应的输入目录、原生渲染输出目录和 V8 源码目录，例如

```bash
python tools/verify.py --tier L3 --input build/scene --render build/clip --v8-dir /path/to/v8
```

复核使用已有帧和视频，不重新渲染，也不证明这些帧来自最新代码。可以给 `--all` 附加同一组参数，额外检查指定片段。自动检查通过后仍需人工查看遮挡、字幕节奏和跟练效果。

### 按章节增量复核

将各章放在同名子目录，例如输入端有 `plans/n19/camera-plan.json`，渲染端有 `renders/n19/frame-manifest.json` 和对应帧、视频。两个根目录只放待验证的章节目录。需要 V8 背景的片段还需在仓库根目录能用 Node 加载 `sharp`。

```bash
python tools/verify.py --tier L3 --input plans --render renders --chapters --incremental --v8-dir /path/to/v8
```

章节预检一次最多列出 20 条错误。修复预览失败后，可将上面命令的 `--chapters` 换成 `--failed-from build/verification/latest.json`，只复核报告中失败的章节。若已运行其他验证，可指定 `build/verification/runs/<run-id>/summary.json`。此选项仅用于 L3，从报告中只读取章节名，使用本次命令提供的目录重新预检。没有失败章节时会报错退出，不会覆盖原报告。

- `--chapters` 取两端子目录的并集。换成 `--chapter n19 --chapter n20` 仅检查指定章节。空选择、缺少配对文件或计划摘要不匹配会在启动前报错。复核过程中某一章失败仍会检查其余章节。
- 执行预览后，`latest.md` 开头汇总通过数、缓存命中和未命中次数，并列出失败任务名。对应的 `latest.json` 中读取 `previews.passed`、`failed`（任务名数组）、`hits` 和 `misses`。未启用缓存时两项缓存计数均为零。
- `--incremental` 也适用于原来的单片段命令。它在 `build/verification/cache/` 保存通过的预览凭据，按章节、输入与渲染目录内容、V8 文件、验证脚本和工具环境区分。命中时校验 SHA256SUMS 后复制到本次报告。省略该参数强制重新复核。缓存仅用于本机迭代，清理缓存后下次重新验证。
- 当失败日志给出输出帧号时，摘要链接到本次 evidence 下最多 3 张对应的现有 PNG。输出索引从 0 开始，文件编号从 1 开始。缺帧或没有定位信息的错误请看日志。

每次执行保留 `build/verification/runs/<id>/`。manifest.json 记录命令，timings.json 记录耗时，test-results.json、render-results.json、video-results.json 按类别索引检查。空列表表示未执行该类检查。完整输出和原始凭据分别在 logs/ 和 evidence/。

## 三、构建、发布与维护

### 一键环境安装

换到新机器时，在仓库根目录运行（Windows、macOS、Linux 通用，只需 Python 3.12+）：

    python scripts/install_env.py

脚本会检查 Python 版本、自动安装 `pyproject.toml` 的 runtime 依赖（pip 不支持 `--group` 时回退到固定版本包），并检测 Blender、FFmpeg/ffprobe 与中文字体；缺失项会按当前平台打印下载地址和安装命令（Blender 不自动下载，按提示安装后把路径加入 PATH 或设置 `MOTION_STUDIO_BLENDER` 即可）。常用选项：`--check-only` 只体检不安装，`--dev` 额外安装 playwright，`--json` 输出机器可读结果。退出码 0 表示环境就绪，1 表示仍有缺失项。

### 构建与打包课程
在项目根目录运行，支持 Windows、macOS 与无窗口 Linux。需要 Python 3.12+、Blender 5.2、中文字体（Windows 微软雅黑；Linux Noto Sans CJK SC；macOS 苹方/冬青黑体）、OpenGL 3.3、FFmpeg、Node.js。默认依次从环境变量 `MOTION_STUDIO_BLENDER`、PATH、标准安装位置寻找 Blender，也可用 `--blender` 指定 exe 或命令。Python 依赖声明在 `pyproject.toml` 的 `[dependency-groups]` 中（PEP 735，`pip >= 25.1` 支持 `--group`）：`runtime` 是运行、构建与打包课程所需，`dev` 在其上追加浏览器回归测试用的 Playwright。云主机（Linux）的固定位置、环境清单与复现步骤见 [docs/CLOUD_DEV.md](docs/CLOUD_DEV.md)。

    python -m pip install --group runtime      # 只构建与打包课程
    python -m pip install --group dev          # 额外安装 Playwright，跑浏览器回归
    python studio.py preview chair
    python studio.py build chair
    python studio.py pack chair --version V14.1

把 chair 换成 cup 即可构建杯子。`preview` 固定写入 `build/<id>/preview/`，生成 `frame-00.png`（片头）到 `frame-(步数+1).png`（片尾），N 步共 N+2 张，中间 `frame-k.png` 是第 k 步结束前 0.6 s 的定格（31 步 → `frame-00..32` 共 33 张）；`--dest`、`--version` 只用于 `pack`，传给 preview/build/frames 会直接报错。预览前建议先 `python -m pip install --group runtime`；缺少 numpy/Pillow/moderngl 时 CLI 会直接给出安装命令，不会再等 Blender 跑完才报 traceback。几何检查通过后仍要逐章打开预览帧检查遮挡。build 从空场景调用 Blender，检查网格和暂停点，再生成 MP4、静音版、跟练页、封面和可编辑白模。结果在 build/<id>/output/<id>/，静音版在 build/<id>/silent.mp4。加 `--share` 会额外生成每步与整课合并版 GIF/WebP、竖屏短片与方形短片，见「分享素材」。pack 检查脚本摘要、解码视频并打包到 releases/<id>-<version>/，同名版本拒绝覆盖。改过引擎后也要重新 build。历史 courses/cup/output/ 文件不参与构建。

只检查几帧时可运行 `python studio.py frames skirt --frame 30 3000 5675`（0 起算、30 fps）。图像与成片共用原分辨率和转场，不编码视频。首次先导出与校验；只改课程、章节、步骤标题或片头片尾文字，再运行会复用已经验证的草稿快照和取景。建模指令、其他课程字段或引擎变化会重新生成。PNG 在 `build/<课程>/draft-frames/`，不会替换正式构建或用于 `pack`。同目录的 `frames.json` 记录渲染器、选中帧的出图和 PNG 写入耗时、原始 RGB 摘要，方便用相同帧号复测；不把这组样本外推成整课耗时。

#### 外观主题与播放设置

`preview`、`frames`、`build` 支持 `--theme`，可选择内置的 `studio`（默认深色蓝灰 + 薄荷绿，输出与旧版逐像素一致）、`classroom`（浅色讲义底 + 深色文字，适合投影和录屏）或 `minimal`（低装饰、弱化面板，突出模型与当前操作），也可传自定义主题 JSON 路径；课程 JSON 顶层也可写 `"theme": "classroom"` 作为默认值，命令行 `--theme` 优先。改完自定义主题可先离线预览三端效果：`python3 tools/theme_preview.py 我的主题.json`，会在 `build/theme-preview/<id>/` 生成紧凑/竖屏/方形真实分享帧、合并对照图 `contact-sheet.png`、无脚本 `preview.html` 与规范化 `theme.json`。

    python studio.py frames cup --frame 30 --theme classroom
    python studio.py build cup --theme minimal --share

主题数据放在 `engine/themes/*.json`，只包含声明式字段：`colors`（背景、面板、强调色、按键帽状态等 17 个色值）、`fonts`（`body` / `bold` / `mono` 三个角色，可写内置角色名，或 `{"path": "...", "index": 0, "sha256": "...", "fallback": "error|platform"}` 指定字体文件、字库索引、校验和与缺字策略）、`typography`（`scale` 与标题/正文字号）和 `shape`（圆角）。自定义主题可写 `"base": "studio"` 只覆盖部分字段；未知字段、非法色值、字体缺失、校验和不符、缺中文字形都会在构建前明确报错（`fallback: "platform"` 才回退到平台中文字体）。`cut.py` 的主视频、`share.py` 的 GIF/WebP/竖屏/方形和 `page.py` 的页面 CSS 变量消费同一份主题；主题会写入 `lesson.meta.json`，`build-inputs.json` 记录 `theme` 与 `theme_sha256`，`share.py` 直接读成品元数据继承主题。默认 `studio` 的分享版式有固定字体像素哈希回归（`tests/test_theme.py`）。

跟练页右上角「播放设置」是观看者偏好，不重新编码视频：可切换显示字号（小/标准/大，章节列表、按钮、提示同步缩放）、显示操作提示、显示快捷键列表、高对比模式、单步循环和 `0.5–1.25×` 速度；设置只写入浏览器 `localStorage` 的版本化键 `motion-studio:player:v1`，不保存课程数据，禁用存储时照常运行。导出主题由制作者用 `--theme` 决定，播放器设置只影响当前浏览器外观与播放行为。

在线查看界面：GitHub Pages 页脚「界面预览」（`/presentation/`）提供无脚本交互预览，可直接点选 Studio / Classroom / Minimal 与字号、提示、快捷键 HUD、高对比、单步循环、速度设置；页面 CSS 变量由 `engine/themes/*.json` 现场派生，主题清单、字号/开关/速度控件与高对比色板由纯标准库的 `engine/presentation.py` 统一提供给真实播放器、静态预览和测试，不是第二份色板。Pages 流水线校验 `releases.index.json` 中的可用跟练资产（SHA-256 校验通过才算 ready）后，ready 课程会出现在首页直达入口、课程详情、跟练中心与播放器壳 `learn/<id>/index.html`；跟练中心不再列出未发布或降级课程目录，未上线课程只在课程库与课程详情说明学习方式。完整发布与资产流转以 [RELEASE-CI.md](docs/RELEASE-CI.md) 为准。

构建日志会分别显示 Blender 导出、几何校验、渲染、网页、视频解码和 ZIP 的耗时。整课取景轨迹由几何校验算一次，渲染和网页只在同一个构建运行目录内复用；轨迹不会进入成品或跨构建复用。

#### 怎么选命令（先看这张表）

| 想做的事 | 命令 | 已知耗时口径 |
| --- | --- | --- |
| 只改文案/标题，或只看几帧 | `python studio.py frames <id> --frame ...` | 裙课首次约 64 s（导出+校验），同快照复用约 5.3 s；不产正式成品 |
| 看封面和每步样张 | `python studio.py preview <id>` | 杯课实测 12.8 s（llvmpipe 云主机，Blender 5.2.5） |
| 正式出成片、跟练页、离线包 | `python studio.py build <id>` 后 `pack` | 高脚花器 44 步 cavity 版历史记录 4 分 27 秒（其中渲染 250.8 s）；裙课 76 步 7,205 帧另一台机器 Blender 4.3.2 记录 9 分 34 秒（优化前 18 分 13 秒） |
| 追加分享素材 | `build <id> --share` | 约 3~4 分钟；只在需要时开 |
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
    python studio.py build cup --share square

`--share` 在 build 的 page 之后调用 engine/share.py，把分享衍生物写进 output/<课程>/share/，与主产物在同一次原子发布里切换；pack 会把 share/ 一并收进 releases/<课程>-<版本>/ 和 offline.zip。预览、打包和普通 build 不受影响，`--share` 只允许用于 build。`--share gif` 只生成论坛动图（单步 + 合并版），`--share vertical` 只生成竖屏短片（单步 + 合并版），`--share square` 只生成方形短片（单步 + 合并版）；不带值等价于 `all`（三套全出）。

历史样片的时长与体积见 [课程节奏与成片记录](docs/COURSE-PACING.md#v21-分享素材体积)。

单步版（按步骤切条）：

- `step-NN.gif`：480×537、12fps、无限循环。上方 480×405 是主视频左侧 960×810 视口的等比缩小（指针、按键浮层、×6 放大镜与模式栏已在主视频里烘焙，直接复用）；下方 132px 在目标分辨率原生排版：步骤标题、`NN / 总数`、按键帽（当前键琥珀色、已按过水绿、未按灰）与当前按键提示。适合传统论坛、贴吧、IM 内嵌。
- `step-NN.webp`：同帧同版式的动画 WebP（q72），支持 WebP 的现代论坛优先发它。
- `vertical/step-NN.mp4`：1080×1920、30fps、H.264 yuv420p + AAC 48kHz，每步一条。版式：章节头、进度条、视口放大 1.125× 到 1080×911、68px 标题、最多两行按键帽与当前提示；顶部约 140px、底部 1640px 以下留空，避开平台状态栏与按钮文案。
- `square/step-NN.mp4`：1080×1080、30fps、H.264 yuv420p + AAC 48kHz，每步一条。版式：主视频 960×782 中心裁切放大到 1080×880 舞台，下方 200px 独立文字带（进度条、课程/章节与计数、38px 步骤标题、单行按键帽、当前提示、页脚）；按一行按键的可用宽度自动缩字，最小字号仍放不下会明确报布局不可行。

合并版（整门课的步骤按顺序连成一条，只含步骤段、不含片头片尾；进度条与 `NN / 总数` 一路走到最后一步）：

- `full.gif`：与单步同版式的 480×537、12fps 无限循环 GIF，体积通常比 WebP 大，适合存档、大图平台或支持外链的场合；发帖看整段流程时优先用 `full.webp`，或把 `step-NN.gif` 分楼发。
- `full.webp`：与 full.gif 同帧同版式的动画 WebP（q72），是体积受限论坛发「整课合并版」的首选。
- `vertical/full.mp4`：整门课的 1080×1920、30fps、H.264 yuv420p + AAC 48kHz + faststart 竖屏教学视频，时长等于各步之和，音轨取自 lesson.mp4 同一区间。适合竖屏平台整课投稿；单条时长会超过平台上限（如 Shorts 3 分钟）的课程，仍用 `vertical/step-NN.mp4` 分步发。
- `square/full.mp4`：整门课的 1080×1080、30fps、H.264 yuv420p + AAC 48kHz + faststart 方形教学视频，时长等于各步之和，音轨取自 lesson.mp4 同一区间，适合小红书/朋友圈/信息流方图视频整课投稿。
- `manifest.json`：`steps` 记录每步 `gif / webp / vertical / square`，`merged` 记录合并版的 `gif / webp / vertical / square` 文件名、字节数、帧数与总时长，顶层 `square` 记录画布 1080×1080 / fps。`使用说明.txt` 给拿到离线包的人看。
- 横屏完整课仍是 `lesson.mp4`（1440×810、30fps、H.264 + AAC + faststart，含片头片尾），已满足 B 站开放平台投稿规范（MP4、yuv420 8bit、关键帧 ≤10 秒、音频 ≤320kbps / 48kHz），直接上传即可。

share.py 只读 lesson.mp4、lesson.ir.json 和 page.py 新写出的 lesson.meta.json（步骤标题、按键、提示、每个 cue 的帧号与行号，以及主题），只用 ffmpeg 与 Pillow，不创建 OpenGL 上下文。主视频的逐帧渲染、1440×810 契约与页面完全没动；色板、字体与按键帽圆角消费主题，版式由 `render_plan` 的 compact/vertical/square 布局与 share.py 的 compact_frame / vertical_frame / square_frame 负责；单步与合并版在一次解码/合成中同时写入两条编码路径（`encode_gif_with_merged` / `encode_vertical_with_merged` / `encode_square_with_merged`；旧的 `encode_gif` / `encode_vertical` / `encode_square` 单组 API 保留），方形舞台用 `_stage_frames(..., crop=(0,14,960,782))` 从主视频视口中心裁切。`studio.py build <课程> --share` 会在 Blender 开始前运行 `engine/layout_preflight.py`：复制课程到临时目录编译与 page.py 相同步骤数据，遍历所有步骤的起点/终点/cue 帧检查紧凑/竖屏/方形硬越界与竖屏页脚碰撞，失败直接报 `E_LAYOUT` 而不启动渲染；`share.py` 也会在启动任何 ffmpeg 前再次预检。单步与合并版通过 `encode_*_with_merged` 单次解码/合成双路输出，减少重复舞台处理；`tools/share_profile.py` 可分离解码、合成、管道 I/O、编码成本，`tools/layout_survey.py` 对真实课程做三版式布局普查（返回码非零即有硬越界），`tools/composition_shadow.py` 只读量化教学区域可见性与语义构图候选，`tools/semantic_inset_shadow.py` 只读模拟「选中点 + 1-ring 邻域」局部放大镜在三画幅的触发/避让/真实帧对照，`tools/semantic_inset_counterfactual.py` 在其 11 个触发步骤内做第五轮细节表达方式反事实对照；`tools/semantic_inset_clip_ab.py` 为其中 3 个代表案例生成连续方形 A/B 短片（24 帧前/后过渡 + 完整目标步骤，并排 2176×1136 H.264/AAC），同时记录逐帧叠加成本、显示上采样与原生细节边界（`tests/test_semantic_inset_shadow.py`、`tests/test_semantic_inset_counterfactual.py`、`tests/test_semantic_inset_clip_ab.py`，均不修改生产路径）。`python tests/test_share.py` 在临时目录用三步课验证单步与合并版 GIF/WebP/1080×1920 竖屏/1080×1080 方形/清单、pack 收录与三种 `--only` 模式；`tests/test_share_batch.py` 与 `tests/test_layout_preflight.py` 是秒级快速验证；`tests/test_share.py` 属于 `run_tests.py --share` 按需套件（约 3 分钟），不占默认套件时间。

### 并发

- 同一课程的 preview、build、pack 用 build/<课程>/.lock 加上系统文件锁，同一时刻只跑一个；第二个进程立刻报 Another studio run is using <课程> 并退出，不会互相覆盖。进程异常退出时锁由系统自动释放。
- build 每次在 build/<课程>/runs/<日期-时间-进程号>/ 里从头跑完，完成后在锁内先切换 output，再替换 silent.mp4。后一步成功即提交。普通异常触发回滚，进程中断后由下一次 preview、build 或 pack 在锁内恢复。保留含 .publishing 标记的运行目录及其内容，直到恢复完成。绕过锁直接读 build 可能看到切换中的状态，对外分发请用 pack。
- 如果系统因目录占用而拒绝改名，发布会尝试逐文件替换：先记录恢复清单，旧文件备份到 runs/<…>/file-backup/，再以 silent.mp4 的替换为提交点。关闭仍占用文件的应用后，可通过下一次课程命令恢复。实际 Windows 锁定场景尚未实测。
- 不同课程之间完全独立（各自的 build/<课程>/ 与锁）。同一课程也不要手改 build/ 下的文件来"修复"产物，重新 build 即可。
- 多人或多个代理同时改 engine/ 时，用 git worktree 各开独立文件夹：git worktree add ../motion-studio-<名字> -b <分支>，在各自目录里 build、test，完成后再合回 master。releases/、archive/、build/ 不在 Git 里，每个 worktree 各有一份；要统一收进发布目录时用 pack --dest <主目录>/releases。

### 静态站

    mkdir -p release-assets
    python scripts/site_build.py --no-releases --release-assets release-assets --out build/site-preview  # 与 Pages 同参的本地预览
    python scripts/site_build.py                 # 默认生成 _site/（临时输出，不入 Git）
    python scripts/site_build.py --check         # 与现有默认输出逐字节比对，过期返回非零

站点不保存第二份内容：文档页来自 `site.json` 列出的 Markdown，课程目录与课程页来自 `courses/` 课程源，被引用的图片等文件按原相对路径拷贝；产物全部是相对链接、无脚本、无外部资源，可离线打开。页面带描述与 Open Graph 元信息、文档上一篇/下一篇、课程章节与逐步深链接（`#chapter-1` / `#step-1-2`）、浅色/深色自适应与打印样式，并生成 `404.html`、`sitemap.xml`、`robots.txt`。输出目录带 `site-manifest.json` 回执（输入输出 SHA-256，无时间戳），重复构建逐字节一致。`python tests/test_site_build.py` 校验确定性、内部链接与锚点、课程页派生、排除规则与 `--check`；`run_tests.py` 默认把它当审计项，`--strict-site` 或 `--strict` 升级为门禁。**GitHub Pages 是唯一公开门户出口**；`_site/`、`build/site-preview/` 只是可重新生成的临时预览，`build/` 是构建/测试中间产物，`releases/` 是本地历史归档（保留、不自动删除）。本地默认构建带本机 `releases/` 链接仅供本机预览，对外预览/验收统一用 `--no-releases --release-assets`。页面生成与镜像三态契约见 [docs/SITE.md](docs/SITE.md)，工作流、Runner、缓存键与发布清单见 [docs/RELEASE-CI.md](docs/RELEASE-CI.md)。

### 开发与备份

engine/scene.py 编译脚本，mesh_ops.py 处理拓扑选择，export.py 在 Blender 导出，timeline.py 和 pointer.py 编排输入，film.py、gpu.py、overlay.py、cut.py 绘制，render.py 与 page.py 输出。engine/check.py 对照 Blender 快照验证操作结果。build/ 可重建。releases/ 和 archive/ 不在 Git 中，需要另行备份。

### 回归测试

- 跨平台一键入口：`python run_tests.py` 分三层。**核心门禁**默认跑且失败即停：单元测试（发布、课程库、工具链发现、根目录布局）、`tests/test_edits.py`、`tests/test_native_replay.py`、`tests/test_bow_intent.py`、`tests/test_bow_variants.py`、`tests/test_bow_composite.py`、`tests/test_goblet_intent.py`、`tests/test_goblet_mutations.py`、`tests/test_goblet_variants.py`、`tests/test_course.py`。**审计项**默认也跑，但失败只打印 `WARN`、不挡后面的测试：`tests/test_docs.py`、`tests/test_site_build.py`、`tests/test_perf_contract.py`、`tests.test_perf_verdict`；加 `--strict`（或各自的 `--strict-docs` / `--strict-site` / `--strict-perf`）才升级为门禁。**按需套件**只在给开关时运行：`--browser`（两步合成课的浏览器键盘与回放冒烟）、`--full`（`tests/test_lessons.py`：cup、chair、desk、bow 四门课的完整构建）、`--share`（分享素材，约 2.5 分钟）、`--research`（蝴蝶结迁移研究基准 + 自主修复闭环，约 3 分钟）；`--all` 等于发布前全开并升级审计项。可用 `--blender`、`--browser-path` 指定程序路径。
- **CI 快速门禁**：`.github/workflows/ci.yml` 在 `pull_request` 与推送到 `master` 时运行 `python run_tests.py --fast`（不依赖 Blender、浏览器或性能探针）：只运行纯 Python 单元测试；文档链接、静态站细节和性能探针保留为本地审计，不再作为阻塞门禁。Pages 工作流也不再重复跑这些契约测试，只负责构建与部署；以后新增纯 Python 核心检查只需新建 `tests/test_*.py`，无需修改 `run_tests.py` 或任何中心名单，会自动进入 `unit tests`；Blender/慢速/审计/按需/人工分组在模块顶部用 `# test-suite: ...` 声明（格式见 `run_tests.py` 顶部说明）。
- `python tests/test_publish.py` 用临时目录注入文件占用错误和关键改名后的进程退出，覆盖首次构建与已有成品两种情况。`python tests/test_toolchain.py` 覆盖 Blender、浏览器、字体与 GL 后端的跨平台发现规则。
- `python tests/test_docs.py` 是文档区检查（约 1.3 s，不需要 Blender 或浏览器）：检查全部 Markdown 的相对链接与图片、页内锚点、`docs/` 是否链回 README、README 角色入口是否覆盖所有文档、每份文档至少有一条入链、文档中提到的脚本入口是否存在、`docs/INDEX.md` 的状态标签与历史文档顶部状态 blockquote、`site.json` 公开文档存在且被索引，以及 `docs/COMMANDS.md` 是否覆盖全部课程源用到的命令。重复内容文件组、超过 250 行的文档和历史文档里的旧脚本路径只在 stderr 报告，不作为失败条件。`run_tests.py` 默认把它当审计项（失败只打印 `WARN`，不阻塞后面的引擎与课程套件）；加 `--strict-docs` 或 `--strict` 才作为硬门禁。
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
