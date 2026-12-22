# 零规则第十七轮：split/merge 证据化裁决、受控合成真值与多尺度相位共识

本轮继续独立原型：不增加角色分类规则/阈值、不训练、不投票，`zero_rule_shadow.py` 与 `engine/zero_rule_l2.py` 零改动，`mode=shadow, blocking=false`。
新策略通过 `split_merge_policy="evidence"` 显式启用；历史两轮默认 `proximity` 保持可复现。

## 一、核心结论

- 受控合成真值：旧 proximity 政策通过 **4/8**，新 evidence 政策通过 **8/8**；两者 false-confident 均为 0/0。
- 12 模型真实共识：旧政策 unanimous **13**，新政策 unanimous **13**（恢复 **+0**）；split_merge withheld 26 → 15，总 withheld 47 → 47。
- 相位共识检验：12 模型 consensus 相位 S 均值 **0.6317**，单尺度相位 S 均值 **0.7406**。

## 二、P0 证据化 split/merge 裁决

旧政策把任意两个质心距离 ≤0.24 的最终簇全部标为 `withheld_split_merge`，会把两根稳定并行、每个尺度都完整追踪的支柱一起降级。新政策只在覆盖模式支持 split/merge 时连带 withhold：

- 两个簇都覆盖全部请求分辨率：视为并行组件，保留 unanimous，只记录相邻审计字段。
- 一个全集簇 + 一个低分辨率前缀簇：可能是低分辨率 merge，连带 withhold。
- 一个全集簇 + 一个高分辨率后缀簇：可能是高分辨率 split，连带 withhold。
- 单尺度邻居：保守视为歧义，连带 withhold。
- 中间缺一层的内部缺口（如 16/24/32 都在、18 缺失）：视为瞬时遮挡，只 withhold 缺口簇本身，不连坐全集邻居。

## 三、P1 受控合成真值（无课程标签）

| 场景 | 类型 | 真值组件 | proximity 通过 | evidence 通过 |
|---|---|---:|---:|---:|
| parallel_same_kind_adjacent | consistent_components | 2 | ❌ | ✅ |
| adjacent_different_kind | consistent_components | 2 | ❌ | ✅ |
| same_kind_position_swap | consistent_components | 2 | ✅ | ✅ |
| size_witness_disambiguation | consistent_components | 2 | ❌ | ✅ |
| true_high_res_split | ambiguous_split_merge | 2 | ✅ | ✅ |
| true_low_res_merge | ambiguous_split_merge | 2 | ✅ | ✅ |
| occlusion_interior_gap | occlusion_partial | 2 | ❌ | ✅ |
| occlusion_high_end_ambiguous | ambiguous_occlusion_merge | 2 | ✅ | ✅ |

| 政策 | 通过 | 正确 confident | 错误 confident | split_merge withheld | 满覆盖相邻对 |
|---|---:|---:|---:|---:|---:|
| proximity | 4/8 | 2 | 0 | 14 | 0 |
| evidence | 8/8 | 9 | 0 | 6 | 3 |

场景说明：前四个是应保持 confident 的相邻组件（同类、异类、位置交换、尺寸/见证区分）；两个是真 split/merge，期望全部 withhold；一个是中间缺口遮挡（全集组件应保留 confident）；最后一个是高分辨率端消失、仅凭覆盖模式无法与 merge 区分，期望保守连带 withhold。

## 四、P0/P2 12 模型真实影响

| 模型 | 旧 unanimous | 新 unanimous | 旧 split-withheld | 新 split-withheld | 旧总 withheld | 新总 withheld | 满覆盖相邻对 |
|---|---:|---:|---:|---:|---:|---:|---:|
| welded_table | 4 | 4 | 0 | 0 | 0 | 0 | 0 |
| tilted_support | 1 | 1 | 4 | 4 | 6 | 6 | 0 |
| bracket_rib | 0 | 0 | 0 | 0 | 3 | 3 | 0 |
| segmented_beam | 4 | 4 | 0 | 0 | 0 | 0 | 0 |
| adjacent_decoration | 0 | 0 | 7 | 7 | 8 | 8 | 0 |
| curved_arc | 0 | 0 | 0 | 0 | 1 | 1 | 0 |
| smooth_arc_sheet | 0 | 0 | 0 | 0 | 3 | 3 | 0 |
| cup | 2 | 2 | 2 | 2 | 5 | 5 | 0 |
| goblet | 1 | 1 | 11 | 0 | 14 | 14 | 0 |
| cable-tray | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| dual-axis-lamp | 0 | 0 | 2 | 2 | 4 | 4 | 0 |
| folding-stand | 0 | 0 | 0 | 0 | 3 | 3 | 0 |

- 合计：unanimous 13→13，总 withheld 47→47。
- 关键解释：真实模型上证据政策没有恢复任何 confident 簇；goblet 的 split_merge withheld 11→0 是因为这些簇原本就是单尺度/歧义簇，旧 blanket proximity 覆盖了它们的真实原因，新政策恢复了 `withheld_single_scale`/`withheld_ambiguous_kind` 归因。因此本轮真实收益是“原因不被 proximity 污染”，不是识别率提升。
- 注意：unanimous 增加只代表“不再被 blanket proximity 误伤”，不等于角色语义正确；结构身份真值仍由合成对照与后续独立评审约束。

## 五、P2 多尺度共识是否过滤网格相位噪声

同一模型分别在网格相位 `(0,0,0)` 与 `(0.5,0.5,0.5)` 运行 16/18/24/32 四尺度，比较单尺度逐分辨率 S 均值与 phase 分离共识描述子 S。

| 模型 | 单尺度相位 S 均值 | 共识相位 S | 共识组件数(phase0 / half) |
|---|---:|---:|---|
| welded_table | 1.0 | 1.0 | 4 / 4 |
| tilted_support | 0.4693 | 0.6667 | 7 / 8 |
| bracket_rib | 0.6429 | 0.0 | 3 / 3 |
| segmented_beam | 1.0 | 1.0 | 4 / 4 |
| adjacent_decoration | 0.601 | 0.5714 | 8 / 6 |
| curved_arc | 1.0 | 1.0 | 1 / 1 |
| smooth_arc_sheet | 0.5917 | 1.0 | 3 / 3 |
| cup | 0.8384 | 0.3333 | 7 / 5 |
| goblet | 0.4526 | 0.5641 | 15 / 24 |
| cable-tray | 1.0 | 1.0 | 1 / 1 |
| dual-axis-lamp | 0.4167 | 0.4444 | 4 / 5 |
| folding-stand | 0.875 | 0.0 | 3 / 2 |

- 12 模型均值：单尺度 **0.7406** vs 共识 **0.6317**。共识 S 低于单尺度：跨尺度共识没有过滤网格相位噪声，反而把部分单尺度尚可的模型（如 bracket_rib、folding-stand、cup）放大成完整分歧；不能把多尺度共识当作相位不变性保证。

## 六、未解决风险与边界

- 总耗时 288.5 秒（本机）；合成真值只有 8 个受控场景，不代表真实课程的复杂拓扑。
- 高分辨率端缺失与真实 merge 在覆盖模式上不可区分，仍会保守连坐；中间缺口遮挡的判定依赖请求分辨率集合完整。
- evidence 政策只改变是否连带 withhold，不判断组件角色语义是否正确；unanimous 数量不是质量真值。
- 共识相位 S 是描述子一致率，不是几何真值一致率；仍无独立真值，不能宣布某个分辨率/相位正确。
- `up_hint` 依赖、曲面承载面识别、曲面碎片化仍未解决；正式检测器未接入。
- 本地测试通过不等于远端 CI 通过。

## 七、复现

```bash
python3 scripts/zero_rule_consensus_adjudication_study.py --write
python3 -m unittest tests.test_zero_rule_round17
python3 run_tests.py --fast
```

报告由 `python3 scripts/zero_rule_consensus_adjudication_study.py --write` 生成。
