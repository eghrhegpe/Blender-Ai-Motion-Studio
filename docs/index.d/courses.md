# 文档索引：课程、命令与证据

[项目首页](../../README.md) · [返回索引总览](../INDEX.md)

> 本页是 `docs/INDEX.md` 的自动发现分区索引（由 `tests/test_docs.py` 汇总校验）；新增条目改这里，不改总览页。

| 文档 | 状态 | 职责 |
| --- | --- | --- |
| [COMMANDS.md](../COMMANDS.md) | 当前手册 | 课程 JSON、`expect` 契约、编辑模式（环切/倒角）、通用原语与蝴蝶结/百褶裙案例的详细命令参考 |
| [COMMAND-QUICKREF.md](../COMMAND-QUICKREF.md) | 当前事实源 | 全部引擎动词的一页速查表（写法、默认、模式、要点、步骤 expect、示例课程）；由 `scripts/command_quickref.py --write` 从 `engine/command_catalog.py` 生成 |
| [MODELING.md](../MODELING.md) | 当前手册 | 写给 AI 的建模提示词与几何意图约定 |
| [FIRST-PASS.md](../FIRST-PASS.md) | 当前手册 | 写课契约：30 秒起步、必读三份文件、原语默认尺寸、`near` 归一化、preview 产物与验证入口 |
| [COURSE-PACING.md](../COURSE-PACING.md) | 发布记录快照 | 各版本发布时的播放时长、帧数与分享素材体积；不代表当前实时指标 |
| [COURSE-REUSE-AUDIT.md](../COURSE-REUSE-AUDIT.md) | 历史快照（`e2c13db`） | 当时 7 门课程的复用审计与契约缺口；新增课程未纳入 |
| [SEMANTICS-LEDGER.md](../SEMANTICS-LEDGER.md) | 当前事实源 | 跨 17 门课程的 15 类几何语义台账：课程 JSON `expect`、判断卡探针、结构契约、器皿契约各覆盖什么、哪些语义仅单课程；由 `tools/semantics_ledger.py --write` 生成 |
| [NOVEL-DEFECT-BENCH.md](../NOVEL-DEFECT-BENCH.md) | 当前事实源 | 未见过结构缺陷基线：现有验收层对未登记缺陷族的真实 Blender 拦截/存活矩阵与盲区 |
| [课程文档](../../courses/README.md) | 当前手册 | 到对应课程的 DOCS.md 查看实验、报告和历史记录；总表由课程目录自动收集 |
| [workbench/skirt-spike/README.txt](../../workbench/skirt-spike/README.txt) | 实验记录 | 百褶裙早期实验草稿说明，不参与构建 |
| [docs/media/README.md](../media/README.md) | 当前手册 | 仓库内媒体文件的用途与引用约束 |
| `courses/tshirt-{b2,c,d}/evidence/*.txt` | 原始证据 | 各阶段真实运行的测试、审计、浏览器与重放日志；由课程报告引用，不单独维护 |
