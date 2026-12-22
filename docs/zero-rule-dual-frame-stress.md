# 零规则第九轮：体坐标固有结构与重力承载双帧语义 / Zero-rule round-9 dual-frame semantics

本轮不新增缺陷规则、不调阈值、不升级阻断。目标是把两个此前共用一组 `up` 向量的问题显式拆开：
1. **固有结构（intrinsic）**：沿调用方提供的体/结构 up 评估几何结构角色；
2. **重力承载（gravity）**：沿物理重力 up 评估支撑与接地。

检测器不猜测体坐标系：未提供 `structure_up` 时 `frames.intrinsic = None`，并显式记录 `structure_frame_supplied=false`。

## 1. 双帧分离结果（6 模型 × 3 姿态）

| 模型 | 固有结构角色保持 | 重力帧角色保持（含 yaw） |
|---|---:|---:|
| synthetic_table | 3/3 | 1/3 |
| chair | 3/3 | 1/3 |
| desk | 3/3 | 1/3 |
| nightstand | 3/3 | 1/3 |
| lamp | 3/3 | 1/3 |
| shelf | 3/3 | 1/3 |

- 固有结构角色保持：**18/18**
- 实际发生双帧拆分（结构 up 与重力 up 不同）：**12/18**（全部为倾斜姿态；`rz90` 不改变 up，故不拆分）
- 倾斜姿态 12 例：固有结构保持 **12/12**；重力帧角色保持 **0/12**；两帧结构角色存在差异 **12/12**，其中状态码层面直接分歧 **11/12**。
- 水平 yaw 控制 6 例：两帧结构角色一致 **6/6**。
- 双帧分析耗时（单次，仅参照）：中位 99.766 ms，P95 445.674 ms，最大 468.413 ms；未做性能优化。

## 2. 倾斜姿态逐项证据

| 模型 | 旋转 | 固有保持 | 重力保持 | 固有承载面 | 重力承载面 | 状态分歧 | 角色差异键 |
|---|---|:--:|:--:|---|---|---|---|
| synthetic_table | rx45 | True | False | part_1 | part_4 | - | bearing,bearing_group,relations,supports |
| synthetic_table | ry45 | True | False | part_1 | None | bearing_surface,support_structure,grounding,part_connection | bearing,bearing_group,relations,states,supports |
| chair | rx45 | True | False | part_1 | None | bearing_surface,support_structure,grounding,part_connection | bearing,bearing_group,relations,states,supports |
| chair | ry45 | True | False | part_1 | None | bearing_surface,support_structure,grounding,part_connection | bearing,bearing_group,relations,states,supports |
| desk | rx45 | True | False | part_8 | None | bearing_surface,support_structure,grounding,part_connection | bearing,bearing_group,relations,states,supports |
| desk | ry45 | True | False | part_8 | None | bearing_surface,support_structure,grounding,part_connection | bearing,bearing_group,relations,states,supports |
| nightstand | rx45 | True | False | part_4 | None | bearing_surface,support_structure,grounding,part_connection | bearing,bearing_group,relations,states,supports |
| nightstand | ry45 | True | False | part_4 | None | bearing_surface,support_structure,grounding,part_connection | bearing,bearing_group,relations,states,supports |
| lamp | rx45 | True | False | part_4 | None | bearing_surface,support_structure,grounding,part_connection | bearing,bearing_group,relations,states,supports |
| lamp | ry45 | True | False | part_4 | None | bearing_surface,support_structure,grounding,part_connection | bearing,bearing_group,relations,states,supports |
| shelf | rx45 | True | False | part_5 | None | bearing_surface,support_structure,grounding,part_connection | bearing,bearing_group,relations,states,supports |
| shelf | ry45 | True | False | part_5 | None | bearing_surface,support_structure,grounding,part_connection | bearing,bearing_group,relations,states,supports |

典型例子：`synthetic_table rx45` 的重力帧结构性状态表面上仍全 `pass`，但它把承载面从桌面 `part_1` 错认成横梁 `part_4`，支撑/关系也跟着改变；固有结构帧仍在 `part_1` 上保持。只看状态码会漏掉这种角色错认，所以双帧对照同时比较承载面、承载组、支撑组与接触关系。

## 3. 未提供结构 up 时的契约

- `structure_frame_supplied` = `False`
- `frames.intrinsic is None` = `True`
- `structural_roles_equal` = `None`
- `blocking` = `False`

## 4. 剩余边界

- 本轮解决的是“两个坐标系分开报告”，不是自动推断模型设计朝向；调用方仍须提供体/结构 up。
- 焊接/布尔并集单连通网格的内部结构分割仍未实现；悬挂受拉构件仍未识别（无独立下方支撑时 `not_applicable`）。
- 仍为 `mode=shadow, blocking=false`、零训练、无课程 ID/对象名、无课程专属阈值；阈值保持 `PLATE_ASPECT_MAX=0.15 / THIN_ASPECT_MIN=0.02 / GROUND_FRAC=0.02 / CONTACT_FRAC=0.01 / NEAR_GAP_FACTOR=5.0`。
- 禁止词命中：0。

复现：

```bash
python3 scripts/zero_rule_dual_frame_stress.py --base-root /tmp/zero_round4 --write
python3 -m unittest tests.test_zero_rule_round9 tests.test_zero_rule_round8 tests.test_zero_rule_round7
python3 run_tests.py --fast
```
