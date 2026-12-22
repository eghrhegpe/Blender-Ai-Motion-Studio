# 零规则第十八轮：相位分层共识稳健性审计与 grid-supersample 相位平滑实验

本轮继续独立原型：不增加角色规则/阈值、不训练、不投票，`zero_rule_shadow.py` 与 `engine/zero_rule_l2.py` 零改动，`mode=shadow, blocking=false`。相位分层只把 `(分辨率, 网格相位)` 作为稳健性分层，不作为独立证据计票。

## 一、核心结论

- 受控相位场景：单相位政策通过 **1/3**，相位分层共识通过 **3/3**；单相位错把不稳定组件判 confident **2** 次，相位分层为 **0**。
- 12 模型 res16/24 × phase 0/0.5：单相位（phase0）unanimous **15** → 相位分层 **12**，withheld 32 → 42；共有 7 个模型在相位分层后完全没有 confident 组件。
- grid_supersample=2 平滑实验（六模型 res16/18）：相位 S 均值 **0.8386** → **0.7854**。

## 二、P0 相位分层共识与受控相位场景

相位分层把每个 `(分辨率, 相位)` 观测作为需求分层；必须覆盖全部层、每层一对一匹配且组件类型一致才输出确定 `consensus_kind`，否则保留 partial/conflict/partial coverage 等 withheld 原因。它不是跨相位多数投票。

| 场景 | 单相位通过 | 相位分层通过 | 单相位不稳定却 confident | 分层不稳定却 confident |
|---|---:|---:|---:|---:|
| phase_stable_adjacent_pair | ✅ | ✅ | [] | [] |
| phase_kind_flip_one | ❌ | ✅ | [0] | [] |
| phase_disappears_one | ❌ | ✅ | [1] | [] |

- 场景含义：相邻两组件跨相位稳定；一个组件跨相位类型翻转；一个组件只在 phase0 出现。单相位只看到 phase0，因此对后两者制造了确定但相位脆弱的 confident；相位分层将其 withholding。

## 三、P1 12 模型真实影响（res16/24 × phase 0/0.5）

| 模型 | 单相位 unanimous | 分层 unanimous | 单相位 withheld | 分层 withheld | 分层共识类型 |
|---|---:|---:|---:|---:|---|
| welded_table | 4 | 4 | 0 | 0 | {'bearing_surface': 1, 'connector_brace': 1, 'support_column': 2} |
| tilted_support | 3 | 0 | 2 | 8 | {} |
| bracket_rib | 0 | 0 | 3 | 3 | {} |
| segmented_beam | 4 | 4 | 0 | 0 | {'bearing_surface': 1, 'connector_brace': 1, 'support_column': 2} |
| adjacent_decoration | 0 | 0 | 7 | 7 | {} |
| curved_arc | 0 | 0 | 1 | 1 | {} |
| smooth_arc_sheet | 0 | 0 | 3 | 3 | {} |
| cup | 2 | 2 | 4 | 4 | {'bearing_surface': 1, 'shell_assembly': 1} |
| goblet | 1 | 1 | 5 | 9 | {'curved_shell_assembly': 1} |
| cable-tray | 1 | 1 | 0 | 0 | {'bearing_surface': 1} |
| dual-axis-lamp | 0 | 0 | 4 | 4 | {} |
| folding-stand | 0 | 0 | 3 | 3 | {} |

- 解读：相位分层后 unanimous 的下降不是退化，而是把“只在单一网格相位下成立”的置信显式收回。它回答的是结构身份是否对网格起点稳健，而不是识别率。

## 四、P2 grid_supersample=2 相位平滑实验（六模型子集）

在 `_sample_occupancy` 增加 opt-in `grid_supersample`：内部体素采样使用 2×2×2 子采样点，表面栅格按半步长采样后映射回粗单元；默认 `1` 与历史行为一致。

| 模型 | res16 baseline S | res16 ss2 S | res18 baseline S | res18 ss2 S |
|---|---:|---:|---:|---:|
| curved_arc | 1.0 | 1.0 | 1.0 | 1.0 |
| smooth_arc_sheet | 0.5 | 0.5 | 0.4 | 0.4 |
| cable-tray | 1.0 | 1.0 | 1.0 | 1.0 |
| dual-axis-lamp | 0.6667 | 0.8889 | 1.0 | 0.0 |
| folding-stand | 1.0 | 1.0 | 1.0 | 1.0 |
| cup | 0.7273 | 0.7273 | 0.7692 | 0.9091 |

- 均值：supersample=1 **0.8386**，supersample=2 **0.7854**；res16: 0.8157 → 0.8527；res18: 0.8615 → 0.7182。
- 判定：supersample=2 在不同分辨率上效果不一致（res16 有帮助、res18 反而下降），且计算成本明显增加；因此只保留为 opt-in 诊断参数，不提升为默认采样。

## 五、未解决风险与边界

- 总耗时 107.8 秒（本机）；相位分层只用了两个分辨率和两个相位，不是全分辨率/全相位证明。
- 相位分层共识要求每个分辨率×相位层都覆盖，过于严格时会把真实组件全部降级；它验证的是相位脆弱性，不是提升召回。
- 合成相位场景只有 3 个受控例子，不能替代独立几何真值；真实模型 unanimous 下降也不能解释为绝对错误率。
- grid_supersample=2 计算成本高且跨分辨率效果不稳定；未改变默认行为。
- `up_hint` 依赖、曲面承载面识别、曲面碎片化仍未解决；正式检测器未接入。
- 本地测试通过不等于远端 CI 通过。

## 六、复现

```bash
python3 scripts/zero_rule_phase_stratified_study.py --write
python3 -m unittest tests.test_zero_rule_round18
python3 run_tests.py --fast
```

报告由 `python3 scripts/zero_rule_phase_stratified_study.py --write` 生成。
