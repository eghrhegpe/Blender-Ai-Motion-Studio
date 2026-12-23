# 脸型研究：MPFB CC0 形态资产实跑 + CC0 VRM 三种脸型预设

> 状态：实验记录（2026-12-23）。接续 `docs/HAIR-STRAND-STYLING.md` 与 `docs/VRM-TEMPLATE-ECOSYSTEM.md`。
>
> 目标：下一轮转入脸型创作。先实跑 MakeHuman/MPFB 的成熟形态资产（F1），理解语义滑块如何改变下颌/脸颊/颧骨/下巴；再在现有 CC0 VRM 模板上用 Blender 原生形态键做三种有辨识度的脸型预设（F2），保留眼睛、眼睑、嘴唇、眉毛、表情键与材质贴图关系。不建捏脸引擎、编辑器或参数 DSL，不做跨拓扑形变迁移（F3）。

## 0. 结论

- **F1 已实跑**：在 MPFB 2.0.18 新建的 19,158 v / 18,486 四边面人体上，实际加载并量测了 **15 个 CC0 原生脸型 target**（head / cheek / chin / forehead）。它们是高度局部化的语义形变：例如 `l-cheek-volume-incr` 仅移动 210 顶点、最大 9.46 mm；`chin-width-decr` 移动 142 顶点、最大 5.11 mm；`chin-prominent-incr` 移动 116 顶点、最大 11.9 mm；`head-diamond` 移动 645 顶点、最大 22.42 mm。**语义 target 是几十到几百个点的局部形变，不是整体缩放。**
- **F1 三套 MPFB 预设**：Oval（head-oval 1.0 + chin-width-decr 0.5 + cheek-volume-incr 0.3×2）移动 2,381 v、最大 15.87 mm；SharpV（head-diamond + chin-width-decr + cheek-bones-incr + chin-prominent-incr）移动 834 v、最大 22.42 mm；RoundYouth（head-round + cheek-volume-incr 0.8×2 + chin-height-decr 0.5）移动 2,283 v、最大 12.30 mm。渲染显示三种头脸轮廓差异明确（见 MPFB 对照图）。
- **F2 已实跑**：在当前 CC0 JK 模板 `Face` 上新增 3 个可叠加形态键 `FacePreset_Oval` / `FacePreset_SharpV` / `FacePreset_RoundYouth`，只编辑 780 个 `Face_00_SKIN` 顶点中的 361–369 个，使用“到非皮肤特征（眼睛/眼线/睫毛/眉毛/嘴唇）的欧氏距离”做比例编辑式保护衰减：**非皮肤顶点最大位移 0.000 mm**，靠近特征的皮肤顶点最大位移 ≤0.031 mm；原有 57 个形态键（含 Basis）、`Joy` / `Surprised` 顶点数据哈希不变，材质槽与全部贴图名不变，拓扑不变。
- **实测脸型比例变化**（正面皮肤，眼到下巴高度 / 上颊宽 / 下颌宽 / 下颏宽）：

| 预设 | 眼→下巴高 | 上颊宽 | 下颌宽 | 下颏宽 | 最大位移 |
| --- | --- | --- | --- | --- | --- |
| Before | 92.09 mm | 149.83 mm | 119.95 mm | 72.95 mm | 0 |
| **Oval 鹅蛋脸** | 92.55 mm | 143.60 mm | **111.31 mm (−7.2%)** | 68.82 mm | 5.11 mm |
| **SharpV 瓜子/御姐脸** | **95.31 mm (+3.5%)** | **134.93 mm (−10.0%)** | **100.75 mm (−16.0%)** | **65.11 mm (−10.7%)** | 11.00 mm |
| **RoundYouth 圆幼脸** | **88.40 mm (−4.0%)** | 156.96 mm (+4.8%) | **128.82 mm (+7.4%)** | **76.12 mm (+4.3%)** | 9.30 mm |

- **视觉结果**：Oval 下颌更柔和；SharpV 脸更窄长、下颌收尖；RoundYouth 下颌更宽、下脸更短、脸颊更饱满。3/4 视角下三种预设的耳朵/眼睛/嘴唇位置与材质关系保持，未出现眼睛错位或嘴唇拉扯。
- **总实跑 42.032 s**（MPFB 渲染 + VRM 12 张渲染 + `.blend`/`.glb` 导出），0 API、0 人工。产出 `mpfb-face-presets.{blend,glb}` 与 `face-presets.{blend,glb}`。

## 1. F1：MPFB 成熟形态资产实际运行

脚本使用 `TargetService.load_target(human, <target>.target.gz, weight=...)` 逐个加载内置 CC0 目标包，保持 MPFB 原生人体不变。量测对象为 `build/round6/face-shaping/mpfb-face-presets.*`，数据在 `face-shaping.json → mpfb_f1.primitive_targets`。

| 目标 | 移动顶点 | 最大位移 | 含义 |
| --- | ---: | ---: | --- |
| `head/head-oval` | 2,143 | 15.87 mm | 整体头形偏鹅蛋（改整个头轮廓，非局部） |
| `head/head-round` | 1,974 | 12.30 mm | 整体更圆 |
| `head/head-diamond` | 645 | 22.42 mm | 颧骨/太阳穴外扩 + 下巴收尖 |
| `cheek/l-cheek-volume-incr` | 210 | 9.46 mm | 单侧脸颊体积，仅局部鼓出 |
| `cheek/l-cheek-bones-incr` | 59 | 8.10 mm | 单侧颧骨，极局部 |
| `chin/chin-width-incr` | 198 | 11.90 mm | 下巴横向加宽 |
| `chin/chin-width-decr` | 142 | 5.11 mm | 下巴收窄 |
| `chin/chin-height-incr` | 555 | 20.50 mm | 下巴纵向拉长（均值位移最大 14.47 mm） |
| `chin/chin-height-decr` | 265 | 9.90 mm | 下巴缩短 |
| `chin/chin-prominent-incr` | 116 | 11.90 mm | 下巴前突 |
| `forehead/forehead-temple-incr` | 334 | 6.50 mm | 太阳穴/额角加宽 |
| `forehead/forehead-temple-decr` | 90 | 8.10 mm | 太阳穴收窄 |

**观察到的组织规律**：

1. **大形由 `head-*` 负责，局部特征由 `cheek/chin/forehead` 微调**。这与游戏捏脸的分层一致：先头形/比例，再局部器官；把 `head-oval` 与 `chin-width-decr` 叠起来，才是可读的“鹅蛋脸”。
2. **左右分开**（`l-cheek-*` / `r-cheek-*`），天然支持不对称微调。
3. **位移上限大多在 5–22 mm**（相对于 1.66 m 人体），而不是夸张形变；视觉辨识度来自多个小幅局部变化的组合。
4. **它们只对 MakeHuman 自己的 19,158 顶点拓扑有意义**。不能把这些顶点位移复制到 VRM `Face`（2,054 v，且只有 780 个皮肤顶点、其余是眼/嘴/眉/睫毛独立材质层）。因此下一步只能迁移“语义比例 + 区域选择 + 保护衰减”的知识，不能迁移顶点数组。

MPFB 三预设视觉对照（Clay 无贴图，仅用于看形态）：

（MPFB 三套脸型预设对照 Before / Oval / SharpV / RoundYouth 的 PNG 未纳入仓库，数值见 `media/evidence/face-shaping/face-shaping.json`。）

## 2. F2：在 CC0 VRM 模板上制作三种脸型形态键

输入：`build/round4/jk-girl-cc0.blend`（R2a CC0 JK 模板）。

### 2.1 区域与保护掩码

- `Face` 材质槽 9 个：FaceMouth / EyeWhite / FaceEyeline / FaceEyelash / FaceBrow / EyeIris / EyeHighlight / Face_SKIN / EyeExtra。**只允许 `Face_00_SKIN` 顶点移动**；其余材质顶点 `non_skin_max_displacement_mm = 0.000`。
- 对每个皮肤顶点，用 KD-tree 求它到最近非皮肤顶点的距离，映射 `protect = smoothstep(1.5 mm, 9 mm, d)`；眼睑/嘴唇/眉眼附近皮肤自动冻结，外侧平滑过渡。
- `frontness` 只取面部前侧（`y < -0.005`，平滑到 0），不动后脑与耳朵。
- 以 `EyeIris` 质心为眼线高度 `eye_z`、皮肤最低点为下巴 `chin_z`，归一化 `t=(eye_z−z)/(eye_z−chin_z)`，构造五个比例编辑式权重：
  - `jaw_mask`：眼线以下、外侧下颌区；
  - `chin_mask`：`t≥0.5` 的下巴中心区；
  - `cheek_mask`：`t≈0.30`、横向 0.62 的 gaussian 区域；
  - `height_mask`：眼线以下整体纵向；
  - `temple_mask`：眼线上方 0.2–0.65 个头高外侧。
- 每个预设作用在**皮肤顶点**上：
  - `x *= 1 + jaw_scale·jaw + chin_scale·chin + temple_scale·temple`；
  - `x += sign(x)·cheek_out_m·cheek`；
  - `y -= cheek_forward_m·cheek + chin_forward_m·chin`；
  - `z += (z−eye_z)·height_delta·height`。
- 结果按原世界坐标的 `Basis` 写入独立形态键；三个预设互不修改彼此，由 Blender 原生相对形态键求值。

### 2.2 预设参数与实测

| 预设 | jaw / chin / temple scale | cheek_out / forward | height_delta | 移动皮肤顶点 | 最大位移 | 近特征最大位移 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| Oval | −0.10 / −0.065 / −0.012 | 4 mm / 4 mm | +0.005 | 367 | 5.11 mm | 0.014 mm |
| SharpV | −0.16 / −0.12 / −0.015 | 0 mm / 1 mm | +0.035 | 361 | 11.00 mm | 0.020 mm |
| RoundYouth | +0.060 / +0.030 / +0.006 | 2 mm / 8 mm | −0.040 | 369 | 9.30 mm | 0.031 mm |

> 调整记录：最初 RoundYouth 用 `cheek_out=6–14 mm` 时，3/4 视角出现头发侧鬓与脸颊交面黑边；把侧向扩展压到 2 mm、主要用下颌宽度 + 下脸缩短 + 脸颊前向体积表达圆脸，黑边消失。这是真实视觉对照发现并修正的问题，说明“二次元脸型”必须先过与既有头发的兼容关。

### 2.3 不变量（机器核对）

- `orig_shape_key_count_including_basis=57`，新增 3 键后 `60`，`orig_keys_preserved=true`；
- `Basis`、`Face.M_F00_000_00_Fcl_ALL_Joy`、`Face.M_F00_000_00_Fcl_ALL_Surprised` 顶点坐标字节哈希均不变；
- `materials_unchanged=true`，`images_unchanged=true`，`topology_unchanged=true`；
- 非皮肤材质顶点最大位移 **0.000 mm**（眼睛、眼线、睫毛、眉毛、嘴唇、口腔、虹膜、高光、EyeExtra 全部冻结）。
- 渲染前视变化像素（阈值 0.004）：Oval 2,426 px、SharpV 7,739 px、RoundYouth 6,470 px（480×480）；差异集中在脸缘与下颌，非全图噪声。

VRM 三预设对照（正面 / 3/4 / 侧面，原材质与灯光）：

（CC0 VRM 脸型预设对照 Before / Oval / SharpV / RoundYouth 的 PNG 未纳入仓库，数值见 `media/evidence/face-shaping/face-shaping.json`。）

## 3. F3 为什么不直接做跨拓扑迁移

- MPFB 与 VRM 的顶点数、拓扑、UV、美术比例都不同；相同顶点数也不代表相同解剖语义。把 MPFB `Δv` 硬套到 VRM 会得到错位面部。
- 本轮实际验证了可行替代：**从 MPFB 目标里提取语义与量级（局部 5–20 mm、先大形后局部），在 VRM 上按解剖区域重新生成低幅形态键，并用特征保护保证眼睛/嘴唇/表情不动。**
- F3（基于标志点/稠密对应的跨拓扑形变迁移）本轮**未实现**；从本轮结果看，对二次元模板直接做区域形态键已足够产出 3 种辨识度脸型，迁移算法只在要批量搬专业写实脸型到二次元时才值得投入。来源背景：MakeHuman/MPFB 资产包 CC0 说明与 MPFB 2 技术介绍见 `VRM-TEMPLATE-ECOSYSTEM.md` 与文末链接。

## 4. 限制与风险

- **只做脸形轮廓**：不改五官位置/眼型/鼻型/唇形，也不改刘海或发际线；表情键未做与预设叠加的动画回放测试（仅验证坐标哈希不变）。
- **二次元与写实比例不同**：MPFB 目标位移量（最大 22 mm）只作为量级参考，VRM 预设参数是按当前模板 780 个皮肤顶点手调的，不是自动映射；换角色/换美术比例需要重调。
- **近特征保护会限制鼻/唇附近形变**：当前预设集中在脸缘/下颌/下巴/脸颊，不处理鼻梁、眼窝、嘴唇；这些若要改，需要更细的面部语义分区，并接受重新检查眼睑/嘴形。
- **RoundYouth 的侧向脸颊扩展上限由头发碰撞决定**：本资产侧鬓位置紧贴脸颊，超过约 3–6 mm 就会出黑边；更圆的脸需要同时调整发型或改头发/脸部层级关系。
- **仍无 VRM 往返验证**：`.blend` 与 `.glb` 已导出；未在新进程重导入 VRM，也未检查 GLB morph target 名称/权重；表情键与新增键在 VRM 导出器中的名称截断/排序尚未测试。
- **静态 rest 姿态、CPU Cycles 8 采样**：观感对照仅 480×480/360 缩略图，未做高采样美术验收。

## 5. 复现

```bash
cd /home/user/motion-studio

# 先确认模板存在；不存在则按 docs/R2-VROID-CC0-EDITABILITY.md 用 run_r2a_vrm.py 生成
ls build/round4/jk-girl-cc0.blend

# 一次性实跑 MPFB F1 + VRM F2（约 42 s；不加 --factory-startup）
/home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/probe_face_shaping.py -- \
  --vrm build/round4/jk-girl-cc0.blend \
  --workdir build/round6/face-shaping \
  --evidence-dir docs/media/evidence/face-shaping \
  --out build/round6/face-shaping/face-shaping.json

cp build/round6/face-shaping/face-shaping.json docs/media/evidence/face-shaping/
python3 -m unittest tests.test_face_shaping tests.test_docs
python3 scripts/doc_contract.py --check
```

复现坑：

- MPFB 必须使用用户配置里已安装的扩展（不传 `--factory-startup`），并先 `read_homefile(use_empty=True)`；脚本从 `bl_ext.user_default.mpfb.services.targetservice` 导入 `TargetService`。
- MPFB 人体带 mask 等修改器，求值后顶点数会变（19,158 → 13,380），不要用 evaluated mesh 对比基础顶点；脚本直接累加已加载 target key 的局部坐标差。
- `TargetService.load_target(..., name=...)` 返回的 shape key 必须记住并用 `human.shape_key_remove(k)` 清理，再加载下一套预设，否则新键会叠加。
- VRM 侧不要对整个 `Face` 网格做 Lattice/比例编辑：会把 EyeIris/EyeWhite/FaceMouth 等一起带动；本脚本把效果限制在 `Face_00_SKIN` 并用 KD 距离保护非皮肤特征。
- 3/4 视角必须检查头发侧鬓与脸颊交面；RoundYouth 初版因 `cheek_out` 过大产生黑边，当前参数已修正。

## 6. 来源

- MPFB / MakeHuman 资产包（CC0 核心资产与 target packs）— https://static.makehumancommunity.org/assets/assetpacks.html
- MPFB 2 代码 GPLv3 + 核心资产 CC0 说明 — https://irendering.net/exploring-new-plugin-mpfb-2-for-rendering-in-blender/
- Blender 形态键基础（Shape Keys，相对键/绝对值由 Blender 原生求值）— https://docs.blender.org/manual/en/latest/animation/shape_keys/shape_keys_and_basics.html
- 上一轮发束与亮度改色记录（含 VRoid/MakeHuman 背景）— `docs/HAIR-STRAND-STYLING.md`、`docs/VRM-TEMPLATE-ECOSYSTEM.md`

## 7. 后续修正（2026-12-23）

源码审核后已修正并重跑（详见 [FACE-SLIDERS.md](FACE-SLIDERS.md) §4）：

- `topology_unchanged` 从恒真的面数自比较改为顶点数+面数+边连接哈希三重比较（`edge_topology_hash_unchanged=true`）；
- 可编辑皮肤顶点改为仅隶属 `Face_00_SKIN` 的独占顶点，材质共享边界顶点排除并计数（本资产 780 独占 / 0 共享边界）；
- MPFB 预设 target 键保留到保存之后，`mpfb-face-presets.blend` 含全部 24 个预设键（保存前 value 归零）；
- 修正后几何读数不变：下颌宽 111.31 / 100.75 / 128.82 mm，最大位移 5.11 / 11.00 / 9.30 mm；重跑总耗时 59.1 s。
