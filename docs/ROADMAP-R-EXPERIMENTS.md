# R 系列：方向性收敛与外部能力替代实验路线图

> 状态：实验记录（2026-12-23）。本文是 R 系列（外部角色生成能力替代实验）的路线图、筛选结论与统一验收口径，不含 engine/ 业务改动。
>
> 证据：`workbench/r-experiments/screening.json`（源码/许可证筛选）、`workbench/r-experiments/acceptance_template.json`（统一验收 JSON 模板）、`tools/r_screen.py`（纯标准库校验器）。实跑产物在 ignored 的 `build/round3/`（`r0-baseline.json`、`r4-mpfb-mvp.json`、`r4-mpfb/`）。

## 0. 一页结论

- **R1–R4 的筛选是真做了的**：4 个候选仓库全部 `git clone --depth 1` 到 `/home/user/sockboots-data/r-screen/repos/` 并逐项核对 `LICENSE`/`README`/commit；本机（Linux 云主机，无 GPU，Blender 5.2.5 LTS，Node 22.24，Python 3.12.11）能装能跑的当场跑。
- **只有 R4（MPFB 2.0.18 + Blender 5.2.5 原生）同时满足「离线安装 + 无头自动化 + 许可证清晰 + 本机跑出结果」**，进入实际运行：0 人工干预、0 API 成本，默认人体 0.78 s 生成+绑定、整脚本 5.35 s，得到 19,158 v / 18,486 全四边面 + 137 骨绑定 + GLB/OBJ。
- **R1 留待人工确认**（代码 MIT 且 Linux 能跑 334/334 公开测试，但角色数据需接受 Epic Unreal Engine EULA，自动化靠浏览器+MCP）；**R2 只保留降级子路线**（VRoid Studio 无 Linux 版且需 GUI；lochara 可在本机跑 build/check/export，但生成步骤需 Apple Silicon/NVIDIA）；**R3 直接淘汰**（无 LICENSE，且是依赖付费 Tripo 云 API + Houdini 的 agent 流程，不是软件）。
- **R4 离 R 系列目标角色仍有明确缺口**：默认体是写实成人而非二次元 JK 少女，无头发/五官/上衣/百褶裙/袜/靴资产，因此 R4 当前只证明「生成 + 绑定 + 导出 + 体检」管线可行，不能宣布任务完成。
- **R2 降级子路线已按用户 B 优先授权实跑**（2026-12-23，详见 `docs/R2-VROID-CC0-EDITABILITY.md`）：CC0 VRoid `AvatarSample_E.vrm` → lochara 0.1 build/check → Blender 5.2.5 + VRM Add-on 4.10.5；0 GPU / 0 API / 0 人工，`new+build+Cycles 四视图` 23.1 s，GLB 0.56 MB / 18,271 v / 26,007 tris / 156 骨 / 16 材质；源 VRM 41 形态键 + 31 spring / 76 joint / 28 collider，5/5 局部编辑（发色、服色、删眉、表情、腿姿）导出回读持久。缺口：无 VRoid Studio GUI 设计步骤、非定制 JK、GLB 纯三角面（quad_ratio 0）、45,506 求值自交、UV 图集复用、无 12 帧行走/三层穿模。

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

| 能力 | 复用（直接拿来） | 竞争性实验（外部路线 vs 自研，用同一 JSON 打分） | 保留自研（不外移） |
| --- | --- | --- | --- |
| 人体基座 | — | R4 MPFB / R1 Humanoit / R2 VRoid 底座 | Anny 仅作参考数据（不入库） |
| 头发/五官/上衣/百褶裙 | — | R1–R4 各自的资产或参数化能力 | 课程式部件建模（仅袜/靴已有） |
| 骨骼与行走 | Blender 原生 armature + 现有行走帧表 | R4 standard rig vs R0 自研 104 骨 | 课程步进重放引擎、D 路行走角表 |
| 拓扑/UV/权重/姿态体检 | C 路探针口径（`workbench/r-experiments/acceptance_probes.py` 与 round2 探针口径对齐） | 各路线用同一 `r-acceptance/v1` 打分 | 探针本身、精确穿模谓词、负控 |
| 三层动态穿模（人体–袜 / 袜–靴 / 靴自交） | C 路/D 路 worst-table 口径 | 外部路线的动态穿模（若其产出有服饰） | 三角级精确相交与最坏帧统计 |
| 许可证与来源登记 | `LICENSE-SCOPE.md` 风格 | 每条路线逐项登记（代码/资产/导出物） | 本仓库的来源与授权登记义务 |
| 外部调用封装 | — | — | 只允许 `workbench/r-experiments/` 下的脚本，不进 engine/ |

边界三条硬线：**不进 engine/**；**不新增服饰 DSL 或角色编辑器**；**不碰 `/home/user/motion-studio` 他人工作树**。

## 3. R 系列统一任务定义（c）

**同一个任务，所有路线跑同一份**：生成一个**可编辑的二次元 JK 少女角色**——含头发、五官、上衣、百褶裙、长袜、短靴六类部件，并带一套**骨骼行走**动作（至少 12 帧、含髋/膝/踝屈伸）。

| 编号 | 路线 | 形态 |
| --- | --- | --- |
| **R0** | Motion Studio 自研基线 | 现有课程产物（袜 59 步 + 靴 117 步 + 裙 85 步）+ Anny 真实人体 + E5-D 袜/靴筒 + D 路套装行走 |
| **R1** | Humanoit | MIT 开源桌面编辑器（浏览器）+ MCP，本地角色数据需 Epic EULA |
| **R2** | VRoid Studio + lochara | VRoid Studio 闭源 GUI 导出 VRM/GLB → lochara CLI build/check/export |
| **R3** | CXP Character Forge | Claude Code/Codex 的 agent skill 流程（Tripo 云 API + Houdini + Blender/VRM） |
| **R4** | MPFB + Blender 原生 | Blender 扩展 2.0.18，无头 `bpy.ops.mpfb.*` 生成人体/绑定，原生脚本导出 |

统一评分只看第 4 节的 JSON，不看截图好不好看、不看代码行数、不看步数。

## 4. 统一验收 JSON 模板字段（d）

模板文件：`workbench/r-experiments/acceptance_template.json`（`schema: r-acceptance/v1`），校验器 `tools/r_screen.py`。

| 顶层字段 | 含义 |
| --- | --- |
| `schema` / `route` / `route_name` / `generated_at_utc` | 版本、路线编号、工具与版本、生成时间 |
| `tool` | 工具、是否离线、`api_cost_usd`（美元）、`man_interventions`（人工干预次数） |
| `character` | 原型、与目标匹配度（`target_match`）、形态键等角色属性 |
| `outputs` | `editable_mesh`（是否可编辑网格）、产物文件与字节数、GLB 回读结果 |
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

度量口径（与 C 路/D 路探针一致，不重新发明）：四边占比 = quads / faces（基础网格）；自交 = 修改器求值后三角面 BVH overlap 对数；UV 探针用 512 光栅估重叠、2048 目标分辨率估密度；姿态测试绕骨点头部世界轴旋转并只统计可见组（MPFB 的 `body` 组，隐藏 MASK 辅助点）；穿模最坏帧取逐帧精确三角谓词的最大值。

## 5. 源码与许可证筛选结果（真做，不纸面）

完整字段与证据见 `workbench/r-experiments/screening.json`。摘要：

| 路线 | 仓库/来源（commit） | 许可证 | 本机可获取性 | 本机实跑 | 决议 |
| --- | --- | --- | --- | --- | --- |
| **R1** Humanoit | `github.com/azakhary/humanoit` @ `ab8ca9cf` | MIT（代码/文档/Companion/3 张 Soft Porcelain 贴图）；models/artwork 排除 | Node ≥ 22.12 + 桌面 Chrome/Edge + Companion；`setup:local` 需联网 ~83 MB 并**接受 Epic Unreal Engine EULA**（未代签） | `npm ci` 成功；`npm run test:public` 334 pass / 0 fail / 9 skipped / 34.7 s | `defer_manual_confirm` |
| **R2** VRoid Studio + lochara | VRoid 官网 v2.18.0；`github.com/ANonABento/lochara` @ `c0e1dd6d` | VRoid 闭源专有（可商用导出，禁止再分发软件/做生成器产品）；lochara MIT；CC0 样本 VRM 额外登记内嵌 `Other/Everyone/Allow` | VRoid 仅 Windows/macOS/iPadOS（无 Linux、需 GUI）；lochara CLI 可跑，生成依赖 Apple Silicon 或 NVIDIA；**降级子路线已用 CC0 样本在 Linux 无 GPU 跑通** | `lochara doctor`：Blender ok、npx ok；mflux 缺、AssetFurnace 未装、VRoid Studio 缺；降级实跑 0.954+13.896+8.268 s，5/5 编辑回读 | `defer_partial_subroute`（子路线实跑，见 R2 报告） |
| **R3** CXP Character Forge | `github.com/CXP-2024/cxp-character-forge` @ `db9f7a23` | **无 LICENSE 文件**；THIRD_PARTY_NOTICES 写明上游 tripo.py 未声明许可 | Claude Code/Codex 的 agent skill 流程；需 Tripo 兼容代理+自有密钥（付费云 API）、Houdini Indie、Blender 5.2+mmd_tools、Node 22+VRM Add-on+Charakuru | 仅克隆（1.5 MB）；无离线可跑步骤，未消费 API 额度 | `reject` |
| **R4** MPFB + Blender 原生 | `github.com/makehumancommunity/mpfb2` @ `30c159e4`；extensions.blender.org v2.0.18（zip 45,956,992 B，sha256 `c075b3e9…` 已核） | 代码 GPL-3.0-or-later；资产 CC0-1.0（导出物 CC0；第三方 pack 另计） | 离线 zip 安装到 Blender 用户扩展；`blender_version_min 4.2.0`，实测 5.2.5 可用；无 GUI/账号/GPU | 安装成功；`create_human` 0.498 s → 19,158 v / 18,486 四边面；`add_standard_rig` 0.281 s → 137 骨；GLB 1.059 s / 4.85 MB；探针总计 5.35 s | `enter_actual_run` |

关键坑（复现时最容易踩）：`blender --command extension install-file -r user_default -e <zip>` 之后**不要**用 `--factory-startup` 跑脚本，否则用户级扩展不加载；MPFB 的头部选择组（`body` 等 265 个顶点组里仅 113 个与骨骼同名）会污染权重统计，权重指标必须只数骨名组；MASK 修饰器把 19,158 顶点中的 5,778 个辅助点隐藏，可见为 13,380。

### 5.1 R4 最小生成实跑结果（`build/round3/r4-mpfb-mvp.json`）

| 指标 | 数值 |
| --- | --- |
| 产出 | 可编辑 `.blend`（2,137,786 B）+ `.glb`（4,845,552 B）+ `.obj`（1,900,885 B）；GLB 回读 1 mesh + 137 骨 skin |
| 拓扑 | 19,158 v / 18,486 f，**quad_ratio = 1.0**，非流形 0、退化 0、边界 784；求值后 26,756 tris |
| 自交 | **32 对**（rest 即存在，位于眼球/睫毛区；四个姿态恒定 32） |
| UV | `UVMap`，444 岛，重叠 0、翻面 0、stretch_p5/p50/p95 = 1.05 / 1.42 / 11.99；2K 密度中位 1062.7 px/m（p5 88.7 / p95 2492.4） |
| 权重 | 137 骨、未加权 0、平均 2.898 影响、最大 8、**>4 影响占 20.54%（3935/19158）**、权重和 0.9998–1.0 |
| 姿态测试（`body` 组 13,380 顶点） | 髋 25°：max 1.754 / p99 1.0066；膝 −45°：1.505 / 1.0；踝 15°：1.224 / 1.0005；组合：1.754 / 1.0465；自交恒 32 |
| 三层穿模 | 未测（默认体无服饰，`human_sock/sock_boot/boot_self_intersection` 均为 `null`） |
| 耗时 | 脚本总计 5.351 s（其中探针 2.885 s，UV 探针 2.331 s）；Blender 进程墙钟约 15 s |
| 成本/干预 | API 0.0 USD；人工干预 0 次 |
| 可修改性 | 11 个形态键、137 骨、`UVMap`；可改网格/骨/形态键，但无「重新生成某一部位」的参数化 UI 流程 |
| 许可证 | 代码 GPL-3.0-or-later；核心资产/导出物 CC0 |

### 5.2 R0 自研基线（`build/round3/r0-baseline.json`，复用 round2 数据）

| 指标 | 数值 |
| --- | --- |
| 拓扑 | sock-loop + boot-sole 合计 648 v / 603 f（592 quad、8 tri、3 ngon），quad_ratio 0.9818，非流形 0、退化 0、边界 48；求值后 13,068 tris，自交 0 |
| UV | 课程产物本身**无 UV 层**；C 路 smart-project 2K 对照：袜 3456 岛 / 重叠 6.3e-5 / 翻面 0 / stretch_p95 1.40；靴 4 件 stretch_p95 1.19–1.53 |
| 权重/姿态 | 104 骨（Anny）；E5-D DQS + 局部平滑 k=4，逐姿态数字以 C 路报告为准（本轮未按 R4 口径重算） |
| 三层穿模（D 路 worst_table） | 人体–袜 0 对 / 0 mm（rest）；袜–靴 walk_02 **523 对 / 48.45 mm**；靴自交 0（rest）；人体–裙 walk_08 13 对 / 0.285 mm；人体–B 鞋面 walk_08 147 对 / 14.358 mm；靴筒–B 鞋面 ankle 接口 1171 对 / 29.962 mm |
| 耗时 | B 路脚→袜→鞋楦→短靴 130.76 s；D 路套装行走 111.5 s；教学步数 59/117/85（非自动生成耗时） |
| 成本/干预 | API 0.0 USD；人工干预 0 次（自动化重放） |
| 缺口 | 没有单一可编辑二次元 JK 少女角色：缺头发、五官、上衣与统一绑定；课程产物无 UV |

**R4 vs R0 一句话对照**：R4 赢在「单角色可编辑 + 四边拓扑 + 自带 UV + 绑定快」；R0 赢在「已有袜/靴/裙产物且穿模可精确量化」。两者都还没有目标那个带头发/五官/上衣的二次元 JK 角色。

## 6. 实验报告结构（e）

以后每跑一条 R 路线（或 R4 的下一阶段），报告一律按下面 7 节写，文件名 `docs/R-<路线>-<主题>.md` 并登记 `docs/index.d/evidence.md`：

1. **结论先行**：是否满足统一任务定义；通过/部分/失败；相对 R0 和上一条外部路线的差异。
2. **环境与版本**：OS、Blender、Python、Node、GPU、扩展版本与 sha256、仓库 commit、许可证原文位置。
3. **复现命令**：从干净机器到产出 JSON 的最短命令序列（含离线安装步骤与坑）。
4. **统一验收表**：`r-acceptance/v1` 各字段的实测值 + 与 R0 对照列；缺项写 `null` 并说明原因。
5. **人工干预与成本台账**：每一步需要人做什么（接受 EULA、登录、点按钮）、耗时、API 费用。
6. **失败与限制**：诚实列出未测项、已知穿模/自交/权重问题、与目标角色的差距。
7. **下一步与停止判断**：对照第 7 节停止条件，说明继续/暂停/淘汰。

## 7. 停止条件（f）

任一路线出现以下任一情况即**停止投入**（记录为结论，不再迭代）：

1. **许可证不可接受**：代码无许可证、或资产/导出物要求用户签署本轮无法代签的协议且用户未确认（R1 卡在这一条，R3 卡在无许可证）。
2. **本机不可离线自动化**：安装后仍需 GUI 点击、账号登录或闭源客户端才能出结果（R2 的 VRoid Studio 卡在这一条）。
3. **持续依赖付费云 API 或 GPU**：CPU 离线跑不出最小生成，或单次成本超过预设预算（本轮未设预算上限，默认 0 付费）。
4. **连最小生成都过不了**：`create_human` 级的最小步骤无法在 60 s 内产出可打开的可编辑网格/绑定。
5. **体检连续两轮劣于 R0 且无改进路径**：四边占比、非流形、自交、UV、权重五项中三项以上稳定差于基线，且一轮迭代后没有改善。
6. **人工干预 > 3 次/次生成**：自动化收益被人工操作吃掉。
7. **重复实现等价能力**：外部路线要的正是本仓库保留自研的部分（课程重放/精确穿模探针），且没有新增信息量。

**本轮停止判断**：R3 触发第 1、2、3 条 → 淘汰；R1 触发第 1 条待用户确认 → 暂停；R2 触发第 2、3 条 → 只留降级子路线；R4 未触发任何一条 → 进入下一阶段（补二次元资产与服饰，再跑三层穿模）。

## 8. 未决问题（需人决定）

- **R1**：是否接受 Epic Unreal Engine EULA 并允许下载 ~83 MB 角色数据；是否愿意为浏览器+MCP 配一次桌面 Chrome 自动化。接受才进入实际运行。
- **R2**：✅ 已按用户 B 优先授权单开并实跑降级子实验「外部 CC0 VRM 底座 → lochara build/check/export → VRM 编辑往返」（不含 VRoid 设计步骤与生成步骤）；结果见 `docs/R2-VROID-CC0-EDITABILITY.md`。完整 R2 仍缺 VRoid Studio GUI 设计步骤。
- **R4 下一阶段**：二次元风格化人体与 JK 服饰资产从哪来（MPFB 核心包不含；社区 asset pack 的许可与质量未核）。

## 9. 复现方式

```bash
# 1) 校验筛选与验收 JSON（纯标准库，不依赖 Blender）
python3 tools/r_screen.py \
  --acceptance workbench/r-experiments/acceptance_template.json \
  --acceptance-dir build/round3 --check-local

# 2) 重算 R0 基线（读 build/round2 与 build/probe 的既有证据）
python3 workbench/r-experiments/build_r0_baseline.py \
  --round2 build/round2 --probe build/probe --out build/round3/r0-baseline.json

# 3) 重跑 R4 MPFB 最小生成（需先离线安装 MPFB 2.0.18 到 Blender 用户扩展；不要加 --factory-startup）
/home/user/bin/blender -b -P workbench/r-experiments/run_mpfb_mvp.py -- \
  --out build/round3/r4-mpfb-mvp.json --workdir build/round3/r4-mpfb

# 4) R2 降级子路线（CC0 VRoid 样本 + lochara + VRM Add-on；需本地缓存与扩展）
python3 workbench/r-experiments/run_vroid_cc0_probe.py \
  --lochara-repo /home/user/sockboots-data/r-screen/repos/lochara \
  --vrm /home/user/sockboots-data/r-screen/repos/lochara/vendor/vroid/avatarsample_e/AvatarSample_E.vrm \
  --workdir build/round3/r2-vroid-cc0 --out build/round3/r2-vroid-cc0/r2-vroid-cc0.json \
  --evidence-dir docs/media/evidence/r2-vroid

# 5) 回归门禁
python3 -m unittest tests.test_r2_vroid_cc0 tests.test_r_screen tests.test_docs
python3 scripts/doc_contract.py --check
python3 run_tests.py --fast
```

离线安装 MPFB（一次性，需要 zip 已缓存）：

```bash
/home/user/bin/blender --command extension install-file -r user_default -e \
  /home/user/sockboots-data/r-screen/dl/mpfb-2.0.18.zip
```