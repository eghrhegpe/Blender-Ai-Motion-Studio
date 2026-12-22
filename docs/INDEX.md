# 文档索引与职责边界

[项目首页](../README.md) · [命令参考](COMMANDS.md) · [架构边界](ARCHITECTURE.md) · [性能显微镜](PERFORMANCE.md) · [贡献指南](../.github/CONTRIBUTING.md)

本页是仓库的文档地图：说明每份文档的**职责、状态和事实源**。写文档、搬文件或改课程前先查这里，避免把命令说明、测试结果和历史报告复制到多处。

## 状态约定

- **当前事实源**：随主线更新；冲突时以它为准。
- **当前手册**：稳定操作说明或契约，会随代码更新。
- **历史快照**：记录某一阶段的结果或决策，不随主线更新；不要据此判断当前状态。
- **历史基线 / 发布记录**：保留对照、变体实验或已发布版本数据，供复现与比较。
- **原始证据**：Blender / 测试 / 浏览器运行日志，作为证据保留，不手工改写。

## 入口与治理

| 文档 | 状态 | 职责 |
| --- | --- | --- |
| [README.md](../README.md) | 当前事实源 | 项目首页：角色入口、看课与写课主流程、构建发布、回归测试、原则与许可；只保留摘要并指向下层文档 |
| [START.txt](START.txt) | 当前手册 | 30 秒上手：解压离线包、打开课程与继续编辑的最短路径 |
| [LEARN.md](LEARN.md) | 当前手册 | 知识中心（学习者向）：怎么选课、怎么看跟练页、常用建模术语、作品自查与常见问题 |
| [文档索引](INDEX.md) | 当前事实源 | 本页：文档职责、状态与覆盖门禁说明 |
| [课程工作流 Skill](../.agents/skills/motion-studio-course/SKILL.md) | 当前手册 | AI 编写、预览、构建、验证、打包课程的标准工作流 |
| [CONTRIBUTING.md](../.github/CONTRIBUTING.md) | 当前手册 | 开发环境、测试层级、性能与视觉变更约束、PR 要求 |
| [SECURITY.md](../.github/SECURITY.md) | 当前手册 | 漏洞报告方式与支持范围 |
| [CODE_OF_CONDUCT.md](../.github/CODE_OF_CONDUCT.md) | 当前手册 | 社区行为准则 |
| [ACCESSIBILITY.md](../.github/ACCESSIBILITY.md) | 当前手册 | 跟练页与离线课程的无障碍约定 |
| [LICENSE-SCOPE.md](LICENSE-SCOPE.md) | 当前事实源 | 哪些内容按 MIT 授权、哪些课程与媒体不在授权范围 |
| [SOURCES.md](SOURCES.md) | 当前手册 | 外部素材、字体与参考来源 |

## 课程、命令与证据

| 文档 | 状态 | 职责 |
| --- | --- | --- |
| [COMMANDS.md](COMMANDS.md) | 当前手册 | 课程 JSON、`expect` 契约、编辑模式（环切/倒角）、通用原语与蝴蝶结/百褶裙案例的详细命令参考 |
| [MODELING.md](MODELING.md) | 当前手册 | 写给 AI 的建模提示词与几何意图约定 |
| [FIRST-PASS.md](FIRST-PASS.md) | 当前手册 | 一轮写课通过的硬口径：原语默认尺寸、`near` 归一化、preview 产物与验证入口 |
| [COURSE-PACING.md](COURSE-PACING.md) | 发布记录快照 | 各版本发布时的播放时长、帧数与分享素材体积；不代表当前实时指标 |
| [COURSE-REUSE-AUDIT.md](COURSE-REUSE-AUDIT.md) | 历史快照（`e2c13db`） | 当时 7 门课程的复用审计与契约缺口；新增课程未纳入 |
| [SEMANTICS-LEDGER.md](SEMANTICS-LEDGER.md) | 当前事实源 | 跨 17 门课程的 15 类几何语义台账：课程 JSON `expect`、判断卡探针、结构契约、器皿契约各覆盖什么、哪些语义仅单课程；由 `tools/semantics_ledger.py --write` 生成 |
| [NOVEL-DEFECT-BENCH.md](NOVEL-DEFECT-BENCH.md) | 当前事实源 | 未见过结构缺陷基线：现有验收层对未登记缺陷族的真实 Blender 拦截/存活矩阵与盲区 |
| [zero-rule-experiment.md](zero-rule-experiment.md) | 当前事实源 | 零规则课程影子语义实验：chair / desk / nightstand 的盲测缺陷、合法变体误报、零声明覆盖率与 PCHIP 边界 |
| [zero-rule-stress.md](zero-rule-stress.md) | 当前事实源 | 零规则通用语义压力实验：几何/表示不变性、反事实连续变化与不确定性边界 |
| [zero-rule-topology-stress.md](zero-rule-topology-stress.md) | 当前事实源 | 零规则第三轮压力实验：实体关系（接触/浅穿透/深嵌入/间隙）、非凸壁厚与结构角色 |
| [zero-rule-perf.md](zero-rule-perf.md) | 当前事实源 | 零规则检测器统一性能基准：模型数、冷/热缓存、P50/P95 与成本分解 |
| [zero-rule-round4-stress.md](zero-rule-round4-stress.md) | 当前事实源 | 零规则第四轮盲区与反事实压力实验：完全包含/尺度稳定、开放与非流形壁厚覆盖、装配反事实与跨模型盲测 |
| [COUNTERFACTUAL-R5.md](COUNTERFACTUAL-R5.md) | 实验记录 | 第五轮 Semantic Detail Inset 细节表达反事实对照：高倍率 vs 1-ring 上下文的真实帧、几何 proxy 与四维教学评价初判 |
| [CLIP-AB-R6.md](CLIP-AB-R6.md) | 实验记录 | 第六轮连续片段 A/B 教学验证：三案例 4.3–4.4s 并排视频、逐帧等价/连续追踪、显示上采样与原生细节区分及零额外 GPU 渲染成本投影 |
| [INSET-PROD-PREVIEW-R7.md](INSET-PROD-PREVIEW-R7.md) | 实验记录（2026-12-22） | 第七轮 add_inset 单步生产预览原型：编码前真实布局/操作卡预检、面板外生产一致性与第六轮参考像素差异、零额外 GPU 渲染的边际成本投影；默认生产路径未改 |
| [INSET-COURSE-PREVIEW-R8.md](INSET-COURSE-PREVIEW-R8.md) | 实验记录（2026-12-22） | 第八轮 Goblet 全课程 opt-in add_inset 方形分享预览：35 步/2931 帧批量编码、未触发步骤字节一致、面板外 323/323 一致、同轮墙钟 +1.294%；默认生产路径未改 |
| [INSET-PREVIEW-PACKAGE-R9.md](INSET-PREVIEW-PACKAGE-R9.md) | 实验记录（2026-12-22） | 第九轮 Goblet opt-in add_inset 可播放预览包与清单：35 条分步 + full.mp4 + manifest/使用说明，非空目录拒绝覆盖；默认生产路径未改 |
| [zero-rule-identity-stress.md](zero-rule-identity-stress.md) | 当前事实源 | 零规则第五轮结构身份与角色不变性实验：连通分量对象组织不变性、角色稳定性、四态适用范围、薄壳测量边界与最坏模型 P95 |
| [zero-rule-geometry-identity-stress.md](zero-rule-geometry-identity-stress.md) | 当前事实源 | 零规则第六轮几何结构身份反事实实验：焊接/布尔并集角色丢失、拓扑表示不变性、整体旋转/重力/悬挂/倾斜支撑、碎片与微小间隙容差带 |
| [zero-rule-structure-fix-stress.md](zero-rule-structure-fix-stress.md) | 当前事实源 | 零规则第七轮结构不变性修复：精确接触图消除旋转 AABB 假邻接、复合承载面簇总面积选择、54 姿态扫描与剩余边界 |
| [zero-rule-unseen-model-audit.md](zero-rule-unseen-model-audit.md) | 当前事实源 | 零规则第八轮未见模型盲测：cable-tray / dual-axis-lamp / folding-stand 的结构检查适用边界，9 个结构性 fail 改为 not_applicable |
| [zero-rule-dual-frame-stress.md](zero-rule-dual-frame-stress.md) | 当前事实源 | 零规则第九轮双帧语义：体坐标固有结构 vs 重力承载分别报告，18 例固有保持、12 倾斜例两帧角色全部不同 |
| [zero-rule-overhead-attachment-stress.md](zero-rule-overhead-attachment-stress.md) | 当前事实源 | 零规则第十轮上方附着链关系：`overhead_attachment` 补充结构检查覆盖四态，不改写原四个下方支撑结构结论 |
| [zero-rule-internal-structure-probe.md](zero-rule-internal-structure-probe.md) | 当前事实源 | 零规则第十一轮独立研究原型：单一焊接/并集网格内的体素区间分区、结构角色、接触关系与三角面见证；未接入正式判定 |
| [zero-rule-geometry-representation-study.md](zero-rule-geometry-representation-study.md) | 当前事实源 | 零规则第十二轮独立几何表示研究：身体坐标系任意旋转、薄壳表面采样、8连通曲面分区与多证据账本、负向盲测；未接入正式判定 |
| [zero-rule-structure-stability-study.md](zero-rule-structure-stability-study.md) | 当前事实源 | 零规则第十三轮结构身份稳定性研究：跨分辨率一致率 S、区域→组件聚合（保留见证）、曲面承载几何证据且不抢判角色；未接入正式判定 |
| [courses/tshirt-d/REPORT.md](../courses/tshirt-d/REPORT.md) | 当前事实源 | T 恤正式版 D：49 步方案、拓扑验收、构建/打包/浏览器/原生重放结果 |
| [courses/tshirt-b/REPORT.md](../courses/tshirt-b/REPORT.md) | 历史快照 | T 恤 A/B 方案对照、静态审核核验与连续拓扑证据 |
| [courses/tshirt-b2/REPORT.md](../courses/tshirt-b2/REPORT.md) | 历史快照 | T 恤方案 B2 造型优化（前低后高领、垂袖、`fabric` 材质） |
| [courses/tshirt-c/REPORT.md](../courses/tshirt-c/REPORT.md) | 历史快照 | T 恤方案 C 建模方法优化与 `PIVOT/BEND/MODAPPLY` 通用原语 |
| [薄壳理线槽实验](../courses/cable-tray/README.md) | 实验记录 | 毫米级自交单位、薄壳与指定直线净空反例 |
| [双抽床头柜关联复制](../courses/nightstand/variants/README.md) | 实验记录 | 同形不同位置、网格编辑联动及独立移动的原生对照 |
| [书架阵列路线对照](../courses/shelf/variants/README.md) | 实验记录 | 等距层板的源板厚度、数量和固定间距独立控制 |
| [椅子镜像路线对照](../courses/chair/variants/README.md) | 实验记录 | 同一椅子独立复制、关联复制、双轴镜像与编辑传播 |
| [双耳同轴支座实验](../courses/paired-support/README.md) | 实验记录 | 镜像同步与理线槽共享直线圆形净空 |
| [双轴台灯实验](../courses/dual-axis-lamp/README.md) | 实验记录 | 复合轴中间姿态、局部编辑圆弧与跟练轨道验证 |
| [折叠支架轴心实验](../courses/folding-stand/README.md) | 实验记录 | 三姿态、原生旋转方向与圆弧跟练的可复现验证（非实体铰链） |
| [courses/goblet/README.md](../courses/goblet/README.md) | 当前事实源 | 高脚花器 FILL 正式版：35 步薄壳路线、几何意图与探针对照 |
| [courses/goblet/variants/README.md](../courses/goblet/variants/README.md) | 研究资料 | 高脚花器参数化目标实验：13 环剖面目标推导 35 步、基准与正式课程逐字段相等、矮腹变体真实导出与 3 个反例 |
| [courses/lathe_intent/README.md](../courses/lathe_intent/README.md) | 研究资料 | 第四轮跨形状泛化、第五轮反馈稳定性对照（A/B/C、统一误差预算、停止探针）、第六轮盲测（修复后3/3）、第七轮边界盲测（首次3/3，D/E/F候选回退）、B/C非收敛停止回滚最佳实测状态、第十一轮模型可信度诊断原型、第十二轮独立可表达性审计（A/A′当前自由度、B扩展局部环、C可行性与0.001含边界采样盲区）及第十二轮驱动共享抽取/形状与基线自动发现 |
| [courses/goblet_cavity/README.md](../courses/goblet_cavity/README.md) | 历史基线 | 44 步 cavity 挖腔方案、探针升级与高脚杯/果盘变体实验 |
| [courses/bow/TRANSFER.md](../courses/bow/TRANSFER.md) | 研究资料 | 燕尾几何迁移盲测；可选研究，不属于课程或门禁 |
| [courses/bow/VARIATIONS.md](../courses/bow/VARIATIONS.md) | 研究资料 | 蝴蝶结五类结构差异（宽扁支撑线、离原点束带、不对称飘带、燕尾深浅、加环拓扑）的规则、4 个可执行变体与静态契约 |
| [courses/bow/COMPOSITE.md](../courses/bow/COMPOSITE.md) | 研究资料 | 蝴蝶结复合目标实验：只给旋转/偏移/左右不同/支撑环目标，规划器推导 149 步并通过旋转坐标系契约、原生回放与 8 语义反例 |
| [courses/bow/REPAIR.md](../courses/bow/REPAIR.md) | 研究资料 | 蝴蝶结自主修复闭环：真实诊断账本、证据驱动策略修改、Blender 重跑与全量回归、6 类故障修复与无解有界停止 |
| [workbench/skirt-spike/README.txt](../workbench/skirt-spike/README.txt) | 实验记录 | 百褶裙早期实验草稿说明，不参与构建 |
| [docs/media/README.md](media/README.md) | 当前手册 | 仓库内媒体文件的用途与引用约束 |
| `courses/tshirt-{b2,c,d}/evidence/*.txt` | 原始证据 | 各阶段真实运行的测试、审计、浏览器与重放日志；由课程报告引用，不单独维护 |

## 工程与交接

| 文档 | 状态 | 职责 |
| --- | --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 当前事实源 | 引擎分层、模块边界、课程源与产物边界 |
| [RENDER-PLAN.md](RENDER-PLAN.md) | 当前手册 | RenderPlan 布局契约、阶段 A 三端布局事实普查、阶段 B 主视频/分享接入、阶段 C WebAdapter 布局契约与像素/盒模型等价证据、阶段 D 1:1 方形独立构图与自定义主题预览、黄金帧基线、优先级与复现命令 |
| [PERFORMANCE.md](PERFORMANCE.md) | 当前手册 | 性能显微镜当前契约、计数器、L0/L1 运行方式与未解决风险 |
| [PERFORMANCE-LOG.md](PERFORMANCE-LOG.md) | 历史快照（2026-12-22） | 性能优化动机、多轮实测记录与真实裙课案例；新实测按日期追加到末尾 |
| [ERRORS.md](ERRORS.md) | 当前手册 | CLI 报错格式、错误码（`E_USAGE` / `E_DEPENDENCY` / `E_TOOL` / `E_COURSE` / `E_STATE` / `E_ARTIFACT` / `E_STAGE`）、退出码、根因摘要与 `studio-error.log` 位置 |
| [GEO_HARDENING.md](GEO_HARDENING.md) | 变更交接快照 | 几何证据系统通用化 A/B/C 三路：共享 L1/L2 测量引擎、跨课程自动变异、阈值无关口沿分类与体积采样实验 |
| [GEO_GENERALIZATION.md](GEO_GENERALIZATION.md) | 变更交接快照 | 几何证据系统 R2 泛化压力测试：非对称器型候选轴/把手隔离、极端内腔多级视点、复合几何与性能实测 |
| [TOPOLOGY_OPS_HANDOFF.md](TOPOLOGY_OPS_HANDOFF.md) | 变更交接快照 | `FILL` / `DELETE_FACE`、cage 分格与验收收口的变更记录和当轮验证 |
| [CLOUD_DEV.md](CLOUD_DEV.md) | 云主机交接快照 | 固定路径、SSH 密钥、已装工具、常用命令、环境变量与迁移记录 |
| [SITE.md](SITE.md) | 当前手册 | 静态站生成器与页面契约：页面生成、导航、URL/跳转、跟练镜像三态的页面表现与生成契约 |
| [VIEWER-SPLIT.md](VIEWER-SPLIT.md) | 当前手册（2026-12-22） | 播放器壳 / 版本化课程数据 / 不可变媒体三层拆分：11 门 Pages 接入、geometry pool 保留、历史课程源解析、失败回退与缓存风险 |
| [RELEASE-CI.md](RELEASE-CI.md) | 当前手册 | 线上构建与发布：GitHub 工作流与 Runner、缓存键、发布清单生产、资产传递/回源、BuildID 断点恢复与不重建判据 |
| [LEARNING-SITE.md](LEARNING-SITE.md) | 设计基线（历史） | 教学门户设计思考与基线期方案记录；不作为当前实现手册，现行实现见 SITE.md / RELEASE-CI.md |
| [OVERLAP-EXPERIMENT.md](OVERLAP-EXPERIMENT.md) | 历史快照（2026-12-22） | Encoder Overlap 三门完整课程逐帧等价与平衡交叉计时实验及默认启用依据 |

## 维护约定

1. **单一事实源**：当前命令写 [COMMANDS.md](COMMANDS.md)（`tests/test_docs.py` 校验它覆盖所有课程源用到的命令），当前性能契约写 [PERFORMANCE.md](PERFORMANCE.md)，历史实测写 [PERFORMANCE-LOG.md](PERFORMANCE-LOG.md)，单门课的验收以对应课程 `REPORT.md` / `README.md` 为准。站点领域的事实属主：页面生成、导航、URL/跳转、镜像三态的页面表现与生成契约写 [SITE.md](SITE.md)；Runner、工作流、缓存键、发布清单生产、资产传递/回源、BuildID/断点恢复与发布判据写 [RELEASE-CI.md](RELEASE-CI.md)，其他文档只引用不复述详细实现。
2. **新增文档先定状态**：在本页补一行并链接新文档，状态单元格只用「当前事实源 / 当前手册 / 历史快照 / 历史基线 / …快照 / 研究资料 / 实验记录 / 原始证据」这类生命周期标签；标为历史/快照/基线的文档必须在开头 15 行内放一条含「历史 / 快照 / 基线」字样的状态 blockquote，避免被误读为当前结论。
3. **覆盖与一致性门禁**：`tests/test_docs.py` 要求本页链接仓库内所有受跟踪的 `.md` 文档以及非证据类 `.txt` 文档，并检查：文档内相对链接与标题锚点、README 回链与入口、每份文档至少有一条入链（例外加入 `ORPHAN_ALLOW`）、`site.json` 公开文档存在且在本页有索引、当前手册代码块中的脚本路径存在（历史文档里的旧路径只报告不失败）、历史文档状态标记、以及 [COMMANDS.md](COMMANDS.md) 覆盖全部课程源命令。
4. **只报告不阻断的信号**：`tests/test_docs.py` 每次运行都会在 stderr 打印重复内容文件组（SHA-256 相同，例如多份相同的证据日志）、超过 250 行的文档和历史文档里未命中的脚本路径；这些只作体检提示，不设行数硬门禁，也不据此删除证据。
5. **原始证据不改写**：`courses/tshirt-{b2,c,d}/evidence/*.txt` 保留原始运行输出；若结论变化，由对应课程报告说明，不在日志里补写新结论。
6. **写文档前先查**：优先改已有文档；需要拆页时同步更新本页、`site.json`（若需公开）、`tests/test_docs.py` 的元组与 README 入口。
