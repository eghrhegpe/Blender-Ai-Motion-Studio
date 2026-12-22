# 拓扑原语交接：FILL / DELETE_FACE、cage 分格与验收收口

[项目首页](../README.md) · [架构边界](ARCHITECTURE.md) · [课程节奏](COURSE-PACING.md) · [性能显微镜](PERFORMANCE.md) · [拓扑原语交接](TOPOLOGY_OPS_HANDOFF.md) · [云主机交接](CLOUD_DEV.md) · [素材出处](SOURCES.md) · [课程工作流](../.agents/skills/motion-studio-course/SKILL.md)

> **状态：A/B/C 三路已合入 `master` 并推送到 `origin/master`。** 当前关键提交：A `5f73f4a`（合入 `508daae`）；B `7944345`（合入 `105aa28`，测试路径修正 `3159891`）；C `1b0717f`；此前 `engine-topology-ops` 实验分支 `81b100e` 保留作对照，不删除。
> 交接时的正式课程：`courses/lamp` 为台灯 V3（44 步；现已追加内部支撑，见[装配验收](../courses/lamp/assembly.md)）；`courses/goblet` 为高脚花器 FILL 版（35 步）；`courses/goblet_cavity` 保留 44 步 cavity 基线。V2 闭底灯罩保留为错误结构回归基准。

> **变更交接快照**：记录 FILL / DELETE_FACE、cage 分格与验收收口阶段的状态；当前稳定边界见 [ARCHITECTURE.md](ARCHITECTURE.md)，性能契约见 [PERFORMANCE.md](PERFORMANCE.md)，历史实测见 [PERFORMANCE-LOG.md](PERFORMANCE-LOG.md)。

## 1. 为什么做

高脚花器需要把开放底环封起来，蘑菇台灯需要把灯罩底面打开，两门课卡在同一个根因：引擎能挤出、细分、实体化，却缺少“选边界 → 填面”和“只删面、保留边环”的基础拓扑编辑能力。按维护者裁定，解除“零引擎改动”，只补两个通用原语（`FILL`、`DELETE_FACE`），不新增课程专用命令；`MERGE_CENTER`（P1）与 `BRIDGE`（P2）暂不实现。

同时，台灯 V3 保留 V2 的外观、配色、材质、四章结构与教学规模，把扩散片内嵌灯罩下沿；两门课都增加“几何意图”验收（修改器栈与空间射线），区分“拓扑合法”与“实际结构正确”。几何校验 15.4 s 与预览 22.2 s 的瓶颈定位到修改器形态过渡 `cage(i)` 的全量最近面搜索，随后用空间分格在保持参考循环逐字节一致的前提下解决。

## 2. 改动清单

### 引擎与工具

| 文件 | 改动 |
| --- | --- |
| `engine/scene.py` | `edit_ops` 注册 `FILL` / `DELETE_FACE` 与按键提示（`F`；`X → 仅面`）；章节 `expect` 支持 `modifiers`、`rays` 并做 schema 校验。 |
| `engine/mesh_ops.py` | `FILL`：要求编辑模式、选中边均为边界边且构成单条闭合环，`mesh.edge_face_add()` 生成 n-gon；`DELETE_FACE`：`bmesh.ops.delete(..., context='FACES_ONLY')` 保留顶点/边，随后切 EDGE 并选边界环；`FACE` 支持 `near` 投影。 |
| `engine/check.py` | 读取 `stacks.json`；新增 `evaluated_meshes()` 与 `ray_hits()`（Möller–Trumbore 世界空间求交）；`expect.modifiers` 精确比较修改器类型顺序，`expect.rays` 逐束比较命中距离（空列表表示不命中）；逐步断言 `FILL`/`DELETE_FACE` 的 v/e/f 与 rim 选区变化。 |
| `engine/export.py`、`engine/native_replay.py`、`studio.py` | 导出每步对象修改器栈到 `stacks.json`；原生回放复制文件清单与 draft-cache 校验纳入 `stacks.json`。 |
| `engine/film.py`、`engine/lesson_ir.py`、`engine/timeline.py`、`engine/overlay.py` | `FILL` / `DELETE_FACE` 纳入 `NO_MORPH_OPS`；快照切换相位 `.48`；时间轴与提示键对齐。 |
| `engine/cage_surface.py`（B 路重写） | `film.cage` 最近面投影：按原始字节去重（保留 `-0.0`/NaN payload）、均匀 32×32×32 分格、三角形 AABB 外扩两格（额外一格防止边界舍入漏候选）、平局最小三角形索引、`SPAN_GUARD_CELLS=4096` 跨度退回全量；极端远目标自适应 `full_scan`；非 float64/F-order 输入委托 `project_surface`；提供候选分位/回退/占用格/耗时/峰值 `stats`。`engine/cage_motion.py::project_surface` 保留作 oracle。 |
| `engine/film.py`（B 路接线） | `cage(i)` 调用 `closest_cage_surface(A,N,P)`；保持修改器过渡与参考循环输出逐字节一致。 |
| `scripts/calibrate_native_replay.py`（C 路新增） | 重复运行真实原生回放并按最近点匹配原始坐标，输出漂移分位数、离散不匹配、变换漂移与签名一致性；当前 `--runs 3` 标定 `TOLERANCE=5e-7 m`。 |
| `scripts/intent_mutations.py`（C 路新增） | 对两门正式课构造真实几何错误变体（台灯 5、花器 5），先跑控制组再导出/校验，统计拒绝率、实际拦截层和失败原因。 |
| `tests/test_topology_ops.py` | 端到端 TDD：`DELETE_FACE` 只删面与 rim 选区、`FILL` 恢复闭合流形/法线；非法选择的失败路径；`expect.modifiers`/`expect.rays` 正反例与 schema 非法例。 |
| `tests/test_cage_surface.py`、`tests/test_cage_motion.py` | 分格与参考循环的随机/平局/退化/连续修改器/跨度/单行批/非 float64 等逐字节一致测试；真实课程接线测试。 |
| `tests/test_native_replay.py`、`tests/test_native_signature.py` | 原生重放契约：离散拓扑/选择/修改器栈/`stacks.json` 精确匹配，原始浮点坐标/目标/变换容差 `5e-7 m`；签名拒绝测试（超容差、选择重数、边连接、面度数、修改器顺序、stacks）。 |
| `tests/test_intent_mutations.py`、`tests/test_native_calibration.py` | 变异定义、实际拦截层解析与标定辅助函数单元测试，无需 Blender。 |
| `run_tests.py` | 单元套件加入 `test_cage_motion`、`test_cage_surface`、`test_intent_mutations`、`test_native_calibration`；门禁包含 `test_native_replay.py`、`test_goblet_intent.py`、`test_goblet_mutations.py`、`test_goblet_variants.py` 等。 |

### 课程

| 课程 | 内容 |
| --- | --- |
| `courses/lamp/lamp.json`（V3 正式） | 44 步 4 章、196 暂停点。圆柱起坯逐圈挤出灯罩；`FACE` 选底面 → `DELETE_FACE` 仅删面 → `EXIT`；修改器 `SUB 1` → `SOLID 0.025 -1` → `MODUP` → `BEVMOD 0.012 2 30` → `SMOOTH`，最终栈 `['SUBSURF','SOLIDIFY','BEVEL']`；扩散片 Ø1.36 × 0.04 m 嵌入 z=1.44–1.48 m；外观/配色/材质保持 V2。 |
| `courses/goblet/goblet.json`（FILL 正式） | 35 步 5 章、207 暂停点。开放环挤出，ch4 选 32 边底环 `FILL` 封底，ch5 `SUB 1` → `SOLID 0.02 -1` → `SMOOTH`，栈 `['SUBSURF','SOLIDIFY']`；底环 `G Z 0.06 → 0.02` 使外底 z≈0.001 m；最终 3202 顶点 / 6400 三角面，`geometry OK`。 |
| `courses/goblet_cavity/goblet_cavity.json`（保留基线） | 44 步、228 暂停点；与 FILL 同条件对照：步骤 +20.5%、最小壁厚 6.2 mm vs 13.8 mm、内底 z≈1.041 vs 0.021、杯腔容积 586.3 L vs 891.1 L；`vessel_probe`/`vessel_evidence` 与变体门禁由并行提交 `5db41b1` 加固；原生回放逐字节匹配。 |

## 3. 实测几何与意图验收

### 蘑菇台灯 V3（44 步、196 暂停点，`geometry OK`）

- 最终求值网格：灯罩 1666 顶点 / 3328 三角面，bbox `[1.7877, 1.7877, 0.7196]`，中心 `[0,0,1.7594]`，z 1.3996–2.1192；扩散片 `[1.36,1.36,0.04]`，中心 `[0,0,1.46]`。
- 修改器栈：灯罩 `['SUBSURF','SOLIDIFY','BEVEL']`；底座/立柱/扩散片 `['BEVEL']`。
- `expect.rays`（tol 0.01 / 扩散片 0.005）：顶部 -Z `[0.1808,0.2058]`（顶壁双层封闭）；底部开口 +Z `[0.8942,0.9192]`（无封底）；侧向 +X `[0.8182,0.8460]`（壁厚约 0.028 m）；扩散片命中 `[0.24,0.28]` 等。
- 负向对照：V2 灯罩（底面封闭）底部开口射线命中含额外封底两层，被 `expect.rays` 拒绝；V3 只命中 `[0.8942,0.9192]`。

### 高脚花器 FILL 版（35 步、207 暂停点，`geometry OK`）

- 最终求值网格：3202 顶点 / 6400 三角面，bbox `[1.1782,1.1782,1.859]`，中心 `[0,0,0.9705]`，z 0.041–1.90；控制网格 `[1.1786,1.1786,1.84]`，栈 `['SUBSURF','SOLIDIFY']`。
- `expect.rays`：控制网格杯口 -Z `[2.14]`（直达底）、外底 +Z `[0.36]`（FILL 封底）、腰部 +X `[0.5893]`（单层）；最终杯口 -Z `[2.139,2.159]`、外底 +Z `[0.341,0.361]`（双层底）、腰部 ±X `[0.5639,0.5847]`（壁厚约 0.021 m）。
- 实体化后的闭合薄壳即使容器正确开口也可能没有边界边，因此最终验收以射线检查“指定区域开口/封闭/壁厚”，控制网格阶段再用 `modifiers`/尺寸/射线区分拓扑合法与结构正确。
- FILL 与 cavity 已做同条件几何/剖面/截图/操作量对照，决定采用 35 步 FILL；cavity 基线保留在 `courses/goblet_cavity`，不再增加第三/第四种花器建模方法。

### 几何意图变异测试（C 路）

- 两门正式课控制组均由真实 Blender 导出并通过 `geometry OK`。
- 正式课程契约变异 10 个错误变体 **10/10 拒绝（100%）**，无导出失败、无存活变体。实际首个拦截层：`size` 5、`center` 2、`modifiers` 1、`rays` 2（部分变体先被更外层尺寸/中心契约拦下，指定层正反例由 `test_topology_ops.py`/`test_goblet_intent.py` 单独隔离验证）。
- `test_goblet_mutations.py` 对 cavity 探针证据 13 个 + 模型 6 个变异，**19/19 拒绝（100%）**；`test_goblet_variants.py` 两个 44 步变体均 `geometry OK` 且 `native_replay=matched`。

## 4. 性能核查与优化

### 修改器形态过渡 `cage(i)`（A/B 路）

根因在 `film._evaluate`：`SUB/SOLID/BEVMOD` 且 `u<1` 时调用 `cage(i)`，为每个新顶点在前一控制网格每个三角形上找最近点，复杂度 O(前一三角面数 × 新顶点数）。同一台 4 核 Linux / Blender 5.2.5 / llvmpipe 的优化前后（原实验报告）为：

| 指标 | 台灯 V3 | 花器 FILL |
| --- | --- | --- |
| `geometry-check` | 12.39 s → 3.07 s（4.04×） | 20.90 s → 3.14 s（6.66×） |
| `preview-frames` | 18.34 s → 9.23 s（1.99×） | 26.42 s → 8.31 s（3.18×） |
| 独立抽帧 morph 帧 | 7.62 s → 0.50 s（15.14×，BEVMOD） | 16.52 s → 0.64 s（25.66×，SOLID） |
| 两课合计 | geometry-check 33.29 → 6.21 s（-81.3%）；preview 44.76 → 17.54 s（-60.8%） |

其中独立抽帧显示典型非 morph 帧约 90–150 ms，少数 morph 窗口帧曾独占 7.5–16.5 s；`geometry-check` 大头的 `camera_track write` 从 10.56/18.66 s 降到 1.63/1.23 s。完整背景见 `docs/PERFORMANCE.md` 第 6 节。

### B 路空间分格正确性与边界

`engine/cage_surface.py` 以原始字节去重、均匀分格与平局最小索引替代全量搜索，参考循环 `cage_motion.project_surface` 保留作 oracle。真实最大对（同一基准 `perf/bench_cage_surface.py`）：花器 `T=6400/U=3202/V=19200` oracle 32.07 s → 旧去重 4.57 s → 分格 0.601 s（相对旧去重 7.61×、相对原循环 53.4×）；台灯 8.89 → 1.37 → 0.309 s；cavity 10.72 → 1.65 → 0.330 s；位置/法线均与 oracle 逐字节一致。花器最大对索引构建 6.8 ms、候选测试 324,823（占 T·U 的 1.6%）、候选 p50=8/p90=96/max=163、回退 0、占用格 1498；peak 内存 1.97 → 2.87 MB。合成极端场景：uniform 5.08×；dense/far 自适应全扫约 0.99×；long_skinny 0.82×；multiscale 0.89×；全部 eqP/eqO 一致。已修复的关键坑：NumPy 单行 matvec 与 ≥2 行批次有 1 ULP 舍入差异，调用方原始目标 ≥2 时保持两行评估路径；原始目标为 1 时保留单行 oracle；跨度超 `SPAN_GUARD_CELLS=4096` 退回全量；远目标 ≥25% 且唯一目标 ≥16 自适应全批投影。端到端在 `508daae` 基线与 B 工作区分别全新 preview，三课 `.camera-track.npy` 逐字节一致；不以跨 Blender 导出的 `mesh.json` 行序或 llvmpipe PNG 像素作严格字节基线。

### C 路原生重放标定与门禁耗时

- `python3 scripts/calibrate_native_replay.py --runs 3`：cup 2 组对比 2,880 匹配点最大漂移 0；skirt 18,816 匹配点最大漂移 `3.332e-8 m`；合计 21,696 点，target 最大 `4.912e-9 m`，变换 0，离散不匹配 0，`stacks.json` 逐字节一致；`TOLERANCE=5e-7 m` 为观测最大值 15.0 倍、较旧 `5e-6` 紧 10 倍。
- 合入 `1b0717f` 后全量严格套件 12 项全 PASS（总 549.3 s），`test_native_replay.py` 67.4 s PASS，unit 8.9 s PASS（含新测试）。
- 最新主线真实 `build`/`preview` 实测：lamp build 178 s（render 165.25 s、geometry-check 3.20 s、44 步/196 暂停点）；goblet build 147 s（render 133.37 s、geometry-check 3.11 s、35 步/207 暂停点）；preview 复核 geometry-check 2.94/2.82 s、preview-frames 8.67/6.91 s。

## 5. 测试结果

运行命令（仓库根目录）：

```sh
python3 run_tests.py --strict --keep-going
```

在 `1b0717f` 上实测全 PASS（退出码 0，总 549.3 s）：

| 套件 | 结果 | 耗时 |
| --- | --- | --- |
| `test_docs.py`（strict audit） | PASS | 7.3 s |
| `test_perf_contract.py`（strict audit） | PASS | 21.3 s |
| `test_perf_verdict`（strict audit） | PASS | 0.6 s |
| unit tests（含 `test_native_signature`、`test_cage_*`、`test_intent_mutations`、`test_native_calibration`） | PASS | 8.9 s |
| `test_edits.py` | PASS | 142.5 s |
| `test_topology_ops.py` | PASS | 81.1 s |
| `test_native_replay.py` | PASS | 67.4 s |
| `test_bow_intent.py` | PASS | 20.3 s |
| `test_goblet_intent.py` | PASS | 52.6 s |
| `test_goblet_mutations.py` | PASS（19/19 rejected） | 63.7 s |
| `test_goblet_variants.py` | PASS（2 变体 `native_replay=matched`） | 31.8 s |
| `test_course.py` | PASS | 51.8 s |

此前 `test_native_replay.py` 的 `skirt same-version` 伪失败已由 C 路容差契约修复，不再作为已知失败保留。未在本次默认门禁中运行的 opt-in 套件：`--browser`、`--full`、`--share`、`--research`；真实发布网页回放已用解压后的离线包在 Chromium 146 上单独验证（见第 6 节）。

## 6. 真实构建、离线包与复验

本次在主线构建并打包（`releases/` 与 `build/` 均不入 Git）：

```sh
python3 studio.py build lamp
python3 studio.py pack lamp --version V1
python3 studio.py build goblet
python3 studio.py pack goblet --version V2
```

产物：

- `releases/lamp-V1/lamp-V1-offline.zip`（13.18 MB；成片 133.67 s；1440×810 h264 yuv420p 30 fps + AAC 48 kHz；44 步/196 cues）；`releases/lamp-V1/SHA256SUMS.txt`。
- `releases/goblet-V2/goblet-V2-offline.zip`（12.14 MB；成片 103.20 s；同视频规格；35 步/207 cues）；`releases/goblet-V2/SHA256SUMS.txt`。
- 两包完整解压后校验 9 条 SHA-256、`ffprobe` 流规格、`ffmpeg -v error -xerror` 解码、Chromium 146 打开解压目录 `index.html` 的 `tests/test_lessons.py::playback`（逐步跳转/后退/线框/末尾/键盘步进，无 pageerror 或失败请求）、以及解压包内 `replay.py` 在全新输出目录独立原生重放（44/35 步，Blender 5.2.5 LTS，`replay.json` 正常、无 `.incomplete`）；报告见 `build/offline-verify/release-verification.json`。`silent.mp4` 同步解码通过且保持无音轨。
- 预览与交付图（最新 master 重新生成）：`build/topology-report/lamp-v3-section.png`、`lamp-v2-v3-compare.png`、`lamp-v3-stack-sheet.png`、`goblet-section.png`；A 路花器 FILL vs cavity 同条件对照图在 `/home/user/motion-studio-a/build/topology-report/goblet-compare.png`。代表帧在 `build/lamp/preview/`（frame-00 封面、frame-30/31 DELETE_FACE 选区与 rim、frame-43 内嵌扩散片）与 `build/goblet/preview/`（frame-30/31 FILL 底环与封底、frame-36 成品）。

复现与交接命令：

```sh
python3 run_tests.py --strict --keep-going
python3 scripts/calibrate_native_replay.py --runs 3 --json build/topology-report/native-calibration.json
python3 scripts/intent_mutations.py --json build/topology-report/mutations.json
python3 studio.py preview lamp
python3 studio.py preview goblet
python3 courses/lamp/evidence_sheets.py --v2-preview ../motion-studio-lamp/build/lamp/preview
# 校验离线包（解压后的 index.html 用 Chromium + tests/test_lessons.py::playback）
unzip -q releases/lamp-V1/lamp-V1-offline.zip -d build/offline-check-lamp
ffprobe -v error -show_entries stream=codec_name,width,height,pix_fmt,r_frame_rate,channels,sample_rate -of json build/offline-check-lamp/lesson.mp4
ffmpeg -v error -xerror -i build/offline-check-lamp/lesson.mp4 -f null -
blender -b --factory-startup --python-exit-code 1 --python build/offline-check-lamp/replay.py -- --output build/offline-check-lamp/replay-out
```

## 7. 未解决风险与边界

1. **原语范围有限**：`FILL` 只支持单条闭合边界环生成一个 n-gon，不支持多条环/凹洞自动桥接；`DELETE_FACE` 只做 FACES_ONLY 删除；`MERGE_CENTER`、`BRIDGE` 未实现。当前足以解决台灯与花器，但复杂壳体/多环开口仍需后续扩展。
2. **`expect.rays` 是几何意图断言，不是完整制造公差**：验证指定射线的开口/封闭/壁厚，不替代全局自相交或机械装配公差；`expect.modifiers` 只比较类型顺序，不比较参数，参数由确定性回放与网格尺寸/射线间接约束。
3. **`cage_surface` 的极值边界**：已测真实课程与随机/退化/平局/跨度用例逐字节一致；后续复审发现一格边界舍入及极值溢出反例，已增加两格候选余量和原全批次回退，见性能文档；极端细长三角面（long_skinny 约 0.82×）和多尺度网格可能因候选剪枝/回退退化到接近 oracle。暂不换 BVH，先用 `stats` 监控候选分位与回退占比；若长期高位再评估分层结构。跨 Blender 导出的 `mesh.json` 行序或 llvmpipe PNG 像素存在既有非确定性，不能用 PNG SHA 当严格回归。
4. **浮点容差标定只覆盖重复原生回放样本**：5e-7 m 来自 Blender 5.2.5 LTS cup/skirt 的 3 次重复（21,696 匹配点，15× headroom），不同 Blender 版本或新课程若出现更大原始漂移，需要重跑 `calibrate_native_replay.py` 并按相同离散精确/连续容差契约更新，不应整体放宽比较。
5. **变异测试的层间遮蔽**：10 个正式课变异 100% 被拒绝，但 4 个变体先被 `size`/`center` 等外层契约拦下，未直接命中目标层；因此“拒绝率”是端到端保险丝指标，指定层能力仍需配合 `test_topology_ops.py`/`test_goblet_intent.py` 的隔离正反例看。自动生成第三/第四种花器建模法不在本轮范围。
6. **发布验证范围**：已做真实 lamp/goblet build、pack、解压解码、Chromium 播放与独立 replay；尚未运行 `python3 run_tests.py --all`（含 `--browser` 合成 smoke、`--full`、`--share`、`--research`）与 Windows 实机浏览器验证。离线包为本地 `releases/` 产物，外部分发需另行授权；Windows 锁定/断电恢复仍只有单元故障注入测试。
