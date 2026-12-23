# 文档索引：课程、命令与证据

[项目首页](../../README.md) · [返回索引总览](../INDEX.md)

> 本页是 `docs/INDEX.md` 的自动发现分区索引（由 `tests/test_docs.py` 汇总校验）；新增条目改这里，不改总览页。

| 文档 | 状态 | 职责 |
| --- | --- | --- |
| [COMMANDS.md](../COMMANDS.md) | 当前手册 | 课程 JSON、`expect` 契约、编辑模式（环切/倒角）、通用原语与蝴蝶结/百褶裙案例的详细命令参考 |
| [COMMAND-QUICKREF.md](../COMMAND-QUICKREF.md) | 当前事实源 | 三层命令知识入口（第二层索引）：6 个主题分组与查询方式；由 `scripts/doc_contract.py --write` 从 `engine/command_catalog.py` 生成 |
| [docs/commands/geometry.md](../commands/geometry.md) | 当前事实源 | 主题分组：几何建模（原语与编辑命令；由 command_catalog 生成） |
| [docs/commands/materials.md](../commands/materials.md) | 当前事实源 | 主题分组：材质编辑（新建/设色/粗糙度金属度/指定槽；生成） |
| [docs/commands/selection.md](../commands/selection.md) | 当前事实源 | 主题分组：选择与变换（模式、选择器、G/S/R；生成） |
| [docs/commands/modifiers.md](../commands/modifiers.md) | 当前事实源 | 主题分组：修改器（细分/镜像/阵列/倒角等；生成） |
| [docs/commands/objects.md](../commands/objects.md) | 当前事实源 | 主题分组：物体管理（PICK 活动物体；生成） |
| [docs/commands/inspection.md](../commands/inspection.md) | 当前事实源 | 主题分组：检查验收（线框/顶视/正视；生成） |
| [MODELING.md](../MODELING.md) | 当前手册 | 写给 AI 的建模提示词与几何意图约定 |
| [FIRST-PASS.md](../FIRST-PASS.md) | 当前手册 | 写课入口（第一层，约 1.2k tokens）：最小课程结构、基本规则、能力查询方式与最短验证流程 |
| [COURSE-AUTHORING.md](../COURSE-AUTHORING.md) | 当前手册 | 写课详表（按需）：几何口径、画面陷阱、验证产物、并行写课门禁 |
| [COURSE-PACING.md](../COURSE-PACING.md) | 发布记录快照 | 各版本发布时的播放时长、帧数与分享素材体积；不代表当前实时指标 |
| [SCRIPT-TO-COURSE.md](../SCRIPT-TO-COURSE.md) | 当前事实源 | 脚本→课程草案的覆盖口径与实测：方块/倒角方块逐件 0.00000 m 与顶点数相等，覆盖率三桶（录制/剖面/可推导/程序化）与跨线厨房验证 |
| [COURSE-REUSE-AUDIT.md](../COURSE-REUSE-AUDIT.md) | 历史快照（`e2c13db`） | 当时 7 门课程的复用审计与契约缺口；新增课程未纳入 |
| [SEMANTICS-LEDGER.md](../SEMANTICS-LEDGER.md) | 当前事实源 | 跨 17 门课程的 15 类几何语义台账：课程 JSON `expect`、判断卡探针、结构契约、器皿契约各覆盖什么、哪些语义仅单课程；由 `tools/semantics_ledger.py --write` 生成 |
| [NOVEL-DEFECT-BENCH.md](../NOVEL-DEFECT-BENCH.md) | 当前事实源 | 未见过结构缺陷基线：现有验收层对未登记缺陷族的真实 Blender 拦截/存活矩阵与盲区 |
| [课程文档](../../courses/README.md) | 当前手册 | 到对应课程的 DOCS.md 查看实验、报告和历史记录；总表由课程目录自动收集 |
| [workbench/skirt-spike/README.txt](../../workbench/skirt-spike/README.txt) | 实验记录 | 百褶裙早期实验草稿说明，不参与构建 |
| [docs/media/README.md](../media/README.md) | 当前手册 | 仓库内媒体文件的用途与引用约束 |
| `courses/tshirt-{b2,c,d}/evidence/*.txt` | 原始证据 | 各阶段真实运行的测试、审计、浏览器与重放日志；由课程报告引用，不单独维护 |
