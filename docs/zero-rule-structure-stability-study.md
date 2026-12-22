# 零规则第十三轮：结构身份稳定性研究（跨分辨率 / 区域→组件 / 曲面承载证据）

本轮继续保持**独立研究原型**：`engine/zero_rule_structure_stability.py` 已拆为稳定性评分 / 几何共享 / 区域→组件 / 曲面证据四个模块，夹具与模型导出路径自动探测由 `scripts/zero_rule_geometry_fixtures.py`、`scripts/zero_rule_study_models.py` 共享；`zero_rule_shadow.py`、`engine/zero_rule_l2.py` 零改动、未导入新模块。零训练、无课程专属规则、无对象名称/材质捷径，全部输出 `mode=shadow, blocking=false`。

核心结论先行：**跨分辨率结构身份尚未稳定**。在 10 个模型（5 结构化夹具、2 已知课程、3 未见模型）上，只有 1 个模型达到“角色签名 + 组件数稳定 + S≥0.80”的诊断性稳定标准，且它是只有一个区域的薄壳 `cable-tray`；没有任何结构化夹具或已知课程达到该标准。区域→组件层能局部修复倾斜支柱重复计数（6→2）与分段横梁（2→1），但尚不能消除跨分辨率波动。

## 一、P0 跨分辨率结构签名一致性

比较方法不使用区域 ID，也不比较三角面编号：用身体坐标系下归一化的区域质心进行同类角色一对一匹配（距离阈值 0.24），以三角面见证质心点云计算见证漂移；跨分辨率一致率 $S=\frac{2\times\text{同角色空间匹配区域数}}{\text{两次运行区域总数}}$。对角线按扫描结果统计，不调阈值、不为课程加规则。

### 1. 结构化夹具（不替代真实课程泛化）

| 模型 | 区域数 12/14/16/18/20 | 角色签名种数 | S 汇总/最小 | 角色变更 | 见证漂移/覆盖率 | unresolved 范围 | 组件数 12/14/16/18/20 | 完全稳定 |
|---|---|---:|---:|---:|---|---|---|---|:--:|
| welded_table | 3/3/4/3/4 | 2 | 0.912 / 0.857 | 0 | 0.1543 / 0.4115 | 0–0 | 3/3/4/3/4 | 否 |
| tilted_columns | 3/3/5/5/9 | 5 | 0.320 / 0.000 | 20 | 0.09781 / 0.5867 | 0–1 | 3/3/5/3/5 | 否 |
| curved_reinforcement_rib | 2/3/3/3/3 | 2 | 0.929 / 0.800 | 0 | 0.07992 / 0.6854 | 0–0 | 2/3/3/3/3 | 否 |
| segmented_beam | 3/5/5/5/5 | 3 | 0.848 / 0.750 | 3 | 0.09565 / 0.5498 | 0–0 | 3/5/4/4/4 | 否 |
| adjacent_decoration_pair | 3/4/4/4/6 | 5 | 0.214 / 0.000 | 25 | 0.16901 / 0.3958 | 0–1 | 3/3/2/4/6 | 否 |

### 2. 已知课程 vs 未见模型（分开统计）

| 组别 | 模型 | 区域数 12/14/16/18/20 | 角色签名种数 | S 汇总/最小 | 角色变更 | 见证漂移/覆盖率 | unresolved 范围 | 组件数 12/14/16/18/20 | 完全稳定 |
|---|---|---|---:|---:|---:|---|---|---|---|:--:|
| 已知 | cup | 5/5/5/5/7 | 2 | 0.852 / 0.667 | 4 | 0.03197 / 0.8791 | 0–1 | 3/3/3/3/5 | 否 |
| 已知 | goblet | 4/11/14/13/13 | 5 | 0.282 / 0.074 | 43 | 0.09565 / 0.5335 | 1–7 | 2/2/3/2/7 | 否 |
| 未见 | cable-tray | 1/1/1/1/1 | 1 | 1.000 / 1.000 | 0 | 0.0 / 1.0 | 0–0 | 1/1/1/1/1 | 是 |
| 未见 | dual-axis-lamp | 3/3/3/4/4 | 3 | 0.529 / 0.000 | 12 | 0.0426 / 0.8542 | 0–2 | 2/2/2/3/2 | 否 |
| 未见 | folding-stand | 2/2/2/2/2 | 3 | 0.600 / 0.000 | 8 | 0.04439 / 0.8194 | 0–1 | 2/1/2/2/2 | 否 |

| 组别 | 模型数 | S 汇总均值 | 角色签名稳定模型 | 组件数稳定模型 | 完全稳定模型 | 角色变更合计 | unresolved 波动模型 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 结构化夹具 | 5 | 0.644 | 0/5 | 0/5 | 0/5 | 48 | 2/5 |
| 已知课程 | 2 | 0.567 | 0/2 | 0/2 | 0/2 | 47 | 2/2 |
| 未见模型 | 3 | 0.710 | 1/3 | 1/3 | 1/3 | 20 | 2/3 |

关键观察：

- **夹具也不稳定**：倾斜支柱在 12–20 上角色签名 5 种、区域数 3/3/5/5/9；装饰对夹具签名 5 种；薄壁支架加强筋在 res12 直接消失。结构化夹具通过率不能替代稳定性。
- **组件层只能局部修复**：倾斜支柱在 res14/18/20 的 `support_column` 区域数为 2/4/6，聚合后都变成 2 个支柱组件；但整体组件数仍为 3/3/5/3/5，且 res12/res16 落入 `column`/`body` 角色，说明跨分辨率角色本身仍会漂移。
- **已知课程曲面最弱**：`cup` 仅在 res20 发生角色分裂（S 0.852）；`goblet` 五个分辨率给出五种角色签名、区域数 4/11/14/13/13、S 仅 0.282；`unresolved` 随分辨率在 1–7 波动。
- **未见模型不能只看平均**：`cable-tray` S=1.0 但全扫描只有一个区域、一个角色，属于“单区域签名天然稳定”的平凡案例；`dual-axis-lamp` 0.529、`folding-stand` 0.600，在 res18 出现 2 个 unresolved 或在 res14 失去 primary，说明真实泛化稳定性仍不足。

## 二、P0 区域到组件聚合（保留原始区域见证）

组件层独立于分类层：`regions` 原样保留，`components` 记录成员区域 ID、合并规则、每个区域的三角面见证以及组件关系。合并规则仅依赖通用几何：列段/梁段共线连续、壳类邻接、以及“unresolved 曲面边缘可附着到壳组件”；装饰类角色不参与合并。

| 用例 | 区域→组件 | 组件类型 | 关键结果 | 见证保留 | 通过 |
|---|---:|---|---|:--:|:--:|
| tilted_columns_res20 | 9→5 | bearing_surface=1, body=2, support_column=2 | 6 个 support_column 区域聚成 2 根倾斜支柱；组件级 supports 关系 2 条 | 是 | ✅ |
| curved_reinforcement_rib_res16 | 3→3 | bearing_surface=1, mounted_column=1, reinforcement=1 | 加强筋本身为单区域，组件层保持 1 个 reinforcement，未误并底座/立柱 | 是 | ✅ |
| segmented_beam_res16 | 5→4 | bearing_surface=1, connector_brace=1, support_column=2 | 2 段 connector_brace 跨采样间隙聚成 1 根横梁；braces 关系保留 2 条 | 是 | ✅ |
| cup_curved_shell_res16 | 5→3 | auxiliary_attachment=1, bearing_surface=1, shell_assembly=1 | mounted_column + 2 mounted_mass 聚成 1 个壳组件；底座与装饰保持独立 | 是 | ✅ |
| goblet_curved_shell_res16 | 14→3 | column=1, curved_shell_assembly=1, unresolved=1 | 12 区域聚成 1 个部分未决曲面壳组件；杯颈 column、底座 unresolved 各自独立 | 是 | ✅ |
| negative_adjacent_decorations_res20 | 6→6 | auxiliary_attachment=2, bearing_surface=1, connector_brace=1, support_column=2 | 2 个相邻 auxiliary_attachment 保持为 2 个组件，未合并 | 是 | ✅ |

- 组件聚合用例：**6/6** 通过；所有用例原始区域 ID 与见证保留。
- 边界：连续弯曲加强筋在当前分辨率下未被切碎，因此该用例只验证“组件层不误合并”，并未真正演示多区域弯曲加强筋的聚合；多区域聚合收益目前由倾斜支柱、分段横梁、杯/高脚杯壳组件承担。
- 边界：组件层只重组已有区域，不能凭空恢复被错误分类的 `unresolved` 角色；高脚杯壳组件仍标记 `partially_unresolved`。

## 三、P1 曲面承载面：先出几何证据，不抢判角色

曲面候选证据使用局部切平面、上向面法向连续性、上向面法向张角、上向面空间连通块与投影覆盖度。原型始终输出 `assigned_role=null`、`role_decision=withheld_pending_role_contract`，本轮不把任何曲面改判为 `bearing_surface`。

| 用例 | 证据状态 | assigned_role | 上向面积比 | 平滑法向对比例 | 弯曲法向对比例 | 上向张角° | 最大连通块比例 | 投影覆盖 | 原因 |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| smooth_arc_sheet | sufficient_for_role_review | None | 0.3718 | 1.0 | 1.0 | 90.0 | 1.0 | 0.9375 | — |
| cup | insufficient | None | 0.1185 | 0.4681 | 0.4175 | 113.57 | 1.0 | 0.5625 | upward_facing_area_below_threshold, surface_normal_continuity_below_threshold |
| goblet | insufficient | None | 0.2809 | 0.6901 | 0.644 | 124.71 | 1.0 | 0.6667 | surface_normal_continuity_below_threshold |

- 角色抢判数：**0/3**（0 表示全部克制，未产生新的 `bearing_surface`）。
- 平滑弧形夹具证据判为 `sufficient_for_role_review`，但角色仍不自动赋予；真实 `cup` / `goblet` 均因上向面积或法向连续性不足判为 `insufficient`，说明“几何证据充分”与“恢复角色”仍是两步，且真实曲面目前连前一步都未稳定通过。
- 这是设计边界，不是缺陷美化：`unresolved` 与 withheld 是有效输出，不能用单门课程规则把 goblet 改成承载面。

## 四、纪律、改动与未解决风险

- 正式检测器导入新模块：shadow=False，l2=False；`zero_rule_l2.py` 零改动。
- 禁止词命中：[]；`mode=shadow`、`blocking=False`、零训练、无课程专属规则或阈值调整。
- 新增：`engine/zero_rule_structure_stability.py`（稳定性评分、区域→组件、曲面证据）、`scripts/zero_rule_structure_stability_study.py`、`tests/test_zero_rule_round13.py`、本报告及 JSON；并登记 `run_tests.py` / `docs/INDEX.md` / `docs/ARCHITECTURE.md`。
- 未解决风险：跨分辨率角色签名仍漂移（所有结构化夹具与已知课程均未全稳定）；`up_hint` 上方向依赖仍在；见证漂移在薄板/表类模型上较大（point overlap 低于 0.5）；高脚杯组件层仍部分 unresolved；曲面承载证据只覆盖保守几何指标，未接入正式判定；未见模型误分类率本轮未做抽样估计；远端 CI 未独立核验。

复现：

```bash
python3 scripts/zero_rule_structure_stability_study.py --write
python3 -m unittest tests.test_zero_rule_round13
python3 run_tests.py --fast
```

报告由 `python3 scripts/zero_rule_structure_stability_study.py --write` 生成。
