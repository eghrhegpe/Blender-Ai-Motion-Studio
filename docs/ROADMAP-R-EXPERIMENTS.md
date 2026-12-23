# R 系列：方向性收敛与外部能力替代实验路线图

> 状态：实验记录与路线图（2026-12-23 修订版，含 R0 基线对照与 round4 R2a/R5 结果）。本文是 R 系列（外部角色生成能力替代实验）的路线图、筛选结论、双轨验收口径与治理上限，不含 engine/ 业务改动。
>
> 证据：`workbench/r-experiments/screening.json`（r-screening/v2 源码/许可证筛选）、`workbench/r-experiments/acceptance_template.json`（r-acceptance/v1 模板）、`tools/r_screen.py`（纯标准库校验器）。实跑产物在 ignored 的 `build/round3/`（`r0-baseline.json`、`r4-mpfb-mvp.json`）、`build/round4/`（`r2a-cc0-jk-girl.json`、`jk-girl-cc0.blend`、`r5-bow-transfer.json`）与 `build/round5/`（`jk-girl-unified.blend`、`r2a-unified.json`、`r2a-r3-edits.json`、`r2a-vrm-roundtrip.json`、`r2a-walk-retarget.json`、`renders/final/`）。R2a 详细报告见 [R2A-VRM-IMPORT.md](R2A-VRM-IMPORT.md)。

## 0. 一页结论

- **验收改为双轨**：技术验收（拓扑/UV/权重/动态穿模/骨骼表情/可编辑/导出重开，落在 `r-acceptance/v1` JSON）+ 创作验收（二次元风格、辨识度、脸型眼睛发型还原、服饰轮廓还原、多视角视觉一致性，用固定参考图 + 多视角渲染 + 人工评价，**不建自动审美评分系统**）。不再说“只看 JSON、不看截图好不好看”。
- **round4 已真正产出可交付的二次元角色（R2a）**：两件 CC0 资产（VRoid `Base_Female.vrm` + `HairSample_Female.vrm` 的头发）经 VRM add-on 4.10.7 离线导入、移植发型、合成单一可编辑 JK 少女：`build/round4/jk-girl-cc0.blend`（18.3 MB）+ `.glb`（13.4 MB）+ 5 张多视角 Workbench 渲染 + `r-acceptance/v1` 体检 JSON；全流程 36.4 s、0 人工干预、0 API 成本。
- **R5 最小验证已跑通 + R5b 参数化不对称蝴蝶结**：Motion Studio `bow` 课程产物（78 步）替换了 VRM 角色自带的蝴蝶结（删 214 面），统一缩放到 0.0438 倍、绑定到同一根 `J_Bip_C_UpperChest` 骨，胸骨转 15° 时全体随动（最大位移 37.2 mm、边长比 0.99983–1.00012）；另用 `courses/bow/variants/bow_asym.json`（同一参数化 RibbonSpec 骨架，左 4 段/右 2 段）重放生成新形态（不是缩放烘焙网格），实测左右半幅高 100.7 vs 70.2 mm。跨对象交面按有序 `(idx_a, idx_b)` 计数（修复旧 `min/max` 命名空间混用）：对称 172/172（rest/+15°），不对称 133/133。
- **第二轮真实编辑与创作（2026-12-23）**：`Body` 已用 Blender 原生 `separate(type='MATERIAL')` 拆成 5 个独立对象（UV/顶点组/权重/材质槽/Armature 全保留，11/11 校验）；MToon+EEVEE 出 5 视角正确二次元外观（橙瞳/高光，71.1 s）；可逆 shape key 刘海缩短 15%（1,373 顶点，最大 35.28 mm）与裙长 +5 cm（163 顶点，最大 50.0 mm）；`Walk_12f` 12 帧/24 fps 行走动画 + 逐帧精确穿模审计。详见 `docs/R2A-VRM-IMPORT.md` §13–17。
- **路线重排**：R2a（现成 CC0 二次元 VRM 直接导入）= 当前环境 P0 且已实测；R2b（Windows/macOS 上 VRoid 原生制作与 AI/GUI 自动化）= deferred_env（P0，换机器再做）；R4a（MPFB 社区资产上限）= P1；R5（外部角色 + Motion Studio 知识）= P1；R1 待人工确认 EULA；R3 淘汰；R4 保留为离线四边面人体基座。
- **上游并行线（fa3e6d1）已跑 R2 降级子路线**：CC0 VRoid `AvatarSample_E.vrm` → lochara 0.1 build/check → Blender 5.2.5 + VRM Add-on；0 GPU / 0 API / 0 人工，23.1 s 出角色 GLB（18,271 v / 26,007 tris / 156 骨 / 16 材质 / 41 源形态键 / 31 spring），源 VRM 5/5 局部编辑往返持久；详见 [R2-VROID-CC0-EDITABILITY.md](R2-VROID-CC0-EDITABILITY.md)。缺口：GLB 纯三角面（quad_ratio 0）、45,506 自交、UV 图集复用；该样本内嵌 meta 为 `licenseName=Other`（OpenGameArt 页标 CC0），再分发前需按页面与文件双重复核。它归入 R2b 的降级子路线，与本轮 R2a（直接导入 + 发型移植）互补。
- **round5 统一角色（第三轮）**：R2a 成品 + V02 短靴合并为 `build/round5/jk-girl-unified.blend`（Body/Face/Hair/Hair_Strand_L/Tops/Skirt/Bow_Asym/Boot_L/Boot_R + 99 骨 Armature，18.07 MB）；过膝袜用 V01 纹理遮罩延展（248,066 texel / 3.3 s），新增左侧发束 42 v/38 f，`Walk_M2M_Female_CC0`（Mesh2Motion CC0，34 帧/20 关节/0.476 s 重定向）替换 12 帧手摆；VRM 导出 17.45 MB 重导入通过（99 骨、57 形态键）；`boot-sole` 课程靴直接适配负结果（单侧最少 133 对皮肤交面），短靴沿用 V02 成品。剩余缺口：袜仍是贴图级（无独立袜网格），boot-sole 课程参数未能在该角色上 0 穿模；另有 round4 并行分支在 V02 靴壳上叠加课程饰带/扣件并完成 12 帧逐帧精确零新接触验证（[R2A §21](R2A-VRM-IMPORT.md#21-r2a-短靴硬件与逐帧验证并行分支v02-靴壳--课程饰带扣件)），尚未并入统一文件，也未对 M2M 34 帧步态做逐帧穿模。
- **互补而非竞争**：MPFB 是人体解剖/拓扑基准（四边面、137 骨、无头 5 s）；VRoid 代表二次元创作效率（现成角色、表情、发骨）；Anny 是独立人体参考（104 骨、Apache/CC0，仅参考不入库）。三者关系是互补，不互相替代。

## 1. 四条路线处置决议与冻结清单（a）

上一轮四条路线（round2）到此收口，处置如下：

| 路线 | 上一轮成果 | 决议 | 冻结内容 |
| --- | --- | --- | --- |
| **A** 课程步数压缩 | 袜 74→59 步、靴 142→117 步（`courses/sock-loop/ROUTE-OPT.md`） | **保留为教学资产，不再压缩步数** | 不再以步数下降为目标；靴 117 步未达 80–100 目标，作为已知事实记录，不再开压缩线 |
| **B** 真实脚→袜壳→鞋楦→短靴 | `docs/BODY-FOOT-LAST-EXPERIMENT.md` | **冻结为评估基线** | 不再迭代建模算法；保留其产出的拓扑/自交/贴合数字作为 R 系列对照 |
| **C** 工程可靠性（Pivot/UV/权重/穿模） | `docs/SOCKBOOT-RELIABILITY.md` | **保留并继续扩展验收能力** | 不冻结；C 路的 UV 探针、权重 E0–E3、三层精确穿模、四类负控继续作为验收标尺扩展 |
| **D** 可穿戴套装行走 | `docs/SOCKBOOT-WEARABLE-SET.md` | **冻结为评估基线** | 12 帧行走 + 逐帧三层穿模数字冻结为对照；已知未清穿模（靴筒–B 鞋面 1171 对）只记录不再修 |

**冻结含义**：被冻结的路线（A/B/D）不再接受新的功能或优化提交，只允许：(1) 为 R 系列验收读取其既有产物；(2) 修复会让 `run_tests.py --fast` 变红的回归；(3) 在文档中记录其数字被外部路线超越或印证。C 路是唯一继续吸收新能力的工程线，但新能力只加在「验收与探针」侧，不新增服装 DSL 或角色编辑器。

## 2. 职责边界表（b）

| 能力 | 复用（直接拿来） | 竞争性实验（外部路线 vs 自研，双轨验收） | 保留自研（不外移） |
| --- | --- | --- | --- |
| 二次元角色本体 | R2a CC0 VRM（头发/五官/上衣/裙/袜/鞋现成）；R2b VRoid 编辑器；R1 Humanoit | R2a vs R2b vs R1 vs R4a，按同一 JSON + 同一套渲染视角打分 | 课程式部件建模（袜/靴/裙/蝴蝶结课程） |
| 人体基座 | R4 MPFB（四边面/解剖基准）；Anny（独立参考） | R4 / R4a vs MPFB 社区资产 | 课程重放引擎、D 路行走角表 |
| 服饰部件（袜/靴/蝴蝶结/裙） | R2a 资产自带材质槽；R5 接入课程产物 | R5：Motion Studio 课程产物换上外部角色 | 课程步进重放引擎、精确穿模探针 |
| 骨骼与行走 | Blender 原生 armature；VRM 发骨/裙骨；MPFB 137 骨 | 各路线骨数/权重/姿态拉伸同口径对比 | 课程步进重放、行走帧表 |
| 拓扑/UV/权重/姿态体检 | C 路探针口径（`workbench/r-experiments/acceptance_probes.py`） | 各路线同一 `r-acceptance/v1` | 探针本身、精确穿模谓词、负控 |
| 三层动态穿模 | C 路/D 路 worst-table 口径 | 外部角色（先决条件：独立袜/靴对象） | 三角级精确相交与最坏帧统计 |
| 视觉验收 | 固定参考图 + 多视角 Workbench 渲染 + 人工评价 | 每条路线出同一组视角图，人工并排看 | 多视角渲染脚本（不做自动审美评分） |
| 许可证与来源登记 | `LICENSE-SCOPE.md` 风格 | 每条路线逐项登记（代码/资产/导出物） | 本仓库的来源与授权登记义务 |
| 外部调用封装 | — | — | 只允许 `workbench/r-experiments/` 下的脚本，不进 engine/ |

边界三条硬线：**不进 engine/**；**不新增服饰 DSL 或角色编辑器**；**不碰 `/home/user/motion-studio` 他人工作树**。

## 3. R 系列统一任务定义（c）

**同一个任务，所有路线跑同一份**：产出一个**可编辑的二次元 JK 少女角色**——含头发、五官、上衣、百褶裙、长袜、短靴六类部件，并带一套**骨骼行走**动作（至少 12 帧、含髋/膝/踝屈伸）。

| 编号 | 路线 | 优先级 | 状态 | 形态 |
| --- | --- | --- | --- | --- |
| **R0** | Motion Studio 自研基线 | 对照 | 已测（round2/3） | 课程产物（袜 59 步 + 靴 117 步 + 裙 85 步）+ Anny 真实人体 + E5-D 袜/靴筒 + D 路套装行走 |
| **R1** | Humanoit | P1 | deferred（待确认 Epic EULA） | MIT 开源桌面编辑器（浏览器）+ MCP，角色数据来自 MetaHuman 衍生资产 |
| **R2a** | 现成 CC0 二次元 VRM 直接导入 Blender | **P0** | **已测（round4）** | 不装 VRoid、不跑 lochara 生成模块；直接导入许可明确的 VRM，用 VRM add-on + Blender 原生编辑 |
| **R2b** | Windows/macOS 上 VRoid Studio 原生制作与 AI/GUI 自动化 | **P0（换机器）** | deferred_env（降级子路线已跑，见 R2-VROID-CC0-EDITABILITY.md） | VRoid Studio 闭源 GUI 制作 → VRM/GLB → lochara CLI build/check/export / GUI 自动化；本机已用 `AvatarSample_E.vrm` 跑通 lochara build/check/export 与 VRM 编辑往返 |
| **R3** | CXP Character Forge | — | 淘汰 | Claude Code/Codex 的 agent skill 流程（Tripo 云 API + Houdini + Blender/VRM） |
| **R4** | MPFB + Blender 原生 | P1 | 已测（round3） | Blender 扩展 2.0.18，无头 `bpy.ops.mpfb.*` 生成四边面人体/绑定 |
| **R4a** | MPFB 社区资产上限 | P1 | 待做 | MPFB 人体 + 社区发/衣/袜/靴资产，看能否接近二次元 JK 目标 |
| **R5** | 外部角色 + Motion Studio 建模知识 | P1 | 最小验证已做（round4） | 在同一成熟二次元角色上替换/叠加课程产物（蝴蝶结/百褶裙/袜/靴），检验建模知识跨人体迁移 |

**互补关系**：MPFB 回答「人体解剖与四边面拓扑能做到什么标准」；VRoid（R2a 的现成 VRM 与 R2b 的原生制作）回答「二次元角色创作效率与风格上限」；Anny 回答「独立于两者的真实人体比例/权重参考」。三者不是三选一的竞争对手，而是同一管线里可组合的三块：R2a 角色 + C 路穿模探针 + 课程部件（R5）已经实际组合过一次。

### 3.1 双轨验收

| 验收轨 | 内容 | 载体 | 判定方式 |
| --- | --- | --- | --- |
| **技术验收** | 可编辑网格、四边拓扑占比、非流形/退化/自交、UV 岛数/重叠/翻面/拉伸、骨权重与姿态测试、三层动态穿模（人体–袜 / 袜–靴 / 靴自交）、骨数与形态键/表情、导出重开、耗时、人工干预、API 成本、可修改性、许可证 | `r-acceptance/v1` JSON（第 4 节字段） | 数值对照 R0/R4 基线；硬门槛（可编辑、导出重开、许可证）缺一不可 |
| **创作验收** | 二次元风格、辨识度、脸型/眼睛/发型还原、服饰轮廓还原（上衣/百褶裙/长袜/短靴）、多视角视觉一致性 | 固定参考图 + 每路线同一组多视角 Workbench 渲染（front/right/back/left + 近景） + 人工评价记录 | 人工并排看渲染与参考图，按 1–5 档逐项打分并写一句理由；**不建自动审美评分系统**，不把审美做成脚本分数 |

两条轨都过才算「任务达成」；技术全绿但创作不达标 → 标为部分；创作像但技术有硬伤（无权重/不可编辑）→ 也只能标部分。

### 3.2 核心验收任务

真正的“可修改角色”不是看静态图，而是给已有角色连续做下面 8 件事（每步记录是否可做、用了什么操作、耗时）：

| 序号 | 修改任务 | 验收点 | 当前状态（R2a 角色） |
| --- | --- | --- | --- |
| 1 | 刘海缩短 15% | 能选中刘海发片并沿长度方向可逆缩放/裁切 | 已完成：`Bangs_Shorten_15pct` 形态键（20 前刘海壳/1,373 顶点/最大 35.28 mm，§16） |
| 2 | 左侧加一束头发 | 能复制/新建发束并绑定到 `HairJoint` 骨 | 已完成：`Hair_Strand_L` 42 v / 38 f，绑 `J_Bip_C_Head` 100%（§19.4） |
| 3 | 裙子加长 5 cm | 裙摆能整体拉长且跟随裙骨/腿骨 | 已完成：`Hem_Lengthen_50mm` 形态键（163 顶点/50.0 mm，腰带区不动，§16） |
| 4 | 蝴蝶结换不对称款 | 旧蝴蝶结可删除、新蝴蝶结可绑定并随胸骨运动 | 已完成：`bow_asym` 原生重放 1,846 全四边面，绑 `J_Bip_C_UpperChest`（§16） |
| 5 | 短袜换过膝袜 | 袜与鞋是独立对象/可单独替换 | 部分：第三轮纹理遮罩延展为过膝外观（§19.3），仍是皮肤贴图、无独立袜网格 |
| 6 | 乐福鞋换短靴 | 鞋是独立对象/可单独替换 | 已完成：统一角色合入 V02 短靴，旧鞋进排除集合（§19.1）；round4 并行分支追加课程饰带/扣件与 12 帧逐帧零新接触（§21） |
| 7 | 修改后播放行走 | 角色有可播放的行走动画（≥12 帧，髋/膝/踝） | 已完成：`Walk_M2M_Female_CC0` 34 帧（Mesh2Motion CC0 重定向，20 关节），并有 12 帧手摆基线（第三轮替换） |
| 8 | 撤销一次修改 | 修改可回退（.blend 版本/编辑历史/参数化步骤） | 部分：Blender 原生 undo + 另存版本可回退；无参数化步骤历史 |

## 4. 统一验收 JSON 模板字段（d）

模板文件：`workbench/r-experiments/acceptance_template.json`（`schema: r-acceptance/v1`），校验器 `tools/r_screen.py`。JSON 只承载**技术验收**；创作验收走第 3.1 节的渲染 + 人工评价。

| 顶层字段 | 含义 |
| --- | --- |
| `schema` / `route` / `route_name` / `generated_at_utc` | 版本、路线编号、工具与版本、生成时间 |
| `tool` | 工具、是否离线、`api_cost_usd`（美元）、`man_interventions`（人工干预次数） |
| `character` | 原型、与目标匹配度（`target_match`）、形态键等角色属性 |
| `outputs` | `editable_mesh`（是否可编辑网格）、产物文件与字节数、导出重开结果 |
| `topology.base` | 顶点/面/四边/三角/N 边、`quad_ratio`（四边占比）、非流形边、边界边、退化面、孤立点 |
| `topology.evaluated` | 修改器求值后的三角数与**自交对数**、包围盒 |
| `uv` | `uv_layer`、岛数 `islands`、重叠面积比、翻面比例、拉伸 p95、2K 下密度 px/m（中位/p5/p95） |
| `skin_weights` | 骨数、受权重顶点、未加权顶点、最大/平均影响数、>4 影响占比、权重和 min/max（只统计与骨骼同名的顶点组） |
| `pose_test` | 每个姿态的骨骼角度、最大位移、边拉伸 max/p99/min、自交对数 |
| `three_layer_penetration` | 三层动态穿模：`human_sock`（人体–袜）、`sock_boot`（袜–靴）、`boot_self_intersection`（靴自交），每项 `{frame, intersections, depth_mm}` 或 `null`+说明 |
| `timing_s` | 分阶段耗时（生成/绑定/导出/探针），键名自由 |
| `post_gen_editability` | 生成后局部可修改性（对象、形态键、骨、UV 层、可重放步骤） |
| `license` | 代码/资产/导出物许可证逐项登记，未知写 `null` |
| `limitations` | 诚实列出未覆盖或失败项 |

度量口径（与 C 路/D 路探针一致，不重新发明）：四边占比 = quads / faces（基础网格）；自交 = 修改器求值后三角面 BVH overlap 对数；UV 探针用 512 光栅估重叠、2048 目标分辨率估密度；姿态测试绕骨点头部世界轴旋转；穿模最坏帧取逐帧精确三角谓词的最大值。多网格角色（R2a 的 Body/Face/Hair001）把各网格分别放在 `per_mesh` 嵌套键里，顶层聚合值可写 `null` 并在 `note` 说明——R2a 未暴露需要新增顶层 schema 的缺口，因此模板与 schema 保持 `r-acceptance/v1` 不变。

## 5. 源码与许可证筛选结果（真做，不纸面）

完整字段与证据见 `workbench/r-experiments/screening.json`（schema `r-screening/v2`：旧 R2 拆成 R2a/R2b，新增 R4a、R5）。摘要：

| 路线 | 仓库/来源 | 许可证 | 本机可获取性 | 本机实跑 | 决议 |
| --- | --- | --- | --- | --- | --- |
| **R1** Humanoit | `github.com/azakhary/humanoit` @ `ab8ca9cf` | MIT（代码/文档/Companion/3 张贴图）；models/artwork 排除 | Node ≥ 22.12 + 桌面 Chrome/Edge + Companion；`setup:local` 需接受 Epic Unreal Engine EULA（未代签） | `npm ci` 成功；`npm run test:public` 334 pass / 0 fail / 9 skipped | `defer_manual_confirm`（P1） |
| **R2a** CC0 二次元 VRM 直接导入 | `Base_Female.vrm`（zip sha256 `bf2717cf…`，VRM `1995f174…`）+ `HairSample_Female.vrm`（zip `e00fc661…`，VRM `d9ef39f0…`），OpenGameArt CC0 镜像 | **CC0**（两文件 VRM meta `licenseName=CC0` + VRoid FAQ + OpenGameArt 页面） | VRM add-on 4.10.7（extensions.blender.org，sha256 `7ff779e6…`，Blender 4.2–5.4）离线安装；无 GUI/账号/GPU | round4 实跑：导入+合成 36.4 s；19,654 v / 26,794 f；99 骨；56 形态键；`.blend` 18.3 MB + `.glb` 13.4 MB + 5 张渲染 | `enter_actual_run`（P0，已测） |
| **R2b** VRoid Studio 原生制作 | VRoid 官网 v2.18.0（闭源）；`github.com/ANonABento/lochara` @ `c0e1dd6d`（MIT） | VRoid 闭源专有（可商用导出，禁止再分发软件/做生成器产品）；lochara MIT | VRoid 仅 Windows/macOS/iPadOS（无 Linux、需 GUI）；lochara 生成需 Apple Silicon 或 NVIDIA | `lochara doctor`：Blender ok、npx ok；mflux 缺、AssetFurnace 未装、VRoid Studio 缺 | `deferred_env`（P0 换机器） |
| **R2b 降级子路线**（上游 fa3e6d1） | `AvatarSample_E.vrm`（OpenGameArt CC0 页；内嵌 meta `licenseName=Other`，需双重复核）→ lochara @ `c0e1dd6d`（MIT） | 见左；VRM Add-on MIT/GPL | Linux 无 GPU 可跑：lochara build/check + Blender Cycles 渲染 + VRM 编辑往返 | 23.1 s；GLB 0.56 MB / 18,271 v / 26,007 tris / 156 骨 / 16 材质 / 2 命名形态键；45,506 自交、UV 重叠 0.969；5/5 编辑回读 | 子路线实跑（归属 R2b） |
| **R3** CXP Character Forge | `github.com/CXP-2024/cxp-character-forge` @ `db9f7a23` | **无 LICENSE 文件**；上游 tripo.py 未声明许可 | agent skill 流程；需付费 Tripo 云 API + Houdini Indie + Blender/VRM 插件 | 仅克隆（1.5 MB）；未消费 API 额度 | `reject` |
| **R4** MPFB + Blender 原生 | `github.com/makehumancommunity/mpfb2` @ `30c159e4`；extensions.blender.org v2.0.18（zip sha256 `c075b3e9…`） | 代码 GPL-3.0-or-later；核心资产 CC0-1.0 | 离线 zip 安装到 Blender 用户扩展；无 GUI/账号/GPU | `create_human` 0.498 s → 19,158 v / 18,486 四边面；137 骨；整脚本 5.35 s | `enter_actual_run`（P1，round3 已测） |
| **R4a** MPFB 社区资产上限 | 同 R4（mpfb2）；社区 asset pack 未下载 | 核心同 R4；社区 pack 条款**未核** | 需先核对 asset pack 清单/体积/许可 | 未执行；核心包仅默认写实人体 | `backlog`（P1） |
| **R5** 外部角色 + Motion Studio 知识 | 仓库 @ `d0f8d63`；`courses/bow/bow.json`（78 步）；`build/round4/jk-girl-cc0.blend` | 仓库 MIT；角色 CC0；课程产物仓库 MIT | Blender 无头脚本；engine 无导入动词 | round4 最小验证：课程蝴蝶结 1,854 v / 1,846 四边面，缩放 0.0438，替换 214 面，随胸骨刚性运动，8.3 s | `backlog`（P1，最小验证已做） |

关键坑（复现时最容易踩）：`blender --command extension install-file -r user_default -e <zip>` 之后**不要**用 `--factory-startup` 或 `read_factory_settings` 跑脚本，否则用户级扩展（MPFB/VRM）不加载；VRM add-on 在 `blender -b` 下须直接 `bpy.ops.import_scene.vrm(filepath=...)`；MPFB 的头部选择组会污染权重统计，权重指标必须只数骨名组；VRoid 资产的 `Body` 网格 `matrix_world` 含 180° 绕 Z 旋转（局部坐标 y 为正、世界坐标前沿在 −Y）。

### 5.1 R2a 实跑结果（`build/round4/r2a-cc0-jk-girl.json`）

| 指标 | 数值 |
| --- | --- |
| 产出 | `build/round4/jk-girl-cc0.blend`（**18,313,432 B**）+ `jk-girl-cc0.glb`（13,355,712 B）+ `renders/jk-girl_*.png` + `renders/mtoon/jk-girl-mtoon_*.png` + `jk-girl-parts.blend` + `jk-girl-edited.blend` |
| 组装 | `Base_Female`（脸+身体+制服）+ `Hair001`（双马尾+猫耳，16 根 `HairJoint` 骨）；头骨高差 −0.03432 m；删 394 个 `HairBack` 面；骨 83→99；重开验证通过（Armature/Body/Face/Hair001，99 骨） |
| 拓扑 | 19,654 v / 26,794 f，**全三角（quad_ratio 0.0）**，非流形 0、退化 36（Hair001）、边界 11,576、孤立点 0 |
| 自交（精确三角谓词，排除共享顶点邻接） | **24,560 对** = `near_contact_candidate` 20 + `inter_component_intersection` 24,515 + `intra_component_intersection` 25（Body 1,313=1,288+25【Body_SKIN 20+Tops 5】；Face 1,162=1,154+8；Hair 22,085=22,073+12）；旧探针 AABB 数 24,573 保留在 `self_intersection_pairs_bvh_overlap` |
| 原生拆分 | `bpy.ops.mesh.separate(type='MATERIAL')` → `Part_Body`(4,648v/7,732f) / `Part_Tops`(1,425/2,066) / `Part_Skirt`(742/700) / `Part_Shoes`(542/540) / `Part_Tie`(215/214)；11/11 校验（顶点/面/权重和 7,572.0/条目 18,493/UV 和 33,376.8892 守恒；UV、99 顶点组、单材质槽、ARMATURE 修改器保留）；无 Body Mask，服装下为完整 44 壳人体（5,096 上衣覆盖区面 + 1,090 腿部面） |
| MToon + EEVEE | 23 个 MToon 材质组 + 6 个 Outline 修改器；5 视角 71.1 s（480×720×4 + 600×600 face）；橙瞳/高光/发丝高光正确；软件 GL 1–2 px 采样斑点用 3×3 中值滤波抑制 |
| 创作任务 | 刘海 −15%（`Bangs_Shorten_15pct`，20 前刘海壳/1,373 顶点/最大 35.28 mm）；裙 +5 cm（`Hem_Lengthen_50mm`，163 顶点/50.0 mm，下摆 0.7215→0.6715 m）；不对称蝴蝶结 `Part_Bow_Asym`；`Walk_12f` 12 帧/24fps（10 骨，key 1/4/7/10/13）；逐帧穿模：Body–Skirt 72、Body–Tops 335、Body–Shoes 132–134、Skirt–Tops 150–154、Skirt–Shoes 0、Bow–Tops 88 |
| UV | Body 182 岛 / 重叠 0.952 / 翻面 0.024 / stretch_p95 2.759 / 2K 密度 1995.9 px/m；Face 35 岛 / 重叠 0.963 / stretch_p95 3.96；Hair 264 岛 / 重叠 1.0 / stretch_p95 4.10（VRoid 镜像与共享图集 UV，烘焙不友好） |
| 权重 | 未加权 0、最大影响 4、**>4 影响 0.0%**、权重和 1.0；Body 平均 2.442；Face 最大 1；Hair 平均 1.296（含 16 根发骨） |
| 表情/骨 | Face 56 个表情形态键；99 骨 = 83 基础 + 16 发骨；裙 12 根 `J_Sec_*Skirt` 骨 |
| 姿态（仅 Body） | 髋 25° max 2.0818 / p99 1.0816；膝 −45° 1.8702 / 1.0039；踝 15° 1.1971 / 1.0032；组合 2.0818 / 1.1263；rest 自交 1307 |
| 三层穿模 | 人体–裙 72、人体–上衣 335 为既有基线（见上）；统一角色已合入 V02 短靴（§19.1），round4 并行分支在 rest + 12 帧中测得靴–皮肤/裙/自交、饰带/扣件–皮肤/裙全 0（§21，尚未对 M2M 34 帧统计）；**人体–袜 / 袜–靴独立层仍不成立**：袜是皮肤贴图（Bottoms 槽只有裙 700 面） |
| 耗时 | 总脚本 37.4 s（导入 base 10.9 s、导入 hair 12.4 s、导出 GLB 2.1 s、探针 3.2 s（含精确自交 0.66 s）、渲染 7.0 s、重开 1.0 s）；另 MToon 71.1 s、拆分 5.8 s、创作 13.5 s、修改后 MToon 64.2 s；API 0 USD；人工干预 0 次 |
| 许可证 | 两件资产 CC0 1.0 |

### 5.2 R5 最小验证（`build/round4/r5-bow-transfer.json`）

| 指标 | 数值 |
| --- | --- |
| 课程产物 | `python3 studio.py preview bow` → `build/bow/preview/output/bow/model.blend`；烘焙 BEVEL/SUBSURF/MIRROR/SOLIDIFY 并合并后 1,854 v / 1,846 f，quad_ratio 1.0，非流形 0、边界 0、退化 0，自交 212 对（蝴蝶结自身层叠） |
| 拟合 | 统一缩放 0.0438（对齐 VRM 原蝴蝶结宽 0.1303 m）；落位 bbox x −0.0654…0.0648、y −0.0836…−0.0660、z 1.2444…1.3298；人工拟合 1 步 |
| 替换 | 删除 `Body` 中 `Accessory_Tie` 214 面；`MS_Bow` 100% 权重绑到 `J_Bip_C_UpperChest`（与原蝴蝶结同一根骨） |
| 检查 | 蝴蝶结–身体跨对象相交 172 对（rest；背面贴背心）；胸骨 +15°：全体随动（最大位移 37.2 mm）、边长比 0.99983–1.00012、跨对象相交仍 172 对 |
| 耗时 | 8.3 s（另需一次 ~25 s 的 `studio.py preview bow`）；0 USD |
| 引擎缺口 | `engine/command_catalog.py` 68 个动词中 import/export/open/save = **0**；外部 VRM 无法进入引擎课程会话；课程蝴蝶结没有参数化宿主绑定 |

**R5b 参数化不对称变体（`build/round4/r5b-bow-asym-transfer.json`）**：`courses/bow/variants/bow_asym.json`（112 步，无 MIRROR；左 4 段 280 mm 深缺口、右 2 段 60 mm 浅缺口）→ `engine/native_replay.py` 原生重放 4 s → `build/bow-asym-native/model.blend` → R5 脚本替换：1,854 v / 1,846 全四边面，缩放 0.0438，删 `Part_Tie` 214 面，绑 `J_Bip_C_UpperChest`；左右半幅高 100.7 mm vs 70.2 mm（差 30.5 mm）；跨对象交面 rest/posed = 133/133；总耗时 8.8 s。该变体由参数化骨架重新生成几何，**不是**缩放/拉形对称烘焙网格。

### 5.3 R0 与 R4 基线（round3，保持有效）

- **R0（`build/round3/r0-baseline.json`）**：sock-loop + boot-sole 648 v / 603 f（quad 592、tri 8、ngon 3，quad_ratio 0.9818），非流形/退化/自交 0；无 UV（仅 smart-project 对照）；D 路 worst_table：人体–袜 0、袜–靴 walk_02 523 对 / 48.45 mm、靴自交 0、人体–裙 13 对 / 0.285 mm、人体–B 鞋面 147 对 / 14.358 mm、靴筒–B 鞋面 1171 对 / 29.962 mm；B 路 130.76 s、D 路 111.5 s。
- **R4（`build/round3/r4-mpfb-mvp.json`）**：19,158 v / 18,486 全四边面，quad_ratio 1.0，非流形/退化 0，自交 32；UV `UVMap` 444 岛、重叠 0、翻面 0、stretch_p95 11.99、2K 密度 1062.7 px/m；137 骨、>4 影响 20.54%、权重和 0.9998–1.0；姿态 髋 25° 1.754、膝 −45° 1.505、踝 15° 1.224；总脚本 5.351 s。

**三方一句话对照**：R4 赢在四边面/解剖标准与速度；R2a 赢在二次元完成度与现成服饰/表情；R0 赢在已有课程产物与精确穿模数字。三者缺陷也互补：R4 无二次元与服饰；R2a 全三角、服饰不独立、无动画；R0 无单一角色与 UV。

### 5.4 R3 模板编辑与外部生态调查（2026-12-23）

- **自动化调查**：VRoid Studio 无官方 CLI/API，VRM 不能回 VRoid 编辑，`.vroid` 为私有 ZIP；但已有 4 个 MIT 非官方 MCP（BepInEx/Frida 内部 API 或截图 OCR），均绑定 Windows/Wine + VRoid Studio 2.14.0 左右，不是当前 Linux 无头服务器依赖。官方 Guidelines 明确 VRoid 提供内容非 CC0、且禁止拿它做生成器应用。
- **模板编辑实跑**：在 R2a CC0 `jk-girl-cc0.blend` 上用 `probe_vrm_template_personalize.py` 做 7 项编辑（暖肤、青绿虹膜、Joy 0.65、银紫发色、刘海缩 15%、裙摆 −20 mm、珊瑚领带）：总 **25.766 s**、0 API、0 人工；`.blend/.glb/.vrm` 均导出；VRM 回读 99 骨、57 面部形态键 + `BangsShort15`/`SkirtHem-20mm`、5 张改色图 packed；但 Joy 当前值回读为 0，顶点因拆分 +131、面数不变，刘海几何启发式出现缺口，非生产级。
- **生态筛选**：MPFB 2.0.18 做写实人体/四边面基准（5.35 s）；Character Factory（Apache-2.0）需 36.4 GB 权重 + NVIDIA 12–24 GB；HairDeck（Apache-2.0）需 CUDA/MPS；HairMesh（GPL-3.0+）适合作人工修刘海；M3 CharacterStudio / GarmentCode 仅作后续参考。当前默认仍是模板编辑，不建新编辑器。
- 详表、来源与复现：见 [VRM-TEMPLATE-ECOSYSTEM.md](VRM-TEMPLATE-ECOSYSTEM.md)。

### 5.5 第三轮：统一角色、P0 知识迁移与成熟动画（2026-12-23，`build/round5/`）

- **语义修正**：`run_r2a_vrm.py` 自交分类改为客观命名 `near_contact_candidate` / `inter_component_intersection` / `intra_component_intersection`，不再由跨壳/同壳推断“合理设计层叠/真实穿透”；精确读数保持 24,560（20 / 24,515 / 25），深度代理不变；重跑后 `r2a-cc0-jk-girl.json` 已更新。
- **统一角色**：`merge_r2a_unified.py` 把 V02 短靴（各 1,480 v/1,442 f、3 材质、最大 3 影响、无未加权）旋转 180° 并入 R2a，乐福鞋进排除集合；`jk-girl-unified.blend` 15,234,034 B（加发束/过膝袜后 18,071,308 B），重开 9 可见网格 + 99 骨 Armature，`J_Bip_L_Foot` 25° 靴位移 60.23 mm。
- **靴迁移**：`boot-sole` 课程产物直接叠加 796/93/97 对皮肤交面（Upper/Sole/Heel），单侧缩放扫描后最少 133 对 → **负结果未采用**；交付靴沿用 V02。（V02 本身基于课程 foot-last 截面/环连接原语，48 帧 0 穿模。）
- **过膝袜**：课程 `sock-loop` 为镜像 0.4 m 脚筒（224 v/209 f），不适配大腿；E6 自研单只 16,576 三角、精确验证 36–55 s/姿态、低面数失败；采用 V01 纹理遮罩模板延展 z 0.435–0.665 m（532 目标面、248,066 texel、3.318 s、0 共享 UV texel、alpha/遮罩外不变）→ 视觉过膝、无独立袜几何。
- **发束**：`Hair_Strand_L` 42 v/38 f，7 站×6 边椭圆截面、Head 100% 权重，新增独立网格（非参数修改）。
- **动画**：Mesh2Motion CC0 `Walk_Female`（`mesh2motion-assets` LICENSE=CC0 1.0，0–33 帧/24 fps/147 骨控制架/T-pose）→ 34 帧、20 关节 world rest-delta 重定向（0.476 s，髋平移峰值 82.95 mm）；Mixamo 需账号登录未用，VRMA Add-on 支持导入/导出但本轮未取到 VRMA 文件。
- **VRM 往返**：导出 17,445,332 B（operator FINISHED，含一条 exporter 材质日志异常），新进程重导入 11.22 s：99 骨、9 网格、unweighted=0、Face 57 形态键（含 Basis）、23 材质、24 图像；靴无 UV。
- **渲染**：`build/round5/renders/final/unified_{front,right,back,left,face,boots}.png` 与 `walk_m2m_f{01,06,12,18,24,30}_right.png`（MToon + EEVEE，PIL 3×3 中值滤波）；记录 `r2a-final-render.json`。

### 5.6 发束专业造型小实验（2026-12-23）

- **修正 R3 两个硬伤**：旧法「整卡向发根缩 0.85」会连宽度/厚度一起缩；旧改色按均值比 × clamp 4，暗底达不到目标且高光硬截断。改按发卡 UV 流向拆环带（`Hair001` 264 组件 / 160 张多环 UV-flow 发卡），用 Face/EyeIris 相对几何选 28 张刘海卡 / 2,160 v。
- **独立参数对照**：`BangsLength-15pct` 长度 0.8496×（宽 1.0000、厚 0.9935）；`BangsWidth+20pct` 宽 1.2000×（长 1.0000、厚 1.0000）；`BangsCurl-10deg` 曲率 -10°（长 1.0074、宽 1.0000、厚 0.9955）；未选中顶点位移 0，三者=1 组合长 0.8589 / 宽 1.1999 / 厚 0.9861。
- **亮度改色**：旧法 Hair_01 硬截断 4.73%、Hair_02 21.82%；新法 Gamma+目标色度+高光软压缩，两张图均 **0% 硬截断**，Hair_02 亮度相关 0.9988、Hair_01 0.9573；输出 23.254 s / 0 API / 0 人工，视觉对照旧刘海缺口/尖刺→新连续齐刘海。
- 限制：仅编辑 28 张已有刘海卡，不新建发束/发际线；静态 rest 姿态；厚度为 3 顶点环的几何代理。报告与复现：[HAIR-STRAND-STYLING.md](HAIR-STRAND-STYLING.md)。

### 5.7 R6：实际作品观感改善（2026-12-23，`build/round6/`）

- **基线保护**：`build/round5/jk-girl-unified.blend` 未改；新增 `build/round6/jk-girl-polished.blend` 17,834,554 B，仅局部重做发束/鞋靴/袜材质，未改人体/骨架/动画/检测框架。
- **过膝袜根因**：旧 R3 只对 532 个带内面单像素栅格（UV 碎片/边界/旧袜上沿漏刷成白缝、纵缝、膝横线）+ 只换 BaseColor 未同步 ShadeMultiply（原肤图泄漏）+ Body MToon 的 `Matcap_Rim` factor=1 在膝/胫不规则法线上放大白点；新 `clean_socks` 对全腿脚 1,876 面 2× 超采样重绘（1,004,058 texel、2.763 s、保护 240 共享 texel），同时替换 BaseColor/ShadeMultiply 并把 Body MatCap Factor 清零 → 对照渲染白斑/接缝消失（`renders/compare/sock_rootcause.png`、`compare_legs.png`）。
- **发束**：删除棕色带，重建 3 束扁椭圆锥形黑发片（160 v/142 f、复用原 Hair MToon 材质/UV patch、Head 100%），`compare_face.png` 与双马尾同色同高光。
- **短靴**：V02 鞋面 + `Boot_L/R_Trim`（≈650 v/410 f/侧）分层外底/沿条/后跟/靴口/双环带+铜扣/鞋带/鞋头帽，深咖皮革+橡胶底，明显区别于单色雨靴；仍非重做楦型/未测 trim 穿模。
- **行走视频**：逐帧最低靴底 z 由均值 23.4 mm（峰值 54.3 mm）贴地归零，地面网格以 0.995 m/s 后移，接触段残余滑步 R 6.2 / L 10.4 mm；33 帧 24 fps 固定侧视+斜视 mp4/gif（`renders/walk_side.mp4`、`walk_oblique.mp4`、`walk_side_by_side.mp4`、`walk_side.gif`）；手指无关节动画、无脚底 IK/裙发物理。
- **成本**：润色 4.8 s，静态 6 视角 59 s/组，行走两视角 ≈168 s/组；0 API/0 人工。来源（VRoid 发束 guide、鞋靴分片/沿条工艺、CC0 许可页）与复现命令见 [R2A-VRM-IMPORT.md](R2A-VRM-IMPORT.md) §22。

### 5.8 脸型研究：MPFB 形态资产实跑 + VRM 三脸型预设（2026-12-23）

- **F1 MPFB 实跑**：19,158 v / 18,486 四边面人体上加载 15 个 CC0 target；`head-oval` 2,143v/15.87mm、`head-diamond` 645v/22.42mm、`l-cheek-volume-incr` 210v/9.46mm、`chin-width-decr` 142v/5.11mm、`chin-prominent-incr` 116v/11.9mm。三套预设 Oval/SharpV/RoundYouth 分别移动 2,381 / 834 / 2,283 v，直观可见头脸轮廓差异。
- **F2 VRM 三预设**：仅 `Face_00_SKIN`（780 v）加 3 个可叠加形态键 `FacePreset_Oval` / `SharpV` / `RoundYouth`；KD 距离保护使非皮肤顶点位移 **0.000 mm**，原有 57 形态键、Joy/Surprised 坐标哈希、材质、贴图、拓扑全不变。下颌宽 119.95→111.31 / 100.75 / 128.82 mm；眼→下巴高 92.09→92.55 / 95.31 / 88.40 mm；3/4 视角初版 RoundYouth 因脸颊外扩过大与侧鬓交面出黑边，改为下颌+下脸缩短+前向体积后修正。
- **F3**：跨拓扑形变迁移未实现，本轮验证了语义/量级可迁移、顶点数组不可直接复制；总 **42.032 s**、0 API、0 人工，导出 MPFB/VRM `.blend` 与 `.glb`。限制：只做脸形轮廓，不含鼻/眼/唇重设计；未做 VRM 往返；表情叠加未动画回放。报告：[FACE-SHAPING.md](FACE-SHAPING.md)。

### 5.9 面部语义滑块与眼型控制（2026-12-23）

- **独立滑块**：在 CC0 VRM `Face` 上加 7 个脸型键（JawWidth/ChinWidth/CheekOut/CheekForward/Height/TempleWidth/ChinForward）+ 4 个眼型键（EyeWidth/EyeHeight/EyeSpacing/EyeTilt），共 68 键（含原 57 + Basis）；预设改为键值组合，组合与上一轮直接公式最大差 **0.0 mm**。
- **眼型**：眼复合体 778 v（EyeWhite/Eyeline/Eyelash/EyeIris/EyeHighlight/EyeExtra）+ 18 mm 欧氏衰减周围皮肤；BigRound / SharpCat / WideDroop 各移动 1,014 v，最大 6.94 / 7.63 / 6.21 mm；嘴唇、眉毛、远皮肤位移 0.000 mm；单眼包围盒宽高比 83.51/49.48 → 93.54/56.90（BigRound）、89.36/44.45（SharpCat）、81.01/55.22（WideDroop），内间距 21.02→14.74/15.86/27.69 mm。
- **表情组合**：Before/SharpV/RoundYouth × Neutral/Joy 0.8/Surprised 0.8/Blink 1.0 共 12 张，无明显撕裂，当前幅度无需修正键。
- **修正与回读**：`topology_unchanged` 改为顶点/面/边哈希；皮肤独占顶点（0 共享边界）；MPFB 保留 24 个预设键；GLB/VRM 回读 68 键全部新键+原表情存在；总 111.277 s。限制：眼衰减为欧氏距离非曲面 Dijkstra，眉毛未跟随，无动画/运行时绑定测试。报告：[FACE-SLIDERS.md](FACE-SLIDERS.md)。

### 5.10 三个可编辑可动画的角色（2026-12-23）

- **13 键组合**：7 脸型 + 4 眼型 + 2 新增眉毛键（`BrowHeight` 4 mm/单位、`BrowSpacing` 2 mm/单位，仅 110 个眉毛顶点）→ 70 键含 Basis；三个角色 SweetOval / CoolSharp / GenkiRound 各移动 1,381–1,387 顶点，最大 6.94 / 10.99 / 10.47 mm，嘴唇 0.000 mm。
- **辨识度**：下颌 111.31 / 100.75 / 128.82 mm（基线 119.95），眼高 56.90 / 44.45 / 55.22 mm，内眼角间距 14.74 / 15.86 / 27.69 mm（基线 21.02），眉高 1484.94 / 1482.54 / 1486.14 mm——三个方向参数不重叠。
- **权重对照**：欧氏 6–20 mm vs 2–18 mm 权重相关 0.9898、6 顶点差 >0.3、BigRound 位移最大差 1.92 mm；网格 Dijkstra 4–25 mm 相关 0.8141、94 顶点、6.52 mm（均值 0.52 mm），嘴唇权重三种方案均为 0 → 继续用欧氏。
- **可动画**：`J_Bip_C_Head` 转头 18°/歪头 12° + `Eye_Close 0.7` / `ALL_Joy 0.6`，4 列 × 3 行使三个角色正常闭合与微笑；滑块范围显式覆盖所有负值预设（FaceJawWidth −1.6…1.0、EyeHeight −0.8…1.5），逐角色原生求值最大误差 0.000281 mm；GLB 0.50 s / VRM 10.09 s 回读均 70 键；总 63.335 s。限制：眼白卡片内角在眼宽 >+0.8 时露出直边、眉毛为刚体卡片、动画仅静帧。报告：[FACE-CHARACTERS.md](FACE-CHARACTERS.md)。

### 5.11 空间曲线与立体发束知识（2026-12-23，并行线）

- L5 飘带 / L6 二次元立体发束全部走 Blender 原生 `Curve` 中心线 + 截面 profile（`twist_mode='MINIMUM'`，未 Apply）；6 件资产 `closed_manifold` 且自交 0，GN 与原生 Bevel 体积差 1.4×10⁻⁵ %，统一 JK 上 Rest + Walk 10 帧根外交集 0。报告：[CURVE-KNOWLEDGE.md](CURVE-KNOWLEDGE.md)。

### 5.12 三个独立可编辑角色（R9，2026-12-23）

- **独立资产**：`face-characters` 交付物保存前会 `set_key_values(face, {})` 清零，本质是「支持三套预设的母版」。R9 改为 `bake_delta_into_basis`：身份位移同时加到 Basis 与所有其它键（局部坐标），相对 delta 不变 → 删掉 13 个中间键，每角色 **57 键（含 Basis）**；rest 误差 **0.000179 mm**，Joy 0.000221 / Surprised 0.000226 / Blink 0.000179 mm。GLB 0.43–0.67 s、VRM 10.6–11.5 s 回读均 57 键、表情键齐全、`rest_bbox_delta_mm = 0`。
- **发型**：`Hair001` 10028 v / 264 岛，按岛分组后重组成 bob（删尾部、前侧发 0.72×，6762 v / 214 岛）、long（尾部 1.55×、收窄 0.50×、后推 0.075 m，10028 v）、side（尾部 1.45×、删 −X 侧、Bezier 曲线呆毛 `bevel 0.012` 收尖后 join 并绑 `J_Bip_C_Head`，8679 v / 245 岛）。发梢最低点 1362.6 / 1123.2 / 1152.1 mm。
- **配色踩坑与修正**：第一版取材质第一个 `TEX_IMAGE`（实际是 spe/rim 图）且只改 Base Color → 发色几乎不变；MToon 的 `Shade Color Texture` 在本资产近全黑，是压制色相的主因。改为「亮度重建贴图（`floor 0.62`、`γ 0.5`）+ 断开 Shade Color Texture + 设 Shade Color 因子 0.55×target + Shading Shift −0.05 / Toony 0.85」后，粉 / 藏青 / 暖栗与紫 / 灰蓝 / 翠绿虹膜成立；代价是头发光照层次变平。
- **轮廓**：去色灰模 alpha IoU SweetOval vs CoolSharp 0.9239/0.9301、vs GenkiRound 0.9549/0.9710、CoolSharp vs GenkiRound 0.9495/0.9471 → 躯干完全共用，差异集中在发区，身材/服装/站姿贡献 0，是下一轮首选投入点。
- **表演**：24 帧 / 12 fps，转头 15°（f5–f11）→ 眨眼 1.0（f8）→ 微笑 0.7（f15–f19）→ 回正；每角色一段 mp4。无肢体动作：模板与 unified 文件均无可用 Action。
- **成本**：单次全流程 **182.3 s**、0 API、0 人工。限制见报告第 7 节（发型为重组非雕刻、头发变平、表情兼容仅数值验证、未在独立 VRM 运行时验证）。报告：[R9-CHARACTERS.md](R9-CHARACTERS.md)。

### 5.13 一个像样的角色：SweetOval 美术返工（R10，2026-12-23）

- **为什么返工**：R9 的 bob 本质是「把双马尾删短」，轮廓是一个带尖角的罩子；改色又把贴图明暗压到 `floor 0.62 / γ 0.5` 并断开了 MToon 的 Shade Color Texture，两件事叠加让头发变成一片粉。本轮只做 SweetOval。
- **发型重做**：不再是拼接模板发卡，改为**两层连续幕布曲面（各 144×30 环）+ 27 根尖头发束**（13 轮廓 + 8 内层 + 6 刘海），13560 v，发梢 1326.5 mm。发际线按方位角变化（额 60°、耳侧 80°、后颈 100°）、下垂长度同样随方位（前 22 mm、后 112 mm，带 5–9 mm 正弦起伏），径向中段外扩 2.2%、末段内收 7.5%，最后 `SOLIDIFY 6 mm`（未应用）。
- **层次来源**：内层壳 `f=1.008`、下垂只到外层 72%、发际线下移 6°，配 `Lit 0.74,0.62,0.66 / Shade 0.26,0.07,0.13 / Shift −0.10` 的暗材质；8 根内层发束比外层短 8–12 mm。发梢厚度也按 `(1-s)^0.8` 收尖（原版只收宽度，末梢是圆头船桨）。另加唯一新增非头发几何：左太阳穴一枚珍珠发夹（两块 3.2 cm 薄板，位置烘进顶点 + 头骨顶点组）。
- **发色重做**：新画 256×512 albedo——发根暗部 + 边界起伏的天使环高光（中心 0.46，σ 0.045）+ 三频发丝条纹（46/103/211π），配 MToon `Lit Color (1.0,.95,.97)` / `Shade Color (.48,.16,.26)` / `Toony 0.65`，头发断开 Shade Color Texture、衣服**保留**（衣服断开会丢褶皱明暗，这是 R9 做对一半的地方）。
- **虹膜/服装/姿态**：虹膜改 `floor 0.30 / γ 1.0` 保住瞳孔暗环高光（R9 的 0.62 会一起抬亮）；服装只改 MToon 因子与亮度重建（衬衫背心 200,124,144 / floor 0.18、裙 118,96,130 / 0.20、领结 214,96,128 / 0.25；`floor≥0.45` 会把深色制服糊成灰）；姿态从 T-Pose 改自然站姿（上臂 62°、肘 8°、头偏 4°/转 −3°）。
- **动作**：2 秒待机（转头 7°、侧倾 1°、上臂摆动 1.4°），12 fps / 13 帧 / mp4，关键帧只打在头骨与上臂；Blender 5 的 action 无 `.fcurves`，需走 `layers→strips→channelbags`。动画未导出进 VRM，也未在独立运行时验证。
- **资产**：57 键不变（R9 身份烘焙保留）、`.blend 20.6 MB / .glb 11.2 MB / .vrm 19.4 MB`、VRM 导出成功；4 全身 + 4 头部 + 特写 + 2 张发层细节，5 张对照图 + 1 段 mp4。单次 **156.8 s**、0 API。
- **附带**：`courses/hair-bob` 用现有命令写的 4 章 16 步头发教程（立方体→薄板定尺寸→端面收尖→BEND 弧度→ARRAY RADIAL 8×45° 成圈），`studio.py check` 与 `preview`（geometry OK + 18 帧）双通过，无新命令。
- **仍未解决**：发束是卡片级（无真实发丝/分叉）、布料无褶皱几何（只改色，模板贴图深浅不均会在背心留淡紫斑块）、皮肤无红晕高光、只有待机动作、未在独立 VRM 运行时验证。报告：[R10-SWEETOVAL.md](R10-SWEETOVAL.md)。

### 5.14 生成器复用：CoolSharp 长直发（R11，2026-12-23）

- **问题**：R10 到底是一次性资产还是生成器？做法是把几何/材质/渲染抽成 `workbench/r-experiments/character_hair.py`，R10 改为导入它（重构后 13560 v、发梢 1326.5 mm、VRM ok **数值不变**），再用同一库写 R11。
- **只换三样东西**：`hairline_fn`（56°→102° 中分）、`drop_fn`（28 mm 刘海 → 150 mm 脸侧 → 405 mm 后背）、锁表与配色；`shell_mesh`/`strand_mesh` 新增 `hairline_fn`/`drop_fn` 参数，默认值仍是 bob，R10 调用零改动。
- **结果**：两层壳 + 18 根锁（4 脸侧 + 9 后长发 + 5 齐刘海 + 2 碎发 + 6 内层），**13380 v、发梢 1031.0 mm**；藏青 albedo `(0.11,0.14,0.27)` + `Toony 0.55`、`Shift −0.02`；钢蓝虹膜 `(86,122,172)/floor 0.30`；深炭灰背心 + 近黑裙 + 保留红领结；57 键、VRM ok；**113.2 s**（含 13 帧待机 mp4）。
- **新坑**：脸侧锁放在 `a=±22°`、宽 62 mm 会把脸完全遮住（方位角 a=0 是正面，同一类错误第二次）；模板布料的 Base Color 不来自 `base_colour_image()` 找到的贴图，`luma_tint` 换图无效——颜色实际由 MToon `Lit Color` 决定，所以 R10 的"奶油衬衫"本质是 `lit=(200,124,144)` 在起作用；刘海锁末梢高度不一致会出锯齿，需对齐 + 加宽 + 只收最后 20%。
- **限制**：长发无肩部碰撞（后领会与背心相交）、锁仍卡片级、刘海两端方头、裙摆有模板贴图亮边、只有待机、长度写死。报告：[R11-COOLSHARP.md](R11-COOLSHARP.md)。

### 5.15 第三个角色：GenkiRound 短发 + 侧马尾（R12，2026-12-23）

- **库必须扩展**：前三个发型都从椭球头皮长出来，侧马尾不服从 `drop_fn(a)`。新增 `catmull()` + `tube_mesh()`（透镜截面沿任意三维中心线扫掠），马尾/发圈/呆毛都变成点列表，截面与 `strand_mesh` 同族。
- **做法**：短发底 = 同一套幕布壳换 `drop_fn`（18→70 mm）+ 15 根锁 + 4 根内层；侧马尾 = 5 根样条发束（宽 115→72 mm）从 `a=86°, φ=104°` 聚拢点垂到 z 1169 mm，另加 torus 发圈（轴向对齐马尾）与一根呆毛。**13336 v、发梢 1169.0 mm**；栗棕 albedo + 暖绿虹膜 `(86,168,118)/0.30`；奶油衬衫 + 橄榄背心 + 酒红裙 + 亮黄发圈；57 键、VRM ok、**127.6 s**（含 13 帧待机）。
- **三个人一眼可分**：lineup 图（`docs/media/evidence/r12-genkiround/r12-lineup.png`）里粉 bob / 藏青长直发 / 栗棕侧马尾 + 呆毛轮廓差异明确，且三份 probe 只写自己的轮廓、锁表与配色。
- **新坑**：发圈用短粗管做出来是一块贴纸，必须用真 torus；`luma_tint` 内部按 `^2.2` 转线性，所以"奶油白"目标要接近纯白（214,186,146 会变土黄）；`image=None` 会继承模板贴图，亮黄被 Tops 的橄榄绿乘成橄榄黄；`a=±96°` 的细侧鬓读成颧骨乱线，合并到 ±124/±152 才干净。
- **限制**：马尾刚性绑头（不甩）、5 根管边界可见、短发底是"帽"不是"剪"、与背心后领轻微相交、只有待机、无 VRM 运行时验证、服装仍无剪裁。报告：[R12-GENKIROUND.md](R12-GENKIROUND.md)。

## 6. 实验报告结构（e）

以后每跑一条 R 路线（或 R 的下一阶段），报告一律按下面 8 节写，文件名 `docs/R-<路线>-<主题>.md` 并登记 `docs/index.d/evidence.md`：

1. **结论先行**：是否满足统一任务定义；技术验收/创作验收分别通过/部分/失败；相对 R0、R2a、R4 的差异。
2. **环境与版本**：OS、Blender、Python、Node、GPU、扩展版本与 sha256、仓库 commit、许可证原文位置。
3. **复现命令**：从干净机器到产出 JSON 的最短命令序列（含离线安装步骤与坑）。
4. **技术验收表**：`r-acceptance/v1` 各字段实测值 + 与 R0/R4 对照列；缺项写 `null` 并说明原因。
5. **创作验收记录**：固定参考图说明、多视角渲染清单、人工逐项打分与一句理由。
6. **人工干预与成本台账**：每一步需要人做什么、耗时、API 费用。
7. **失败与限制**：未测项、已知穿模/自交/权重问题、与目标角色的差距。
8. **下一步与停止判断**：对照第 8 节，说明继续/暂停/淘汰。

## 7. 停止条件（f）

### 7.1 当前 Linux CPU 实验环境的筛选条件（只用于当前环境排序，不等于淘汰）

下面几条**只描述本轮这台 Linux CPU 云主机**能按什么顺序先做什么，不是项目级判决；换到有 GPU、Windows/macOS 桌面或付费预算的环境时可以重新排。

1. **离线可安装**：需要联网账号、闭源桌面客户端或 EULA 才能拿到核心数据的，排在后面（R1 待确认、R2b 换机器）。
2. **无头可自动化**：当前环境没有 GPU（`nvidia-smi` 不存在）、只有 Linux；依赖 GUI 或 Apple Silicon/NVIDIA 生成的排在后面（R2b 的生成步骤）。
3. **单次最小步骤 ≤ 60 s**：本机快测口径，用于快速筛选，不是永久性能红线（R2a 导入 36 s、R4 5 s 达标）。
4. **人工干预 ≤ 3 次/次生成**：同上，只用于当前环境排序。

### 7.2 项目级永久决策（按完整任务总成本评估）

任一路线触发以下情况才进入项目级停做/淘汰，并记录结论：

1. **许可证不可接受**：代码无许可证，或资产/导出物要求 EULA/账号且用户明确不接受（R3 无 LICENSE → 淘汰；R1 卡在 Epic EULA，等用户确认）。
2. **无法产出可交付物**：跑不出可编辑网格/可打开 `.blend`/可导出格式，或产出无法重开。
3. **已实现能力重复**：外部路线只是重造本仓库保留自研的课程重放/穿模探针，且不提供新信息量。
4. **完整任务总成本持续不划算**：按「耗时 + 人工干预 + 产物成熟度（离可交付还差多少）」合计评估——不是单看速度，也不是单看单次成本；外部路线若总成本明显高于自研且成熟度无优势，则停做。
5. **连续两轮核心任务做不了**：第 3.2 节核心验收任务里超过一半连续两轮无法完成，且没有可行改进路径。
6. **环境不满足不等于淘汰**：本机没有 GPU / 不是 Windows 只是「当前环境做不了」，改记为 deferred_env，等有对应环境再评估（R2b 即此例）。

**本轮判断**：R2a 成为角色创作主线（第三轮已收口统一角色 + 成熟动画 + VRM 往返）；R2b 记 deferred_env（等 Windows/macOS）；R3 永久淘汰（许可证）；R1 待用户确认 EULA；E 系列退为按需调用的几何研究线（E6 仅作袜方案对照基线）；R5 参数化 bow 已验证，boot-sole 课程靴迁移负结果待后续。

## 8. 治理上限

- **不新增 R 系列治理框架**：沿用现有 `screening.json` + `acceptance_template.json` + `tools/r_screen.py` + 本路线图 + `docs/index.d/evidence.md` 登记，不新建流程/看板/评分系统。
- **不扩验收 schema**（`r-acceptance/v1` 顶层字段不变），除非真实资产暴露必要缺口并在此记录；R2a/R5 的多网格与附件数据放在嵌套 `per_mesh` / 伴随 JSON，没有改顶层 schema。
- **不以测试数当进展指标**：测试只守门禁；进展看第 3.2 节核心验收任务完成数、可交付物（`.blend`/`.vrm`/`.glb`）、多视角渲染与实测数字。
- **优先交付可打开的真实产物**：`.blend` / `.vrm` / 多视角渲染 / 动画，优先于再写文档。

## 9. 未决问题（需人决定）

- **R1**：是否接受 Epic Unreal Engine EULA 并允许下载 ~83 MB 角色数据；是否愿意为浏览器+MCP 配一次桌面 Chrome 自动化。
- **R2b**：是否有 Windows/macOS 桌面可用；是否要把 R2b 排到那台机器上跑 VRoid 原生制作 + lochara。降级子路线（只跑 lochara build/check/export + VRM 编辑）已由上游实跑，见 [R2-VROID-CC0-EDITABILITY.md](R2-VROID-CC0-EDITABILITY.md)。
- **R4a**：MPFB 社区 asset pack 的清单/许可/体积待核，是否值得投入。
- **R2a 缺口（第三轮+R6 后）**：已完成材质槽拆分、V02 短靴并入、成熟走路重定向与 VRM 往返、R6 观感润色（黑发多束、分层短靴、干净袜材质、地面网格行走视频）；仍缺 (a) 独立袜网格（当前为纹理重绘过膝袜）；(b) `boot-sole` 课程靴壳 0 穿模适配（仅 `Boot_Buckle` 扣件几何被 §21 并行分支复用，靴壳仍用 V02）；(c) 面部/手指/裙发物理动画层与脚底 IK；(d) V02/R6 靴与 trim 无 UV、R6 VRM 往返未测；(e) M2M 34 帧步态逐帧自动穿模统计、R6 trim 穿模量化、§21 饰带/扣件并入统一文件。

## 10. 复现方式

```bash
# 1) 校验筛选与验收 JSON（纯标准库，不依赖 Blender）
python3 tools/r_screen.py \
  --acceptance workbench/r-experiments/acceptance_template.json \
  --acceptance build/round4/r2a-cc0-jk-girl.json --check-local
python3 -m unittest tests.test_r_screen

# 2) 离线安装 VRM add-on（一次性；zip 见 screening.json R2a 的 sha256）
/home/user/bin/blender --command extension install-file -r user_default -e \
  /home/user/sockboots-data/r-screen/dl/vrm-4.10.7.zip

# 3) 重跑 R2a：合成 CC0 JK 少女 + 体检 + 多视角渲染
/home/user/bin/blender -b -P workbench/r-experiments/run_r2a_vrm.py -- \
  --bf-vrm /home/user/sockboots-data/r-screen/vrm/base_female/Base_Female.vrm \
  --hf-vrm /home/user/sockboots-data/r-screen/vrm/hairsample_female/HairSample_Female.vrm \
  --out build/round4/r2a-cc0-jk-girl.json --workdir build/round4

# 4) R5：构建 bow 课程产物并替换 VRM 蝴蝶结
python3 studio.py preview bow
/home/user/bin/blender -b -P workbench/r-experiments/run_r5_bow_transfer.py -- \
  --base build/round4/jk-girl-cc0.blend \
  --bow build/bow/preview/output/bow/model.blend \
  --blend-out build/round4/r5-jk-girl-ms-bow.blend \
  --json-out build/round4/r5-bow-transfer.json \
  --render-dir build/round4/renders

# 4b) R5b：参数化不对称蝴蝶结（bow_asym 变体原生重放 → 替换）
cp courses/bow/variants/bow_asym.json build/bow-asym.json
python3 engine/native_replay.py build/bow-asym.json --out build/bow-asym-replay.py
/home/user/bin/blender -b --factory-startup --python-exit-code 1 -P build/bow-asym-replay.py -- --output build/bow-asym-native
/home/user/bin/blender -b -P workbench/r-experiments/run_r5_bow_transfer.py -- \
  --base build/round4/jk-girl-cc0.blend --bow build/bow-asym-native/model.blend \
  --blend-out build/round4/r5b-jk-girl-bow-asym.blend --json-out build/round4/r5b-bow-asym-transfer.json \
  --render-dir build/round4/renders/r5b-asym \
  --bow-label "courses/bow/variants/bow_asym.json" --bow-artifact-label "build/bow-asym-native/model.blend (native_replay)"

# 4c) MToon + EEVEE 5 视角（宿主侧对图做 3x3 中值滤波去软件 GL 亚像素采样斑点）
/home/user/bin/blender -b build/round4/jk-girl-cc0.blend -P workbench/r-experiments/render_r2a_mtoon.py -- \
  --out-dir build/round4/renders/mtoon_raw --json build/round4/r2a-mtoon-render.json

# 4d) Body 原生按材质槽拆分 + 校验 + 2 张渲染
/home/user/bin/blender -b build/round4/jk-girl-cc0.blend -P workbench/r-experiments/partition_r2a_parts.py -- \
  --blend-out build/round4/jk-girl-parts.blend --json build/round4/r2a-partition.json --render-dir build/round4/renders/partition

# 4e) 创作任务：刘海 -15% / 裙 +5 cm / 不对称蝴蝶结 / 12 帧行走 + 逐帧精确穿模
/home/user/bin/blender -b -P workbench/r-experiments/r2a_creative_edits.py -- \
  --base build/round4/jk-girl-parts.blend --bow-blend build/round4/r5b-jk-girl-bow-asym.blend \
  --blend-out build/round4/jk-girl-edited.blend --json build/round4/r2a-creative.json \
  --render-dir build/round4/renders/creative

# 4f) 修改后角色的 MToon + EEVEE（正面/脸/4 行走帧；同样 3x3 中值滤波）
/home/user/bin/blender -b build/round4/jk-girl-edited.blend -P workbench/r-experiments/render_r2a_edited_mtoon.py -- \
  --out-dir build/round4/renders/creative/mtoon_raw --json build/round4/r2a-creative-mtoon.json

# 5) 重算 R0 / 重跑 R4（round3）
python3 workbench/r-experiments/build_r0_baseline.py --round2 build/round2 --probe build/probe --out build/round3/r0-baseline.json
/home/user/bin/blender -b -P workbench/r-experiments/run_mpfb_mvp.py -- --out build/round3/r4-mpfb-mvp.json --workdir build/round3/r4-mpfb

# 5b) 上游 R2 降级子路线（lochara + CC0 VRoid 样本；已实跑，见 R2-VROID-CC0-EDITABILITY.md）
python3 workbench/r-experiments/run_vroid_cc0_probe.py \
  --lochara-repo /home/user/sockboots-data/r-screen/repos/lochara \
  --vrm /home/user/sockboots-data/r-screen/repos/lochara/vendor/vroid/avatarsample_e/AvatarSample_E.vrm \
  --workdir build/round3/r2-vroid-cc0 --out build/round3/r2-vroid-cc0/r2-vroid-cc0.json \
  --evidence-dir docs/media/evidence/r2-vroid

# 5c) 第三轮：统一角色（需先有 V01/V02 原生 .blend；V02 复现见 R2A-VRM-IMPORT.md §11）
/home/user/bin/blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_reversible_outfit.py -- \
  --source /home/user/sockboots-data/r-screen/vrm/base_female/Base_Female.vrm \
  --blend build/Character-V01.blend --report build/v01-report.json --preview-dir build/v01-preview
/home/user/bin/blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_short_boots.py -- \
  --source build/Character-V01.blend --out build/Character-V02.blend \
  --report build/v02-report.json --preview-dir build/v02-preview
/home/user/bin/blender -b --factory-startup --python-exit-code 1 -P workbench/r-experiments/merge_r2a_unified.py -- \
  --base build/round4/jk-girl-edited.blend --boots build/Character-V02.blend \
  --out build/round5/jk-girl-unified.blend --report build/round5/r2a-unified.json
/home/user/bin/blender -b build/round5/jk-girl-unified.blend --python-exit-code 1 -P workbench/r-experiments/r2a_r3_edits.py -- \
  --out build/round5/jk-girl-unified.blend --report build/round5/r2a-r3-edits.json
# CC0 Mesh2Motion walk（CC0-1.0；见 R2A-VRM-IMPORT.md §19）
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/Mesh2Motion/mesh2motion-assets.git build/round5/assets/m2m-assets
cd build/round5/assets/m2m-assets && git checkout HEAD -- rigs/human/locomotion/animation-human-walk-female.blend && cd -
/home/user/bin/blender -b build/round5/jk-girl-unified.blend --python-exit-code 1 \
  -P workbench/r-experiments/retarget_m2m_walk.py -- \
  --source build/round5/assets/m2m-assets/rigs/human/locomotion/animation-human-walk-female.blend \
  --out build/round5/jk-girl-unified.blend --report build/round5/r2a-walk-retarget.json
/home/user/bin/blender -b build/round5/jk-girl-unified.blend --python-exit-code 1 \
  -P workbench/r-experiments/vrm_roundtrip_r2a.py -- \
  --out-vrm build/round5/jk-girl-unified.vrm --report build/round5/r2a-vrm-roundtrip.json
/home/user/bin/blender -b build/round5/jk-girl-unified.blend \
  -P workbench/r-experiments/render_r2a_unified.py -- \
  --out-dir build/round5/renders/final_raw --json build/round5/r2a-final-render.json
# 宿主 3x3 中值滤波（PIL）→ build/round5/renders/final/

# 5d) R6：观感润色 + 前后对照渲染 + 地面网格行走视频（详见 R2A-VRM-IMPORT.md §21）
/home/user/bin/blender -b build/round5/jk-girl-unified.blend --python-exit-code 1 \
  -P workbench/r-experiments/polish_r3_character.py -- \
  --out build/round6/jk-girl-polished.blend --report build/round6/r2a-polish.json
/home/user/bin/blender -b build/round6/jk-girl-polished.blend -P workbench/r-experiments/render_r6_polish.py -- \
  --out-dir build/round6/renders/static_raw --json build/round6/r2a-polish-render.json --samples 12
/home/user/bin/blender -b build/round5/jk-girl-unified.blend -P workbench/r-experiments/render_r6_polish.py -- \
  --out-dir build/round6/renders/before_raw --json build/round6/r2a-polish-render-before.json --samples 12
python3 build/walk_analysis.py && python3 build/plan_walk.py
for V in side oblique; do /home/user/bin/blender -b build/round6/jk-girl-polished.blend \
  -P workbench/r-experiments/render_walk_r6.py -- --view $V \
  --out-dir build/round6/renders/walk_frames_$V --samples 4; done
ffmpeg -y -framerate 24 -start_number 1 -i build/round6/renders/walk_frames_side/f%02d.png \
  -c:v libx264 -pix_fmt yuv420p -crf 18 build/round6/renders/walk_side.mp4
# 宿主 PIL 3x3 中值滤波与 before/after 拼图见 build/round6/renders/compare/

# 6) 回归门禁
python3 scripts/doc_contract.py --check
python3 -m unittest tests.test_r_screen tests.test_docs
python3 run_tests.py --fast
```