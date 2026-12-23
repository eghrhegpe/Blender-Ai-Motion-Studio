# 人体素体审查修复记录（2026-12-23）

针对外部代码审查（P1-01…P1-08 + P0 绑定前置条件）的逐项处理与证据。基线 `5a1e5df`，修复分支 `exp/body-review-fixes`。

## 已修并重跑

| 编号 | 问题 | 处理 | 证据 |
| --- | --- | --- | --- |
| P1-01 | 可微拟合未实现列归一化 | `e1_metric_grad.py` 新增 `--precond colnorm`（θ=0.5+u·c_ref/c_j）+ `--lr`；lr 0.05/0.01/0.003 重跑：T2 L2 0.0055（优于 none 0.0169），但 T1/T3 0.043–0.47（劣于 0.020/0.018）。**未验证“归一化改善恢复”** | `e1_metric_grad_colnorm*_report.json`、`docs/BODY-GT-E1-OPTIMIZER.md` §7 |
| P1-02 | RMS 损失写作平均距离 | 代码注释/报告字段改名“ICP-style one-way RMS distance: sqrt(mean ‖p−q‖²)”；文档同步收窄措辞 | 同上 |
| P1-03 | SVD 归一化方向未换回原始参数空间 | `e1_jacobian_svd.py` 增加 `D^{-1}v_hat` 原始空间弱方向与和 E1 误差向量的余弦；重跑：原始空间最弱方向 **weight 主导**（−0.84～−0.90，neutral/e1_hidden），非 age+0.75/height−0.64；余弦 0.59–0.84（中等，非“正落在”） | `e1_jacobian_svd.json`、`docs/BODY-GT-JACOBIAN-SVD.md` §5 |
| P2-01 | 量体原始条件数实为列范数比 | 现报告真奇异值比 `measurement_condition_number_raw`（367.8/58.7/38.3/99.8/140.4）并另存 `measurement_col_sensitivity_ratio`（45.2/45.6/2.7/57.6/27.6） | 同上 |
| P1-04 | 两套 E1 前向配置不一致 | `e1_contract_check.py`：两套模型在 neutral/e1_hidden/T3 逐顶点 max abs diff = 0.0（前向等价）；但目标/损失/参数化不同，原 h.68/w.64/m.62/p.66 目标仍未做同目标损失对照。T2 偏移确为 weight +0.18 / muscle +0.16 | `e1_contract_check.json`、`docs/BODY-GT-E1-OPTIMIZER.md` §7 |
| P1-05 | oracle 失败=不可辨识的过度推断 | `e1_param_blind.py` 文件头改为“oracle 失败只说明该优化配置未恢复成功” | 源码 |
| P0 | E4 改后必须独立 LBS oracle | `e4_rest_binding.py`：rest 空间 leg_len +5%，34 根后代骨骼（lowerleg/foot/toe）重定位，重建新 rest 矩阵与姿态目标，独立 NumPy LBS；`blender_e4_lbs_check.py` 在 Blender 原生 Armature 用新 rest 矩阵+原权重对照：4 姿态最大偏差 0.0005 mm，错误姿态负控 350 mm | `e4_rest_binding.json`、`docs/BODY-GT-E4-DIRECT-CONTROLS.md` §7 |
| 新发现 | E4 静态地标与 identity 顶点坐标差 45.8 mm | identity `vertices` 与 `rest_vertices` 同形、整体平移 z −0.0458 m；E4 脚本膝/踝地标改为 identity 坐标（−0.3959/−0.7944）重跑：小腿围 +19.90 mm（+5.74%）、踝围泄漏 +0.27 mm（+0.12%），灵敏度差 73×；绑定脚本改用 rest 坐标 | `e4_direct_controls.json` |

## 尚未完成（明确保留为风险/下一步）

- **P1-06 clearance 锚点**：`real_body_clearance.py` 的 `waist_z/leg_z` 未改；仅记录 E4 重定位后膝/踝下移（−14.75 / −34.7 mm）需调用方同步。
- **P1-07 Route C 真实人体证据缺口**：`route_c_probe.py` 仍从 Route A 袜子反推模拟腿；未做“Anny rest → E4 腿形变 → 骨骼重定位 → 真实腿派生袜子 → 绑定 → 屈膝/踝 → 穿插”的 A/B/C/D 四组对照。
- **关节变形质量**：Blender LBS 仅证明数值自洽；膝周权重是否需重算、屈膝塌陷/体积变化、大角度自相交、裙/袜静态动态穿插均未测。
- **E1 严格同目标对照**：原 E1 隐藏目标尚未用 ICP-RMS 复测；列归一化需配 LM/学习率调度再验证。