# 面部语义滑块与眼型控制：从三个预设到 11 个 Blender 原生形态键

> **2026-12-23 原生求值复核（重要）**：下述 v1 JSON 数值来自原始 NumPy 目标，
> 并非当时实际 Blender 滑块输出。旧脚本未设置新形态键的 slider_min/max，
> 默认范围 [0,1] 截掉了负值及大于 1 的预设值。故原 v1 三张图仅为历史证据，
> 不能用来证明所列目标实际生效。修订脚本现在以各项预设覆盖范围初始化滑块，
> 核对赋值回读及依赖图求值顶点，异常直接终止。
>
> 独立 V06 真实角色复核（同一 CC0 VRoid 面部、冻结输入、Blender 4.3.2，
> 不是原 R2a 文件的重新导出）：2,054 顶点、57 个原始形态键坐标逐字节保留，
> 新增 11 键。旧 SharpV 最大顶点偏差 10.951 mm，下颌宽 119.95 mm
> 而非 100.75 mm；修订后六种预设最大差 0.000169 mm。
> 27 组脸型×眼型×Joy/眨眼/中性实际求值最大差 0.000236 mm，
> 保存重开后六种预设和回零最大差 0.000169 mm。
> 这些为坐标一致性，不等同于眨眼完全闭合、碰撞或美术验收。
> 实际正面图还发现 BigRound 与全眨眼相加时露出橙色虹膜（原眼型全眨眼无此明显缝）。
> 临时试验用同一眼型变换施于眨眼终态，加入组合交叉项，最大校正 4.798 mm；
> Blender 求值差 0.000196 mm，正面图中漏出的虹膜消失。该校正仅用于实验图，
> 未进入交付的 68 键资产；不能外推到其他眼型、半眨眼或 VRM 运行时。
>
> [原生复核数值](media/evidence/face-sliders/native-audit.json) ·
> [对照渲染](media/evidence/face-sliders/native-before-after.webp)。
> 复现：`python tests/test_face_slider_native.py`（无头像依赖的真实 Blender 负控、
> 保存重开）；持有上轮 V06 资产时执行
> `blender -b V06-character-performance.blend -t 2 --python-exit-code 1 -P workbench/r-experiments/audit_face_slider_native.py -- --out build/face-native`。
> 原 R2a 的完整三格式重新导出、VRM runtime 表情绑定与正负值可移植性仍待验证；
> 原 v1 JSON/PNG 保留，不覆盖其证据来源。

> 状态：实验记录（2026-12-23）。接续 `docs/FACE-SHAPING.md`。
>
> 目标：把上一轮 3 个脸型预设拆成 7 个独立脸型形态键，新增 4 个高价值眼型形态键（宽、高、眼距、眼角倾斜），验证“独立键组合 == 预设”、脸型×表情（微笑/惊讶/眨眼）叠加、GLB/VRM 回读；顺手修正上一轮源码审核发现的三个问题。不新增捏脸引擎、DSL 或网页编辑器。

## 0. 结论

- **11 个独立形态键直接落在 `Face` 上**：7 个脸型键（`FaceJawWidth` / `FaceChinWidth` / `FaceCheekOut` / `FaceCheekForward` / `FaceHeight` / `FaceTempleWidth` / `FaceChinForward`）+ 4 个眼型键（`EyeWidth` / `EyeHeight` / `EyeSpacing` / `EyeTilt`）。在 Blender Shape Keys 面板可单独拖动，预设只是键值组合。
- **线性验证**：用独立键按预设值叠加，和上一轮直接公式生成的 Oval / SharpV / RoundYouth 相比，最大坐标差 **0.000000 mm**（三个预设均为 0）。下颌宽/脸高等几何读数与上一轮完全一致（下颌宽 111.31 / 100.75 / 128.82 mm；眼到下巴高 92.55 / 95.31 / 88.40 mm）。
- **眼型控制有效且受控**：眼复合体包含 EyeWhite / Eyeline / Eyelash / EyeIris / EyeHighlight / EyeExtra 共 778 顶点；3 个眼预设各移动 1,014 顶点（778 眼部件 + 236 周围皮肤），最大位移 6.21–7.63 mm。**嘴唇、眉毛、远离眼睛的皮肤位移均为 0.000 mm**；眼睑/眼线/睫毛随眼白与虹膜一起形变，未见撕裂或虹膜脱框。
- **脸型×表情可叠加**：在 Before / SharpV / RoundYouth 上实际组合 `Joy 0.8`、`Surprised 0.8`、`Blink 1.0` 共 12 张渲染，五官位置与脸缘未出现明显撕裂/穿插；当前幅度下不需要局部修正形态键。
- **导出与回读通过**：`face-sliders.blend`（15.69 MB）/ `.glb`（13.62 MB）/ `.vrm`（18.48 MB）均导出；新进程回读 GLB 与 VRM 均为 **68 个形态键（含 Basis）**，11 个新键与 `ALL_Joy` / `ALL_Surprised` / `EYE_Close` 名称全部存在。
- **上一轮问题已修正**：`topology_unchanged` 改为顶点数+面数+边连接哈希三重比较；皮肤可编辑集改为“仅隶属皮肤材质的独占顶点”，共享材质边界顶点被排除（本资产实测 0 个共享边界顶点，逻辑对其它资产生效）；MPFB 生成的 24 个预设 target 键不再在保存前删除，`mpfb-face-presets.blend` 中保留全部 24 个键。
- 总实跑 **111.277 s**（40 张渲染 + 3 格式导出 + GLB/VRM 回读），0 API、0 人工。

## 1. 脸型：7 个独立语义键

单位约定（`value=+1` 时的效果；负值反向）：

| 形态键 | value=1 的效果 | 最大位移@1 | 预设值 Oval / SharpV / RoundYouth |
| --- | --- | ---: | --- |
| `FaceJawWidth` | 下颌横向加宽 10%（`x += 0.10·x·jaw_mask`） | 6.84 mm | −1.0 / −1.6 / +0.6 |
| `FaceChinWidth` | 下巴横向加宽 10% | 1.29 mm | −0.65 / −1.2 / +0.3 |
| `FaceCheekOut` | 脸颊侧向外扩 10 mm | 9.99 mm | +0.4 / 0.0 / +0.2 |
| `FaceCheekForward` | 脸颊前向 10 mm | 9.99 mm | +0.4 / +0.1 / +0.8 |
| `FaceHeight` | 下脸长度 +10% | 9.21 mm | +0.05 / +0.35 / −0.40 |
| `FaceTempleWidth` | 太阳穴横向加宽 10% | 8.26 mm | −0.12 / −0.15 / +0.06 |
| `FaceChinForward` | 下巴前向 10 mm | 10.00 mm | +0.1 / +0.4 / −0.2 |

- 全部只作用于 `Face_00_SKIN` 独占顶点（780 个）；非皮肤顶点、嘴唇、眉毛位移 0.000 mm。
- 独立键组合与直接公式最大差 0.0 mm：`Oval 5.11 mm / SharpV 11.00 mm / RoundYouth 9.30 mm` 最大位移保持不变。
- 视觉对照与上一轮一致：Oval 下颌更柔和，SharpV 更窄长、下颌收尖，RoundYouth 更宽更短更圆（3/4 视角侧鬓黑边维持已修正状态）。

![独立形态键组合的脸型预设：Before / Oval / SharpV / RoundYouth，正面 / 3/4 / 侧面](media/evidence/face-sliders/face-sliders-presets.png)

## 2. 眼型：4 个独立键 + 3 个预设

### 2.1 参与部件与权重

- 眼复合体：所有隶属 `EyeWhite` / `FaceEyeline` / `FaceEyelash` / `EyeIris` / `EyeHighlight` / `EyeExtra` 的顶点，共 778 个；左右眼各按虹膜中心 `cx, cz` 建立中心（左 `(-0.0419, 1.4465)`，右 `(0.0414, 1.4465)`）。
- 周围皮肤：以该侧眼复合体为 KD-tree，`w = 1 - smoothstep(2 mm, 18 mm, 欧氏距离)`；眼睑/眼角皮肤随眼部件同步移动；嘴唇 386 v、眉毛 110 v 完全冻结（位移 0.000 mm）；远离眼睛的皮肤位移 0.000 mm。
- 眼复合体本身权重=1；`EyeTilt` 是绕各眼中心的垂直剪切（`z += tan(10°)·(x−cx)·sign(cx)`），正角度外眼角上挑、内眼角下压。

| 形态键 | value=1 的效果 | 最大位移@1 |
| --- | --- | ---: |
| `EyeWidth` | 眼宽 ±10%（围绕各眼中心） | 5.24 mm |
| `EyeHeight` | 眼高 ±10% | 2.72 mm |
| `EyeSpacing` | 双眼各向外/内移 2 mm | 2.00 mm |
| `EyeTilt` | 眼角倾斜 10°（垂直剪切） | 9.23 mm |

### 2.2 眼预设实测

| 预设 | 键值（Width/Height/Spacing/Tilt） | 单眼包围盒宽 | 单眼包围盒高 | 内眼角间距 | EyeWhite 总宽/高 | 最大位移 |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| Before | 0 / 0 / 0 / 0 | 83.51 mm | 49.48 mm | 21.02 mm | 133.97 / 33.95 mm | — |
| **BigRound** | +1.2 / +1.5 / +0.3 / 0 | **93.54 mm (+12.0%)** | **56.90 mm (+15.0%)** | 14.74 mm | 141.25 / 39.04 mm | 6.94 mm |
| **SharpCat** | +0.7 / −0.8 / −0.2 / +0.8 | 89.36 mm | **44.45 mm (−10.2%)** | 15.86 mm | 136.72 / 29.59 mm | 7.63 mm |
| **WideDroop** | −0.3 / +0.5 / +1.2 / −0.7 | 81.01 mm | **55.22 mm (+11.6%)** | **27.69 mm (+31.7%)** | 137.25 / 37.08 mm | 6.21 mm |

> 包围盒来自眼复合体（含眼线/睫毛/高光），是几何代理，不等同于“睁眼裂宽”。BigRound 因放大后内眼角向中心靠拢，内间距从 21.0 变为 14.7 mm；WideDroop 通过 +2.4 mm×2 外移拉大到 27.7 mm。三者视觉辨识明显：大圆眼、上挑窄眼、宽距下垂眼；3/4 与侧面未见眼球/眼线脱离或穿出眼窝。

![眼型预设：Before / BigRound / SharpCat / WideDroop，正面 / 3/4 / 侧面 / 眼部特写](media/evidence/face-sliders/eye-shape-presets.png)

## 3. 脸型 × 表情组合

实际组合 Before / SharpV / RoundYouth × `Neutral` / `Joy 0.8` / `Surprised 0.8` / `Blink 1.0`（`Eye_Close`），共 12 张正面渲染：

- **Joy 0.8**：SharpV 与 RoundYouth 的笑眼、嘴形、眉毛均正常出现；下脸/脸颊新形变没有把嘴角拉裂，眼睑闭合后仍留在眼眶内。
- **Surprised 0.8**：眼睛睁大、嘴张圆、眉抬高；SharpV 的窄脸与 RoundYouth 的圆脸均可读，没有瞳孔脱框。
- **Blink 1.0**：闭眼线连续；SharpV / RoundYouth 的眼睑与眼角皮肤跟随正常。
- 结论：在本轮幅度（脸型键 ≤±1.6、表情 0.8–1.0）下，Blender 原生相对形态键的线性叠加在视觉和几何上均可接受，**暂不需要编写局部修正键**；更大表情幅度/眼型预设叠加仍需下一轮压力测试。

![脸型 × 表情组合：Before / SharpV / RoundYouth 与 Neutral / Joy / Surprised / Blink](media/evidence/face-sliders/face-expression-combos.png)

## 4. 源码审核问题修正（`probe_face_shaping.py` 与 `probe_face_sliders.py`）

| 问题 | 修正 | 新证据 |
| --- | --- | --- |
| `topology_unchanged` 第二项 `len(me.polygons)==len(me.polygons)` 恒真 | 保存初始顶点数/面数/边连接数组哈希，结束后三重比较 | `true`，`edge_topology_hash_unchanged=true` |
| 皮肤顶点集合含共享材质边界，可能误编辑边界 | 只允许“所有关联面均为皮肤材质”的独占顶点；共享边界顶点排除并计数 | 本资产 780 独占皮肤顶点、0 共享边界顶点；逻辑已对其它资产生效 |
| MPFB 预设渲染后删除键再保存，资产不含预设键 | 一次性加载并保留 24 个预设 target 键，仅切换 value；保存前全部归零 | `mpfb-face-presets.blend` 内 `saved_shape_key_names` 24 个 |
| 上一轮未做 VRM/GLB 回读 | 新脚本导出 `.blend/.glb/.vrm` 并在新场景回读 | GLB 0.64 s / VRM 10.15 s，均 68 键，11 新键 + Joy/Surprised/Close 全部存在 |

说明：上一轮 `FACE-SHAPING.md` 的几何读数在修正后重新实跑保持一致（`face-shaping.json` 已更新；MPFB 3 预设键值 0 时不改变渲染）。

## 5. 限制与风险

- **眼型衰减仍是欧氏距离**：未使用网格边图 Dijkstra / 手工语义顶点组；在当前连续表面和无共享边界下未出现撕裂，但在上下眼睑距离很近的拓扑上可能误选。下一步若做眼睑褶皱/双眼皮，应改用曲面距离或人工顶点组。
- **眼预设移动了约 1,014 个顶点**（包括 236 个周围皮肤）；当前 4 个参数是线性场（缩放/平移/剪切），不是专业眼睑曲线拟合；`EyeTilt` 会轻微剪切虹膜/高光形状。
- **眉毛保持固定**：眼距眼高变化时眉毛不跟随；当前幅度下可读，但大眼预设下眉眼距离会显得略宽，后续可加 `EyebrowHeight` 独立键。
- **表情测试是静帧组合**：未做眨眼/微笑动画曲线、口型同步、眼球注视（EyeLook）与眼型键的联合测试；未生成局部修正键。
- **回读只验名称/数量**：GLB/VRM 回读已确认 68 个形态键与名称，但未在引擎/VRM 运行时验证表情绑定、权重和 11 个新键的默认值。
- **仍只做脸型轮廓与眼复合体基本形变**：不含鼻型、唇形、眉形、发际线联合设计；脸型×眼型同时叠加尚未做专门视觉对照（理论上线性独立，但未跑图）。

## 6. 复现与资产

```bash
cd /home/user/motion-studio

# 上一轮脸型研究（修正版，约 60 s；更新 face-shaping.json / MPFB 预设键保留）
/home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/probe_face_shaping.py -- \
  --vrm build/round4/jk-girl-cc0.blend \
  --workdir build/round6/face-shaping \
  --evidence-dir docs/media/evidence/face-shaping \
  --out build/round6/face-shaping/face-shaping.json

# 本轮独立滑块 + 眼型 + 表情组合 + 回读（约 111 s；不加 --factory-startup）
/home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/probe_face_sliders.py -- \
  --vrm build/round4/jk-girl-cc0.blend \
  --workdir build/round6/face-sliders \
  --evidence-dir docs/media/evidence/face-sliders \
  --out build/round6/face-sliders/face-sliders.json

cp build/round6/face-sliders/face-sliders.json docs/media/evidence/face-sliders/
python3 -m unittest tests.test_face_sliders tests.test_face_shaping tests.test_docs
python3 scripts/doc_contract.py --check
```

- 交付资产（ignored 构建物）：`build/round6/face-sliders/face-sliders.blend`、`face-sliders.glb`、`face-sliders.vrm`；在 Blender 中打开 `.blend`，选中 `Face` → Shape Keys 面板即可拖动 11 个新键；预设值见 `face-sliders.json → face_presets / eye_presets`。
- 复现坑：`FACE_KEY_UNITS` 中 `FaceCheekForward` / `FaceChinForward` 的 y 位移单位带负号（前向为 −Y），传入旧 `apply_vrm_preset` 的 `params` 时必须取绝对值，否则会双重取负导致 8–16 mm 假差异；当前脚本已用 `abs(...)` 修正并实测差 0.0 mm。
- 眼睛材质名通过 `EyeWhite / FaceEyeline / FaceEyelash / EyeIris / EyeHighlight / EyeExtra` 识别；`FaceBrow` 与 `FaceMouth` 不参与眼型位移。
