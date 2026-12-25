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

## 二次审查（对 `8528a8f`）修复

| 项 | 处理与证据 |
| --- | --- |
| identity/rest 非严格平移 | `e1_contract_check.py` 增加 Kabsch 刚体拟合：残差 mean 4.56 / max 11.45 / p99 10.55 mm，R 含约 0.25° 旋转、t≈[0,+7.4,−46.9] mm；13,621 顶点残差 >1 mm。E4 脚本改为运行时用 `bone_poses @ inv(rest_bone_poses) @ rest_head` 读 identity 姿态骨位（crotch −0.1000 / knee −0.3962 / ankle −0.7958），不再硬编码平移；重跑 calf +19.72 mm（+5.69%）、踝泄漏 +0.29 mm（+0.13%）、膝 −14.75、踝 −34.83 mm |
| 骨骼范围按层级 | `e4_rest_binding.py` 取 upperleg01.L/R 子树（38 腿骨）→ 其中 34 根按 z 映射；断言移动集合==预期、非腿骨移动=0、边界父仅 upperleg02、lowerleg/foot/toe 全覆盖；上段 4 根不动；骨轴角度最大变化 1.165°（foot.R，未对齐） |
| 同侧父子组合 | 新增 right_chain_hip30_knee40_ankle20；Blender 原生 vs NumPy LBS 最大 0.00058 mm；其余姿态 ≤0.00049 mm；负控 350 mm |
| P2 小腿围近似 | 文档标注凸包量体是探针读数，不是真实截面周长；鞋袜应复用裙子截面几何 |
| 真实袜子 A/B/C/D | `e4_sock_experiment.py`：B（旧袜+E4 人体）静态 73 点穿入/最大 5.03 mm、动态 75 点/4.92 mm、袜口相对新膝上移 14.7 mm；A/C/D 静态 0 穿入（3 mm 间隙）；D 动态 0 穿入但属构造必然（共享源权重），非真实独立绑定 |

**仍缺**：独立建模/独立权重转移的袜子或靴筒 + 屈膝/踝穿插；裙子 clearance 锚点同步与重测；关节变形质量（塌陷/体积/自相交）。
## 三轮审查（E5 起点）：修复与新增实验

| 项 | 处理 |
| --- | --- |
| 袜子穿入只测顶点 | 新增 `e5_independent_sock.py`：袜-人三角-三角相交（AABB/KDTree 预筛 + 边-三角 Möller–Trumbore）、袜自交、稠密采样（顶点+边中点+面心+重心）`worst_signed_clearance_mm`；`e4_sock_experiment.py` 的 `min_clearance_mm` 已改名 `worst_signed_clearance_mm` 并标注 vertex-only |
| 袜片边界人为截断 | E5-A 改为 `trimesh.section` 截面环 → 真外法线偏移（外 4.5 / 内 2.5 mm）→ 64 环×40 段封闭带厚度过膝袜筒（watertight，5120 顶点）；不再由高度筛选截断面片 |
| 独立权重转移 | E5-B 比较 nearest_bone / surface_interp / volume_weights；surface_interp 静态/动态均 0 相交 0 自交（动态最差间隙 −0.262 mm，体积 −1.5%），nearest_bone 动态 617 相交 361 自交，volume_weights 815 相交 9.59 mm 穿入 |
| leg_len 边界连续性 | `e4_leg_boundary_check.py`：z≥z_c 位移严格 0；跨边界三角 108 个面积比 ≤1.049、法线角 ≤1.19°、翻转 0；双腿无连接边、内侧间隙 7.608 mm 不变；全体翻转 0 |
| 验收目标诚实对照 | 静态/动态三角穿插 0 ✓（surface_interp）；自交 0 ✓；原拓扑不变 ✓；最小间隙 3 mm ✗（0.26 mm）；膝周无明显塌陷未证（max 边拉伸 2.435×）；D 姿态优化未做；靴筒未做 |

## 四轮续（E5-D）：补齐遗留四项

| 审查遗留 | 处理与结果 |
| --- | --- |
| D 组姿态优化权重未做 | `e5d_pose_optimized.py`：D = surface_interp + 袜筒网格 Laplacian 平滑 4 轮（λ=0.5）+ DQS 双四元数蒙皮（单骨与 LBS 差 3.9e-13 mm）。设计档动态：C0(LBS k=0) 2.69 mm / 5 自交 / 拉伸 2.87–0.39 → D 3.02 mm / 0 自交 / 1.79–0.53 |
| 最小间隙未达 3 mm | 间隙改动为「正=间隙、负=穿入」；真 3D 距离环点（80 段）+ 目标静态间隙反馈收敛（补偿三角内部弦切 0.7–1.3 mm）。设计档静态 3.97 mm、动态 3.02 mm（≥3.0，余量 0.02 mm）；贴体档静态 2.47 → 动态 1.79（贴体与 3 mm 互斥） |
| 膝周变形质量 | 定量：膝带 ±6 cm 拉伸 1.47/0.55、体积 −0.05%、0 自交；视觉：`docs/media/evidence/body-gt/e5d_views.webp`（静态/动态 × 正面/侧面/膝部特写，z-buffer 渲染，非 Blender） |
| 靴筒泛化 | 同一 `build_tube/transfer_weights/smooth_weights/dqs/eval_state` 换 z 区间（踝上 15 mm → 膝下 30 mm）与环/段数：静态 3.97 / 动态 4.18 mm、0 穿插 0 自交、拉伸 1.84/0.61 |
| 仍未做 | 袜口弹性收束/袜尖、布料模拟、与裙子 clearance 共用工具（`waist_z=.1/leg_z=-.1` 仍硬编码）、Blender 最终渲染 |

## 五轮续（E6）：完整袜 + 低面数消融 + 姿态×体型扫描 + Blender 原生接入

审查判断：E4 前三项契约问题已修，但袜子仍是护腿、顶点采样不是三角碰撞、袜片边界人为截断；应停止扩 E4 探针、进入 E5/E6 独立衣物。本轮按审查要求逐项交付（详见 `docs/BODY-GT-E6-SOCK-SYSTEM.md`，证据 `docs/media/evidence/body-gt/e6/`）：

| 审查点 | 处理与实测 |
| --- | --- |
| 袜筒是圆筒、非完整袜（脚跟/脚背/脚底/袜尖缺失） | `e6_sock_system.py`：一条连续局部坐标系中心线（竖直段 → 1/4 圆弧脚跟转向 → Y 截面脚掌 → 袜尖端盖站，环心取每站身体截面质心）；参考档 74 站×56 段，单只 **16,576 三角**，水密，体积 483.8 cm³；`sock_ymin < foot_ymin`（端盖越过趾尖 4 mm，初版 3 mm 小圆盘不覆盖外侧脚趾，改为复用前站半径的平坦端盖） |
| 弦切靠整体抬升 | 改为**逐环局部间隙反馈**：6 轮，54/74 站按需抬升（最大 3.84 mm），静态稠密最小 **4.026 mm**，<3 mm 三角 0，精确三角穿插 0 / 自交 0 |
| 权重平滑 vs DQS 的归因 | 全袜 D4 姿态 4 组 + k 扫描：D0(DQS k0) 3.252 / D2(DQS k2) 1.561 / C0(LBS k0) 2.643 / LBS k2 0.878 / DQS k4 0.388 / LBS k4 −0.391 mm；经向拉伸 D2 0.934–1.304（C0 0.807–1.526）。平滑降经向拉伸但吃动态间隙，DQS 同 k 多 0.6–1.3 mm 间隙——两者分工明确 |
| 贴体与安全间隙是否互斥 | 新**姿态矫正**（顶点+边中点+面心 4 采样推挤、内外壁成对、扩散、回溯线搜索）：D2 → D2C **4.007 mm**、三角 0、自交 0、穿入 0、最大位移 4.0 mm、拉伸不变（13 轮） |
| 只看边长不够（经/纬/剪切/弯曲/壁厚） | `surf_metrics`：经 0.934–1.304、纬 0.444–1.643、剪切 1.52°/7.76°/28.06°（mean/p95/max）、面法线转角 58.1°/90°/177°、壁厚 2.00/2.32/11.02 mm（D4 最大变化 0.944 mm）、袜口在 `upperleg02.R` 局部漂移 1.14 mm（到骨 head 距离变化 0.35 mm）。注：法线转角不是二面角弯曲刚度 |
| E6-A 低面数/自适应拓扑 | 7 变体：7,520 / 4,864 / 3,224 三角 × uniform/adaptive。自适应使矫正前动态间隙 −1.05→+0.23 mm（mid）、−1.46→−0.75（low），纬向上限 1.80→1.52；**4,864 三角可拉回 4.01–4.02 mm、三角 0，但矫正带来 48 处自交**；**3,224 三角 uniform 失败（−4.65 mm）、adaptive 3.95 mm/120 自交**。结论：≤4,096 目标**未达成** |
| E6-C 姿态×体型扫描 + 盲测 + 精确检测 | 3 体型（weight 0.25/0.5/0.75）× 75 姿态（髋 0/30/60 × 膝 0/20/40/60/90 × 踝 −30/−15/0/15/30）= 225 粗扫 + 48 精确（10 盲测 + 6 风险/体型）。屈膝主导：flex 0 → 2.6–3.9 mm；20 → 0.35–0.7；40 → −3.2…−3.5；60 → −7.5…−7.9；90 → −15.2…−15.6；三体型 75 姿态均 45 个 <0、60 个 <2 mm。精确：13/16 有三角穿插、16/16 有自交。**矫正复验**：flex 0/20 拉回 4.00–4.03 mm（自交 5–119），flex 60/90 推挤 1 轮即放弃（−7.5/−15.2 mm、210–296 对穿插） |
| E6-D 真正接入 Blender | `e6_blender_sock.py`：E4 rest/pose 骨架 + 袜 Vertex Groups + Armature 修改器；Preserve Volume OFF vs NumPy LBS **0.001 mm**、ON vs NumPy DQS **0.0012 mm**、负控 DQS vs LBS 4.08 mm、身体 0.009 mm；柱面 per-loop UV 8,288 四边面 0 退化；Cycles 原生渲染 2 张 |
| 角色级联演示 | `e6_character_demo.py` + `e6_blender_character.py`：E4 素体 + JK 百褶裙（程序化 96×14、24 褶、白下摆）+ 双侧过膝袜 + 双侧靴筒（E5-D 管），Cycles 渲染全身/近景/背面 3 张（演示级，裙/靴筒未做验收） |
| 仍缺 | 膝后褶皱的根治（姿态自适应环分布/corrective skinning/碰撞投影）；≤4,096 三角达标且无自交；矫正折叠抑制；UV 重叠与各向异性；靴面/鞋底与完整靴；裙 `BodyClearance` 锚点硬编码统一；袜尖为平坦端盖而非脚趾拓扑 |
