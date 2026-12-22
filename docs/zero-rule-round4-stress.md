# Zero-rule round 4 blind-spot & counterfactual stress / 零规则第四轮盲区与反事实压力实验

目标：不扩张检测规则，在 b4d352a 第三轮基线上专门攻击完全包含、开放/非流形网格、装配组织方式和跨模型泛化。所有输出保持 shadow、零训练、无课程 ID/对象名分支。

## 1. 完全包含与穿透深度尺度稳定性：16/16 通过

| 用例 | 尺度 | 期望 | 实际 | connected | valid_contact | depth m | ratio | 结果 |
|---|---|---|---|---|---|---|---|---|
| full_containment_centered | 0.001 | contained | contained | True | False | 0.0008 | 46.188 | PASS |
| full_containment_centered | 1.0 | contained | contained | True | False | 0.8 | 46.188 | PASS |
| full_containment_centered | 1000.0 | contained | contained | True | False | 800.0 | 46.188 | PASS |
| full_containment_centered_scale_spread | 0.001..1000 | ratio_spread<=0.02 | 0.0 | None | None | None | None | PASS |
| full_containment_corner | 0.001 | contained | contained | True | False | 0.0004 | 23.094 | PASS |
| full_containment_corner | 1.0 | contained | contained | True | False | 0.4 | 23.094 | PASS |
| full_containment_corner | 1000.0 | contained | contained | True | False | 400.0 | 23.094 | PASS |
| full_containment_corner_scale_spread | 0.001..1000 | ratio_spread<=0.02 | 0.0 | None | None | None | None | PASS |
| shallow_mostly_outside_peg | 0.001 | shallow_penetration | shallow_penetration | True | True | 5.196e-06 | 0.3665 | PASS |
| shallow_mostly_outside_peg | 1.0 | shallow_penetration | shallow_penetration | True | True | 0.005196152 | 0.3665 | PASS |
| shallow_mostly_outside_peg | 1000.0 | shallow_penetration | shallow_penetration | True | True | 5.196152423 | 0.3665 | PASS |
| shallow_depth_ratio_scale_spread | 0.001..1000 | ratio_spread<=0.02 | 0.0 | None | None | None | None | PASS |
| deep_mostly_outside_peg | 0.001 | deep_embedding | deep_embedding | True | False | 5.1962e-05 | 3.6651 | PASS |
| deep_mostly_outside_peg | 1.0 | deep_embedding | deep_embedding | True | False | 0.051961524 | 3.6651 | PASS |
| deep_mostly_outside_peg | 1000.0 | deep_embedding | deep_embedding | True | False | 51.961524227 | 3.6651 | PASS |
| deep_depth_ratio_scale_spread | 0.001..1000 | ratio_spread<=0.02 | 0.0 | None | None | None | None | PASS |

包含（`contained`）与表面相切/穿透分开：全包含没有三角相交和有效接触，但 connected=true、valid_contact=false，并附带点内奇偶校验的不确定性说明；浅/深穿透阈值和几何 epsilon 改为随场景尺度缩放。

## 2. 开放网格/非流形/变壁厚：6/6 通过；边界状态显式覆盖率 100.0%

| 用例 | 壁厚判定 | 测量状态 | reliable 覆盖率 | 边界边 | 非流形边 | 结果 |
|---|---|---|---:|---:|---:|---|
| open_single_sheet | True | unmeasured | 0.0 | 4 | 0 | PASS |
| closed_thin_shell_0.008 | False | measured | 1.0 | 0 | 0 | PASS |
| closed_thick_shell_0.04 | True | measured | 1.0 | 0 | 0 | PASS |
| nonmanifold_shared_edge | True | unmeasured | 0.0 | 6 | 1 | PASS |
| cube_missing_face | True | partial | 0.0 | 4 | 0 | PASS |
| variable_wall_thin_side_0.008 | False | measured | 1.0 | 0 | 0 | PASS |

开放薄片不再被当作“厚度正常”，而是输出 `measurement_status=unmeasured`、`unmeasured_parts`、confidence 0.25 与明确不确定原因；有孔或非流形的封闭壳输出 `partial/low_confidence` 和 `reliable_rate=0`。`base_geometry_health` 仍不把开放网格自动判为缺陷，但通过 `open_boundary_parts` / `non_manifold_parts` 暴露拓扑事实。

## 3. 装配关系反事实：10/10 个应保持用例通过

| 用例 | 签名保持 | 承载角色保持 | 预期 | 结果 | 备注 |
|---|---|---|---|---|---|
| baseline | True | True | True | PASS |  |
| rename_parts | True | True | True | PASS |  |
| reverse_order | True | True | True | PASS |  |
| permuted_order | True | True | True | PASS |  |
| split_leg_into_two | True | True | True | PASS |  |
| split_beam_into_two | True | True | True | PASS |  |
| merge_beam_into_leg | True | True | True | PASS |  |
| hide_internal_beam | True | True | True | PASS |  |
| add_far_below_auxiliary | True | True | True | PASS | 辅助网格 |
| add_far_side_auxiliary | True | True | True | PASS | 辅助网格 |
| merge_bearing_with_leg | True | False | False | PASS | 已知角色局限（未分解多连通对象内部岛） |
| merge_all_into_one_object | False | False | False | PASS | 已知角色局限（未分解多连通对象内部岛） |

已知角色局限：`merge_bearing_with_leg, merge_all_into_one_object`。重命名、重排、拆分、隐藏横梁和远离承载面的辅助网格均保持原判定；把承载面与支撑件合并成同一个多连通对象时，当前仍按对象级选取承载面，会改变角色或失去承载面。

## 4. 跨模型泛化：新增 5 个真实课程导出模型

- 新增真实模型：5 个；其中结构装配适用（基线识别到水平承载面）2 个（lamp、shelf）。
- 合法模型基线存在失败代码：5/5 个模型，合计 13 个失败代码（含 vessel/decorative 不适用结构检查，以及合法薄壳壁厚 shadow 告警）。
- 盲测缺陷拦截：**15/15**（仅在结构适用模型上注入 detach / thin / embed，不含旧 10 项回归集）。
- 表示不变性（改名校验、重排、0.001/100 倍缩放、旋转平移）：**40/40**。
- 每条建议均带不确定性说明（最小覆盖率 100%）。

| 模型 | 组 | 部件 | 三角面 | 冷 ms | 热均值 ms | 热 P95 ms | 结构失败代码 | 全部失败代码 | contact relation |
|---|---|---:|---:|---:|---:|---:|---|---|---|
| chair | base | 6 | 144 | 12.7049 | 12.6277 | 12.8295 | — | — | touching |
| desk | base | 8 | 304 | 22.5326 | 14.4559 | 14.6026 | — | — | touching |
| nightstand | base | 4 | 200 | 5.974 | 5.8614 | 5.9204 | — | — | touching |
| cup | new_real_model | 2 | 1660 | 29.2403 | 23.223 | 28.1549 | bearing_surface, part_connection, support_structure | bearing_surface, part_connection, support_structure | — |
| lamp | new_real_model | 4 | 4724 | 186.4317 | 183.9698 | 193.601 | — | local_wall_thickness | deep_embedding |
| shelf | new_real_model | 6 | 120 | 8.1259 | 8.2952 | 8.9623 | — | local_thickness, local_wall_thickness | shallow_penetration |
| bow | new_real_model | 3 | 3692 | 49.0161 | 49.3556 | 49.7051 | bearing_surface, part_connection, support_structure | bearing_surface, part_connection, support_structure | — |
| goblet | new_real_model | 1 | 6400 | 99.3599 | 90.7298 | 104.9141 | bearing_surface, part_connection, support_structure | bearing_surface, local_wall_thickness, part_connection, support_structure | — |

### 跨模型盲测明细

| 模型 | 变异 | 类型 | 结果 | 失败代码 |
|---|---|---|---|---|
| chair | detach_bearing | part_connection_fail | PASS | part_connection |
| chair | thin_bearing_0.005 | thickness_fail | PASS | local_thickness, local_wall_thickness |
| chair | penetrating_probe_part | deep_embedding_probe | PASS | — |
| desk | detach_bearing | part_connection_fail | PASS | part_connection |
| desk | thin_bearing_0.005 | thickness_fail | PASS | local_thickness, local_wall_thickness |
| desk | penetrating_probe_part | deep_embedding_probe | PASS | — |
| nightstand | detach_bearing | part_connection_fail | PASS | part_connection |
| nightstand | thin_bearing_0.005 | thickness_fail | PASS | local_thickness, local_wall_thickness |
| nightstand | penetrating_probe_part | deep_embedding_probe | PASS | — |
| lamp | detach_bearing | part_connection_fail | PASS | local_wall_thickness, part_connection |
| lamp | thin_bearing_0.005 | thickness_fail | PASS | local_thickness, local_wall_thickness |
| lamp | penetrating_probe_part | deep_embedding_probe | PASS | local_wall_thickness |
| shelf | detach_bearing | part_connection_fail | PASS | local_thickness, local_wall_thickness, part_connection |
| shelf | thin_bearing_0.005 | thickness_fail | PASS | local_thickness, local_wall_thickness |
| shelf | penetrating_probe_part | deep_embedding_probe | PASS | local_thickness, local_wall_thickness |

`penetrating_probe_part` 的 PASS 来自 `part_connection` 的关系证据（`deep_embedding_supports` / `contact_member_relations` / `deep_embedding` 关系），而不是 `ok=false`；深嵌入继续保持非阻断告警。

### 可复现方式

```bash
# 1) 第四轮实验（缺少课程导出时自动调用 Blender 导出 8 门课）
python3 scripts/zero_rule_blind_stress.py --base-root /tmp/zero_round4 --write
# 2) 统一性能报告（3 个控制组课程）
python3 scripts/zero_rule_perf.py --base-root /tmp/zero_round4 --warm-runs 30 --write
# 3) 定向测试与最终 fast 门禁
python3 -m unittest tests.test_zero_rule_round4 tests.test_zero_rule_l1 tests.test_zero_rule_l2
python3 run_tests.py --fast
```

依赖：Python 3 + numpy；导出阶段需要可用 Blender（脚本通过 `toolchain.find_blender()` 查找）。已有 `/tmp/zero_round4/<course>/output/<course>/{wire.json,mesh.json}` 时会跳过导出。

### 未解决风险与边界

- 完全包含依赖顶点点在闭合网格内的奇偶校验；外层是开放网格或内外表面重合时只能输出不确定性，不能证明实体包含。
- 穿透深度仍是内部顶点/边采样到最近表面的距离代理，不是精确布尔实体深度；极薄/极小尺度下受浮点几何 epsilon 约束（已验证 1e-4–1e3 相对尺度）。
- 开放/非流形网格现在显式报告可靠覆盖率，但不会自动判为缺陷；薄壁壁厚仍是 shadow 告警，合法薄壳（如花器、灯罩）仍会收到非阻断提示。
- lamp/desk/chair/nightstand 等真实模型中可能存在合法深嵌入或薄壳，检测器只在关系/证据中告警，不推断设计意图。
- 跨模型测试发现结构语义目前偏向“水平承载面 + 支撑装配”的家具/器皿形态；单件杯子、蝴蝶结、花器上没有承载面，属于适用范围限制而非缺陷结论。
- 多连通对象内部岛尚未在分析前按连通分量拆分：合并承载面与支撑件、或把全部部件合并成一个对象会改变结构角色。
- 本轮性能为跨模型采样（每模型 5 次热运行，scope 与统一性能报告一致），不替代 docs/zero-rule-perf.md 的 3 模型基准口径；lamp 的深嵌入深度代理已做顶点缓存与包围盒剪枝优化。

