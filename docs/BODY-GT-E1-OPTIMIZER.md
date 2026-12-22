# E1 补充：只用几何度量（Chamfer / IoU）能不能把隐藏参数找回来——优化器对照

[项目首页](../README.md) · [文档索引](INDEX.md) · [GT 探针](BODY-GT-PROBE.md) · [E1 参数盲测（逐顶点 MSE）](BODY-GT-E1.md) · [Jacobian SVD](BODY-GT-JACOBIAN-SVD.md)

> 实验记录 · 2026-12-22 · 分支 `feat/body-gt-e1`（已 rebase 到 `origin/master`） · 依赖 `docs/BODY-GT-PROBE.md` 的素体与度量工具 · 未接入引擎或正式课程
>
> 与 [BODY-GT-E1.md](BODY-GT-E1.md) 的分工：那篇用**逐顶点 MSE**（同拓扑一一对应，最理想反馈）并量化了 6 参数弱可辨识；
> 本文不用任何顶点对应或对齐，只用**表面几何**（采样 Chamfer / 轮廓 IoU），对比 4 种优化器/损失组合，回答“只有 GT 外形时闭环能不能收敛”。

一句话结论：**能，但取决于优化器**。用 Anny 合成 GT 做了 3 个隐藏参数目标：可微 Chamfer（固定重心采样 +
ICP 式最近点刷新，Adam）3/3 恢复到参数 L2 0.007–0.020（IoU 0.991–0.995，Chamfer 2.6–2.8 mm，已到采样底噪）；
对照组「采样 Chamfer + 无导数 Powell」在 2/3 目标上停在补偿解——形状误差只有 ~3 mm，但参数 L2 偏 0.13–0.14。
所以失败的是优化器，不是度量，也不是参数不可辨识。

## 1. 实验设计

- **GT**：Anny `anny-quads` 中性站姿，隐藏 6 个 phenotype 参数（`gender, age, muscle, weight, height, proportions`）中的 3 组取值；优化器只知道目标网格的表面几何。
- **起点**：全部 0.5；范围 `[0.05, 0.95]`；姿势固定；不使用 bbox 对齐（Anny 原始坐标，同一坐标系）。
- **目标**：
  - T1_height：`height 0.62`（其余 0.5）
  - T2_weight_muscle：`weight 0.68, muscle 0.66`
  - T3_mixed：`height 0.60, weight 0.62, muscle 0.64, proportions 0.56`
- **四种方法**（同一目标、同一起点）：

| 方法 | 损失 | 优化器 | 评价次数 |
| --- | --- | --- | --- |
| metric（Powell） | 对称 Chamfer，60k 采样/侧、3k 查询，cKDTree；自比底噪 2.56 mm | Powell 无导数，maxfev 800 | 332–778 |
| composite（Powell） | `100·(1−IoU均值) + Chamfer_mm`，IoU 为 front/left/top @128 | Powell，maxfev 600 | 298–600 |
| metric_grad（可微 Chamfer） | 单向 candidate→target 距离（3,000 固定重心采样点，每 10 步刷新最近点索引，ICP 式） | Adam，400 步，lr 0.05 | 400 |
| oracle（同拓扑对照） | 顶点对应 L2（mm）——只有同拓扑 Anny 目标才有 | Adam，600 步，lr 0.08 | 600 |

- **评价**：恢复后参数与隐藏参数的 L2 误差、最终三点/分带诊断（IoU 均值@128、对称 Chamfer mm、顶点 L2 mm）。

## 2. 结果

来自 `docs/media/evidence/body-gt/e1_report.json`、`e1_composite_report.json`、`e1_metric_grad_report.json`（seed 固定，可复现）。

| 目标 | 方法 | 参数 L2 误差 | 恢复的关键参数 | IoU 均值 | Chamfer (mm) | 顶点 L2 (mm) |
| --- | --- | --- | --- | --- | --- | --- |
| T1 height=.62 | metric（Powell） | 0.130 | height .579（−.041），gender .587，weight .426 | 0.9801 | 3.02 | 3.08 |
| | composite（Powell） | 0.234 | height .554，weight .376 | 0.9760 | 3.37 | 4.78 |
| | **metric_grad（可微 Chamfer）** | **0.020** | height .623，其余 ≤.014 | 0.9954 | 2.75 | 0.78 |
| | oracle（顶点 L2） | 0.011 | height .620 | 0.9990 | 2.73 | 0.12 |
| T2 w=.68 m=.66 | metric（Powell） | 0.017 | weight .674，muscle .669 | 0.9952 | 2.54 | 0.46 |
| | composite（Powell） | 0.313 | weight .397，muscle .510 | 0.9820 | 3.19 | 1.98 |
| | **metric_grad（可微 Chamfer）** | **0.007** | weight .674，muscle .660 | 0.9943 | 2.59 | 0.64 |
| | oracle（顶点 L2） | 0.018 | weight .680，muscle .642 | 0.9980 | 2.56 | 0.19 |
| T3 h=.60 w=.62 m=.64 p=.56 | metric（Powell） | 0.143 | height .549，weight .517，gender .567，age .552 | 0.9761 | 3.09 | 3.52 |
| | composite（Powell） | 0.115 | height .562，weight .531，gender .548 | 0.9841 | 2.91 | 2.26 |
| | **metric_grad（可微 Chamfer）** | **0.018** | height .601，weight .610，muscle .638，prop .574 | 0.9906 | 2.71 | 0.90 |
| | oracle（顶点 L2） | 0.021 | height .600，weight .600，muscle .637，prop .562 | 0.9960 | 2.72 | 0.33 |

Chamfer 列请对照采样底噪 **2.56 mm**（同网格自比，60k/侧）：隐藏真值处就是 2.56–2.56 mm，
Powell 补偿解是 3.02–3.09 mm，只高出 ~0.45 mm。

## 3. 读法与结论

1. **GT 反馈闭环成立**：只要表面距离是可微、可迭代下降的（ICP 式 Chamfer），只用几何就能把隐藏的 Anny
   phenotype 参数恢复到 `|Δ| ≤ 0.03`，最终 IoU 0.991–0.995。对“给定好 GT，让系统逼近它”这条路是正证据。
2. **“外观相似 ≠ 解剖正确”在 E1 里复现了**：Powell 的补偿解把 height 拆给 gender/weight/age 等，
   形状误差只有 3 mm（IoU 0.976–0.980），但参数错了 0.13–0.14。如果只看 Chamfer 均值（3.0 vs 2.56 mm
   底噪）几乎分不出来；**IoU 差值（0.976 vs 0.999）明显得多**。这与并行会话 `BODY-SDF-EXPERIMENT.md`
   里“拟合把膝盖参数滑到大腿中段”的现象一致：几何拟合需要关键点/分带/参数正则等独立约束，才买得到可控性。
3. **优化器是隐藏变量**：无导数 Powell 在采样 Chamfer（带底噪）上会早停/走偏；把它换成可微 Chamfer + Adam
   后 3/3 全中，而且更快（9–30 s/目标 vs 18–47 s）。把分段常数的 IoU 直接塞进 Powell 更糟（composite 行），
   这是“非光滑损失不适合线搜索”的负面结果，不代表 IoU 没用。
4. **方法学坑（已修，记录备查）**：
   - cKDTree 采样 Chamfer 的采样密度底噪很大：2,500 点/侧时同网格自比 mean=12.3 mm，60k 才降到 ~2.5 mm。
     第一版 E1 就栽在这里（所有候选都停在 12–13 mm），不能把底噪当信号。
   - 每次候选评估必须用**固定种子的独立采样流**，共用一个 rng 会让目标函数带噪声、Powell 误判收敛。
   - 记录 `(theta, loss)` 必须取更新前的同一对；v2 里 Adam 步前/步后错位造成表里“loss 0.2 vs 顶点 L2 11 mm”的假象。

## 4. 对“GT 度量盲区”的回应（工具改动）

- **两种口径**固化在 `tools/body_metrics.py` 的 `--align`：`bbox` = 形态相似度 / 比例口径（均匀缩放被抵消，
  均匀 −5% → IoU 1.0000 / Chamfer 0）；`none` = 资产适配度 / 绝对尺寸口径（服装、绑定能不能真穿上去）。
- **局部区域误差**：新增 `--bands N`（默认 5），输出 `z_bands`——按参考 Z 高度等分的每带 Chamfer 均值/P95/max
  与样本数。实测 `weight 0.50→0.65`（samples=600）：全身对称均值 0.78‰，但躯干带（0.4–0.6）均值 1.07‰、
  max 16.8‰，腿带 0.47‰ / max 0.81‰，头带 0.35‰ / max 0.99‰——局部极值被全身均值盖住约 14 倍。
- **尚未做**：关键点误差（Anny 自带 `coco.pth` 关键点回归未接入）、独立留出目标集（目前 3 个目标手选，
  无交叉验证；E1 无超参训练，风险有限）、ARAP/姿态修正。

## 5. 未解决风险与下一步

- E1 只覆盖 6 个 phenotype 参数与 Anny 同拓扑目标；254 个 local change 参数、跨拓扑（如二次元素体）、
  带姿态的目标都未验证。
- 可微 Chamfer 是单向 ICP（candidate→target），不是严格对称；点数/刷新频率/学习率未做敏感性扫描。
- 分带/关键点作为**优化损失项**去抑制补偿解——未试；这是下一步最便宜的验证。
- E2（SDF 单腿）已由并行会话完成（`docs/BODY-SDF-EXPERIMENT.md`）；E3 拓扑迁移、E4 风格外推未开始；
  引擎“基网格入场”能力未设计实现。
- E1 脚本只属研究环境（torch + anny + scipy），不在 runtime 依赖与 CI 门禁里。

## 6. 复现

```bash
python workbench/body-gt/probe_anny.py            # 素体与变体（已有则跳过）
python workbench/body-gt/e1_param_blind.py        # metric Powell + oracle Adam（约 2.5 min）
python workbench/body-gt/e1_composite.py          # IoU+Chamfer Powell（约 5 min）
python workbench/body-gt/e1_metric_grad.py        # 可微 Chamfer ICP + Adam（约 1 min）
python -m unittest tests.test_body_metrics        # 11 项单测（含 z_bands 3 项）
```

输出在 `workbench/body-gt/out/e1/`（不入库）；归档 JSON 在 `docs/media/evidence/body-gt/e1*_report.json`。