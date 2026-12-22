# Zero-rule stress experiments / 零规则通用语义压力实验

目标：验证确定性几何语义在几何变换、网格表示变化、反事实连续变化下的稳定性；不训练模型、不读取课程名/对象名/课程契约。

## 1. 几何不变性：18/18 通过

| 课程 | 变换 | 结果 | 失败语义 | 风险分数最大差 |
|---|---|---|---|---|
| chair | yaw_37deg | PASS | - | 0.0 |
| chair | translate_xyz | PASS | - | 0.0 |
| chair | uniform_scale_1.7 | PASS | - | 0.0 |
| chair | uniform_scale_0.37 | PASS | - | 0.0 |
| chair | rename_parts | PASS | - | 0.0 |
| chair | rigid_3d_with_transformed_up | PASS | - | 0.0 |
| desk | yaw_37deg | PASS | - | 0.0 |
| desk | translate_xyz | PASS | - | 0.0 |
| desk | uniform_scale_1.7 | PASS | - | 0.0 |
| desk | uniform_scale_0.37 | PASS | - | 0.0 |
| desk | rename_parts | PASS | - | 0.0 |
| desk | rigid_3d_with_transformed_up | PASS | - | 0.0 |
| nightstand | yaw_37deg | PASS | - | 0.0 |
| nightstand | translate_xyz | PASS | - | 0.0 |
| nightstand | uniform_scale_1.7 | PASS | - | 0.0 |
| nightstand | uniform_scale_0.37 | PASS | - | 0.0 |
| nightstand | rename_parts | PASS | - | 0.0 |
| nightstand | rigid_3d_with_transformed_up | PASS | - | 0.0 |

## 2. 表示不变性：11/11 通过

| 课程 | 表示变化 | 结果 | 失败语义 | 说明 |
|---|---|---|---|---|
| chair | retriangulate_centroid | PASS | - | triangles 144 -> 432 |
| chair | subdivide_midpoints | PASS | - | triangles 144 -> 576 |
| chair | split_bearing_part | PASS | - | split bearing part_1 into touching halves; composite bearing grouping keeps verdicts stable |
| chair | merge_two_supports | PASS | - | merged ['part_2', 'part_3'] |
| desk | retriangulate_centroid | PASS | - | triangles 304 -> 912 |
| desk | subdivide_midpoints | PASS | - | triangles 304 -> 1216 |
| desk | split_bearing_part | PASS | - | split bearing part_8 into touching halves; composite bearing grouping keeps verdicts stable |
| desk | merge_two_supports | PASS | - | merged ['part_1', 'part_5'] |
| nightstand | retriangulate_centroid | PASS | - | triangles 200 -> 600 |
| nightstand | subdivide_midpoints | PASS | - | triangles 200 -> 800 |
| nightstand | split_bearing_part | PASS | - | split bearing part_4 into touching halves; composite bearing grouping keeps verdicts stable |

## 3. 反事实连续实验

| 课程 | 实验 | 布尔单调 | 风险连续单调 | 阈值穿越次数 | 边界风险跳变 | 最大单步风险跳变 | 首次失败值 | 判定 |
|---|---|---|---|---|---|---|---|---|
| chair | thickness | True | True | 1 | 0.00167 | 0.12565 | 0.195897 | PASS |
| chair | contact_distance | True | True | 1 | 0.0013 | 0.093 | 0.029144 | PASS |
| chair | tilt_angle | True | True | 1 | 0.0036 | 0.1598 | 30.50847 | PASS |
| desk | thickness | True | True | 1 | 0.00128 | 0.03142 | 0.798974 | PASS |
| desk | contact_distance | True | True | 1 | 0.0013 | 0.0931 | 0.018177 | PASS |
| desk | tilt_angle | True | True | 1 | 0.0034 | 0.1882 | 79.32203 | PASS |
| nightstand | thickness | True | True | 1 | 0.00053 | 0.10471 | 0.221026 | PASS |
| nightstand | contact_distance | True | True | 1 | 0.0013 | 0.093 | 0.008048 | PASS |
| nightstand | tilt_angle | True | True | 1 | 0.0125 | 0.4165 | 57.9661 | PASS |

## 4. 边界与未解决风险

- rigid 3D rotation requires the caller to supply the rotated up/gravity vector; without it +Z is assumed
- only touching horizontal bearing fragments are coalesced; splitting non-plate structural parts (e.g. legs) or merging non-touching roles can still change granularity
- PCA oriented extents approximate hollow/non-convex local thickness; counterfactual sweeps are on synthetic parametric edits of real exported meshes

## 5. 运行成本与约束

- 基线三门课程单模型分析：平均 8.7721 ms，最大 13.2336 ms（比纯 AABB 版本增加，来自精确三角面距离与 PCA 主轴）。
- 接触方法：exact triangle-to-triangle surface distance (engine.geometry_math.closest_triangle_pair) when parts are supplied
- 连续分数：local_thickness.risk_score = max(0, 1 - aspect/threshold); part_connection gaps risk_score = gap/(gap+tolerance)
- 关键事实：所有输出仍为 shadow 非阻断；检测器源码禁用词命中 = 0；未引入任何训练/权重/推理服务。
