# 零规则第十五轮：跨表示 / 跨采样 / 跨分辨率结构身份保持

本轮继续保持独立研究原型：`zero_rule_multiscale_consensus.py`、`zero_rule_mesh_expressions.py` 仅由研究脚本和测试导入，`zero_rule_shadow.py`、`engine/zero_rule_l2.py` 零改动。零训练、无课程专属规则、无对象名称/材质/训练数据捷径，全部输出 `mode=shadow, blocking=false`。

核心结论先行：

- 共测试 12 个不同拓扑/几何类别模型；刚体旋转平均 S=**1.0**，六类网格表达扰动平均 S=**0.9561**。
- 分辨率 16/18/24/32 单尺度两两平均 S=**0.6855**；多尺度共识（仅一致且跨≥2尺度才给结论）平均每模型冲突簇 **0.4167**、withheld 簇 **3.9167**，留一尺度共识自身一致率 S=**0.8581**。
- 收敛子集 6 个模型到 res64：相对 res16 的平均 S=**0.1515**；分辨率与仅表面采样仍是主要瓶颈。
- 规范平面轴歧义导致候选坐标架；其中 1 个模型在候选中出现不同结构签名，必须显式拒绝确定性角色。

## 一、A. 网格表达不变性（全部 12 个模型，res16/hybrid）

扰动包括：刚性任意旋转（参照）、随机重心三角化、非均匀细分、局部加密、顶点/面/部件顺序重排、重复顶点、重复后焊接顶点。所有比较继续使用 ID-free 同角色空间匹配 S，不比较区域 ID 或三角面编号。

| 模型 | 类别 | 组别 | 旋转 | 随机三角化 | 非均匀细分 | 局部加密 | 顺序重排 | 重复顶点 | 重复后焊接 |
|---|---|---|---|---|---|---|---|---|---|
| welded_table | table | structured_fixtures | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| tilted_support | column_support | structured_fixtures | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| bracket_rib | reinforcement | structured_fixtures | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| segmented_beam | split_beam | structured_fixtures | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| adjacent_decoration | decorations | structured_fixtures | 1.0 | 0.8 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| curved_arc | curved_strip | structured_fixtures | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| smooth_arc_sheet | smooth_ribbon | structured_fixtures | 1.0 | 1.0 | 1.0 | 0.6667 | 0.6667 | 1.0 | 1.0 |
| cup | vessel_shell | known_courses | 1.0 | 0.6667 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| goblet | curved_vessel | known_courses | 1.0 | 0.8889 | 1.0 | 0.8462 | 0.88 | 1.0 | 1.0 |
| cable-tray | thin_shell_tray | unseen_models | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| dual-axis-lamp | lamp_assembly | unseen_models | 1.0 | 0.75 | 0.75 | 0.6667 | 0.8571 | 1.0 | 1.0 |
| folding-stand | articulated_stand | unseen_models | 1.0 | 0.4 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

### A 汇总

| 扰动 | 平均 S | 最小 S | 角色签名不变模型数 | 组件签名不变模型数 | 角色变更合计 |
|---|---|---|---|---|---|
| rigid_rotation | 1.0 | 1.0 | 12/12 | 12/12 | 0 |
| random_retriangulation | 0.8755 | 0.4 | 8/12 | 9/12 | 3 |
| nonuniform_subdivision | 0.9792 | 0.75 | 12/12 | 12/12 | 0 |
| local_refinement | 0.9316 | 0.6667 | 10/12 | 11/12 | 2 |
| vertex_face_reorder | 0.9503 | 0.6667 | 9/12 | 11/12 | 1 |
| duplicate_vertices | 1.0 | 1.0 | 12/12 | 12/12 | 0 |
| duplicate_then_weld | 1.0 | 1.0 | 12/12 | 12/12 | 0 |

### A 分组

| 组别 | 模型数 | 平均 S | 角色签名保持 | 比较次数 |
|---|---|---|---|---|
| structured_fixtures | 7 | 0.9823 | 46/49 | 49 |
| known_courses | 2 | 0.9487 | 11/14 | 14 |
| unseen_models | 3 | 0.9249 | 18/21 | 21 |

## 二、B. 多尺度采样与分辨率

全模型分辨率为 [16, 18, 24, 32]；共识按组件层跨尺度聚簇，保留每个分辨率的component kind、区域 ID、三角面见证计数和冲突 kind，不做多数票投票。

| 模型 | 组别 | 单尺度两两 S | 角色签名种数 | 共识簇 | 一致 | 冲突 | 单尺度 withheld | 覆盖均值 | 留一尺度共识 S |
|---|---|---|---|---|---|---|---|---|---|
| welded_table | structured_fixtures | 1.0 | 1 | 4 | 4 | 0 | 0 | 1.0 | 1.0 |
| tilted_support | structured_fixtures | 0.5298 | 3 | 7 | 1 | 2 | 0 | 0.7857 | 0.875 |
| bracket_rib | structured_fixtures | 0.5 | 2 | 3 | 0 | 2 | 0 | 0.9167 | 0.75 |
| segmented_beam | structured_fixtures | 1.0 | 1 | 4 | 4 | 0 | 0 | 1.0 | 1.0 |
| adjacent_decoration | structured_fixtures | 0.4133 | 4 | 8 | 0 | 0 | 0 | 0.6562 | 0.8762 |
| curved_arc | structured_fixtures | 1.0 | 1 | 1 | 0 | 0 | 0 | 1.0 | 1.0 |
| smooth_arc_sheet | structured_fixtures | 0.6 | 3 | 3 | 0 | 0 | 0 | 0.5 | 0.7667 |
| cup | known_courses | 0.7458 | 3 | 7 | 2 | 0 | 2 | 0.6071 | 0.7843 |
| goblet | known_courses | 0.3231 | 4 | 15 | 1 | 0 | 3 | 0.3 | 0.8078 |
| cable-tray | unseen_models | 1.0 | 1 | 1 | 1 | 0 | 0 | 1.0 | 1.0 |
| dual-axis-lamp | unseen_models | 0.3641 | 4 | 4 | 0 | 1 | 0 | 0.625 | 0.6875 |
| folding-stand | unseen_models | 0.75 | 2 | 3 | 0 | 0 | 1 | 0.5833 | 0.75 |

### B 汇总（分组）

| 组别 | 模型数 | 单尺度 S | 一致簇均值 | 冲突簇均值 | withheld 均值 | 留一尺度共识 S |
|---|---|---|---|---|---|---|
| structured_fixtures | 7 | 0.7204 | 1.2857 | 0.5714 | 3.0 | 0.8954 |
| known_courses | 2 | 0.5344 | 1.5 | 0.0 | 9.5 | 0.796 |
| unseen_models | 3 | 0.7047 | 0.3333 | 0.3333 | 2.3333 | 0.8125 |

### B 采样模式与网格原点相位（res16，相对 hybrid 基线）

| 模式 | 平均 S | 可采样模型数 | 角色签名不变模型数 |
|---|---|---|---|
| surface_adaptive | 0.9416 | 12/12 | 8/12 |
| interior_uniform | 0.4264 | 11/12 | 2/12 |
| hybrid_phase_half | 0.5966 | 12/12 | 5/12 |

说明：`surface_adaptive` 是现有按三角边长度自适应的表面采样，`interior_uniform` 是均匀体积采样，`hybrid_phase_half` 仅平移网格原点相位 0.5 步；后两项不是新分类规则，只是表示差异测试。

### 收敛子集（16/18/24/32/48/64，6 个不同类别模型）

子集模型：curved_arc, smooth_arc_sheet, cable-tray, dual-axis-lamp, folding-stand, cup。完整逐模型曲线保存在 JSON 的 `resolution_convergence.rows[].curve`。

| 分辨率 | 相对 res16 平均 S |
|---|---|
| 18 | 0.8974 |
| 24 | 0.6026 |
| 32 | 0.8258 |
| 48 | 0.3643 |
| 64 | 0.1515 |

## 三、C. 不确定性与拒绝判定

| 模型 | 特征比 | 轴余量 | 定向偏度 | 候选架数 | 候选签名种数 | 需拒绝确定性角色 |
|---|---|---|---|---|---|---|
| welded_table | 1.0108 | 0.0107 | 0.32655 | 3 | 1 | False |
| tilted_support | 1.0951 | 0.0868 | 0.00137 | 2 | 1 | False |
| bracket_rib | 1.3013 | 0.2315 | 0.0201 | 1 | 1 | False |
| segmented_beam | 1.4953 | 0.3312 | 0.00021 | 2 | 1 | False |
| adjacent_decoration | 1.0232 | 0.0227 | 0.1159 | 1 | 1 | False |
| curved_arc | 146.5408 | 0.9932 | -0.01834 | 2 | 1 | False |
| smooth_arc_sheet | 5.5137 | 0.8186 | 0.42471 | 1 | 1 | False |
| cup | 1.4866 | 0.3273 | -0.19716 | 1 | 1 | False |
| goblet | 1.0003 | 0.0003 | -0.02949 | 3 | 3 | True |
| cable-tray | 49.7236 | 0.9799 | -0.0 | 2 | 1 | False |
| dual-axis-lamp | 1.9878 | 0.4969 | 0.16035 | 1 | 1 | False |
| folding-stand | 3.825 | 0.7386 | -2.32633 | 1 | 1 | False |

- 多候选坐标架模型数：6/12；候选中签名发生变化：1/12；需要因坐标架歧义拒绝确定性角色：1/12。
- 多尺度共识把冲突、单尺度 only、缺失尺度与歧义 kind 全部保留为 `withheld=True`，没有用多数票把冲突伪装成确定结论；因此“其他尺度纠正错误尺度”目前只表现为拒绝给结论，而不是自动纠错，这一点仍未被证明。

## 四、价值边界与未解决风险

- 总研究耗时约 384.4 秒（本机）；高分辨率 48/64 的耗时随模型复杂度显著上升，当前只对 6 个快速子集模型做完整收敛曲线，没有用昂贵分辨率覆盖全部模型。
- 多尺度观测共享同一体素采样器与同一几何证据规则：一致性不是统计独立证据，系统性偏差可能被多个尺度重复；consensus 仍可能把“重复偏差”当成一致。
- 冲突与单尺度 withheld 的比例仍然高；共识输出的是证据地图而不是完整角色分类器。
- 仅表面采样对实心/薄壳语义不同，`interior_uniform` 对薄壳可能无可采样单元；这些差异没有被强行拉平。
- `up_hint` 上方向依赖仍在；镜像/近圆对称模型的多候选坐标架已记录但未消解。
- 正式检测器未接入；`zero_rule_l2.py`、`zero_rule_shadow.py` 无改动；未见模型误分类率、远端 CI 仍未独立核验。

## 五、复现

```bash
python3 scripts/zero_rule_multiscale_invariance_study.py --write
python3 -m unittest tests.test_zero_rule_round15
python3 run_tests.py --fast
```

报告由 `python3 scripts/zero_rule_multiscale_invariance_study.py --write` 生成。
