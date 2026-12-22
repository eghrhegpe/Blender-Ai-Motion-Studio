# 性能显微镜（Performance Microscope）

[项目首页](../README.md) · [架构边界](ARCHITECTURE.md) · [课程节奏](COURSE-PACING.md) · [性能日志](PERFORMANCE-LOG.md) · [Overlap 实验](OVERLAP-EXPERIMENT.md) · [拓扑原语交接](TOPOLOGY_OPS_HANDOFF.md) · [云主机交接](CLOUD_DEV.md) · [素材出处](SOURCES.md) · [课程工作流](../.agents/skills/motion-studio-course/SKILL.md)

> 本页只保留**当前契约、计数器、运行方式与未解决风险**；设计动机、多轮优化史与裙课实测记录已迁到 [性能日志](PERFORMANCE-LOG.md)。

> 本文中的毫秒/秒数是 2026-12-22 云主机（4 核 Linux / 7 GB / llvmpipe）快照，只用于同一台机器上的前后对比。当前数值以 `python perf/perf_probe.py --json` 的输出和 `perf/baseline.json` 为准；回归门禁以 `perf/contracts.json` 的确定性操作次数为准。

这是一套**专门放大架构缺陷的性能测试**，不是缩小版的完整课程测试。
它由三层组成：

| 层级 | 回答的问题 | 耗时 | 何时跑 | 入口 |
| --- | --- | --- | --- | --- |
| **L0 架构契约** | 有没有重复上传、重复绘制、重复加载、全量历史扫描、重复解析快照？ | ~2.5 s（预算 8 s） | 每次默认跑（审计项，不阻断；`--strict-perf`/`--strict` 才阻断） | `python tests/test_perf_contract.py` / `python perf/perf_probe.py --level L0` |
| **L1 性能探针** | 时间花在像素、几何、镜头、分辨率、叠加层还是步数上？斜率是否异常？ | ~15 s（8 个探针硬预算合计 50 s） | 渲染相关改动 | `python perf/perf_probe.py --level L1` |
| **L2 真实课程** | 正式课程能否完整构建、画面/视频是否一致？ | 数分钟 | 发布前 | `python run_tests.py --full`（原有 `tests/test_lessons.py`） |

L0 + L1 的硬预算上限合计 **58 s**（≤ 60 s 上限），常规机器上整轮约 **18 s**。
不要让 L2 承担 L0/L1 的职责。缺失契约、缺失计数或子进程失败不是 L0 通过。单项和整组 L1 都受探针预算约束；已测的墙钟数值不设硬上限门禁，但请求的探针超时、失败或缺结果时，报告保留其状态并以非零退出。

---

## 1. 文件与计数器

| 文件 | 作用 |
| --- | --- |
| `engine/perf.py` | 进程内计数器 `inc/get/snapshot/reset` + `timer`；每次事件就是一次 dict 自增，常驻开启。 |
| `engine/gpu.py`、`engine/film.py`、`engine/cut.py`、`engine/typeface.py`、`engine/lesson_ir.py`、`engine/page.py` | 计数器插桩；第二轮在相同文件内落地零视觉变化优化（见[性能日志](PERFORMANCE-LOG.md)）。第一轮夹具 19 帧像素 SHA-256 与改动前逐字节一致；第二轮 cup 23 张样张、`.camera-track.npy` 与 page 产物亦逐字节一致。 |
| `engine/playback.js`、`engine/assist.js`、`engine/viewer.js` | 跟练页运行时：二分查找替代线性扫描、遮挡测试复用投影点列、静态场景层预编译与 scratch 复用；`viewport.stats` 暴露浏览器操作计数（Node/浏览器内等价性已验证）。 |
| `studio.py` | 阶段编排：`check`/`cut samples`/`page` 通过 `run_track(..., "write"/"read")` 共享同一份相机轨迹；建模前按需解析课程路径和 Blender 路径。 |
| `engine/toolchain.py`、`engine/mesh_ops.py` | 惰性 Blender 安装位置查找；共享包围盒的选择器查找（见[性能日志](PERFORMANCE-LOG.md)）。 |
| `perf/perf_probe.py` | 统一入口：合成夹具生成、L0 场景、L1 八个探针、硬超时子进程、报告输出、契约初始化。L0 各场景开始前调用 `gpu.reset_upload_cache()` 保证冷测；`--init-contracts` 对已达成的整数 target 自动收紧 ceiling。 |
| `perf/contracts.json` | L0 确定性上限（ratchet 地板）+ 架构目标；由 `--init-contracts` 从实测生成。 |
| `perf/baseline.json` | 第二轮优化后标定（云主机 4 核 llvmpipe，独占无并发）的完整机器可读报告。 |
| `tests/test_perf_contract.py` | L0 契约校验 + **五类故障注入 TDD** + page 阶段空转测试 + 预算上限检查，共 9 项（默认回归套件已包含，实测 ~8 s）。 |
| `tests/test_viewer_keyboard.py` | Playwright 浏览器回归：键盘归属、同姿态零上传、静态场景层复用操作计数（`builds/sceneBuilds/sceneHits/uploads`）与盲选投影等价。 |

主要计数器：`gpu.render`、`gpu.mesh_upload`、`gpu.mat_upload`、`gpu.material_data`、`gpu.fullscreen_draw`、`gpu.readback`、`gpu.overlay`、`gpu.overlay_readback`、`font.load`（仅 lru 未命中时计数）、`snapshot.file_parse`、`film.data/frame/magnifier/cage`、`cut.shot/hero`、`history.scan_steps`、`ir.sample`、`page.verify_shot`。

> 上传缓存的边界：`engine/gpu.py` 的 `_mesh_payload/_mat_payload/_palette_payload` 通过字节比较跳过相同 payload 的 `buf.write`/`matbuf.write`/`mats.write`，并在进程内仅保留最后一份 payload 字节；`reset_upload_cache()` 清空（L0 探针每个场景开头调用，保证仍能测到冷上传）。draw 调用不跳过。

---

## 2. L0 契约（确定性，机器无关）

夹具 `perfblock` 是纯 Python 生成的 5 步合成课（ADD / S Z 0.3 / TAB / BEVEL / EXIT），不依赖 Blender；`perf_probe.write_fixture()` 写出 `mesh.json / topology.json / wire.json`。

| 场景 | 变量 | 保持不变 | 当前基线（ceiling，第二轮已收紧） | 架构目标（target） |
| --- | --- | --- | --- | --- |
| `static_shot`（5 帧同帧） | 无（重复请求同一帧） | 全部 | 首帧 render/upload/draw=1、`history.scan_steps=3`；**后续 4 帧 render=0、mesh_upload=0、font.load=0、film.frame=0、history.scan_steps=0** | 全部达标 |
| `static_shot.rest` | — | — | `font.load = 0`、`history.scan_steps = 0` | 0（已达标） |
| `camera_only`（5 帧转镜头） | 镜头 | 几何、分辨率、材质 | render=5，**mesh_upload=1、mat_upload=1、material_data=1** | 已达标（payload 缓存命中） |
| `distinct_frames`（5 帧不同时刻） | 时间/形变 | 步数=5 | render=5，**mesh_upload=1、mat_upload=1、material_data=1、history.scan_steps=15（3/帧）** | 上传/材质已达标；`_state` 已改 bisect |
| `hero_frame`（1 帧片头） | — | — | render=1、upload=1，**film.data=0、history.scan_steps=0** | 已达标（终态预计算） |
| `magnifier_frame`（1 帧 BEVEL 特写） | 放大镜开启 | — | render=2、upload=1、overlay=2、`film.magnifier=1`、`history.scan_steps=3`、`film.data=1` | 已达标（放大镜必要二次渲染保留，上传复用） |
| `font_warm` | — | — | 暖帧 `font.load=0` | 0（已达标） |
| `snapshot_frames`（全部帧汇总） | — | — | 帧渲染期间 `snapshot.file_parse=0`（仅导入时 1 次） | 0（已达标） |

> 契约中的 ceiling 是确定性 ratchet 地板：只允许持平或下降。优化完成后用 `python perf/perf_probe.py --level L0 --init-contracts` 收紧地板（本轮已执行：`camera_only/magnifier_frame` 的 upload/mat/material 均收紧为 1，`distinct_frames` upload/mat/material=1，`hero_frame` `film.data/history.scan_steps=0`，`static_shot` 首帧 history=3、rest history=0，`magnifier_frame.history.scan_steps=3`），**不允许无说明地抬高 ceiling**。

### 故障注入 TDD（证明哨兵真的能抓到退化）

`python tests/test_perf_contract.py` 在真实代码上注入以下五类缺陷，要求 `check_l0()` 对受影响场景报出 violation（否则测试失败）：

| 注入的缺陷 | 模拟方式 | 被哪条契约抓到 |
| --- | --- | --- |
| 强制每帧重新上传静态网格 | 同时绕过 `cut.viewport` 的 lru 缓存与 `gpu` 上传字节缓存 | `static_shot` `rest/gpu.render`、`rest/gpu.mesh_upload` |
| 强制多绘制一次全屏着色 | `gpu.render` 每帧调用两次 | `camera_only` `counters/gpu.fullscreen_draw` |
| 强制每帧扫描全部历史步骤 | 每帧额外调用 `film.data` / `film.camera` | `distinct_frames` `counters/history.scan_steps` |
| 强制重复加载字体 | 每次取字体前 `typeface.font.cache_clear()` | `static_shot` `rest/font.load` |
| 强制重复解析几何快照 | 每帧重新读取并 `json.loads(mesh.json)` | `distinct_frames` `counters/snapshot.file_parse` |

额外哨兵：`test_page_stage_skips_verify_renders` 在临时夹具上直接调用 `page.py` 阶段：默认环境要求 `page.verify_shot=0`、`gpu.render=1`；设置 `MOTION_STUDIO_VERIFY_SHOTS=1` 后要求 `page.verify_shot=5` 且 `gpu.render≥6`（证明调试开关仍会重渲染每步，但默认路径不空转）。

---

## 3. L1 探针（带硬超时，实测会超预算的探针直接记录为证据）

每个探针在独立子进程中运行，父进程按预算 `subprocess.run(timeout=budget)` 强杀；超时输出 `status: timeout` 与预算值，不等待整课构建。固定成本用 **P01 空场景** 扣除；耗时取多次采样的中位数。

| ID | 探针 | 预算 | 第三轮微调后基线（云主机 llvmpipe，独占；当前数值以 `perf/baseline.json` 为准） | 解读 |
| --- | --- | --- | --- | --- |
| P01 | 空场景 | 3 s | 用时 1.2 s；`fixed_ms = 59.9` | 固定像素/回读底噪 |
| P02 | 静止立方体 | 4 s | 1.3 s；`static_ms = 104.6` | 底噪 + 几何通道 ≈ 48 ms |
| P03 | 仅字幕/面板变化（UI 合成层） | 4 s | 1.0 s；`ui_only_ms = 3.3` | 3D 缓存命中后，PIL 面板/文字成本极低（本仓库字幕/面板在 `cut.shot` 的 2D 层） |
| P04 | 仅镜头旋转（几何不变） | 5 s | 1.2 s；`camera_ms = 104.7`；counters `mesh_upload=1、mat_upload=1、material_data=1` | 5 帧仍各渲染一次（像素成本），但不再重复上传/重写材质；与 P02 差值在噪声内 |
| P05 | 网格倍增 100→2000→16000 面 | 8 s | 1.7 s；67.4 / 92.4 / 73.0 ms，floor 61.0，净增长 6.4/31.4/12.1 ms，**α≈0.15**（单样本，含噪声） | 几何光栅化成本小且亚线性；16,000 面已贴近 skirt 极端快照（16,896 面）与早期 `matbuf` 1 MB 上限（≈20,833 面） |
| P06 | 分辨率倍增 480×405→960×810→1440×1215 | 8 s | 2.0 s；35.6 / 109.0 / 224.6 ms，**α≈0.84** | 像素成本近似线性，仍是单帧大头 |
| P07 | 裙子级极端快照（50,688 行）+ 密集叠加层 | 10 s | 1.5 s；render 76.2（净 5.3 ms），`overlay_ms = 43.9` | 编辑态密集叠加层的 2× 超采样回读 + PIL 缩放仍比主渲染净成本高；本轮为保视觉未改 |
| P08 | 时间轴/步数倍增（1→4→8→12 步导入） | 8 s | 4.3 s；import 765/792/863/918 ms，净增长 0/26/98/152 ms，墙钟 α≈1.63（单次样本，多次运行会波动）；**确定性 `import_ops.film.data` = 1/1/1/1（原 214/394/634/874），`history.scan_steps` 427/787/1267/1747（原 427/3148/10136/20964），scan slope 0.557（原 1.557）** | 导入期 `fit_track` 曾每帧走完整 `data(t)` 并重复解算；现走 `surface=False` 轻量几何 + 记忆化，且跳过 fit 不需要的 min/max/blob 扫描；`film.data` 恒定 1，墙钟含子进程启动/导入底噪，**以 ops 计数为主证据** |

正交实验对应关系：A 面数→P05；B 分辨率→P06；C 步数→P08；D 帧数→P04/静态复用 + L0 `static_shot`；E 画面状态（静止/字幕/镜头）→P01/P02/P03/P04；F 放大镜→L0 `magnifier_frame` 对照 `distinct_frames`。

**适配说明（与最初设想的差异）**：
- 本仓库没有独立 GPU 实时循环；`film.frame` 依赖 moderngl 上下文 + PIL，不是纯 Python，所以微基准复用同一个已初始化的 `gpu` 上下文（P01/P02/P04/P05/P06/P07 都在同一 `gpu.module` 内）。
- 没有真实 GPU 时 `gl_query` 硬件计时器不可用；`gpu.readback`（`out.read`）本身是同步回读，耗时包含在每次 `gpu.render` 内，探针以此作为同步口径。
- "仅字幕变化" 在本仓库对应 `cut.shot` 的 2D 面板/文字层，用预热 `viewport` 缓存后重复 `shot` 测量（P03）。
- P05 未用 "1 万→10 万面"：`engine/gpu.py` 的 `matbuf` 预留 1,000,000 字节（每顶点 16 字节），单物体超过 ≈20,833 面会直接报 `out of range`；这曾是架构上限；保留探针在 16,000 面的历史对照，另用真实 GL 回归覆盖缓冲增长。

---

## 4. 运行方式（交接：明天怎么跑）

```sh
# 0) 无需 Blender/浏览器；任意机器默认离线可用
python tests/test_perf_contract.py          # L0 契约 + 五类故障注入 + page 空转检查，9 项 ~8 s
python perf/perf_probe.py --level L0       # 只跑 L0 场景并打印操作次数（~2.5 s）
python perf/perf_probe.py                  # L0 + 8 个 L1 探针（硬预算 58 s，实测 ~15–18 s）
python perf/perf_probe.py --json out.json  # 同时保存机器可读报告
python perf/perf_probe.py --level all --json perf/baseline.json  # 刷新完整基线（独占无并发）
python perf/perf_probe.py --list           # 列出探针与预算
python perf/perf_probe.py --probe P05      # 单独跑一个探针（调试用）
python perf/perf_probe.py --budget-scale 2 # 慢机器上临时把预算 ×2（仅调试，不改契约）

# 调试：page 阶段每步重渲染做尺寸断言（默认关闭）
MOTION_STUDIO_VERIFY_SHOTS=1 python perf/perf_probe.py --level L0
# 视觉保真抽查（Linux/bash）
python run_tests.py                   # 默认：审计项（警告不阻断）+ 核心门禁（失败即停）；--strict 升级审计项
python tests/test_viewer_keyboard.py build/cup/preview/output/cup/index.html  # 跟练页键盘回归（需先构建）
```

- **更新基线（只降不升）**：优化落地后用 `python perf/perf_probe.py --level L0 --init-contracts` 重新生成 `perf/contracts.json`（本轮还会把已达成的整数 target 自动写为 ceiling；缺文件时只能显式初始化；已有契约时不得删除任何旧计数键或抬高上限）。提交时把 `perf/contracts.json` 与 `perf/baseline.json` 一并提交。
- **新增契约**：在 `engine/*` 的架构关键点加 `perf.inc('名字')`，在 `perf/perf_probe.py` 的 `COUNTER_KEYS`/`ZERO_CEILINGS`/`TARGETS` 登记，并在 `tests/test_perf_contract.py` 加一条故障注入（先证明它能红）。
- **回归套件**：`python run_tests.py` 把 `tests/test_perf_contract.py` 与 `test_perf_verdict` 列为审计项（默认运行、失败只出 `WARN`；加 `--strict-perf` 或 `--strict` 才当门禁）。`tests/test_share.py` 与 `tests/test_bow_transfer.py` 属于按需套件（`--share` / `--research`），`--all` 用于发布前全开并升级审计项。L2 全量课程仍由 `python run_tests.py --full` 负责。`tests/test_native_replay.py` 的 skirt same-version 偶发求值网格漂移是上游已知问题（已在未修改提交上复现），不属性能改动引入；使用 `--keep-going` 可继续运行已选套件，也可按需单测：`python tests/test_edits.py`、`python tests/test_bow_intent.py`、`python tests/test_bow_transfer.py`、`python tests/test_course.py`、`python tests/test_share.py`、`python tests/test_camera_track.py`、`python tests/test_studio_timing.py`、`python tests/test_frame_preview.py`。

---

## 5. 整课帧依赖与颜色复用

先对真实导出快照运行完整轨迹的只读普查（不进行 GL 绘制，保留课程采样、已有 viewport/transition 缓存和 2D 合成；因此只有依赖计数，不是实际像素或耗时证据）：

```sh
python perf/bench_render_dependency.py path/to/cup/cup.json --json build/cup-dependency.json
# 有已验证同一冻结输入的相机轨迹时才明确选择 --track read
python perf/bench_render_dependency.py path/to/skirt/skirt.json --track read --json build/skirt-dependency.json
```

三门真实课的初轮普查（Linux Blender 4.3.2 导出快照，已有缓存全部保留）：

| 课程 | 总视频帧 | 剩余 3D 着色请求 | 与上一实际请求精确相同 | 理论减少着色/读回 |
|---|---:|---:|---:|---:|
| 杯课 | 1828 | 1146 | 402 | 35.1% |
| 花器 | 3096 | 1437 | 270 | 18.8% |
| 裙课 | 5717 | 3750 | 1827 | 48.7% |

实装只记住最后一次成功的原始 RGB 读回（最大 960×810×3 = 2,332,800 B，放弃上一次时即替换）；使用实际 Float32 顶点/材质字节、ModernGL uniform 的原生 struct.pack 字节、归一化 tint/mats/blob、裁剪和 GL 资源身份作为精确键，不使用相似度、量化近邻或 hash 碰撞假设。命中仍重新绘制几何和深度，跳过昂贵的全屏着色与颜色读回，并重建一张独立 Pillow 图以供随后的选区/字幕合成。任何非有限输入、失败的 render/overlay、直接未授权复用的 GPU 调用或重置均不会沿用上次有效颜色。只保留一个已认证拥有独立、只读数组的几何 payload，避免相机/放大镜重复打包；普通可变数组及只读别名仍走每次打包路径；不新增多帧大缓存。

**不能把 RGB 命中等同整个 GL 帧可跳过。** 当前叠加层共用深度附件，ModernGL 的 [Framebuffer.depth_mask](https://moderngl.readthedocs.io/en/latest/reference/framebuffer.html) 才控制真实深度写入。独立 EGL 实验观察到现有 ctx.depth_mask 赋值没有关闭 GL_DEPTH_WRITEMASK：前方选区标记后直接复用深度会让后方本应可见的标记消失，重建深度后该标记恢复。因此本轮不改变原有叠加语义、不合入全几何 skip；回归注入这一反例以防误优化。

另一路尝试跳过主视图中最终被顶栏遮挡的色彩区域：真实杯课 86/86 固定帧像素一致，98 次 GPU 请求不变，着色像素 67,845,600→63,905,760、颜色读回 203,536,800→191,717,280 B（-5.8%），ABBA 耗时 3.966/4.628→3.963/4.377 s 的波动未证明稳定提速，暂不合入。

编码管线默认开启 `MOTION_STUDIO_ENCODER_OVERLAP=1`（设 `=0` 可退回同步写编码器）。只将已生成的不可变 RGB bytes 切给一个写线程；GL/Pillow 仍在调用线程，最多一个处理中和一个排队帧（另有当次生成帧），按序写入、失败先停止编码子进程再等待写线程并收回资源。此模式的 worker 写入时间与生产重叠，不能直接相加当作墙钟；`pipe_wait_s` 区分调用侧等待。默认依据：Goblet/Cup/Skirt 三门完整课程逐帧等价与 6 轮平衡计时全部超过 A/A 噪声，见 [OVERLAP-EXPERIMENT.md](OVERLAP-EXPERIMENT.md)。

**Encoder Overlap 持续观察点**（当前默认保持开启，但以下三点必须带入后续 CI / 发布复核）：

1. **Goblet 噪声余量**：本轮收益 5.435s 对 A/A 极差 2.979s，仅约 1.8×；Runner/FFmpeg 变化时重跑 6 轮平衡顺序，若收益 ≤ A/A 极差或连续两次回退，先设 `MOTION_STUDIO_ENCODER_OVERLAP=0` 并重测。
2. **CPU 竞争**：后台编码线程使 `frame_s` +2.1–4.1s、`child_cpu_s` +1.5–2.9s；结论不外推到低核数/高争用/自托管 Runner。复核必须同时记录 `wall_s`、`child_cpu_s`、`frame_s`、`pipe_wait_s`，用平衡交叉顺序，收益被 CPU 开销侵蚀时回退。
3. **FFmpeg 兼容性**：逐帧与容器一致结论仅覆盖 ubuntu-24.04 / FFmpeg 6.1.1-3ubuntu5 / 软件 `libx264` 当前参数；升级 FFmpeg、切硬件编码器或改参数时，必须重跑完整逐帧等价性与 6 轮计时，不能直接继承。

### 冻结原生杯课整片验证（同机串行）

基线 d9c0f93 与改进树使用上轮 Blender 4.3.2 原生回放的同一份 21 步杯课快照、同一已检查相机轨迹（SHA256 `844e505a12c4cf1dc2b7b814699b57d6aa1e1e03d33da52da649b2cc39b7`）、1440×810 / 30fps / 1828 帧、llvmpipe LLVM 19.1.7、LP_NUM_THREADS=2、OpenBLAS/OMP 单线程，固定编码与音轨。下表是 **完整成片 render.py 墙钟（含音频、编码、silent remux/发布）**，不含重新导出、校验、网页、打包；三次各一轮，不是统计置信区间：

| 方式 | 墙钟 s | 画面生产 s | RGB 字节序列化 s | 写编码器 / 主线程等候 s |
|---|---:|---:|---:|---|
| 原版同步 | 127.27 | 116.28 | 2.09 | 写入 8.06 |
| 单条精确颜色复用，同步 | 103.28 | 92.34 | 2.12 | 写入 8.09 |
| + 有界异步编码（显式开关） | 98.65 | 92.93 | 2.55 | 主线程等待 2.14；worker 写入 32.20（与生产重叠） |

三轮完整 lesson.mp4 都具有相同 SHA256（`fb882178c616030d2c4bd1e186b0ae3f32f5956f1261c71e2a9a6dde9d48ecea`），三份 silent.mp4 亦相同（`a1e8519dc9d56ce62c02cbe5f883598a37638aa51c109c52607934634aceebff`）；不是仅比较抽样截图。颜色复用本身省 23.99s（18.85%），异步在这次测试再省 4.63s（4.48%），合计约 22.49%。异步另有固定 48 帧 ABBA 对照 2.591→2.288s 中位和完全相同 RGB/H.264 输出的证据；完整课仍只有单轮，故保留可选开关，未默认开启。

完整两次改进产物都记录实际几何渲染请求 1,146、全屏着色/读回 744、精确色彩命中 402，和干普查预测一致；网格准备 309 次、免去重复准备 834 次、上传 149 次；选区层仍有 687 次 overlay 和 2,046,399,248 字节累计读回（不是内存峰值）。后续优先分析相同几何/选区/相机的 overlay 数据是否能在不改变共享深度依赖的前提下消除读回，以及有限双条 RGB 缓存对交替放大镜是否值得。

复现完整渲染对照（在相同冻结快照目录；先用旧树和新树分别运行，保存不同输出再比较）：

```sh
LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless LP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MOTION_STUDIO_GL_BACKEND=egl MOTION_STUDIO_RUN_TRACK=read MOTION_STUDIO_RENDER_STATS=1 python /path/to/engine/render.py cup.json
# 新树允许用 MOTION_STUDIO_COLOR_CACHE=0 单独关闭颜色复用，保留旧路径深度绘制和网格准备优化
# 新树实验性异步只需再设置 MOTION_STUDIO_ENCODER_OVERLAP=1
```

`silent_remux_s` 还包含向目标文件的两次发布复制，不能当作纯 remux。硬件 GPU、Windows、全部裙课/花器成片以及多轮完整 A/B 尚未做；不可把干普查的 48.7% 裙课着色次数减少外推为等比例视频提速。

正式普查工具在冻结原生杯课复跑：1,828 帧、1,146 请求、上一条精确键 402、最近两种精确键 575（理论只多 173 次着色机会，仍未实施双条缓存），其中放大镜 143 请求、最近两种键 86 命中。实际渲染计数与单条预测完全吻合。另复用 cut.py --movie-frames，在旧/新同一相机轨迹与连续样本窗上对照，花器 29/29、裙课 24/24 张完整 1440×810 PNG 编码前的 RGB SHA256 一致（包含片头及各自教程片段，非整片覆盖）；实际视频 ffprobe 再确认杯课 1828 帧、1440×810、30fps。

独立复核后增加相同裁剪命中、同尺寸异位置裁剪必未命中以及旧课程模块禁止进程内复用的测试；用户可使用 `MOTION_STUDIO_COLOR_CACHE=0` 诊断不同 GL 后端的差异。

测试收口：127 项核心单元门禁、51 项性能/编码/普查专项测试及复审新增的 5 项针对性测试通过；L0 确定性契约、8 项 L1 探针均通过，带音及静音成片实际全量解码通过。未执行所有课程的完整 Blender 重建发布。

---

## 6. 未解决风险与限制

**想再提速，先看约束能松到哪：**

| 约束 / 目标 | 可动的杠杆 | 预期与代价 |
| --- | --- | --- |
| 画面允许轻微变化 | 降低 4× 十字超采样、16-tap AO、32 blob 阴影，或 overlay 不再 2× 超采样回读（见下方限制 6） | 单帧估 30–50% 收益；必须重拍视觉基线（`test_focus/practice/transfer` 锁定帧）并显式确认 |
| 画面必须逐字节不变 | 只做重复工作去重：操作栏复用、面角投影去重、网格组件池化、静态层预编译 | 已落地，剩余空间有限；静态 VBO 分离只降浏览器上传，不降成片 |
| 想靠并行缩短单门构建 | 按帧分段多进程（`LP_NUM_THREADS=1`）+ ffmpeg 拼接；不同课程可并行（各有锁） | 单课分帧并行未实现；共享 VM 易互相抢核，需先独占实测 |
| 只改了文案/标题 | 走 `frames <id> --frame ...` 草稿入口，不跑 `build` | 首次仍需导出校验，同快照复用为秒级 |
| 只是验证没改坏 | L0 契约 + L1 探针（约 15–18 s，≤60 s 预算），不跑 `--full` | 不替代发布前完整构建与打包 |

1. **L1 绝对耗时依赖机器且受并发影响**：上面毫秒数只用于同一台机器前后对比；同一 4 核 VM 上同时跑回归/Blender 会显著拉高 P01/P07/P08 的墙钟（本轮首次基线采集与回归并发时 P08 floor 1048 ms，独占重跑为 752 ms），发布基线必须独占运行并在报告中注明。斜率尚未设硬门禁，后续可按多机数据加"扣除固定成本后 α 上限"。
2. **计数器依赖插桩点**：如果未来有人在未插桩的新热路径里做重复上传/重复解析/全量扫描，L0 不会自动看到；新增渲染路径时必须同步加 `perf.inc` 并补故障注入测试。当前 `camera`/`layout` 的 `history.scan_steps` 以过滤后列表长度近似计费，`_state` 以调用次数计费（不是实际循环迭代数），语义已在代码注明。
3. **P08 墙钟仍有噪声**：单次子进程导入时间受共享 4 核 CPU 影响；因此 P08 同时输出确定性的 `import_ops`（`film.data`、`history.scan_steps`）与 ops 斜率作为主证据。
4. **夹具是合成数据**：文案长度、真实课程步数（skirt 76 步 / bow 78 步）比夹具大一个数量级；本轮在真实 cup preview 上验证了 page 与样张一致性，但全课程（尤其 skirt）导入期绝对耗时仍未完整重跑（此前 skirt preview 曾卡在 check 导入超时，属本轮之外）。
5. **浏览器跟练页已实现静态 VBO 常驻、选区索引解耦与跨快照复用，但缓存仍未按字节限额且离线计划未编译**：静态层按静态物体 key 共享并懒上传常驻 VBO（见[性能日志](PERFORMANCE-LOG.md)），活动几何用顶点 VBO+索引缓冲，选区/反馈只改索引（选区零坐标上传，隔离/线框可 0 上传），杯课总上传字节较第四轮基线 -92.0%、合成大场景 -95.7%，188 张交互截图 0 像素差异；剩余限制：`sceneCache` 仍按 LRU=4 场景数而非字节预算、`sceneBytes` CPU 副本未释放、`pieceBytes` 是保守累计值、基础顶点缓存固定 8 项/8 MB、静态 VBO 仍是非索引展开数据、离线绘制计划预编译与 Indexed 静态层未做。
6. **视觉保真约束下未动的渲染成本**：主通道 4× 十字超采样 + 16-tap AO + 32 blob 阴影循环（占单帧 `gpu.render` 85 ms 的大头），以及编辑态 overlay 2× 超采样回读（1920×1620 RGBA 回读 28 ms + PIL resize 20 ms，P07 测得 44 ms），改动会改变逐字节/固定帧号基线（`test_focus/practice/transfer` 锁定帧号 23/24/60/61/63/10374/10386），本轮未触碰；若业务允许"画面轻微变化"，这是下一个 30–50% 单帧收益来源，需要显式确认并重拍视觉基线。
7. **未改的 hero/并行/share 分支**：`hero()` 165 帧仍逐帧完整渲染 3D 动画（渐变与文字是 2D，但 3D 相机/几何逐帧变化，仅缓存 `data(end)` 数据）；多进程渲染（需 `LP_NUM_THREADS=1` + 分帧段 + ffmpeg 拼接，且共享 VM 上易互相抢核）与 `engine/share.py --share` 并行化未实施；share 可选分支仍是 2–3 分钟量级。
8. **GPU 顶点缓冲高水位**：网格、材质和选区缓冲都按需增长，不再受固定预留值限制。缓冲在进程内不缩小，极端密网格仍受实际内存与显存限制。
9. **内存/调试开关边界**：`engine/gpu.py` 上传字节缓存与 `engine/film.py` 几何/拟合 LRU（各上限 6 份）会常驻保留最后若干份 payload/几何（约单帧网格量级）；`engine/page.py` 新增 `MOTION_STUDIO_VERIFY_SHOTS=1` 调试开关（默认关闭），仅用于人工复核每步成片尺寸。
10. **已知前置失败**：`tests/test_native_replay.py` 的 `('skirt same-version', 50)` 为上游偶发求值网格漂移（历史记录见 `ef37d75`，已在无本轮改动的提交上复现），与本轮无关但会阻断 `run_tests.py` 顺序执行后续套件，修复它属于独立问题。

### Overlay 图层依赖（不复用深度）

`python perf/bench_render_dependency.py path/to/skirt/skirt.json --track read --overlays --json build/skirt-overlay-dependency.json`
在原有整课依赖普查中增加选区输入、完整场景键、覆盖层顺序、现有裁剪读回字节数，以及默认开启单条缓存时的入场限制计数（忽略环境中的关闭开关，仍估算机会）。诊断不绘制 GL，不将候选等同实测传输或耗时。每门课独立进程；`--track read` 仅用于事先核验的同一冻结快照。

实测普查与完整成片对照见 [性能实验记录](PERFORMANCE-LOG.md#overlay-图层完整课程实验)。

三个真实轨迹均为一次场景绘制后至多一次 overlay；这是观察结果，不是任意调用者约束。更窄的深度专用键在三门课共增加一次上一条候选，不值得生产化。完整的实际执行仍保留场景深度重建与每次 overlay 绘制；仅首个 overlay 的精确匹配可以复用已裁剪、按既有 Pillow 规则缩放的不可变 RGBA 字节及偏移，合成到本次独立 RGB。后一 overlay 不能复用前一层，因为前一层可能写了共享深度。失效、异常、普通未标明内部复用的调用、不同场景、重置均不继承上一图层。保留原始点坐标精度以覆盖亚 Float32 差异导致的裁剪窗口变化。保守限制场景几何 payload 4 MiB、overlay 输入键预算 1 MiB、单条 RGBA 最大 960×810×4 = 3,110,400 B（不含运行时临时缓冲或驱动资源）。非有限或未覆盖输入走正常路径。可用 `MOTION_STUDIO_OVERLAY_CACHE=0` 禁用；与原 RGB 开关独立。

几何认证缓存使用不可写 bytes 支撑的数组视图，避免拥有数据的只读 ndarray 被重新打开写权限而使旧打包误命中；同时检查可变形状/步幅/类型元数据。仅缓存几何或动态放大镜双消费几何需要冻结副本，普通单消费者动态帧走直接打包。

### 封闭终端场景联合复用（显式可选）

默认仍为 `MOTION_STUDIO_TERMINAL_FRAME=0`。软件 EGL 上的真实冻结裙课重型场景实测有收益（整片 258.16→222.09 s，含音/静音 MP4 各自逐字节一致），小型杯课完整无编码对照反而慢；因此没有按课程、面数、GPU 或材质自动开启的规则。可以在本地显式试用，不要把它列为 CI 默认或跨设备加速承诺：

```sh
MOTION_STUDIO_TERMINAL_FRAME=1 python studio.py build skirt
```

PowerShell：`$env:MOTION_STUDIO_TERMINAL_FRAME='1'; python studio.py build skirt`，完成后设为 `'0'` 恢复默认。默认仍走 eager；封闭入口 `render_terminal` 只拥有一个完整视口（零/一条叠加），主视口和放大镜各自独立；完全精确命中时直接使用已有 RGB/RGBA，其余回退普通绘制，不持有待执行深度。`gpu.render`/`gpu.overlay` 的多层叠加仍由普通渲染提供共享深度；终端返回、重置或任何不完整的 Overlay 失败后须重新成功 render，禁止使用无有效代的深度。未验证硬件 GPU 或 Windows 性能。

`gpu.render` / `gpu.overlay` 计数是逻辑请求；`gpu.scene_depth_build`、`gpu.material_pass`、`gpu.overlay_raster` 为实际绘制工作；`gpu.terminal_frame_hit` / `gpu.terminal_overlay_hit` 为零 GL 完成及其联合叠加子集。`perf/bench_render_dependency.py --overlays` 的 `terminal_candidates_by_role` 是计划候选。`perf/bench_render_trace.py COURSE.json --json TRACE.json` 按顺序生成完整未编码 RGB 流及检查点哈希，验证六份冻结输入前后不变；输出仅新建，避免覆盖既有证据。验收详情、测试、风险与完整成片复现见 [R21 实验记录](PERFORMANCE-LOG.md)。

### 成本诊断：完整轨迹与独立宿主分段计时

`perf/bench_render_dependency.py --overlays` 可同时输出候选的展开顶点总量与可省量（几何/材质分开），不将命中次数当作性能收益。`perf/bench_render_trace.py COURSE.json --json TRACE.json` 另记录进程 CPU、上下文切换及缺页（支持的平台）与可读的 Linux cgroup 挂载根计数（不保证属于当前进程 cgroup，不能归因到本渲染器）。

专门定位调用成本时使用 `--scopes --window START:STOP`（可重复，半开区间、默认前8帧预热）。插桩保存每个作用域包含/自身时间、成功提交的顶点数与实际读回字节；与 renderer 原计数交叉校验，不额外同步 GL，不改变资源身份和生产代码。该报告**不可与无插桩完整轨迹的墙钟直接对比**，软件 GL worker、调度和 readback 等待不等同独立 GPU 时间。详见 [R22 实验记录](PERFORMANCE-LOG.md)。
