# 零规则：21 轮实验一张表

`engine/zero_rule_*.py` 的 21 轮研究，共 22 份文档。逐轮原文（md + json 实测数据）已封存在 `docs/archive/zero-rule-line/`，对应脚本的新输出也写到那里；`tests/test_zero_rule_round*.py` 逐份读取断言。这里只做一张索引表。

**全部 `mode=shadow`，不阻断构建；21 轮研究没有 go/no-go 结论**（`docs/CONVERGENCE-AUDIT-2026-12-22.md`）。下面的数字是研究测量值，不是已上线的检测能力。

| 文档 | 标题 | 关键测量 |
| --- | --- | --- |
| [zero-rule-consensus-adjudication-study](archive/zero-rule-line/zero-rule-consensus-adjudication-study.md) | 零规则第十七轮：split/merge 证据化裁决、受控合成真值与多尺度相位共识 | 受控合成真值：旧 proximity 政策通过 4/8，新 evidence 政策通过 8/8； |
| [zero-rule-dual-frame-stress](archive/zero-rule-line/zero-rule-dual-frame-stress.md) | 零规则第九轮：体坐标固有结构与重力承载双帧语义 / Zero-rule round-9 du | 双帧分离结果（6 模型 × 3 姿态） - 固有结构角色保持：18/18 - 实际发生双帧拆分（结构 up 与重力 up 不同）：12/18（全部为倾斜姿态； |
| [zero-rule-experiment](archive/zero-rule-line/zero-rule-experiment.md) | 零规则课程通用语义实验（影子模式） | 合法变体误报为 0 是冻结样本上的结果； |
| [zero-rule-geometry-identity-stress](archive/zero-rule-line/zero-rule-geometry-identity-stress.md) | Zero-rule round-6 geometric structure identity | 拓扑变化但外形不变 通过：13/13。 |
| [zero-rule-geometry-representation-study](archive/zero-rule-line/zero-rule-geometry-representation-study.md) | 零规则第十二轮：几何表示研究（坐标不变性 / 薄壳表面采样 / 曲面分区 / 多证据） | 实验 B：薄壁/薄壳表面采样 - 薄壁恢复：2/2。 |
| [zero-rule-identity-stress](archive/zero-rule-line/zero-rule-identity-stress.md) | Zero-rule round-5 structure identity & role in | A. 对象合并与拆分不变性 应保持用例通过：24/24（6 个模型/桌子抽象）。 |
| [zero-rule-internal-structure-probe](archive/zero-rule-line/zero-rule-internal-structure-probe.md) | 零规则第十一轮：单一网格内部结构身份研究原型 / Zero-rule round-11 in | 每个结构化区域都带可追溯的输入三角面索引见证（witnesses），通过率 100%。 |
| [zero-rule-multiscale-invariance-study](archive/zero-rule-line/zero-rule-multiscale-invariance-study.md) | 零规则第十五轮：跨表示 / 跨采样 / 跨分辨率结构身份保持 | 分辨率 16/18/24/32 单尺度两两平均 S=0.6855； |
| [zero-rule-overhead-attachment-stress](archive/zero-rule-line/zero-rule-overhead-attachment-stress.md) | 零规则第十轮：承载面上方附着链关系 / Zero-rule round-10 overhea | 结构化反事实：7/7 符合预期。 |
| [zero-rule-perf](archive/zero-rule-line/zero-rule-perf.md) | Zero-rule performance benchmark / 零规则检测器统一性能基准 | 基准模型数：3（3 real Blender-exported control courses (chair, desk, nightstand)），来自真实 Blender 导出网格。 |
| [zero-rule-phase-failure-anatomy-study](archive/zero-rule-line/zero-rule-phase-failure-anatomy-study.md) | 零规则第十九轮：网格相位失效解剖与近阈值角色不确定性审计 | 近阈值角色占比（cutoff 0.05/0.10/0.15）：{'0.05': 0.2415, '0.1': 0.3449, '0.15': 0.7891}。 |
| [zero-rule-phase-partition-study](archive/zero-rule-line/zero-rule-phase-partition-study.md) | 零规则第二十轮：网格相位区域切分失稳解剖与全局容差探针 | 在 0.40 重叠阈值下，约 42.6% 的 region 实例受切分突变或孤儿影响，同时仍有 20 个稳定 1:1 配对发生角色翻转； |
| [zero-rule-phase-stratified-study](archive/zero-rule-line/zero-rule-phase-stratified-study.md) | 零规则第十八轮：相位分层共识稳健性审计与 grid-supersample 相位平滑实验 | 12 模型 res16/24 × phase 0/0.5：单相位（phase0）unanimous 15 → 相位分层 12，withheld 32 → 42； |
| [zero-rule-representation-invariance-study](archive/zero-rule-line/zero-rule-representation-invariance-study.md) | 零规则第十四轮：表示不变性研究（旋转 / 平移 / 重三角化 / 细分 / 分辨率 / 表面 | 改用面积加权三角面质心平面 PCA + 偏度定向的规范坐标架后平均 S=1.0（2/10 个模型改善）。 |
| [zero-rule-robust-extent-study](archive/zero-rule-line/zero-rule-robust-extent-study.md) | 零规则第二十一轮：稳健区域几何描述子（修剪分位 extent）对照实验 | 第二十轮约 32%–53% 的 split/merge/orphan 表示失稳不因此消失。 |
| [zero-rule-round4-stress](archive/zero-rule-line/zero-rule-round4-stress.md) | Zero-rule round 4 blind-spot & counterfactual  | 边界状态显式覆盖率 100.0%：开放薄片不再被当作“厚度正常”，而是输出 measurement_status=unmeasured、unmeasured_parts、confidence 0.25 与明确不确定原因； |
| [zero-rule-stress](archive/zero-rule-line/zero-rule-stress.md) | Zero-rule stress experiments / 零规则通用语义压力实验 | 几何不变性 18/18 通过（yaw/平移/缩放/重命名/换 up 轴），风险分数最大差 0.0 |
| [zero-rule-structure-fix-stress](archive/zero-rule-line/zero-rule-structure-fix-stress.md) | 零规则第七轮：旋转不变接触图与复合承载面选择 / Zero-rule round-7 str | 焊接/布尔并集单连通网格：部件级结构角色仍会丢失（4/4 结构检查变成 not_applicable），本轮未做焊接网格内部结构分割。 |
| [zero-rule-structure-stability-study](archive/zero-rule-line/zero-rule-structure-stability-study.md) | 零规则第十三轮：结构身份稳定性研究（跨分辨率 / 区域→组件 / 曲面承载证据） | 区域→组件层能局部修复倾斜支柱重复计数（6→2）与分段横梁（2→1），但尚不能消除跨分辨率波动。 |
| [zero-rule-topology-stress](archive/zero-rule-line/zero-rule-topology-stress.md) | Zero-rule topology & structure-role stress / 零 | 实体关系区分：16/16 通过 2. 非凸几何与局部壁厚：5/5 通过； |
| [zero-rule-trustworthiness-study](archive/zero-rule-line/zero-rule-trustworthiness-study.md) | 零规则第十六轮：共识与表示实验可信度修复（契约 / 右手系 / 共形细分 / 匹配反事实 / | 共识契约用例 5/5 通过：缺失尺度 unanimous_partial 现在 consensus_kind=None, withheld=True； |
| [zero-rule-unseen-model-audit](archive/zero-rule-line/zero-rule-unseen-model-audit.md) | 零规则第八轮：未见模型盲测与结构检查适用边界 / Zero-rule round-8 uns | 盲测暴露的问题 第六/七轮基线 2437072 在这 3 个未见模型上各产生 3 个结构性 fail（support_structure / grounding / part_connection），合计 9 个。 |
