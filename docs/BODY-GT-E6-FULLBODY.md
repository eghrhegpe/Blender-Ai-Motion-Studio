# 人体素体 E6 完整人体局部风格化 × E5 袜筒适配（实验记录）

[项目首页](../README.md) · [文档索引](INDEX.md) · [证据分区索引](index.d/evidence.md) · [E5 独立袜筒](BODY-GT-E5-INDEPENDENT-SOCK.md) · [E3 质量验收](BODY-GT-E3-QUALITY.md) · [Blender 网格编辑](BODY-GT-PROBE.md)

> **实验记录（2026-12-23）**：回应「不要再以单腿实验作为最终交付目标，直接做完整人体」。
> 在 Anny 完整四边面人体（13,718 顶点 / 13,710 四边面，104 骨骼，LBS）上只对 +X 右腿区域做 SDF 拟合；不切网格、不重切平面、不生成替身拓扑。
> 四问：①完整网格局部拟合能否消除截断环？②A 原始 ARAP / B 足部低 ARAP / C 语义预形变谁更好？③极端四边面与 Blender 原生蒙皮/细分是否经得起看？④同一个风格化完整人体能否直接穿上 E5 派生的袜筒？
> 原始证据：`docs/media/evidence/body-gt/e6_report.json`；脚本：`workbench/body-gt/e6_fullbody_stylized.py`、`e6_blender_native.py`、`e6_sock_render.py`、`e6_sock_blender.py`。未接入引擎/课程。

## 结论先行

1. **完整网格局部拟合可以工作，截断环问题在源头消失。** 全网格保持原拓扑：13,718 顶点 / 13,710 四边面、边界边 0、非流形边 0；A 方案只移动 1,710 个顶点（12.47%），**腿外最大位移 0 mm、z>0 最大位移 0 mm**；过渡带 z∈[−0.16, −0.03] 681 条边边长比 p05 `.969` / max `1.147`、最大位移 13.24 mm、顶面翻转 0。全网格自交 0、腿区翻转 0。E3 的 34 顶点阶梯环还在，但它现在是网格内部的一圈顶点（边长比 min `.970` / p05 `.972`、z 范围 55.6 mm、平面 RMS 12.43 mm），**不再是边界，不需要为了它做平面重切**。
2. **A/B/C 三方案里 A（原始 Anny + 全局 ARAP λ=1.1）仍最好。** B 把足部 ARAP 降到 0.2：翻转 8（7 severe），腿区极端四边面 42，SDF 均值反而从 1.176 升到 1.512 mm——直接放松 ARAP 确实会把折痕和极端面放回来。C 先按目标截面外接框预形变再拟合：预形变本身 0 翻转但 SDF 残差 `9.264 mm`，最终 `3 翻转（0 severe）`、SDF `1.605 mm`、腿区极端四边面 `18`，没有赢过 A。原因是中性 Anny 脚本来就接近目标尺寸（前掌 93.98 vs 94.02 mm、脚长 246.72 vs 246.69 mm、脚跟 65.17 vs 62.05 mm），A 的前掌变窄来自踝/小腿收窄沿 ARAP 的耦合；简单截面外接框预形变反而制造了截面形状误差。
3. **补齐了自交检测盲区，脚趾根部仍有真实局部折叠。** 新的极端四边面表（翘曲>90° / 长宽比>10 / 面积比<0.25 / 局部 s2<0.1）显示：A 腿区极端四边面 **11 个**（中性腿基线 4 个，新增 7 个；前掌 7、小腿 2、脚趾 2），最大翘曲 `141.79°`；B 为 42 个、最大翘曲 `175.73°`；C 为 `12` 个。Blender 原生 Armature（LBS）+ Subdivision level 1 下 Python 与 Blender 顶点最大差仅为膝 90° `0.0003 mm` / 组合 `0.0087 mm`；膝 90° 实体着色侧视没有红面、轮廓连续，但**脚趾根部有 2 个 >90° 翘曲的窄红四边面**（细分后部分被平滑，视觉与 SAT 都漏掉同一四边面内部折叠）。所以“0 翻转、0 自交”仍不足以保证无局部折叠，后续应把极端四边面作为硬门禁。
4. **同一个风格化完整人体能生成并静态穿上袜筒，但动态（屈膝）不合格。** 在 A 人体上生成 5,120 顶点 / 5,120 四边面 watertight 过膝袜筒（`surface_interp` 权重）：静态 0 穿插 / 0 自交 / 最差有符号间隙 `−1.129 mm`（无内部采样点）；膝 60° 60 穿插、膝 90° 178 穿插 + 80 自交（最差 `+1.954 mm`）、组合姿态 60 穿插。**静态适配通过，动态适配失败**——权重随人体表面插值，屈膝时袜筒在膝窝被压穿/起褶，不能按“已适配”交付。
5. **接入远端 E5-D 后：中性人体结论不能直接迁移；改用 LBS + 权重平滑 + 6.0mm 静态构建档后，四姿态全部通过三角级验收。** E5-D 派生袜筒（8,960v / 8,960q watertight）在 E6 人体上：DQS + smooth k4（4.0mm 档）膝 90° 穿入 `−10.73 mm`、346 对三角穿插（自交 0）；换 LBS + smooth k4、构建档提到 `6.0mm` 后 static `+6.022`、knee_60 `+1.032`、knee_90 `+0.203`、combo `+1.032` mm 最小间隙，**四姿态 0 穿插 / 0 自交**，最大边长拉伸 `1.682`（膝 90°）。这是首个在 E6 风格化腿上四姿态全过的袜筒配置；代价是静态间隙 6mm（比 4mm 设计档宽松 2mm），贴体度与视觉自然度见 §4.1 与拼图。

## 1. 完整网格局部拟合（无切割）

- 模型：`anny.Anny(local_changes="default", facial_actions="all", topology="anny-quads", rig="anny", skinning_method="lbs")`，默认 `bone_poses[0]` 即 E3 坐标系；+X 腿对应 `.L` 链 `upperleg01.L → lowerleg01.L → foot.L`（`sign_y=-1`）。
- 目标：沿用 E3 质量验收的 `template` 脚部模板 SDF + `styled_base`（`e3_report.json` 的 `styled_params`），对 `z<0` 的腿区采样；`Z_CUT=-0.05`；padding-free 全网格 ARAP 只作用在 `act=(leg_weight>0.002)&(z<0)` 的顶点/边上。
- 局部权重：`wl = Σ Wb[:, L_IDX]`（`.L` 的 leg/foot/toe 骨）；`z ≤ −0.13` 数据权重 1，`−0.13..−0.03` smoothstep 衰减到 0，`z ≥ −0.03` 数据权重 0；活动顶点再限制 `z<0`，所以 z≥0 顶点完全不动。
- 参考网格尺寸：目标模板 marching-cubes 输出 74,150 顶点 / 148,296 三角；拟合在完整人体上使用 1,635 个腿部顶点 / 1,617 四边面（与 E3 单腿子集一致），不重映射、不改顶点顺序。

**A 完整人体结果**（λ_ARAP=1.1，`foot_alpha=1.0`）：

| 指标 | 数值 |
| --- | --- |
| 全网格拓扑 | 13,718v / 13,710 quads / 27,420 edges；边界边 0；非流形边 0 |
| 移动顶点 | 1,710（12.47%）；腿外最大位移 **0.0 mm**；z>0 最大位移 **0.0 mm** |
| 过渡带 z∈[−0.16,−0.03] | 681 边；边长比 p05 `.969` / max `1.147`；最大位移 13.24 mm；顶面翻转 0 |
| 翻转（severe） | **0（0）**；shaft/foot/toes/forefoot/midfoot/heel 全 0 |
| SDF 表面残差 | mean **1.176 mm** / p95 3.914 mm / max 22.245 mm；≤2 mm 85.9% |
| 足部轮廓 IoU（前/侧） | `.9447 / .9027` |
| 旧 E3 截断环（内部环） | 34 顶点；周长比 `.9968`；z 范围 55.59 mm；平面 RMS 12.43 mm；边长比 min `.970` / p05 `.972` |
| 全网格自交 / 腿区自交 | **0 / 0** |
| 尺寸（目标 → A，mm） | 脚长 246.69 → 245.85；前掌宽 94.02 → 87.81（−6.21）；脚跟宽 62.05 → 58.20（−3.85）；足弓 zmin −861.99 → −861.20 |

读法：与 E3 单腿同任务（λ=1.0，0 翻转，残差 1.00 mm）相比，完整人体上 λ=1.1 得到 0 翻转、1.176 mm，略有回退但同量级；**没有截断边界、没有额外缝合/插值权重/三角面**。代价仍是前掌被 ARAP 拉窄 6.2 mm。旧阶梯环没被压平，但它已处于网格内部，不再承担缝合接口，因此本轮结论是：**完整人体路线不需要平面重切，先接受内部过渡环**。

## 2. A/B/C 三方案对照

| 方案 | 参考形态 / 正则 | ARAP λ / foot α | 翻转 (severe) | 腿 SDF mean/p95 (mm) | 足 IoU 前/侧 | 前掌 / 脚跟宽 (mm) | s2_min | 各向异性 p95 | 腿极端面 | 最大翘曲 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **A_arap11** | 原始 Anny；全局 ARAP | 1.1 / 1.0 | **0 (0)** | **1.176 / 3.914** | .9447 / .9027 | 87.81 / 58.20 | .2435 | 1.567 | **11** | 141.79° |
| B_foot02 | 原始 Anny；足部低 ARAP | 1.1 / 0.2 | 8 (7) | 1.512 / 4.806 | .9435 / .9079 | 89.56 / 57.65 | .0266 | 1.897 | 42 | 175.73° |
| C_predeform | 目标尺寸截面预形变；全局 ARAP | 1.1 / 1.0 | 3 (0) | 1.605 / 6.434 | 0.9472 / 0.9091 | 88.35 / 57.79 | 0.2122 | 1.750 | 18 | 168.75° |

- **B 足部低 ARAP 不可取**：前掌宽仅从 87.81 改善到 89.56（仍比目标窄 4.5 mm），脚跟变差（57.65），却新增 8 个翻转（前掌 7、趾 1）和 42 个极端面；s2_min `.2435 → .0266`、各向异性 p95 `1.57 → 1.90`，V 形折痕和零面积风险明显上升。没有“只放松权重”的免费午餐。
- **C 语义预形变首版未改善**：预形变按目标截面外接框缩放（profile 固定 8 个 z 层），预形变自身 0 翻转、`9.264 mm` SDF 残差、最大位移 `54.36 mm`，说明粗截面调整与模板形态仍有约 9 mm 级形状差异；随后 ARAP 拟合得到 `3 翻转（0 severe，前掌 2）`、SDF `1.605 mm`、前掌 `88.35`、脚跟 `57.79`、极端面 `18`（新增 `15`）、过渡带边长比 p05 `0.940` / max `1.247`、最大位移 `15.88 mm`。根因：中性脚本身尺寸已接近模板，A 的窄前掌/脚跟是踝-小腿收窄的 ARAP 耦合效应；截面外接框预形变改变了局部形状但没改变 ARAP 参考的“平滑偏好”，反而多了一次不可逆的粗形变。**“改变 ARAP 参考”方向没有错，但不能用外接框缩放**：下一版应把 E4 语义场用于目标足部自身的平滑预形变（按鞋楦/轮廓而非 bbox），或直接用模板足部点云做局部 LP 参考。
- 方案选择：`best=A_arap11`，后续 Blender 与袜筒都以 A 网格为输入。

## 3. 极端四边面补盲 + Blender 原生蒙皮/细分

**自交盲区**：`q.self_intersections` 排除共享顶点的三角形对，因此同一个四边面内部沿对角线折成 180°（两个三角面共享对角线顶点）不会被计入；这就是 A 能同时满足“0 翻转、全网格 0 自交”却存在最大翘曲 141.8° 四边面的原因。

**极端四边面定义**：`warp>90° | aspect_ratio>10 | area_ratio<0.25 | s2_quad<0.1`（翘曲为两三角面法向夹角；s2 为局部 Jacobian 最小奇异值）。腿区限定 `x>0.02 & z<0`；中性腿基线 4 个。

| 网格 | 腿区极端四边面 | 相对中性新增 | 分布 | 全局触发（warp>90 / aspect>10 / area<.25 / s2<.1） | 最大翘曲 / 最大长宽比 |
| --- | --- | --- | --- | --- | --- |
| A_arap11 | **11** | 7 | 前掌 7、小腿 2、脚趾 2 | 2 / 29 / 0 / 0 | 141.79° / 24.34 |
| B_foot02 | 42 | 39 | 前掌 33、中足 1、脚趾 7、大腿/其他 1 | 9 / 54 / 8 / 2 | 175.73° / 78.09 |
| C_predeform | 18 | 15 | 前掌 10、小腿 5、脚趾 3 | 4 / 34 / 0 / 0 | 168.75° / 25.23 |

**Blender 原生验证**（`e6_blender_native.py`）：从 Anny 的 104 根骨骼 `Q` 建 Armature，逐顶点按 4 骨权重建顶点组，`Armature` modifier（LBS）+ `Subdivision` level 1（评估后 54,848 顶点 / 54,840 多边形），Cycles CPU 渲染 7 张 900×700 图。
- Python `lbs_dense` vs Blender evaluated 顶点：knee 90° 最大差 **0.0003 mm**，combo 最大差 **0.0087 mm**。
- 视觉（下图）：完整人体 rest 中右小腿明显更粗、踝更细，风格化已整合进同一个连续人体；脚背/脚趾完整。膝 90°（无红）与 combo 侧视轮廓连续、无红极端面、无可见塌陷。
- 但足部实体着色显示：**脚趾根部 3–4 / 4–5 趾缝有窄红折叠四边面**（2 个翘曲 >90°），小腿前侧另有 1 个长宽比红条；细分后表面看起来平滑，但几何折叠仍在。结论：膝 90° 外观可以接受，**脚趾根部仍需修靶/局部拓扑处理**；不能拿“0 翻转 + 0 自交”当生产放行。

![E6 Blender 原生渲染证据：完整人体 rest、膝 90°、组合姿态、足部极端四边面与五趾特写](media/evidence/body-gt/e6_native_panel.webp)

## 4. 同一个风格化完整人体穿 E5 袜筒

- 袜筒：复用 E5 截面法向偏移（外 4.5mm / 内 2.5mm，NSEG=40，NRINGS=64，`OVER_KNEE_M=0.10`），在 A 网格上沿 +X 腿截面生成：5,120 顶点 / 5,120 四边面、watertight、体积 290.66 cm³、z 范围 `[-775.8, -296.2] mm`。权重用 E5 `transfer_weights(..., "surface_interp")`，以 `z_bottom=ankle_z+0.02`、`z_top=knee_z+0.10` 确定袜筒上下端。
- 姿态：`static`、`knee_60`（lowerleg01.L 60°）、`knee_90`（90°）、`combo_hip30_knee60_ankle20`（upperleg 30° + lowerleg 60° + foot 20°）。验收口径沿用 E5：全身体三角 vs 袜筒三角的 `e5.intersect_pairs`、袜筒自身三角 `e5.self_intersections`、46,080 个表面密集采样的有符号间隙（正=穿入）。E6 将间隙查询换成最近点+法向符号的等价实现（在静态姿与 E5 `trimesh.signed_distance` 逐位核对：均为最差 `−1.129 mm` / 0 个内部点），以避免折叠姿态下射线 `contains()` 超时；三角相交与自交仍用 E5 原函数。

| 姿态 | 袜筒-身体三角穿插 | 袜筒自交 | 最差有符号间隙 (mm) | 内部采样点 / 总数 | 判定 |
| --- | --- | --- | --- | --- | --- |
| static | **0** | **0** | **−1.129**（间隙） | 0 / 46,080 | 通过（静态可穿） |
| knee_60 | 60 | 0 | +1.353 | 20 / 46,080 | **失败**（膝部穿插） |
| knee_90 | 178 | 80 | +1.954 | 85 / 46,080 | **失败**（穿插+自交） |
| combo（髋30+膝60+踝20） | 60 | 0 | +1.353 | 20 / 46,080 | **失败**（与膝60相同膝窝位置） |

读法：袜筒腰带离体 4.35–4.41 mm，静态无内部点、最差间隙 1.13 mm，说明**同一风格化人体可以生成并静置穿上 E5 派生袜筒**；但屈膝 60° 起膝窝处袜筒权重跟人体皮肤一样弯折，把外侧厚度压进皮肤（1.35 mm 穿入、60 对三角相交），90° 进一步出现袜筒自交。combo 的髋 30°/踝 20° 不改变膝局部相对关系，所以与 knee_60 同值。**“能穿上”只成立于静态；动态适配需要单独处理袜筒在膝部的形变/权重或留出膝窝余量，不能直接宣称已适配。** 下一轮方向：袜筒不要直接复制人体 `surface_interp` 权重做刚体 LBS，改为膝部独立蒙皮（例如膝部加宽间隙场、按姿态重解局部偏移或引入布料/矫正形变）。注：rebase 上游同时带入 E5-D（Laplacian 权重平滑 + DQS）在 E5 中性人体上的动态达标报告；本轮 E6 袜筒仍用 `surface_interp` 基线，未接入 DQS，上述失败只针对 E6 当前基线，下一轮应直接用 E5-D 方案在风格化人体上复验。

![E6 风格化完整人体穿袜筒三姿态：静态、膝 90°、髋膝踝组合（橙色为袜筒）](media/evidence/body-gt/e6_sock_panel.webp)

### 4.1 接入远端 E5-D（DQS/Laplacian）与 LBS 对照

rebase 到上游 `cba2946` 后，按 `docs/BODY-GT-E5-INDEPENDENT-SOCK.md` §7.3–7.5 的 E5-D 方案（Laplacian 权重平滑 `k=4, λ=0.5` + DQS）在 E6 A 人体上复验。新袜筒由 `e6_sock_e5d.py` 生成：`e6.section_loop_plus` + 真 3D 最近点不动点的 `_true_offset_rings_plus`、`build_tube_plus`（2mm 壁厚、`nr=56`、`ns=80`，按目标静态间隙做 2 轮补正），8,960 顶点 / 8,960 四边面 watertight，z `[-775.8, -296.2] mm`。权重用 E5 `surface_interp` 后做 E5-D `smooth_weights(W,F,4,0.5)`；间隙口径改为 E5-D `clearance_stats`（每个三角 4 个内点，共 71,680 采样；**正=离体间隙，负=穿入**，与 §4 旧表符号相反），身体三角取近腿裁剪，自交用全部袜筒三角。

| 配置（静态构建档） | 蒙皮 / 权重 | static 最小间隙 / 穿插 / 自交 | knee_60 | knee_90 | combo（髋30+膝60+踝20） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| C0（4.0mm，313.94 cm³） | LBS + `surface_interp` k0 | +4.017 / 0 / 0 | −0.590 / 14 / 30 | −1.112 / 134 / 154 | −0.590 / 14 / 59 | 失败 |
| D4（4.0mm，313.94 cm³） | **DQS** + smooth k4 | +4.017 / 0 / 0 | −1.584 / 152 / 0 | **−10.732 / 346 / 0** | −1.584 / 152 / 0 | 失败（90° 灾难性穿入） |
| LBS k4（4.0mm） | LBS + smooth k4 | +4.017 / 0 / 0 | −0.352 / 48 / 0 | −1.068 / 66 / 0 | −0.352 / 48 / 0 | 失败（间隙不足） |
| LBS k4（5.5mm，323.66 cm³） | LBS + smooth k4 | +5.519 / 0 / 0 | +0.648 / 0 / 0 | −0.172 / 22 / 0 | +0.648 / 0 / 0 | knee90 差 0.17mm |
| **LBS k4（6.0mm，326.82 cm³）** | **LBS + smooth k4** | **+6.022 / 0 / 0** | **+1.032 / 0 / 0** | **+0.203 / 0 / 0** | **+1.032 / 0 / 0** | **四姿态通过** |

每格为 `min_clearance_mm / triangle_intersections_sock_body / sock_self_intersections`。边长拉伸（max/min，袜筒网格边）：LBS k4 4.0mm 膝 60 `1.502/0.400`、膝 90 `1.654/0.235`；5.5mm 膝 60 `1.517/0.409`、膝 90 `1.675/0.236`；6.0mm 膝 60 `1.522/0.420`、膝 90 `1.682/0.239`（膝 90 最小拉伸 0.239 是内膝压缩，未造成自交）。对比 C0 4.0mm 膝 60 `1.874/0.135`、膝 90 `2.248/0.235`：**权重平滑 k4 把最大拉伸从 2.25 压到 1.65–1.68，并消除全部袜筒自交；真正的瓶颈从“自交/拉伸”变成“静态构建间隙不够”。**

关键判断：

- **E5-D 的 DQS 结论不能直接迁移到 E6 风格化腿。** 上游 E5-D 只在膝 40° 以内的 30/40/20 组合验证（中性人体动态 3.02mm）；E6 要求膝 60°/90°，同一套 DQS+smooth k4 在 60° 已穿入 1.58mm，90° 穿入 10.73mm、346 对交叉——DQS 把相邻骨骼旋转混合后在大屈曲角下失去体积/折入，比 LBS 更差（自交仍为 0，说明平滑本身有效，问题在 DQS）。未单骨 sweep 定位根因，先记作负结果。
- **LBS + smooth k4 是当前可用配置。** 4.0mm 档失败只差间隙；5.5mm 档 knee60 与 combo 已通过、knee90 差 0.172mm/22 对交叉；6.0mm 档四姿态全过（最紧是 knee_90 +0.203mm）。monotonic：4.0→5.5→6.0 的 knee90 最小间隙 −1.068→−0.172→+0.203，未出现新的自交（始终 0），拉伸略增但可控。
- **代价与边界**：6.0mm 静态间隙使袜筒比原设计 4mm 宽松 2mm（体积 313.94→326.82 cm³），静态外观更像宽松过膝袜而非紧贴压缩袜；膝 90° 最大拉伸 1.682、最小 0.239，内膝有压缩褶皱但无自交/穿插。仍只验证了 4 个离散姿态（不是连续帧/动画），且只验 E6 A 人体右腿。
- 复现：`e6_sock_e5d.py` → `out/e6/sock_e5d_report.json`（C0/D4）；`e6_sock_lbs_k4.py --target-mm 6.0 --k 4` → `out/e6/sock_e5d_lbs_target6.0_report.json`；Blender 图 `e6_sock_e5d_blender.py`（D4/C0 失败基线）与 `e6_sock_lbs_blender.py`（LBS k4 通过版 5 图）。归档：`docs/media/evidence/body-gt/sock_e5d_report.json`、`sock_e5d_lbs_k4.json`、`sock_e5d_lbs_target5.5_report.json`、`sock_e5d_lbs_target6.0_report.json`。

![E6-D 袜筒对比：上排 LBS+smooth k4 6.0mm 四姿态通过；下排 4.0mm 基线（D4 static、C0 knee90 白色皮肤穿出、D4 knee90 膝部穿插、D4 combo）](media/evidence/body-gt/e6_sock_e5d_panel.webp)

## 5. 复现

仓库根目录：

```bash
# 1) 完整 E6：A/B/C 拟合 + 极端面 + Blender 原生 7 图 + 4 姿态袜筒（约 150s；含 OOM 规避后的最近点间隙）
python3 workbench/body-gt/e6_fullbody_stylized.py --out workbench/body-gt/out/e6
# 可选：跳过 Blender / 跳过袜筒（快速拟合对照约 80s）
python3 workbench/body-gt/e6_fullbody_stylized.py --out workbench/body-gt/out/e6 --skip-blender --skip-sock
# 2) 袜筒三姿态渲染（依赖上一步的 out/e6/e6_best_body_v.npy；调用 e6_sock_blender.py）
python3 workbench/body-gt/e6_sock_render.py

# 2b) E6-D 袜筒对照（依赖 out/e6/e6_best_body_v.npy）
#   D4(DQS)/C0(LBS) 4.0mm 报告；LBS+smooth k4 通过版（默认 6.0mm；可选 --target-mm 5.5）
python3 workbench/body-gt/e6_sock_e5d.py --out workbench/body-gt/out/e6
python3 workbench/body-gt/e6_sock_lbs_k4.py --target-mm 6.0 --k 4
#   Blender 渲染：D4/C0 失败基线 4 图 + LBS k4 通过版 5 图
blender -b --python workbench/body-gt/e6_sock_e5d_blender.py -- workbench/body-gt/out/e6
blender -b --python workbench/body-gt/e6_sock_lbs_blender.py -- \
  workbench/body-gt/out/e6 e6_sock_lbs_target6.0 e6_sock_lbs60

# 3) 归档报告与回归测试
python3 -m unittest tests.test_body_e6_report tests.test_docs tests.test_body_metrics \
  tests.test_body_sdf tests.test_body_sdf_boundary tests.test_run_tests tests.test_repo_layout
```

- Blender 路径：`MOTION_STUDIO_BLENDER` 优先，否则 `/home/user/blender-5.2.5-linux-x64/blender`（Blender 5.2.5 LTS）。
- 产物：`workbench/body-gt/out/e6/fullbody_report.json`、`e6_best_body_v.npy`、`e6_blender_report.json`、`e6_native_*.png`、`e6_sock_*.png`；归档：`docs/media/evidence/body-gt/e6_report.json`、`e6_native_panel.webp`、`e6_sock_panel.webp`。
- 注意：当前 `e6_fullbody_stylized.py` 的 `predeform_semantic` 上端 smoothstep 已在重跑前修正（自变量方向错误曾把躯干顶点带动 18.48 mm）；归档报告为修正后版本，A 不受影响。若只复现静态袜筒，`e6_sock_render.py` 约需 20 s。

## 6. 未解决风险

1. **脚趾根部内部折叠**：A 仍有 2 个翘曲 >90° 四边面（3–4 / 4–5 趾缝），SAT 不计同四边面内部折叠；需要局部靶面重采样/修形或接受“细分后外观可读”，但生产验收应加极端面硬门禁。
2. **前掌/脚跟仍偏窄**：A 前掌 −6.21 mm、脚跟 −3.85 mm；C 的截面预形变未解决，下一版需换成真正的平滑语义预形变或局部参考形变，而非 bbox 缩放。
3. **袜筒动态已找到可用档，但不是设计档贴体度**：6.0mm 静态构建档 + LBS + 权重平滑 k4 四姿态通过；代价是比 4mm 设计档宽松 2mm，且 DQS 在膝 60°/90° 失效的根因未做单骨 sweep；未做连续帧/动画与衣物自交（中间帧）验收；换人体比例或袜长需重新扫档。
3b. **E5-D 对照的适用范围**：上游 E5-D 的中性人体动态结论（30/40/20，DQS）不能外推到 E6 风格化腿的 60°/90°；E6-D 通过配置是 LBS 而非 DQS，二者不可混称“已接入 E5-D DQS”。
4. **完整人体只完成右腿风格化**：其余身体仍为中性 Anny；左右腿对称风格化、骨盆过渡美化、鞋/衣适配均未做。
5. **度量边界**：间隙值已与 E5 静态核对等价，但仅静态单点验证；Blender 视觉为单相机、20 samples，未做多视角/动画帧序列验收；未跑全量 `run_tests.py` 浏览器/引擎课程测试（只跑文档与人体相关单测）。