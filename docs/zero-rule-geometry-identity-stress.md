# Zero-rule round-6 geometric structure identity / 零规则第六轮几何结构身份反事实实验

目标：第六轮不新增缺陷规则、不改阈值、不升级阻断，用反事实实验检查“几何连通性 ≠ 结构身份”后的边界：焊接/布尔并集、拓扑变更、整体旋转/悬挂/倾斜支撑、碎片与装饰件。所有结果仍为 `mode=shadow, blocking=false`、零训练、无课程 ID/对象名/课程专属阈值。

## 1. 焊接装配 / 布尔并集 / 一体化建模

对象合并（不焊接）控制组保留角色；但真正焊接后单个连通分量使结构检查失效：`welded_union_all` 分析分量 **1**，4 项结构检查中 **4** 项变成 `not_applicable`。部分焊接：4 项 `not_applicable`。

| 用例 | 预期保持角色 | 实际保持 | 结果 | parts | 分析分量 | 结构状态 | 变化键 |
|---|:--:|:--:|:--:|---:|---:|---|---|
| independent_assembly | True | True | PASS | 4 | 4 | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | - |
| object_merged_not_welded | True | True | PASS | 1 | 4 | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | - |
| welded_union_all | True | False | FAIL | 1 | 1 | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable | bearing,bearing_group,relations,states,supports |
| welded_bearing_with_left_support | True | False | FAIL | 2 | 2 | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable | bearing,bearing_group,relations,states,supports |

结论：第五轮的“对象组织不变性”只跨过 Blender 对象边界；连通分量仍被当作单一结构部件。焊接/布尔并集后 tabletop、支撑和横梁共享顶点，整张桌子变成一个部件，`horizontal_plate` 判据无法再选出桌面，结构角色整体丢失。这是第六轮最明确的限制，不建议用阈值或课程规则绕过。

## 2. 拓扑变化但外形不变

通过：**13/13**。重三角化、1→4 细分、部件级体素重网格没有改变结构角色与壁厚状态。

| 模型 | 操作 | 结果 | 三角面变化 | 分析分量 | 耗时 ms | 壁厚状态（同基线） | 变化键 |
|---|---|:--:|---|---:|---:|---|---|
| synthetic_table | retriangulate_triangle_centroid_fan | PASS | 48→144 | 4→4 | 16.258 | pass | - |
| synthetic_table | subdivide_each_triangle_1_to_4 | PASS | 48→192 | 4→4 | 14.248 | pass | - |
| synthetic_table | voxel_remesh_parts_res_0.1 | PASS | 48→2420 | 4→4 | 67.528 | pass | - |
| chair | retriangulate_triangle_centroid_fan | PASS | 144→432 | 6→6 | 23.65 | pass | - |
| chair | subdivide_each_triangle_1_to_4 | PASS | 144→576 | 6→6 | 22.021 | pass | - |
| desk | retriangulate_triangle_centroid_fan | PASS | 304→912 | 8→8 | 131.155 | pass | - |
| desk | subdivide_each_triangle_1_to_4 | PASS | 304→1216 | 8→8 | 62.385 | pass | - |
| nightstand | retriangulate_triangle_centroid_fan | PASS | 200→600 | 4→4 | 276.432 | pass | - |
| nightstand | subdivide_each_triangle_1_to_4 | PASS | 200→800 | 4→4 | 105.323 | pass | - |
| lamp | retriangulate_triangle_centroid_fan | PASS | 4724→14172 | 4→4 | 710.573 | fail | - |
| lamp | subdivide_each_triangle_1_to_4 | PASS | 4724→18896 | 4→4 | 681.346 | fail | - |
| shelf | retriangulate_triangle_centroid_fan | PASS | 120→360 | 6→6 | 41.747 | fail | - |
| shelf | subdivide_each_triangle_1_to_4 | PASS | 120→480 | 6→6 | 42.006 | fail | - |

结论：只要连通分量与对象边界仍在，三角化/细分等拓扑表示变化不改变角色结论；体素重网格如果各自保持部件边界也稳定。表中耗时仅为单次参照（lamp 三角面增至 3–4 倍时约 0.6s），本轮不做性能优化或门禁。与第 1 组对照，真正的瓶颈是连通分量与结构部件的错位，而不是三角面拓扑本身。

## 3. 空间姿态：整体旋转、重力方向、倾斜支撑与悬挂

姿态反转共性：**随物体共同旋转 up** 的体坐标语义通过 **18/18**；固定世界 up 倾斜时固有结构保持 **0/12**，其中 11 个变成全结构 `not_applicable`，1 个仍选出承载面但角色/承载面对象已错。固定世界 up 的水平 yaw 控制通过 **6/6**。

| 模型 | 旋转 | 共转 up 保持角色 | 固定 up 保持角色 | 固定 up 承载面 | 固定 up 结构状态 |
|---|---|:--:|:--:|---|---|
| synthetic_table | rx45 | True | False | 3 | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass |
| synthetic_table | ry45 | True | False | None | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable |
| synthetic_table | rz90 | True | True | 0 | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass |
| chair | rx45 | True | False | None | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable |
| chair | ry45 | True | False | None | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable |
| chair | rz90 | True | True | 0 | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass |
| desk | rx45 | True | False | None | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable |
| desk | ry45 | True | False | None | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable |
| desk | rz90 | True | True | 7 | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass |
| nightstand | rx45 | True | False | None | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable |
| nightstand | ry45 | True | False | None | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable |
| nightstand | rz90 | True | True | 3 | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass |
| lamp | rx45 | True | False | None | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable |
| lamp | ry45 | True | False | None | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable |
| lamp | rz90 | True | True | 3 | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass |
| shelf | rx45 | True | False | None | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable |
| shelf | ry45 | True | False | None | bearing_surface=not_applicable, support_structure=not_applicable, part_connection=not_applicable, grounding=not_applicable |
| shelf | rz90 | True | True | 4 | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass |

重力与固有结构必须分开看：共转 up 检验体坐标固有语义；固定世界 up 检验重力相对支撑。当前分析器只有一个坐标系，不能同时分别报告两者。固定世界 up 下倾斜桌子的“承载能力下降”本身可能是诚实的重力评价，但 synthetic_table 的 rx45 把桌面错认成横梁（bearing=3），其余多数变成全结构不适用，说明当前缺少与重力无关的固有结构关系层。

- 悬挂结构：结构状态 `{'bearing_surface': 'pass', 'support_structure': 'not_applicable', 'part_connection': 'not_applicable', 'grounding': 'not_applicable'}`；识别为受支撑=False；边界：支撑模型只寻找承载面下方接地支撑，不含上方悬挂受拉构件；无独立下方支撑时显式标记 not_applicable 而不是 fail。
- 倾斜支撑：状态 `{'base_geometry_health': 'pass', 'local_thickness': 'pass', 'local_wall_thickness': 'pass', 'bearing_surface': 'pass', 'support_structure': 'pass', 'grounding': 'pass', 'part_connection': 'pass'}`；接触关系 `['touching', 'touching', 'touching', 'touching']`；通过=True。倾斜但真正接触板/地面的腿仍可由精确三角面接触识别。

## 4. 真实结构与网格碎片 / 装饰 / 分段部件

通过：**14/14**；结构角色保持率（不含间隙扫描）**1.0**。重复面不改变结构角色但让壁厚拓扑可信度降为 `uncertain`；分段承载面暴露了一个真实角色选择盲点。

| 用例 | 角色保持 | 结果 | 结构状态 | 备注 |
|---|:--:|:--:|---|---|
| duplicate_faces_all_parts | True | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | 重复面保持结构角色，但壁厚拓扑显式降为 uncertain，可信度下降 |
| decorative_cube_on_tabletop | True | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | 近处装饰未接地，不进入支撑组 |
| decorative_far_object | True | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | 远处装饰进入 auxiliary_parts 隔离，不计入地面/支撑 |
| segmented_bearing_4_tiles_with_beam | True | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | 4 块分段桌面单块小于横梁，但合成承载面总面积更大；主承载面选为 4 块合成组（tile source index 独立重编号，结构角色语义保持） |
| segmented_bearing_4_tiles_without_beam | True | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | 无更大竞争水平单板时，合成承载面分组可形成 |
| segmented_left_leg_4_touching_segments | True | PASS | bearing_surface=pass, support_structure=pass, part_connection=pass, grounding=pass | 堆叠接触分段保持同一支撑组；成员数量变化但角色保持 |

### 微小间隙容差带

contact_tolerance = **0.028355**（随 scene_span 缩放）。间隙扫描通过：**True**；小于容差判为 touching/pass，大于容差判为 near_gap/fail，这是几何容差带而不是针对课程调阈值。

| gap m | gap / contact_tol | 关系 | gap_ratio | part_connection | 通过 |
|---:|---:|---|---:|---|---|
| 0.0 | 0.0 | touching | 0.0 | pass | PASS |
| 0.001 | 0.035 | touching | 0.0353 | pass | PASS |
| 0.01 | 0.353 | touching | 0.3527 | pass | PASS |
| 0.02 | 0.705 | touching | 0.7053 | pass | PASS |
| 0.028 | 0.987 | touching | 0.9875 | pass | PASS |
| 0.029 | 1.023 | near_gap | 1.0228 | fail | PASS |
| 0.03 | 1.058 | near_gap | 1.058 | fail | PASS |
| 0.05 | 1.763 | near_gap | 1.7634 | fail | PASS |

## 发现与边界

1. **已具备**：对象组织不变性（第五轮）、拓扑表示不变性（第六轮 13/13）、共转 up 下结构角色保持（18/18），精确接触对倾斜支撑仍成立；碎片与分段反事实 14/14（含 4 块合成承载面胜过单块更大横梁）。
2. **明确限制**：焊接/布尔并集使单连通网格失去部件级结构角色；固定世界 up 无法区分固有结构与重力承载（倾斜保持率 0/12），悬挂结构也不在当前下方支撑模型内。
3. **可信度边界**：重复面使壁厚拓扑显式降为 `uncertain`；微小间隙按随尺度容差带处理，未通过课程规则消除。
4. **未做**：未实现焊接网格的结构分割、未引入体坐标/世界重力双帧、未做大规模性能重构、未调阈值、未升级阻断、未推断设计意图。

复现：

```bash
python3 scripts/zero_rule_geometry_identity_stress.py --base-root /tmp/zero_round4 --write
python3 -m unittest tests.test_zero_rule_round6 tests.test_zero_rule_round5
python3 run_tests.py --fast
```
