# R10：二次元角色（R 线）膝部基线与 Anny 对照

[项目首页](../../../README.md) · [文档索引](../../INDEX.md) · [证据分区索引](../../index.d/evidence.md) · [E8 膝部目标](BODY-GT-E8-KNEE-TARGET.md) · [E9 铰链轴](BODY-GT-E9-KNEE-EASE.md) · [资产盘点](../../CHARACTER-ASSET-INVENTORY.md) · [R9 角色](../../R9-CHARACTERS.md)

> **状态：实验记录（2026-12-23）**。E8/E9 把 Anny 素体的膝部摸清了，但 Anny 没有可用的脸；R 线（`jk-girl-unified`，99 骨 VRoid 身体 + 57 键脸）有脸、能动画、能导 VRM。要不要把 E8 的 corrective 搬到 R 线，取决于 R 线的膝部到底差不差。本轮先用**同一套判定**把它的基线量出来，不做任何修正。

## 0. 结论

1. **同一个病，而且更需要修。** R 线在 0/30/60° 无自交，90° 出现 **36 对**膝带自交、120° **30 对**，120° 侧视能看到膝关节前侧一处尖刺折痕（见拼图第 5 格）。Anny 在 E8 只测了拉伸、没测自交，所以这里不能反过来说"Anny 更干净"——只能说 R 线的折叠是**实测存在**的。
2. **R 线拉伸更轻，但不能因此判它更好。** 120° `s1_max` 只有 **1.782**，Anny 是 **2.594**；`s2_p05` 120° 为 0.422，Anny 0.316。低模 + 不同拓扑导致拉伸读数天然更小，代价是**折叠提前**（90° 就自交）。数值大小不能跨拓扑直接比，趋势和自交事实可以。
3. **60° 是全角度最差的一档**（`s2_min 0.028`，3.9% 三角压到 0.3 以下），90/120° 反而回升到 0.16/0.19。说明不是"越弯越糟"的单调过程：60° 时折痕刚好压在膝前一小片三角上，继续屈曲后那片被翻到内侧、压力分散到旁边。**验收不能只看 120° 一档。**
4. **铰链轴、符号、清零都按 E9 的方法做**：轴从左右髋连线推导（本 rig 上仍是 `[1,0,0]`），符号由"踝向后 + 抬高"自动判定（`flex_sign = +1`，20° 时踝后移 57.5mm、抬升 32.2mm），并且先清掉 .blend 里保存的动作——清零后最大骨骼漂移 **0.00006 mm**，否则所谓"rest"根本不是 rest（第一次跑就踩了：不清姿态时 0° 的踝点就偏了 33mm）。

## 1. 读数

| 屈膝 | s2_min | s2_p05 | s1_max | s2<0.3 占比 | 膝带自交 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0° | 1.000 | 1.000 | 1.000 | 0.000 | 0 |
| 30° | 0.391 | 0.578 | 1.323 | 0.000 | 0 |
| 60° | **0.028** | 0.335 | 1.577 | **0.039** | 0 |
| 90° | 0.163 | 0.413 | 1.734 | 0.022 | **36** |
| 120° | 0.186 | 0.422 | 1.782 | 0.022 | **30** |

0° 行是恒等自检：s1=s2=1、自交 0，说明求值链（Armature + NURBS/NODES 修改器 + 世界矩阵）没有额外形变。

对照 Anny（E8 `base`，原生 LBS，未加修正）：90° `s2_min .066 / s2_p05 .397 / s1_max 2.352 / s2<0.3 .021`，120° `.172 / .316 / 2.594 / .042`。

![R-line 膝部 0–120°，上排侧视、下排 3/4](../../media/evidence/body-gt/r10_knee_panel.jpg)

![R-line 与 Anny 的同口径对比：s1_max、s2_p05、膝带自交](../../media/evidence/body-gt/r10_vs_anny.png)

## 2. 资产与坐标系

- 资产：`motion-studio-sockboots/build/round5/jk-girl-unified.blend`（18 MB），`Armature` 99 骨、`Body` 4,648 顶点 / 7,732 面，带 `ARMATURE` + `NODES` 两个修改器；同场景还有 `Face` 2,054 v、`Hair` 10,028 v、`Tops`/`Skirt`/`Boot_L`/`Boot_R`。
- 膝心 `z = 0.5176 m`，踝 `z = 0.1029 m`，小腿长 0.4153 m；膝带取 `|z − knee_z| < 75 mm` 且同侧，共 **230 个三角**。
- 指标公式与 `e8_target_eval.py` 完全一致（逐三角形变梯度 → SVD 的 s1/s2），自交用与 E8/E9 相同的边-三角精确判定。

## 3. 顺手修掉的一个真 bug（重要）

为了让 Blender 里的探针和离线管线共用同一套判定，自交检测被抽到 `workbench/body-gt/tri_intersect.py`。抽取时用合成用例做正负控，发现旧 `e3_foot_quality.self_intersections`（体素 + SAT）**会漏报真正的折叠**：它要求候选轴上都"严格重叠 > eps"，而两张相交薄片在片法向上的重叠恰好是 0，于是被判为不相交——一个明确相交的合成用例返回 0。

处理：
- `tri_intersect.py` 改用 **边-三角精确相交**（E5/E8/E9 一直在用的那个判定），候选对由均匀栅格 AABB 预筛，纯 NumPy，可在 Blender 内跑；
- `e5_independent_sock` 与 `e3_foot_quality` 都改为委托它，全仓只剩一份实现；
- **回归验证**：用新实现复算 E9 hero，60° 仍是 `0.933 / 0 / 198 / 1.583 / 0.109`，与已发布数字逐位一致，说明 E8/E9 的袜筒口径没有被改动（它们本来用的就是 E5 的精确判定）；
- **E3.2 的自交列会变大**：那一列来自旧判定，属于历史低估，本轮没有重跑 E3 报告，引用 E3 自交数时需注意。

正负控（`tests/test_body_r10_report.py`）：相交=1、分离=0、仅贴边=0、共享顶点的四面体面=0。

## 4. 局限

- 膝带只有 **230 个三角**，`s2_min` 是单三角读数、噪声大；判断趋势请看 `s2_p05`/`s2<0.3 占比`/自交数。
- 只测左腿 `Body`，不含脸、头发、服装；靴/裙在屈膝下的行为另算。
- 跨拓扑不能比绝对值：4,648 v 低模与 13,718 v 四边面的边长尺度不同，`s1_max` 天然更小。
- 本轮**没有**做 corrective，也没有验证 corrective 在 R 线是否同样有效——那需要按 E8 的流程重建目标形态（膝前/外侧 mask + 逆蒙皮回 rest + 角度驱动）。

## 5. 复现

```bash
cd /home/user/motion-studio-body-gt
# 指标 + 10 张 Workbench 渲染（约 60 s）
blender -b /home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend \
  --python workbench/body-gt/r_knee_baseline.py -- --out workbench/body-gt/out/r10
# 只重算指标
blender -b .../jk-girl-unified.blend --python workbench/body-gt/r_knee_baseline.py -- --out workbench/body-gt/out/r10 --only-metrics
python3 workbench/body-gt/r10_panels.py      # 拼图 + 对照图
python3 -m unittest tests.test_body_r10_report -v
```

产物：`workbench/body-gt/out/r10/`（`r10_knee_report.json`、`posed_*.npy`、`rest.npy`、`tris.npy`、10 张 `r10_knee_*.png`、`r10_knee_panel.jpg`、`r10_vs_anny.png`）。