# 三个可编辑、可动画的二次元角色：同一 CC0 模板 + 13 个原生形态键

> 状态：实验记录（2026-12-23）。接续 `docs/FACE-SLIDERS.md`。
>
> 目标：回答上一轮遗留的问题——「同一个基础模板，能否低成本产出三个明显不同、可编辑、可动画的角色」。做法是把 7 个脸型键、4 个眼型键、2 个眉毛键组合成 3 个角色预设，量化欧氏/曲面权重差异，并在导出前用真实骨骼姿态 + 表情证明仍然可动画。不新增捏脸引擎、DSL 或网页编辑器。

## 0. 结论

- **13 个原生形态键**（7 脸型 + 4 眼型 + 2 眉毛）落在同一个 `Face` 网格上，总键数 57 → **70（含 Basis）**，原 57 个键（含 `Joy` / `Surprised` / `Eye_Close`）全部保留，保存时新增键 value 全为 0。
- **滑块范围已显式设定并逐角色原生复核**：每个键的 `slider_min/slider_max` 覆盖全部预设与角色值（例如 `FaceJawWidth` −1.6…1.0、`EyeHeight` −0.8…1.5、`BrowHeight` −0.2…1.0）；三个角色的 13 个值全部落在范围内，用 evaluated mesh 逐角色比对原生求值与目标几何，最大误差 **0.000281 mm**。这一步不能省：Blender 形态键默认滑块范围是 0–1，负值会被**静默截断**，上一轮 v1 的负值预设就踩过这个坑（`native-audit.json`）。
- **3 个角色预设都是键值组合，不是新资产**：SweetOval / CoolSharp / GenkiRound 各移动 **1,381–1,387 / 2,054** 个顶点，最大位移 6.94 / 10.99 / 10.47 mm，嘴唇位移 **0.000 mm**。
- **三个角色在几何上确实不同**：

| 指标 | Before | SweetOval | CoolSharp | GenkiRound |
| --- | ---: | ---: | ---: | ---: |
| 下颌宽 | 119.95 mm | 111.31 (−7.2%) | **100.75 (−16.0%)** | **128.82 (+7.4%)** |
| 上颊宽 | 149.83 mm | 143.60 | **134.93 (−10.0%)** | **156.96 (+4.8%)** |
| 眼→下巴高 | 92.09 mm | 92.55 | **95.31 (+3.5%)** | **88.40 (−4.0%)** |
| 下颏宽 | 72.95 mm | 68.82 | 65.11 | 76.12 |
| 单眼包围盒 宽×高 | 83.51×49.48 | **93.54×56.90** | **89.36×44.45** | 81.01×55.22 |
| 内眼角间距 | 21.02 mm | 14.74 | 15.86 | **27.69 (+31.7%)** |
| 眉毛中心高度 | 1483.34 mm | 1484.94 | 1482.54 | 1486.14 |
| 眉毛内间距 | 35.39 mm | 36.59 | 34.19 | 37.79 |

  读法：SweetOval 靠「下颌收 + 眼睛放大变圆」表达甜美；CoolSharp 靠「下颌收窄 16% + 眼高压缩 10% + 眼角上挑」表达冷感；GenkiRound 靠「下颌放宽 + 下脸缩短 + 眼距拉大 31.7%」表达元气。**三个方向的参数没有重叠区间**，不是同一张脸微调。
- **眉毛键补上了上一轮的缺口**：`BrowHeight`（4 mm/单位）与 `BrowSpacing`（2 mm/单位）只作用于 110 个 `FaceBrow` 顶点，眼部件与嘴唇位移 0.000 mm；三个角色的眉高差 3.6 mm、眉距差 3.6 mm，与眼型变化方向一致（大眼/宽眼距配抬眉）。
- **欧氏 vs 曲面权重已量化**：把眼周皮肤权重从「2–18 mm 欧氏」换成「6–20 mm 欧氏」，权重相关 0.9898、仅 6 个顶点变化超过 0.3、BigRound 皮肤位移最大差 **1.92 mm**；换成「4–25 mm 网格边图 Dijkstra」，相关降到 0.8141、94 个顶点变化、位移最大差 **6.52 mm**（均值 0.52 mm），差异集中在眼睑/鼻侧一圈。三种方案的嘴唇权重都是 **0**。
- **可动画已验证**：在 99 骨骼的 Armature 上做「转头 18° + 眨眼 0.7」「歪头 12° + 微笑 0.6」，三个角色 12 张渲染全部正常，没有眼睑撕裂、嘴角拉裂或虹膜脱框。
- **导出与回读**：`face-characters.{blend,glb,vrm}` 导出成功；新场景回读 GLB（0.53 s）与 VRM（10.32 s）均为 **70 个形态键**，13 个新键全部存在，原表情键存在，导入时非零值只有 Basis。
- 总实跑 **63.335 s**（24 张角色/动画渲染 + 3 格式导出 + GLB/VRM 回读），0 API、0 人工。

## 1. 三个角色预设

| 键 | SweetOval | CoolSharp | GenkiRound |
| --- | ---: | ---: | ---: |
| FaceJawWidth | −1.0 | −1.6 | +0.6 |
| FaceChinWidth | −0.65 | −1.2 | +0.3 |
| FaceCheekOut | +0.4 | 0.0 | +0.2 |
| FaceCheekForward | +0.4 | +0.1 | +0.8 |
| FaceHeight | +0.05 | +0.35 | −0.40 |
| FaceTempleWidth | −0.12 | −0.15 | +0.06 |
| FaceChinForward | +0.1 | +0.4 | −0.2 |
| EyeWidth | +1.2 | +0.7 | −0.3 |
| EyeHeight | +1.5 | −0.8 | +0.5 |
| EyeSpacing | +0.3 | −0.2 | +1.2 |
| EyeTilt | 0.0 | +0.8（10°/单位） | −0.7 |
| BrowHeight | +0.4 | −0.2 | +0.7 |
| BrowSpacing | +0.3 | −0.3 | +0.6 |

即：**角色 = 13 个数值**。改一个数字就换一种气质，不需要重做网格；预设本身也只是 JSON 里的一行数字（`face-characters.json → characters`），资产里没有任何"预设"特殊结构。

正面 / 3/4 / 侧面 / 眼部特写：

![三个角色预设：Before / SweetOval / CoolSharp / GenkiRound，正面 / 3-4 / 侧面 / 眼部特写](media/evidence/face-characters/character-presets.png)

### 1.1 可编辑性证明：滑块范围 + 原生求值

| 键 | slider_min | slider_max | 键 | slider_min | slider_max |
| --- | ---: | ---: | --- | ---: | ---: |
| FaceJawWidth | −1.6 | 1.0 | EyeWidth | −0.3 | 1.2 |
| FaceChinWidth | −1.2 | 1.0 | EyeHeight | −0.8 | 1.5 |
| FaceCheekOut | 0.0 | 1.0 | EyeSpacing | −0.2 | 1.2 |
| FaceCheekForward | 0.0 | 1.0 | EyeTilt | −0.7 | 1.0 |
| FaceHeight | −0.4 | 1.0 | BrowHeight | −0.2 | 1.0 |
| FaceTempleWidth | −0.15 | 1.0 | BrowSpacing | −0.3 | 1.0 |
| FaceChinForward | −0.2 | 1.0 | | | |

- 每个角色都把 13 个值写进 Blender，读回 evaluated mesh 与「离线预期的顶点」比较：最大 0.000281 mm。也就是说 **JSON 里写的角色，和你在 Blender 面板里拖出来的是同一个东西**。
- 若把范围留成默认 0–1，CoolSharp 的 `FaceJawWidth = −1.6`、`EyeHeight = −0.8` 会被截断成 0，角色直接退化成 Before——这类"看起来设了、实际没生效"的问题只有靠原生求值复核才能发现。

## 2. 可动画验证（骨骼姿态 + 表情叠加）

三行分别是 T-pose、转头 18° + 眨眼 0.7、歪头 12° + 微笑 0.6；四列是 Before 与三个角色。

![角色 x 动画姿态：Before/SweetOval/CoolSharp/GenkiRound 与 T-pose / 转头+眨眼 / 歪头+微笑](media/evidence/face-characters/character-animation.png)

- 转头与歪头走的是 `J_Bip_C_Head` 骨骼（Armature 修改器），面部形态键与骨骼形变同时生效——**证明这些键不是静态雕刻，而是能进动画管线的通道**。
- 眨眼用模板原生 `Eye_Close = 0.7`，微笑用 `ALL_Joy = 0.6`；三个角色的眼睑/嘴角在新脸型与新眼型上仍闭合自然。
- 侧视图主要被头发遮挡（发际线不变是本轮刻意保留），因此角色差异主要靠正面与 3/4 视角读；这也是「脸型 + 眼型」而不是「换发型」的真实收益边界。

## 3. 权重方案对照：欧氏距离够不够？

上一轮遗留风险是「KD 欧氏距离不看网格连接，可能跨凹陷误导」。本轮把三种权重都算出来对比（`face-characters.json → euclidean_vs_geodesic`）：

| 方案 | 与 2–18 mm 欧氏权重相关 | 权重变化 >0.3 的顶点 | BigRound 皮肤位移最大差 | 平均差 | 嘴唇最大权重 |
| --- | ---: | ---: | ---: | ---: | ---: |
| euclid 2–18 mm（上一轮） | 1.0000 | 0 | 0.00 mm | 0.00 mm | 0.000 |
| euclid 6–20 mm（本轮采用） | 0.9898 | 6 | 1.92 mm | 0.08 mm | 0.000 |
| geodesic 4–25 mm（网格 Dijkstra） | 0.8141 | 94 | 6.52 mm | 0.52 mm | 0.000 |

- Dijkstra 只在 **94 / 780** 个皮肤顶点上偏离欧氏（12%），全部落在眼睑与鼻侧这一圈；对最大位移的影响 6.5 mm，属于「不改观感但改数值」的量级。
- 另做内半径 A/B（6 mm / 10 mm / 14 mm 刚性圈），眼部特写几乎无差别——说明当前形变的主要视觉误差**不来自权重场**，而来自眼部件本身是刚体卡片（见 §4）。
- 结论：本轮继续用欧氏权重（快、可解释、嘴唇为 0），把 Dijkstra 作为「眼睑要做独立修正键时」的备选，而不是现在就换。

## 4. 限制与风险（本轮最需要知道的）

- **眼白/眼线是扁平卡片**：眼宽超过约 +0.8 单位后，眼白卡片的内侧直边会在眼部特写里露出一个小白楔形（`character-presets.png` 第四行可见）。这是几何资产限制，不是权重问题；修法要改眼线/眼白卡片（加宽眼线或把眼白内角做圆弧），不在滑块范围内。
- **眉毛是刚体卡片**：`BrowHeight/BrowSpacing` 只平移眉毛，不带动额头皮肤。当前 3.6 mm 幅度下可读；再大就会出现眉毛与额头分离的感觉。
- **动画只验了 3 个静帧/角色**：没有做完整 VRM 动画片段、口型同步、眼球注视（EyeLook）与眼型键的联合测试；`EyeLook`（眼球转动）与本轮眼型键叠加未验证。
- **回读只验键名/数量**：GLB/VRM 回读确认 70 键与 13 个新键存在、导入值为 0，但没有在运行时（three-vrm / Unity）验证表情绑定与权重。
- **未做鼻子/嘴唇/发际线**：侧脸差异仍小；三个角色的辨识度主要来自正面轮廓+眼型。

## 5. 复现

```bash
cd /home/user/motion-studio

# 三个角色 + 权重对照 + 动画验证 + 导出回读（约 64 s；不加 --factory-startup）
/home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/probe_face_characters.py -- \
  --vrm build/round4/jk-girl-cc0.blend \
  --workdir build/round6/face-characters \
  --evidence-dir docs/media/evidence/face-characters \
  --out build/round6/face-characters/face-characters.json

cp build/round6/face-characters/face-characters.json docs/media/evidence/face-characters/
python3 -m unittest tests.test_face_characters tests.test_face_sliders tests.test_face_shaping tests.test_docs
python3 scripts/doc_contract.py --check
```

- 交付资产（ignored 构建物）：`build/round6/face-characters/face-characters.blend`（15.70 MB）/ `.glb`（13.65 MB）/ `.vrm`（18.58 MB）。打开 `.blend` 选中 `Face` → Shape Keys 面板拖动 13 个键即可复现三个角色；预设数值见 `face-characters.json → characters`。
- 复现坑：脚本复用 `probe_face_sliders.py` 的常量与函数（`FACE_PRESETS` / `EYE_PRESETS` / `build_eye_groups` / `make_eye_key_deltas`），改预设只需改这两个模块里的字典；姿态验证前必须 `pose.bones["J_Bip_C_Head"].rotation_mode = "XYZ"`，否则四元数模式下改 `rotation_euler` 无效。
- 本轮不写任何自定义驱动器：三个角色的"预设"只是键值，导出后依然是最普通的 Blender/VRM 形态键。
