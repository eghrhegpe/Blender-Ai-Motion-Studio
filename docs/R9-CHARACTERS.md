# R9：从「三个捏脸存档」到三个独立二次元角色

> 状态：实验记录（2026-12-23）。接续 `docs/FACE-CHARACTERS.md`。
>
> 上一轮的结论是：13 个原生形态键能做出三个可动画的脸，但**三者仍像同一个角色的三张捏脸存档**，而且保存前把键值清零，交付的只是「支持三套预设的母版」。本轮的目标不是继续加滑块，而是把差异做到**发型轮廓、发色、虹膜、配饰色**上，并且让三个角色以**独立资产**的形式存在（身份固化进 Basis，保留全部表情键）。

## 0. 结论

| 项 | 结果 |
| --- | --- |
| 独立资产 | 3 套 `{SweetOval, CoolSharp, GenkiRound}.{blend,glb,vrm}`，每套 **57 个形态键（含 Basis）** |
| 身份固化 | 身份位移写进 Basis **和所有其它键**，`identity_basis_error_mm = 0.000179`，表情相对位移不变（Joy 0.000221 / Surprised 0.000226 / Blink 0.000179 mm） |
| 用户点名的缺陷已修 | 保存前不再 `set_key_values(face, {})` 清零；13 个中间预设键被**烘焙后删除**（70 → 57），身份活在 rest 网格里 |
| 回读 | GLB 0.44–0.58 s、VRM 10.0–11.6 s，均 57 键、`Joy/Surprised/Eye_Close` 全在、`rest_bbox_delta_mm = 0.0` |
| 发型 | bob（删尾部＋缩短前侧发，6762 v）/ long（尾部 ×1.55，10028 v）/ side（单侧马尾＋曲线呆毛，8679 v），三者顶点数、连通片数都不同 |
| 配色 | 首次只改 Base Color 贴图 → **发色几乎不变**（见 A/B）；改为亮度重建贴图 + MToon `Shade Color` 因子后生效：粉 / 藏青 / 暖栗 |
| 轮廓 | 去色灰模 IoU 0.924–0.971，**躯干轮廓几乎完全重合，差异集中在发区**（这正是本轮仍待补的地方） |
| 表演 | 24 帧 / 12 fps：转头 15° → 眨眼 → 微笑 → 回正，每角色一段 mp4 |
| 成本 | 单次全流程 **179.9 s**、0 API、0 人工（渲染 3×15 张 + 3 格式导出 + GLB/VRM 回读） |

一句话：**「身份能不能固化、表情会不会被清零」这个问题已经被实测解决；「三个角色像不像三个人」只解决了一半** —— 发型和颜色已经分开，但身材、服装、脸型轮廓几乎共用，这是下一轮的主要缺口。

## 1. 三个角色

| 维度 | SweetOval（温柔） | CoolSharp（冷静） | GenkiRound（活泼） |
| --- | --- | --- | --- |
| 脸型键 | Oval：Jaw −1.0 / Chin −0.65 / CheekOut +0.4 | SharpV：Jaw −1.6 / Chin −1.2 / Height +0.35 | RoundYouth：Jaw +0.6 / CheekFwd +0.8 / Height −0.4 |
| 眼型键 | BigRound：W +1.2 / H +1.5 | SharpCat：W +0.7 / H −0.8 / Tilt +0.8 | WideDroop：W −0.3 / H +0.5 / Spacing +1.2 |
| 眉毛键 | H +0.4 / S +0.3 | H −0.2 / S −0.3 | H +0.7 / S +0.6 |
| 下颌宽 | 111.31 mm | **100.75 mm** | **128.82 mm** |
| 上颊宽 | 143.60 mm | 134.93 mm | **156.96 mm** |
| 眼→下巴 | 92.55 mm | 95.31 mm | 88.40 mm |
| 单眼包围盒 | 93.54 × 56.90 mm | 89.36 × 44.45 mm | 81.01 × 55.22 mm |
| 内眼角间距 | 14.74 mm | 15.86 mm | **27.69 mm** |
| 发型 | bob 短发 | long 长双马尾 | side 单侧马尾 + 呆毛 |
| 发色（目标） | 粉 `(242,198,216)` | 藏青 `(58,62,104)` | 暖栗 `(166,116,70)` |
| 虹膜（目标） | 紫 `(150,92,214)` | 灰蓝 `(120,158,190)` | 翠绿 `(74,168,108)` |
| 领结色相 | +315° | 0°（原色） | −60° |
| 发顶点数 | 6762 | 10028 | 8679 |

全身（正面 / 3-4 / 侧面）：

![三个角色全身对照：SweetOval 粉色 bob、CoolSharp 藏青长双马尾、GenkiRound 暖栗单侧马尾](media/evidence/r9-characters/r9-lineup.png)

面部与眼部特写：

![三个角色面部与眼部特写：虹膜分别为紫 / 灰蓝 / 翠绿](media/evidence/r9-characters/r9-faces.png)

## 2. 发型：从 264 张发卡里「重组」，而不是重做头发

模板 `Hair001` 是 **10028 顶点 / 264 个连通发卡岛**，材质 `HAIR_01`（12272 面）+ `HAIR_02`（112 面）。按岛的包围盒分三组：尾部（`z_min < 1.40`）74 片、刘海 94 片、后发 96 片。三种发型都由同一套操作组合而成：

| 发型 | 操作 | 结果 |
| --- | --- | --- |
| bob | 删掉尾部非刘海岛；保留的前侧发沿根到尖压缩到 **0.72×**，横向 **0.92×** | 6762 v / 214 岛 |
| long | `z_min < 1.45` 的岛沿根拉长 **1.55×**（刘海 1.15×），尾部横向收 **0.50×**，整体后推 **0.075 m** | 10028 v / 264 岛 |
| side | 尾部拉长 **1.45×**、横向 0.72×；删除 −X 侧尾部岛；再用 Bezier 曲线（3 点、`bevel_depth 0.012`、`radius` 收尖、`fill_caps`）生成一根呆毛，`convert` 成网格后 **join 进 Hair001**，权重绑 `J_Bip_C_Head` | 8679 v / 245 岛 |

发梢最低点实测：bob 1362.6 mm、long 1123.2 mm、side 1152.1 mm（模板约 1290 mm），与"短发/长发/单马尾"的预期一致。

**这不是雕刻级发型。** 它是「用已有发卡做语义重组 + 一根曲线发束」的上限：轮廓能分开，但发束内部走向仍是模板的。真正专业级的做法是把中心线与截面分开控制（参见 `docs/CURVE-KNOWLEDGE.md` 的曲线发束结论），这不是本轮范围。

## 3. 配色：为什么"改贴图"没生效，以及正确做法

第一版只把 Base Color 贴图按 HSV 平移/缩放，渲染出来**几乎看不出变化**。原因是两层：

1. 脚本取的是材质里**第一个** `TEX_IMAGE`，在这个 MToon 材质里那是 spe/rim/MatCap 图，不是 Base Color；
2. 就算取对了图，MToon 的最终色还要乘 `Shade Color Texture`，而这张图在本资产里**接近全黑**——发色被它压住，色相怎么改都只是暗部里的一点偏色。

修正后的做法（`tint_material`）：

1. 沿 `Base Color` / `Lit Color Texture Color` 连线取到真正的贴图节点（fallback 到名字含 `BaseColor` 的节点）；
2. 像素级**亮度重建**：`out = target · (floor + (1-floor)·(v/v_p99)^γ)`，保留原贴图的高光/暗部层次，只换色相与总体明度（`floor 0.62`、`γ 0.5`）；
3. **断开 `Shade Color Texture`**，改用 MToon 的 `Shade Color` 因子（`0.55×target`），并把 `Shading Shift` 抬到 −0.05、`Shading Toony` 0.85，让受光带覆盖大部分轮廓。

三步都是 MToon 的**材质参数**（不是自定义节点），所以 VRM 导出器能原样写出去。

![改色 A/B：原图 / 只做 HSV 平移（几乎无变化）/ 亮度重建 + MToon Shade Color（生效）](media/evidence/r9-characters/r9-recolour-ab.png)

**代价要写清楚**：断开 `Shade Color Texture` 后，头发比原模板**更平**（少了一层随光照变化的暗部纹理）。这是一次"能看清角色是谁"换"头发有层次"的取舍；要两者兼得，需要给每个角色重画一张 shade 贴图，本轮没做。

## 4. 身份固化：把形变焊进 Basis，而不清零

`bake_delta_into_basis(face, D)` 的做法是：把身份位移 `D`（世界坐标 → 顶点局部坐标）**同时加到 Basis 和每一个其它键**上。因为形态键求值是

$$V(c,e) = \text{Basis} + \sum_i c_i D_i + \sum_j e_j E_j$$

当 Basis 与所有 `D_i` 都平移同一个 `D` 且其它键的 delta 不变时，任意 `(c, e)` 下的结果都恰好等于原来的结果再加 `D`。随后删掉 13 个中间预设键，每个角色稳定在 **57 键**。

实测（与"原 rest + D + 表情 delta"逐顶点比对）：

| 检验 | 最大误差 |
| --- | --- |
| 身份（rest） | 0.000179 mm |
| Joy 0.8 | 0.000221 mm |
| Surprised 0.8 | 0.000226 mm |
| Blink 1.0 | 0.000179 mm |

这解决了上一轮交付物"名字叫角色、实际是母版"的根因：**身份不再是某个键的取值，而是网格本身**，所以任何导入器清零权重都不会丢。

回读验证（新场景重新导入）：

| 角色 | GLB 键数 | VRM 键数 | 表情键 | rest 包围盒偏差 | 耗时（GLB / VRM） |
| --- | ---: | ---: | --- | --- | --- |
| SweetOval | 57 | 57 | Joy/Surprised/Eye_Close ✔ | 0.0 mm | 0.58 s / 11.58 s |
| CoolSharp | 57 | 57 | ✔ | 0.0 mm | 0.44 s / 11.19 s |
| GenkiRound | 57 | 57 | ✔ | 0.0 mm | 0.51 s / 9.98 s |

## 5. 轮廓对照：差异到底来自几何还是改色

用去色灰模 + 透明背景渲出正/侧两视图，取 alpha 掩码算 IoU：

| 对比 | 正面 IoU | 侧面 IoU | 差异像素（正面） |
| --- | ---: | ---: | ---: |
| SweetOval vs CoolSharp | 0.9239 | 0.9301 | 3541 |
| SweetOval vs GenkiRound | 0.9549 | 0.9710 | 2031 |
| CoolSharp vs GenkiRound | 0.9495 | 0.9471 | 2370 |

三色轮廓叠加（粉 SweetOval / 蓝 CoolSharp / 绿 GenkiRound）：

![去色轮廓叠加：躯干轮廓三色几乎完全重合成一条线，差值集中在发区](media/evidence/r9-characters/r9-silhouette.png)

读法很直接：**躯干、裙子、腿、鞋完全共用一套几何**，三色线在这里已经重合成一条；分开的只有头发外形与脸颊边缘。也就是说，目前的辨识度里"改色 + 换发型"占大头，"身材/服装/站姿"贡献为 0。这是下一轮最值得投入的地方，也是"三个角色像不像三个人"当前最明显的短板。

## 6. 表演片段

24 帧、导出 12 fps，关键帧驱动 `J_Bip_C_Head` 旋转与 `Eye_Close` / `ALL_Joy`：

| 帧 | 1 | 5 | 8 | 11 | 15 | 19 | 24 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 头部 yaw | 0° | 15° | 15° | 15° | 5° | 0° | 0° |
| 眨眼 | 0 | 0 | 1.0 | 0 | 0 | 0 | 0 |
| 微笑 | 0 | 0 | 0 | 0 | 0.7 | 0.7 | 0 |

![表演关键帧：转头 → 眨眼 → 微笑 → 回正（每角色一行）](media/evidence/r9-characters/r9-performance.png)

成片（每角色一段，300×400、12 fps）：

- `docs/media/evidence/r9-characters/SweetOval-performance.mp4`
- `docs/media/evidence/r9-characters/CoolSharp-performance.mp4`
- `docs/media/evidence/r9-characters/GenkiRound-performance.mp4`

**这是"面部表演 + 头部朝向"，不是完整肢体动画。** 模板与 `build/round5/jk-girl-unified.blend` 里都没有可用 Action（只有 T-Pose 或空），本轮没有可重定向的成熟动作，也没有手工摆 FK 四肢来充数。

## 7. 限制（都是实测到的，不是猜测）

1. **发型是重组，不是雕刻**：三种发型共用一个发卡库，内部发流走向仍是模板的；缺少真正的分层/挑染发束。
2. **头发变平**：为了让发色可见，断开了 `Shade Color Texture`，头发的光照层次比原模板弱。
3. **身材/服装/站姿共用**：轮廓 IoU 0.92–0.97，差异全在头部；服装只改了领结色相，主色与裙型相同。
4. **表情兼容只做了数值验证**：`Blink/Joy/Surprised` 在三种眼型下的**数值**误差都在 2.3×10⁻⁴ mm 内，但"大圆眼与细长眼闭眼是否同样自然"只看了静帧渲染，没有逐角色做闭眼形态的几何审查，也**没有加任何 corrective key**。
5. **未在独立 VRM 运行时验证**：只做了 Blender 内的 GLB/VRM 回读（键数、表情存在、rest 包围盒），没有在 three-vrm / Unity 里跑。
6. **无肢体动作**：见第 6 节。

## 8. 复现

```bash
cd /home/user/motion-studio
/home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/probe_character_r9.py -- \
  --vrm build/round4/jk-girl-cc0.blend \
  --workdir build/round7/r9-characters \
  --evidence-dir docs/media/evidence/r9-characters \
  --out build/round7/r9-characters/r9-characters.json
```

一次运行产出：3 套 `.blend/.glb/.vrm`、3 段 mp4、4 张对照图（`r9-lineup.png` / `r9-faces.png` / `r9-silhouette.png` / `r9-performance.png`）、以及 `r9-characters.json`。注意脚本**不能**加 `--factory-startup`（VRM 插件与模板需要默认启动环境），模板 `.blend` 要放在 `-b <file>` 位置。

数据契约（`r9-characters.json`，schema `r9-characters/v1`）：

- `characters.<name>.{values, hair_style, hair_metrics, recoloured_materials, face, eye, identity_basis_error_mm, expression_error_mm, shape_key_count_including_basis, outputs}` —— 逐角色参数、几何指标、残留误差、导出体积；
- `silhouette.<A>_vs_<B>_<view>.{iou, diff_px}` —— 去色轮廓重叠度；
- `reimport.<name>.{glb,vrm}.{ok, shape_key_count_including_basis, expressions_present, rest_bbox_delta_mm}` —— 回读契约；
- `limitations` —— 上面第 7 节的机读版本。

回归用例：`tests/test_character_r9.py`（10 项：57 键、身份误差 ∈ (0, 0.01)、表情 delta 保持、GLB/VRM 回读契约、三种发型顶点数互不相同、轮廓是"测出来的"而非写死、脚本里不存在保存前清零）。

## 9. 下一步（按投入产出排序）

1. **身材与服装**：轮廓 IoU 已证明差异全在头，先做"同一骨架下的身体比例变体 + 一件不同剪裁的外套/裙型"，这是让三个人变成三个人最便宜的一步。
2. **发卡内部发流**：把曲线中心线 + 截面引入发卡（`CURVE-KNOWLEDGE.md` 已验证可行），从"删/拉"升级到"重排发束走向"。
3. **每角色一张 shade 贴图**：找回头发层次，去掉第 7 节第 2 条的取舍。
4. **闭眼/张嘴的逐角色几何审查**：三种眼型下量化眼睑闭合的缝隙与穿插，必要时加 1–2 个局部 corrective key。
5. **独立运行时验证**：three-vrm 里加载三个 VRM，跑同一段表演，截图对照 Blender 内结果。

## 10. 模板可替换（2026-12-23 追加）

脚本原来写死 `bpy.data.objects["Hair001"]`，只认 round4 那一套命名。同一族的 unified 模板把头发对象叫 `Hair`（旁边还有 `Hair_Strand_L` 42 顶点、`Bow_Asym`、`Boot_L/R`），一换模板就 KeyError。

现在改成按结构解析（`workbench/r-experiments/rig_semantics.py`，纯 Python 可单测）：脸 = 带 ≥10 个形态键的网格、头发 = 名字含 hair 且顶点最多（排除 strand）、身体 = 最大蒙皮网格、骨架 = 拥有最多子网格的 ARMATURE。解析结果写进产物 JSON 的 `rig` 字段，换模板时可追溯选了什么。

两个模板跑同一套参数，数字逐项相同：

| 角色 | 颌宽 round4 / unified | 头发顶点 round4 / unified | 形态键 | 身份误差 |
| --- | --- | --- | --- | --- |
| SweetOval | 111.31 / 111.31 | 6762 / 6762 | 57 / 57 | 0.000179 mm |
| CoolSharp | 100.75 / 100.75 | 10028 / 10028 | 57 / 57 | 0.000179 mm |
| GenkiRound | 128.82 / 128.82 | 8679 / 8679 | 57 / 57 | 0.000179 mm |

unified 全流程 **151.1 s**（含渲染与拼图），round4 单角色无渲染 **13.2 s**。

证据：`docs/media/evidence/r9-characters/r9-lineup-unified-template.png`（unified 模板下三个角色的拼图）、`r9-unified-template.json`（完整读数，含 `rig` 解析结果与 `muted_modifiers`）。

踩到两个只有换模板才会暴露的坑，都已修：

1. **模板文件停在姿态里**。unified 打开时骨骼带着上一轮动作，未清姿态时"身份误差"读成 **98.51 mm** 且三个表情完全相同——那是残余旋转，不是脸的问题。清 `animation_data` + `matrix_basis.identity()` 后回到 0.000179 mm。这条与 R10 膝部基线踩的是同一个坑。
2. **模板面部挂着 Geometry Nodes 描边修改器**（`MToon Outline (..._Face_00_SKIN)`）。测量前屏蔽非 ARMATURE 修改器，否则"原始顶点 vs 求值顶点"会被描边壳撑开。屏蔽记录在 `rig.muted_modifiers`。

同一条解析也接进了 `probe_face_shaping.py` / `probe_face_sliders.py` / `probe_face_characters.py`（它们原来同样写死 `Face`），unified 下三个角色的面部指标与 round4 记录 **0 项数值差异**，见 `docs/CHARACTER-REUSE-PREREQS.md` 第 4.6 节。

一个仍有噪声的地方：unified 导出 VRM 时导出器打了 12 条 `ValueError: too many values to unpack`（round4 是 0 条），但导出继续、产物 19 个材质（round4 17 个，多出袜子/靴子两个材质）、回读 57 键与三个表情全部通过——是导出器对这批材质的告警，不是丢数据。详情见 `docs/CHARACTER-REUSE-PREREQS.md`。
