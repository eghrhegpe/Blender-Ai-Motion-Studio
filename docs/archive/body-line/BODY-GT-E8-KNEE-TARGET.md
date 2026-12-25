# 人体素体 E8 膝部目标形态 × 成熟生态 / 原生目标雕刻 / 袜筒变量隔离

[项目首页](../../../README.md) · [文档索引](../../INDEX.md) · [证据分区索引](../../index.d/evidence.md) · [E7 膝部变形](BODY-GT-E7-KNEE.md) · [E6 完整人体](BODY-GT-E6-FULLBODY.md)

> **2026-12-23 E8**：E7 修正了屈膝方向（world X `+deg` = 屈膝），但 90°/120° 仍没有视觉合理的目标形态。本轮按用户要求，先研究**正确屈膝下的人体目标形态**，不再盲扫 PSD / 辅助骨 / Corrective Smooth 参数；同时把袜筒失败拆成皮肤间隙、袜子厚度、变形方式三个变量。不新增引擎、DSL 或治理框架，允许复用成熟人体资产。
>
> 原始证据：`docs/media/evidence/body-gt/e8_mpfb_panel.jpg`、`e8_target_panel.jpg`、`e8_hero_panel.jpg`、`e8_sock_variables.png`、`e8_flexion.webp`、`e8_mpfb_report.json`、`e8_target_sculpt_report.json`、`e8_target_eval_report.json`、`e8_sock_sweep_report.json`、`e8_sock_sd_report.json`、`e8_hero_report.json`。打开式场景：`workbench/body-gt/out/e8/e8_hero.blend`。

## 1. 结论先行

1. **成熟人体生态：MPFB 2.0.18 可无头实际运行，但默认人体骨架不自带可复用的膝部姿态修正 shape key。** 实测 `mpfb.create_human()` + `mpfb.add_standard_rig()` 得到 19,158 顶点 / 137 骨骼 / 11 个 shape keys（主要是人脸与性别/体型类）；`mpfb.add_corrective_smooth()` 只创建原生 Corrective Smooth 修改器（可配 `mhmask-no-smooth` 反向顶点组），不是保存好的深屈膝修正目标。正确 `+90°/+120°` 下，MPFB 默认标准骨架的膝前仍是胶囊折点；打开原生 CS（factor .5, iterations 5）只略微抹平，仍不能当作 120° 美术目标。
2. **Blender 原生目标：把 Corrective Smooth 限制在“膝前 + 外侧”顶点组，可以做出一个可编辑、连续屈膝的 120° 修正目标，但只是工程可用起点，不是美术级解剖参考。** 选用 T2（factor .9, iterations 10；膝前/外侧 mask 约 100–140 个顶点权重>0.001（T1 99 / T2 141；局部化到膝部））：90° 膝部 `s2_min` **.066 → .191**、外膝 `s1_max` **2.352 → 1.581**；105° `s1_max` 2.491 → 1.691；120° `s1_max` **2.594 → 1.824**，但 90° `s2_p05` .397→.358、120° `s2_min` .172→.081（膝窝天然强压缩，不能只看 `s2_min`）。肉眼可见膝前轮廓略变圆，但膝窝折线仍硬。
3. **已交付可编辑样本：** `e8_hero.blend` 含 `E8_Knee120_T2` shape key、`Armature` 屈膝 Action（1–49 帧，24fps，0→120→0）和 `gap2_wall2` 袜筒的 Surface Deform 绑定。第 25 帧 `E8_Knee120_T2 = 1.0`，脚骨明显向后上方；第 1/49 帧回 0°。
4. **袜筒间隙 / 厚度 / 变形方式的归因已分开：**
   - **间隙主要决定身体穿插出现得早或晚**：LBS 下 gap 0.5mm 在 30° 已穿入（−0.25mm，44 对三角相交）；gap 1/2mm 在 60° 穿入（−1.18 / −0.395mm）；gap 4/6mm 在 60° 仍为正间隙（+0.786 / +1.842mm，0 相交）——**但所有间隙到 90° 都同时失败**（自交 248–511 对，间隙 0.5/6mm 分别为 −2.277/−5.191mm）。6mm 只是压力测试，不是贴身长袜默认。
   - **厚度不是内侧间隙的主因**：gap=2mm 固定时，wall 0.5/1/2/4mm 的 60° 最小间隙同为 −0.395mm；厚度变大主要在 90°/120° 放大穿入（wall4 −4.397/−6.898 vs wall2 −2.86/−4.909），并改变相交三角对数。
   - **变形方式是独立的失败源**：同一 `gap2_wall1`，Surface Deform 在 60° 把最小间隙从 LBS 的 −0.395 提到 **+1.014mm**、身体相交 38→0，但袜筒自交从 **0 → 125 对**；90° SD 穿入 −4.349mm / 自交 672，反比 LBS（−2.449 / 302）更差。SD 下厚度也变敏感：wall4 在 60° 最小边长拉伸 **0.072**（wall2 0.219），125→113 自交。**人体系好并不自动把袜筒变好；SD 只是把失败模式从“穿体”提前到“自折叠”。**
5. **当前可用的最稳妥结论：** 60° 以内，选 gap≥4mm 或 SD + 2mm 可做到无身体穿插；但 **90°/120° 的袜筒自交不是靠加间隙能解决的**，需要袜筒自身的膝部修正形态 / 局部折叠或接触求解。人体目标形态 T2 可作为下一轮袜筒修正的附着基线，但先要解决深屈膝袜筒压缩折叠。

## 2. 路线 A：成熟人体生态（MPFB / MakeHuman / SMPL）

![MPFB 2.0.18 正确屈膝对照：rest、错误 −90° 过伸、正确 +90°/+120° LBS、原生 Corrective Smooth +90°/+120°](../../media/evidence/body-gt/e8_mpfb_panel.jpg)

- 本机 Blender 5.2.5 + 用户配置中的 MPFB 2.0.18；必须用普通 `blender -b`（不加 `--factory-startup`）才能加载插件。
- 实测 `mpfb.create_human()`：Human 19,158 顶点 / 18,486 面；`mpfb.add_standard_rig()`：137 骨骼。骨架默认修改器 `Armature` + `MASK Hide helpers`，有 11 个 shape keys。
- 姿态方向在本机 MPFB 坐标中重新由趾/踝方向推导：`mpfb_old_-90` 踝 `y=-0.4426m`（向前，过伸）；`mpfb_flex_+90` 踝 `y=+0.3679m`、`+120` `y=+0.3062m`（向后，正确屈膝）。
- 检查 `/home/user/sockboots-data/r-screen/repos/mpfb2`：与膝部修正最相关的是 `src/mpfb/ui/operations/basemeshops/operators/addcorrectivesmooth.py`（加 `CORRECTIVE_SMOOTH` 修改器，可读取 `mhmask-no-smooth` 组作为 mask、有 shape keys 时 `rest_source="BIND"`）；`proxy_corrective.json` 是辅助几何 metadata，不是姿态修正 shape。**未发现默认人体自带 90°/120° knee pose corrective blend shapes。**
- 官方发布 / 生态资料：[MakeHuman Community releases（MPFB 2.0.18）](https://static.makehumancommunity.org/#2025-09-22-mpfb-2011-has-been-released)、[MPFB2 介绍](https://forest.watch.impress.co.jp/docs/serial/blenderwthing/1522808.html)。
- **SMPL 参考（未下载资产）**：官方论文 [SMPL 2015](https://virtualhumans.mpi-inf.mpg.de/papers/SMPL15/SMPL15.pdf) 的 pose blend shape 为
  \[
  t_{P,i}=t_i+\sum_m \beta_m s_{m,i}+\sum_{n=1}^{9K}\big(R_n(\theta)-R_n(\theta^*)\big)p_{n,i}
  \]
  K=23 关节，207 个 pose blendshape 基（23×9）；[SMPL Unity 指南](https://files.is.tue.mpg.de/nmahmood/smpl_website/How-to_SMPLinUnity.pdf) 提到正负拆分后 414 个 corrective pose blendshapes，依赖 LBS + 姿态更新。它是“保存/插值正确姿态 delta”的成熟数学，不是免费资产；SMPL 需注册且非商业限制，本轮未下载/未引入。
- 专业绑定参考：[Blender Manual: Driver Workflow Examples](https://docs.blender.org/manual/en/4.4/animation/drivers/workflow_examples.html)（编辑姿态下用 armature cage 雕刻 corrective shape key，再用 driver 驱动）、[Corrective Shape Keys 插件](https://docs.blender.org/manual/en/4.1/addons/animation/corrective_shape_keys.html)、[Blender Studio Pose Shape Keys](https://studio.blender.org/tools/addons/pose_shape_keys)。共同结论：**这些工具保存和插值目标形态，不会自动发现正确形态；先有好目标才谈 PSD。**

## 3. 路线 B：Blender 原生 120° 目标形态（T2，可编辑）

![E8 120° 目标雕刻对照：Base E6 LBS、T1/T2/T3 三种受限 Corrective Smooth mask](../../media/evidence/body-gt/e8_target_panel.jpg)

实现：`workbench/body-gt/e8_target_sculpt.py` 在 E6 人体 rest mesh 上定义膝前/外侧权重（`zf * yf * xf`：`|z-kz|<0.115` 垂直窗、`y` 仅前半、`x` 仅外侧），用 Blender 原生 `CORRECTIVE_SMOOTH` 修改器 + `vertex_group="knee_sculpt"`、`ORCO` rest、`SIMPLE` 平滑；T2 = factor 0.9 / 10 iterations（posed 最大位移 30.17mm，rest-space delta 最大 56.84mm）。120° 评估后，用 Blender 姿态矩阵的 inverse LBS 公式 `M=Σ W_b T_b; D=solve(M, target−LBS)` 存回 rest-space delta，再以 shape key `E8_Knee120_T2` 按 `smoothstep(clamp(deg/120))` 驱动连续屈膝。

| 方案 | 90° s2_min / s2_p05 / s1_max / s2<0.3 | 105° s2_min / s1_max | 120° s2_min / s2_p05 / s1_max / s2<0.3 |
| --- | --- | --- | --- |
| Base E6 LBS | .066 / .397 / 2.352 / .021 | .079 / 2.491 | .172 / .316 / 2.594 / .042 |
| T1 CS f.6 i6（前/外窄 mask） | .062 / .396 / 2.255 / .021 | .083 / 2.390 | .176 / .310 / 2.500 / .045 |
| **T2 CS f.9 i10（选用）** | **.191 / .358 / 1.581 / .024** | **.087 / 1.691** | **.081 / .314 / 1.824 / .045** |
| T3 CS f.4 i4 scale3 | .109 / .398 / 2.069 / .024 | .040 / 2.198 | .159 / .318 / 2.324 / .042 |

- 读取：T2 在 60°/90° 明显降低外膝最大拉伸（`s1_max` 1.979→1.424、2.352→1.581）并抬高 90° `s2_min`（.066→.191），但 90°/120° `s2_p05` 略降、120° `s2_min` 降到 .081；120° 膝窝深折被平滑后局部压缩更集中，属于膝窝允许压缩的区间，需要结合视觉判断，不能当硬失败。
- **T2 是工程起点而非美术终稿**：当前 mask 只按膝前/外侧几何位置定义，没有髌骨滑动、股骨-胫骨滚动或软组织接触模型；下一步若要达到成熟角色水平，需要美术 sculpt 参考或更系统的姿态空间 shape 库。
- 连续样本：`workbench/body-gt/out/e8/e8_hero.blend`；Action 1–49 帧（24fps），第 25 帧 120°、`E8_Knee120_T2=1.0`，第 1/49 帧 0°、值为 0。动画预览见 `docs/media/evidence/body-gt/e8_flexion.webp`（0→120→0，25 帧）。

## 4. 路线 C：袜筒变量隔离（间隙 / 厚度 / 变形方式）

固定 E6 人体 + 正确屈膝 0/30/60/90/120°，E5-D 袜筒构建器，`build_tube_plus(gap, wall)`：`gap` 是内壁到皮肤间隙、`wall` 是袜筒壁厚；每个配置只改一个变量。几何口径与 E5/E6/E7 一致：每三角 4 点间隙（正=离体、负=穿入）、三角-三角身体相交、自交（共享顶点不算）、边长最大/最小拉伸。

![E8 袜筒变量曲线：左为最小间隙（mm），右为袜筒自交三角对数；彩色=LBS gap 0.5–6mm，白色虚线=Surface Deform gap 2mm](../../media/evidence/body-gt/e8_sock_variables.png)

### 4.1 LBS 权重蒙皮：gap 扫描（wall 固定 2mm）

| gap / wall | 30° 间隙 / 身体交 / 自交 | 60° | 90° | 120° |
| --- | --- | --- | --- | --- |
| 0.5 / 2mm | **−0.25** / 44 / 0 | −1.532 / 374 / 0 | −2.277 / 948 / 248 | −3.461 / 1654 / 837 |
| 1 / 2mm | +0.189 / 0 / 0 | **−1.18** / 188 / 0 | −2.452 / 770 / 260 | −3.910 / 1440 / 843 |
| 2 / 2mm | +1.164 / 0 / 0 | **−0.395** / 38 / 0 | −2.860 / 504 / 303 | −4.909 / 1098 / 856 |
| 4 / 2mm | +3.041 / 0 / 0 | +0.786 / 0 / 0 | −4.397 / 350 / 419 | −6.898 / 808 / 844 |
| 6 / 2mm | +4.929 / 0 / 0 | +1.842 / 0 / 0 | −5.191 / 310 / 511 | −8.907 / 700 / 844 |

（格式：最小间隙 mm / 身体-袜相交三角对 / 袜筒自交三角对；完整含 `min_edge_stretch` 等字段见 `e8_sock_sweep_report.json`。）

### 4.2 LBS：厚度扫描（gap 固定 2mm）

| wall / gap | 30° | 60° | 90° | 120° |
| --- | --- | --- | --- | --- |
| 0.5 / 2mm | +1.164 / 0 / 0 | −0.395 / 56 / 0 | −2.268 / 604 / 309 | −3.453 / 1248 / 876 |
| 1 / 2mm | +1.164 / 0 / 0 | −0.395 / 38 / 0 | −2.449 / 552 / 302 | −3.901 / 1188 / 864 |
| 2 / 2mm | +1.164 / 0 / 0 | −0.395 / 38 / 0 | −2.860 / 504 / 303 | −4.909 / 1098 / 856 |
| 4 / 2mm | +1.164 / 0 / 0 | −0.395 / 38 / 0 | −4.397 / 486 / 340 | −6.898 / 1010 / 826 |

- 60° 最小间隙完全由 gap 决定（都是 −0.395mm），wall 只轻微改变相交三角对数（0.5mm 壁 56 对 vs 其余 38 对）；90°/120° 壁越厚，穿入越深（wall4 −4.397 vs wall2 −2.860、−6.898 vs −4.909）。这符合法向偏移曲率直觉 `J_d=(1-dκ1)(1-dκ2)`：厚壁在外表面被压缩，但**内表面的自折叠是另一个问题**。

### 4.3 Surface Deform（Blender 原生）对照

同一批 rest 袜筒绑定到 E6 人体（E6 数据 armature + 权重，rest 绑定 `is_bound=True`，无袜筒 Armature 权重），导出评估顶点后用同一几何口径检查：

| 配置 | 30° 间隙 / 身体交 / 自交 | 60° | 90° | 120° |
| --- | --- | --- | --- | --- |
| SD gap0.5 / wall2 | +0.439 / 0 / 0 | −0.400 / 54 / 30 | −3.979 / 586 / 628 | −3.733 / 984 / 818 |
| SD gap2 / wall1 | +1.859 / 0 / 0 | **+1.014** / 0 / **125** | −4.349 / 458 / 672 | −4.225 / 732 / 858 |
| SD gap2 / wall2 | +1.859 / 0 / 0 | **+1.014** / 0 / **116** | −4.930 / 438 / 662 | −5.552 / 730 / 822 |
| SD gap2 / wall4 | +1.859 / 0 / 0 | **+1.014** / 0 / **113**（min stretch .072） | −6.928 / 442 / 690 | −7.066 / 720 / 799 |

- 对比 LBS gap2_wall1：60° SD 间隙 +1.014（LBS −0.395）且 0 身体相交（LBS 38），但自交 125（LBS 0）；90° SD −4.349 / 458 / 672，比 LBS −2.449 / 552 / 302 更差。**Surface Deform 不是“更干净的蒙皮”，它把外层保持得离体表更远，同时把内层折叠成自交。**
- 对比 SD gap2_wall1 vs wall4：60° 最小间隙相同 +1.014，但 wall4 最小边长拉伸仅 **0.072**（wall2 0.219），自交 113 vs 125；厚壁在 SD 下被压得更薄/折得更碎。厚度是独立于 gap 的变量，主要影响高屈曲下的壁内应变与自折叠。

### 4.4 E8 hero：T2 目标人体 + gap2_wall2 SD 袜筒

| 角度 | 最小间隙 mm | 身体-袜相交 | 袜自交 | 最大/最小边长拉伸 |
| --- | --- | --- | --- | --- |
| 0 | +2.021 | 0 | 0 | 1.000 / 1.000 |
| 30 | +1.865 | 0 | 0 | 1.350 / 0.597 |
| 60 | +0.842 | 0 | **116** | 1.505 / 0.233 |
| 90 | **−4.930** | **432** | **650** | 1.538 / 0.062 |
| 120 | **−5.346** | **694** | **834** | 1.705 / 0.136 |

![E8 hero 多角度对照：T2 目标人体与 gap2_wall2 SurfaceDeform 袜筒，90°/120° side 与 inner；上方人体、下方袜筒](../../media/evidence/body-gt/e8_hero_panel.jpg)

- 与 4.3 的 gap2_wall2 SD 无目标人体（60° +1.014mm / 0 身体交 / 116 自交）相比，T2 目标在 30° 略提高间隙（1.859→1.865）、60° 略降低间隙（1.014→0.842）但自交同为 116，90°/120° 仍同量级失败。说明**改变人体目标不会自动消除袜筒压缩自交**；袜筒需要自己的膝部目标/折叠结构，而不是继续加 gap。

## 5. 学到什么 / 未解决风险

**真正学到的：**
- 成熟生态首先提供的是**修改器/权重工具**（MPFB `add_corrective_smooth`、mask 组），默认资产不等于带姿势修正的成品；SMPL 类姿态 blendshape 是方法参考，资产有许可门槛。
- 先拿到“正确姿态下的目标形态”，再存入 shape key/PSD 才是可验证路径；E8 的 T2 是受限 CS 得到的工程起点，能改善外膝拉伸但未达到美术级膝窝褶皱/髌骨滑动。
- 袜筒失败必须拆变量：gap 决定低角度穿体；wall 影响高角度穿入和 SD 下壁内应变；SD vs LBS 改变失败模式（穿体 vs 自折叠）。单一“6mm 仍失败”不能归因于间隙不足。

**未解决风险（如实记录）：**
- T2 目标只在一个固定 Anny 姿势（world X）上验证；长期应使用人体局部解剖坐标/骨架局部轴，避免整体旋转或摆髋后失效（E7 已指出，本轮用户明确暂不重构）。
- 未做真正美术 sculpt 的 120° 目标；Blender `sculpt` 笔刷直接在无头环境注入复杂，先用受限 CS 作为可复现起点，需后续引入美术参考或 SMPL/MPFB 外部修正资产（注意许可）。
- 90°/120° 袜筒仍失败；可行后续：袜筒专用膝部 shape key（像 E7 PSD 一样逆蒙皮存目标折叠）、局部接触/ARAP、只在膝窝区域分片/褶皱结构。本轮未新增引擎/DSL。
- SMPL 资产未下载；MPFB 默认人体是 CC0/GPL 工具链，具体导出资产许可需再确认。E6-D 旧膝部袜筒表已作废，未重跑。
- 本轮三路实验由主会话顺序/受控并行完成，未拆独立子代理；并发 4 个 Python 几何检查在 8GB 内存下曾触发 OOM，已改为受控并发并增量保存。

## 6. 复现

```bash
cd /home/user/motion-studio-body-gt
# A) MPFB 2.0.18 无头生成 + 正确屈膝渲染（约 30s；普通 -b 不加 --factory-startup）
/home/user/blender-5.2.5-linux-x64/blender -b --python workbench/body-gt/e8_mpfb_knee.py
# B) Blender 原生受限 Corrective Smooth 120° 目标 + 逆蒙皮 delta + 4 变体渲染
/home/user/blender-5.2.5-linux-x64/blender -b --python workbench/body-gt/e8_target_sculpt.py
python3 workbench/body-gt/e8_target_eval.py
# C) 袜筒 gap/thickness LBS 扫描（8 配置；单进程约 6min；可用 E8_SOCK_SELECT=2,5 选配置）
python3 workbench/body-gt/e8_sock_sweep.py
python3 workbench/body-gt/e8_sock_merge.py
# D) SurfaceDeform 对照（绑定评估 + 同口径几何检查；先确认 e8_sock_builds.npz 已 merge）
/home/user/blender-5.2.5-linux-x64/blender -b --python workbench/body-gt/e8_sock_sd_blender.py -- workbench/body-gt/out/e8
E8_SD_TAG=gap2_wall2 python3 workbench/body-gt/e8_sock_sd_check.py
# E) hero 样本（T2 + gap2_wall2 SD + 49 帧 Action + 25 帧动画）
/home/user/blender-5.2.5-linux-x64/blender -b --python workbench/body-gt/e8_hero_blender.py -- workbench/body-gt/out/e8 gap2_wall2 anim
python3 workbench/body-gt/e8_hero_check.py
python3 workbench/body-gt/e8_panels.py
```

产物：`workbench/body-gt/out/e8/`（`e8_hero.blend`、`e8_target_keys.npz`、`e8_sock_builds.npz`、`e8_sock_sd_eval.npz`、`e8_hero_eval.npz`、各报告 JSON、渲染 PNG/JPG、`e8_flexion.mp4`）；证据归档 `docs/media/evidence/body-gt/e8_*`；测试 `tests/test_body_e8_report.py`。
