# Zero-rule topology & structure-role stress / 零规则实体拓扑与结构角色压力实验

目标：在不引入训练、课程 ID、对象名或课程专属阈值的前提下，验证实体关系、非凸局部壁厚和结构装配角色的几何语义稳定性。

## 1. 实体关系区分：16/16 通过

| 课程 | 用例 | 期望关系 | 实际关系 | 连接判定 | gap m | 穿透深度 m | 结果 |
|---|---|---|---|---|---|---|---|
| chair | touching | touching | touching | True | 0.0 | 0.0 | PASS |
| chair | shallow_penetration | shallow_penetration | shallow_penetration | True | 0.0 | 0.004262443 | PASS |
| chair | deep_embedding | deep_embedding | deep_embedding | True | 0.0 | 0.042623357 | PASS |
| chair | near_gap | near_gap | near_gap | False | 0.05683 | 0.0 | PASS |
| chair | far_gap | far_gap | far_gap | False | 0.22732 | 0.0 | PASS |
| desk | touching | touching | touching | True | 0.0 | 0.0 | PASS |
| desk | shallow_penetration | shallow_penetration | shallow_penetration | True | 0.0 | 0.002658389 | PASS |
| desk | deep_embedding | deep_embedding | deep_embedding | True | 0.0 | 0.026583886 | PASS |
| desk | near_gap | near_gap | near_gap | False | 0.035446 | 0.0 | PASS |
| desk | far_gap | far_gap | far_gap | False | 0.141784 | 0.0 | PASS |
| nightstand | touching | touching | touching | True | 0.0 | 0.0 | PASS |
| nightstand | shallow_penetration | shallow_penetration | shallow_penetration | True | 0.0 | 0.001177118 | PASS |
| nightstand | deep_embedding | deep_embedding | deep_embedding | True | 0.0 | 0.011771177 | PASS |
| nightstand | near_gap | near_gap | near_gap | False | 0.015694 | 0.0 | PASS |
| nightstand | far_gap | far_gap | far_gap | False | 0.062776 | 0.0 | PASS |
| synthetic | through_plate_embedding | deep_embedding | deep_embedding | True | 0.0 | 0.1 | PASS |

## 2. 非凸几何与局部壁厚：5/5 通过；真实控制组误报 0/3

| 用例 | 壁厚代理通过 | 壁厚最小比值 | OBB 通过 | OBB 最小比值 | 结果 |
|---|---|---|---|---|---|
| hollow_thin_shell_0.008 | False | 0.0086 | False | None | PASS |
| hollow_thick_shell_0.04 | True | 0.04298 | False | None | PASS |
| open_sheet_unmeasured | True | None | False | 0.0 | PASS |
| thick_plate_plus_thin_fin_0.008 | False | 0.01333 | False | 0.01333 | PASS |
| thick_plate_plus_thick_fin_0.2 | True | 0.07054 | True | 0.1 | PASS |

壁厚代理用于非凸薄壁与局部薄刺，OBB 主轴外接框仍作为板件/薄片的主指标；抽屉等薄壁壳体可能是有意设计，因此壁厚仅作为 shadow 证据与独立建议。

## 3. 结构角色稳定性：4/4 通过

| 用例 | 支持组 | 连接关系 | 结果 |
|---|---|---|---|
| baseline_legs_plus_beam | part_2+part_3+part_4 | touching | PASS |
| split_leg_into_two_touching_parts | part_2+part_3+part_4+part_5 | touching | PASS |
| split_beam_into_two_touching_parts | part_2+part_3+part_4+part_5 | touching | PASS |
| merge_beam_into_leg_object | part_2+part_3+part_4 | touching | PASS |

## 4. 约束与未解决风险

- 穿透深度使用内部顶点/边采样到最近表面的距离代理，不是精确布尔实体深度；完全包含且表面不相交的实体仍可能落入 gap 分类。
- 浅穿透被当作仍连接（valid_contact=true）并给出 relation 证据；是否缺陷需结合设计意图，未升级为阻断。
- 近间隙/远间隙只给几何分类；装饰性间隙 vs 意外断连的意图无法仅由几何确定。
- 壁厚射线代理只在采样三角面质心探测；开放薄片（无闭合背面）可能无法测量并输出不确定。
- 支持装配邻接使用 AABB 宽相位粗筛；非接触的隐藏内部支撑仍可能漏判。
- 所有输出保持 shadow、blocking=false、零训练。

