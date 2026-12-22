# 文档索引 · 指南与工程

[项目首页](../../README.md) · [文档索引总表](../INDEX.md)

入口、贡献流程、环境与当前工程手册；状态约定见 [INDEX.md](../INDEX.md)。

| 文档 | 状态 | 职责 |
| --- | --- | --- |
| [README.md](../../README.md) | 当前事实源 | 项目首页：角色入口、看课与写课主流程、构建发布、回归测试、原则与许可；只保留摘要并指向下层文档 |
| [START.txt](../START.txt) | 当前手册 | 30 秒上手：解压离线包、打开课程与继续编辑的最短路径 |
| [LEARN.md](../LEARN.md) | 当前手册 | 知识中心（学习者向）：怎么选课、怎么看跟练页、常用建模术语、作品自查与常见问题 |
| [文档索引](../INDEX.md) | 当前事实源 | 本页：文档职责、状态与覆盖门禁说明 |
| [课程工作流 Skill](../../.agents/skills/motion-studio-course/SKILL.md) | 当前手册 | AI 编写、预览、构建、验证、打包课程的标准工作流 |
| [CONTRIBUTING.md](../../.github/CONTRIBUTING.md) | 当前手册 | 开发环境、测试层级、性能与视觉变更约束、PR 要求 |
| [SECURITY.md](../../.github/SECURITY.md) | 当前手册 | 漏洞报告方式与支持范围 |
| [CODE_OF_CONDUCT.md](../../.github/CODE_OF_CONDUCT.md) | 当前手册 | 社区行为准则 |
| [ACCESSIBILITY.md](../../.github/ACCESSIBILITY.md) | 当前手册 | 跟练页与离线课程的无障碍约定 |
| [LICENSE-SCOPE.md](../LICENSE-SCOPE.md) | 当前事实源 | 哪些内容按 MIT 授权、哪些课程与媒体不在授权范围 |
| [SOURCES.md](../SOURCES.md) | 当前手册 | 外部素材、字体与参考来源 |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | 当前事实源 | 引擎分层、模块边界、课程源与产物边界 |
| [RENDER-PLAN.md](../RENDER-PLAN.md) | 当前手册 | RenderPlan 布局契约、阶段 A 三端布局事实普查、阶段 B 主视频/分享接入、阶段 C WebAdapter 布局契约与像素/盒模型等价证据、阶段 D 1:1 方形独立构图与自定义主题预览、黄金帧基线、优先级与复现命令 |
| [PERFORMANCE.md](../PERFORMANCE.md) | 当前手册 | 性能显微镜当前契约、计数器、L0/L1 运行方式与未解决风险 |
| [PERFORMANCE-LOG.md](../PERFORMANCE-LOG.md) | 历史快照（2026-12-22） | 性能优化动机、多轮实测记录与真实裙课案例；新实测按日期追加到末尾 |
| [ERRORS.md](../ERRORS.md) | 当前手册 | CLI 报错格式、错误码（`E_USAGE` / `E_DEPENDENCY` / `E_TOOL` / `E_COURSE` / `E_STATE` / `E_ARTIFACT` / `E_STAGE`）、退出码、根因摘要与 `studio-error.log` 位置 |
| [GEO_HARDENING.md](../GEO_HARDENING.md) | 变更交接快照 | 几何证据系统通用化 A/B/C 三路：共享 L1/L2 测量引擎、跨课程自动变异、阈值无关口沿分类与体积采样实验 |
| [GEO_GENERALIZATION.md](../GEO_GENERALIZATION.md) | 变更交接快照 | 几何证据系统 R2 泛化压力测试：非对称器型候选轴/把手隔离、极端内腔多级视点、复合几何与性能实测 |
| [TOPOLOGY_OPS_HANDOFF.md](../TOPOLOGY_OPS_HANDOFF.md) | 变更交接快照 | `FILL` / `DELETE_FACE`、cage 分格与验收收口的变更记录和当轮验证 |
| [CLOUD_DEV.md](../CLOUD_DEV.md) | 云主机交接快照 | 固定路径、SSH 密钥、已装工具、常用命令、环境变量与迁移记录 |
| [SITE.md](../SITE.md) | 当前手册 | 静态站生成器与页面契约：页面生成、导航、URL/跳转、跟练镜像三态的页面表现与生成契约 |
| [VIEWER-SPLIT.md](../VIEWER-SPLIT.md) | 当前手册（2026-12-22） | 播放器壳 / 版本化课程数据 / 不可变媒体三层拆分：11 门 Pages 接入、geometry pool 保留、历史课程源解析、失败回退与缓存风险 |
| [RELEASE-CI.md](../RELEASE-CI.md) | 当前手册 | 线上构建与发布：GitHub 工作流与 Runner、缓存键、发布清单生产、资产传递/回源、BuildID 断点恢复与不重建判据 |
| [LEARNING-SITE.md](../LEARNING-SITE.md) | 设计基线（历史） | 教学门户设计思考与基线期方案记录；不作为当前实现手册，现行实现见 SITE.md / RELEASE-CI.md |
| [OVERLAP-EXPERIMENT.md](../OVERLAP-EXPERIMENT.md) | 历史快照（2026-12-22） | Encoder Overlap 三门完整课程逐帧等价与平衡交叉计时实验及默认启用依据 |
