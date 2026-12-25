# 人体素体 E7 膝部变形质量：姿态方向审计 × 原始 Anny / LBS / DQS / Corrective Smooth / 辅助骨 / PSD

[项目首页](../../../README.md) · [文档索引](../../INDEX.md) · [证据分区索引](../../index.d/evidence.md) · [E6 完整人体](BODY-GT-E6-FULLBODY.md) · [E5 独立袜筒](BODY-GT-E5-INDEPENDENT-SOCK.md)

> **2026-12-23 姿态方向修正（重要）**：上一版 E7 把 `lowerleg01.L` 写死为 world X `-angle`，但本 Anny source frame 的前向是 `-Y`（左腿脚趾 `toe_y - ankle_y = -0.1466 m`），`-angle` 实际把小腿转向前方，即**过伸/反屈**，不是屈膝。经 Anny 原生 `local-bone` 接口独立核对：局部 X `+90°` 使踝关节向后方 `dy=+0.3733 m`（解剖屈膝），`-90°` 使踝向前方 `dy=-0.4293 m`（过伸）。现在 E7 全部脚本改为按脚趾方向自动推导 `FLEX_SIGN=+1` 并使用 world X `+deg`。
>
> **影响范围**：上一版 E7 的 6 变体指标、PSD 双键、hero 与袜筒 SurfaceDeform 结果全部作废；`e6_sock_*` 的 `knee_60/knee_90/combo` 用 `build_pose(..., SIGN_Y*angle)` 同样是 world X `-angle`（过伸），其膝部袜筒结果也作废（rest/static 不受影响）。本页与 `docs/media/evidence/body-gt/e7_*` 已全部替换为**正确屈膝方向**下的重跑结果。DQS/LBS 实现一致性 oracle 仍然有效。
>
> 原始证据：`docs/media/evidence/body-gt/e7_pose_direction_panel.webp`、`e7_pose_audit_native.json`、`e7_pose_audit_report.json`、`e7_knee_report.json`、`e7_psd_report.json`、`e7_hero_report.json`、`e7_knee_panel.webp`、`e7_hero_panel.webp`、`e7_flexion.webp`。脚本：`workbench/body-gt/e7_pose_audit_native.py`、`e7_pose_audit_blender.py`、`e7_knee_blender.py`、`e7_knee_analyze.py`、`e7_psd_build.py`、`e7_hero_blender.py`、`e7_hero_check.py`、`e7_panels.py`。未接入引擎/课程。

## 1. 先确认是在正确地屈膝：全身侧视 + 原生 Anny φ 对照

![E7 姿态方向审计：Anny 原生 local-bone 与 Blender FK 的 ±90° 全身侧视，叠加髋/膝/踝/趾骨与髌骨/膝窝地标](../../media/evidence/body-gt/e7_pose_direction_panel.webp)

- 相机在 `+X` 侧视，画面左 = 前方（`-Y`），右 = 后方（`+Y`）；标记：髋蓝、膝红、踝绿、趾黄、髌骨前表面紫红、膝窝后表面青。
- Anny 原生 `pose_parameterization="local-bone"`：局部 X `+90°` 踝向后（`dy +0.3733 m, dz +0.4275 m`）= **正确屈膝**；局部 X `-90°` 踝向前（`dy -0.4293 m, dz +0.3715 m`）= **过伸**。
- Blender FK：world X `+90°` 踝向后（`dy +0.3996 m`）= 正确屈膝；world X `-90°`（旧 E7）= 过伸。两者与 Anny 原生符号方向一致；数值差异来自 Blender 骨 roll/tail 的局部轴求解，平均约 2.9 mm、最大约 50–60 mm（仅端点/表面差异，不影响方向判定）。
- 左右腿骨骼：`lowerleg01.L` 父级 `upperleg02.L`，`upperleg02.L` 父级 `upperleg01.L`；`foot.L` 父级 `lowerleg02.L`。旧脚本局部骨轴并没有选错骨头，错的是**世界 X 旋转符号**（硬编码 `-`，未按脚趾前向校正）。

## 2. 结论先行（正确屈膝重跑）

1. **A 原始 Anny vs E6：橡胶管/尖角仍是原始绑定在大屈曲下的局限，不是 E6 拟合单独制造的。** 正确屈膝 90° 时原始 Anny LBS 与 E6 LBS 的膝部 `s2_min` 为 `0.059 / 0.066`，120° 为 `0.131 / 0.172`（E6 120° 反而略好）；两者 90° `s2<0.3` 占比 `0.024 / 0.021`。旧版“原始 Anny 更差”方向一致，但具体数值已全部变化。
2. **DQS 实现核对仍成立：** Blender 原生 Preserve Volume vs numpy `e5d.dqs` 在正确屈膝 90° 最大差 **0.0003 mm**，LBS 原生 vs 自实现 **0.0004 mm**；排除实现 bug。正确屈膝下 DQS 在 90° 把 `s2_min` 从 .066 提到 .161（`s2_p05 .391 vs .397` 基本持平），但外膝 `s1_max` 2.352→2.568；120° `s2_min .092 vs .172`，但 `s1_max 3.064 vs 2.594`。**只说明当前权重/形态/配置下有利有弊，不能归因算法原理。**
3. **Corrective Smooth 的“90° 最优”是旧姿态假象，正确屈膝下 60° 好、90° 压缩失效。** 30/60° `s2_min .711/.373`、`s2<0.3 = 0`、`s1_max 1.147/1.233`；90° `s2_min` 跌到 **.048**、`s2<0.3` 占比 **.080**（全局平滑把膝窝压扁），虽然 `s1_max 1.298` 低；120° `s2_min .103`、`s2<0.3 .063`。需按角度/膝区限制，不能一路开 15 次迭代。
4. **膝部辅助骨（半角旋转 + 权重替换，α=0.8）在 90° 压缩最好，但外膝鼓包明显。** 90° `s2_min .277`、`s2_p05 .452`、`s2<0.3 .003`，但 `s1_max 2.858`；120° `s2_min .046`、`s2<0.3 .031`、`s1_max 3.437`，失效。需要按内/外侧分区衰减或调 α。
5. **PSD 在正确屈膝下必须重新选目标。** 原“CS@90 + helper@120”旧目标在正确屈膝下本身已失效（CS@90 `s2_min .048`、helper@120 `.046`）。改用当前 90° 压缩最好的 helper@90 作为 `D1`，120° 用相对最好的 E6 LBS@120 作为 `D2`（delta 为 0，实际是单键 + 120° 回退）：30/60/75/90/105/120° `s2_min .679/.303/.287/.277/.132/.172`，但 90° `s1_max 2.858` 仍高、120° 仍回到 LBS 的 `s2_min .172 / s2<0.3 .042`。**PSD 可用，但瓶颈变成没有好的 120° 修正形态与膝前/膝后分区目标。**
6. **袜筒 SurfaceDeform 在正确屈膝下比旧报告更早失败：60° 已自交。** 0/30° 无穿插 0 自交（最小间隙 +6.022/+5.420 mm），60° 虽无身体穿插（+3.312 mm）但出现 **324 个袜筒自交**、最小边长拉伸 **0.080**；90° 自交 619、最小拉伸 .113；120° 穿入 **−9.187 mm**、660 身体相交、883 自交。人体修正并不能自动传递给 6mm 偏移壳，膝部内折时袜筒自身先折叠。

![E7 正确屈膝方案对照：每行 0/60/90/120°，依次为原始 Anny LBS、E6 LBS、E6 原生 DQS、E6 Corrective Smooth、E6 膝部辅助骨](../../media/evidence/body-gt/e7_knee_panel.webp)

![E7 hero 正确屈膝多角度对照：上排 PSD 裸人体，下排 SurfaceDeform 袜筒（side/inner × 90/120°）](../../media/evidence/body-gt/e7_hero_panel.webp)

连续屈膝动画（0→120°→0，24fps 烘焙，25 帧预览）：`e7_flexion.webp`。打开式场景：`workbench/body-gt/out/e7/e7_knee_lab.blend`（6 变体同骨架）与 `e7_hero.blend`（PSD 人体 + SurfaceDeform 袜筒 + 49 帧屈膝 Action，frame 1 为 0°）。

## 3. 指标表（正确屈膝；膝部带 286 个三角，`|z-knee_z|<0.075, x>0.02`）

| 方案 | 30° s2_min / s1_max | 60° | 90° | 120° | 90° s2<0.3 | 120° s2<0.3 |
| --- | --- | --- | --- | --- | --- | --- |
| 原始 Anny LBS | .513 / 1.463 | .196 / 1.896 | .059 / 2.264 | .131 / 2.544 | .024 | .031 |
| E6 LBS（基线） | .569 / 1.509 | .251 / 1.979 | .066 / 2.352 | .172 / 2.594 | .021 | .042 |
| E6 原生 DQS | .586 / 1.516 | .201 / 2.045 | .161 / 2.568 | .092 / 3.064 | .031 | .031 |
| E6 LBS + Corrective Smooth 15it | **.711 / 1.147** | **.373 / 1.233** | .048 / **1.298** | .103 / **1.313** | .080 | .063 |
| E6 + 膝部辅助骨 α=.8 | .709 / 1.547 | **.522** / 2.211 | **.277** / 2.858 | .046 / 3.437 | .003 | .031 |
| E6 双键 PSD（D1=helper@90，D2=LBS@120 回退） | .679 / 1.639 | .303 / 2.387 | .277 / 2.858 | .172 / 2.594 | .003 | .042 |

`s2_min`/`s2_p05` 越小表示局部压缩塌陷越重；`s1_max` 越大表示外膝拉伸/鼓包越强。完整数据含 `s2_p05`、`s1_p95`、翻转、面积比、体积见 `e7_knee_report.json` 与 `e7_psd_report.json`。膝窝天然需要压缩，不能把单一 `s2_min` 阈值当硬失败门禁；最终以多角度视觉与连续动画为准。

## 4. 袜筒随动校验（正确屈膝；E7-E）

- 候选袜筒：E6-D2 的 6.0mm 静态间隙袜筒（8,960v/8,960q），rest 几何不变；人体用 PSD。
- 方法：Blender Surface Deform 绑定到 PSD 人体（rest 绑定，`is_bound=True`），袜筒无 Armature 权重；评估后用 E5-D `clearance_stats`（4 点/三角）+ 三角相交 + 自交复核，间隙正=离体、负=穿入。

| 角度 | 最小间隙 (mm) | 身体-袜三角相交 | 袜自交 | 最大/最小边长拉伸 |
| --- | --- | --- | --- | --- |
| 0 | +6.022 | 0 | 0 | 1.000 / 1.000 |
| 30 | +5.420 | 0 | 0 | 1.660 / 0.391 |
| 60 | +3.312 | 0 | **324** | 2.514 / **0.080** |
| 90 | +3.237 | 0 | **619** | 2.954 / 0.113 |
| 120 | **−9.187** | **660** | **883** | 2.535 / 0.026 |

## 5. 与成熟生态的对应关系

- Blender Armature `Preserve Volume` 就是双四元数蒙皮的原生开关；官方文档说明它避免 LBS 在关节处的缩放塌陷，但在接近 180° 会出现不连续/间隙，因此不是解剖自然的保证（[Blender Manual: Armature Modifier](https://docs.blender.org/manual/fr/5.4/modeling/modifiers/deform/armature.html)）。
- Corrective Smooth 是 Blender 原生姿态后平滑；本次直接使用原生修改器，不引入外部库。
- Pose Space Deformation 把特定姿态修正的 delta 存到 rest space，再按姿态插值；Autodesk Maya 的 PSD 与 Blender corrective shape keys 同属这一思路（[Autodesk PSD](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-CharacterAnimation/files/GUID-00699C13-8CA1-450C-937D-57C7B3DFD8C6.htm)、[Lewis et al. PSD](https://dl.acm.org/doi/pdf/10.1145/344779.344862)）。
- SMPL 用 414 个姿态 blend shapes 修正 LBS 的 candy-wrapper/joint collapse（[SMPL 2015](https://files.is.tue.mpg.de/black/papers/SMPL2015.pdf)、[SMPL Unity guide](https://files.is.tue.mpg.de/nmahmood/smpl_website/How-to_SMPLinUnity.pdf)）；其思想与本次 PSD 一致，但不引入 SMPL 资产/许可证依赖。
- 本轮未调用外部服务，也未引入 SMPL/SMPL-X 资产。

## 6. 复现

```bash
cd /home/user/motion-studio-body-gt
# 0) 姿态方向审计：Anny 原生 local-bone ±90°；Blender 全身侧视 + 地标
python3 workbench/body-gt/e7_pose_audit_native.py
/home/user/blender-5.2.5-linux-x64/blender -b --python workbench/body-gt/e7_pose_audit_blender.py
# 1) 6 方案 Blender 评估 + 30 张图 + lab blend（约 70s）
/home/user/blender-5.2.5-linux-x64/blender -b --python workbench/body-gt/e7_knee_blender.py -- workbench/body-gt/out/e7
python3 workbench/body-gt/e7_knee_analyze.py
# 2) PSD 双键与指标（D1=helper@90, D2=E6 LBS@120）
python3 workbench/body-gt/e7_psd_build.py
# 3) hero：PSD 人体 + SurfaceDeform 袜筒 + 多角度 + 49 帧屈膝 Action + 动画帧（约 90s）
/home/user/blender-5.2.5-linux-x64/blender -b --python workbench/body-gt/e7_hero_blender.py -- workbench/body-gt/out/e7
python3 workbench/body-gt/e7_hero_check.py
# 4) 面板与动画打包
python3 workbench/body-gt/e7_panels.py
# 5) 回归
python3 -m unittest tests.test_body_e7_report tests.test_body_e6_report tests.test_docs \
  tests.test_body_metrics tests.test_body_sdf tests.test_body_sdf_boundary tests.test_run_tests tests.test_repo_layout
```

- 产物：`workbench/body-gt/out/e7/e7_native_pose.npz`、`e7_audit_*.png`、`e7_eval.npz`、`e7_knee_lab.blend`、`e7_hero_eval.npz`、`e7_hero.blend`、`e7_anim_*.png`、`e7_flexion.mp4`；归档：`docs/media/evidence/body-gt/e7_pose_direction_panel.webp`、`e7_pose_audit_native.json`、`e7_pose_audit_report.json`、`e7_knee_report.json`、`e7_psd_report.json`、`e7_hero_report.json`、`e7_knee_panel.webp`、`e7_hero_panel.webp`、`e7_flexion.webp`。

## 7. 未解决风险与下一步

1. **姿态方向已修正，但 E6-D 袜筒/旧渲染未重跑**：`e6_sock_*` 与 E6 旧图仍为过伸历史结果，本页不再引用它们作为屈膝证据；需要时基于 `FLEX_SIGN` 重跑 E6-D 全表。
2. **仍没有解剖级“正确膝形”真值**：当前目标来自几何/蒙皮方法（helper/CS/DQS/LBS），没有艺术家雕刻髌骨/膝窝或扫描参考；视觉只是相对改善，不等于解剖合格。
3. **Corrective Smooth 正确屈膝 90° 压缩失效**：`factor=0.5, iterations=15` 全局平滑把膝窝压塌；下一步应对 `factor/iterations/scale` 做参数 sweep，或只在膝前/外膝做平滑、保护膝窝。
4. **辅助骨 α=0.8 外膝鼓包过高**：90/120° `s1_max 2.858/3.437`；需要按内外侧/膝前分区衰减、调 α 与权重空间，而不是继续全局半角。
5. **120° 仍无合格修正形态**：LBS/DQS/CS/helper 四种原始方案 120° `s2_min` 均 ≤ .172；PSD 的 D2 只能回退到 LBS（delta 0）。下一步先找/雕 120° 目标形态，再谈 PSD 多键与肘/髋复用。
6. **袜筒/服装复用未解决且比旧报告更早失败**：正确屈膝 60° 起袜筒自交、最小拉伸 .080；需要服装自身接触处理/局部松弛/分层偏移，或先用更贴体静态档 + Corrective Smooth 在袜筒单独验，而不是只靠人体 SurfaceDeform。
7. **测试范围**：仅膝单轴屈曲；未测髋/踝组合、连续帧自交（当前只有离散角度）、多体型；Blender 5.2.5 LTS 绑定。
