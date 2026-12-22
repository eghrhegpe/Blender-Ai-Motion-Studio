# Encoder Overlap 完整课程封闭实验（2026-12-22）

[项目首页](../README.md) · [性能显微镜](PERFORMANCE.md) · [性能日志](PERFORMANCE-LOG.md) · [发布 CI](RELEASE-CI.md)

> **历史快照（2026-12-22）**：目标：回答 `MOTION_STUDIO_ENCODER_OVERLAP=1` 能否从“有希望的实验开关”变成生产默认。当前默认值与回退开关以 [PERFORMANCE.md](PERFORMANCE.md) 为准。结论只依据三门真实完整课程的逐帧等价与平衡交叉计时，不用容器 SHA 或单次墙钟代替正确性。

## 1. 实验设计（冻结快照隔离）

独立执行两次 `studio.py build` 会在 Blender 导出阶段产生行顺序/浮点级非确定性（见 [PERFORMANCE-LOG](PERFORMANCE-LOG.md) 的既有记录），因此不能拿两次独立构建比较 overlap 的像素。实验改为：

1. 每门课执行一次 `studio.py preview <course>`，得到冻结输入（`<course>.json`、`.camera-track.npy`、`output/<course>/{mesh,topology,wire,stacks}.json`）；记录每个输入的 SHA-256。
2. 把冻结输入复制到每个 run 的独立目录，直接调用 `engine/render.py <course>.json`；路由均为 `MOTION_STUDIO_RUN_TRACK=read`、`MOTION_STUDIO_TERMINAL_FRAME=0`。
3. **正确性**：各跑一次 `MOTION_STUDIO_ENCODER_OVERLAP=0` 与 `=1`，额外打开 `MOTION_STUDIO_FRAME_HASHES` 记录送入编码器的每帧完整 RGB SHA-256，并比较原始帧序列、`cue.wav`、编码帧数、MP4 解码逐帧 RGB、音视频时间戳/时长、音频解码哈希、静音版（`silent.mp4`）无音轨且视频与 `lesson.mp4` 同帧。
4. **性能**：不开启帧哈希，平衡顺序跑 6 轮：`sync, overlap, overlap, sync, sync, overlap`（A/B/B/A/A/B，每臂 3 次），记录墙钟 `wall_s`、子进程 CPU、`frame_s`、`rgb_bytes_s`、`pipe_write_s`、`encoder_drain_s`、`silent_remux_s` 的 p50/p95，并用同一臂 3 次墙钟极差作为 A/A 环境噪声。

环境：GitHub 托管 `ubuntu-24.04`（4 核，llvmpipe LLVM 20.1.2）、Python 3.12.16、Blender 5.2.5、FFmpeg 6.1.1。代码基线 `e9068cf`。完整机器可读报告归档在 [`docs/evidence/overlap-report-50977686831.json`](evidence/overlap-report-50977686831.json)（原 CI run 50977686831 的证据分支产物）。

复现命令（本地或 CI 均先安装 ffmpeg/fonts-noto-cjk 与 Python 依赖）：

```bash
# 一次完整课程（Goblet/Cup/Skirt），6 轮计时 + 正确性
python3 scripts/verify_encoder_overlap.py cup --rounds 6 --out-dir build/overlap-experiment \
  --blender /path/to/blender-5.2.5-linux-x64/blender
# 报告：build/overlap-experiment/report.json
```

## 2. 正确性结果（全部逐帧等价）

三门课程 `equivalent` 均为 `true`，且不是“只比较文件 SHA”的间接推断：

| 课程 | 帧数 | 原始 RGB 逐帧哈希 | 解码视频逐帧 RGB | 帧数/顺序/时间戳 | 音视频时长差 | `cue.wav` | 音频解码 | 静音版无音轨且同视频帧 | 容器 SHA（仅信息） |
| --- | ---: | --- | --- | --- | ---: | --- | --- | --- | --- |
| Cup | 1828 | 全部一致 | 全部一致 | 一致 | 0.000s | 一致 | 一致 | 是 | 一致 |
| Goblet | 3096 | 全部一致 | 全部一致 | 一致 | 0.000s | 一致 | 一致 | 是 | 一致 |
| Skirt | 5717 | 全部一致 | 全部一致 | 一致 | 0.000s | 一致 | 一致 | 是 | 一致 |

- 原始 RGB trace SHA-256（sync = overlap）：
  - Cup `ccab21c98234b9d61e2cc76e2389d12c55f63cb4915babb86c9da09e3fed189c`
  - Goblet `93777b7663abd94059057bebe582a408d3c920b6d873d8169f9de873556d6bb1`
  - Skirt `d00b7d2a553208e7c1396fe95cba22e4e4be87e50940ed16fac94c1119adb596`
- 解码视频帧 trace SHA-256 同样两臂一致（Cup `d4fd03ddd7715be4c9128af5779a7f09ad95c338f0bd59e3d507e92401549cb6`、Goblet `2b9edbeb188a4b411ab2a3c8cc5bb4bb7a63b3d16978cfbd69e172832abcac69`、Skirt `06971ec6655d8af191cab794b012fab9d69d447f0841db8870f953f633642a9c`）。
- 三门的 `raw_rgb_frame_count_matches_encoded_video`、`raw_rgb_trace_sha256` 与 render stats 对账、`silent_video_matches_lesson_video` 全部为真；无丢帧、乱序、死锁或进程残留。
- 本轮连容器文件 SHA-256 也一致（例如 Cup lesson `1d9a27b4c22a17bf629ebd7ff9642427d9ebe509437a0c08a5c970199e05f4b8`），但结论不依赖该偶然性。

## 3. 性能结果（6 轮平衡交叉，3 sync vs 3 overlap）

| 课程 | Sync p50 / p95 (s) | Overlap p50 / p95 (s) | 墙钟收益 p50 | 收益比例 | Sync A/A 极差 (s) | 收益 > A/A 噪声 |
| --- | --- | --- | ---: | ---: | ---: | --- |
| Cup | 70.215 / 70.316 | 67.794 / 67.854 | 2.421s | 3.4% | 0.274 | 是（8.8×） |
| Goblet | 80.634 / 81.726 | 75.199 / 75.912 | 5.435s | 6.7% | 2.979 | 是（1.8×） |
| Skirt | 172.094 / 173.144 | 166.142 / 167.107 | 5.952s | 3.5% | 1.500 | 是（4.0×） |

原始墙钟（s）：
- Cup sync `[70.33, 70.05, 70.22]`，overlap `[67.86, 67.79, 67.76]`
- Goblet sync `[81.85, 80.63, 78.87]`，overlap `[75.20, 75.99, 73.92]`
- Skirt sync `[171.76, 173.26, 172.09]`，overlap `[166.14, 167.21, 165.17]`

分项 p50（sync → overlap）：

| 课程 | child_cpu_s | frame_s | rgb_bytes_s | pipe_write_s | encoder_drain_s | silent_remux_s |
| --- | --- | --- | --- | --- | --- | --- |
| Cup | 233.09 → 234.95 | 61.20 → 63.32 | 1.76 → 2.02 | 6.73 → 33.44 | 0.059 → 0.056 | 0.086 → 0.086 |
| Goblet | 237.43 → 238.96 | 66.06 → 68.87 | 3.29 → 3.66 | 10.03 → 37.39 | 0.052 → 0.058 | 0.092 → 0.092 |
| Skirt | 519.36 → 522.25 | 150.04 → 154.16 | 4.97 → 5.27 | 14.87 → 63.48 | 0.054 → 0.055 | 0.132 → 0.118 |

解读：overlap 的 `pipe_write_s` 大幅增加是编码写入被挪进后台后按 worker 墙钟计账，其中大部分与 `frame_s` 重叠；主线程的 `frame_s` 比 sync 多 2.1–4.1s、CPU 多 1.5–2.9s（多线程额外开销），但每门课三轮 overlap 全部低于该课全部三轮 sync，净墙钟仍下降 2.4–6.0s。

## 4. 生产决策与残余风险

对照预设门槛（全量解码逐帧一致、音频一致、无丢帧/乱序/死锁、三门课均无明显回退、收益超过 A/A 噪声）全部满足，因此将 `engine/render.py` 的 overlap 改为**默认开启**；设置 `MOTION_STUDIO_ENCODER_OVERLAP=0` 可随时退回同步写编码器。等价性验证脚本保留 `MOTION_STUDIO_ENCODER_OVERLAP=0/1` 显式覆盖，不受默认值影响。

残余风险与边界：

- 仅覆盖上述三门课程与当前离线 llvmpipe/托管 ubuntu-24.04 组合；新增课程首次发布时建议保留等价性冒烟，硬件编码器/不同 FFmpeg 版本不在本轮结论内。
- 本轮没有改动编码器实现本身；死锁/异常路径仍依赖既有单测与失败先停写线程的逻辑。

### 必须持续保留的三个观察点（不阻塞当前默认启用）

| 观察点 | 为什么保留 | 后续 CI / 复核方式 | 触发回退或重测 |
| --- | --- | --- | --- |
| **Goblet 噪声余量** | 本轮 Goblet 收益 5.435s，但 sync A/A 极差 2.979s，仅为噪声的 1.8×，余量小于 Cup（8.8×）和 Skirt（4.0×） | Runner 镜像、vCPU 配额、FFmpeg 或编码管线变化时，用同一冻结快照重跑 `verify_encoder_overlap.py goblet --rounds 6`；同时看 p50 与 p95 | 若 overlap 收益 ≤ sync A/A 极差，或连续两次观测出现回退：先设 `MOTION_STUDIO_ENCODER_OVERLAP=0`，重测后再决定 |
| **CPU 竞争** | overlap 不是免费加速：后台编码线程使 `frame_s` 增加约 2.1–4.1s、子进程 CPU 增加约 1.5–2.9s；它靠“写管道等待与渲染重叠”换取墙钟，低核数/高争用 Runner 上不保证同收益 | 每次性能复核同时记录 `wall_s`、`child_cpu_s`、`frame_s`、`pipe_wait_s`；共享 Runner 对比只用平衡交叉顺序，不用单次墙钟；不要外推到自托管或并发构建机器 | 若 `child_cpu_s` 或 `frame_s` 上升侵蚀到墙钟收益 ≤ A/A 噪声，或机器出现 CPU 配额约束：先回退 `=0`，在目标机器独占重测 |
| **FFmpeg / 编码器兼容性** | 本轮只验证了 ubuntu-24.04 自带 FFmpeg 6.1.1 + 软件 `libx264`（`veryfast`/`crf 15` + AAC 160k）；其他 FFmpeg 版本、硬件编码器、不同 x264 线程调度均不能直接继承逐帧/容器一致结论 | 升级 Runner/FFmpeg、切换编码器或参数时，重新执行完整逐帧等价性（原始 RGB、解码帧、音频、时间戳、静音版）与 6 轮计时；容器哈希一致只作信息项，不作放行依据 | 任何等价性 gate 失败：立即回退 `MOTION_STUDIO_ENCODER_OVERLAP=0`；性能 gate 失败则保留同步默认，直到新证据齐全 |


## 5. 后续 CI 观察记录

后续每次观察到 Runner/FFmpeg/编码管线变化，或计划把 overlap 结论推广到新课程时，在本表追加一行，不覆盖历史行；复现命令见第 1 节。

| 日期 | 触发原因 | 环境 / FFmpeg | 课程结果（等价 / 收益 vs A/A） | 结论 |
| --- | --- | --- | --- | --- |
| 2026-12-22 | 首次完整课程验证 | ubuntu-24.04 / FFmpeg 6.1.1-3ubuntu5 / llvmpipe LLVM 20.1.2 | Cup：等价，2.421s > 0.274s；Goblet：等价，5.435s > 2.979s；Skirt：等价，5.952s > 1.500s | 默认启用；保留上面三个观察点 |
