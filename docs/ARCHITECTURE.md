# 架构边界：从课件源到正式交付

[项目首页](../README.md) · [架构边界](ARCHITECTURE.md) · [课程节奏](COURSE-PACING.md) · [性能显微镜](PERFORMANCE.md) · [拓扑原语交接](TOPOLOGY_OPS_HANDOFF.md) · [云主机交接](CLOUD_DEV.md) · [素材出处](SOURCES.md) · [课程工作流](../.agents/skills/motion-studio-course/SKILL.md)

Motion Studio 不重新实现 Blender。它把可执行的建模步骤做成能看、能跟练、能从空场景复现的课程。

```text
courses/<课程>/<课程>.json
  ↓ 课件步骤、提示、预期结果
scene.py / Blender 中的 export.py
  ↓ 原生几何与拓扑快照
check.py ── 对照选区、几何与暂停点
  ↓
timeline.py / lesson_ir.py ── 整数帧、步骤、按键、动作相位
  ├─ film / cut / gpu → 指定帧与正式视频
  └─ web_track / page → 离线跟练页与自由观察
  ↓
studio.py build / pack → 带凭据的成品和独立 Blender 回放
```

## 谁负责什么

| 层 | 事实来源与边界 |
| --- | --- |
| 建模与校验 | [Blender 导出](../engine/export.py)产生几何、拓扑和建模结果；[几何校验](../engine/check.py)验证声明的预期。教学画面通过不等于 Blender 的原生 GUI 操作已验收。 |
| 教学时间 | [时间轴](../engine/timeline.py)定义按键与暂停节奏，[Lesson IR](../engine/lesson_ir.py)统一帧采样。视频与[网页轨道](../engine/web_track.py)共用它；自由观察不负责重新求解 Blender 模型。 |
| 画面 | [指定帧与正式视频](../engine/cut.py)共用取景、合成和转场。GPU 渲染、视口高亮和教学插值只解释「怎么看」，不修改源快照。 |
| 表现 | [主题系统](../engine/theme.py)是视觉语言的单一事实源：`engine/themes/*.json` 的色板、字体角色、字号比例和圆角由主视频、分享素材与跟练页 CSS 共同消费；主题随 `lesson.meta.json` 传递。默认 `studio` 逐像素不变，观看者的字号/提示/高对比/单步循环属于页面偏好，不进入视频生产。[展示系统契约](../engine/presentation.py)（纯标准库）统一字段名、CSS 变量映射、高对比色板与偏好注册表，真实播放器、静态站预览与测试都从它生成，避免两份控件/主题清单漂移。[跟练页共享壳](../engine/viewer_shell.py)（`viewer_shell.py`）持有离线 monolithic 页与拆分在线播放器共用的 DOM、CSS 与运行时；历史课程数据提取与 schema 校验在 [viewer_split.py](../engine/viewer_split.py)，拆分 CLI 见 `scripts/split_viewer.py`，生产接入（`site_build.py` 派生、失败回退与历史课程源解析）与剩余边界见 [VIEWER-SPLIT.md](VIEWER-SPLIT.md)。 |
| 交付 | [构建与打包](../studio.py)检查冻结输入和产物凭据。正式离线包包含独立回放；草稿帧不是发布产物，不能代替整课解码和发布验收。 |

同一课程命令使用同一把锁。构建中间产物在 `build/`；对外分发使用 `pack` 的离线 ZIP。不从预览结果补写正式回执，也不把旧快照冒充新版本验证。

## 改动后先验证哪一层

| 改动 | 先验证 | 正式交付前 |
| --- | --- | --- |
| 仅改标题或片头片尾文案 | 用 `frames --frame` 检查首屏、最长标题、章边、片尾，复用已核验草稿快照。 | 文案烧进视频或网页，发布新版仍需完整构建和打包。 |
| 改建模命令、选区、拓扑或 Blender 版本 | 独立原生回放、几何校验及正负样本；换 Blender 版本必须用新目录，不以草稿缓存命中作证。 | 检查成品、暂停点及离线回放。 |
| 改节奏、镜头或渲染 | 固定代表帧核对画面、时间轴对照；性能改动跑短探针，标清渲染后端和样本。 | 视频与网页同步、完整解码和打包。不同帧数的总时长不算同口径提速。 |
| 改主题或播放器样式 | `tests/test_theme.py` 的 `studio` 黄金像素哈希、三主题分享合成测试与 `tests/test_preferences.py`；再用 `frames --theme` 看代表帧。 | 默认主题不改旧成片；换主题后重建并检查 `lesson.meta.json`、分享素材与页面视觉一致。 |
| 仅改 README 宣传或实测记录 | 核对图片、链接、数字的版本与口径。 | 文档单独提交，不需要重出课件。 |

## 几何能力边界与依赖方向

课程 JSON 已经是建模语言：它用有限命令（`S/G/E/LOOP/CUT/FACE/...`）、选择器和 `expect`/`judgment` 声明表达形状与验收，不夹带任意 Python。当前不需要第二套建模 DSL 或几何能力注册平台；需要守住的是**已形成的通用能力不被课程实验和重复脚本反向绑住**。

| 区 | 归它管 | 禁止 |
| --- | --- | --- |
| `courses/<id>/<id>.json` + `judgment.json` | 建模意图、教学步骤、契约与探头声明 | Python、课程专属算法 |
| `engine/` | 通用建模执行层（`scene.py`/`mesh_ops.py`/`export.py`）与几何内核 | 导入 `courses/`、`scripts/`、`tools/` |
| `scripts/`、`tools/` | 质量、证据、构建与发布；消费引擎和课程**数据**（JSON/快照） | 导入或动态加载课程目录里的 `.py` |
| `courses/<id>/variants/`、`courses/<id>/tools/` | 课程变体、负样本、审计与实验入口，可导入 `engine/` | 被引擎或通用生产脚本依赖 |

现有几何内核（约 4,080 行，Blender 无关模块与执行层分列；行数于 2026-12-22 实测）：

| 模块 | 职责 |
| --- | --- |
| `geometry_math.py`（695） | 精确三角面最近点、相交、距离与 BVH |
| `geometry_structure.py`（382） | 连通分量、边界环、流形/朝向、有向体积 |
| `geometry_intent.py`（238） | 对称、开口、薄壳与结构契约组合 |
| `vessel_geometry.py`（1180） | 器皿分类、壁厚、空腔体积、控制环 |
| `vessel_evidence_core.py`（345） | 器皿证据 schema 与契约校验 |
| `vessel_probe.py`（324） | Blender 器皿探头公共采集与 schema-2 证据组装（课程入口只声明 profile） |
| `mesh_ops.py`（582） | Blender 网格选择、切割、编辑执行层 |
| `cage_surface.py`（268） | 控制笼表面精确投影 |
| `topology_math.py`（65） | NumPy 三角面自相交检测 |

能力进入 `engine/` 的条件：有一个真实会失败的几何场景，配套契约或探头及至少一个负样本；只有课程声明能解决时不写 Python；单课程规划器或实验脚本要等第二门课程真实消费后再抽象。门禁见 `tests/test_dependency_boundary.py`（AST 与路径污点扫描，覆盖普通导入、`importlib`/`runpy`、`subprocess` 与 `sys.path`）与 `tests/test_tool_convergence.py`（重复工具必须保持薄启动器/薄 profile）。

2026-12-22 治理边界：

- 测试分层由各模块顶部的 `# test-suite:` 元数据自动发现（`run_tests.discover_suites`：普通 `tests/test_*.py` 默认进快速单元测试，特殊层显式声明 blender/geometry/audit/opt-in/course/manual，未知声明 fail-closed）；仍属中心策略的变更域规则拆到 `tests/runner/fragments/*.py`，由 `tests/runner/registry.py` 自动发现并按 order 排序合并。`tests/runner/**` 与 `tests/docs_index.py` 变更自动升级完整默认门禁。
- `docs/INDEX.md` 只保留状态约定、分区总览与维护约定；仓库级文档索引行拆到 `docs/index.d/{governance,courses,evidence,engineering}.md`，`tests/docs_index.py` + `tests/test_docs.py` 自动发现全部分区页，并与各课程 `DOCS.md` 自动收集结果合并校验链接、覆盖、状态与历史标记。新增仓库文档改对应分区页，课内文档改本课 `DOCS.md`。
- `courses/bow/variants/autonomous_repair.py` 是蝴蝶结实验区自有的修复闭环，由研究测试 `tests/test_bow_repair.py` 调用；不再位于 `scripts/`，也不进入 `studio.py build`。
- `tools/audit_blend.py` 是审计脚本唯一实现，同时输出 `within_2_6mm` 与 `within_1_3mm`；`courses/tshirt-{b,b2,c,d}/tools/audit_blend.py` 全部是兼容入口的薄启动器。
- `tools/render_evidence.py` 是 T 恤证据板渲染的唯一实现；`courses/tshirt-{b,b2,c}/tools/render_evidence.py` 是兼容入口的薄启动器。
- `engine/vessel_probe.py` 拥有器皿测量与证据组装；`courses/goblet/vessel_probe.py`（`control_rings=z_levels`、无 `radial_scan`）与 `courses/goblet_cavity/vessel_probe.py`（`control_rings=loops_compat`、含 `radial_scan`）只剩 `PROFILE` 声明。收敛前后两份真实 Blender 实测证据除 `seconds` 计时字段外逐字段一致。

语义约束扩展（2026-12-22）：

- `scripts/course_structure_probe.py` 在结构探针中记录修改器参数（`SUBSURF` 级别、`SOLIDIFY` 厚度/偏移、`BEVEL` 宽度/段数/限角、`MIRROR` 合并阈值、`SIMPLE_DEFORM` 角度）；`engine/geometry_intent.py` 支持结构契约的可选 `modifier_params` 字段，按参数区间或枚举值校验，现有结构契约已为 lamp / tshirt-d / goblet 声明参数区间。
- `engine/vessel_evidence_core.py` 提供可选的 `loops.profile_corridor`：以已匹配语义环为锚点做保形 PCHIP 插值，要求语义环之间的中间控制环雷达半径落在相对容差内；`courses/goblet/vessel_evidence.py` 启用 `rel_tol=0.15`。
- 零规则课程（chair / desk / nightstand）影子语义实验：`engine/zero_rule_l1.py` 与 `engine/zero_rule_l2.py` 仅从匿名世界空间部件提取基础健康、局部厚度、承载面、支撑、接触、接地建议，输出 `mode=shadow`、置信度、四态状态（pass/fail/uncertain/not_applicable）与不确定原因，分析前按三角形连通分量拆分多连通对象，不阻断构建；入口 `scripts/zero_rule_shadow.py`，盲测评估 `scripts/zero_rule_experiment.py`，压力实验 `scripts/zero_rule_stress.py`（几何不变性、表示不变性、反事实连续扫描）、`scripts/zero_rule_topology_stress.py`（实体关系、非凸壁厚、结构角色）、`scripts/zero_rule_blind_stress.py`（第四轮完全包含/尺度、开放网格测量边界、装配反事实、跨模型盲测）、`scripts/zero_rule_identity_stress.py`（第五轮连通分量对象组织不变性、角色稳定性、四态适用范围、薄壳测量边界与最坏模型 P95）、`scripts/zero_rule_geometry_identity_stress.py`（第六轮焊接/布尔并集、拓扑表示、空间姿态/重力/悬挂、碎片/装饰/分段部件反事实实验）、`scripts/zero_rule_structure_fix_stress.py`（第七轮精确接触图、复合承载面簇与旋转扫描）、`scripts/zero_rule_unseen_model_audit.py`（第八轮未见模型盲测与接地承载板适用性判定）、`scripts/zero_rule_dual_frame_stress.py`（第九轮体坐标固有结构与重力承载双帧语义，核心入口 `zero_rule_shadow.analyze_frames`）、`scripts/zero_rule_overhead_attachment_stress.py`（第十轮承载面上方接触链关系 `overhead_attachment`，四态补充结构检查）、独立研究原型 `engine/zero_rule_internal_structure.py` + `scripts/zero_rule_internal_structure_probe.py`（第十一轮单网格内部结构身份，**未接入正式判定**，仅由探针和单测导入）、独立几何表示原型 `engine/zero_rule_geometry_evidence.py`（支持 opt-in `grid_phase` 与 `grid_supersample` 采样诊断，默认不变）+ `scripts/zero_rule_geometry_representation_study.py`（第十二轮身体坐标系/表面采样/曲面多证据账本，**未接入正式判定**）、独立稳定性原型 `engine/zero_rule_structure_stability.py`（跨分辨率 S 评分）+ `engine/zero_rule_structure_geometry.py`（共享三角面/边界）+ `engine/zero_rule_structure_components.py`（区域→组件聚合）+ `engine/zero_rule_surface_evidence.py`（曲面承载几何证据）+ `scripts/zero_rule_structure_stability_study.py`（第十三轮研究脚本，**未接入正式判定**）、独立表示不变性原型 `engine/zero_rule_representation_invariance.py`（规范平面坐标架/扰动分析）+ `scripts/zero_rule_representation_invariance_study.py`（第十四轮研究脚本，**未接入正式判定**）、独立多尺度共识原型 `engine/zero_rule_multiscale_consensus.py`（组件级跨尺度共识，保留冲突/缺失尺度/withheld；缺失尺度与重复尺度显式拒绝，匹配用质心+尺寸+见证点全局一对一；支持 legacy `proximity` 与证据化 `evidence` split/merge 政策）+ `engine/zero_rule_mesh_expressions.py`（确定性共形 red-green 网格表达扰动与 T-junction/Hausdorff 诊断）+ `scripts/zero_rule_multiscale_invariance_study.py`（第十五轮研究脚本，**未接入正式判定**）+ `scripts/zero_rule_trustworthiness_study.py`（第十六轮共识契约/右手坐标架/共形扰动/匹配反事实/高分辨率相位可信度研究，**未接入正式判定**）+ `scripts/zero_rule_consensus_adjudication_study.py`（第十七轮证据化 split/merge 裁决、受控合成真值、真实模型影响与相位共识检验，**未接入正式判定**）+ `scripts/zero_rule_phase_stratified_study.py`（第十八轮相位分层共识、受控相位翻转/消失场景与 grid-supersample 混合实验，**未接入正式判定**）+ `scripts/zero_rule_phase_failure_anatomy_study.py`（第十九轮相位失效解剖与 opt-in `role_margin` 近阈值不确定性审计，**未接入正式判定**）+ `engine/zero_rule_phase_partition.py`（独立相位区域切分重叠图解剖模块）+ `scripts/zero_rule_phase_partition_study.py`（第二十轮区域切分失稳解剖与全局 interval-tolerance 探针，**未接入正式判定**）+ `scripts/zero_rule_robust_extent_study.py`（第二十一轮 opt-in `extent_trim` 稳健区域几何描述子对照实验，**未接入正式判定**）；共享研究夹具与导出自动探测位于 `scripts/zero_rule_geometry_fixtures.py`、`scripts/zero_rule_study_models.py`（仅研究脚本/测试使用）、统一性能基准 `scripts/zero_rule_perf.py`；实体关系模块 `engine/zero_rule_solid.py`。结果见 `docs/zero-rule-experiment.md`、`docs/zero-rule-stress.md`、`docs/zero-rule-topology-stress.md`、`docs/zero-rule-round4-stress.md`、`docs/zero-rule-identity-stress.md`、`docs/zero-rule-geometry-identity-stress.md`、`docs/zero-rule-structure-fix-stress.md`、`docs/zero-rule-unseen-model-audit.md`、`docs/zero-rule-dual-frame-stress.md`、`docs/zero-rule-overhead-attachment-stress.md`、`docs/zero-rule-internal-structure-probe.md`、`docs/zero-rule-geometry-representation-study.md`、`docs/zero-rule-structure-stability-study.md`、`docs/zero-rule-representation-invariance-study.md`、`docs/zero-rule-multiscale-invariance-study.md`、`docs/zero-rule-trustworthiness-study.md`、`docs/zero-rule-consensus-adjudication-study.md`、`docs/zero-rule-phase-stratified-study.md`、`docs/zero-rule-phase-failure-anatomy-study.md`、`docs/zero-rule-phase-partition-study.md`、`docs/zero-rule-robust-extent-study.md` 与 `docs/zero-rule-perf.md`。
- 引擎分层审计（2026-12-22）：`tools/engine_layers_audit.py` 从 `studio.py` 及其子进程阶段脚本（`export.py`、`layout_preflight.py` 与 `call(...)` 字面量）计算静态导入闭包，把 `engine/` 分为 runtime（41 模块 / 9,517 行，51.0%；`studio.py build/preview/pack` 会走到）、tooling（21 / 7,967，仅被 `scripts/`/`tools/` 引用）与 test_only（5 / 1,174）；`zero_rule_*` 研究原型 13 模块 / 4,217 行（22.6%）单独列出。`tests/test_engine_layering.py` 守住两条门禁：runtime 闭包不得导入 `zero_rule_*`；`studio.py` 引用的每个阶段脚本必须存在且落在 runtime 闭包里。复现：`python3 tools/engine_layers_audit.py --check`。注意“不在 runtime 闭包”不等于“研究代码”：几何内核（`geometry_*`/`vessel_*`）由 `scripts/`/`tools/` 的质量门禁消费，属 tooling 层。
- PCHIP 轮廓走廊边界：对非有限坐标/锚点、非法容差和 `min_radius_m` 显式拒绝；合法非单调轮廓与不同控制环密度可通过；仍保持按契约可选启用，不设为所有器皿默认规则。

## 外部参考：只借鉴边界，不引入依赖

- **Manim Community**：只读查看了 [片段路径和连续编码](https://github.com/ManimCommunity/manim/blob/5668ba317124b52a3946ab26df4293488ff67fc3/manim/scene/scene_file_writer.py)与[缓存身份](https://github.com/ManimCommunity/manim/blob/5668ba317124b52a3946ab26df4293488ff67fc3/manim/utils/hashing.py)。值得借的是把后端、编码配置和渲染状态纳入片段身份。Motion Studio 若试分段，先取两个相邻章，仍从全课时间轴获取跨章取景、转场和音轨；不直接移植实现。
- **Blender Studio Pipeline**：[环境固定与成品存放](https://studio.blender.org/tools/pipeline/getting-started)值得参考；当前不需要引入整套制片工具。
- **OpenTimelineIO**：只有需要跨剪辑器交付时，再参考其[时间轴、片段与外部媒体引用](https://opentimelineio.readthedocs.io/en/v0.18.1/)；不替换 Lesson IR。
