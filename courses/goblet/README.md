# 高脚花器 FILL 正式版（courses/goblet）

**开放环挤出 + 一个 `FILL` 封底，再用 `SOLIDIFY` 生成薄壳。** 35 步、5 章、1 个物体（`高脚花器`）、207 个暂停点；相对 [cavity 基线](../goblet_cavity/README.md) 的 44 步减少 20.5%，暂停点减少 9.2%。

| 章 | 内容 | 关键命令 | 步骤数 |
| --- | --- | --- | --- |
| 1 起形与杯脚 | 32 边开放圆环落地，逐圈挤出并收出杯脚斜边与肩部 | `CIRC` `S` `APPLY` `G Z 0.02` `TAB` `E Z` `S XY` | 9 |
| 2 收出细梗 | 挤出梗底、收腰、放粗梗顶 | `E Z` `S XY` | 8 |
| 3 放腹与杯口 | 挤出下腹、鼓出最大杯腹、收颈再外翻杯口 | `E Z` `S XY` | 12 |
| 4 F 填面封住杯底 | `LOOP` 选 32 边底部边界环，`FILL` 补 1 个 n-gon 封底 | `LOOP` `FILL` `EXIT` | 3 |
| 5 细分与实体化 | `SUBSURF 1` 后 `SOLIDIFY 0.02 -1` 生成均匀薄壳，平滑着色 | `SUB 1` `SOLID 0.02 -1` `SMOOTH` | 3 |

与实验分支的 35 步草稿相比，正式版只改了第 1 章落地位移：`G Z 0.06 → G Z 0.02`，让求值后的外底落在 z≈0.001 m（实验分支草稿实测悬空 0.041 m，该分支保留为原始对照）。步骤数与暂停点数不变。

## 为什么用 FILL 而不是继续挖腔

FILL 把开放环的底环补成一个 n-gon，再交给细分与实体化生成内外两层。与 44 步 cavity 基线在同条件（同一 Blender 5.2.5、同口径 `vessel_probe.py` / `expect.rays` / preview）下对照：

| 指标 | FILL 正式版（35 步） | cavity 基线（44 步） |
| --- | --- | --- |
| 步骤 / 章节 / 暂停点 | 35 / 5 / 207 | 44 / 5 / 228 |
| preview 帧数 | 37 | 46 |
| 控制环 | 13 | 15（真实拓扑闭环） |
| 求值顶点 / 面 / 三角面 | 3202 / 3200 / 6400 | 1858 / 1856 / 3712 |
| 闭合 / 亏格 / 自相交 | closed / 0 / 0 | closed / 0 / 0 |
| 杯口中轴射线 → 内底 | z≈0.021 m（深 1.839 m） | z≈1.041 m（深 0.843 m） |
| 杯底中轴射线 → 外底 | z≈0.001 m | z≈0.001 m |
| 径向壁厚 z=1.45–1.85 | 19.9–20.3 mm | 25.4–30.3 mm（水平射线实测） |
| 真实最小壁厚（精确 tri-tri） | **11.64 mm**（edge_edge；面中心 13.82 mm / 法向最小 13.87 mm） | **12.42 mm**（vertex_face；面中心 19.66 mm / 法向最小 20.06 mm） |
| 杯腔容积 | 891.12 L（96×96 交叉校验差 0.003%） | 572.90 L（96×96 交叉校验差 0.01%） |
| 杯脚 15 mm 接触半径 | 0.46 m | 0.44 m |
| 杯脚 15 mm 高差（下垂量） | **11.71 mm** | 13.76 mm |
| 细梗最细半径 / 最大半径比 | 0.091 m / 0.155 | 0.089 m / 0.163 |
| 总高 / 最大半径 | 1.860 m / 0.589 m | 1.884 m / 0.546 m |

结论：FILL 正式版用更少步骤得到薄壁更均匀的薄壳（径向壁厚 19.9–20.3 mm，波动 0.4 mm）、更平的杯脚和完整到底的内腔；代价是细分后再实体化使求值面数约为 cavity 的 1.7 倍，本机 `geometry-check` 约 5.3 s 对 2.4 s（同机样本，不外推）。**FILL 探针已升级为 schema 2，与 cavity 共用 `engine.vessel_geometry` 同一套分类、壁厚与体积尺子**：三口径分别是面中心 13.82 mm / 法向射线最小 13.87 mm / 精确 tri-tri 真实最小 11.64 mm（cavity 为 19.66 / 20.06 / 12.42 mm），两者真实最小壁厚同口径可比且都高于 8 mm 契约下限；FILL 的最薄点位于杯脚内底与外侧斜面的边-边之间，而不是杯腹。cavity 基线完整保留在 [courses/goblet_cavity](../goblet_cavity/README.md)，作为厚壁挖腔方案和变体实验的回归基准。

## 章节级 expect 与几何意图验收

`courses/goblet/goblet.json` 每章都写入 `expect`：

- 第 1–3 章：控制网格的包围盒 `size` / `center` / X、Y 对称（如第 3 章 `size [1.1786, 1.1786, 1.84]`、`center [0, 0, 0.94]`）。
- 第 4 章：`modifiers []`；三条射线——杯口向下直达封底 `[2.18]`、杯底向上封闭 `[0.32]`、控制网格单层杯壁 `[0.5835]`。
- 第 5 章：`modifiers ['SUBSURF', 'SOLIDIFY']`；四条射线——杯口向下命中内外底 `[2.179, 2.199]`、杯底向上命中双层壁 `[0.301, 0.321]`、±X 杯腹壁厚 `[0.5691, 0.5889]`。

成品证据由 `vessel_probe.py`（Blender 内打开 `model.blend` 实测求值网格，共享 `engine.vessel_geometry`）与 `vessel_evidence.py` 校验：闭合、亏格 0、自相交 0、开口与封底射线、三口径壁厚（真实最小 8–20 mm / 面中心 10–20 mm / 法向最小 10–20 mm / 中位 15–25 mm）、杯腔体积 700–1050 L、杯脚落地与高差 ≤15 mm、控制环 13 环与 8 个语义环匹配，并通过语义锚点间的 PCHIP 轮廓走廊（±15%）约束中间控制环。

## 专家判断卡（跨课程复用 loop_probe）

`courses/goblet/judgment.json` 只做声明，不新增任何检测代码，直接复用 T 恤 D 的 `scripts/loop_probe.py`：

- 探头 `vessel-openings`（第 4 章 FILL 之后）：`loops` 要求只有 1 条 32 边杯口环，跨度 `1.0427 × 1.0427 × 0.0` 米、环心 `(0, 0, 1.86)` ±0.02；`waist` 要求杯梗最细截面宽 ÷ 杯脚宽 = `0.1548 ± 0.02`。
- 判断卡 `vessel-mouth-profile`（第 3 章 放腹与杯口）：最宽杯腹（`S XY 1.132`，z≈1.28 m）之后的收颈 `S XY 0.898` 与杯口外翻 `S XY 1.036` 只改轮廓、不改包围盒，`size`/`center`/`symmetry`/`rays` 契约会全部放行。
- 两个真实盲区（`goblet-neck-not-pinched`：`0.898 → 0.98`，杯口环跨度 1.1379 m；`goblet-mouth-not-flared`：`1.036 → 1.0`，杯口环跨度 1.0065 m）都由通用探头拦住，实测见 `courses/goblet/evidence/judgment_gate.json`（对照通过、探头 1/1、变异 2/2 `caught`）。

```sh
python3 scripts/judgment_gate.py --course goblet --blender /path/to/blender \
  --json courses/goblet/evidence/judgment_gate.json
```

成品求值网格的壁厚、容积与最小壁厚仍由 `vessel_probe.py` + `vessel_evidence.py` 负责；判断卡量与的是第 4 章控制网格开口环与梗部比例，两者互补。

## 可复现验收

在仓库根目录：

```sh
blender -b --factory-startup --python-exit-code 1 --python engine/export.py -- courses/goblet/goblet.json
python engine/check.py courses/goblet/goblet.json                    # 35 steps; 207 pause points; geometry OK
blender -b courses/goblet/output/goblet/model.blend --python-exit-code 1 \
    --python courses/goblet/vessel_probe.py -- /tmp/goblet-fill-probe.json
python courses/goblet/vessel_evidence.py /tmp/goblet-fill-probe.json
python tests/test_goblet_intent.py                                         # FILL 正例/负例 + cavity 基线正例/负例
python3 scripts/judgment_gate.py --course goblet --blender /path/to/blender --json courses/goblet/evidence/judgment_gate.json
python studio.py preview goblet                                      # FILL 正式版 37 帧
python studio.py preview goblet_cavity                               # cavity 基线 46 帧
python courses/goblet/compare_candidates.py                          # 生成 build/topology-report/goblet-compare.png
```

已知取舍：FILL 版求值面数更多，`geometry-check` 较慢；本课不再追加第三、第四种建模方法。cavity 基线原有的高脚杯 / 高脚果盘比例迁移实验保留在 [courses/goblet_cavity/variants/](../goblet_cavity/variants/)。
