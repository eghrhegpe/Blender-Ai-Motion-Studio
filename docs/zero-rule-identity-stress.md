# Zero-rule round-5 structure identity & role invariance / 零规则结构身份与角色不变性实验

目标：验证同一份几何在对象合并/拆分、命名与网格顺序变化、辅助件变化下，检测器是否仍理解同一结构；显式区分 `pass / fail / uncertain / not_applicable` 四种状态，不新增缺陷规则、不调课程专属阈值、不升级阻断、不推断设计意图。

所有结果为 `mode=shadow, blocking=false`；零训练、无课程 ID、无对象名、无课程专属阈值。

## A. 对象合并与拆分不变性

应保持用例通过：**24/24**（6 个模型/桌子抽象）。每个对象先按三角形连通分量拆分，再进入 L1/L2；结构语义按bearing/support几何盒与关系指纹比较，不看标签顺序。

| 模型 | 表示变体 | 通过 | 拆分前后分量 | 差异键 |
|---|---|:--:|---|---|
| synthetic_table | all_objects_merged_one_object | PASS | 4→4 | - |
| synthetic_table | pairwise_merged_objects | PASS | 4→4 | - |
| synthetic_table | all_merged_reversed_concatenation | PASS | 4→4 | - |
| synthetic_table | bearing_merged_with_support_object | PASS | 4→4 | - |
| chair | all_objects_merged_one_object | PASS | 6→6 | - |
| chair | pairwise_merged_objects | PASS | 6→6 | - |
| chair | all_merged_reversed_concatenation | PASS | 6→6 | - |
| chair | bearing_merged_with_support_object | PASS | 6→6 | - |
| desk | all_objects_merged_one_object | PASS | 8→8 | - |
| desk | pairwise_merged_objects | PASS | 8→8 | - |
| desk | all_merged_reversed_concatenation | PASS | 8→8 | - |
| desk | bearing_merged_with_support_object | PASS | 8→8 | - |
| nightstand | all_objects_merged_one_object | PASS | 4→4 | - |
| nightstand | pairwise_merged_objects | PASS | 4→4 | - |
| nightstand | all_merged_reversed_concatenation | PASS | 4→4 | - |
| nightstand | bearing_merged_with_support_object | PASS | 4→4 | - |
| lamp | all_objects_merged_one_object | PASS | 4→4 | - |
| lamp | pairwise_merged_objects | PASS | 4→4 | - |
| lamp | all_merged_reversed_concatenation | PASS | 4→4 | - |
| lamp | bearing_merged_with_support_object | PASS | 4→4 | - |
| shelf | all_objects_merged_one_object | PASS | 6→6 | - |
| shelf | pairwise_merged_objects | PASS | 6→6 | - |
| shelf | all_merged_reversed_concatenation | PASS | 6→6 | - |
| shelf | bearing_merged_with_support_object | PASS | 6→6 | - |

## B. 结构角色稳定性

通过：**42/42**。可见辅助对象不改变地面/支撑组；把辅助网格并入现有对象后，连通分量拆分应得到与独立辅助对象相同的语义指纹。

| 模型 | 变体 | 通过 | 辅助件数 | 差异键 |
|---|---|:--:|---:|---|
| synthetic_table | rename_only | PASS | - | - |
| synthetic_table | reverse_object_order | PASS | - | - |
| synthetic_table | rename_and_reverse_order | PASS | - | - |
| synthetic_table | shuffle_vertex_and_triangle_order | PASS | - | - |
| synthetic_table | add_one_far_auxiliary_part | PASS | 1 | - |
| synthetic_table | add_three_far_auxiliary_parts | PASS | 3 | - |
| synthetic_table | auxiliary_merged_into_existing_object | PASS | 1 | - |
| chair | rename_only | PASS | - | - |
| chair | reverse_object_order | PASS | - | - |
| chair | rename_and_reverse_order | PASS | - | - |
| chair | shuffle_vertex_and_triangle_order | PASS | - | - |
| chair | add_one_far_auxiliary_part | PASS | 1 | - |
| chair | add_three_far_auxiliary_parts | PASS | 3 | - |
| chair | auxiliary_merged_into_existing_object | PASS | 1 | - |
| desk | rename_only | PASS | - | - |
| desk | reverse_object_order | PASS | - | - |
| desk | rename_and_reverse_order | PASS | - | - |
| desk | shuffle_vertex_and_triangle_order | PASS | - | - |
| desk | add_one_far_auxiliary_part | PASS | 1 | - |
| desk | add_three_far_auxiliary_parts | PASS | 3 | - |
| desk | auxiliary_merged_into_existing_object | PASS | 1 | - |
| nightstand | rename_only | PASS | - | - |
| nightstand | reverse_object_order | PASS | - | - |
| nightstand | rename_and_reverse_order | PASS | - | - |
| nightstand | shuffle_vertex_and_triangle_order | PASS | - | - |
| nightstand | add_one_far_auxiliary_part | PASS | 1 | - |
| nightstand | add_three_far_auxiliary_parts | PASS | 3 | - |
| nightstand | auxiliary_merged_into_existing_object | PASS | 1 | - |
| lamp | rename_only | PASS | - | - |
| lamp | reverse_object_order | PASS | - | - |
| lamp | rename_and_reverse_order | PASS | - | - |
| lamp | shuffle_vertex_and_triangle_order | PASS | - | - |
| lamp | add_one_far_auxiliary_part | PASS | 1 | - |
| lamp | add_three_far_auxiliary_parts | PASS | 3 | - |
| lamp | auxiliary_merged_into_existing_object | PASS | 1 | - |
| shelf | rename_only | PASS | - | - |
| shelf | reverse_object_order | PASS | - | - |
| shelf | rename_and_reverse_order | PASS | - | - |
| shelf | shuffle_vertex_and_triangle_order | PASS | - | - |
| shelf | add_one_far_auxiliary_part | PASS | 1 | - |
| shelf | add_three_far_auxiliary_parts | PASS | 3 | - |
| shelf | auxiliary_merged_into_existing_object | PASS | 1 | - |

## C. 适用范围反事实（四态）

通过：**10/10**；非水平承载模型结构误判为缺陷：**0**。对杯子、蝴蝶结、高脚杯与单闭盒，结构检查显式为 `not_applicable`，不再输出结构性 fail。

| 模型 | 类型 | 通过 | 结构状态 | 结构 fail | n/a 代码 |
|---|---|:--:|---|---|---|
| synthetic_closed_box | non_horizontal_bearing | PASS | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable | - | bearing_surface,support_structure,part_connection,grounding |
| cup | non_horizontal_bearing | PASS | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable | - | bearing_surface,support_structure,part_connection,grounding |
| bow | non_horizontal_bearing | PASS | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable | - | bearing_surface,support_structure,part_connection,grounding |
| goblet | non_horizontal_bearing | PASS | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable | - | bearing_surface,support_structure,part_connection,grounding |
| synthetic_table | horizontal_bearing | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | - | - |
| chair | horizontal_bearing | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | - | - |
| desk | horizontal_bearing | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | - | - |
| nightstand | horizontal_bearing | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | - | - |
| lamp | horizontal_bearing | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | - | - |
| shelf | horizontal_bearing | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | - | - |

## D. 合法薄壳、开口状态与支撑方式

通过：**10/10**；厚度端点区分：**True**。厚度不足只表示几何测量异常，不自动解释为设计缺陷；单层片/开口壳体/非流形网格输出 `uncertain`，薄但有明确测量证据的闭合壳输出 `fail`，且 uncertainty 保留“可能是有意设计”的说明。

| 用例 | 期望 | 实际状态 | 测量状态 | 覆盖率(reliable/total) | 壁厚比 | 通过 | 备注 |
|---|---|---|---|---|---:|:--:|---|
| closed_shell_thickness_0.004 | fail | fail | measured | 1/1 | 0.0043 | PASS | thickness sweep, geometry topology unchanged |
| closed_shell_thickness_0.008 | fail | fail | measured | 1/1 | 0.0086 | PASS | thickness sweep, geometry topology unchanged |
| closed_shell_thickness_0.02 | either | pass | measured | 1/1 | 0.02149 | PASS | thickness sweep, geometry topology unchanged |
| closed_shell_thickness_0.04 | pass | pass | measured | 1/1 | 0.04298 | PASS | thickness sweep, geometry topology unchanged |
| closed_shell_thickness_0.08 | pass | pass | measured | 1/1 | 0.08595 | PASS | thickness sweep, geometry topology unchanged |
| thin_shell_with_top_rim_hole | uncertain | uncertain | partial | 0/1 | 0.0086 | PASS | opening state changed; wall measurement cannot be treated as normal |
| single_layer_open_sheet | uncertain | uncertain | unmeasured | 0/1 | - | PASS | single-layer surface has no wall thickness to measure |
| nonmanifold_shared_edge | uncertain | uncertain | unmeasured | 0/1 | - | PASS | non-manifold topology makes wall sampling unreliable |
| variable_wall_thin_side | fail | fail | measured | 1/1 | 0.00912 | PASS | one thin wall among thick walls is a local measurement anomaly |
| support_method_attached_vs_detached_leg | fail | fail | measured | 4/4 | 0.05538 | PASS | same fixture; leg moved away from bearing; geometric relation fails without inferring intent |
| thin_shell_design_intent_not_decided | uncertainty_disclosure | fail | measured | - | - | PASS | thin shell is flagged geometrically while uncertainty records it may be intentional |

## E. 最坏模型性能与内部计数

热运行次数：5；最坏模型：**lamp**，P95 = **234.7824 ms**。不把最慢模型藏在平均值里；薄壳/容器的各分量耗时单独保留。

| 模型 | 源部件 | 分析分量 | 冷 ms | 热均 ms | P50 ms | P95 ms | 最大 ms | 查询 | 候选/原始三角对 | 剪枝后减少 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| chair | 6 | 6 | 14.4237 | 14.623 | 14.582 | 14.9351 | 14.9587 | 4 | 210/2112 | 0.9006 |
| desk | 8 | 8 | 24.3597 | 23.4666 | 23.4544 | 23.9071 | 23.9427 | 11 | 161/2304 | 0.9301 |
| nightstand | 4 | 4 | 43.2073 | 42.7619 | 42.3612 | 44.3171 | 44.7297 | 3 | 20/1008 | 0.9802 |
| cup | 2 | 2 | 31.8013 | 30.969 | 29.3789 | 36.3419 | 37.7607 | 0 | 0/0 | None |
| lamp | 4 | 4 | 220.8403 | 227.537 | 230.0698 | 234.7824 | 235.7261 | 3 | 96/193040 | 0.9995 |
| shelf | 6 | 6 | 12.2209 | 12.4328 | 12.3119 | 13.0295 | 13.1181 | 11 | 60/1008 | 0.9405 |
| bow | 3 | 4 | 70.6258 | 72.3107 | 70.9203 | 80.3426 | 81.6543 | 0 | 0/0 | None |
| goblet | 1 | 1 | 115.29 | 113.428 | 112.6804 | 115.8659 | 116.2241 | 0 | 0/0 | None |

最坏模型内部计数：containment_candidates=0，containment_checks=0，point_in_mesh_tests=448，bvh_queries=3，visited_node_pairs=41，pruned_nodes=25。
最坏模型各连通分量 L1 耗时（ms）：part_1(底座)=8.3522；part_2(立柱)=6.8136；part_3(灯罩)=54.6495；part_4(扩散片)=8.2117
包含关系计数探针（大盒内含小盒，直接实体关系统计路径）：containment_candidates=1，containment_checks=1，point_in_mesh_tests=8，bvh_queries=1，relation=contained。最坏模型结构路径未出现嵌套 AABB 支撑候选，因此其包含候选计数为 0；不虚构包含检查工作量。

## 四种状态与保留边界

- `pass`：有充分证据支持通过。
- `fail`：有充分证据支持几何异常（不等于自动判定设计错误）。
- `uncertain`：测量或证据不足（开放片、带缺口薄壳、非流形、低置信度采样）。
- `not_applicable`：当前结构不适用该方法（非水平承载模型的结构角色检查）。

保留：contained 关系、尺度感知容差、拓扑/壁厚可信度、辅助对象隔离、shadow 非阻断。
未解决：合法薄壳的 shadow 告警仍诚实保留；结构角色仍偏向水平承载面；长耗时模型 lamp 仍显著慢于控制组；未自动推断设计意图，也未通过课程专属阈值消除任何合法告警。

复现：

```bash
python3 scripts/zero_rule_identity_stress.py --base-root /tmp/zero_round4 --warm-runs 5 --write
python3 -m unittest tests.test_zero_rule_round5 tests.test_zero_rule_round4 tests.test_zero_rule_l1 tests.test_zero_rule_l2
python3 run_tests.py --fast
```
