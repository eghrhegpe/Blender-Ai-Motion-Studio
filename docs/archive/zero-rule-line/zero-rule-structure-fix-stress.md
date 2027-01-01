# 零规则第七轮：旋转不变接触图与复合承载面选择 / Zero-rule round-7 structural invariance fixes

本轮不新增缺陷规则、不调阈值、不升级阻断。相对第六轮基线 `bbe9ff7`，只修两个通用几何正确性问题：
1. 支撑邻接、承载面分组和最近承载面配对改用精确表面距离与确定性并列消解，避免旋转后 AABB 重叠造成误合并/误选。
2. 水平承载面先按精确接触组成连通簇，再按簇的总水平面积排序，避免分段桌面因单块面积小于横梁而被漏选。

## 1. 修复前后对照

| 指标 | 第六轮 `bbe9ff7` | 第七轮当前 | 说明 |
|---|---:|---:|---|
| 共转 up 姿态保持（round-6 18 例） | 13/18 | **18/18** | 45° 旋转下不再因 AABB 分组漂移 |
| 碎片/分段反事实（round-6 14 例） | 13/14 | **14/14** | 4 块分段桌面合成簇胜过单块更大横梁 |
| 扩展旋转扫描（6 模型 × 9 姿态） | 未测 | **54/54** | 共转 up 角色保持 |
| AABB 假邻接消融 | AABB 会误连 | **PASS** | 菱形零件 AABB 接触但真实表面分离 > 容差 |
| 分段承载面合成簇选择 | FAIL（选横梁） | **PASS** | 簇总面积 8.0 vs 横梁 3.25 |
| 焊接单连通网格角色 | FAIL | False | 仍为本轮未解决的边界 |

## 2. 扩展旋转扫描（共转 up）

共转 up 表示检验体坐标内的固有结构关系；固定世界 up 表示重力方向上的承载评价。两者不能混为一谈。

| 模型 | 共转保持 |
|---|---:|
| synthetic_table | 9/9 |
| chair | 9/9 |
| desk | 9/9 |
| nightstand | 9/9 |
| lamp | 9/9 |
| shelf | 9/9 |

耗时（单次运行，仅参照）：共转 up 中位 41.635 ms，P95 306.203 ms，最大 370.686 ms；固定世界 up 中位 9.633 ms，P95 103.158 ms。未做性能优化。

## 3. 复合承载面选择

| 组件 | 面积代理 | 说明 |
|---|---:|---|
| 单块 tile | [2.0, 2.0, 2.0, 2.0] | 每块都小于横梁单块 |
| 横梁单块 | 3.25 | 单个零件面积最大，但不是主承载面 |
| 4 块 tile 合成簇 | **8.0** | 精确接触连通后按总水平面积胜出 |

- 选中主承载面：`part_1`
- `bearing_group`：`['part_1', 'part_2', 'part_3', 'part_4']`
- 支撑组：`[{'part': 'part_5+part_6+part_7', 'members': ['part_5', 'part_6', 'part_7'], 'bottom_z': 0.0, 'top_z': 1.0}]`
- 结构状态：`{'bearing_surface': 'pass', 'support_structure': 'pass', 'part_connection': 'pass', 'grounding': 'pass'}`

## 4. AABB 假邻接消融

- AABB gap = **0.0 m**（会误判相邻）
- 精确表面距离 = **0.141421 m**（大于容差 0.028355 m）
- 实际支撑组成员：`['part_2']`；浮空菱形是否被误并入：**False**

## 5. 未改变的内容与剩余边界

- 阈值快照：`{'PLATE_ASPECT_MAX': 0.15, 'THIN_ASPECT_MIN': 0.02, 'HORIZONTAL_PLATE_MAX': 0.15, 'THIN_WALL_RATIO_MIN': 0.015, 'COMPOSITE_CONTACT_FRAC': 0.01}` / `{'GROUND_FRAC': 0.02, 'CONTACT_FRAC': 0.01, 'NEAR_GAP_FACTOR': 5.0}`
- 仍保持 `mode=shadow, blocking=false`、零训练、无课程 ID/对象名/课程专属规则。
- **焊接/布尔并集单连通网格**：部件级结构角色仍会丢失（4/4 结构检查变成 `not_applicable`），本轮未做焊接网格内部结构分割。
- **固定世界 up 的倾斜姿态**：固有结构与重力承载仍共用单一坐标系；本轮只是证明共转 up 已旋转不变，不等于解决双帧语义。
- **悬挂结构**：仍不在当前下方接地支撑模型内。
- **禁止词检查**：0 命中。

复现：

```bash
python3 scripts/zero_rule_structure_fix_stress.py --base-root /tmp/zero_round4 --write
python3 -m unittest tests.test_zero_rule_round7 tests.test_zero_rule_round6 tests.test_zero_rule_round5
python3 run_tests.py --fast
```
