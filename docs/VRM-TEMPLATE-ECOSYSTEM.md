# VRM 模板、VRoid 自动化与开源二次元角色生态调查（附模板编辑实跑）

> 状态：研究快照 + 小规模实跑（2026-12-23）。接续 `docs/ROADMAP-R-EXPERIMENTS.md` 与 `docs/R2A-VRM-IMPORT.md`。
>
> **范围**：调查 VRoid Studio 自动化接口、`.vroid`/VRM 的编辑能力边界、开源角色生成/捏脸/头发/服装适配项目；并用一个 25.8 s 的 Blender Python 小实验验证「现成 CC0 VRM 模板能不能直接做个性化编辑」。不建新编辑器、不建 DSL、不改 `engine/`、不扩验收 schema。

## 0. 一页结论

- **VRoid Studio 没有官方 CLI / 脚本 API，且官方 FAQ 明确说 VRM 不能再导入 VRoid Studio 编辑**；`.vroid` 是私有工程格式（ZIP，内含 `meta.json`、缩略图、`v1model/data.bin`、`v1model/meta.json`），不是公开稳定规范。
- **但「没有官方接口」不等于「没有自动化」**：GitHub 上已有 4 个 MIT 许可的非官方 MCP 适配器（`brainrom/vroid-studio-mcp`、`froz3ncore/VRoid-Character-MCP`、`Karylcode/VRoid-MCP`、`nhodges/mcp-vroid`），通过 BepInEx/Frida 调用 VRoid Studio 内部 API，或用截图 + OCR 驱动 GUI；它们都要求 **Windows（或 Wine/Proton）+ 固定版本 VRoid Studio 2.14.0（部分支持 2.16.0）**，属于版本锁定的桌面自动化，不是当前 Linux 无头 CPU 服务器可依赖的生产能力。
- **VRM 保留的是运行时角色，不是 VRoid 的创作参数**：网格/UV/权重/Humanoid 骨/形态键/MToon 贴图/spring bone 元数据都能保留并可被 Blender Python 直接修改；但 VRoid 的捏脸滑块、发束曲线、服装生成参数和 `.vroid` 工程图不会出现在 VRM 里。
- **模板编辑小实验已跑通**：从 R2a 的 CC0 JK 模板出发，25.8 s、0 API、0 人工完成 7 项编辑（暖肤色、青绿虹膜、Joy 表情、银紫发色、刘海缩短 15%、裙摆缩短 20 mm、珊瑚色领带），产出 `.blend`/`.glb`/`.vrm`；VRM 回读保留 99 骨、57 个面部形态键 + 2 个自定义形态键、全部 5 张改色贴图；但自定义 Joy 当前值回读为 0（运行时默认），顶点因法线/UV 拆分增加 131 个（面数不变），且刘海几何启发式有明显缺口——**可编辑不等于可生产**。
- **三条路线当前排序**：现成模板编辑（25.8 s，本机 CPU 可跑）≫ 参数化人体（MPFB 5.35 s，四边面但无二次元发/衣）≫ 外部生成器（Character Factory 需 36.4 GB 权重 + NVIDIA 12–24 GB；HairDeck 需 CUDA/MPS；VRoid 完整参数化需桌面 Windows/Wine）。**当前环境默认做模板编辑，不建新编辑器；桌面或 GPU 出现后再各跑一次小实验。**

## 1. VRoid Studio 自动化接口与工程格式调查

| 项目（本地 clone 的 commit / 日期） | 许可 | 接入方式 | 运行要求 | 能力/判断 |
| --- | --- | --- | --- | --- |
| **官方 VRoid Studio**（FAQ + Guidelines，2026-12 核对） | 闭源专有；官方条款称提供内容（含底模）**不是 CC0**，且不能拿 VRoid 网格/贴图做「生成或输出 3D 模型的应用」 | 无官方 CLI/API；VRM 不能回 VRoid 编辑 | Windows/macOS/iPadOS GUI | 只适合人工创作、参考和资产来源；若要做生成器产品需单独许可 |
| `brainrom/vroid-studio-mcp` @ `0696c34`（2026-11-08） | MIT（包装代码） | BepInEx 6 IL2CPP 插件 + MCP，直接调用 VRoid Studio 自身内部 API；不模拟鼠标/OCR | VRoid Studio 2.14.0；Windows 或 Wine；需装 BepInEx | 自动化最干净的一类；版本绑定 2.14.0，本次未在桌面/Wine 实跑 |
| `froz3ncore/VRoid-Character-MCP` @ `ec329f7`（2026-12-19） | MIT（继承代码重写，附 LICENSING 说明） | managed copy + 原生方法；170 tools（0.5.0.dev0，可裁剪到 37/64 tools） | Windows x64；VRoid 2.14.0 与 pixiv 签名 2.16.0；Steam 2.16.0 不支持 | 覆盖捏脸、身体、头发、化妆、服装装配、VRM 导出；工具面最全，但仍属开发版 |
| `Karylcode/VRoid-MCP` @ `baaa94e`（2026-10-23） | MIT | Python MCP + JS Frida agent（frida-il2cpp-bridge），调用原生方法 | Windows x64；SHA-256 校验的 VRoid 2.14.0（Unity 6000.0.62f1）；Python 3.10 | 42 tools；带原生截图、Undo/Redo、`.vroid` 保存、VRM 0.x/1.0 导出 |
| `nhodges/mcp-vroid` @ `1a8a30e`（2026-08-24） | MIT | 截图 `grim` + OCR + 合成指针/键盘事件 | Arch + Hyprland、Xwayland；Steam/Proton VRoid 2.14.0（appid 1486350） | 不注入进程，但依赖特定窗口管理器与分辨率，最脆弱；演示了「只能看屏幕点鼠标」的兜底方式 |
| `.vroid` 工程文件 | 私有格式 | ZIP：`meta.json`、`thumbnail.jpg`、`v1model/data.bin`、`v1model/meta.json`（第三方格式汇总） | 仅 VRoid Studio 能原生编辑 | 没有公开 schema/二进制规范；把 `.vroid` 反序列化当生产依赖风险高，不建议 |

**结论**：

1. 官方路径可以明确判定：**不能用 VRM 回到 VRoid Studio 继续捏脸**；也不能拿 VRoid 资产直接做对外生成器产品（许可风险）。
2. 非官方自动化已有可用候选，但都必须绑定桌面版 VRoid Studio 2.14.0 左右；如果以后换到 Windows 桌面，优先试 `brainrom/vroid-studio-mcp`（内部 API，Wine 支持）或 `froz3ncore/VRoid-Character-MCP`，**不要自己写一轮截图点击**。
3. 当前 Linux 无 GPU 云主机不适合把 VRoid Studio 作为自动化核心依赖；`lochara`（前一轮 R2 降级）只是下游构建/优化器，不是参数化设计器。

## 2. VRM 导出后保留什么、丢失什么

| 类别 | VRM 是否保留 | 证据 |
| --- | --- | --- |
| 网格、UV、蒙皮权重、99 根骨（含 16 根发骨与 12 根裙骨） | **保留** | R2a 导入/组装与 R3 回读都得到 99 骨；R3 VRM 回读 Body 7,600 v、Face 2,055 v、Hair001 10,130 v，面数与原文件一致（11,252 / 3,158 / 12,384） |
| 形态键/表情 | **保留**（当前激活值不保留） | R3 VRM 回读 Face 57 个形态键、`BangsShort15`、`SkirtHem-20mm` 都在；但 `Face…Joy` 当前值从 0.65 变回 0（VRM 运行时按默认值 0 启动） |
| 材质与贴图 | **保留** | R3 回读 5 张改色图全部 packed、均值与导出前一致；材质名保留 |
| Humanoid / MToon / spring bone 元数据 | **保留**（取决于资产是否含） | 前一轮 R2 的 `AvatarSample_E.vrm` 回读保留 31 spring / 76 joint / 28 collider；R2a 的 Base_Female 主要提供发骨/裙骨，未在本轮测 spring 运行时模拟 |
| VRM 许可证 meta | **保留** | AvatarSample_E / Base_Female / HairSample_Female 的 `licenseName`、`allowedUserName` 已在 R2/R2a 报告核对 |
| VRoid 捏脸滑块、身体参数、发束曲线、服装生成配方、`.vroid` 工程图 | **丢失** | 官方 FAQ 明确 VRM 不能回 VRoid Studio 编辑；R3 中改刘海只能靠 28 个发束组件的几何启发式，缺少「刘海长度」参数 |
| 运行时导出的顶点属性 | **会改写** | R3 VRM 回读顶点数 Body +28、Face +1、Hair001 +102（法线/UV 接缝拆分），面数不变；不应把顶点数完全相等当成回读不变量 |
| 未注册的自定义 morph/自定义属性 | 本次 VRM 4.10.7 导出器保留了两个自定义形态键 | 不能推广到所有 VRM 导出器；lochara 的 GLB 路径前一轮已证实只保留 recipe 声明的 `blink/happy` 两个命名形态键并丢弃 spring |

**对「把 VRM 当角色模板」的含义**：VRM 足够做 **外观/网格/材质/骨骼/形态键级编辑**；但它是成品运行时格式，无法恢复 VRoid 的参数化创作历史。越接近「从零设计新脸/新发型」，越需要外部参数化工具或人工重做；越接近「已有角色换色、换配件、调长度、换装」，Blender Python 越划算。

## 3. 开源角色生成/捏脸/头发/服装生态筛选

| 候选（版本/commit） | 许可 | 自动化方式 | 实际能解决什么 | 当前判断 |
| --- | --- | --- | --- | --- |
| **CC0 VRoid 模板 + Blender Python**（本仓 R2a/R5/V01/V02/R3） | 角色 CC0；Blender GPL；VRM addon MIT/GPL | 无头 Blender Python + 原生网格/材质/骨/形态键 | 现有二次元角色的换色、换配件、裙长、短靴、48 帧动作、发色/刘海/表情/领带编辑 | **P0，当前环境主路线**；缺口是无法从零生成新脸/新发束 |
| **MPFB 2.0.18**（R4，已实跑） | 代码 GPL-3.0-or-later；核心资产 CC0 | Blender 扩展 Python API，无头 5.35 s | 19,158 v / 18,486 全四边面 / 137 骨 / 11 体型形态键；可作写实人体/拓扑基准 | **P1**；非二次元、无头发/五官/服饰，不能单独完成 JK 角色 |
| **VRoid Studio + 非官方 MCP**（上表） | VRoid 闭源专有；MCP 包装 MIT | 内部 API（BepInEx/Frida）或截图 OCR | 完整 VRoid 捏脸、身体、发束、服装、配饰参数 → `.vroid` / VRM | **P1（桌面）**；能力最贴近二次元创作，但需 Windows/Wine + 固定版本 + 许可审查 |
| **Character Factory**（v0.1.2，@ `379b59f`） | Apache-2.0；权重/组件 MHR、FLUX.2 Klein、Qwen3.5-9B、UnityEyes2、GNM 各有许可 | Python CLI / HTTP / MCP / `character.char.json` | 文本→本地角色：127 joints、72 facial morphs、约 15–50k tris、GLB 1–10 MB；组装无 GPU 用 CPU | **P1（GPU）**；首次 36.4 GB 权重、NVIDIA 12–24 GB，风格是 stylized-realistic 不是二次元，当前机器不能跑 |
| **M3 CharacterStudio**（@ `293182b`） | MIT | Web/Three.js，拖放 VRM/贴图、颜色、优化与图集合批 | 模块化 VRM 组装/优化/导出 GLB+VRM；不是参数化人脸/头发生成器 | **P2 参考**；可作为后续角色装配/优化器参考，当前无需引入 |
| **HairDeck**（@ `2f954d5`，2026-11） | Apache-2.0；部分依赖 SAM 3 / DINOv3 为 gated 模型 | Python + 单图输入，输出 hair cards + spring bones，可导出 GLB/VRM | 直接补当前最缺的「二次元分层头发 + 物理骨」；README 已支持 NVIDIA CUDA 与 Apple MPS | **P1（GPU）**；需 GPU/模型权重与第三方许可复核，本机无 GPU 未跑 |
| **HairMesh for Blender**（v1.2.0，@ `f7187de`） | GPL-3.0-or-later（图标 CC0） | Blender 5.1+ 交互式绘图/编辑；曲线→四边面发束 | 人工/半自动做二次元发束，曲线可回溯调整，适合修 R3 中「刘海被几何裁短后出现缺口」 | **P2 工具**；不是无头生成器，但比继续写头发启发式更可控 |
| **GarmentCode / PyGarment**（论文 2023；第三方汇总称 MIT，未本机复核） | 研究代码，许可以仓库为准 | Python 参数化缝纫纸样 + Warp 布料仿真 | 服装纸样/长度/版型参数化与不同人体适配；不是 VRoid 绑定/权重成品 | **P2 研究**；离「换到本角色并保留蒙皮」还有集成距离 |
| **Costumy**（原型） | 开源原型 | Python：量体→Freesewing 纸样→2D 到 3D 披挂，SMPL 示例 | 自动服装版型/披挂研究；README 明示原型且有局限 | **P3 观望**；不适合当前 JK 资产替换 |

## 4. 小规模实跑：CC0 VRM 模板 + Blender Python 个性化编辑

### 4.1 输入与任务

- 模板：本仓用 R2a 脚本从 CC0 `Base_Female.vrm` + `HairSample_Female.vrm` 现场组装 `build/round4/jk-girl-cc0.blend`（32.342 s；19,654 v / 26,794 f / 99 骨 / 57 个面部形态键），不依赖外部 `.blend`。
- 角色 brief（模拟用户需求）：暖肤色、青绿虹膜、微笑表情、银紫发色、刘海缩短 15%、百褶裙摆缩短 20 mm、珊瑚色领带；导出 `.blend` / `.glb` / `.vrm`。
- 脚本：`workbench/r-experiments/probe_vrm_template_personalize.py`；证据：`docs/media/evidence/vrm-template/template-edit.json`。

### 4.2 实测结果

| 编辑 | 方式 | 实测读数 |
| --- | --- | --- |
| 人体/肤色 | 复制 `Body_SKIN` 材质与 2048² 贴图，RGB × `1.035/0.985/0.945` | 平均 RGB `(0.835,0.677,0.611)→(0.851,0.669,0.577)`，4,194,304 像素变化，alpha 不变 |
| 五官/虹膜 | 复制 `EyeIris` 材质与 1024×512 贴图，色调映射到青绿 | 平均 RGB `(0.319,0.193,0.203)→(0.130,0.530,0.591)`，524,142 像素变化 |
| 五官/表情 | 设置 `Face…Fcl_ALL_Joy` 形态键 | 值 0→0.65；回读后形态键仍在、当前值重置为 0 |
| 头发/发色 | 复制 Hair_01/02 材质与 512×1024 贴图，目标银紫 | Hair_02 均值 `(0.889,0.833,0.844)→(0.820,0.780,0.944)`；Hair_01 为暗底贴图，乘 4 倍上限后 `(0.137,0.113,0.162)→(0.545,0.452,0.638)` |
| 头发/刘海 | `BangsShort15` 形态键：28 个前额发束组件、1,890 顶点向各自顶部 10% 发根缩到 85% | 最大顶点位移 0.03805 m；视觉上刘海变短但出现缺口/参差（几何启发式，非生产级） |
| 服装/裙长 | `SkirtHem-20mm` 形态键：Bottoms 槽 742 顶点中 240 个按高度平滑上移 | 最大位移 0.020 m；仅静姿验证，未测动态碰撞 |
| 配饰/领带 | 复制 `Accessory_Tie` 材质与 256² 贴图，目标珊瑚色 | 平均 RGB `(0.772,0.176,0.087)→(0.895,0.300,0.349)`，65,536 像素变化 |

- 导出：`personalized.blend` 19,633,369 B；`personalized.glb` 13,367,748 B；`personalized.vrm` 18,262,724 B（均在 ignored 的 `build/round5/template-edit/`）。
- 耗时：渲染 before 1.903 s + after 1.743 s、保存 0.357 s、GLB 1.889 s、VRM 5.673 s、VRM 回读探针 11.502 s，**总 25.766 s**；0 API 成本、0 人工干预（不含一次性模板组装 32.342 s）。
- 像素对照：全幅 480×640 中 27,321 像素变化（8.9%）；脸部 480×480 中 69,652 像素变化（30.2%）。
- VRM 回读：99 骨；`BangsShort15`、`SkirtHem-20mm` 均在；57 个面部形态键在；5 张改色图全部 packed；顶点数增加 131（Body 7,572→7,600、Face 2,054→2,055、Hair001 10,028→10,130），面数不变。**没有**恢复任何 VRoid 滑块/曲线参数。

![CC0 VRM 模板编辑前后（上：全身；下：脸部）](media/evidence/vrm-template/template-edit-before-after.png)

**创作判断**：这张图证明「AI 理解换色/换表情/调长度需求 → Blender Python 直接编辑模板」是可行的，手机也能看到明显差异；但刘海只是组件级缩放，边缘缺口说明**没有发束语义参数时，几何启发式做不出设计师级刘海**。这比自研完整编辑器便宜，但不能冒充「从零角色生成」。

## 5. 三条路线对比（统一口径）

| 维度 | 现成角色模板编辑（R2a/R5/V01/V02 + 本轮） | 参数化人体生成（R4 MPFB 2.0.18） | 成熟外部生成器（VRoid MCP / Character Factory / HairDeck） |
| --- | --- | --- | --- |
| 本机 Linux 无 GPU 可自动跑 | **是** | **是** | 否（VRoid MCP 需 Windows/Wine 桌面；Character Factory 需 36.4 GB 权重 + NVIDIA 12–24 GB；HairDeck 需 CUDA/MPS） |
| 首个可用角色/编辑耗时 | 模板 32.3 s；本轮 7 项编辑 25.8 s | 5.35 s 生成写实人体+绑定 | VRoid+GUI 约数分钟到数十分钟（需人工/桌面）；Character Factory 约 1–5 min；HairDeck 单图 GPU 推理 |
| 人工干预 / API 成本 | 0 / 0 | 0 / 0 | VRoid GUI 若不用 MCP 至少多次交互；Character Factory 本地 0 API 但需权重与 GPU；VRoid 软件许可需审查 |
| 实际创作能力 | 现成二次元 JK 基座 + 7/7 本轮编辑；已有换蝴蝶结、拆裙鞋、裙长、定制短靴、48 帧动作 | 写实成年人体、全四边面、137 骨、11 体型形态键；无二次元发/脸/服饰 | VRoid 参数化捏脸/发束/服装完整；Character Factory 文本→绑定角色但不是二次元；HairDeck 只解决头发卡与 spring bone |
| 主要缺口/风险 | 无参数化脸/发束；刘海/裙长是启发式；全三角/UV 图集继承自 VRoid | 风格写实、无 JK 服饰、无头发 | 硬件/桌面门槛；VRoid 非 CC0 且禁止做生成器产品；版本锁定 2.14.0 左右；HairDeck 依赖 gated 模型 |
| 建议 | **P0 当前默认**，继续做小编辑，不建编辑器 | P1 作人体/拓扑基准，不指望它出二次元 | **P1 换环境后各做一次小实验**，不预先引入生产依赖 |

注：表中「本轮 25.8 s」是编辑耗时，不是「从用户提出创意到满意角色总时间」；后者仍缺少用户审美确认闭环，不能用脚本耗时冒充。

## 6. 下一步（小实验，不建框架）

1. **当前机器继续用模板编辑**：把「换色 / 换表情 / 换领结 / 裙长 / 短靴」组合成可交付角色；刘海这类需要曲线参数的部分，先用 Blender `HairMesh` 人工改，不继续堆几何启发式。
2. **有 Windows 桌面或 Wine 时**：在一次性 VRoid Studio 2.14.0 副本上试 `brainrom/vroid-studio-mcp`（MIT，内部 API，Wine 支持），给同一 brief「银紫发、青绿眼、珊瑚领结」，记录首次角色耗时、人工干预次数，并把导出的 VRM 喂给本仓 R3 探针做同口径回读；同时请人核对 pixiv 许可是否允许目标用途。
3. **有 NVIDIA GPU 或 Apple Silicon 时**：分别评估 Character Factory（看二次元 prompt 的实际风格上限）与 HairDeck（补头发卡 + spring bone），只做单角色对照，不接入生产。
4. **不继续做的事**：不自己写 VRoid GUI 自动化；不逆工程 `.vroid` 私有二进制作为生产依赖；不为模板编辑扩张 schema/治理框架。

## 7. 复现

```bash
cd /home/user/motion-studio

# 1) 现场组装 CC0 模板（约 32 s；需要 VRM add-on 4.10.7）
/home/user/bin/blender -b -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/run_r2a_vrm.py -- \
  --bf-vrm /home/user/sockboots-data/r-screen/vrm/base_female/Base_Female.vrm \
  --hf-vrm /home/user/sockboots-data/r-screen/vrm/hairsample_female/HairSample_Female.vrm \
  --out build/round4/r2a-cc0-jk-girl.json --workdir build/round4

# 2) 执行模板个性化编辑（约 26 s；不要把 --factory-startup 加进来）
/home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/probe_vrm_template_personalize.py -- \
  --source build/round4/jk-girl-cc0.blend \
  --workdir build/round5/template-edit \
  --evidence-dir docs/media/evidence/vrm-template \
  --out build/round5/template-edit/template-edit.json

# 3) 校验证据与文档
cp build/round5/template-edit/template-edit.json docs/media/evidence/vrm-template/
python3 -m unittest tests.test_vrm_template_research tests.test_docs
python3 scripts/doc_contract.py --check
```

实跑坑：

- 必须把模板 `.blend` 放在 `blender -b <file>` 位置；只放在 `--source` 参数里，Blender 打开的是空场景（本轮第一次运行因此报 `Body not found`）。
- 材质复制后 VRM 回读的材质贴图在 MToon 节点组内部，直接遍历 `material.node_tree.nodes` 找 `TEX_IMAGE` 找不到；要从 `bpy.data.images` 按改色图名称核对 packed 与均值。
- 纹理整体色调映射会碰到暗底发图（Hair_01）乘数触顶 4.0，所以它的均值不能精确等于目标色；若需精确品牌色，应走 HSL/亮度分离而非简单乘法。
- 刘海选区是「world Y < -0.045 且 Z > 1.38 的连通发束组件」，共 28 个组件；换资产后阈值必须重新看渲染确认。
- R3 的 VRM 导出保留了两个自定义形态键，但当前 Joy 值回读为 0；不要把「形态键存在」与「表情当前激活」混为一谈。
- 原始 VRM、生成的 `.blend`/`.glb`/`.vrm` 都在 ignored 的 `build/` 下，不入 Git；入库的证据只有 1 张对照图和 1 份 JSON。

## 8. 来源（2026-12-23 核对）

- VRoid 官方 FAQ：`.vroid` 与 VRM 格式、VRM 不能再导入编辑 — https://vroid.pixiv.help/hc/en-us/articles/23731198070809-About-file-formats-used-by-VRoid-Studio ；https://vroid.pixiv.help/hc/en-us/articles/39513343637529-What-is-vroid
- VRoid Studio Guidelines（提供内容非 CC0、生成器应用限制）— https://vroid.com/en/studio/guidelines
- `.vroid` ZIP 内容第三方格式汇总 — https://filext.com/fr/extension-de-fichier/VROID
- 四个非官方自动化适配器 — https://github.com/brainrom/vroid-studio-mcp ；https://github.com/froz3ncore/VRoid-Character-MCP ；https://github.com/Karylcode/VRoid-MCP ；https://github.com/nhodges/mcp-vroid
- Character Factory（Apache-2.0，v0.1.2）— https://github.com/character-factory/character-factory ；https://characterfactory.ai/
- M3 CharacterStudio（MIT）— https://github.com/M3-org/CharacterStudio ；https://m3-org.github.io/characterstudio-docs/docs/about/
- HairDeck（Apache-2.0）— https://github.com/hyz317/HairDeck
- HairMesh for Blender（GPL-3.0-or-later，v1.2.0）— https://github.com/riel-gab/hairmesh
- GarmentCode / PyGarment — https://github.com/maria-korosteleva/GarmentCode ；https://pypi.org/project/pygarment/
- Costumy（原型）— https://zalo.github.io/Costumy/
- VRM 1.0 / 0.x 结构与迁移说明 — https://vrm.dev/en/vrm1/ ；https://vtubeme.com/guide/vrm-versions