# 拓扑原语交接：FILL / DELETE_FACE

[项目首页](../README.md) · [架构边界](ARCHITECTURE.md) · [课程节奏](COURSE-PACING.md) · [性能显微镜](PERFORMANCE.md) · [拓扑原语交接](TOPOLOGY_OPS_HANDOFF.md) · [云主机交接](CLOUD_DEV.md) · [素材出处](SOURCES.md) · [课程工作流](../.agents/skills/motion-studio-course/SKILL.md)

> **状态：已合入 `master`（合并提交 `2fc0007`）。** `FILL` / `DELETE_FACE` 已成为通用引擎原语；`FILL` 版本是 `courses/goblet` 正式版，cavity 方案保留在 `courses/goblet_cavity` 作对照，蘑菇台灯见 `courses/lamp`。
> 历史背景：`engine-topology-ops`（worktree `/home/user/motion-studio-engine`，基于 `c9d7955`）为实验分支，`course-lamp`（V2，`516f1e0`）与 `course-goblet` 为当时的对照草稿。

## 1. 为什么做

高脚花器需要把开放底环封起来，蘑菇台灯需要把灯罩底面打开。两门课卡在同一个根因：引擎能挤出、细分、实体化，却缺少最基础的“选边界 → 填面”和“只删面、保留边环”的拓扑编辑能力。按维护者裁定，解除“零引擎改动”，只补两个通用原语（`FILL`、`DELETE_FACE`），不新增课程专用命令；`MERGE_CENTER`（P1）与 `BRIDGE`（P2）暂不实现。

同时，台灯 V3 保留 V2 的外观、配色、材质、四章结构与约 42 步规模（实际 44 步），把扩散片嵌入灯罩下沿；两门课都增加“几何意图”验收，区分“拓扑合法”与“结构正确”。另在核查 15.4 s 几何校验与 22.2 s 预览耗时时定位并修复了修改器形态过渡的 `cage(i)` 热点。

## 2. 改动清单

### 引擎与工具

| 文件 | 改动 |
| --- | --- |
| `engine/scene.py` | `edit_ops` 注册 `FILL` / `DELETE_FACE`；编译按键与提示（`F`；`X → 仅面`），时长各 2.8 s；章节 `expect` 白名单增加 `modifiers`、`rays` 并做 schema 校验（`modifiers` 为大写类型名列表；`rays` 每项必需 `from`/`dir`/`hits`，可选 `name`/`tol`，`dir` 非零、`hits` 非负）。 |
| `engine/mesh_ops.py` | `FILL`：要求编辑模式、选中边全部为边界边且构成单条闭合环（每个顶点度为 2），调用 `mesh.edge_face_add()` 生成一个 n-gon；`DELETE_FACE`：对选中面执行 `bmesh.ops.delete(..., context='FACES_ONLY')`，保留顶点/边，随后切到 EDGE 模式并选中留下的边界环；`FACE` 支持 `near` 点击点投影到目标面平面内（用于绕开立柱遮挡选灯罩底面）。 |
| `engine/check.py` | 读取 `stacks.json`；新增 `evaluated_meshes()` 与 `ray_hits()`（世界空间求值三角面 Möller–Trumbore 求交，距离排序并按 1e-5 去重）；章节 `expect` 支持 `modifiers`（精确比较修改器类型顺序）与 `rays`（逐束 `name`/`tol` 比较命中距离列表，空列表表示不命中）；逐步断言 `FILL` 面数 +1 且 v/e 不变、`DELETE_FACE` 面数减少且 v/e 不变、EDGE 模式选中 rim。 |
| `engine/export.py`、`engine/native_replay.py`、`studio.py` | 导出每步各对象修改器栈，写 `stacks.json`；原生回放复制文件列表与 draft-cache 文件校验加入 `stacks.json`。 |
| `engine/film.py`、`engine/lesson_ir.py`、`engine/timeline.py`、`engine/overlay.py` | `FILL` / `DELETE_FACE` 纳入 `NO_MORPH_OPS`；快照切换相位 `.48`；时间轴与提示键（`F`；`X` → `仅面`）对齐。 |
| `engine/cage_surface.py`（新增） | 修改器形态过渡的最近点搜索改为“顶点分格 + 三角形只测邻近格子 + 远点回退全量扫描”；平局保留最小三角形索引，与参考循环逐字节一致。 |
| `run_tests.py` | 门禁注册 `tests/test_topology_ops.py`；单元测试列表加入 `tests/test_cage_surface.py`、`tests/test_cage_motion.py`。 |
| `tests/test_topology_ops.py`（新增） | 端到端 TDD：`DELETE_FACE` 只删面且 rim 变 32 边选区；`FILL` 补回 32 边 n-gon 并恢复闭合流形、法线朝外；无选择/非编辑模式/非闭合环失败；`expect.modifiers` 与 `expect.rays` 正反例及 schema 非法例。 |
| `tests/test_cage_surface.py`（新增） | 校验分格搜索与参考循环在随机网格、精确顶点/边平局及不同 `divisions` 下结果逐字节一致。 |
| `courses/lamp/evidence_sheets.py`（新增） | 从 preview 求值网格切 x=0 真实剖面，生成剖面、V2/V3 对照与修改器顺序拼图。 |

### 课程

| 课程 | 内容 |
| --- | --- |
| `courses/lamp/lamp.json` | 蘑菇台灯 V3：44 步 4 章。在顶面逐圈挤出后新增 `FACE`（`normal:"-Z"`, `near:[0.5,0.5,-1]`, `view:[28,-22]`）→ `DELETE_FACE` → `EXIT`；灯罩修改器为 `SUB 1` → `SOLID 0.025 -1` → `MODUP` → `BEVMOD 0.012 2 30` → `SMOOTH`，最终栈 `['SUBSURF','SOLIDIFY','BEVEL']`；第 4 章薄圆柱扩散片 Ø1.36 × 0.04 m 移到 z=1.44–1.48 m 内嵌，外观/配色/材质/hero 与 V2 一致。 |
| `courses/goblet/goblet.json` | 高脚花器 FILL 验证版：35 步 5 章。开放环挤出（ch1–ch3），ch4 选 32 边底环 `FILL` 封底，ch5 `SUB 1` → `SOLID 0.02 -1` → `SMOOTH`；最终栈 `['SUBSURF','SOLIDIFY']`。 |

> 花器课与并行 `course-goblet` 工作树中的 44 步 cavity 草稿不同；本分支只在实验 worktree 内保留 FILL 薄壳验证版，未改动对方工作树。

## 3. 实测几何与意图验收

### 蘑菇台灯 V3（44 步、196 暂停点，`geometry OK`）

- 最终求值网格：灯罩 1666 顶点 / 3328 三角面，bbox 尺寸 `[1.7877, 1.7877, 0.7196]`，中心 `[0,0,1.7594]`，z 1.3996–2.1192；扩散片尺寸 `[1.36,1.36,0.04]`，中心 `[0,0,1.46]`。
- 修改器栈：灯罩 `['SUBSURF','SOLIDIFY','BEVEL']`；底座、立柱、扩散片 `['BEVEL']`。
- 章节 `expect.rays`（最终求值网格，tol 0.01 / 扩散片 0.005）：
  - 从 `[0,0,2.3]` 沿 -Z：`[0.1808, 0.2058]` → 顶壁双层、顶部封闭；
  - 从 `[0,0,1.2]` 沿 +Z：`[0.8942, 0.9192]` → 穿过开口直达内顶，无封底；
  - 从 `[0,0,1.6]` 沿 +X：`[0.8182, 0.8460]` → 侧壁厚约 0.028 m；
  - 从 `[0,0,1.2]` 沿 +Z：扩散片 `[0.24,0.28]`；从 `[0,0,2.3]` 沿 -Z：`[0.82,0.86]`。

### 高脚花器 FILL 版（35 步、207 暂停点，`geometry OK`）

- 最终求值网格：3202 顶点 / 6400 三角面，bbox 尺寸 `[1.1782, 1.1782, 1.859]`，中心 `[0,0,0.9705]`，z 0.041–1.90，最大半径 0.589；控制网格（FILL 后）尺寸 `[1.1786,1.1786,1.84]`，修改器 `[]`。
- 修改器栈：`['SUBSURF','SOLIDIFY']`。
- 章节 `expect.rays`：
  - 控制网格：从 `[0,0,2.2]` -Z `[2.14]`（杯口开放直达底）；从 `[0,0,-0.3]` +Z `[0.36]`（FILL 后杯底封闭）；从 `[0,0,1.32]` +X `[0.5893]`（单层）。
  - 最终网格：从 `[0,0,2.2]` -Z `[2.139,2.159]`（杯口开放、内腔到底）；从 `[0,0,-0.3]` +Z `[0.341,0.361]`（双层底：外底 z≈0.041 m、内底 z≈0.061 m）；从 `[0,0,1.32]` ±X `[0.5639,0.5847]`（壁厚约 0.021 m）。

> 注意：实体化后薄壳是闭合流形，即使容器正确开口也可能没有边界边；因此最终验收用射线检查“指定区域开口/封闭/壁厚”，而不是只看边界边数量；控制网格阶段再用 `modifiers`、尺寸与射线区分拓扑合法与结构正确。

负向对照（实际跑过）：

- 台灯 V2 最终灯罩（底面封闭）用 V3 的“底部开口”射线从 `[0,0,1.2]` 沿 +Z：命中 `[0.2016, 0.2266, 0.8942, 0.9192]`，比 V3 期望 `[0.8942, 0.9192]` 多出封底两层 → 被 `expect.rays` 拒绝；V3 实测只命中 `[0.8942, 0.9192]`。
- 把 V3 课程里的 `DELETE_FACE` 删掉后运行 `preview`（临时课程 id）：`geometry-check` 以 `Chapter 3 灯罩 size [1.7636,1.7636,0.7177] != expected [1.7877,1.7877,0.7196]` 失败（exit 1，3.19 s）。
- 把花器课程里的 `FILL` 删掉后运行 `preview`（临时课程 id）：`geometry-check` 以 `Chapter 4 高脚花器 ray 杯口开放并直达杯底 hits [] != expected [2.14]` 失败（exit 1，2.34 s）。

## 4. 性能核查与优化

### 根因（实测）

耗时不在几何校验循环，也不在射线求交，而在 `film._evaluate` 的修改器形态插值：`op in ('SUB','SOLID','BEVMOD')` 且 `u<1` 时调用 `cage(i)`，为“细分/实体化/倒角后的每个顶点”在“前一控制网格的每个三角形”上找最近点，复杂度 O(前一三角面数 × 新顶点数)。原实现按三角形逐个做整批向量运算，单步可达 7–16 s。它同时出现在：

- `geometry-check`：`fit_track` 为全片逐帧取景，每遇修改器 morph 帧就触发 `cage(i)`；
- `preview-frames`：预览采样时间落在修改器 morph 窗口时，另起进程重建缓存，再次触发 `cage(i)`；
- 独立 `studio.py frames` 抽到 morph 窗口帧时同样触发。

### 拆解数据（同一台 4 核 Linux / llvmpipe）

| 阶段 | 台灯 V3（优化前 → 后） | 花器 FILL 版（优化前 → 后） |
| --- | --- | --- |
| `geometry-check` 总耗时 | 12.39 s → **3.07 s** | 20.90 s → **3.14 s** |
| 其中 `camera_track write` | 10.56 s → **1.63 s** | 18.66 s → **1.23 s** |
| 其中 `import film`（不含 fit_track） | ~0.87 s | ~1.20 s |
| 其中真正 check 循环（可见性/选区/expect/射线） | **0.43 s** | **0.74 s** |
| `preview-frames` 总耗时 | 18.34 s → **9.23 s**（46 帧） | 26.42 s → **8.31 s**（37 帧） |
| `preview` 总墙钟 | ~36.1 s → **17.8 s** | ~53.1 s → **17.1 s** |

优化前 `camera_track write` 中 `cage(i)` 的实测：台灯 SUB 1.76 s + BEVMOD 7.31 s；花器 SUB 1.99 s + SOLID 16.01 s（其余为真实取景拟合）。所以用户原始报告中 15.4 s 几何校验的大头与 22.2 s 预览的慢帧都来自同一热点，而不是 2600 顶点模型“校验算不动”。

独立抽帧（4 帧共用一次 draft cache）前后对比：

| 帧 | 含义 | 优化前 render ms | 优化后 render ms |
| --- | --- | --- | --- |
| lamp 3150 | BEVMOD morph 窗口 | 7617.6 | **503.4** |
| lamp 2955 | SUB morph 窗口 | 1855.4 | **223.2** |
| lamp 3887 | 典型非 morph 帧 | 99.9 | 131.4（同量级，正常波动） |
| lamp 3806 | 典型非 morph 帧 | 101.7 | 90.8 |
| goblet 2892 | SOLID morph 窗口 | 16525.0 | **644.5** |
| goblet 2830 | 典型非 morph 帧 | — | 92.0 |

`preview` 的“平均每张 505 ms 是独立抽帧 94 ms 的 5.4 倍”来自双峰分布：典型帧 render ~90–150 ms + PNG 保存/缩放 ~50–90 ms，但少数落在 morph 窗口的帧曾独占 7.5–16.5 s；优化后这些帧降到 0.2–0.65 s，平均差距回到正常范围。

### 优化正确性（原分支实验）

后续主线未启用分格：2026-12-22 三路复审发现 NumPy 矩阵向量乘法的批次形状改变可导致重叠或近等距源面选中不同法线。下述读数是原分支实测样本，不是当前默认路径的保证。

- `tests/test_cage_surface.py`：随机网格、顶点/边平局与多组分格参数下，与参考循环输出**逐字节一致**。
- 真实课程全部修改器步骤（灯罩 ROUND/BEVMOD/SOLID/SUB/BEVMOD、花器 SUB/SOLID）：旧/新 `cage(i)` 返回的最近点与法线 **`tobytes()` 完全一致**。
- 同一份 `mesh.json` 输入下比较旧/新 film 渲染：帧 3150 / 2955 / 3887 的 `rgb_sha256` 完全一致。
- 说明：两次独立 Blender 导出可能改变顶点顺序（实测同一网格排序后坐标一致、索引顺序不同），因此跨导出的 PNG 哈希可能有个别抗锯齿像素差异，不等价于 `cage` 改动导致；比较视觉效果应固定同一份导出数据或按像素差值判断。

## 5. 测试结果

运行命令（仓库根目录）：

```sh
python3 run_tests.py --strict --keep-going
```

结果见下表（本机实测）：

| 套件 | 结果 | 耗时 |
| --- | --- | --- |
| `tests/test_topology_ops.py` | PASS | 81.7 s |
| `tests/test_edits.py` | PASS | 73.8 s |
| `tests/test_native_replay.py` | **FAIL（既有问题，非本分支引入）** | 54.3 s |
| `tests/test_bow_intent.py` | PASS | 20.3 s |
| `tests/test_course.py` | PASS | 56.3 s |
| unit tests（含 `test_cage_surface`、`test_cage_motion`） | PASS | 8.5 s |
| `tests/test_docs.py`（strict audit） | PASS | 0.9 s |
| `tests/test_perf_contract.py`（strict audit） | PASS | 15.3 s |
| `test_perf_verdict`（strict audit） | PASS | 0.6 s |

`tests/test_native_replay.py` 的失败点固定为 `AssertionError: ('skirt same-version', step)`（首次 50，复跑 59）：两次独立 Blender 5.2.5 导出裙摆 `Skirt_Main` 的求值顶点在第 5 位小数舍入边界相差 `1e-5`（如 `-0.14518, 0.17857, -0.32985` vs `-0.14518, 0.17856, -0.32985`），实际是约 `1e-7` 量级的浮点抖动；拓扑顶点/边/面数量、修改器与 cup 验收均一致。**用 `git archive c9d7955`（未包含本分支任何改动）在 clean master 上复跑同一命令也复现相同失败（step 59）**，因此不作为本分支回归；本次不顺手修改这条既有测试，留作后续把 `signature()` 的 5 位舍入比较改为容差比较的独立事项。

`python3 run_tests.py --strict --keep-going` 退出码为 1（仅上述 `tests/test_native_replay.py`）；其余 8 个套件全部 PASS。

## 6. 交付图与复现方式

先预览两门课（各会重新导出、几何校验并渲染代表帧，约 17 s / 门）：

```sh
python3 studio.py preview lamp
python3 studio.py preview goblet
```

生成交付拼图（需要 V2 对照目录；按你自己机器路径替换 `--v2-preview`）：

```sh
python3 courses/lamp/evidence_sheets.py --v2-preview ../motion-studio-lamp/build/lamp/preview
```

产物：

- `build/topology-report/lamp-v3-section.png`：台灯 V3 真实纵剖面与底缘放大（rim 无封底、壁厚、扩散片内嵌）；
- `build/topology-report/goblet-section.png`：花器 FILL 版真实纵剖面与杯底放大（双层底、内腔、壁厚）；
- `build/topology-report/lamp-v2-v3-compare.png`：V2（闭底、外置扩散片）与 V3（开口薄壳、内嵌扩散片）封面/内部视角/真实剖面对照；
- `build/topology-report/lamp-v3-stack-sheet.png`：控制网格 → SOLIDIFY → SUBSURF → 调序 + BEVEL → 成品内嵌扩散片的代表帧与 `stacks.json` 栈标签。

快速回归：

```sh
python3 -m unittest tests.test_cage_surface tests.test_cage_motion
python3 tests/test_topology_ops.py
```

单独抽 morph 帧（注意 `--frame` 是 `nargs="+"`，多帧只写一次 `--frame`）：

```sh
python3 studio.py frames lamp --frame 3150 2955 3887 3806
python3 studio.py frames goblet --frame 2892 2830 2600 3000
```

## 7. 未解决风险与边界

已解决：本改动已合入 `master`（`2fc0007`）；`courses/goblet` 为 35 步 FILL 正式版，`courses/goblet_cavity` 保留 44 步 cavity 对照，`courses/lamp` 为 44 步拓扑编辑课程。

1. **完整成片/打包（发布前执行）**：本次交接只覆盖最小草案、几何测试、预览与代表帧，未执行 `studio.py build`、`pack` 或完整视频渲染；正式发布前需跑 `python3 run_tests.py --full` 与完整 build。
2. **原语范围**：`FILL` 只支持单条闭合边界环生成一个 n-gon（不支持多条环、凹洞等复杂情况下自动桥接/补洞）；`DELETE_FACE` 只做 FACES_ONLY 删除；`MERGE_CENTER`、`BRIDGE` 未实现。
3. **`expect.rays` 是几何意图断言，不是完整制造公差**：它验证指定射线的命中距离/开口/壁厚，能拦住闭底灯罩（底部开口射线不对）与未 FILL 的花器（底封射线不对），但不能替代对所有自相交或零件装配公差的检查；`expect.modifiers` 只比较类型顺序，不比较修改器参数（参数由确定性回放与网格尺寸/射线间接约束）。
4. **`cage_surface` 暂不上生产**：格子边界、远点回退和近等距时的浮点批次差异仍待严格验证；不能凭已通过的样本或计时替换现有路径。
5. **跨导出顶点顺序不稳定**：Blender 导出同一几何可能产生不同顶点排列；若需要逐像素哈希基线，应在同一份导出产物上比较，或在比较工具里先做几何规范化。
6. **既有 `tests/test_native_replay.py` 抖动**：clean master 在本机 Blender 5.2.5 上同样在 `skirt same-version` 因 `1e-5` 舍入边界差异失败（详见第 5 节）；与本分支改动无关，但会让 `run_tests.py --strict` 退出码为 1，发布前建议单独改为容差/规范化比较。
