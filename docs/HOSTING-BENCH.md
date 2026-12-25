# GitHub Pages 交付健康测量（Hosting Bench）

项目只有一个公开门户出口：README 第 251 行写明「**GitHub Pages 是唯一公开门户出口**」。所以这里不比较托管商，也不做迁移预案；这个实验只回答一个问题：**这条唯一出口在真实网络下，冷启动到底能不能稳定把视频和几何分块交到学员手里。**结果是站点侧的回归基线，不是选型报告。

约束：不改 `engine/playback.js`、不改 R8 同步契约、不改课程 DSL、不引入第二个发布出口。

## 1. 测什么

目标是 `https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/`，固定 `practice/cup/`，同一份视频与 chunk，播放窗口 10 秒、1× 速度。

每次运行新建浏览器上下文并 `Network.clearBrowserCache`：测的是冷启动访客，不是回访命中缓存。多目标参数保留下来只是为了「同一天内 A/B 一次站点改动」，不是给别家托管用。

## 2. 指标与测法

| 指标 | 测法 |
| --- | --- |
| HTTP 成功率 | 目标源下所有请求中 `0 < status < 400` 的比例，失败请求单独记 `requestfailed` |
| chunk p50/p95 | `requestfinished` 的 `responseEnd - requestStart` |
| 视频吞吐 | 一次全量 GET（未命中浏览器缓存）的字节/秒，另记 CDN 头 |
| 缓冲推进速率 | 播放窗口结束时 `buffered` 秒数 ÷ 已播墙钟秒数；>1 表示跟得上 |
| 首帧可播时间 | 页面开始加载到 `requestVideoFrameCallback` 首次回调（不是 `loadedmetadata`） |
| 缓冲等待比例 | 播放窗口内 `paused=false && readyState<3` 的时长 ÷ 实际播放时长 |

CDN 头（`x-cache` / `age` / `via` / `x-served-by`）与浏览器缓存分开记录：前者说明 Pages 边缘是否命中，后者说明用户是否复用本地缓存，两者混在一起会让「冷启动」失去意义。

## 3. Range / seek 兼容（每次运行前一次）

`Range: bytes=0-1023`、`bytes=1000000-1001023`、`bytes=-1024` 三个请求要求 `206`、正确 `Content-Range`、`Accept-Ranges: bytes`。任何一项不满足，即使视频能播也不能算通过——用户拖不动进度条。Pages 偶发 503 时该检查会重试（最多 4 次并记录 `attempts`），因为可用性已经由每次运行的请求统计覆盖。

## 4. 运行

```bash
# 单次回归（约 8–10 分钟 / 30 次）
python3 tools/hosting_bench.py \
  --target pages=https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/ \
  --runs 30 --play-seconds 10 \
  --out docs/media/evidence/hosting-bench/pages-30.json

# 同一天内比较一次站点改动（改前/改后两个 URL 或两个提交的预览）
python3 tools/hosting_bench.py --target before=<url-before>/ --target after=<url-after>/ \
  --runs 30 --play-seconds 10 --out /tmp/bench-ab.json
```

输出：`*.json` 汇总 + `*.raw.jsonl` 每次运行的原始请求日志（尾部数据保留，不只留平均值）。

## 5. 基线实测（2026-12-25，30 次冷启动）

证据：`pages-30.json`（汇总）+ `pages-30.raw.jsonl`（167 条请求原始日志）。

| 指标 | 结果 |
| --- | --- |
| 出到首帧的运行 | 20 / 30（66.7%） |
| 页面本身 503 | 5 次 |
| 页面 200 但子资源 503，未出首帧 | 5 次 |
| HTTP 成功率 | 149 / 167 = 89.2%（503×11、连接失败×7） |
| chunk p50 / p95 / max | 260 ms / 1355 ms / 6947 ms |
| 首帧 p50 / p95 | 5.94 s / 19.03 s（其中 3 次 >10 s） |
| 缓冲推进速率 p50 | 3.5 秒视频/秒（窗口结束时中位已缓冲 34.7 s） |
| 播放中媒体饥饿比例 | 0（能出首帧的运行，媒体缓冲都跟得上） |
| 全量 GET 吞吐 | 3.13 MB/s（`x-cache: HIT`） |
| Range 0–1K / 1M / 尾部 1K | 206 / 206 / 206，`Content-Range` 正确，`Accept-Ranges: bytes` |

读法：**请求一旦成功，交付质量够用**（3 MB/s、缓冲 3.5×、Range 完整）；丢的是冷启动——三分之一的访问在建连或某个子资源上吃 503，直接到不了首帧。这是平台侧行为，站点侧能做的是缩小每次冷启动要拿的字节、提高缓存命中、缩短失败恢复，而不是换出口。

`buffer_wait_ratio` 全 0 的口径：缺几何时播放器是 `pause`，不计入 `readyState<3` 的媒体饥饿，所以这个指标只反映媒体侧；几何侧等待看 `chunk_ms` 与 R8 门禁。

## 6. 站点侧可用杠杆（都不是迁移，也不是本次要做的）

1. **减少首屏字节**：首帧只需要 opener 视频段 + 第一块几何。成片码率与 poster 尺寸直接决定首帧时间。
2. **提高缓存命中**：静态资源用 `Cache-Control: immutable`（文件名已带指纹），让回访直接命中浏览器缓存，把 503 暴露面限制在首访。
3. **失败恢复**：重试节奏已从 1.5s/3s 降到 600ms/1.2s/2.5s/5s；预取失败退避已修，不会再按帧重打。剩余可做的是把「首屏必需」与「后续章节」的请求优先级分开，避免首屏被预取抢带宽。
4. **不要**：为慢网把视频与几何解耦（会破坏 R8 契约），或把 MP4 塞进 git（成片走 Release + SHA-256 清单）。

## 7. 状态

- 工具与基线已入库；下次站点或发布链路改动后按 §4 重跑 30 次对比即可。
- 本实验不涉及第二出口；任何"迁移到别的托管"都不在项目范围内。