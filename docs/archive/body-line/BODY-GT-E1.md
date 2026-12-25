# 人体素体 E1：Anny 形态参数盲测（隐藏参数恢复与参数补偿）

[项目首页](../../../README.md) · [文档索引](../../INDEX.md) · [前一轮 GT 探针](BODY-GT-PROBE.md) · [SDF 单腿实验](BODY-SDF-EXPERIMENT.md)

> **实验记录（2026-12-22）**：在 `exp/body-e1-recovery` 分支、基线 `origin/master` `bb3654d` 上做的 E1 参数盲测。
> 只对固定脚本、固定隐藏参数与 anny-quads 拓扑成立；未接入引擎与正式判定。

## 结论先行

1. **同拓扑、逐顶点 MSE（最容易的反馈）下，盲测也不稳定**：隐藏 `height 0.68 / weight 0.64 / muscle 0.62 / proportions 0.66`，
   从全中性 0.5 出发用 Adam 恢复，**绝对坐标口径**落在补偿解 `weight 0.32 / muscle 0.77 / height 0.61`，
   参数平均误差 0.116，表面 Chamfer 只有 1.8‰（≈3 mm）——**表面看着对，参数错了**。
2. **两种评价口径必须分开报**：同一恢复结果，`--align none`（资产适配度）与 `--align bbox`（形态相似度）给出不同分数；
   而平均尺度对齐会改变优化地形——本轮 `aligned` 口径从 0.5 出发反而**精确恢复**了全部 6 个隐藏参数（误差 ≤0.0002），
   但从随机初值出发又困在另一个补偿解（loss 0.56 mm²、参数平均误差 0.073）。优化问题是**非凸 + 弱可辨识**的。
3. **原因已量化**：在中性点附近，6 个 phenotype 参数引起的顶点位移方向高度不正交——`age` 与 `height` 余弦 **+0.978**、
   `gender` 与 `age` −0.812、`weight` 与 `muscle` −0.397；位移量级也差两个数量级（`weight` 0.91 mm/单位 vs `age` 57.5 mm/单位）。
   把 `weight` 强行固定在错误值 0.32，其余 5 个参数只需各挪 0.01–0.11 就能把逐顶点残差压到 1.2 mm²（RMS≈1.1 mm）。
4. 因此下一轮要解决的**不是优化器**，而是反馈与约束：加留出探针（比如只给轮廓/局部区域、不给对应顶点）、关键点或解剖尺寸约束、
   多初值重启 + 参数正则，并把“参数恢复误差 + 局部区域误差 + 两种口径分数”一起作为 E1 的验收指标。

## 1. E1 参数盲测（`workbench/body-gt/e1_param_recovery.py`）

隐藏目标（相对中性 0.5）：`height +0.18, weight +0.14, muscle +0.12, proportions +0.16`；`gender/age` 保持 0.5 但同样交给优化器。
目标身高 1.8068 m（中性 1.6252 m，+11.2%）。反馈只有逐顶点 MSE（同拓扑一一对应，比 Chamfer/轮廓更“容易”）。
优化：对 6 个参数的 logit 做 Adam（lr 0.05，120 步），从全 0.5 出发。

| 路线（口径） | 是否额外对齐 | 恢复出的参数 [g,a,m,w,h,p] | 参数平均误差 | 表面误差（bbox 对齐） | Chamfer‰ bbox / none | 区域最大平均顶点误差 |
| --- | --- | --- | --- | --- | --- | --- |
| 中性先验（未优化基线） | — | 全 0.5 | 0.115 | IoU 0.937 | 3.21 / — | 腿 91.3 mm、脚 111.7 mm |
| **absolute**（原坐标 MSE） | 否 | 0.522 / 0.554 / **0.768** / **0.321** / 0.610 / 0.580 | 0.116 | IoU 0.960 | 2.04 / 1.82 | 腿 4.45 mm、躯干 4.04 mm |
| **aligned**（bbox 等比缩放+居中落地） | 是 | 0.500 / 0.500 / 0.620 / 0.640 / 0.680 / 0.660 | **0.000** | IoU 1.000 | 0.002 / 0.024 | 全部 0.09–0.19 mm |

- 两路都是 **1.2 s** 收敛（CPU，模型缓存热启动）。区域拆分：`head(z>0.58) / torso(0.05<z<0.58) / arms(|x|>0.26) / legs(z<-0.05) / hands(|x|>0.46) / feet(z<-0.78)`。
- **学习率/步数扫描**（absolute，均从 0.5 出发）：lr 0.05×120 → weight 0.32、loss 4.9 mm²；lr 0.02×300 → weight 0.36、loss 3.96 mm²；
  lr 0.005×600 → weight 0.24、loss 7.39 mm²；随机初值 lr 0.02×300 → weight 0.28、loss 15.8 mm²。**没有一次回到真值**。
- aligned 从随机初值出发：loss 0.56 mm²、参数平均误差 0.073（`muscle 0.45 / weight 0.44` 又是补偿解）。

## 2. 为什么恢复不出来：可辨识性探针（`workbench/body-gt/e1_identifiability.py`）

中性点附近每个参数 +0.02 的顶点位移方向余弦（`docs/media/evidence/body-gt/e1_identifiability.json`）：

| | gender | age | muscle | weight | height | proportions |
| --- | --- | --- | --- | --- | --- | --- |
| gender | 1.000 | −0.812 | 0.081 | −0.092 | −0.717 | −0.194 |
| age | −0.812 | 1.000 | 0.014 | 0.051 | **0.978** | −0.076 |
| muscle | 0.081 | 0.014 | 1.000 | −0.397 | 0.061 | 0.154 |
| weight | −0.092 | 0.051 | −0.397 | 1.000 | −0.015 | −0.154 |
| height | −0.717 | 0.978 | 0.061 | −0.015 | 1.000 | −0.161 |
| proportions | −0.194 | −0.076 | 0.154 | −0.154 | −0.161 | 1.000 |

位移量级（mm / 单位参数，全顶点位移范数）：age 57,487、height 45,065、gender 8,266、proportions 3,675、muscle 1,059、weight 913。
量级差 60 倍 + `age↔height` 几乎共线，解释了为什么未归一化的绝对 MSE 被大方向主导、Adam 只能滑进补偿解。

**补偿曲线**（固定 `weight`，其余 5 个参数从隐藏真值出发优化 400 步）：

| 固定值 | 最终 loss (mm²) | 其余参数 [g,a,m,h,p] |
| --- | --- | --- |
| 0.32（盲测恢复出的错值，真值 0.64，差 −0.32） | **1.216**（RMS≈1.1 mm） | 0.511 / 0.512 / **0.512** / 0.666 / 0.633 |
| 0.64（隐藏真值） | 0.0 | 0.500 / 0.500 / 0.620 / 0.680 / 0.660 |

即使 `weight` 错了 0.32，表面在毫米级也能被其余参数“补”回来；**单看几何误差无法把 weight 与 muscle/age/proportions 分开**。

## 3. 对评价口径的建议（呼应两条口径分开）

- 本仓库 `tools/body_metrics.py` 已支持 `--align bbox|none`，E1 两路都跑了：**默认报告两个分数，不用一个数代替**：
  `align none` = 资产适配度（服装/绑骨/绝对尺寸），`align bbox` = 形态相似度（比例）。
- 本轮还观察到：对齐本身改变优化地形（aligned 从 0.5 出发精确恢复，absolute 不能）。所以用 `align bbox` 做**拟合目标**时，
  得到的是“比例对”的解，绝对高度可能仍然错——这正是盲测要暴露的东西。
- 后续 E1 验收建议固定四件套：**参数恢复误差（逐参数）+ 留出探针误差（只用部分顶点/轮廓拟合，在其余顶点上测）+ 分区域误差 + 两口径分数**；
  并把“多初值重启是否都收敛到同一参数”作为可辨识性判据。

## 4. 与其它路线的关系（截至本轮）

| 实验 | 状态 | 证据 |
| --- | --- | --- |
| E1 参数盲测 | **本轮完成（含可辨识性）** | 本文；`e1_param_recovery.json`、`e1_identifiability.json` |
| E2 SDF 拟合 Anny 腿部 | 上一轮完成单腿版 | `BODY-SDF-EXPERIMENT.md`（B 一次性先验 IoU 0.80 / Chamfer 10.98 mm；C 参考拟合 0.87 / 5.30 mm，knee_z 漂移 −0.455→−0.230） |
| E3 拓扑迁移（Anny 四边面贴 SDF 高模） | 未做 | — |
| E4 风格外推（拉腿/缩肩/头身比） | 未做 | — |
| 基网格入场能力（资产 hash/稳定索引/选择集/拓扑契约） | 未设计实现 | `BODY-GT-PROBE.md` 已确认引擎无导入命令 |

## 5. 未解决风险

- **只测了同拓扑逐顶点 MSE**：这是最理想反馈，不能代表只有轮廓/Chamfer 时的情况（后者只会更难、补偿更严重）。
- **单隐藏点、单随机种子族**：没做多组隐藏参数/多初值系统扫描；`aligned` 从 0.5 出发的精确恢复可能是这个隐藏点的偶然好运。
- **age/height 在中性点共线 + 位移量级悬殊**：说明直接用 6 个 phenotype 做自由拟合参数化不合适；需要归一化、约束或换低维控制量。
- **依赖可选研究环境**（`anny==0.6.2` + CPU torch，缓存约 2 GB）：与 `workbench/body-gt/` 其余脚本一样不进 CI 与运行时。
- 本轮没有改动 `tools/body_metrics.py` 与 `tools/body_sdf/`；没有验证不同拓扑或姿态下的参数恢复。

## 6. 复现

```bash
pip install --user "anny==0.6.2" torch   # 可选研究环境，见 docs/BODY-GT-PROBE.md
cd /home/user/motion-studio
python workbench/body-gt/e1_param_recovery.py --out workbench/body-gt/out --iters 120   # 约 60 s（冷缓存）+ 3 s
python workbench/body-gt/e1_identifiability.py --out workbench/body-gt/out              # 约 20 s
```

输入输出：`e1_param_recovery.py` 写 `out/e1_report.json`；`e1_identifiability.py` 写 `out/e1_identifiability.json`；
归档副本在 `docs/media/evidence/body-gt/`。`out/` 不入库。