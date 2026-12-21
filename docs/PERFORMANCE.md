# 性能显微镜（Performance Microscope）

[项目首页](../README.md) · [架构边界](ARCHITECTURE.md) · [性能哨兵](PERFORMANCE.md) · [课程节奏](COURSE-PACING.md) · [云主机交接](CLOUD_DEV.md) · [素材出处](SOURCES.md) · [课程工作流](../.agents/skills/motion-studio-course/SKILL.md)

> 本文中的毫秒/秒数是 2026-12-22 云主机（4 核 Linux / 7 GB / llvmpipe）快照，只用于同一台机器上的前后对比。当前数值以 `python perf_probe.py --json` 的输出和 `perf/baseline.json` 为准；回归门禁以 `perf/contracts.json` 的确定性操作次数为准。

这是一套**专门放大架构缺陷的性能测试**，不是缩小版的完整课程测试。
它由三层组成：

| 层级 | 回答的问题 | 耗时 | 何时跑 | 入口 |
| --- | --- | --- | --- | --- |
| **L0 架构契约** | 有没有重复上传、重复绘制、重复加载、全量历史扫描、重复解析快照？ | ~2.5 s（预算 8 s） | 每次提交 | `python test_perf_contract.py` / `python perf_probe.py --level L0` |
| **L1 性能探针** | 时间花在像素、几何、镜头、分辨率、叠加层还是步数上？斜率是否异常？ | ~15 s（8 个探针硬预算合计 50 s） | 渲染相关改动 | `python perf_probe.py --level L1` |
| **L2 真实课程** | 正式课程能否完整构建、画面/视频是否一致？ | 数分钟 | 发布前 | `python run_tests.py --full`（原有 `test_lessons.py`） |

L0 + L1 的硬预算上限合计 **58 s**（≤ 60 s 上限），常规机器上整轮约 **18 s**。
不要让 L2 承担 L0/L1 的职责。缺失契约、缺失计数或子进程失败不是 L0 通过。单项和整组 L1 都受探针预算约束；已测的墙钟数值不设硬上限门禁，但请求的探针超时、失败或缺结果时，报告保留其状态并以非零退出。

---

## 1. 为什么这样设计（来自实测，不是假设）

云主机实测环境：4 核 Linux、7 GB 内存、**llvmpipe 软件光栅化**（Mesa 23.2.1，无硬件 GPU）。
本仓库的离线渲染链路是 `cut.shot(t)` → `film.frame(t)` → `gpu.render()`（moderngl 独立上下文 + 全屏片元着色 + 读回）+ PIL 侧栏/HUD/指针合成；视频由 `render.py` 逐帧送入 ffmpeg。

初探（详见 `perf/baseline.json`）结论：

- **单帧耗时的大头是固定像素成本**：空场景 `gpu.render` 也要 ~57 ms（片元着色 + `out.read` 回读），小立方体 ~105 ms。几何从 100 面涨到 16,000 面，扣除固定成本后只增加约 9 ms（α≈0.11）；所以"面数多"不是当前主因。
- **分辨率近似线性**：480×405→960×810→1440×1215，α≈0.86。
- **叠加层不可忽略**：裙子级极端快照（50,688 行 / 16,896 三角面）主渲染只比空场景多 ~9 ms，但密集 `gpu.overlay`（1920×1620 RGBA 回读 + PIL 缩放）要 ~42 ms。
- **随步数超线性的是导入期全局预计算**：`film` 导入时为每一帧预算相机轨迹 `fit_track()`，每帧 `data(t)` 又线性扫描全部 `starts`/`S`。夹具步数 1→12 时，`import cut` 的净耗时从 0 涨到 ~586 ms（α≈1.64），历史扫描步数 427→20,964（α≈1.56）。真实 76 步的 skirt 课程有 5,717 帧、最大快照 50,688 行，这项是数量级放大。
- **确定性操作次数暴露的架构债**（机器快慢无关）：
  - `camera_only`：同一份几何 5 帧，`gpu.mesh_upload` = 5、`gpu.material_data` = 5（目标各 1）。
  - `distinct_frames`：每帧固定 3 次全量历史扫描（5 步夹具 15 次/帧），`history.scan_steps` 随步数线性放大（目标 bisect O(log n)）。
  - `hero_frame`：片头每帧重复调用 2 次 `film.data(end)`（目标 0；实测 165 帧/课 × 2 次）。
  - `page.py` 末尾 `for idx,s in enumerate(S): im=shot(...)` 只做尺寸断言，却把每步整帧重渲染一遍（计数器 `page.verify_shot` = 步数；78 步课 ≈ 11 s，目标 0）。
  - 放大镜帧（BEVEL 等带 target 的步骤）每帧多一次整场景渲染（`film.magnifier` = 1，`gpu.render` = 2）。

所以门禁**优先使用确定性的操作次数**（不受远端负载波动影响），绝对耗时只作为 L1 参考数据；斜率在扣除固定成本后用多次采样中位数计算，首轮只记录、不设硬门禁（阈值待更多机器标定）。

---

## 2. 文件与计数器

| 文件 | 作用 |
| --- | --- |
| `engine/perf.py` | 进程内计数器 `inc/get/snapshot/reset` + `timer`；每次事件就是一次 dict 自增，常驻开启。 |
| `engine/gpu.py`、`engine/film.py`、`engine/cut.py`、`engine/typeface.py`、`engine/lesson_ir.py`、`engine/page.py` | 仅新增计数插桩，**不改变任何渲染结果**（夹具 19 帧像素 SHA-256 与改动前逐字节一致）。 |
| `perf_probe.py` | 统一入口：合成夹具生成、L0 场景、L1 八个探针、硬超时子进程、报告输出、契约初始化。 |
| `perf/contracts.json` | L0 确定性上限（ratchet 地板）+ 架构目标；由 `--init-contracts` 从实测生成。 |
| `perf/baseline.json` | 本轮标定（云主机 4 核 llvmpipe）的完整机器可读报告。 |
| `test_perf_contract.py` | L0 契约校验 + **五类故障注入 TDD** + 预算上限检查（默认回归套件已包含）。 |

主要计数器：`gpu.render`、`gpu.mesh_upload`、`gpu.mat_upload`、`gpu.material_data`、`gpu.fullscreen_draw`、`gpu.readback`、`gpu.overlay`、`gpu.overlay_readback`、`font.load`（仅 lru 未命中时计数）、`snapshot.file_parse`、`film.data/frame/magnifier/cage`、`cut.shot/hero`、`history.scan_steps`、`ir.sample`、`page.verify_shot`。

---

## 3. L0 契约（确定性，机器无关）

夹具 `perfblock` 是纯 Python 生成的 5 步合成课（ADD / S Z 0.3 / TAB / BEVEL / EXIT），不依赖 Blender；`perf_probe.write_fixture()` 写出 `mesh.json / topology.json / wire.json`。

| 场景 | 变量 | 保持不变 | 当前基线（ceiling） | 架构目标（target） |
| --- | --- | --- | --- | --- |
| `static_shot`（5 帧同帧） | 无（重复请求同一帧） | 全部 | 首帧 render/upload/draw=1；**后续 4 帧 render=0、mesh_upload=0、font.load=0、film.frame=0** | 已达标（视口 lru 缓存有效） |
| `static_shot.rest` | — | — | `font.load = 0` | 0（已达标） |
| `camera_only`（5 帧转镜头） | 镜头 | 几何、分辨率、材质 | render=5，**mesh_upload=5，material_data=5** | mesh_upload=1、material_data=1（债） |
| `distinct_frames`（5 帧不同时刻） | 时间/形变 | 步数=5 | render=upload=5，**history.scan_steps=75（15/帧）** | 扫描改 bisect O(log n)（债） |
| `hero_frame`（1 帧片头） | — | — | render=1，**film.data=2（每帧重复取 data(end)）** | film.data=0（债） |
| `magnifier_frame`（1 帧 BEVEL 特写） | 放大镜开启 | — | render=2、upload=2、overlay=2、`film.magnifier=1` | 与基线一致（无放大镜场景 0 次额外渲染） |
| `font_warm` | — | — | 暖帧 `font.load=0` | 0（已达标） |
| `snapshot_frames`（全部帧汇总） | — | — | 帧渲染期间 `snapshot.file_parse=0`（仅导入时 1 次） | 0（已达标） |

> 契约中的 "债"（debt）当前值就是 ceiling：只允许持平或下降。优化完成后用 `python perf_probe.py --level L0 --init-contracts` 收紧地板，**不允许无说明地抬高 ceiling**。

### 故障注入 TDD（证明哨兵真的能抓到退化）

`python test_perf_contract.py` 在真实代码上注入以下五类缺陷，要求 `check_l0()` 对受影响场景报出 violation（否则测试失败）：

| 注入的缺陷 | 模拟方式 | 被哪条契约抓到 |
| --- | --- | --- |
| 强制每帧重新上传静态网格 | 绕过 `cut.viewport` 的 lru 缓存 | `static_shot` `rest/gpu.render`、`rest/gpu.mesh_upload` |
| 强制多绘制一次全屏着色 | `gpu.render` 每帧调用两次 | `camera_only` `counters/gpu.fullscreen_draw` |
| 强制每帧扫描全部历史步骤 | 每帧额外调用 `film.data` / `film.camera` | `distinct_frames` `counters/history.scan_steps` |
| 强制重复加载字体 | 每次取字体前 `typeface.font.cache_clear()` | `static_shot` `rest/font.load` |
| 强制重复解析几何快照 | 每帧重新读取并 `json.loads(mesh.json)` | `distinct_frames` `counters/snapshot.file_parse` |

---

## 4. L1 探针（带硬超时，实测会超预算的探针直接记录为证据）

每个探针在独立子进程中运行，父进程按预算 `subprocess.run(timeout=budget)` 强杀；超时输出 `status: timeout` 与预算值，不等待整课构建。固定成本用 **P01 空场景** 扣除；耗时取多次采样的中位数。

| ID | 探针 | 预算 | 本轮实测（云主机 llvmpipe） | 解读 |
| --- | --- | --- | --- | --- |
| P01 | 空场景 | 3 s | 用时 1.0 s；`fixed_ms = 57.3` | 固定像素/回读底噪 |
| P02 | 静止立方体 | 4 s | 1.4 s；`static_ms = 104.7` | 底噪 + 几何通道 ≈ 47 ms |
| P03 | 仅字幕/面板变化（UI 合成层） | 4 s | 1.0 s；`ui_only_ms = 3.4` | 3D 缓存命中后，PIL 面板/文字成本极低（本仓库字幕/面板在 `cut.shot` 的 2D 层） |
| P04 | 仅镜头旋转（几何不变） | 5 s | 1.2 s；`camera_ms = 105.3` | 与 P02 持平：当前每帧仍重复上传/重写材质（对应 L0 的 `camera_only` 债） |
| P05 | 网格倍增 100→2000→16000 面 | 8 s | 1.6 s；65.4 / 63.4 / 69.8 ms，floor 60.9，净增长 4.6→2.6→9.0 ms，**α≈0.11** | 几何上传+光栅化成本小且亚线性；16,000 面已贴近 skirt 极端快照（16,896 面）与 `matbuf` 1 MB 上限（≈20,833 面） |
| P06 | 分辨率倍增 480×405→960×810→1440×1215 | 8 s | 1.9 s；31.5 / 102.7 / 209.3 ms，**α≈0.86** | 像素成本近似线性，是当前单帧大头 |
| P07 | 裙子级极端快照（50,688 行）+ 密集叠加层 | 10 s | 1.4 s；render 67.2（净 9.4 ms），`overlay_ms = 41.9` | 编辑态密集叠加层的 2× 超采样回读 + PIL 缩放比主渲染净成本还高（与 P01 对照） |
| P08 | 时间轴/步数倍增（1→4→8→12 步导入） | 8 s | 5.6 s；import 913/1012/1255/1499 ms，净增长 0/98/342/586 ms，**墙钟 α≈1.64；确定性 `history.scan_steps` 427→3148→10136→20964，ops α≈1.56** | 导入期逐帧相机轨迹预计算 + 每帧全量扫描步骤，超线性增长（真实 skirt：76 步 / 5,717 帧 / 145 MB mesh.json） |

正交实验对应关系：A 面数→P05；B 分辨率→P06；C 步数→P08；D 帧数→P04/静态复用 + L0 `static_shot`；E 画面状态（静止/字幕/镜头）→P01/P02/P03/P04；F 放大镜→L0 `magnifier_frame` 对照 `distinct_frames`。

**适配说明（与最初设想的差异）**：
- 本仓库没有独立 GPU 实时循环；`film.frame` 依赖 moderngl 上下文 + PIL，不是纯 Python，所以微基准复用同一个已初始化的 `gpu` 上下文（P01/P02/P04/P05/P06/P07 都在同一 `gpu.module` 内）。
- 没有真实 GPU 时 `gl_query` 硬件计时器不可用；`gpu.readback`（`out.read`）本身是同步回读，耗时包含在每次 `gpu.render` 内，探针以此作为同步口径。
- "仅字幕变化" 在本仓库对应 `cut.shot` 的 2D 面板/文字层，用预热 `viewport` 缓存后重复 `shot` 测量（P03）。
- P05 未用 "1 万→10 万面"：`engine/gpu.py` 的 `matbuf` 预留 1,000,000 字节（每顶点 16 字节），单物体超过 ≈20,833 面会直接报 `out of range`；这是待修的架构上限，探针在 16,000 面处封顶并记录该限制。

---

## 5. 运行方式（交接：明天怎么跑）

```sh
# 0) 无需 Blender/浏览器；任意机器默认离线可用
python test_perf_contract.py          # L0 契约 + 五类故障注入，~5.5 s
python perf_probe.py --level L0       # 只跑 L0 场景并打印操作次数（~2.5 s）
python perf_probe.py                  # L0 + 8 个 L1 探针（硬预算 58 s，实测 ~18 s）
python perf_probe.py --json out.json  # 同时保存机器可读报告
python perf_probe.py --list           # 列出探针与预算
python perf_probe.py --probe P05      # 单独跑一个探针（调试用）
python perf_probe.py --budget-scale 2 # 慢机器上临时把预算 ×2（仅调试，不改契约）
```

- **更新基线（只降不升）**：优化落地后用 `python perf_probe.py --level L0 --init-contracts` 重新生成 `perf/contracts.json`；`--init-contracts` 缺文件时只能显式初始化；已有契约时不得删除任何旧计数键或抬高上限。提交时把 `perf/contracts.json` 与 `perf/baseline.json` 一并提交。
- **新增契约**：在 `engine/*` 的架构关键点加 `perf.inc('名字')`，在 `perf_probe.py` 的 `COUNTER_KEYS`/`ZERO_CEILINGS`/`TARGETS` 登记，并在 `test_perf_contract.py` 加一条故障注入（先证明它能红）。
- **回归套件**：`python run_tests.py` 已包含 `test_perf_contract.py`（位于默认离线套件第一项）。L2 全量课程仍由 `python run_tests.py --full` 负责。

---

## 6. 本轮实测记录（2026-12-22，云主机 4 核 / 7 GB / llvmpipe Mesa 23.2.1）

- `test_perf_contract.py`：8 项测试全部通过，~5.5 s；五类故障注入全部被对应契约抓到。
- `perf_probe.py` 整轮：L0 2.5 s + L1 ~15 s = ~18 s（上限 58 s）。
- 视觉回归：对同一合成夹具渲染 19 张帧（含片头、片尾、逐步时间点、BEVEL 放大镜帧），改动前后 `cut.shot/hero` 像素字节 SHA-256 **完全一致**。
- 本轮只做测量/插桩与测试架构，**未实施优化**；下一轮优化的确定性入口来自 L0 的债与 L1 数据：`page.verify_shot`（删空转）、`hero_frame` 的 `film.data=2/帧`、`camera_only` 的每帧重复上传与材质 uniform 重写、`history.scan_steps` 改 bisect、密集叠加层回读路径（P07 42 ms）、`matbuf` 容量上限。

## 7. 未解决风险与限制

1. **L1 绝对耗时依赖机器**：上面所有毫秒数只用于同一台机器上的前后对比；换机/换驱动需要重新标定。斜率尚未设硬门禁（首轮只记录），后续可按多机数据加"扣除固定成本后 α 上限"。
2. **计数器依赖插桩点**：如果未来有人在未插桩的新热路径里做重复上传/重复解析，L0 不会自动看到；新增渲染路径时必须同步加 `perf.inc` 并补故障注入测试。
3. **P08 墙钟有噪声**：单次子进程导入时间受共享 4 核 CPU 影响（本轮 n=8/12 的墙钟接近）；因此 P08 同时输出确定性的 `history.scan_steps` 计数与 ops 斜率作为主证据。
4. **夹具是合成数据**：文案长度、真实课程步数（skirt 76 步 / bow 78 步）比夹具大一个数量级；L1 的 P08 已验证超线性，但全课程量级仍由 L2/L1 手动探针跟踪。
5. **浏览器跟练页（viewer.js/assist.js/present）未纳入本套契约**：本轮显微镜覆盖离线构建/渲染管线；跟练页的 `viewport.load` 重建 bins、`assist.occluded` 的 O(E·(V+F))、`present()` 线性扫描是已知热点，需要 Playwright 侧的操作计数探针（另开一轮，避免与当前 L0/L1 混层）。
6. **`matbuf` 1 MB 预留**：单物体超过 ≈20,833 面会在 `gpu.render` 抛 `out of range`；这既是探针 P05 的封顶原因，也是真实课程扩展网格时的稳定性风险。
7. **并发构建/探测**：同一台 4 核 VM 上若同时有 Blender 构建或另一个会话在跑全量渲染，L1 墙钟会互相拖慢；基准数据必须注明是否并发（本轮为独占）。
8. **未覆盖的分支**：`engine/share.py` 的可选 `--share` 编码（GIF/WebP 与竖屏短片，实测数分钟量级）以及 ffmpeg 编解码耗时、浏览器跟练页运行时均不在本轮 L0/L1 内；它们仍属于 L2/后续专项。P07 用的是按真实 skirt 最大快照规模（16,896 面 / 50,688 行）生成的合成波浪网格，而不是重新触发 Blender 导出；真实 skirt 的 `mesh.json` 体量（145 MB、77 个快照、5,717 帧）已在本轮初探中单独核实。
## 8. 真实裙课：构建速度和改稿反馈

以下是 2026-12-22 记录的另一组 Linux Blender 4.3.2 / llvmpipe 实跑，不与上面的合成探针耗时混算。

| 对照 | 结果 | 边界 |
| --- | --- | --- |
| 76 步同节奏整课，1440×810、7,205 帧 | 完整构建 18 分 13 秒 → 9 分 34 秒 | 同机实跑；只比较构建，不含另行打包，也不外推到硬件 GPU |
| 含更新节奏的 [7858ad8](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/commit/7858ad88af8555b62e2ba18cef8892fea7f75b66) | 构建 9 分 31 秒，产物 5,717 帧 | 帧数不同，不用来计算等画幅、等帧数的优化收益 |
| [b65a4b1](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/commit/b65a4b115a7ea0be6f7014d4a96334291d891533) 的三张指定帧 | 首次约 64 秒，同一快照命中约 5.3 秒 | 两次原始 RGB 一致；衡量的是改稿反馈，不是整课提速 |

在独立工作目录、同一 Blender 和 GL 后端下复测。第一次 `frames` 会准备并校验草稿快照，第二次用相同帧号复用；报告位于 `build/skirt/draft-frames/` 下本次出图目录的 `frames.json`。比较完整构建时，先固定课程步数、分辨率、帧数与选区内容，再比较各阶段日志。

```sh
python studio.py frames skirt --frame 30 3000 5675
python studio.py frames skirt --frame 30 3000 5675
python studio.py build skirt
```

指定帧使用 [README 的草稿入口](../README.md#构建与打包课程)，不替代正式构建验收。播放节奏、时间轴改动和分享素材体积见 [课程节奏与成片记录](COURSE-PACING.md)。
