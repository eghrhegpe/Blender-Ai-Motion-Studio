# 零规则第十六轮：共识与表示实验可信度修复（契约 / 右手系 / 共形细分 / 匹配反事实 / 高分辨率相位）

本轮只修复第十五轮实验自身的数学与拓扑正确性，不增加角色分类规则、不训练、不投票，`zero_rule_shadow.py` 与 `engine/zero_rule_l2.py` 零改动；全部输出 `mode=shadow, blocking=false`。

核心结论先行：

- 共识契约用例 **5/5** 通过：缺失尺度 `unanimous_partial` 现在 `consensus_kind=None, withheld=True`；重复分辨率直接拒绝。
- 坐标架候选全部通过右手系/正交/单位长度校验：无效行列式候选 **0**；修正后仍需因候选坐标架拒绝确定性角色的模型：['goblet']。
- 共形非均匀/局部细分新增 T-junction 为 **0/0**（原始 12 模型基线 T-junction 合计 0，共形变体合计 0/0）；旧非共形对照 T-junction 合计 **6847**；共形变体采样表面 Hausdorff 最大 **0.0**。
- 组件匹配反事实 **5/5** 通过；相邻同类组件不再被合并，分裂/合并/换位均 withheld 或按空间跟随。
- 高分辨率六模型多相位平均 S（32/48/64）：{'32': 0.7778, '48': 0.6909, '64': 0.5604}；res32 hybrid vs surface 独立采样对照平均 S **0.5833**。

## 一、P0 共识契约修复

| 用例 | 状态 | consensus_kind | withheld | 支持尺度 | kind 计数 | 通过 |
|---|---|---|---:|---|---|:--:|
| complete_unanimous | unanimous | bearing_surface | False | [16, 18, 24, 32] | {'bearing_surface': 4} | ✅ |
| missing_two_scales | unanimous_partial | None | True | [16, 18] | {'bearing_surface': 2} | ✅ |
| conflicted_majority_not_used | conflicted | None | True | [16, 18, 24, 32] | {'bearing_surface': 3, 'support_column': 1} | ✅ |
| single_scale_only | withheld_single_scale | None | True | [16] | {'bearing_surface': 1} | ✅ |
| duplicate_resolution_rejected | rejected: duplicate observation resolution(s): [16] | — | 是 | — | — | ✅ |

- 修复点：`coverage < 1.0` 时不再输出确定 `consensus_kind`，仅保留 `kind_candidates/kind_counts`。
- 修复点：`consensus_from_observations` 对重复分辨率显式抛错，避免把同一尺度的重复观测当独立证据。
- 冲突用例 A/B/A/A 仍为 `conflicted`，不采用多数票。

## 二、P0 右手坐标架候选与重新核验

旧实现包含 `[-x, y, z]` 与 `[-y, -x, z]` 两个镜像反射（det=-1）；现仅生成 SO(3) 旋转候选：base、`rotate_180`、`rotate_90`、`rotate_minus_90`，并逐个校验正交性、单位长度和 `det=+1`。

| 模型 | 歧义标志 | 候选 | 行列式 | 正交/单位 | 候选签名种数 | 需拒绝确定性角色 |
|---|---|---|---:|---:|---:|---:|
| welded_table | {'in_plane_eigen_tie': True, 'orientation_sign_weak': False} | ['base', 'rotate_90', 'rotate_minus_90'] | [1.0, 1.0, 1.0] | True | 1 | False |
| tilted_support | {'in_plane_eigen_tie': False, 'orientation_sign_weak': True} | ['base', 'rotate_180'] | [1.0, 1.0] | True | 1 | False |
| segmented_beam | {'in_plane_eigen_tie': False, 'orientation_sign_weak': True} | ['base', 'rotate_180'] | [1.0, 1.0] | True | 1 | False |
| curved_arc | {'in_plane_eigen_tie': False, 'orientation_sign_weak': True} | ['base', 'rotate_180'] | [1.0, 1.0] | True | 1 | False |
| goblet | {'in_plane_eigen_tie': True, 'orientation_sign_weak': False} | ['base', 'rotate_90', 'rotate_minus_90'] | [1.0, 1.0, 1.0] | True | 3 | True |
| cable-tray | {'in_plane_eigen_tie': False, 'orientation_sign_weak': True} | ['base', 'rotate_180'] | [1.0, 1.0] | True | 1 | False |

- 全部 20 个候选帧：无效行列式 0，非正交/非单位 0 个模型。
- 重新核验后仍需拒绝：['goblet']（goblet 在 +90° 右手旋转候选下结构签名仍不同，属于真实平面轴歧义，而不是镜像反射伪影）。

## 三、P1 共形非均匀细分 / 局部加密合法性

采用 red-green 边标记传播：任一三角形被选中时标记其三条边，所有共享被标记边的相邻三角形按 1/2/3 条标记边分别做绿/红分裂，保证共享边中点唯一，不产生 T-junction。

| 模型 | 类别 | 共形非均匀 T-junction | 共形局部 T-junction | 旧非共形 T-junction | 最大 Hausdorff | 共形非均匀 S / 角色保持 | 共形局部 S / 角色保持 |
|---|---|---:|---:|---:|---:|---|---|
| welded_table | table | 0 | 0 | 950 | 0.0 | 1.0 / True | 1.0 / True |
| tilted_support | column_support | 0 | 0 | 918 | 0.0 | 1.0 / True | 1.0 / True |
| bracket_rib | reinforcement | 0 | 0 | 970 | 0.0 | 1.0 / True | 1.0 / True |
| segmented_beam | split_beam | 0 | 0 | 1520 | 0.0 | 1.0 / True | 1.0 / True |
| adjacent_decoration | decorations | 0 | 0 | 1062 | 0.0 | 1.0 / True | 1.0 / True |
| curved_arc | curved_strip | 0 | 0 | 224 | 0.0 | 1.0 / True | 1.0 / True |
| smooth_arc_sheet | smooth_ribbon | 0 | 0 | 94 | 0.0 | 1.0 / True | 0.6667 / False |
| cup | vessel_shell | 0 | 0 | 89 | 0.0 | 1.0 / True | 1.0 / True |
| goblet | curved_vessel | 0 | 0 | 961 | 0.0 | 1.0 / True | 0.8462 / True |
| cable-tray | thin_shell_tray | 0 | 0 | 12 | 0.0 | 1.0 / True | 1.0 / True |
| dual-axis-lamp | lamp_assembly | 0 | 0 | 21 | 0.0 | 0.75 / True | 0.6667 / False |
| folding-stand | articulated_stand | 0 | 0 | 26 | 0.0 | 1.0 / True | 1.0 / True |

- 共形非均匀/局部细分：T-junction 合计 0/0（与基线 0 相比无新增），非流形边合计 228/172（基线已有 122，来自 smooth_arc_sheet 既有非流形拓扑），最大表面 Hausdorff 0.0。
- 共形非均匀平均 S=0.9792（角色保持 12/12）；共形局部平均 S=0.9316（角色保持 10/12）。这给出了排除 T-junction 后的真实细分敏感性，不能与旧非共形实验混同。

## 四、P1 组件跨尺度匹配反事实

匹配代价 = 归一化质心距离 + 0.25×相对尺寸差 + 0.25×(1−见证点重叠)；空间距离、尺寸相对差、见证点重叠分别设上限，再做每个分辨率内的全局一对一分配；最终仍落在匹配半径内的不同簇视为 split/merge 歧义并 withheld。

| 用例 | 结果 | 细节 |
|---|---|---|
| adjacent_same_kind_components | ✅ | {'cluster_count': 2, 'statuses': ['withheld_split_merge', 'withheld_split_merge']} |
| size_witness_and_order_invariance | ✅ | {'statuses_a': ['withheld_split_merge', 'withheld_split_merge'], 'statuses_b': ['withheld_split_merge', 'withheld_split_merge']} |
| high_res_split_withheld | ✅ | {'cluster_count': 2, 'statuses': ['withheld_split_merge', 'withheld_split_merge']} |
| low_res_merge_withheld | ✅ | {'cluster_count': 2, 'statuses': ['withheld_split_merge', 'withheld_split_merge']} |
| same_kind_position_swap | ✅ | {'centers': [0.2, 0.8], 'statuses': ['unanimous', 'unanimous']} |

## 五、P2 高分辨率多相位 / 独立采样对照（六模型子集）

六模型：curved_arc, smooth_arc_sheet, cable-tray, dual-axis-lamp, folding-stand, cup。相位 0 与 0.5 步对照在同一 hybrid 采样器下比较；res32 额外比较 hybrid 与仅表面自适应采样。

| 模型 | 类别 | res32 相位 S | res48 相位 S | res64 相位 S | res32 hybrid vs surface S |
|---|---|---:|---:|---:|---:|
| curved_arc | curved_strip | 1.0 | 1.0 | 0.2857 | 1.0 |
| smooth_arc_sheet | smooth_ribbon | 0.6667 | 0.8 | 0.7213 | 1.0 |
| cable-tray | thin_shell_tray | 1.0 | 0.2692 | 0.062 | 1.0 |
| dual-axis-lamp | lamp_assembly | 0.0 | 0.8148 | 0.7556 | 0.0 |
| folding-stand | articulated_stand | 1.0 | 0.4615 | 0.7939 | 0.5 |
| cup | vessel_shell | 1.0 | 0.8 | 0.744 | 0.0 |

- 相位 S 均值：{'32': 0.7778, '48': 0.6909, '64': 0.5604}；res32 hybrid vs surface 独立采样对照均值 0.5833。

## 六、边界与未解决风险

- 总耗时 241.1 秒（本机）；高分辨率检查仅覆盖六个快速子集模型，未扩大到全部十二个模型。
- 共形化修复了实验有效性问题，但没有消除分辨率/相位敏感性；高分辨率误差不能自动归因于“高分辨率更准确”，因为仍无独立几何真值。
- 组件匹配仍以质心、尺寸、见证点稀疏统计为近似；split/merge 保护采用保守 proximity 规则，会同时 withheld 一些真实相邻但独立的组件。
- goblet 的候选坐标架差异是右手系旋转下的真实平面轴歧义；目前只拒绝，不消解。
- `up_hint` 依赖仍在；正式检测器未接入，`zero_rule_l2.py`/`zero_rule_shadow.py` 零改动。
- 本地 fast gate 通过不等于远端 CI 通过；远端 CI 仍需独立核验。

## 七、复现

```bash
python3 scripts/zero_rule_trustworthiness_study.py --write
python3 -m unittest tests.test_zero_rule_round16
python3 run_tests.py --fast
```

报告由 `python3 scripts/zero_rule_trustworthiness_study.py --write` 生成。
