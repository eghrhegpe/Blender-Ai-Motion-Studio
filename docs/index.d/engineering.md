# 文档索引：工程与交接

[项目首页](../../README.md) · [返回索引总览](../INDEX.md)

> 本页是 `docs/INDEX.md` 的自动发现分区索引（由 `tests/test_docs.py` 汇总校验）；新增条目改这里，不改总览页。

| 文档 | 状态 | 职责 |
| --- | --- | --- |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | 当前事实源 | 引擎分层、模块边界、课程源与产物边界、引擎分层门禁读数 |
| [NATIVE-OP-INTEGRATION-POINTS.md](../NATIVE-OP-INTEGRATION-POINTS.md) | 当前事实源 | Blender 原生操作接入点清单（SPIN 实测）：7 个引擎接入点、哪些可派生、何时才值得抽象 |
| [CONVERGENCE-AUDIT-2026-12-22.md](../CONVERGENCE-AUDIT-2026-12-22.md) | 变更交接快照 | 引擎分层审计（runtime/tooling/test_only/research）与 worktree/分支只读盘点：工具、门禁测试、读数与未做事项 |
| [DEPENDENCY-COOPERATION-AUDIT.md](../DEPENDENCY-COOPERATION-AUDIT.md) | 实验记录（2026-12-23） | 依赖协同与双轨分歧审计：真实 import/声明矩阵、几何独立裁判（Trimesh/SciPy/MeshLab）、Three.js 体积与 Chromium 探针、pytest 兼容性、MPFB2 能力核对与自研四问退出台账 |
| [RENDER-PLAN.md](../RENDER-PLAN.md) | 当前手册 | RenderPlan 布局契约、阶段 A 三端布局事实普查、阶段 B 主视频/分享接入、阶段 C WebAdapter 布局契约与像素/盒模型等价证据、阶段 D 1:1 方形独立构图与自定义主题预览、黄金帧基线、优先级与复现命令 |
| [PERFORMANCE.md](../PERFORMANCE.md) | 当前手册 | 性能显微镜当前契约、计数器、L0/L1 运行方式与未解决风险 |
| [PERFORMANCE-LOG.md](../PERFORMANCE-LOG.md) | 历史快照（2026-12-22） | 性能优化动机、多轮实测记录与真实裙课案例；新实测按日期追加到末尾 |
| [ERRORS.md](../ERRORS.md) | 当前手册 | CLI 报错格式、错误码（`E_USAGE` / `E_DEPENDENCY` / `E_TOOL` / `E_COURSE` / `E_STATE` / `E_ARTIFACT` / `E_STAGE`）、退出码、根因摘要与 `studio-error.log` 位置 |
| [GEO_HARDENING.md](../GEO_HARDENING.md) | 变更交接快照 | 几何证据系统通用化 A/B/C 三路：共享 L1/L2 测量引擎、跨课程自动变异、阈值无关口沿分类与体积采样实验 |
| [GEO_GENERALIZATION.md](../GEO_GENERALIZATION.md) | 变更交接快照 | 几何证据系统 R2 泛化压力测试：非对称器型候选轴/把手隔离、极端内腔多级视点、复合几何与性能实测 |
| [TOPOLOGY_OPS_HANDOFF.md](../TOPOLOGY_OPS_HANDOFF.md) | 变更交接快照 | `FILL` / `DELETE_FACE`、cage 分格与验收收口的变更记录和当轮验证 |
| [CLOUD_DEV.md](../CLOUD_DEV.md) | 云主机交接快照 | 固定路径、SSH 密钥、已装工具、常用命令、环境变量与迁移记录 |
| [PRACTICE-TERMS.md](../PRACTICE-TERMS.md) | 实验记录（2026-12-25） | 演练入口术语消歧：四件不同的事被叫作「跟练」、41 个含该词的字面串、审计工具的读数、三个命名方案、落点与影响面、待拍板事项 |
| [SITE.md](../SITE.md) | 当前手册 | 静态站生成器与页面契约：页面生成、导航、URL/跳转、跟练镜像三态的页面表现与生成契约 |
| [VIEWER-SPLIT.md](../VIEWER-SPLIT.md) | 当前手册（2026-12-22） | 播放器壳 / 版本化课程数据 / 不可变媒体三层拆分：11 门 Pages 接入、geometry pool 保留、历史课程源解析、失败回退与缓存风险 |
| [RELEASE-CI.md](../RELEASE-CI.md) | 当前手册 | 线上构建与发布：GitHub 工作流与 Runner、缓存键、发布清单生产、资产传递/回源、BuildID 断点恢复与不重建判据 |
| [LEARNING-SITE.md](../LEARNING-SITE.md) | 设计基线（历史） | 教学门户设计思考与基线期方案记录；不作为当前实现手册，现行实现见 SITE.md / RELEASE-CI.md |
| [FILM-OUTPUT.md](../FILM-OUTPUT.md) | 实验记录（2026-12-24） | 成片输出成本：每帧毫秒级拆分、`--encode` 档位实测，章节分段缓存（改一章 500 s → 42.5 s，逐帧指纹等价）、四次渲染器否证与按章分集（6.6 s 出三集）及复现命令 |
| [OVERLAP-EXPERIMENT.md](../OVERLAP-EXPERIMENT.md) | 历史快照（2026-12-22） | Encoder Overlap 三门完整课程逐帧等价与平衡交叉计时实验及默认启用依据 |
| [R8-PLAYER-RELIABILITY.md](../R8-PLAYER-RELIABILITY.md) | 实验记录（2026-12-23） | 在线拆包播放器原子帧提交、网络故障恢复、分块身份校验、发布复验 |
| [workbench/arachne-course/README.md](../../workbench/arachne-course/README.md) | 实验记录（2026-12-25） | 把 Arachne 的 loft 直译成课程按键的最小实现：翻译判据是每一步前后顶点数不变、位置一一对应（`engine/film.py` 的插入通道只吃这类操作），`loft_steps.py` 与 `build_loft_steps.py` 各管翻译与落盘，`skirt_steps.py` 是同一路线的裙子样本 |
| [COURSE-VERSIONS.md](../COURSE-VERSIONS.md) | 当前规则（2026-12-25） | 一件东西做了好几版怎么进目录：发布版本 / 设计迭代 / 对照版三种机制；对照版（baseline + superseded_by）自动下架但保留页面与互链，不做什么「原地替换」，目录卡不承载内部迭代措辞 |
