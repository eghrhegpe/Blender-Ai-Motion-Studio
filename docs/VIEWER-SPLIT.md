# 跟练播放器与课程资产解耦

[站点契约](SITE.md) · [架构边界](ARCHITECTURE.md) · [发布与 CI](RELEASE-CI.md) · [文档索引](INDEX.md)

> 历史快照：已接入 `site_build.py` 与 Pages（2026-12-22）。当时 11 门已发布课程全部由最新播放器壳 + 已发布版本课程数据 + 原样媒体派生；仍需 Blender / ffmpeg 的只有课程重新生产本身。离线 Release 的 monolithic `index.html` 保持可独立运行。

目标是把在线跟练页拆成可独立升级的三层，让“改一个按键文案或 CSS 边距”不再经过 Blender 与视频编码器：

| 层 | 内容 | 更新成本 |
| --- | --- | --- |
| 最新兼容播放器 | 共享 HTML 壳、CSS、播放器 JS、出招表、偏好设置 | 改源码后重新生成 `_viewer/<fingerprint>/`，不需要 Blender / ffmpeg |
| 版本化课程数据 | `lesson.data.js`（`window.MOTION_LESSON_DATA`，schema=1） | 与已发布视频同步派生，包含控件表 `keys/hints` 与几何快照 |
| 不可变课程媒体 | `lesson.mp4`、登记的 poster/封面（如 `cover.jpg`、`cover-source.png`） | 字节原样复制并校验 SHA-256，不重编码 |

离线 Release 保持原样：`engine/page.py` 仍生成自包含 `index.html`，其 DOM 与运行时复用 `viewer_shell`，避免离线与在线两套播放器漂移。

## 发布口径：源码、播放器与课程产物

每次 master 推送都会自动运行 Pages：课程详情使用当前源码；跟练中心和外壳的版本、步数、章数来自已校验的实际播放器数据，当前源码不同会提示「源码已更新」。无法解析的旧播放器不借用当前源码计数；兼容回退会显式标记，site-manifest.json 的 published 段给出 source_state 和 player_state。

CSS/JS、站点模板修改自动重新派生兼容的在线播放器，无须渲染视频。改建模步骤、时间轴或几何时，必须生成同版本视频、几何与回放数据后登记新课程产物；只有 master 推送而没有新产物不能算新版课程上线。在线-only 资产从匹配文件哈希的构建回执登记 course_sha256；无回执的旧资产只在 HTML 和视频均与同版本 Release 完全一致时借用其历史源码身份，否则安全回退。

### 网页影片完整画幅（2026-12-26）

观看影片与交互式实践各司其职。在线播放器默认完整显示已经发布的横屏或竖屏影片：按原比例居中适配可用空间，允许留黑边，不使用 `object-fit: cover` 裁切教学内容，也不拉伸。只看影片时仍保留完整画幅；切换回实践时，跟练数据、步骤时间与相机不变。目录卡片的缩略图排版不属于这项播放器规则。

影片、封面和离线 Release 保持原始字节，唯一发布索引为 `releases.index.json`。Pages 可以从已验证的同版本播放器生成仅改变呈现的在线派生页；兼容回退仍以历史播放器自身的数据为准，不能引入当前课程的几何或时间轴。已经完整显示的共享版播放器保持原样。横/竖屏入口只使用已登记且通过验证的现有轨道，不出于网页适配伪造或重渲新的媒体版本。

## 产物协议（schema=1）

```text
window.MOTION_LESSON_DATA = {
  schema: 1,
  title, chapters[],
  steps: [{index, chapter, title, keys, hints, at, d}],
  stops[], total, start_hint,
  geometry: [pieces, frames, ir]             // 展开形式
           | [refs, frames, ir, pool]        // geometry pool 的压缩形式
}
```

- `geometry[2]` 始终是时间轴 `ir`，两种形式都可被步骤数/起止时间校验直接检查；若旧版展开几何的重复组件可压缩，`derive_split()` 会在写 `lesson.data.js` 前自动转成 4 元组 pool。
- 旧页若使用 `lesson-geometry-pool`（`engine/geometry_pool.py`），拆分器读取原始池数据而不是先解码再完整写出；浏览器启动时用同一个 `restoreGeometry()` 还原。这样 `skirt` / `bow` / `cup` 的共享网格组件不会在拆分时膨胀。
- 时间轴 `ir.track` 中每帧重复的 `pose[4]` 选择数组会去重为 `ir.selection_pool` 索引；`restoreGeometry()` 与 Python `decode_pool()` 会还原原始数组并删除临时池键，越界引用报错并显示“课程数据几何池无效。”。
- 每帧完整顶点快照 `pose[3]` 在更大时自动改为 `ir.vertex_pool`（按使用频次排序的扁平 `x,y,z` 坐标池）+ `ir.vertex_frames`（坐标下标；同顶点数的后续帧只记录 `[位置, 新下标]` 差分并复用上一次同长度行）；`pose[3]` 暂时存帧下标，还原后与旧数据完全一致并删除临时池键。goblet 的 `track[3]` 由 6,078,568 B 降到约 2.90 MB，整份 `lesson.data.js` 由 6,880,926 B 降到 3,699,961 B（−46.2%，gzip 691,456 B 较 676,405 B 增加 2.2%）；chair 因体积不变自动保持原格式。
- 浏览器启动前检查 schema、标题、章节、步骤、stops、总时长、geometry（3 或 4 元组）以及 `ir.steps.length === steps.length`；不兼容或池引用无效时隐藏 `header/main`，显示明确的错误面板（“播放器与课程数据不兼容”或“课程数据几何池无效。”）。
- 旧 schema=1 的展开几何数据仍被新播放器接受；`schema=2` 等未知版本明确报错。

## 实现文件

| 文件 | 职责 |
| --- | --- |
| `engine/viewer_shell.py` | 共享播放器壳：主题/布局/偏好 CSS、HTML 结构、`player_runtime_js()`、带 schema/池校验的 `split_player_js()`、`lesson_data_js()` |
| `engine/hydrate.js` | split 播放器启动时从共享 `player.js` 内嵌模板铺设 header/main 播放器骨架与错误面板（`hydrateViewerChrome(data)`），再从 `lesson.data.js` 生成 `<aside>` 步骤时间线与出招表章节/行（`hydrateLessonUi(data)`）；`viewer_document(hydrate=True)` 的 HTML 只有 `<header></header><main></main>` 与脚本引用，步骤文案和控制区文案都不在 HTML 里重复存储 |
| `engine/viewer_split.py` | 从旧 monolithic HTML 提取 geometry/stops/步骤/章节；调用纯 Python `scene.py` 编译历史课程源的 `keys/hints`（不启动 Blender）；`validate_lesson_data()`；`player_assets()` 与 `derive_split()` |
| `engine/geometry_pool.py` | geometry pool 编码/解码、重复帧选择数组 interning（`compact_selection_pool()`）、逐帧顶点坐标池/差分压缩（`compact_vertex_pool()`、`validate_vertex_pool()`）；`read_stored_geometry()` 保留原始存储形式，供拆分器复用压缩池 |
| `scripts/split_viewer.py` | 单课程 CLI：按 `course_sha256` 定位历史课程源（先查当前文件，再 `git log --all`），输出 Pages 风格目录与 `manifest.json` |
| `scripts/site_build.py` | 生产接入：`practice.split_viewer=true` 时对每个 `ready` 镜像派生 split 页面；任何一步失败自动回退复制原 monolithic HTML，并在 `site-manifest.json` 的 `split` 段记录原因 |
| `.github/workflows/pages.yml` | `actions/checkout` 使用 `fetch-depth: 0`，以支持按历史 `course_sha256` 查找 Goblet V3 等旧版课程源 |

### Pages 构建流程

1. `play_mirror.py --fetch` 按预算校验/拉取已发布 viewer 资产（monolithic HTML、视频、封面）。
2. `site_build.py` 对每个 `ready` 课程：
   - 读取已发布 `index.html`，从当前课程 JSON 或 git 历史中找到与本版本 `inputs.course_sha256` 完全一致的课程源；
   - 用 `scene.py` 编译控件表并在 Python 内交叉校验每一步标题/按键/章节与旧 HTML 一致；
   - 输出 `practice/<id>/index.html`（最新播放器壳，仅约 460 B 的空壳 + 脚本引用）、`practice/<id>/lesson.data.js`（版本化数据）、共享 `_viewer/<fingerprint>/{viewer.css,player.js}`（整个站点只存一份）；播放器 header/main 骨架与错误面板由 `player.js` 启动时从共享模板铺设（`hydrateViewerChrome`），`<aside>` 与出招表章节/行由 `hydrateLessonUi` 从 `lesson.data.js` 生成，同一份控制区与步骤文案不再在每个 HTML 里重复；离线 monolithic 页仍保留静态步骤行与内联样式，但步骤条只渲染序号（标题用 `sr-only` 保留可访问名与解析契约，悬停提示/步骤目录也可查看），按键保存在按钮的 `data-keys` 属性里供旧页面解析/校验。当前步骤标题与按键统一由 `engine/keyhud.js` 渲染为实时 HUD：运行时通过 `STEP_META`（split 直接传 `data.steps`）和 `geometry[2].steps[].cues` 计算活跃键、已完成状态、数字输入回显与回车确认，不新增课程字段；出招表每行将键帽与动作说明配成 `.move-op`，与实时 HUD、视频内操作卡统一。
   - `lesson.mp4` / `cover.jpg` 原样复制，保持 SHA-256 不变。
3. `site-manifest.json` 额外记录 `split.<id> = {state, fingerprint, source, data_bytes, steps}`；若某门课提取失败，则 `state=fallback` 并继续复制原 monolithic 页面，保证构建仍可用。

## 验收结果（2026-12-22）

### 全量站点与构建

- 本机全量 11 门构建：`python3 scripts/site_build.py --no-releases --release-assets release-assets --out _site`；**60 pages / 150 files / 178,492,773 B（170.22 MiB）**，耗时约 **11.06s**，`blender=0`、`ffmpeg=0`。
- 11/11 全部 `split`，同一播放器指纹 `9ea2eeaa29e8`（CSS 10,935 B + JS 40,833 B = 51,768 B 全站共享）；单一 `_site/_viewer/9ea2eeaa29e8/`。
- 课程源定位：10 门直接命中当前 `courses/<id>/<id>.json`；Goblet V3 命中历史 blob `git:5f73f4a041b5:courses/goblet/goblet.json`。
- 重复构建 `--check` 通过：`site is up to date (150 files)`。

### 体积对比（11 门 HTML 负载）

| 指标 | 旧 monolithic | 新 split（page + data + 共享一次） |
| --- | --- | --- |
| 11 门 viewer HTML 总量 | 40,249,311 B | 40,022,531 B + 共享 51,768 B = **40,074,299 B** |
| 净变化 | — | **−175,012 B**（不再因拆分而膨胀） |
| Skirt V1 | 16,921,923 B | 42,997 + 16,873,341 = **16,916,338 B** |
| Bow V1 | 3,033,147 B | 42,165 + 2,982,367 = **3,024,532 B** |
| Cup V1 | 2,080,158 B | 15,756 + 2,029,312 = **2,045,068 B** |
| Goblet V3 | 7,582,159 B | 23,263 + 7,532,502 = **7,555,765 B** |

几何池修复前（上一轮原型）skirt/bow/cup 分别膨胀 +15.7 MB / +1.1 MB / +0.23 MB，全站净增 +16.2 MiB；本轮保留池后消除该回退。`docs/media/evidence/viewer-split-site-build.json` 有逐课程明细。

### 真实浏览器（Chromium / Playwright）

- 通过本地支持 `Range` 的 HTTP 服务打开构建产物 `practice/goblet/index.html`（390 / 1070px）：35 步 / 5 章；共享 CSS/JS 来自 `/_viewer/9ea2eeaa29e8/`；出招表 35 行且显示“回车”、不出现“Enter”；暂停时用共享时间轴跳到第 10 步仍暂停，进度 `10 / 35`、标题“挤出到细梗底部”、三维 `canvas.dataset.step=9` 同步；无横向溢出、无页面报错。
- `practice/skirt/index.html`（1070px）：76 步 / 9 章，`geometry.length=4`（保留池）成功在浏览器还原并渲染三维裙体，无横向溢出、无报错。
- `learn/goblet/index.html`（390px）：iframe 正常加载 `practice/goblet/index.html` 的 split 页面，外层壳无脚本、无报错。
- 错误保护：把 packed geometry 的引用改成越界值 `999`，浏览器显示“课程数据几何池无效。”，`header/main` 隐藏，无页面报错。
- 原始离线 Goblet V3 `index.html` 仍可独立 `file://` 打开（上一轮已验证，本轮未改动 `page.py` 的离线产物契约）。
- 单元/合约测试：`python3 tests/test_viewer_split.py`（6 项）、`python3 tests/test_site_build.py`（含 split 派生 + fallback + 确定性）、`python3 tests/test_dependency_boundary.py` 全部通过；新测试覆盖池保留、越界池引用拒绝、站点派生输出路径与共享资源可解析、回退原页。

### 证据

- `docs/media/evidence/viewer-split-site-build.json`：全量站点、11 门课程与共享资源尺寸、构建耗时。
- `docs/media/evidence/viewer-split-site-report.json`：HTTP 站点与 `file://` split 的 Chromium 读数、越界池错误保护。
- `docs/media/evidence/viewer-split-manifest.json`：当前 Goblet V3 split CLI 产物与哈希（指纹 `9ea2eeaa29e8`）。
- `docs/media/evidence/viewer-split-site-1070-step10.webp`、`viewer-split-site-390-moves.webp`、`viewer-split-site-skirt-1070.webp`、`viewer-split-site-learn-390.webp`、`viewer-split-bad-pool.webp`：本轮真实截图。
- 上一轮的缓存实验（`viewer-split-cache.json`）仍作为拆分原理对照：页面壳从 7.58 MB 降到 ~23 KB，暖缓存只需重新获取少量资源；本轮数据包变小且接入生产后，单课首次总字节与旧页接近。

## 剩余风险与后续

1. **缓存版本对齐**：`lesson.data.js` 与 `lesson.mp4` 仍是固定 URL（Pages 默认约 600s 缓存窗口）；发布新版本时旧 HTML 与新媒体可能短暂错配。`_viewer/<fingerprint>/` 目前只保留当前指纹，若要支持跨发布缓存复用，部署时需保留旧 fingerprint 目录或改为不可变数据 URL。
2. **历史源依赖**：Pages 为了找 Goblet V3 的历史课程 JSON 改为 `fetch-depth: 0`；若历史 blob 找不到，构建会回退原 monolithic HTML 并在 manifest 标出 `fallback`。后续可让发布回执自带 `source_commit` 或 sidecar，以避免全历史克隆。
3. **无效/过期资产**：`artifacts.index.json` 仍保留 Goblet V2 条目（V3 已从 `releases.index.json` 胜出），Pages 每次仍 stage/verify 这份约 18 MB 的旧产物，属于清理项。
4. **已有界面问题未变**：390px 播放器顶部标题/按钮挤压仍留待单独一轮；`lesson.data.js` 的 16.9 MB 主要仍是几何数据，继续压缩需单独评估数据格式而不是继续拆 HTML。
5. **不新增课程 JSON 字段、不改几何引擎**：本路径完全复用现有课程源、`scene.py` 控件表与 `presentation.py` 结构，没有引入教学 DSL 或课程专用 Python。

## 原生与代码回放的呈现收敛（2026-12-25）

课程类型决定证据和学习方式，不决定配色或是否提供章轴、成品预览、当前操作。现有 `tools/procedural_player_template.html` 复用 `engine/themes/studio.json` 的色彩；默认使模型占主要空间，源代码可按需展开。正式 Blender 的 `engine/viewer_shell.py` 仍负责可交互的几何、按键和跟练校验，不能用程序事务代替 GUI 录制。Arachne 事务的真实 `nativeType`、修订、源码行和回执仅作为原生语义，不产生未验证的快捷键。任意程序的拍摄点仍与未拍摄事件明确区分。

- 课程 `lesson.mp4`、源码、`events.json`、`timeline.json` 是已有绑定证据。可选 `geometry` 角色只是同一时间轴的教学版或去代码版媒体，不能替换原始成片。旧版本不重编码、不删除。
- 原生作品首屏是已登记且校验 SHA-256/字节数的独立成品预览，不冒充第 1 步。站点从相同版本注册的 `poster` 角色复制给播放器，并将同一图用于目录。缺失或不匹配的封面自动隐藏，不影响通过校验的原始影片。
- 第一轮五门服饰的 `cover.webp` 均来自已有真实原生渲染（N26 随后已切换至动态片头首帧）：N26 全幅 960×540；N28 来自三视图材质行正面一格；N29/N30/N31 为材质行左首视图。后三种与 N28 均由 768×768 真实渲染格缩至 540×540；WebP 保存不改模型，原图仍保留。原始 PNG SHA-256 依次为 `e4c2485f34b1b0237769bea670814cfc6cc5a8b47a1fe7bafb2c225a77cc8185`、`32a30cf296263b939523e1cc2f098a0bf5fcc10bc8c588908a66d1065d38348b`、`119f30e8b1ae633078ecf3e6415f69508da356a8e4304ba8907d7fedc43e9d9c`、`b4bffef6c4fac536b9c3416c496dd4a0ac09cdec58515f162b59c7e51d748d1b`、`efac28265a1e0a5ef85a21a9a716c960607200caf11790226dcc494664c8ea53`。此为历史封面记录；当前媒体摘要以唯一的 `releases.index.json` 为发布准绳。
- Blender 正式影片原本就有随视角变化的 XYZ，现在正视/俯视的标签重叠通过 `engine/view_axes.py` 修复；只动视口角落，原概念首屏、模型、按键和局部观察均保留。旧发布不因为这一视觉小改动自动重渲。

这一步不把三套回放引擎假称为同一执行器：区别仍有真实原生事务、逐件配方重建、正式 GUI 等效跟练、程序化抽样。持续收敛共享教学表达；每一次发布只针对选定课程，并以实际证据验证切换后的教学内容。

## 动态概念片头与目录封面（补充）

完整教学轨的 `intro` 角色必须同时声明 `intro_frames` 与 `intro_source_sha256`；源 geometry 轨照常验证，拼接后帧数、时长及所有被解码的前后帧严格一致。片头不增加课程步骤：N26 72帧/3秒，后接原 765 帧；浏览器按轨道减去片头帧数再定位原事件，第一步主动跳转到 3 秒。原版轨仍可播放。

正式 Blender 课程的概念封面由 `engine/page.py` 的 `hero(1)` 输出。目录旧的 repo cover override 优先于发布封面，曾使 T恤D 和 JK裙显示普通模型或中间阶段，第一帧本身并没有退化。本轮从已核验 V3 / V2 的真实 `lesson.mp4` 第0帧无损缩放为1200×675 WebP，未重渲、未修改课程。归档 JPG SHA（供对照）分别为 `348f4423cc939771150a07218eb265d38a15c2f875f0b42d08ee3398fac80f55`、`675fb3aef100d79389603daf5cdef31699ce397fec2100ec7ed290013b2bc690`。JK 现有发布 V2 标示 76 步，当前大纲有 85 步，封面忠实保留已发布版本，不冒充新片。保留蝴蝶结、陶瓷杯的有意精修 override；以后默认使用已验证的成品概念首屏，只有明确的精修图才应覆盖它。


## 共享 V8 浮窗：Blender DSL 原始视口试验入口（2026-12-26）

Blender 原有 `engine/cut.py` 右栏占 480px，Arachne 原生出片独立调用固定 V8 `lesson-visuals.mjs`。现在将共同呈现层放在 `scripts/arachne_floating_hud.mjs`（共用真实 GUI 静态证明、Blender DSL 试验与原生实验），把键帽、尺寸、章名、调用凭据和实际模型内容分开。顶栏在整轮建模中固定为作品名、已登记署名/软件及全课主题；章节移至现有进度轨，当前操作与可信度在独立浮窗，不再占据顶栏。外部原始模块固定为 [853a9a6](https://github.com/eghrhegpe/arachne/blob/853a9a6f6cd2e38b01aee0f79e3d8037efdcc359/workbench/console/scripts/lesson/lesson-visuals.mjs)，Git blob `590ad52aaef95db5e66cc5150ce9d190803174a6`。

`engine/film.py:frame(t, view, raw=True)` 从同一次真实 GPU 绘制返回 960×810 RGB、实际步骤/快照、正交基、原始选区、边缘特写和坐标轴，在旧顶栏、`cut._lesson_panel`、旧按键 HUD 及鼠标包装之前输出；默认调用仍走原 legacy。绝不把已烧入旧 UI 的影片抠图当作原始几何。`scripts/arachne_hud_backdrop.mjs` 的新 `makeMeasuredHudBackdrop()` 由实际字形范围构建局部遮罩（4px 留边、18px 平滑过渡）；固定旧遮罩函数和独立原生验证标准不变。图层不产生新的几何或锚点。

单次有证据的成片入口（需标准 Blender DSL 导出及 Node sharp、FFmpeg；Linux 可设 `MOTION_STUDIO_GL_BACKEND=egl`）：

```sh
python tools/compose_blender_shared.py /path/to/hex-cup-v2.json \
  --frame 1081..1169 --v8-visuals /path/to/lesson-visuals.mjs \
  --out shared-proof --allow-unsealed-export
```

正式已构建课程可传课程 ID，工具检验当前课程源码 seal；直接本地导出必须显式标记未封存。入口调用原有模型渲染一次、共享 overlay 批量一次，核对原始 source/mesh/topology/compiled-step/PNG 哈希和原 fps/帧序后编码。不改变课程、源工程、旧播放器、发布注册或 `studio.py build` 默认路径。初次试验只放行真实证据的边倒角 BEVEL 步；下文记录实际扩大后的范围，更多操作仍须逐步验证而非伪造历史按键。已在 Blender 4.3.2 的八角笔筒实测 89 个连续 GPU RGB 原始帧（1081–1169，30fps），第1108帧切换48/88/42至400/792/394，两个 legacy 基准图逐字节一致。89帧实际合成独立保护区域像素零差异；最终按键14/19px、参数12px，遮罩最低真实对比仍超过4.5:1，固定头最高 y67（原动态头 y123），原模型/倒角特写/轴的保护区完全未暗化。标记为「等效推导／未实测」，不是 Blender GUI 实录。

`tests/test_bams_compiled_evidence.mjs` 和 `tests/test_compiled_evidence_actual_portable.mjs` 的真源集成用例需显式传各自环境变量，缺素材标 skip 而非虚构已测。原生长凳浮窗实验还存在真实像素边缘的验收问题，本次未把其 workflow、渲染器、发布或不通过的影片一并迁入。不要仅凭主分支有共享模块就说所有正式课程已切换。

2026-12-26 固定顶栏复验：相同 89 帧的最后一次真实重合成保持作品/软件/全课主题位置与文字不变；N20 原生归档第1章立方体与第7章圆柱体的同款头 SVG 逐字节相同，N21 两种操作同样一致。原生仍只是实际源帧重合成，不表示完整原生发布产线已切换。

### 15 步真实课程迁移（仍为可选验证入口）

以当前 `hex-cup-v2` 课程和 Blender 4.3.2 直接导出的 mesh/topology 为输入，而非复用旧版快照。`--all-operations` 覆盖真实课程操作段 60–1265（1206 帧 / 30 fps，40.2 秒）；`--raw-dir` 可复用来自同一受控导出的原始 GPU RGB 捕获，必须逐帧绑定原始来源、编译步骤和独立采样时间轴，而不能把旧成片或近似模型作为原始视口。普通调用仍可用 `--frame` 选取连续范围，`--still-only` 可快速抽样。

```sh
python tools/compose_blender_shared.py /path/to/hex-cup-v2.json \
  --all-operations --v8-visuals /path/to/lesson-visuals.mjs \
  --out all-operations-proof --allow-unsealed-export
```

已验证的范围为单物体圆柱创建、等比缩放、应用缩放、物体轴向移动、编辑模式切换、按法线选单面、单面内插、选区轴向旋转/挤出、全选和边倒角。编译事实、真实世界坐标与选区、原时间轴独立绑定。未知命令、未覆盖多对象/非均匀缩放等变体不进入共享合成。键帽只展示编译序列中的物理输入；菜单、点击、滚轮另用文字，长键序分行，当前高亮来自编译 cue（等效推导，并非实际键鼠记录）。尺寸始终在独立参数浮窗，头部静态身份不变。

覆盖审计：813ef1e 的16门可见正式 DSL 课程共有826步；12种操作名称名义匹配531步，按单对象/参数/模式约束保守静态上界194步（不是实测通过）。下一项迁移应以书架/床头柜/办公桌共享的轴向缩放、多对象操作、ADD/D/BOUNDARY/CLEAR 为目标，不为单课程另写专用渲染器。

保持 `studio.py build`、Release、Pages 和旧缓存路径默认不变。正式切换前必须在冻结构建输入之后复用真实几何并保留完整原时间轴、首/尾、与同一最终视频帧绑定的封面；共享脚本及 pin、运行时、布局角色应进入实际生效的版本指纹，未启用课程不应因试验工具自动重渲。正式发行仍仅通过现有 Release registry，不建立第二发布源。八角笔筒 V2 当前未登记为公开课程。

完整本地影片可用现有 `cut.hero` 生成同一时间轴片头/片尾（不新增标题布局），再使用 `tools/assemble_blender_shared.py` 与已验操作段拼接。两端和操作段必须是同一真实导出，核对 course/film/mesh/topology SHA、全帧序、FPS 与源图缩放后的核心像素。几何导出证明使用 `sourceCommit`、`source` 和 `artifacts` SHA 字段；工具不产生 Release 或修改源课程。

```sh
PYTHONPATH=engine python tools/capture_bookends.py /path/to/hex-cup-v2.json \
    --output bookends --expected '{"fps":30,"introEnd":60,"outroStart":1266,"totalFrames":1371}' \
    --source-commit 813ef1e4aa9ff60406ffeee07cbf8638170d11fa --export-proof /path/to/export-proof.json
python tools/assemble_blender_shared.py bookends/manifest.json all-operations-proof --out full-proof
```

全操作共1206帧，全部键窗可见，1154个适用尺寸窗全部可见，930帧有物理键 cue 焦点（不表示历史键鼠输入），完整影片1371帧/45.7秒。独立验收比较241,727,349个保护像素样本，零变化；45个真实旧视口样帧也零差异。16个真实 mesh 快照、15类逐步几何负控及不可信时间轴均有验证。证据测试需要实际 host/raw 及固定 V8 文件（见 `tests/test_actual_course_routes.mjs`）。本地另外验证了 `cut.hero` 长副题换行候选，未把它或原生浏览器像素修复合入本次默认引擎。完整影片采用等比容纳原片头/片尾的960×810输出，这是试验画幅，不是现有正式网页视频规格的切换。

### 多物件公开课程迁移：三层开放书架（本地验证）

以正式 `courses/shelf/shelf.json`（31 步、6 章）同源实际导出验证 `ADD / D / BOUNDARY / CLEAR` 和轴向缩放、多对象的移动、应用缩放、模式进入/退出等。物件身份只用真实快照唯一名字、操作前/后活动对象（原执行器的末项）绑定；不按位置或 mesh key 猜测。非目标物体须保持实际局部网格、变换与世界网格，允许原生快照合法重分配 mesh key。独立/关联复制必须分别验证网格归属关系和实际世界位移。单面边界须有同一真实几何的选面四周边，而非仅数量相同；取消选择仅在原输入的 EDGE 模式等效路径明确时放行。

多物件课的独立尺寸/位移/选区浮窗显示真实活动对象名称；尚未创建者用「目标」，复制另列真实源对象。轴向尺寸是目标对象真实世界顶点的终态跨度，不是总装包围盒或单纯缩放系数。已编译 cue 焦点仍是等效推导，并非实际 GUI。活跃 G/S/D/R 的精确源 RGB 轴导引色由浮窗候选做逐行占用避让，保留模型/选区/特写/坐标轴；旧静态头和进度轨的既有叠加边界分别记录，不改变原始模型像素。

本地真实 32 个 mesh 快照、6 个物体、77 次旁观者几何对账和 55 个错误注入反例已验，93 张实际稀疏操作帧（每步起中尾）全部通过；31 步完整操作段为 2530 张、真实首尾共 2695 帧/30fps。旧八角笔筒重新导出 mesh/topology SHA 与原证据相同，复用 1206 个已采样原帧做新核心全部验证，45 帧重新合成与旧共享版逐像素一致。

注意本地书架帧中旧渲染器的6章之一存在多物体场景局部放大遮挡：第18步原目标被右侧板先命中。另有同源真实单帧候选，选择当前实际可见的层板上前缘可恢复细节，非详情窗/定位线区域完全一致。尚未改默认 `film.py` 或声称全课特写已经修复。正式 V4 仍保持旧发布，未用无音轨试验画幅替换线上影片；正式切换前仍需验证原始构建指纹、完整交付/网页契约及 Release 唯一登记。当前不触发批量升级。

跨课关联复制补证：同一固定 master 的 `desk` 实际 57 步原生导出中，第29/55/56步的三个稳定尾帧通过当前适配器 `Alt+D` 等效推导；源/副本共享 mesh key，真实 Y/Z 位移分别约 600/220/220 mm，全部旁观对象保持不变（最大世界顶点残差约 2.862e-8 m）。第57步独立世界几何核对表明只移动指定上层抽屉而非全部共享网格实例。仅验证这三个关联复制尾帧及真实几何端点，不代表整门办公桌教程已迁移。

独立跨课几何端点检查还发现：双抽床头柜实际 48/48 步、抽屉办公桌实际 48/57 步通过当前端点适配；办公桌9个拒绝是编辑模式轴向缩放（未假造等效按键）。这些只是在真实 Blender 导出上独立调用端点检查结果，不是完整原生RGB/GUI或影片验收。关联复制负控同步确认：把已有共享实例拆为内容完全相同的独立 mesh key，即使世界几何不变，也必须拒绝；现检查既有名称的共享网格等价分组及新副本的完整归属，而不依赖单个 mesh key 的稳定性。

全量实际验收：2530/2530 真实源帧通过，逐帧比较296,442,734个保护像素样本零变化；93张旧 `cut.viewport` 基准一致。5,159,062个原始轴色样本中，弹窗造成的覆盖为0（固定头/轨原有覆盖独立统计）。2528个键窗可见，2478/2478应有参数窗可见；第24步的源1961、1962两帧因无法安全放置而仅隐藏键窗（0.067秒），参数仍可见，没有整步缺失。关联等价组门禁修复后再次独立绑定2530帧，当前派生可视字段与已经合成的所有帧逐项相同，无需重渲原始几何。

真实 GUI 可信品牌与一次独立授权运行绑定：除软件、构建、案例及操作外，还须匹配 `sessionNonce`、收据 SHA-256、前后截图 SHA-256 以及运行器/观察器/参考程序三个源文件的 SHA-256。同版本、同操作的另一运行不得复用品牌；这些字段来自独立 host context，不能由课程、截图或收据自身事后补造。

办公桌最新跨课证据：原始 57 步各取起/中/尾 171 帧；连续抽屉片段 38–42 步 362 帧（12.0667s）。新增可证明的编辑模式轴向缩放仅限完全选中的 median-pivot cage、正向轴对齐对象变换、前后实际三角顶点对应；本次 9 步真实世界坐标端点误差最大 3.34e-8 m。64 张中间变化帧验证全场投影（不是独立活动对象轮廓或 GUI 实录），任何未验证的变体继续拒绝。按键和尺寸来自原 DSL/真实几何，所有 362 帧键窗可见、保护 RGB 像素 62,976,424 次零变化。

共享 Blender 静态顶栏按 pinned SVG 实际字体栅格测量三段文字，软件署名只在碰撞时右移，至少 12 个净空像素；不加高、不新增排版、不压缩文字。对于根本容纳不下的极长标题仍拒绝，而不是裁切。抽屉办公桌实测 creditX 320→345；修复前后 68 行以下 257,859,840 个像素样本一致，既有短标题坐标不变。测试 `test_actual_desk_edit_scale.mjs`、`test_edit_scale_projection.mjs` 使用 `BAMS_DESK_HOST_MANIFEST` 与 `BAMS_DESK_RAW_DIRECTORY`，其中中间帧测试需要真实变化中的第39步；`test_static_header_raster.mjs` 使用 `V8_OVERLAY_TEST`。

原有温室原生导演入口（手动验证，不是新的发布源）：`.github/workflows/arachne-directed-preview.yml` 最初只接受 n21-bench-reveal，现增加 n20-floor（见下）。复用 `scripts/arachne_native_render.mjs --mode directed-proof --camera-plan` 的同一原生视口，使用既有 Arachne 0.4.0 官方 Windows runtime、固定 V8 视觉模块、真实 GLB 和 ARCD；原逐件固定渲染路径和 full-release workflow 保留。顶栏固定课名、署名和全课主题「室内设计 / GLASSHOUSE」，章节标记仍在轨道。独立校验实际原生首交、完整 3×3 不透明锚点、实测细节尺寸及静态顶栏字形遮罩。此前 Windows 原生实拍的保留素材重新合成 30 张（28 个 reveal + 2 个 detail），全部通过，不等价于本次新 workflow 已在 Windows 跑完。这个入口仅上传 Actions proof；不能写入 Releases 或注册 Pages。

## 合法未知操作的可信分层（2026-12-26）

已编译的合法操作不再因没有等效人类路线而阻断整个共享影片。能力分流只依据独立编译后的明确操作及已声明支持的参数形态：支持的路线仍必须通过原有严格几何/选区/来源核验，任何矛盾都失败，不能捕获验证失败转成低等级。合法未支持的源步骤标为 `recorded-programmatic`（页面语义「程序化操作」），仅展示实际源命令、参数与对象，不显示候选快捷键或声称 GUI 实测。独立进程重算同源帧的相机、投影与选区并核对原始 RGB 绑定；这不是独立几何求解器。稳定端点及真实细节证明仍需通过，源时间轴不省略。原始 UTF-8 单帧检查回执和逐步证据统计内联已有 `shared-render-proof.json`，不是新的发布索引。

实际逐步末帧实验：书房椅 82/82 帧（76 等效、6 程序化），书房角 183/183 帧（177 等效、6 程序化）。全场景等效键卡仅 93/177 帧可安全放置，不能称作整课 GUI 跟练；本轮未切换任何课程的正式 presentation。旧书架 8 个 ADD/G/真实可见倒角代表帧重合成与原 PNG 字节一致。下一阶段针对密集场景应预留稳定信息区域，而非放宽遮挡门禁。

六棱笔筒第9步的局部 GUI 证据桥接仍为 opt-in 实验：同一冻结第8步 Blender 工程，真实 XTEST 按键 `E → Esc → G → Z → -0.075 → Enter` 的结果与课程导出有向面、边、选择和世界坐标一致；旧 `E → Z → -0.075 → Enter` 的计数相同但位移到 −X，被拒绝。通过独立 host、输入与源快照绑定的 `scripts/local_hex9_experiment.mjs` 只提升该步三个真实回放样本的 HUD 为「已实测」，明确标注「几何回放 · 非GUI录屏」。默认正式渲染入口不读取实验 GUI 回执，不把单步结论推广到其他步骤或 Arachne。

密集场景的键卡恢复：保持原候选布局和安全区域优先，只有等效推导的常规键卡无安全位置时才启用紧凑竖排，复用原 V8 字形、38px 键帽、至少 14px 字号，不缩模型或扩大顶栏。真实书房角 183 个末帧复测，84/84 个原压制键卡恢复，99 个既有画面和书架 8 个代表帧字节不变；逐帧新增 RGB 像素均限定在新卡区域，保护区变化为 0。默认外边距 24px，只有一帧采用 22px 外边距，12px 几何保护距离不变。无安全位置或未经绑定的对象仍不显示键卡。此为末帧抽样，非整课发版。

跨作品真实 GUI 等效证据：`verifyScopedGuiOperation` 在已有可信 host 边界内验证 E/I 单物件面选择步骤。陶瓷杯第7步实际 XTEST `I → 0.1 → Enter` 与独立 Blender 导出的 96v/160e/66f、32v/32e/1f 选区和世界坐标吻合；错误 0.2 参数计数相同但坐标偏差约 100.48mm，被拒。两张实际共享合成图标记为「已实测 / 几何回放·非GUI录屏」，旧六棱笔筒三张实际合成字节不变，互换跨课 host 和重哈希错误输入均拒。默认主入口仍不读取 opt-in 真实 GUI 凭据，未强行升级 Release 声明。

连续播放的遮挡与布局补证：书房角源2518–2971帧连续454张真实 GPU 渲染（15.13秒/30fps）。原末帧84/84恢复不能代表动画中间帧：旧布局该段仍有90张无键。增加同一 V8 卡片的水平并排回退，仅在普通和竖排位置都不合适时启用；同一步紧邻帧可优先延续已显示的水平卡位置，但每帧必须重新检查完整护栏、轴线、当前区域和卡尺寸。最终454/454显示真实等效键卡，39步挤出100帧位置恒定，333原画面字节不变；保护区域及417755个轴色像素无覆盖。不是 GUI 实测，也不是完整书房角成片发布；仍有少量位置变化（不以覆盖模型换取固定布局）。旧书架8帧保持原字节。实测回归在 `test_dense_hud_continuity.{mjs,py}`，实际相邻帧恶意位置/非相邻证据负控均拒绝其不当复用。

Arachne 原生真实界面边界：`verifyArachneUiRecording` 仅承认独立 host 锚绑定的实际 UI Flow 证据包、真实输入、官方矩阵手势、源/撤销/回放 ARCD 及有效 GLB 和截图 SHA。卡包 Y+5mm 的 7 节点、1816 顶点实际有效几何独立对账通过，13 种错误或重算摘要的语义反例均拒。`arachne_verified_ui_hud.mjs` 是明确的真实截图 opt-in 入口，复用原浮窗，不是新的渲染引擎，也不会在 `nativeSource` 上升级等级。两张真实界面截图的确认前/完成态各自绑定（前态不高亮 Enter）；模型与界面排除框为保守人工测量的本案例范围，未声称普适自动布局。旧书架实际8帧不变。默认正式影片仍不读取实验录制凭据。

### 正式共享成片的操作证据与网页

显式 shared build 的完整成片 proof 必须匹配课程源、完整帧序列、操作
manifest、实际影片 SHA；只有通过绑定后才投影操作等级到现有网页。
程序化步骤的实际命令可供复盘，但不显示未验证快捷键，不给按键成功反馈；
等效推导保留原操作路线。没有完整 proof 的旧播放器仍沿用原课程显示，
不将局部截帧实验当作正式发布证据。书房椅候选 82 步中 76 步等效、6 步
程序化；云端完整影片与真实浏览器验证独立于本地候选测试，未切换公开目录。


### N20：原场景导演路径的真实迁移实验

原来的正式全片工作流固定 `--seconds-per-part 1`，不会传入相机语义计划；
合并校验及全片播放器也都按 1 秒/状态核对。导演章节工作流则曾仅接受
温室的16件长凳章节，拒绝已有的数值布局前缀。网站的旧片摘要不能代替
原生导演重渲染。现复用同一个原生渲染器和已有语义计算，增加严格验证的
首章布局入口；只接受完整第一章、唯一匹配的布局族、与真实注册 GLB
世界包围盒一致的尺寸及位置，拒绝篡改相机/范围/参数/源哈希的计划。

`n20-floor` 由原始 ARCD/ZIP/GLB 派生，不改造型、不遗漏状态；71 件原
状态组成 310 次真实采集、620 编码帧，25.833 秒（旧固定片段71秒）。
3种代表首件第6/10/14件、行间距3 mm、错缝首件长度差600 mm，其余
55件按每件2捕捉帧快速生长。原生候选仅声明形体、绝对尺寸及位置，
不把等效菜单或条件N键冒充历史输入，也不把UV、材质或几何拓扑
自动提升为GUI实测。完整作品1195件、16章、188398三角面，原工程哈希不变。

本地两次实际渲染：第一轮19/200个代表帧缺入口卡、14/310个帧缺尺寸，
根因是静态头部真实遮罩到63px、旧卡片却从217px开始。第二轮沿用同一
渲染布局和真实alpha护栏，把卡片安全区域从实际遮罩推导至80px：
入口200/200、N及位置各200/200、尺寸310/310、布局语义256/256。
候选接口真实网页1280及390px两次跳转第6件，未出现横向溢出或JS错误。
本地完整注册场景片头复用既有hero布局，72张实际原生RGBA、3秒、15°，
全部帧对账；720p展示样片把960×540片头缩放后编码，原620个教学帧
stream-copy、合并后692个解码帧与两段输入逐帧一致。

复现（外部官方 runtime 0.4.0、V8 git blob 590ad52aaef95db5e66cc5150ce9d190803174a6）：

```bash
python scripts/arachne_full.py --root . --scene n20 --out /tmp/n20-inputs
python scripts/arachne_director_plan.py /tmp/n20-inputs/steps.json /tmp/n20-inputs/camera-plan.json --layout-prefix
python tests/test_arachne_layout_prefix.py /tmp/n20-inputs
node scripts/arachne_native_render.mjs --mode directed-proof --input /tmp/n20-inputs --archive docs/media/arachne/n20/scene.arcd --runtime "$RT" --runtime-descriptor "$DESC" --v8-dir "$V8" --out /tmp/n20-native --start 1 --end 71 --width 1280 --height 720 --camera-plan /tmp/n20-inputs/camera-plan.json --detail-steps auto --native-placement 1
python scripts/arachne_director_verify.py --input /tmp/n20-inputs --render /tmp/n20-native --out /tmp/n20-proof --require-transition --require-hud-backdrop --v8-dir "$V8"
```

新增注册场景片头是现有 `arachne_native_intro_capture.mjs` /
`arachne_native_intro_compose.py` 的明确源码绑定模式
`--registered-scene-input`，不伪造历史事务报告。N20本地实拍使用经
SHA核验的官方Linux CI归档，具体sourceCommit为33470d940a1320e71ec06b82cf1d9b911e504a4d；
该片头模式仍需按现有精确runtime allowlist 使用，不能据此宣布所有平台已通过。
**当前产物仍为一章原生验证样片，不是完整1195状态正式Release。**
完整新导演发版必须迁移旧固定秒/状态的分片合并与播放器寻址契约；
按实际每步编码帧区间生成导航，不能把一章片冒充整课或另建发布索引。

独立成片验证确实已通过：16/16代表件锚点、310/310实际相机读回、
三件独立相机特写最小放大率1.4907×、模型遮挡0、620编码帧与原生
捕获最大缩略图误差1.76794（阈值6）。空标题带56帧以真实透明alpha
检查、固定V8背景逐像素复算、真实字形及遮罩合成复核，RGB平均误差
0.52880（阈值3），并拒绝移除遮罩或移除字形的负控。证据摘要位于
`workbench/arachne-course/scene-observation-audit/n20-*-proof.json`。

### 收敛正式入口、时间轴和发布（2026-12-27）

同一原生渲染器现在必须明确选 `legacy-fixed` 或 `directed-proof`：
缺导演计划、给导演注入旧固定时长、删除要求的局部特写均拒绝；既有
历史影片仍由固定路径解释，不允许新版计划偷偷回退到旧渲染器。
完整章节规划优先复用已验证的精确布局前缀，只有明确不适用才采用
通用章节计划（索引记录原因）；原始几何或源证明错误不能被吞掉。
未知且无可靠重复证据的状态不被强制快进。

- `arachne_director_plan.py` 对真实 N19/N20/N21 的 13/16/15 个分段独立重新
  规划、复核。829/1195/1505 个源状态均保留（包括 N21 材质末态的显式
  固定分段）。V1 的 17,652/26,024/29,872 编码帧，V2 改为
  13,252/14,604/17,252（552.17/608.50/718.83 秒），仍完整覆盖原状态。
  V2 优先保留已验证布局；补充同一原生 add 回执内实际 GLB 有序位置和
  三角索引模板相符的重复构造，保留首末件、材质变化、尺寸与旋转极值。
  不依赖名字、不把模板相符冒充 GUI 实测，历史 V1 索引可复验。
  前述数字为验证过的计划时长，不是完整成片。
- proof-only 工作流的 `chapter_start`（默认 0）可在 all-chapters 场景中
  选择一个确切章节起点，`render_all=false` 即只渲染这一章，
  不合并、登记或发布为完整场景。完整合片保留原始章节索引和正文清单。
- 新的 proof-only 工作流可对 N19/N20 全章节规划、逐分片独立验证并用同一
  bundle 合片；默认仅规划，不能公开发版。N21 的材质末态衔接采用下节的
  显式 proof-only 实验入口；真实完整 N21 尚未通过原生运行验收。
- 现有 `frame-manifest.json` 统一承载半开编码帧区间，章节/播放器/发布
  验证都消费同一个时序；固定历史兼容、不同宽高格式只有同时间轴才同步。
  已编码快进的影片不再次叠加旧 4× 或旧观摩摘要。真实完整分片证据保留；
  导演合并清单只保存消费者需要的绑定字段，统一 16 MiB 证据上限，
  超限在生产阶段拒绝而非发布后才失去逐步导航。
- 只有 `arachne-publish-existing.yml` 保留公开写入口。原 full-render 工作流
  不再直接创建未登记 Release；替换已有场景当前指针必须给出明确旧 tag，
  公开前及写索引时比较，保留历史资产，杜绝覆盖并发升级。proof-only 导演
  产物明确 false，现有正式发布不会接受缺失或 false 的资格字段。
  片头可变时序契约已经测试，正式导演发布尚未启用。
- 同一 proof-only 工作流的 `intro_only=true` 可单独生成 all-chapters 场景
  的 72 帧真实成品旋转，只使用官方 Windows 0.4.0 安装校验及其发布
  文件清单中的 CLI SHA；不需重渲正文。不注册新发布源，Windows 原生实拍
  仍须验收。播放器在支持逐视频帧回调时由实际编码帧驱动当前操作，
  不再靠低频 timeupdate 猜测快速变化的部件；无回调时仍用同源时序索引。
- `arachne_publish_existing.py preflight-directed-intro --bundle BUNDLE --derived INPUT`
  只读核对完整合片的前缀、正文和全片解码摘要，以及实际第0帧封面。
  预检通过不等同于正式发版资格；原生捕获、分片和受信云端来源仍须验证。

真实 N20 第二章（72–101）采用同一导演入口，预建前71件，162次原生采集、
324编码帧、13.5秒。第一次独立验收因墙面特写1.092×不达1.25×失败；
复用既有 V9 auto 细节布局重渲后为1.371×，保持原阈值和真实第二相机，
模型遮挡0，324帧解码最大RGB8缩略图误差1.752，透明顶栏实测64px带
背景字形检查通过。严格 `shard --directed` 产生可变时序proof-only分片，
并以实际样片验证原有验收器。绝非完整 N20 Release。完整计划和真实分片
摘要见 `workbench/arachne-course/scene-observation-audit/*chapter*proof.json`。

### 共用纵切验收（2026-12-27）

保留三个真实建模来源，不新增课程 DSL、发布索引或几何执行器。网页主题
由现有 Studio 主题派生；`film_timing_query.py` 只读投影既有 Blender
回放、程序化拍摄点、Arachne 帧区间；`teaching_facts.py` 从既有证据
提取可展示事实，未知不补造。程序化未单独采样的事件不冒充独立画面；
原生 CLI 成功不冒充 GUI 按键实测。正式 Blender 播放器暂未切换到新
时间查询接口。真实 N20 历史正式片 1195 状态、390/1280px 浏览器
验收，抽查首件、40/41、末态定位，无横向溢出或 JS 错误；原片未重编码。

每日规划同时检查登记资产是否实际存在且摘要/大小匹配。独立的
`studio.py import-source` 命令不属于正式出片入口：只有严格限定 AST
投影相同、历史发布源码 SHA 可独立查证时，才允许复用旧输入收据；不改
完整构建或打包的原始身份。实际 16 门发布资产核查后的计划为 0 门待渲，
非独立生产代码或真实课程输入变化仍触发升版。

N21 显式 `--material-annex-proof 1` 允许固定材质末态拼接导演分片，
只在 proof-only 路径禁用 B 帧以避免时间戳接缝错位。独立实际 FFmpeg
26 帧小型混合夹具验证解码帧序列一致；旧固定模式默认不变。
这不是完整真实 N21 影片，也没有打开公开发布资格。

办公桌和双抽床头柜用 Blender 4.3.2 实际导出、共用视觉层抽验：
105 个原操作、117 张实渲帧、24 项独立特写通过。正式 5.2.5 整片、
正式发布切换和真实完整 N21 尚未验收；不写正式课程发布记录。

### 实片纵切：原生片头与导演段使用同一时钟（2026-12-27）

`arachne_v8_bundle.py attach-intro` 可接收已独立核验的首章分片或
完整导演合片，重新调用既有 registered-scene 原生片头合成器。先
按源归档/解包 GLB/相机/每张 RGBA 摘要验证，再以正文分辨率编码
72 帧无 B 帧片头、stream-copy 合并；逐解码缩略图全序列一致才通过。
原段不重编码，原状态及样本时间区间整体偏移72帧，首帧封面由合片实际
解码得到。首章片仍为不完整的 directed-part、所有输出 proof-only，
不得写正式 Release。旧固定影片和原始发布索引不变。真实注册场景
N19 的缺失历史 snapshot JSON 已通过绑定的 tutorial.zip 逐累计状态
核验，最终 archive 注册 GLB、摄像机、PBR 均独立匹配；片头允许这种
明确标记的已验证 checkpoint fallback，不把它称为真实历史录像。

真实 N19 首章 1–3/829：48 张原生正文帧、96 编码正文帧，另72张
15°实际原生旋转，共168帧/7秒。初次 detail gate 为1.1608×而失败；
使用既有保留区内 370×208 像素特写、按真实第二相机投影收紧但
不裁掉目标（原752×423主画面不再缩小），独立最小1.2591×、
遮挡0；原生正文96帧与捕获最大 RGB8 MAE1.6693，片头编码
72帧2.1312，全168解码次序准确。新 tight-native-v1 策略在 manifest
明示，历史布局验证不变。完整三场景导演生产仍未验收。

```bash
python scripts/arachne_v8_bundle.py attach-intro --input "$INPUT" \
  --bundle "$VERIFIED_FIRST_SHARD_OR_MERGED" --capture "$REGISTERED_INTRO_CAPTURE" \
  --v8-dir "$PINNED_V8_DIR" --out "$PROOF_WITH_INTRO"
```

真实 N21 末态诊断：固定末两件48帧＋192块玻璃材质派生末态24帧；
透射率从0到0.94、原始物件数1504不变，使用已验证 native capture
按 no-B 策略诊断编码后72帧逐一对账，最大RGB8 MAE1.769。
旧 B帧正文与 no-B末态直接混片失败，仍不能跨编码策略混用。正式
末章1662张原生捕获尚未运行，不宣称已验证导演完整衔接。

正式共享 Blender 发版前 `formal_viewer_timing.py` 校验现有影片 SHA、
时间查询、实际网页的3D时间轴、逐步控件、cue 停止点；不建第二个索引。
实际 shelf V6 31/31步骤、160/160 cue；sink 38步/3456个操作帧与
冻结 compiler 时间轴一致。Chrome 390/1280px 用实际登记静音影片实测
首尾及步骤边界，旧影片未动。

第二章进一步暴露两种反例：竖直窗洞墙边件在横幅特写里只有
0.927×，原相机距离为主相机0.808倍，也未达到既定0.8门槛。
改为按真实投影选择横/竖特写（竖件240×320像素，保留原752×423
主画面、仍在10.5%面积及安全间隙内），收紧已含安全边界的相机
附加余量，重新实渲60原生帧/120编码帧，最小1.4352×、零遮挡、
最大RGB8 MAE1.8578。首章在同一新策略上亦重验通过。
完整导演章节工作流现在显式传已有 chapter-index.json，按经独立
复核的全课 encodedFrameCount 画章节轨和时间，不再各分片归零。
合片拒绝缺失/错位的全课 presentationClock；两章真实片段分别
映射[0,96)、[96,216)，总正文17652帧/12:15.5，尚非全课实渲。
片头是独立成品预览，正文保留建造时钟，网页绝对媒体时钟仍以
实际编码区间偏移72帧，同一事件不复制。

程序化实课 N29：原始ARCD/GLB 与12个原始检查点完全一致。
已有材质引用实际查找唯一具名材质，拒绝不明确的逐面既有材质映射，
显示真实色值而非伪造输入。显式 source clock 只在每个源事件均对应
独立采样、原始视频摘要/事件修订/检查点均匹配时复用；稀疏课不
冒充逐件回放。原318帧正文加72真实旋转片头共390帧/16.25秒，全帧
合片对账；原机位报告重新绑定每态，避免薄壳服装高角度背面剔除错觉。
原片/新正文/含片头三轨网页真浏览器两宽跳转同一事件，旧Release不变。

N24 复古收音机原始58操作：较新0.4.0重放把8个 autoBevel uvLayout
值归一化，BIN未变但整GLB摘要不能通过。保留原版 evaluator 精确还原，
当前原生视口和同一视觉合成器只读取这些检查点；独立源报告重绑定
相机与58个检查点，避免自动机位只展示背部。新增已实际核验的
duplicateObjects 与 autoBevel 描述（宽度是配方请求而非实测边宽）。
原58次原生状态、1584帧正文加72原生旋转片头，1656帧/69秒全解码
一致；57/58定位，2个浮窗如实抑制。独立运行时及相机报告绑定
进入既有 archive-preview 入口，未建立新生产引擎；分阶段实际实跑，
wrapper 参数与借用实际产物的编排负控通过，不声称 wrapper 又全量重跑。

双抽床头柜正式工具链完整本地验收：Blender 5.2.5 固定包 SHA，
V8 固定 blob，3908帧/130.267秒 (90片头、3713操作、105片尾)，48/48
步骤、428/428独立局部特写、54个解码采样最大RGB8 MAE2.00625，
231/231暂停点；Chrome145桌面/手机实际播放及 1/24/48 跳转均通过。
因此仅 nightstand sidecar 切换 shared；真实最新18项 Release 元数据
核验后，16门正式课程规划为15门复用、nightstand V6待自动生产。
不覆盖历史V5，不声称新Release已经发布。

历史服饰课程的网页也读取唯一 Release 登记的 `final.arcd`：内嵌 GLB
摘要、全部原生配方顺序、源事件检查点与实际源码行须对账。只把配方中的
截面、偏移、选区及材质请求作为教学参数，不执行 Python、不宣称 GUI
实测。N26/N28 直接复用已公开恢复报告的真实部件包围盒；其余历史课
仅在单网格状态且目标确实为该网格时使用现有报告尺寸，多网格局部
证据不足则省略尺寸。完整影片、源码、旧 Release 和登记表不变。
Pages 只暂存小型原档用于校验，不镜像大型展示证据 ZIP 或将原档写入
生成网页目录。
