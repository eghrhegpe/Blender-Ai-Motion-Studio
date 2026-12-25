# 人体素体 E9 膝部铰链轴 × 袜筒膝窝余量（布褶学）实验

[项目首页](../../../README.md) · [文档索引](../../INDEX.md) · [证据分区索引](../../index.d/evidence.md) · [E8 膝部目标形态](BODY-GT-E8-KNEE-TARGET.md) · [E7 膝部变形](BODY-GT-E7-KNEE.md)

> **2026-12-23 E9**：E8 已把人体目标形态与袜筒三变量（间隙 / 厚度 / 变形方式）分开，但 90°/120° 袜筒仍自交。E9 做两件事：(1) 把屈膝轴从写死的 world X 改为**由骨架推导的解剖铰链轴**，验证它在本 rig 上与 world X 等价、并给出可迁移的表达式；(2) 换一个服装工程思路——**膝窝局部余量（ease）**，即给袜筒后膝多留布，让它“折”而不是“塞”，量化它对 30–120° 的影响。
>
> 原始证据：`docs/media/evidence/body-gt/e9_remedy_matrix.png`、`e9_hero_panel.jpg`、`e9_flexion.webp`、`e9_flex_axis.json`、`e9_slack_sweep.json`、`e9_hero_report.json`。场景：`workbench/body-gt/out/e9/e8_hero.blend`。

## 1. 结论先行

1. **屈膝轴可以不再写死 world X。** 用骨架自身的地标推导：`lateral = normalize(hip_L − hip_R)`、`anterior = toe − ankle`（投影掉 lateral 分量）、`up = lateral × anterior`；屈膝 = 绕 `lateral` 轴、过膝关节中心的旋转，符号由“踝是否向后”自动判定（本轮 `sign = +1`）。本 rig 上 `lateral = [1.000000, 0, 0]`、`|dot(worldX)| = 1.0`，60°/90°/120° 与旧 world X 解的踝点位移差 **0.000 mm**，因此 E6–E8 已有结论全部保持有效，同时该表达式对整体旋转过的角色或别的骨架同样成立。
2. **膝窝余量能救 60°，救不了 90°/120°，而且会反噬深屈曲。** 在 gap 2mm / wall 2mm 的袜筒上，把后膝带（`sigmoid(posterior/0.02) × exp(−((z−knee_z)/0.055)²)`，约 2,493 个顶点）沿**朝外**法向加 0–4mm 余量：

| ease | 30° 间隙 / 相交 | 60° | 90° | 120° |
| --- | --- | --- | --- | --- |
| 0mm（基线） | +1.164 / 0 / 0 | **−0.395 / 38 / 0** | −2.860 / 504 / 303 | −4.909 / 1098 / 856 |
| 1mm | +1.469 / 0 / 0 | −0.171 / 10 / 0 | −3.097 / 458 / 330 | −5.000 / 1000 / 861 |
| 2mm | +1.704 / 0 / 0 | **+0.114 / 0 / 0** | −4.104 / 402 / 378 | −5.020 / 920 / 868 |
| 3mm | +1.796 / 0 / 0 | +0.394 / 0 / 0 | −4.389 / 360 / **449** | −5.644 / 850 / 879 |
| 4mm | +1.888 / 0 / 0 | +0.673 / 0 / 0 | −4.653 / 328 / **478** | −6.228 / 810 / 873 |

（格式：最小间隙 mm / 身体-袜相交三角对 / 袜筒自交三角对。）

- **2mm 是最优折中点**：60° 从“−0.395mm 穿入、38 对相交”变成“+0.114mm、0 相交”，30° 间隙从 1.164 提到 1.704mm，0° 几乎不变（2.021→2.022mm）。
- **但 90° 的穿入反而加深**（−2.86 → −4.10mm），90° 自交从 303 升到 378，120° 从 856 升到 868。原因直观：多出来的布在深屈曲时被推进膝窝，变成更厚的堆料，折叠面积更大。
3. **深屈曲的折叠对“加料/加间隙/加壁厚”几乎不敏感。** 把 E8 的间隙 0.5/2/6mm、壁厚 0.5/4mm、本轮的 ease 0/2/4mm、以及 Surface Deform 两种配置放在一起，90° 自交始终落在 **248–672**（LBS 侧 248–511），120° 落在 **799–883**。这不是“参数量不够”，而是**光滑闭合管体跨约 150° 铰链**的固有折叠；要消除它需要在膝窝**设计褶皱/褶量/分片结构**，或改用能真正发生滑移的布料求解，而不是继续加偏移。
4. **一个可复用的方法学坑：内表面法向朝人体。** 袜筒是双层壳，逐顶点法向按面法向累加时，**内表面法向指向腿内**（本轮 8,960 个顶点中 4,556 个需要翻正）。第一版余量实验直接沿这些法向加 3mm，结果 0° 就出现 4 对相交、30° 穿入 0.547mm——看起来像“余量有害”，实际是**把材料推到了腿里**。用体表最近面法向翻正后，0°/30° 间隙才随余量单调增加（2.021→2.023 / 1.164→1.888mm）。任何“沿法向偏移/加厚/鼓包”都要先做这一步定向。

## 2. 解剖铰链轴（`workbench/body-gt/e9_flex_axis.py`）

- 输入只依赖骨架：`upperleg01.L/R` 头、`lowerleg01.L`（膝）、`lowerleg02.L`（踝）、`toe*.L` 均值。
- 输出 `out/e9/e9_flex_frame.npz`（hinge / anterior / up / knee / sign），供 E9 后续姿态使用；E8 的 world X 路径保留以便对照。
- 该写法取代“从脚趾-踝世界 Y 推符号 + world X 旋转”的组合：符号仍由趾/踝关系决定，但旋转轴来自左右髋，因此角色整体旋转、髋关节已摆动（左右髋连线仍在骨盆平面内）时依然成立。**注意：** 若髋关节单独旋转导致髋连线偏离真实股骨轴，需要进一步用 `upperleg01.L` 的骨长轴约束，本轮未做。
- 与 E7 的 native 审计一致：`+deg` 使踝向后（60° `+0.167m`、90° `+0.187m`、120° `+0.152m`），仍为正确屈膝。

## 3. 膝窝余量实验（`workbench/body-gt/e9_sock_slack.py`）

![E9 措施矩阵：左=余量对最小间隙，中=余量对袜筒自交，右=各措施在 90°/120° 的自交数（间隙、壁厚、余量、Surface Deform）](../../media/evidence/body-gt/e9_remedy_matrix.png)

- 作用域：后侧（`posterior < 0`）且膝高附近（σ=55mm）的顶点，最大权重 0.941；只沿**朝外**法向平移，rest 空间烘焙，因此 0° 静态只是局部鼓包 0–4mm。
- 结果见上表；`e9_slack_sweep.json` 保存全部 25 个姿态读数（含 `min_edge_stretch`）。余量增大时最小边长拉伸从 0.389 降到 0.343（30° 侧），说明后膝布在屈曲时被更多地压薄。
- 附带结论：**余量不与“间隙”等价**。间隙是把整圈壳推离皮肤，余量只加局部布量；60° 用 2mm 余量即可 0 相交，而纯靠间隙需要 4–6mm 才能做到 0 相交（且 4/6mm 在 0° 就有 4.0/6.0mm 的宽松外观，不像贴身袜）。

## 4. 可编辑样本：T2 人体 + 2mm 余量袜筒

![E9 hero：T2 目标人体（上排 60°/120°）与 2mm 膝窝余量袜筒（side 0/30/60/120、inner 60/120）](../../media/evidence/body-gt/e9_hero_panel.jpg)

- 场景 `out/e9/e8_hero.blend`：E6 人体 + `E8_Knee120_T2` shape key + `gap2_wall2_ease2` 袜筒的 Surface Deform 绑定 + 1–49 帧屈膝 Action（24fps，0→120→0）。连续动画：`e9_flexion.webp`。
- 同口径几何（Surface Deform 绑定到 T2 人体）：0° `+2.022mm/0/0`、30° `+2.022mm/0/0`、60° `+0.933mm/0/**198**`、90° `−6.642mm/452/741`、120° `−6.867mm/676/863`。
- 对照 E8 的无余量版本（60° `+0.842mm/0/116`）：在同一 T2 人体 + Surface Deform 下，余量让 60° 自交从 116 升到 198。**余量在 LBS 下改善 60°，在 Surface Deform 下反而更差**——两者对“多余布料去哪里”的处理不同，这也是不能只看单一指标的例子。
- 结论：**贴身袜的推荐配置仍是 gap 2mm / wall 1–2mm、无余量、≤60° 使用**；需要 ≥90° 时，必须换成带设计褶皱的袜筒资产，而不是继续调参数。

## 5. 未解决风险

- 90°/120° 折叠仍未解决；下一步应是**带褶皱环/额外布环的袜筒建模**（在膝窝增加 1–2 圈几何并给权重），或用真实布料求解（本 repo 未引入）。本轮不新增引擎/DSL。
- 铰链轴假设左右髋连线等于膝关节屈伸轴；髋外旋时需再退化到股骨长轴 + 胫骨长轴的组合。
- 余量场是单峰高斯，未覆盖真实袜口的罗纹/橡筋约束；真实袜子在膝窝还会有横向拉伸各向异性。
- Surface Deform 下的 60° 自交增大提示：不同变形方式对“余量”的响应相反，后续若要给美术建议，必须绑定到最终使用的变形方式再验收。
- E6-D 旧膝部袜筒表仍作废，未重跑。

## 6. 复现

```bash
cd /home/user/motion-studio-body-gt
# 1) 骨架推导屈膝轴 + 与 world X 等价性验证
python3 workbench/body-gt/e9_flex_axis.py
# 2) 膝窝余量扫描（0–4mm × 0/30/60/90/120°，约 8min；结果 e9_slack_sweep.json）
python3 workbench/body-gt/e9_sock_slack.py --sweep
# 3) 余量袜筒加入构建集 + hero 场景（T2 人体 + Surface Deform + 49 帧 Action）
python3 - <<'PY'
import numpy as np
z = np.load('workbench/body-gt/out/e9/e9_slack_rest.npz')
V, F, w, vn = z['V'].astype(float), z['F'].astype(int), z['wslack'].astype(float), z['vn'].astype(float)
d = np.load('workbench/body-gt/out/e8/e8_sock_builds.npz'); out = {k: d[k] for k in d.files}
out['gap2_wall2_ease2_V'] = (V + 0.002 * w[:, None] * vn).astype(np.float32); out['gap2_wall2_ease2_F'] = F.astype(np.int32)
np.savez_compressed('workbench/body-gt/out/e8/e8_sock_builds.npz', **out)
PY
/home/user/blender-5.2.5-linux-x64/blender -b --python workbench/body-gt/e8_hero_blender.py -- workbench/body-gt/out/e9 gap2_wall2_ease2 anim
python3 workbench/body-gt/e9_hero_check.py
python3 workbench/body-gt/e9_panels.py
```

产物：`workbench/body-gt/out/e9/`（`e9_flex_axis.json`、`e9_flex_frame.npz`、`e9_slack_sweep.json`、`e9_slack_rest.npz`、`e8_hero.blend`、`e9_hero_report.json`、`e9_remedy_matrix.png`、`e9_hero_panel.jpg`、`e9_flexion.webp/.mp4`）；测试 `tests/test_body_e9_report.py`。