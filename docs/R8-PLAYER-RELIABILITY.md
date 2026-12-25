# R8 播放器确定性与发布可靠性专项

本文件是 R8 专项的交接与复现说明。目标不是“补一个漏掉的加载入口”，而是让在线拆包跟练播放器在任何网络状态下都遵守一条不可违反的契约：

> 同一时刻显示的几何、选区、相机、操作提示必须属于同一个经过验证的帧；缺资源时明确等待或失败，禁止冒充“同步 3D”。若几何连续 3 次重试仍失败，视频继续播放、3D 停在最后一个已验证帧并显示“3D 未同步”，几何到达后自动对齐——降级只改变“要不要停视频”，不放松帧提交。

## 1. 改了什么

| 文件 | 改动 |
| --- | --- |
| `engine/playback.js` | R8 确定性播放状态机：`present(f)` 在几何块未就绪时不再提交帧（不改 canvas/步骤 HUD/相机），暂停视频并显示 `#chunkWait` 覆盖层；块加载成功后原子重绘并按需自动续播。新增请求超时（默认 8s，可被 `chunk_policy.timeout_ms` 覆盖）、退避自动重试（600ms / 1.2s / 2.5s / 5s；两次 503 的恢复由 5.17s 降到 2.49s，见 §4 的 `transient_503_then_200`）、手动重试按钮、失败载荷清理（防止坏 payload 污染重试）、连续失败后的“3D 未同步”降级（3 次失败后视频继续、3D 停在最后验证帧，见 §4 的 `persistent_offline_keeps_video_running`）、预取失败退避（块坏掉时预取不再按帧重复请求，把一次拦截的 154 次请求降到 7 次）、块版本校验、真实卸载 `__chunkUnload`（清帧槽/track/共享 piece 引用并调用 `viewer.dropGeometryCache()`）。移除了 `go/seekMove` 的异步等待包装：任何迟到的旧请求只更新 `loaded`，不会再覆盖当前播放头；`__chunkHook={ready,wait,committed}` 是唯一提交入口。 |
| `engine/viewer.js` | 新增 `dropGeometryCache()` / `window.__viewerDropGeometryCache`，在卸载几何块时同步清理 GPU buffer 与场记缓存。 |
| `engine/lesson_chunks.py` | `CHUNK_SCHEMA=2`；`plan_chunks(..., strategy=None/A/B/C/auto)`：A 单块全量内嵌、B 按章节切块、C 帧驱动分块；`auto` 按体积自动选（见 §3）。新增 `chunk_policy.id = sha256(chunk payloads + steps)[:12]`（12 位版本指纹）与 `timeout_ms/retry_ms/single_max_bytes/chapter_max_bytes`；`chunk_js(..., policy_id)` 输出 `{id, payload}` 包装供播放器拒绝跨版本块。 |
| `engine/viewer_shell.py` | split 播放器接受 schema 1/2；新增 `chunkManifestProblem(d)` 校验 schema2 清单连续性、覆盖全部步骤、仅 chunk0 可内嵌、外部块必须有 `file`、`chunk_policy.kind==='r7-progressive'` 且有 `id`。旧缓存播放器只认 schema 1，遇到新数据会显式显示 `#viewerError`，不再静默播放错几何。 |
| `engine/viewer_split.py` | `validate_lesson_data` 接受 schema 1/2；schema2 走 `_validate_chunk_manifest` 同等校验。 |
| `scripts/site_build.py` | 构建改用 `plan_chunks(..., strategy="auto")`；外部块文件名改为不可变内容寻址 `practice/<cid>/chunks/<cid>-<policy_id>-chunk-<N>.js`，防止跨版本分块混用；构建报告记录 `strategy/policy_id`。 |
| `tests/test_lesson_chunks.py` | 新增 A/B/C/auto 阈值、schema2、`policy_id`、`chunk_js` 包装单测。 |
| `tests/test_chunk_playback_sync.py` | 7→10 项 R8 契约断言（原子提交、等待/错误标签、pending 完成刷新、超时释放、无旧异步跳转、真实卸载、schema/清单校验、失败载荷清理+手动重试）。 |
| `tests/test_viewer_split.py` | 更新 schema 兼容与 `chunkManifestProblem` 断言。 |
| `tools/site_browser_common.py` | 新增本地 HTTP Range 静态服务器 `start_range_server()`，供视频 seek 与夹具门禁使用。 |
| `tools/r8_site_fixture.py` | 新增离线夹具构建 CLI：复用 `viewer_split → lesson_chunks → lesson_data/chunk JS` 真实管线，按 `--strategy A/B/C/auto` 生成可测站点。 |
| `tools/r8_player_gate.py` | 新增真实 Chromium 13 场景故障注入门禁（见 §4）。 |
| `tools/r8_strategy_bench.py` | 新增 A/B/C 三路实测脚本（首屏、跳转延迟、字节、JS 堆）。 |
| `tools/r8_video_track_audit.py` | 新增视频切点 vs track 步骤边界独立审计脚本。 |
| `tools/r8_release_verify.py` | 新增线上四阶段验收脚本（部署指纹/SHA/HTTP + 线上无点击连续播放截图与离线同帧基准比对）。 |

## 2. 原来的五个隐患如何被关闭

| 原风险 | 现在行为 | 真实浏览器门禁场景 |
| --- | --- | --- |
| 预取中的块直接返回，不注册当前等待刷新 | `__chunkRequestCurrent()` 对 `pending` 也挂 `.then(onReady,onFailed)`；预取完成若用户已暂停在需要的帧，`__onChunkReady` 会刷新提交 | `paused_prefetch_completion_refresh` |
| `go()` 异步等待后直接跳转，旧请求覆盖新请求 | 取消异步跳转，由 `present(f)` 只根据最新播放头驱动；迟到结果只增加 `loaded` | `out_of_order_rapid_navigation`、`rapid_scrub_last_operation_wins` |
| 缺块仍更新“同步 3D” | `present()` 先查 `__chunkHook.ready(f)`，缺块直接返回并调用 `wait(f)`；覆盖层把状态标签改为“等待几何/几何加载失败” | `persistent_offline_then_manual_retry`、`hanging_request_timeout`、`corrupt_chunk_rejected_and_retry`、`mobile_viewport` |
| 请求无超时、异常未统一捕获 | `__loadChunk` 统一 `timer`（默认 8s）、`script.onerror`、`decode/merge` 异常走同一 `finishFail`，清 pending、记录 failures、保留错误原因并自动重试 | `hanging_request_timeout`、`transient_503_then_200`、`corrupt_chunk_rejected_and_retry` |
| LRU 只删 cache 记录，几何仍常驻 | `__chunkUnload` 清非末帧帧槽、按步骤过滤 track、释放 piece 引用并调用 `viewer.dropGeometryCache()` 清 GPU 缓存；原始 `window.MOTION_LESSON_CHUNKS[i]` 在合并/失败后都删除 | `long_playback_memory_budget`（实测 8 次驱逐，峰值外部块 4，JS 堆峰值 42.4MB） |

## 3. A/B/C 三路实测与自动策略

本地 Chromium 实测（`tools/r8_strategy_bench.py`，证据 `docs/media/evidence/r8-strategy-ab.json`）。本机回环没有带宽限制，因此重点看**传输字节**与跳转稳定性；load 时间含约 3s 的浏览器/视频启动底噪，不代表线上网络首屏。

| 课程（55/49/38 步） | 策略 | 块数 | 首帧就绪字节 | 跳转 5/4/3 次后累计字节 | 跳转平均耗时 | JS 堆 | 页错误 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| mug（全量 ~8.8MB） | A 单块 | 1 | 7.77 MB | 7.77 MB | 368 ms | 36.6 MB | 0 |
| mug | B 章节 | 5 | 1.38 MB | 7.29 MB | 460 ms | 28.1 MB | 0 |
| mug | C 分块 | 13 | 1.01 MB | 8.10 MB | 480 ms | 29.8 MB | 0 |
| tshirt-d（~2.0MB） | A 单块 | 1 | 2.16 MB | 2.16 MB | 330 ms | 11.7 MB | 0 |
| tshirt-d | B 章节 | 6 | 0.48 MB | 2.06 MB | 327 ms | 10.0 MB | 0 |
| tshirt-d | C 分块 | 12 | 0.42 MB | 1.73 MB | 411 ms | 8.6 MB | 0 |
| chair（~0.21MB） | A 单块 | 1 | 0.12 MB | 0.12 MB | 280 ms | 5.0 MB | 0 |
| chair | B 章节 | 10 | 0.05 MB | 0.12 MB | 344 ms | 4.6 MB | 0 |
| chair | C 分块 | 7 | 0.05 MB | 0.14 MB | 343 ms | 4.8 MB | 0 |

结论与 `auto` 策略（实现于 `lesson_chunks.plan_chunks`）：

- 小课程（全量 geometry ≤ **1.5 MB**，如 chair）：A 单块最简单，首屏 0.12MB 且没有异步复杂度；选 `single`。
- 中型课程（1.5–6 MB 且多章节，如 tshirt-d）：B 把首屏从 2.16MB 降到 0.48MB，累计字节与 A 基本持平，跳转不慢；选 `chapter`。
- 大型课程（>6 MB，如 mug）：C 首屏 1.01MB，比 A 少 87%，比 B 少 27%；选 `chunked`。
- 以上阈值（`DEFAULT_SINGLE_MAX_BYTES=1_500_000`、`DEFAULT_CHAPTER_MAX_BYTES=6_000_000`）来自本次实测，改动前请先重跑 `tools/r8_strategy_bench.py`。

## 4. 真实 Chromium 门禁（14/14 通过）

证据：`docs/media/evidence/r8-player-gate.json`，截图目录 `docs/media/evidence/r8-player-gate/`（20 张）。

| 场景 | 注入方式 | 结果 / 关键指标 |
| --- | --- | --- |
| `normal_continuous` | 正常网络连续播放到 mug 第 29 步、tshirt 第 8 步；rVFC 实际呈帧 vs 3D 提交帧逐 35ms 比对 | 通过；mug waits=1/wait_ms=56ms；全程 0 次帧错配 |
| `random_latency_100_3000ms` | chunk 请求随机延迟 0.1–3s | 通过；延迟 2544/507ms，等待 1425ms 后同步 |
| `transient_503_then_200` | 前两次 chunk 返回 503 | 通过；errors=2、retries=2，自动恢复至 29/55；场景耗时 3.8s（退避改为 600ms/1.2s 前为 7.6s） |
| `persistent_offline_then_manual_retry` | 持续断网，显示错误+重试；恢复网络后点 `#chunkRetry` | 通过；等待期间错误覆盖层明确，恢复后 29/55 |
| `persistent_offline_keeps_video_running` | mug 第 24 步起播，chunk4 永久失败（连试 3 次） | 通过；71.14s 暂停、71.5s 降级为“3D 未同步”并继续播放到 72.5s+，3D 帧冻结在 2133（24/55），放行并点重试后 0.4s 内回到“同步 3D”、推进到 25/55；期间 chunk4 请求 7 次（修复预取前为 154 次） |
| `hanging_request_timeout` | chunk 请求永久挂起 | 通过；8s 超时触发 1 次，pending 释放并自动重试成功 |
| `out_of_order_rapid_navigation` | 点 19 步（慢 chunk3 挂起）后立刻点 7 步（chunk1 快），再放行 chunk3 | 通过；progress 保持 07/55，帧 572 未被旧请求覆盖 |
| `rapid_scrub_last_operation_wins` | 连续 9 次原生 seek，最后到第 34 步 | 通过；最终 progress 34/55，frame 2974（期望 2975，±1） |
| `paused_prefetch_completion_refresh` | 暂停时预取 chunk2 挂起，原生 seek 到第 13 步，再放行 | 通过；等待期间不推进帧，放行后暂停状态保持、frame 573→1066、obj 目标轮廓 |
| `old_cached_player_rejects_schema2` | 拦截 player.js 返回 c96703b 旧播放器 | 通过；显示不兼容错误，chunk 请求 0 次，未启动播放 |
| `corrupt_manifest_rejected` | 篡改 manifest chunk steps=[0,999] | 通过；显示“课程分块清单与步骤不一致”，无 chunk 请求 |
| `corrupt_chunk_rejected_and_retry` | chunk1 返回错误 policy id 的坏包装，再放行好块并点重试 | 通过；显示版本不匹配、帧不前进，点重试后恢复 07/55 |
| `long_playback_memory_budget` | mug 全片 12 倍速连续播放 | 通过；12 块加载、8 次真实驱逐、峰值外部块 4、结束常驻帧 10、JS 堆峰值 42.4MB、0 错误 |
| `mobile_viewport` | 390×844 / 移动 UA，chunk4 挂起 | 通过；无横向溢出，等待覆盖层可见，放行后 29/55 |

R8 交付指标对应：错误同步画面 0、异步旧请求覆盖 0、永久 pending 0、跨版本资源混用 0、人工强刷作为恢复手段 0（所有失败路径均自动重试或提供显式重试按钮）；等待时间/内存峰值见上表。以上均来自实际 Chromium 网络拦截与画面状态采样，不是源码字符串断言。

## 5. 视频与 track 的独立验收

`tools/r8_video_track_audit.py`，证据 `docs/media/evidence/r8-video-track-offset.json`：

- track 姿态边界与作者标注步骤起点：mug 55 步、tshirt-d 49 步、chair 38 步全部 **0 帧差**（track 首个姿态帧 == `round(step.at*fps)`）。
- 视频画面差异峰值（强切点 `peak_diff>10`）相对作者时间点：mug 7 个强切点中 4 个滞后 **7 帧**、3 个 0 帧；chair 4 个强切点中 2 个滞后 **10 帧**、2 个 0 帧；tshirt-d 7 个强切点全部 0 帧。
- 因此线上曾感知的“约 10 帧不同步”主要来自**录屏视频画面切点相对步骤标注滞后 0–10 帧**，不是播放器几何/track 错位；R8 播放器保证的是“3D 提交帧 == 视频 rVFC 实际呈帧”。本次未改课程视频/标注；如需画面级完全齐平，应在后续课程重新编码时按上述偏移校正切点。

## 6. 四阶段发布验收

1. **构建正确**：本地夹具构建 3 门课程（mug/chunked/13 块、tshirt-d/chapter/6 块、chair/single/1 块）全部通过 schema2 清单校验；相关单测 35 passed；`run_tests.py --fast` 共 **981 项测试全部 PASS**（254.5s，E8 修正旧静态断言后复跑，日志：unit tests: PASS）。
2. **本地浏览器正确**：§4 的 13 场景门禁全部通过（`docs/media/evidence/r8-player-gate.json`）。
3. **线上部署正确**：`tools/r8_release_verify.py` 检查线上 `practice/<cid>/index.html` 引用指纹 == 本地指纹、`lesson.data.js` 与所有外部 chunk 的 SHA-256 与本地构建一致、HTTP 200。
4. **线上用户体验正确**：同一脚本新开浏览器不点击任何步骤按钮，从 0 连续播放到 mug 第 29 步，暂停截图 canvas，与离线夹具在相同 `dataset.frame` 的基准截图逐像素比较。

> 第 3/4 阶段结果已写入 `docs/media/evidence/r8-release-verify.json`（见 §9）。

## 7. 复现命令（明天照抄即可）

```bash
cd /home/user/motion-studio

# 0) 依赖：Python 3.12 + playwright + chromium + Pillow + opencv-python；资产在下列本地目录
#    /tmp/mugrel/offline（mug V1）、/tmp/tshirtrel（tshirt-d V3）、release-assets/course-chair-V2

# 1) 单测（快速）
python3 -m pytest tests/test_lesson_chunks.py tests/test_viewer_split.py \
  tests/test_site_practice.py tests/test_chunk_playback_sync.py -q

# 2) 构建本地夹具站点（约 10 秒；输出 /tmp/r8/site，策略 auto）
python3 tools/r8_site_fixture.py --out /tmp/r8/site \
  --course mug=V1=/tmp/mugrel/offline \
  --course tshirt-d=V3=/tmp/tshirtrel \
  --course chair=V2=release-assets/course-chair-V2

# 3) 真实浏览器故障门禁（约 2.5 分钟，14 场景）
python3 tools/r8_player_gate.py --site /tmp/r8/site \
  --out docs/media/evidence/r8-player-gate.json \
  --shots docs/media/evidence/r8-player-gate

# 4) A/B/C 策略实测（约 1–2 分钟）
python3 tools/r8_strategy_bench.py --work /tmp/r8-strategy \
  --out docs/media/evidence/r8-strategy-ab.json

# 5) 视频 vs track 独立审计
python3 tools/r8_video_track_audit.py --site /tmp/r8/site \
  --out docs/media/evidence/r8-video-track-offset.json

# 6) 线上四阶段验收（需 Pages 已部署本提交）
python3 tools/r8_release_verify.py \
  --base https://eghrhegpe.github.io/Blender-Ai-Motion-Studio \
  --site /tmp/r8/site \
  --out docs/media/evidence/r8-release-verify.json \
  --shots docs/media/evidence/r8-release-verify

# 7) 完整快速套件
python3 run_tests.py --fast
```

## 8. 已知风险与边界

- **Pages 本身偶发 503**：部署验证脚本已带重试与轮询；不要把一次 503 误判成代码回归。
- **本地回环基准不代表线上带宽**：A/B/C 的“首屏字节”是确定性的，延迟优势在真实慢网下会更明显；建议上线后观察真实用户等待。
- **practice 模式不驱逐块**：`__chunkEvict` 在练习工作台模式下跳过卸载，因为工作台会同步读取任意帧；观察模式下缓存上限 4 个外部块。若未来课程在练习模式常驻大课程，需要单独评估内存预算。
- **视频画面切点 0–10 帧滞后**：见 §5，这是课程视频/标注层问题，本次只做量化验收，未重新编码视频。
- **未测试浏览器**：本次门禁为 Chromium（桌面 + 移动仿真），Safari/Firefox 的 `requestVideoFrameCallback` 差异尚未实测。
- **旧缓存播放器**：新 schema2 数据遇到旧 player.js 会显示不兼容错误，用户需刷新一次页面获取新指纹播放器；这是有意的 fail-closed 行为，但首次强刷体验仍需在发布说明中提醒。

## 9. 上线验收结果

推送到 `origin/master`（commit `e84d1bf`，基于 `7ffece7`）后 Pages 构建部署，线上 `practice/mug/index.html` 指纹更新为 **`7cf872a3a1a9`**（旧缓存指纹 `9b77ea3a2ff8`）。`tools/r8_release_verify.py` 结果（证据 `docs/media/evidence/r8-release-verify.json`）：

- **阶段 3 部署校验通过**：mug / tshirt-d / chair 三门课程 `index.html` 引用的 player 指纹均为 `7cf872a3a1a9`；`_viewer/7cf872a3a1a9/player.js` HTTP 200；`lesson.data.js` 与本地确定性构建逐字节 SHA-256 一致；外部 chunk 逐一校验（mug 12 个、tshirt-d 5 个、chair 0 个）全部 HTTP 200 且 SHA-256 一致；manifest 的 schema=2 与 `policy_id` 一致（mug `0d18c29267b7`）。
- **阶段 4 线上体验通过**：新开 Chromium 上下文打开线上 mug 页面，**不点击任何步骤按钮**，从 `currentTime=0` 连续播放（6× 速度，仅用于缩短验收等待）到第 29 步，出现 `29 / 55`、`同步 3D`、`马克杯　·　操作区域`，无等待覆盖层；暂停时 `dataset.frame=2477`，`loaded=[0,2,3,4,5]`，5 次 chunk 请求全 200，0 页面错误、0 超时/重试，等待统计 `waits=0`。离线夹具按同一 `frame=2477` 渲染基准截图，两张 3D canvas 图像（470×396）逐像素比较：`mean_abs_diff=0.0`、`changed_pixel_ratio=0.0`。
- 截图证据：`docs/media/evidence/r8-release-verify/online-mug-step29-full.png`、`online-mug-step29-canvas.png`、`offline-mug-step29-full.png`、`offline-mug-step29-canvas.png`。

### 仍未解决 / 需知晓

- 课程视频强切点相对步骤标注存在 0–10 帧滞后（§5），属于视频/标注层而非播放器提交层；若用户要求视频画面切点与 3D 完全齐平，需要后续重编码课程。
- 首次从旧版本升级时，浏览器若仍缓存旧 `player.js`（只认 schema1），会看到“播放器与课程数据不兼容”错误并提示刷新；刷新一次后进入新指纹即正常。