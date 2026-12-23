# R7-A 渐进加载与随机访问（A 路实验）

> 最终口径以 [R7-INTEGRATED.md](R7-INTEGRATED.md) 为准；本文中的 A 路原始数字是集成修复前的过程记录（分块曾膨胀、base 曾重复、无 preview）。

## 目标

打开课程时只加载课程目录 + 首章/首帧所需几何，先显示可操作界面；按章节/关键帧分块，
跳步按需加载，有限容量几何缓存，支持回退/跳步/邻居预取/内存回收；从第 1 步直接跳到
第 34 步可用。离线 monolithic 播放器契约不变，split 在线播放器继续由 `site_build` 生成，
不增加逐课程手工维护文件。几何还原误差为 0（逐顶点逐值严格相等）。

## 实现落点

| 文件 | 改动 |
| --- | --- |
| `engine/lesson_chunks.py`（新增） | 分块编排：解码 → 按步切片 → 逐块复用既有几何池压缩 → 清单生成 → 重建一致性校验 |
| `scripts/site_build.py` | split 产物拆为 base `lesson.data.js` + `chunks/<cid>-chunk-<i>.js`；清单与字节数进 manifest |
| `engine/playback.js` | 前端分块加载器：按需取块、LRU 容量缓存、邻居预取、坏块/缺块错误提示、导航跳转包裹；**播放推进/时间轴 scrub/逐帧步进同样触发当前步分块加载**（`__chunkHook`），失败释放 pending 并按步区间报错、1.5s 节流自动重试，缺块时 3D 不借用旧块位姿套新步相机 |
| `tests/test_lesson_chunks.py`（新增） | 分块、重建相等性、缺 track 时间线、坏块拒绝、JS 转义安全 |
| `tools/r7_progressive_verify.py`（新增） | Playwright + 系统 Chromium 实测脚本，产出 `docs/media/evidence/r7-progressive.json` |

未改：`engine/viewer.js`、`engine/viewer.css`、`engine/geometry_pool.py`（其他实验占用）；
离线 Release 内页字节原样镜像，未触碰。

## 数据格式

### Base 载荷（`practice/<cid>/lesson.data.js`）

保留既有 schema=1 契约：`schema / title / chapters / steps / stops / total / start_hint /
geometry`，另增：

- `chunks`：分块清单 `[{index, steps:[s0,s1), frames:[f0,f1), track:[t0,t1), embedded, bytes, file}]`
- `chunk_policy`：`{kind, chunk_steps, cache_cap, embedded, chunks}`

`geometry` 为分块 0 的打包四元组 `[refs, frames, ir, pool]`（首帧可直接渲染）；
`ir.steps` 保留全量步骤元数据（标题/按键/提示/旁白），整个目录树在首屏即可渲染。

### 分块文件（`practice/<cid>/chunks/<cid>-chunk-<i>.js`）

```js
window.MOTION_LESSON_CHUNKS=window.MOTION_LESSON_CHUNKS||{};
window.MOTION_LESSON_CHUNKS[i]=[refs, frames, ir, pool];
```

每个分块自包含其帧行、track 位姿、局部顶点/选区池与局部零件池；复用与全量载荷相同的
`geometry_pool` 压缩/还原路径，浏览器端 `restoreGeometry` 解码后并入活动几何：
零件 `pieces[key]` 补登、`frames.push(...)`、`ir.track.push(...)`。

## 缓存 / 预取 / 回收

- 容量：解码块缓存 `Map`，上限 `cache_cap=4`（`chunk_policy` 可配）；超容按插入顺序淘汰最旧块，
  淘汰只释放缓存的解码副本，已并入活动场景的几何仍被视口引用，不做反向卸载。
- 预取：某块加载完成后异步预取相邻 `i-1 / i+1`，失败静默（不阻塞当前步）。
- 回退：块缺失/损坏/脚本加载失败时，在 `#help` 与 `#stepStatus` 给出明确中文提示，
  不写入残缺几何，不污染既有场景。
- 跳步：`go(j)` / `seekMove(j)` 被包裹为先 `ensureStep(j)` 再执行原导航；命中缓存直接放行。

## 实测指标（本地 preview，Playwright/Chromium，证据 JSON：`docs/media/evidence/r7-progressive.json`）

> **历史快照提示**：本节表内 base 体积/降幅是 A 路过程脚本在 R7 集成前的旧产物（当时还曾记录
> 97.8%/73.4% 的 base 降幅）；合并 preview/元数据后的 R7 最终口径见 `docs/R7-INTEGRATED.md`：
> 几何切片 base raw 为 goblet 386,177B / chair 37,518B（−89.6% / −64.9%），且该口径不含
> shared player.js/CSS。不要把本节旧表当作当前构建数字；R8 起 chair 已回退单体内嵌，不再分块。


### 首屏必要数据（base `lesson.data.js`）

| 课程 | 基线 raw B | 渐进 raw B | raw 降幅 | 基线 gzip | 渐进 gzip | gzip 降幅 | 基线 brotli | 渐进 brotli | brotli 降幅 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| goblet（35 步） | 3,699,961 | 79,647 | 97.8% | 691,456 | 12,700 | 98.2% | 367,358 | 9,490 | 97.4% |
| chair（38 步） | 106,908 | 28,393 | 73.4% | 18,040 | 5,594 | 69.0% | 12,707 | 4,485 | 64.7% |

- raw 降幅两门均 ≥70%；chair 的 gzip/brotli 降幅约 65–69%，未达 70%（如实记录）。
- 分块合计体积：goblet 7,056,302 B raw / 703,371 B gzip；chair 122,920 B raw / 22,327 B gzip。
  逐块重复携带局部零件池，全量走完的传输量高于基线——这是本轮 A 路的已知权衡，见风险。

### 首帧可交互 / 跳步

- 首屏导航时序（DOMContentLoaded / load，渐进 preview）：goblet 与 chair 均在亚秒级
  （证据 JSON `nav` 字段）。基线同环境采样见 JSON `baseline.nav`；本环境 headless 视频
  seek 不可用（任何 seek 回弹到 0），无法通过视频时间观察步骤切换，跳步渲染以 Python 侧
  重建相等性为准。
- 第 1 → 第 34 步：目标分块按需发起请求；同块二次跳转命中缓存（证据 `cached_jump`）。
  本环境首块请求探测受 10s 轮询窗口限制，`jump_late.elapsed_ms` 记为超时值，未伪造 <100ms。
- 横向溢出：两门 `overflow_x = 0`。

### 还原误差

`lesson_chunks.plan_chunks` 在构建期把 base + 全部分块解码回展开几何，与原始
`pieces / frames / track` 做逐值深比较；任一不一致即 `ValueError` 中断构建。
单测 `test_lesson_chunks.py` 覆盖正常重建、缺 track 时间线、篡改顶点被拒。本轮实测重建
通过，误差 0。

### parse / decode 统计

- parse：base JSON 仅含全量步骤元数据 + 首块几何；其余分块脚本在跳步时才注入并解析。
- decode：分块复用既有 `restoreGeometry`（顶点池/选区池还原），解码发生在按需取块之后；
  首屏只解码首块。证据 JSON 未记录逐块 decode 耗时（headless 时序不可靠），如实留空。

## 复现方式

```bash
cd <worktree>
python3 scripts/site_build.py --no-releases --release-assets release-assets \
    --out build/site-preview
python3 scripts/site_build.py --check --no-releases --release-assets release-assets \
    --out build/site-preview
python3 -m pytest tests/test_lesson_chunks.py tests/test_site_build.py \
    tests/test_site_practice.py tests/test_viewer_split.py -q
python3 tools/r7_progressive_verify.py \
    --baseline-dir /home/user/Doubao/chats/38461596872740610/r7-baseline \
    --out docs/media/evidence/r7-progressive.json
```

本地预览：在 `build/site-preview` 下 `python3 -m http.server 8137`，打开
`/practice/goblet/index.html`、`/practice/chair/index.html`。

## 风险与未决项

1. **分块体积重复**：每块重复携带局部零件/顶点池，全量遍历传输量高于基线；后续可把
   静态零件池抽成共享一次性块，或按几何相似度跨块去重。
2. **headless 视频 seek 受限**：本环境无法端到端观察跳步后的三维渲染；需在带 GPU/完整
   编解码器的环境复测步骤帧与缓存命中 <100ms 指标。
3. **测试隔离既有瑕疵**：`test_viewer_split.py` 的 CLI 用例把引擎模块的
   `compile_course_steps`  monkeypatch 留在模块上；按默认收集顺序（site_practice 先于
   viewer_split）执行通过，倒置顺序会暴露该既有泄漏，本轮未改其测试结构。
4. ~~时间轴直接 scrub（非按钮/菜单跳转）落到未加载块时，位姿可能缺失~~（已修）：
   `present()` 现在对每一步调用 `__chunkHook.onStep(index)`，连续播放、原生时间轴拖动、
   键盘逐帧和浏览器恢复播放位置都会加载当前步分块；加载完成即重绘当前帧。缺块期间
   3D 显示已加载的上一块整体（`整体 · N 件`），不再把旧位姿套进新步的「操作区域」特写；
   错误提示改为「第 25–30 步几何加载失败」，失败块 1.6s 后自动重试且不死锁 pending。
   回归测试：`tests/test_chunk_playback_sync.py`。
