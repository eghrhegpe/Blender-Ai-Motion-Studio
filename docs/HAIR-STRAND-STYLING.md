# 发束专业造型与着色改色小实验：把长度、宽度、厚度、曲率拆开

> 状态：实验记录（2026-12-23）。接续 `docs/VRM-TEMPLATE-ECOSYSTEM.md` 与 `docs/R2-VROID-CC0-EDITABILITY.md`。
>
> 目标：针对上一轮模板脚本的两个明确硬伤——「刘海整体向发根缩到 85%」会连宽度/厚度一起缩，以及「改色按平均 RGB 比值乘色」会在大面积高光处硬截断——先查成熟发卡/头发材质与游戏捏脸知识，再在当前 CC0 JK 模板上做一次同角色前后对照。不建新编辑器、不建 DSL、不改 `engine/`。

## 0. 结论

- **上一轮 R3 的刘海问题本质上不是「缩得不够好」，而是操作语义错了**：发型卡是一张沿发流 UV 展开的带状网格，长度、宽度、厚度、曲率是四个独立维度；等比缩放会同时改变宽度与厚度，破坏相邻发束的覆盖关系，于是出现缺口和尖刺。
- 本轮把发束操作改为**基于资产自带 UV 流向的环带（ring）分解**，在 `Hair001` 上做出 3 个互相独立的形态键：`BangsLength-15pct`、`BangsWidth+20pct`、`BangsCurl-10deg`。实测长度键只改长度（0.8496×），宽度与厚度近似不变（1.0000 / 0.9935）；宽度键只改宽度（1.2000×），长度不变（1.0000）；曲率键只改弯曲（长度 1.0074，宽度 1.0000）。28 张刘海卡、2,160 顶点，未选中顶点位移为 0。
- **改色改为亮度通道驱动**：保留原贴图的明暗细节，用目标色度 × 亮度曲线（暗底发图 gamma 0.80 提中间调），再对高光做软压缩。对比旧均值乘色：旧法 Hair_01 有 **4.73%** 像素硬截断、Hair_02 有 **21.82%** 截断；新法两张图 **0% 硬截断**，Hair_02 亮度相关系数 0.9988，Hair_01 为 0.9573（因提亮+高光滚降属于非线性映射）。
- **视觉结果**：旧法刘海有缺口与尖刺；新法刘海成为连续、均匀的完整齐刘海，宽度保留后覆盖更完整。实跑总耗时 **23.254 s**（0 API、0 人工），产出 `hair-styled.blend` / `hair-styled.glb`。
- **能力定位仍诚实**：这进入了「L2 外观定制 + 局部 L3 发束参数化」，但只在 28 张已有刘海上做形变；没有新建发束、没有发际线/头皮覆盖规划、没有换发型。要做全新发型仍应走人工 Blender `HairMesh`（曲线→四边面发束）或有 GPU 时的 `HairDeck`。

## 1. 专业发卡与 Blender 头发知识核对

| 主题 | 成熟做法/事实 | 对本实验的约束 |
| --- | --- | --- |
| 发卡结构 | 游戏实时头发通常由带 alpha 贴图的平面/带状 hair card 分层组成：底层宽密、中层定义轮廓、顶层细碎/飞发；每张卡的发根到发梢有流向、粗细收尖，放置时还要保持层叠关系 | 不能把一张卡整体缩放后当作「变短」；要保留横截面宽度、厚度与覆盖顺序。参考 Games Artist、ArtHeroes、CGHero |
| 发根/发梢 | 发根固定在头皮，发梢逐渐收细；发卡上的 UV 通常沿发流方向铺开，控制 V 方向即可定位长度与发根/发梢 | 本资产 `Hair001` 正是 UV V=1 根、V=0 梢，每环 3 顶点，适合按 V 流向拆环带 |
| Blender 原生 Curves 语义 | Blender 5.3+ 的 `Trim Hair Curves` 明确区分 *Scale Uniform*（整条等比缩放）与关闭后的 *progressively from root to tip*（沿根到梢渐进裁剪），带 `Length Factor`、`Pin at Parameter`；`Set Hair Curve Profile` 单独控半径/收尖；`Shrinkwrap Hair Curves` 可 `Lock Roots`；这些是「长度/半径/贴合」分离的成熟操作概念 | 本资产是三角网格发卡不是 Blender Curves，不能直接套 Hair Node；但应按同样的语义在卡环上实现「只改长度、不缩截面」 |
| VRoid 头发材质 | VRoid 头发材质分 **Main Color / Highlight Color** 与 **Base / Highlights 两张贴图**，另有 Outline；颜色与贴图共同决定最终观感，且 VRoid 会打印/叠加颜色 | 本资产 `Hair_01` 是暗底主贴图（均值 0.137/0.113/0.162），`Hair_02` 是亮底高光贴图（0.891/0.834/0.845）；不能用同一个均值乘色粗暴处理两张图 |
| 保亮度改色 | 成熟修图/材质的共识：用保留亮度的混合方式改色，别把阴影/高光压平；暗物体改亮色前先提亮中间调；高光应保持更亮、通常更低饱和甚至近白 | 新方法在亮度空间重建颜色，暗底用 gamma 提亮，高光用软拐点滚降而不是硬截断 |
| 游戏捏脸/形态键 | MakeHuman/MPFB 用少量语义滑块（性别、年龄、脸颊、鼻子、耳朵、下巴、眼睛等）组合大量顶点偏移；核心资产与目标包为 CC0；FaceUnits 等表情包另有资产；底层就是 `v=base+ΣαΔv` 的形态键/混合形状，Blender 原生支持 | 不需要另写捏脸求值器；下一项脸型能力应优先找**已有 CC0 语义形态资产**（MPFB 目标包/脸型 targets）做迁移测试，而不是手写滑块几何 |

来源见文末第 7 节。

## 2. 实跑设计：从「整卡缩放」改为「环带分解」

输入：`build/round4/jk-girl-cc0.blend`（R2a 用 CC0 `Base_Female.vrm` + `HairSample_Female.vrm` 现场组装）。

脚本：`workbench/r-experiments/probe_hair_strand_styling.py`，证据：`docs/media/evidence/hair-styling/hair-styling.json`。

### 2.1 资产结构（实际量测）

- `Hair001`：10,028 v / 12,384 三角面；264 个互不相连的网格组件；其中 **160 个**有 ≥2 个 UV-V 环，是真正可沿发流编辑的环形发卡（本资产每环 3 顶点）；其余 **104 个**是 4 顶点小装饰件，UV V 塌缩到不足 2 环，保持不动。
- 环带拆分：按每个顶点平均 UV V 分组，V=1 为发根、V=0 为发梢；沿环中心连线计算累计弧长 `s`，每个顶点写成 `P = C(s) + D`（`D` 为相对环中心的横截面偏移）。
- 刘海识别不再用固定世界 Y/Z 阈值：从 `Face` 的包围盒中心和 `EyeIris` 材质顶点质心算角色朝向（本资产为 `front=(0,-1,0)`），按相对关系筛选：发梢在脸前 >2 cm、发根高于虹膜质心 >4 cm、发梢低于发根、发梢低于虹膜+3 cm，且组件 ≥9 顶点。得到 **28 张刘海卡 / 2,160 顶点**（旧 R3 固定阈值选中 28 卡 / 1,890 顶点）。

### 2.2 三个独立形态键（全部以 Basis 为基准，可独立开关）

| 形态键 | 数学操作 | 实测：长度比 | 实测：宽度比 | 实测：厚度代理比 | 最大顶点位移 | 未选中顶点位移 |
| --- | --- | --- | --- | --- | --- | --- |
| `BangsLength-15pct` | 只重采样环中心线弧长 `s'=0.85s`；环偏移 `D` 原样保留 | **0.8496**（均长 0.2435→0.2069 m） | **1.0000** | **0.9935** | 0.0469 m | 0 |
| `BangsWidth+20pct` | 只把环偏移的侧向分量 `D·S` 乘 1.20；法向/切向不变 | **1.0000** | **1.2000** | **1.0000** | 0.00534 m | 0 |
| `BangsCurl-10deg` | 绕发根侧向轴按 `θ=-10°·(s/L)^1.5` 刚体旋转每一环（中心与横截面一起转） | 1.0074 | **1.0000** | 0.9955 | 0.04162 m | 0 |
| 三者同时=1.0 | 形态键线性叠加，Blender 原生求值 | 0.8589 | 1.1999 | 0.9861 | — | — |

读法：

- 长度键把长度缩 15%，宽度比 1.0000、厚度比 0.9935，说明**不再把发束整体等比缩小**；厚度 0.65% 的残差来自环法向随中心线变化后的几何代理误差，不是主动缩放。
- 宽度键只把横向偏移乘 1.2，长度/厚度不变；这与长度键解耦，可作为独立滑杆。
- 曲率键保持弧长/宽度/厚度，只把发梢逐渐转 10°（`s/L` 的 1.5 次幂让根部不动、越靠梢弯曲越明显）；因此「缩短刘海」和「把刘海卷/扫向一侧」是两个可控量，不会再混在一起。
- 叠加误差（combined vs 单项）在 1% 内：长度 0.8589 vs 0.85、宽度 1.1999 vs 1.20、厚度 0.9861；这是线性形态键在小角度下的正常近似，不宣称是精确非线性发束模拟。

### 2.3 改色对比：mean-RGB 乘色 vs 亮度通道重建

| 贴图 | 旧法（R3：均值比、clamp 4×） | 新法（亮度曲线 + 目标色度 + 高光软压缩） |
| --- | --- | --- |
| Hair_01 暗底主图 | 系数被 clamp 到 4.0/4.0/4.0；均值 `(0.137,0.113,0.162)→(0.546,0.453,0.638)`（仍远离目标 0.82/0.78/0.95）；**硬截断 4.73%** 像素 | 目标色 `(0.78,0.70,0.95)`，gamma 0.80；均值 `→(0.761,0.690,0.888)`；亮度 p5/p95 `→0.526/0.976`；亮度相关 **0.9573**；**硬截断 0%** |
| Hair_02 亮底高光图 | 均值 `→(0.820,0.780,0.944)`；**硬截断 21.82%** 像素 | 目标色 `(0.90,0.87,0.98)`，gamma 1.00；均值 `→(0.898,0.870,0.956)`；亮度 p5/p95 `→0.791/0.958`；亮度相关 **0.9988**；**硬截断 0%** |

说明：

- 新法不是简单乘一个 RGB 向量：它把亮度与色度分开，`L' = Lt·(L/Lmean)^γ`，暗底图用 γ=0.80 提亮中间调，再把目标色归一化为色度乘回去；高光通道超过 0.94 时走软拐点（上限 0.995），所以不会有任何像素达到 1.0。相应地，Hair_01 有 44.2% 像素、Hair_02 有 73.3% 像素发生过软压缩（高光图本来就大面积接近白，接近白处自然降饱和），但**没有硬截断**。
- 亮度相关系数 Hair_01 降到 0.9573，是因为提亮暗底 + 高光滚降是非线性曲线；Hair_02 接近线性，0.9988。旧法相关系数虽 0.999，但代价是 4.7%/21.8% 的硬截断和 Hair_01 均值严重偏离目标。
- 两张图分开处理，对应 VRoid 的 Main/Highlight 双贴图结构；不是全材质统一「目标平均值」。

### 2.4 渲染对照与耗时

![发束造型与改色三列对照：Before / 旧 R3 等比缩刘海+均值乘色 / 新法独立长度宽度曲率+亮度改色](media/evidence/hair-styling/hair-styling-before-old-new.png)

- 旧法：刘海变短但出现可见缺口/尖刺，发束之间覆盖断裂；发色偏灰紫，高光有被截平的观感。
- 新法：刘海长度缩 15%、宽度保留并 +20%、整体前卷 10°，视觉上成为连续齐刘海；发色更偏银紫，阴影到高光的过渡更均匀。
- 局部像素差异：全幅 480×640 中，旧 vs before 8,327 像素变化、新 vs before 8,321；脸部 480×480 中，新 vs 旧 53,612 像素变化（说明两种方法在观感上确实不是同一结果）。
- 耗时：before 渲染 5.106 s + old 4.784 s + new 4.669 s + 保存 0.376 s + GLB 2.177 s = **总 23.254 s**；0 API、0 人工。
- 产出：`build/round5/hair-styling/hair-styled.blend`（16,373,697 B）、`hair-styled.glb`（13,543,072 B），均为 ignored 构建物。

## 3. 与上一轮 R3 的能力边界对比

| 能力 | R3（`0fbe238`） | 本轮 |
| --- | --- | --- |
| 刘海选择 | 固定世界 Y/Z 阈值；28 卡 1,890 v | Face/EyeIris 相对几何；28 卡 2,160 v |
| 刘海缩短 | 整卡向顶部根点缩 0.85，宽度/厚度一起缩 | 环带中心线弧长 ×0.85，横截面宽度/厚度保持 |
| 宽度 | 无独立控制 | `BangsWidth+20pct` 独立，长度/厚度不变 |
| 曲率 | 无 | `BangsCurl-10deg` 独立，弧长/宽度/厚度保持 |
| 改色 | 均值比 × clamp 4，暗底达不到目标且高光硬截断 | 亮度曲线 + 色度 + 高光软压缩，0% 硬截断 |
| 材质语义 | 固定材质槽 | 仍按槽位，但主图/高光图分参数处理；未做自动语义识别 |
| 头发拓扑 | 10,028 v 保持不变 | 同左，新增 3 个形态键，未增删面 |

## 4. 对「脸型/捏脸」下一步的启示（本轮未实跑）

- 本次只选了发束作为小实验；脸型方向先核对了成熟资产与结构，结论是**不要自己写捏脸引擎**：
  - MakeHuman/MPFB 已经把上千个顶点参数压缩成人类可读的滑块（年龄、性别、脸颊、鼻子、耳朵、下巴、眼距等），核心资产与 Cheek 01 / Nose 01 / Ears 01 / Hair 01 等 packs 为 **CC0**，MPFB2 官方也提供 FaceUnits/Visemes 等独立资产包；代码 GPL-3.0-or-later，核心资产 CC0。<RichMediaReference>["https://static.makehumancommunity.org/assets/assetpacks.html","https://irendering.net/exploring-new-plugin-mpfb-2-for-rendering-in-blender/"]</RichMediaReference>
  - 形态键数学本身就是 `v_i(α)=v_i^0+Σα_kΔv_ik`，Blender 原生支持；难点是**高质量、有美术意义的 Δv 资产**以及组合兼容性，不是求值公式。
  - 当前 CC0 VRoid 模板的 57 个面部形态键是表情/眼睑/嘴型，没有下颌宽度、眼大小、脸比例等身份参数；要在 anime 角色上做脸型，可选路径有：
    1. 在 MPFB 写实人体上验证 CC0 Cheek/Nose/Ears 等语义 target（本机可跑、干净四边面，但非二次元）；
    2. 等 Windows/Wine 桌面时用 VRoid MCP 直接调 VRoid 原生脸型滑块，再导出 VRM；
    3. 若坚持在 VRoid 模板上做，需要像本轮发束一样，先有可靠的语义区域分割与专业 Δv 资产，不能凭阈值手捏。
- 本轮不启动脸型实验，避免把一次小实验扩成多个半成品。

## 5. 限制与风险

- **只编辑已有 28 张刘海卡**：不改发际线、不新增发束、不做整体发型设计；换另一套发型时刘海选择规则需重新确认。
- **三维体积是代理**：本资产每环只有 3 个顶点，宽度/厚度是从环偏移估计的几何量，不是真实发丝体积；`thickness_ratio` 的 0.99x 是环法向估算误差。
- **形态键叠加是线性近似**：三项同时开启时组合误差约 1%；大角度/强长度变化应做成顺序烘焙或改为曲线导向，而不是依赖线性叠加。
- **改色在图像工作 RGB 空间完成**：未走完整 OCIO/OKLab 管线；目标色、gamma、软拐点仍是按材质槽人工给出的参数，不是「任意自然语言颜色」的完整语义识别。
- **无动态验证**：没有骨骼运动/风/碰撞/spring 模拟；只验证了静姿渲染、几何比例与导出文件。
- **HairMesh/HairDeck 未在本轮运行**：前者需交互式 Blender，后者需 GPU 与 gated 权重；它们是「新发型」的候选，不是本轮发卡微调依赖。

## 6. 复现

```bash
cd /home/user/motion-studio

# 模板（如尚未生成；约 32 s）
/home/user/bin/blender -b -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/run_r2a_vrm.py -- \
  --bf-vrm /home/user/sockboots-data/r-screen/vrm/base_female/Base_Female.vrm \
  --hf-vrm /home/user/sockboots-data/r-screen/vrm/hairsample_female/HairSample_Female.vrm \
  --out build/round4/r2a-cc0-jk-girl.json --workdir build/round4

# 发束造型 + 改色对照（约 23 s；不加 --factory-startup）
/home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/probe_hair_strand_styling.py -- \
  --source build/round4/jk-girl-cc0.blend \
  --workdir build/round5/hair-styling \
  --evidence-dir docs/media/evidence/hair-styling \
  --out build/round5/hair-styling/hair-styling.json

cp build/round5/hair-styling/hair-styling.json docs/media/evidence/hair-styling/
python3 -m unittest tests.test_hair_strand_styling tests.test_docs
python3 scripts/doc_contract.py --check
```

复现坑：

- 必须把模板 `.blend` 放在 `blender -b <file>` 位置；只写 `--source` 会打开空场景。
- 本资产有 104 个 4 顶点小装饰组件在 UV-V 上不足 2 环，不能当发卡编辑；总组件数 264，实际可编辑环带 160。
- `Hair_01` 是暗底主图，直接均值乘色会被 clamp 4 截顶；`Hair_02` 是亮底高光图，大面积近白像素会在硬截断时损失层次。
- GLB/VRM 导出不会改变形态键名称，但本实验只验证了 `.blend` 内求值与 GLB 导出成功，未做二次回读；若需要 VRM 往返，沿用 `docs/R2-VROID-CC0-EDITABILITY.md` 的 4.10.7 回读探针。

## 7. 来源（2026-12-23 检索）

- Blender 5.3 `Trim Hair Curves`（Scale Uniform vs root-to-tip、Length Factor、Pin at Parameter）— https://docs.blender.org/manual/it/latest/modeling/geometry_nodes/hair/deformation/trim_hair_curves.html
- Blender 5.3 `Set Hair Curve Profile`（根到梢半径/收尖）— https://docs.blender.org/manual/pt/5.3/modeling/geometry_nodes/hair/write/set_hair_curve_profile.html
- Blender 5.3 Hair Nodes 目录（Shrinkwrap/Lock Roots 等）— https://docs.blender.org/manual/en/latest/modeling/geometry_nodes/index.html
- Games Artist 头发卡分解（曲线驱动 PathDeform、发束分层、宽根覆盖头皮）— https://gamesartist.co.uk/curly-hair-character-breakdown-thomas-sykutera/
- ArtHeroes Hair Cards 完整流程（发根到梢纹理、底层/中层/飞发分层）— https://artheroes.mrnunez.com/blogs/news/hair-cards-for-games-complete-workflow
- CGHero Hair Cards for Game Characters（沿曲线弯卡、过渡卡、加环、镜像）— https://cghero.com/tutorials/hair-cards-game-characters
- VRoid FAQ：头发材质 Main/Highlight/Outline 与 Base/Highlights 双贴图 — https://vroid.pixiv.help/hc/en-us/articles/900005965706-How-to-edit-hair-color-and-texture-material
- 保亮度改色与高光/阴影处理 — https://www.gdefoto.com/en/articles/change-color-in-photoshop/ ；https://pathedits.com/blogs/tips/how-to-change-color-in-photoshop
- MakeHuman/MPFB 资产包（Cheek/Nose/Ears 等 CC0 target packs，FaceUnits/Visemes）— https://static.makehumancommunity.org/assets/assetpacks.html
- MPFB 2 代码 GPLv3 + 核心资产 CC0 说明 — https://irendering.net/exploring-new-plugin-mpfb-2-for-rendering-in-blender/
- MakeHuman 形变参数与 70 个面部 blend shape 背景（FaReT 论文）— http://www.shturl.cc/34b42c0f0d1bb0ad7c1ffdccba79b203