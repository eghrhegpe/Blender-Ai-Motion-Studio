# 跟练播放器与课程资产解耦实验

[站点契约](SITE.md) · [架构边界](ARCHITECTURE.md) · [发布与 CI](RELEASE-CI.md) · [文档索引](INDEX.md)

> 状态：实验记录（2026-12-22）。原型已用已发布的高脚花器 V3 跑通，但尚未接入 `site_build.py` / Pages 自动流程；线上 `practice/goblet/` 当前仍消费 `artifacts.index.json` 中的 V2 原样页面。

目标是把在线跟练页拆成可独立升级的三层，让“改一个按键文案或 CSS 边距”不再经过 Blender 与视频编码器：

| 层 | 内容 | 更新成本 |
| --- | --- | --- |
| 最新兼容播放器 | 共享 HTML 壳、CSS、播放器 JS、出招表、偏好设置 | 改源码后重新生成 `_viewer/<fingerprint>/`，不需要 Blender / ffmpeg |
| 版本化课程数据 | `lesson.data.js`（`window.MOTION_LESSON_DATA`，schema=1） | 与已发布视频同版本，由发布产物提取/锁定 |
| 不可变课程媒体 | `lesson.mp4`、`cover.jpg` | 字节原样复制并校验 SHA-256，不重编码 |

离线 Release 保持原样，不被拆分改造破坏；`engine/page.py` 仍生成 monolithic `index.html`，但 DOM 与运行时已改为复用同一个 `viewer_shell`，避免离线与在线两套播放器漂移。

## 实现文件

| 文件 | 职责 |
| --- | --- |
| `engine/viewer_shell.py` | 共享播放器壳：主题/布局/偏好 CSS、HTML 结构、`player_runtime_js()`、带 schema 守卫的 `split_player_js()`、`lesson_data_js()` |
| `engine/viewer_split.py` | 从旧 monolithic HTML 提取 geometry/stops/步骤/章节；调用纯 Python `scene.py` 编译历史课程源的 `keys/hints`（不启动 Blender）；`validate_lesson_data()`；生成 split 页面 |
| `scripts/split_viewer.py` | 实验 CLI：按 release 记录的 `course_sha256` 在 Git 历史中定位课程源，输出 Pages 风格目录与 `manifest.json` |

课程数据协议（`schema=1`）：

```text
window.MOTION_LESSON_DATA = {
  schema: 1,
  title, chapters[],
  steps: [{index, chapter, title, keys, hints, at, d}],
  stops[], total, start_hint,
  geometry: [pieces, frames, ir]
}
```

浏览器启动前检查 schema、标题、章节、步骤、stops、总时长、geometry 三元组，并要求 `ir.steps.length === steps.length`；不兼容时隐藏 `header/main`，显示明确的错误面板（当前选择“明确报错”而不是自动回退旧播放器）。

## 复现步骤

使用已发布的 V3 离线素材（`/tmp/release-assets/course-goblet-V3` 是本轮实验目录，换成解压后的 Release 即可）：

```sh
python3 scripts/split_viewer.py \
  --course goblet --version V3 \
  --html /tmp/release-assets/course-goblet-V3/index.html \
  --out /tmp/split-viewer-v3
```

输出：

```text
<out>/manifest.json
<out>/_viewer/<fingerprint>/{viewer.css,player.js}   # 全站共享，可跨课程缓存复用
<out>/goblet/index.html                              # 最新播放器壳（约 23 KB）
<out>/goblet/lesson.data.js                          # 版本化课程数据（约 7.53 MB）
<out>/goblet/{lesson.mp4,cover.jpg}                  # 原样复制，SHA-256 校验
```

`--course-json PATH` 可显式指定历史课程 JSON；浅克隆找不到历史提交时使用它。`--media-dir DIR` 可把媒体目录与旧 HTML 目录分开。输出目录必须为空或不存在。

## 验收结果（2026-12-22）

真实验证环境：本机 Chromium（Playwright），V3 课程为 35 步 / 5 章 / 207 个 stops / 103.2s。

| 项目 | 结果 |
| --- | --- |
| 不启动 Blender / 视频编码器 | CLI 日志与 manifest：`external_tools = {blender: 0, ffmpeg: 0}`；总耗时 5.165s，其中提取旧页 0.572s、生成 split 资产 0.506s |
| 复用 V3 视频 | `lesson.mp4` 前后 SHA-256 完全一致：`c1e8152f2893bc0e193c141a6e8638f1d4d9ae273d5e14ee25b8630e3c2101b4`；`cover.jpg` 同样不变 |
| 390px / 1070px 功能 | 出招表 5 章 35 行、`Enter` 显示为“回车”、首行提示“打开添加菜单 → 展开网格 → 选圆环”；页面无横向溢出、无行/键帽溢出 |
| 跳步与播放状态 | 暂停时从出招表跳第 10 步仍暂停（进度 10 / 35）；播放时跳第 20 步仍在播放（进度 20 / 35），播放节奏仍为“连续播放”，三维 `canvas.dataset.step` 与步骤同步；无页面报错 |
| 历史/不兼容数据保护 | 将 `lesson.data.js` 的 `schema` 改为 2：显示“播放器与课程数据不兼容（需要 schema=1）”，`header`/`main` 隐藏，页面无报错 |
| 离线 Release | 原始 `/tmp/release-assets/course-goblet-V3/index.html` 独立以 `file://` 打开正常：35 步、103.2s、390px 无横向溢出、可播放、无报错；历史版本不具备后来新增的出招表按钮，属于预期 |
| 重构后的 monolithic 页 | 35 步、390px 无横向溢出、出招表可打开且含“回车”、无报错；`tests/test_practice.py` 通过 |
| 测试门禁 | `python3 run_tests.py --fast` 通过（新增 `tests/test_viewer_split.py` 5 项；更新的源码契约测试在 `test_preferences.py` / `test_moves.py` / `test_render_plan.py`） |

### 体积与缓存

| 指标 | 旧 monolithic（V3） | 重构后 monolithic | split（V3） |
| --- | --- | --- | --- |
| 首屏/页面 HTML | 7,582,159 B | 7,599,806 B | **23,263 B** |
| 版本化数据 | 内联在 HTML | 内联在 HTML | 7,532,502 B（`lesson.data.js`） |
| 共享播放器 CSS + JS | 内联在 HTML | 内联在 HTML | 10,935 + 40,129 = **51,064 B** |
| 公共资源占页面壳+公共资源 | — | — | 68.7%（每个课程复用同一份 `_viewer/<fingerprint>/`） |

本机 Chromium 通过支持 Range 的临时 HTTP 服务测得 3 次中位数（未限速、未压缩，仅供相对比较）：

| 指标 | split 冷缓存 | split 暖缓存 | monolithic 冷缓存 | monolithic 暖缓存 |
| --- | --- | --- | --- | --- |
| 播放器就绪（`performance.now()`） | 1201.3 ms | **452.5 ms** | 1582.1 ms | 934.0 ms |
| 文档 + 资源传输字节 | 7,752,032 B | **600 B** | 7,744,109 B | 7,600,406 B |

结论：拆分没有让单课“首次总字节”显著变小（公共 CSS/JS 与数据合计与旧页接近），但页面壳从 7.58 MB 降到 23 KB；公共播放器资源可被后续课程复用，暖缓存下只需重新获取约 600 B（主要是视频 range 请求），不再每次重传 7.6 MB 的整页 HTML。注意该数字受本地 HTTP 服务未压缩、未限速影响，不代表 GitHub Pages 的真实网络耗时。

### 证据

- `docs/media/evidence/viewer-split-report.json`：390 / 1070 交互与不兼容页读数
- `docs/media/evidence/viewer-split-manifest.json`：split CLI 产物、哈希与耗时
- `docs/media/evidence/viewer-split-cache.json`：冷/暖缓存逐次读数
- `docs/media/evidence/viewer-split-{390,1070}-{page,moves}.webp`、`viewer-split-incompatible.webp`、`viewer-offline-v3-release-390.webp`：真实浏览器截图

## 尚未接入与下一步

1. **尚未接入生产发布**：`site_build.py` 仍按原样复制 `artifacts.index.json` 的 monolithic HTML；`studio.py build` 尚未输出 split 数据格式或登记共享 `_viewer` 资产。下一轮需要确定发布清单字段（`viewer_schema` / `data` / `shared` fingerprint），并让 Pages 同时保留旧 fingerprint，保证正在打开的旧页面不失效。
2. **历史数据保护**：当前选择明确报错而非自动回退原版播放器；若要自动回退，需要发布产物同时保留旧播放器副本。
3. **版本对齐**：线上 Goblet 目前是 `artifacts.index.json` 的 V2，而本实验使用 Release V3；正式接入前需明确产物版本与升级路径。
4. **未变的已知问题**：390px 播放器顶部标题/按钮挤压仍留待单独一轮；`lesson.data.js` 仍有约 7.53 MB（主要是几何快照），如需继续减小首次传输，应单独评估几何数据压缩/裁剪，而不是仅拆 HTML。
5. **不新增课程 JSON 字段、不改几何引擎**：本实验完全复用现有课程源、`scene.py` 控件表和 `presentation.py` 出招表结构，没有引入教学 DSL 或课程专用 Python。