# 零规则第十一轮：单一网格内部结构身份研究原型 / Zero-rule round-11 internal structure probe

本轮不接入正式判定：`zero_rule_shadow.py` 与 `engine/zero_rule_l2.py` **未导入**该原型，原四个结构关系与 `overhead_attachment` 均未被修改；结果保持 `mode=shadow, blocking=false`。原型只使用纯几何：对闭合网格（单网格或按并集处理）在尺度自适应体素网格上采样内部占用，按竖直列区间分解为局部区域，建立共享体素面接触图，再分类结构角色并回溯三角面见证。

## 1. 单网格内部角色恢复（结构化反事实）

| 用例 | 角色结果 | 关系结果 | 区域三角见证 | 通过 | 耗时(ms) |
|---|---|---|:--:|:--:|---:|
| table_separate_parts_as_union | bearing_surface=1, connector_brace=1, support_column=2 | bearing_surface + support_column + supports:2, connector_brace + support_column + braces:2 | 是 | ✅ | 53.42 |
| table_welded_single_mesh | bearing_surface=1, connector_brace=1, support_column=2 | bearing_surface + support_column + supports:2, connector_brace + support_column + braces:2 | 是 | ✅ | 2759.3 |
| bracket_welded_base_column_gusset | bearing_surface=1, mounted_column=1, reinforcement=1 | bearing_surface + mounted_column + mounted_on:1, bearing_surface + reinforcement + reinforces:1, mounted_column + reinforcement + reinforces:1 | 是 | ✅ | 2771.41 |
| lamp_welded_base_stem_head | bearing_surface=1, mounted_column=1, mounted_mass=1 | bearing_surface + mounted_column + mounted_on:1, mounted_column + mounted_mass + mounted_on:1 | 是 | ✅ | 1404.48 |
| table_welded_plus_decorative_cube | auxiliary_attachment=1, bearing_surface=1, connector_brace=1, support_column=2 | auxiliary_attachment + bearing_surface + auxiliary_contact:1, bearing_surface + support_column + supports:2, connector_brace + support_column + braces:2 | 是 | ✅ | 3421.99 |
| single_solid_slab_no_supports | bearing_surface=1 | — | 是 | ✅ | 346.45 |

- 结构化反事实通过：**6/6**。
- `table_separate_parts_as_union` 与 `table_welded_single_mesh` 区域角色与关系图完全一致：说明对象边界消失后，同一几何体素化流程仍能恢复桌面、两条支撑柱和横梁。
- 支架单网格恢复出承载底板、立柱与低填充率加强筋；灯单网格恢复出底座、安装立柱与上方灯体；桌面上焊接小方块被归为 `auxiliary_attachment`，没有误判为支撑、横梁或第二个承载面。
- 单一实心板只输出一个 `bearing_surface`，不凭空生成支撑关系。
- 每个结构化区域都带可追溯的输入三角面索引见证（`witnesses`），通过率 **100%**。

## 2. 反事实稳定性与失败边界

| 用例 | 角色结果 | 期望 | 通过 | 说明 |
|---|---|---|:--:|---|
| table_yaw90 | bearing_surface=1, connector_brace=1, support_column=2 | {'bearing_surface': 1, 'connector_brace': 1, 'support_column': 2} | ✅ | 签名保持一致 |
| table_uniform_scale_2.5 | bearing_surface=1, connector_brace=1, support_column=2 | {'bearing_surface': 1, 'connector_brace': 1, 'support_column': 2} | ✅ | 签名保持一致 |
| table_retriangulated | bearing_surface=1, connector_brace=1, support_column=2 | {'bearing_surface': 1, 'connector_brace': 1, 'support_column': 2} | ✅ | 签名保持一致 |
| table_subdivided_1to4 | bearing_surface=1, connector_brace=1, support_column=2 | {'bearing_surface': 1, 'connector_brace': 1, 'support_column': 2} | ✅ | 签名保持一致 |
| table_delete_brace | bearing_surface=1, support_column=2 | {'bearing_surface': 1, 'support_column': 2} | ✅ | 签名保持一致 |
| table_yaw30_axis_aligned_limit | auxiliary=2, bearing_surface=1, body=5, support_column=2 | signature_may_change | ✅ | 30-degree yaw breaks axis-aligned voxel columns; boundary recorded, not treated as success |

- 反事实用例通过：**6/6**。
- 90° yaw、等比缩放、重新三角化和 1→4 细分都保持区域角色与关系签名；删除横梁后 `connector_brace` 与 `braces` 关系消失，只剩两个支撑柱关系。
- **真实失败边界**：30° yaw 下轴对齐体素列切割破坏横梁分区，角色签名变化。因此当前原型依赖正交体坐标框架；任意姿态需要先提供或估计体坐标轴，这一限制被显式记录而不是掩盖。

## 3. 已知课程与未见模型（分开统计，均按几何并集处理）

| 组别 | 模型 | 采样成功 | 区域数 | 角色计数 | 关系数 | 见证覆盖 | 耗时(ms) |
|---|---|---|:--:|---|---:|---:|---:|
| 已知 | chair | 是 | 8 | auxiliary=1, auxiliary_attachment=1, auxiliary_plate=1, bearing_surface=1, support_column=4 | 11 | 8/8 | 91.38 |
| 已知 | desk | 是 | 7 | bearing_surface=1, body=4, connector_brace=2 | 7 | 7/7 | 64.59 |
| 已知 | nightstand | 是 | 6 | auxiliary=1, bearing_surface=1, body=2, connector_brace=2 | 4 | 6/6 | 319.09 |
| 已知 | cup | 是 | 13 | auxiliary=1, bearing_surface=1, mounted_column=10, mounted_mass=1 | 11 | 13/13 | 305.15 |
| 已知 | lamp | 是 | 25 | auxiliary=23, bearing_surface=1, mounted_column=1 | 1 | 25/25 | 474.85 |
| 已知 | shelf | 是 | 3 | bearing_surface=1, connector_brace=1, support_column=1 | 2 | 3/3 | 15.37 |
| 已知 | bow | 是 | 3 | auxiliary=1, body=2 | 2 | 3/3 | 162.52 |
| 已知 | goblet | 是 | 27 | auxiliary=7, body=20 | 0 | 27/27 | 1182.72 |
| 未见盲测 | cable-tray | 否 | 0 | — | 0 | 0/0 | 1.67 |
| 未见盲测 | dual-axis-lamp | 是 | 3 | bearing_surface=1, mounted_column=1, mounted_mass=1 | 2 | 3/3 | 50.72 |
| 未见盲测 | folding-stand | 是 | 1 | bearing_surface=1 | 0 | 1/1 | 14.77 |

- 已知 8 门课程：主承载面恢复 **6/8**，非空结构关系 **7/8**，区域见证覆盖 **92/92**。
- 未见 3 门课程：主承载面恢复 **2/3**，非空结构关系 **1/3**，无内部采样 **1/3**。
- 已知课程中椅、桌子、床头柜、灯、置物架等出现可解释的局部区域；但杯子、高脚杯等曲面/薄壁物体仍会产生碎片化辅助区域，说明体素列分解对曲面和薄壳尚不可靠。
- 未见模型中 `dual-axis-lamp` 恢复出底座/安装柱/上方质量三种角色；`folding-stand` 只恢复出主承载板；`cable-tray` 的薄壳厚度小于粗体素中心采样间距，未采到内部，显式返回 `no_watertight_interior_sampled`。
- 这些统计只证明“研究原型在部分规则几何/焊接装配上可恢复内部结构身份”，不是对任意课程的正式识别率承诺。

## 4. 重要实验纪律检查

- 正式检测器导入原型：shadow=False，l2=False。
- 零训练：True；禁止词命中：[]；固定 shadow 非阻断：`blocking=False`。
- 不使用对象名、材质、课程 ID 或课程专属分支；角色由网格占用、区间形状、填充率、共享面接触图决定。
- 每个区域输出体素网格见证与三角面索引见证；负向盲测装饰块被标为 `auxiliary_attachment`。

## 5. 未解决风险与下一步

- 轴对齐体素分解依赖正交体坐标框架；30° yaw 已暴露失败，任意旋转需要先做体轴估计或提供显式框架。
- 粗体素中心采样会漏掉薄壳（`cable-tray`），也会在曲面/高脚杯上产生碎片；需要自适应分辨率或表面/骨架混合方法。
- 当前角色分类是几何启发式（板/柱/低填充/上下相对位置），不是语义设计意图；`mounted_mass` 与装饰件仍需更多负向样本验证。
- 尚未接入 `zero_rule_l2.py`，也不应在本轮接入；需要先在更多未见单网格上验证稳定性与误归类率，再讨论集成。

复现：

```bash
python3 scripts/zero_rule_internal_structure_probe.py \
  --base-root /tmp/zero_round4 --blind-root /tmp/zero_round8 --write
python3 -m unittest tests.test_zero_rule_round11
python3 run_tests.py --fast
```

报告由 `python3 scripts/zero_rule_internal_structure_probe.py --write` 生成。
