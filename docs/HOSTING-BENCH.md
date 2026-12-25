# 交付基线竞争实验（Hosting Bench）

目标：用真实网络数据决定 BAMS 的视频与几何分块由谁交付，而不是先决定迁移到哪家。
约束：不改 `engine/playback.js`、不改 R8 同步契约、不改课程 DSL；本实验只测量交付链路。

## 1. 三路对照

| 方案 | 测什么 | 备注 |
| --- | --- | --- |
| `pages` | GitHub Pages（当前基线） | `https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/` |
| `cfpages` | Cloudflare Pages | 同一份站点产物，需自定义域或 `*.pages.dev` |
| `object` | 对象存储 + CDN/自定义域 | 必须走用户实际会走的 CDN 链路，不拿裸存储接口对比 |

三路必须使用同一套 `lesson.mp4`、chunk、播放器指纹与课程文件；文件哈希一致才算同一实验。

## 2. 统一条件

- 每种方案 ≥30 次冷启动，总计 ≥90 次；每次新建浏览器上下文并 `Network.clearBrowserCache`。
- 同一台机器、同一 Chromium（`/usr/local/bin/chromium`）、同一网络、同一时段内交错执行。
- 每轮随机化目标顺序（`--seed` 固定，可复现）。
- 播放窗口固定（默认 10 秒墙钟），播放速度固定 1×，只比较相同区间。

浏览器冷启动 ≠ CDN 冷启动。CDN 节点可能已经缓存文件，所以每次运行记录 `cf-cache-status` / `x-cache` / `age` 等响应头，并把 `transferSize` 为 0 的请求视作浏览器缓存命中，二者分开统计，不混在一起。

## 3. 指标与测法

| 指标 | 测法 |
| --- | --- |
| HTTP 成功率 | 目标源下所有请求中 `0 < status < 400` 的比例，失败请求单独记 `requestfailed` |
| chunk p50/p95 | `requestfinished` 的 `responseEnd - requestStart` |
| 视频吞吐 | 每目标一次全量 GET（未命中浏览器缓存）的字节/秒，另记 CDN 头 |
| 缓冲推进速率 | 播放窗口结束时 `buffered` 秒数 ÷ 已播墙钟秒数；>1 表示跟得上 |
| 首帧可播时间 | 页面开始加载到 `requestVideoFrameCallback` 首次回调（不是 `loadedmetadata`） |
| 缓冲等待比例 | 播放窗口内 `paused=false && readyState<3` 的时长 ÷ 实际播放时长 |

## 4. Range / seek 兼容检查（每目标一次）

`Range: bytes=0-1023`、`bytes=1000000-1001023`、`bytes=-1024` 三个请求必须返回 `206`、正确的 `Content-Range` 和 `Accept-Ranges: bytes`。任何一项不满足，即使播放正常也不能算通过——它意味着用户拖不动进度条。

## 5. 运行

```bash
# 基线单跑（约 8–10 分钟 / 30 次）
python3 tools/hosting_bench.py \
  --target pages=https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/ \
  --runs 30 --play-seconds 10 --out docs/media/evidence/hosting-bench/pages-30.json

# 三路同时跑（顺序在每轮内随机）
python3 tools/hosting_bench.py \
  --target pages=https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/ \
  --target cfpages=https://<project>.pages.dev/ \
  --target object=https://<cdn-domain>/ \
  --runs 30 --play-seconds 10 --out docs/media/evidence/hosting-bench/three-way-30.json
```

输出：`*.json` 汇总 + `*.raw.jsonl` 每次运行的原始请求日志（保留尾部数据，不只留平均值）。

## 6. 迁移判据

只有同时满足以下四条才讨论迁移：

1. 至少一家在同等条件下明显改善 HTTP 成功率与 chunk p95（不是单次最好成绩）；
2. Range、视频 seek、分块加载全部兼容；
3. 成本与维护负担可接受；
4. 不需要改动 R8 同步契约。

## 7. 基线实测（GitHub Pages，30 次冷启动）

时间 2026-12-25，本机 Chromium 直连公网，`practice/cup/`，播放窗口 10s，随机顺序单目标（仅 A 一组，无对照顺序可随机）。证据：`pages-30.json`（汇总）+ `pages-30.raw.jsonl`（167 条请求原始日志）。

| 指标 | 结果 |
| --- | --- |
| 可播完观察窗口的运行 | 20 / 30（66.7%） |
| 页面本身 503 | 5 次 |
| 页面 200 但子资源 503，未出首帧 | 5 次 |
| HTTP 成功率 | 149 / 167 = 89.2%（503×11、连接失败×7） |
| chunk p50 / p95 / max | 260 ms / 1355 ms / 6947 ms |
| 首帧 p50 / p95 | 5.94 s / 19.03 s（其中 3 次 >10 s） |
| 缓冲推进速率 p50 | 3.5 秒视频/秒（窗口结束时中位已缓冲 34.7 s） |
| 播放中媒体饥饿比例 | 0（能出首帧的运行，媒体缓冲都跟得上） |
| 全量 GET 吞吐 | 3.13 MB/s（CDN `x-cache: HIT`） |
| Range 0–1K / 1M / 尾部 1K | 206 / 206 / 206，`Content-Range` 正确，`Accept-Ranges: bytes` |

结论只针对这台机器这条到 Fastly 的路径：**一旦请求成功，交付质量是可以的（3 MB/s、缓冲 3.5×）；失败集中在建连与子资源 503，占冷启动的三分之一。** 因此要比较的不是“谁更快”，而是“谁的冷启动能稳定拿到 200”。

`buffer_wait_ratio` 全 0 需要说明：播放器缺几何时是 `pause`，不计入 `readyState<3` 的等待，所以这个指标只反映媒体饥饿，不反映几何等待；几何侧的等待已经在 `chunk_ms` 与 R8 门禁里。

## 8. 状态

- 基线（GitHub Pages）：已测，见 §7。
- Cloudflare Pages / 对象存储：**尚未部署**，没有账号与上传凭据；拿到三件事就能直接跑：① `*.pages.dev` 或自定义域；② 对象存储的 CDN 域名（必须带 CDN，不用裸存储接口）；③ 能上传同一份站点产物的凭据。
- 本实验不改播放器：`engine/playback.js`、R8 契约、课程 DSL 都不在本轮改动范围内。