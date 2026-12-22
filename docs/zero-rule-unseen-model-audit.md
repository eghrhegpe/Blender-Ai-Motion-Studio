# 零规则第八轮：未见模型盲测与结构检查适用边界 / Zero-rule round-8 unseen-model audit

本轮首次在未参与零规则设计与调参的真实课程模型上运行检测器：`cable-tray`（单件封闭薄壳理线槽）、`dual-axis-lamp`（底座+立柱+旋转灯头）、`folding-stand`（底板+铰链圆柱+立板）。仍为零训练、无对象名/课程 ID、无阈值调整、`mode=shadow, blocking=false`。

## 1. 盲测暴露的问题

第六/七轮基线 `2437072` 在这 3 个未见模型上各产生 **3 个结构性 fail**（`support_structure` / `grounding` / `part_connection`），合计 **9** 个。
原因不是几何断裂，而是：选中的水平板本身就是场景最低（接地）构件，下面根本没有独立支撑件。原实现把“没有可检查的独立支撑”误判成“支撑结构失败”。

## 2. 修复后的适用性判定

当且仅当 `bearing` 非空、`support_groups` 为空，且承载板底面与场景地面高度差在 `ground_tolerance` 内时，三项结构检查显式输出 `not_applicable`，并在 `evidence.applicability` 记录 `bearing_is_ground_contact_without_separate_supports`。有独立支撑但断裂/悬空的模型仍走原有 `fail` 路径。

| 模型 | 部件数 | 修复前结构性 fail | 修复后 fail | 修复后 not_applicable | 适用性原因 | 其他 fail |
|---|---:|---:|---:|---:|---|---|
| cable-tray | 1 | 3 | 0 | 3 | `bearing_is_ground_contact_without_separate_supports` | local_wall_thickness |
| dual-axis-lamp | 3 | 3 | 0 | 3 | `bearing_is_ground_contact_without_separate_supports` | - |
| folding-stand | 3 | 3 | 0 | 3 | `bearing_is_ground_contact_without_separate_supports` | - |

- 未见模型结构性 fail 合计：**0**（基线 9）
- 未见模型结构性 not_applicable 合计：**9**
- `cable-tray` 壁厚测量仍为 `fail`（min_ratio=0.00587），这是数值薄壳告警，未通过调阈值消除。

## 3. 三模型逐项状态

| 模型 | base | thickness | wall | bearing | support | grounding | connection |
|---|---|---|---|---|---|---|---|
| cable-tray | pass | pass | fail | pass | not_applicable | not_applicable | not_applicable |
| dual-axis-lamp | pass | pass | pass | pass | not_applicable | not_applicable | not_applicable |
| folding-stand | pass | pass | pass | pass | not_applicable | not_applicable | not_applicable |

## 4. 已知 8 门课程回归

- 已知课程结构性 fail 合计：**0**
- 出现结构性 fail 的已知模型：`[]`

| 模型 | 结构性 pass | 结构性 not_applicable | 结构性 fail |
|---|---|---|---|
| chair | bearing_surface,support_structure,part_connection,grounding | - | - |
| desk | bearing_surface,support_structure,part_connection,grounding | - | - |
| nightstand | bearing_surface,support_structure,part_connection,grounding | - | - |
| cup | - | bearing_surface,support_structure,part_connection,grounding | - |
| lamp | bearing_surface,support_structure,part_connection,grounding | - | - |
| shelf | bearing_surface,support_structure,part_connection,grounding | - | - |
| bow | - | bearing_surface,support_structure,part_connection,grounding | - |
| goblet | - | bearing_surface,support_structure,part_connection,grounding | - |

## 5. 剩余边界

- 本轮只处理“承载板自身接地、无独立支撑可查”的适用性误判；没有实现焊接一体网格内部结构分割。
- `bearing_surface` 仍会把接地底板识别为水平承载候选（`pass` + 后续结构检查 `not_applicable`），没有推断“底座/桌面”设计角色。
- 固定世界 up 与体坐标固有结构关系仍未拆成双帧；悬挂结构现在会落入 `not_applicable` 而非被误报为 fail，但仍未被识别为受拉支撑。
- 阈值快照：L1 `{'PLATE_ASPECT_MAX': 0.15, 'THIN_ASPECT_MIN': 0.02, 'HORIZONTAL_PLATE_MAX': 0.15, 'THIN_WALL_RATIO_MIN': 0.015, 'COMPOSITE_CONTACT_FRAC': 0.01}` / L2 `{'GROUND_FRAC': 0.02, 'CONTACT_FRAC': 0.01, 'NEAR_GAP_FACTOR': 5.0}`；禁止词命中 0。

复现：

```bash
python3 scripts/zero_rule_unseen_model_audit.py --base-root /tmp/zero_round8 --known-root /tmp/zero_round4 --write
python3 -m unittest tests.test_zero_rule_round8 tests.test_zero_rule_round6 tests.test_zero_rule_round7
python3 run_tests.py --fast
```
