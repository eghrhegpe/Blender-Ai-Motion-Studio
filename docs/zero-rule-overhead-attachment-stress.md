# 零规则第十轮：承载面上方附着链关系 / Zero-rule round-10 overhead attachment

本轮仍不新增课程专属规则、不调阈值、不升级阻断。新增一个补充结构关系 `overhead_attachment`：沿所选承载面上方的部件做精确表面接触链检查，显式输出四态，且**不改写**原有四个下方支撑结构检查的结论。它只表达“上方部件是否通过连续接触链附着到承载面”，不推断拉力/压力，也不推断模型外部的锚固。

## 1. 反事实结果

| 用例 | overhead_attachment | 期望 | 原四个结构检查 | 说明 |
|---|---|:--:|---|---|
| suspended_board_baseline | `pass` | `pass` | bearing_surface=pass,support_structure=not_applicable,part_connection=not_applicable,grounding=not_applicable | applicability=`contact_chain_above_bearing` |
| suspended_overhead_near_gap_0.05 | `uncertain` | `uncertain` | bearing_surface=pass,support_structure=not_applicable,part_connection=not_applicable,grounding=not_applicable | applicability=`contact_chain_above_bearing_gap_within_near_band` |
| suspended_overhead_far_gap_0.30 | `fail` | `fail` | bearing_surface=pass,support_structure=not_applicable,part_connection=not_applicable,grounding=not_applicable | applicability=`contact_chain_above_bearing_far_gap` |
| grounded_base_with_mounted_stem_head | `pass` | `pass` | bearing_surface=pass,support_structure=not_applicable,part_connection=not_applicable,grounding=not_applicable | applicability=`contact_chain_above_bearing` |
| ordinary_table_no_parts_above_bearing | `not_applicable` | `not_applicable` | bearing_surface=pass,support_structure=pass,part_connection=pass,grounding=pass | applicability=`no_parts_above_selected_bearing` |
| suspended_board_rigid_rotation_3d | `pass` | `pass` | bearing_surface=pass,support_structure=not_applicable,part_connection=not_applicable,grounding=not_applicable | applicability=`contact_chain_above_bearing` |
| suspended_board_uniform_scale_2.5 | `pass` | `pass` | bearing_surface=pass,support_structure=not_applicable,part_connection=not_applicable,grounding=not_applicable | applicability=`contact_chain_above_bearing` |

- 结构化反事实：**7/7** 符合预期。
- 同一关系覆盖四态：`fail, not_applicable, pass, uncertain`。
- 悬挂基线：上方悬挂板 + 拉杆 + 顶锚形成连续接触链，`overhead_attachment=pass`；原有下方支撑检查仍按第八轮契约保持 `not_applicable`（未把悬挂误报为失败，也未强行改写旧判据）。
- 微小间隙 0.05m 落在近间隙带内：`uncertain`；大间隙 0.30m：`fail`。
- 原四个结构检查在所有结构化用例上未新增 fail；有下方接地支撑的普通桌仍是 `overhead_attachment=not_applicable`。

## 2. 已知课程与未见课程

| 课程组 | 模型 | overhead_attachment | 原四个结构 fail |
|---|---|---|---|
| 已知 | chair | `not_applicable` | 无 |
| 已知 | desk | `not_applicable` | 无 |
| 已知 | nightstand | `not_applicable` | 无 |
| 已知 | cup | `not_applicable` | 无 |
| 已知 | lamp | `not_applicable` | 无 |
| 已知 | shelf | `not_applicable` | 无 |
| 已知 | bow | `not_applicable` | 无 |
| 已知 | goblet | `not_applicable` | 无 |
| 未见盲测 | cable-tray | `not_applicable` | 无 |
| 未见盲测 | dual-axis-lamp | `pass` | 无 |
| 未见盲测 | folding-stand | `uncertain` (nearest gap=0.016m) | 无 |

- 已知 8 门课程原四个结构 fail 总数：**0**。
- 未见 3 门课程原四个结构 fail 总数：**0**。
- `folding-stand` 底座与上方铰链/面板间最近间隙约 0.016m，落在近间隙带，因此 `overhead_attachment` 报 `uncertain` 而非 fail；这正是四态用于表达证据不足。

## 3. 剩余边界

- 该关系只判断上方部件的接触链连续性，不区分拉力与压力，也不判断模型外部是否有天花板/吊点锚固。
- 焊接/布尔并集单连通网格的内部结构分割仍未实现；自动推断体坐标系仍未实现。
- 所有输出仍为 `mode=shadow, blocking=false`、零训练、无课程 ID/对象名；阈值未改。
- 禁止词命中：0。

复现：

```bash
python3 scripts/zero_rule_overhead_attachment_stress.py \
  --base-root /tmp/zero_round4 --blind-root /tmp/zero_round8 --write
python3 -m unittest tests.test_zero_rule_round10 tests.test_zero_rule_round9 tests.test_zero_rule_round8
python3 run_tests.py --fast
```

报告由 `python3 scripts/zero_rule_overhead_attachment_stress.py --write` 生成。
