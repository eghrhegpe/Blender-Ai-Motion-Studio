# 人体素体 E7 膝部变形质量：原始 Anny 对照 × LBS / DQS / Corrective Smooth / 辅助骨 / PSD

[项目首页](../README.md) · [文档索引](INDEX.md) · [证据分区索引](index.d/evidence.md) · [E6 完整人体](BODY-GT-E6-FULLBODY.md) · [E5 独立袜筒](BODY-GT-E5-INDEPENDENT-SOCK.md)

> **实验记录（2026-12-23）**：回应「先让一个膝盖自然地弯曲，而不是让一百种服装在不自然的膝盖上通过碰撞检测」。
> 固定同一套 Anny 骨架、同一套顶点权重与同一组 0/30/60/90/120° 屈膝 FK 姿态，对比原始 Anny 人体与 E6 风格化人体，并先测成熟原生能力再决定是否自研。
> 原始证据：`docs/media/evidence/body-gt/e7_knee_report.json`、`e7_psd_report.json`、`e7_hero_report.json`、`e7_knee_panel.webp`、`e7_hero_panel.webp`、`e7_flexion.webp`。脚本：`workbench/body-gt/e7_knee_blender.py`、`e7_knee_analyze.py`、`e7_psd_build.py`、`e7_hero_blender.py`、`e7_hero_check.py`。未接入引擎/课程。

## 结论先行

1. **A 原始 Anny 对照：橡胶管式急弯是 Anny 原始绑定的局限，不是 E6 风格化迁移制造的。** 相同骨架与姿态下，膝部 286 个三角内最小主拉伸 `s2_min` 在 90°/120° 分别为：原始 Anny LBS `0.084 / 0.039`，E6 LBS `0.081 / 0.128`；`s2<0.3` 的膝部三角占比 `0.021 / 0.063` 对 `0.017 / 0.077`；90° 侧视几乎一致，120° 原始 Anny 甚至更尖锐。E6 没有放大问题，**继续改袜筒没有前途，必须改人体膝部变形**。
2. **B 原生能力核对：DQS（Preserve Volume）实现无误，但不是万能解。** Blender 原生 Preserve Volume 与 numpy `e5d.dqs` 在膝 90° 最大差仅 `0.0004 mm`，LBS 原生/自实现差 `0.0003 mm`，排除了“自实现 DQS 有 bug”的嫌疑。DQS 对内侧压缩有改善（`s2_p05` 90° `.411→.543`，120° `.226→.510`；`s2<0.3` 占比 90° `.017→.010`、120° `.077→.010`），但 `s2_min` 仍 `.081/.122`，外侧拉伸反而升高（`s1_max` 1.915→2.283、2.170→2.741），120° 视觉仍是尖角/鼓包。**只能记录“当前配置下 DQS 的穿插/轮廓结果不如预期”，不能归因为 DQS 原理不适合大角度。**
3. **B Corrective Smooth（原生修改器）：≤90° 最亮眼，120° 失效。** `factor=0.5, iterations=15, ORCO`：30/60/90° `s2_min` 为 `.810/.573/.312`（LBS `.542/.215/.081`），`s1_max` 仅 `1.205/1.322/1.343`，90° `s2<0.3` 为 0，视觉明显更平滑；但 120° 过度平滑导致 `s2_min .100`、`s2<0.3` `0.101`。它是零代码、可实时评估的强基线，需要按角度调参/分区使用，不能直接一路开到底。
4. **D 膝部辅助骨（半角旋转 + 权重替换）：实时兼容性最好，30–120° 都有改善但外膝拉伸变大。** 在 `upperleg01/02` 与 `lowerleg/foot/toe` 权重之间用 `4*wu*wl/(wu+wl)^2` 挖出一部分给 `knee_helper.L`（绕膝头转半角，`alpha=0.8`）：90°/120° `s2_min .378/.244`、`s2<0.3` 占比 `0/.007`、`s2_p05 .547/.429`；30/60° 的 `s2_p05` 也高于 LBS（`.819 vs .759`、`.671 vs .594`），但 90°/120° `s1_max` 升到 `2.398/2.811`（比 LBS 1.915/2.170 更鼓），且 30/60° 存在个别 `s2_min` 低于 LBS 的三角。视觉上 90/120° 比 LBS 圆润、少塌陷；是目前最有潜力进入实时角色的方向，`alpha/权重空间衰减` 仍待优化。
5. **C 姿态空间 PSD（膝角驱动 corrective shape keys）：单键不外推，双键可覆盖但 120° 仍有外膝尖角。** 用逆蒙皮得到 rest-space delta：单键（以 CS@90° 为目标）在 30/60/90° 为 `s2_min .738/.531/.312`、`s2<0.3` 全 0，表现接近 CS，但外推到 120° 失败（`s2_min .041`、`s2<0.3 .094`）。双键（`D1`=CS@90°，`D2`=辅助骨@120°）在 30/60/75/90/105/120° 的 `s2_min` 为 `.766/.514/.401/.312/.316/.244`，`s2<0.3` 仅 120° 为 `.007`；120° `s1_max 2.811`，外膝仍尖。说明 **PSD 需要按姿态建多键，单姿态拟合不能外推**；它比辅助骨更可控，但需要姿态数据/驱动。
6. **E 修正后驱动袜筒（Surface Deform，6.0mm 袜筒）：到 60° 通过，90° 起失效。** 裸人体用双键 PSD 后，袜筒去掉 Armature、用 Surface Deform 跟随人体评估变形：0/30/60° 最小间隙 `6.022/6.121/6.033 mm`、0 穿插 0 自交；90° 间隙 `+5.108 mm`、0 穿插但袜筒自交 `145`；120° `−8.998 mm`、`254` 对穿插、`743` 自交。说明 **人体修正能被服装继承到中等角度，但 6mm 偏移壳在大角度内膝仍折叠**；辅助骨直接套到袜筒权重更差（4.0mm 袜筒 knee60 就 `−7.089 mm / 234 相交`）。袜/裤复用人体修正的能力尚未解决。

![E7 膝部方案对照：每行 30/60/90/120°，依次为原始 Anny LBS、E6 LBS、E6 原生 DQS、E6 Corrective Smooth、E6 膝部辅助骨、E6 双键 PSD](media/evidence/body-gt/e7_knee_panel.webp)

![E7 hero 多角度对照：上排为双键 PSD 裸人体（side/inner × 90/120°），下排为 SurfaceDeform 袜筒跟随](media/evidence/body-gt/e7_hero_panel.webp)

连续屈膝动画（0→120°→0，24fps 烘焙，25 帧预览）：`e7_flexion.webp`。打开式场景：`workbench/body-gt/out/e7/e7_knee_lab.blend`（6 变体同骨架）与 `e7_hero.blend`（双键 PSD 人体 + SurfaceDeform 袜筒 + 49 帧屈膝 Action）。

## 指标表（膝部带 286 个三角，`|z-knee_z|<0.075, x>0.02`）

| 方案 | 30° s2_min / s1_max | 60° | 90° | 120° | 90° s2<0.3 | 120° s2<0.3 |
| --- | --- | --- | --- | --- | --- | --- |
| 原始 Anny LBS | .601 / 1.435 | .280 / 1.779 | .084 / 2.004 | .039 / 2.138 | .021 | .063 |
| E6 LBS（基线） | .542 / 1.385 | .215 / 1.690 | .081 / 1.915 | .128 / 2.170 | .017 | .077 |
| E6 原生 DQS | .519 / 1.419 | .092 / 1.845 | .081 / 2.283 | .122 / 2.741 | .010 | .010 |
| E6 LBS + Corrective Smooth | **.810 / 1.205** | **.573 / 1.322** | .312 / **1.343** | .100 / 1.292 | 0 | .101 |
| E6 + 膝部辅助骨 a=.8 | .441 / 1.440 | .127 / 1.931 | **.378** / 2.398 | **.244** / 2.811 | 0 | .007 |
| E6 双键 PSD | .766 / 1.266 | .514 / 1.433 | .312 / 1.343 | .244 / 2.811 | 0 | .007 |

`s2_min`/`s2_p05` 越小表示局部压缩塌陷越重；`s1_max` 越大表示外膝拉伸/鼓包越强。完整数据含 `s2_p05`、`s1_p95`、翻转、面积比、体积见 `e7_knee_report.json` 与 `e7_psd_report.json`。注意：膝窝本来就需要压缩，不能把局部 `s2_min` 单一阈值当硬失败；这里用它做方案相对对照，最终仍以多角度视觉与连续动画为准。

## 袜筒随动校验（E7-E）

- 候选袜筒：E6-D2 的 6.0mm 静态间隙袜筒（8,960v/8,960q），不改几何；人体用双键 PSD。
- 方法：Blender Surface Deform 绑定到 PSD 人体（在 rest 绑定，`is_bound=True`），袜筒无 Armature 权重；评估后用 E5-D `clearance_stats`（4 点/三角）+ 三角相交 + 自交复核。

| 角度 | 最小间隙 (mm) | 身体-袜相交 | 袜自交 | 最大/最小边长拉伸 |
| --- | --- | --- | --- | --- |
| 0 | +6.022 | 0 | 0 | 1.000 / 1.000 |
| 30 | +6.121 | 0 | 0 | 1.342 / 0.674 |
| 60 | +6.033 | 0 | 0 | 1.584 / 0.324 |
| 90 | +5.108 | 0 | **145** | 1.581 / 0.085 |
| 120 | **−8.998** | **254** | **743** | 3.422 / 0.075 |

## 与成熟生态的对应关系

- Blender Armature `Preserve Volume` 就是双四元数蒙皮的原生开关；官方文档说明它避免 LBS 在关节处的缩放塌陷，但在接近 180° 会出现不连续/间隙，因此不是解剖自然的保证（[Blender Manual: Armature Modifier](https://docs.blender.org/manual/fr/5.4/modeling/modifiers/deform/armature.html)）。
- Corrective Smooth 是 Blender 原生姿态后平滑，思想接近 Delta Mush/PSD 的轻量替代；本次未引入外部库，直接使用原生修改器。
- Pose Space Deformation 把艺术家在特定姿态修正的 delta 存到 rest space，再按姿态插值；Autodesk Maya 的 Pose Space Deformation 与 Blender corrective shape keys 同属这一思路（[Autodesk PSD](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-CharacterAnimation/files/GUID-00699C13-8CA1-450C-937D-57C7B3DFD8C6.htm)、[Lewis et al. PSD](https://dl.acm.org/doi/pdf/10.1145/344779.344862)）。
- SMPL 用 414 个姿态 blend shapes 修正 LBS 的 candy-wrapper/joint collapse（[SMPL 2015](https://files.is.tue.mpg.de/black/papers/SMPL2015.pdf)、[SMPL Unity guide](https://files.is.tue.mpg.de/nmahmood/smpl_website/How-to_SMPLinUnity.pdf)）；其思想与本次 C 路线双键 PSD 一致，但不引入 SMPL 资产/许可证依赖。
- 本轮未调用外部服务，也未引入 SMPL/SMPL-X 资产。

## 复现

```bash
cd /home/user/motion-studio-body-gt
# 1) 6 方案 Blender 评估 + 30 张侧视 + lab blend（约 70s）
blender -b --python workbench/body-gt/e7_knee_blender.py -- workbench/body-gt/out/e7
python3 workbench/body-gt/e7_knee_analyze.py
# 2) 双键 PSD 修正键与指标
python3 workbench/body-gt/e7_psd_build.py
# 3) hero：PSD 人体 + SurfaceDeform 袜筒 + 多角度 + 49 帧屈膝 Action + 动画帧（约 90s）
blender -b --python workbench/body-gt/e7_hero_blender.py -- workbench/body-gt/out/e7
python3 workbench/body-gt/e7_hero_check.py
# 4) 回归
python3 -m unittest tests.test_body_e7_report tests.test_body_e6_report tests.test_docs \
  tests.test_body_metrics tests.test_body_sdf tests.test_body_sdf_boundary tests.test_run_tests tests.test_repo_layout
```

- 产物：`workbench/body-gt/out/e7/e7_knee_lab.blend`、`e7_hero.blend`、`e7_eval.npz`、`e7_hero_eval.npz`、`e7_anim_*.png`、`e7_flexion.webp`；归档：`docs/media/evidence/body-gt/e7_knee_report.json`、`e7_psd_report.json`、`e7_hero_report.json`、`e7_knee_panel.webp`、`e7_hero_panel.webp`、`e7_flexion.webp`。

## 未解决风险与下一步

1. **没有解剖级“正确膝形”真值**：本轮所有 target 均来自几何/蒙皮方法（CS/DQS/辅助骨），没有艺术家雕刻膝窝/髌骨或扫描参考；视觉“更自然”是相对 LBS 的改善，不等于解剖合格。
2. **辅助骨 `alpha=0.8` 未调优**：90/120° 外膝 `s1_max` 2.40/2.81 偏高；需要按顶点空间分区（只修内膝塌陷，不放大外膝）与 alpha/半角位置 sweep。
3. **Corrective Smooth 120° 失效**：iterations/factor 过大或全局平滑导致 120° 塌陷；需按角度/膝区限制与参数 sweep。
4. **PSD 依赖多键**：单键 90° 外推 120° 失败；双键 120° 外膝仍尖；若要做通用角色，需要按肘/膝设计姿态键集与驱动规则（或学习式姿态 shapes），并解决存储/维护成本。
5. **袜筒/服装复用未解决**：Surface Deform 自然继承人体修正到 60°，90° 起袜筒自交、120° 穿入；需要服装自身接触处理/分层偏移/形变约束，不是换个人体蒙皮就自动解决。
6. **测试范围**：仅膝单轴屈曲，未测髋/踝组合下辅助骨父级旋转、未测连续帧穿插/自交、未做多体型；DQS/CS 与 Blender 原生版本绑定（5.2.5 LTS），未验证旧版本。