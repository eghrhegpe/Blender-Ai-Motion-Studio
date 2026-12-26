# 跟练播放器与课程资产解耦

[站点契约](SITE.md) · [架构边界](ARCHITECTURE.md) · [发布与 CI](RELEASE-CI.md) · [文档索引](INDEX.md)

> 状态：已接入 `site_build.py` 与 Pages（2026-12-22）。11 门已发布课程全部由最新播放器壳 + 已发布版本课程数据 + 原样媒体派生；仍需 Blender / ffmpeg 的只有课程重新生产本身。离线 Release 的 monolithic `index.html` 保持可独立运行。

目标是把在线跟练页拆成可独立升级的三层，让“改一个按键文案或 CSS 边距”不再经过 Blender 与视频编码器：

| 层 | 内容 | 更新成本 |
| --- | --- | --- |
| 最新兼容播放器 | 共享 HTML 壳、CSS、播放器 JS、出招表、偏好设置 | 改源码后重新生成 `_viewer/<fingerprint>/`，不需要 Blender / ffmpeg |
| 版本化课程数据 | `lesson.data.js`（`window.MOTION_LESSON_DATA`，schema=1） | 与已发布视频同步派生，包含控件表 `keys/hints` 与几何快照 |
| 不可变课程媒体 | `lesson.mp4`、`cover.jpg` | 字节原样复制并校验 SHA-256，不重编码 |

离线 Release 保持原样：`engine/page.py` 仍生成自包含 `index.html`，其 DOM 与运行时复用 `viewer_shell`，避免离线与在线两套播放器漂移。

## 发布口径：源码、播放器与课程产物

每次 master 推送都会自动运行 Pages：课程详情使用当前源码；跟练中心和外壳的版本、步数、章数来自已校验的实际播放器数据，当前源码不同会提示「源码已更新」。无法解析的旧播放器不借用当前源码计数；兼容回退会显式标记，site-manifest.json 的 published 段给出 source_state 和 player_state。

CSS/JS、站点模板修改自动重新派生兼容的在线播放器，无须渲染视频。改建模步骤、时间轴或几何时，必须生成同版本视频、几何与回放数据后登记新课程产物；只有 master 推送而没有新产物不能算新版课程上线。在线-only 资产从匹配文件哈希的构建回执登记 course_sha256；无回执的旧资产只在 HTML 和视频均与同版本 Release 完全一致时借用其历史源码身份，否则安全回退。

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
- 第一轮五门服饰的 `cover.webp` 均来自已有真实原生渲染（N26 随后已切换至动态片头首帧）：N26 全幅 960×540；N28 来自三视图材质行正面一格；N29/N30/N31 为材质行左首视图。后三种与 N28 均由 768×768 真实渲染格缩至 540×540；WebP 保存不改模型，原图仍保留。原始 PNG SHA-256 依次为 `e4c2485f34b1b0237769bea670814cfc6cc5a8b47a1fe7bafb2c225a77cc8185`、`32a30cf296263b939523e1cc2f098a0bf5fcc10bc8c588908a66d1065d38348b`、`119f30e8b1ae633078ecf3e6415f69508da356a8e4304ba8907d7fedc43e9d9c`、`b4bffef6c4fac536b9c3416c496dd4a0ac09cdec58515f162b59c7e51d748d1b`、`efac28265a1e0a5ef85a21a9a716c960607200caf11790226dcc494664c8ea53`。以 `artifacts.index.json` 的媒体摘要为发布准绳。
- Blender 正式影片原本就有随视角变化的 XYZ，现在正视/俯视的标签重叠通过 `engine/view_axes.py` 修复；只动视口角落，原概念首屏、模型、按键和局部观察均保留。旧发布不因为这一视觉小改动自动重渲。

这一步不把三套回放引擎假称为同一执行器：区别仍有真实原生事务、逐件配方重建、正式 GUI 等效跟练、程序化抽样。持续收敛共享教学表达；每一次发布只针对选定课程，并以实际证据验证切换后的教学内容。

## 动态概念片头与目录封面（补充）

完整教学轨的 `intro` 角色必须同时声明 `intro_frames` 与 `intro_source_sha256`；源 geometry 轨照常验证，拼接后帧数、时长及所有被解码的前后帧严格一致。片头不增加课程步骤：N26 72帧/3秒，后接原 765 帧；浏览器按轨道减去片头帧数再定位原事件，第一步主动跳转到 3 秒。原版轨仍可播放。

正式 Blender 课程的概念封面由 `engine/page.py` 的 `hero(1)` 输出。目录旧的 repo cover override 优先于发布封面，曾使 T恤D 和 JK裙显示普通模型或中间阶段，第一帧本身并没有退化。本轮从已核验 V3 / V2 的真实 `lesson.mp4` 第0帧无损缩放为1200×675 WebP，未重渲、未修改课程。归档 JPG SHA（供对照）分别为 `348f4423cc939771150a07218eb265d38a15c2f875f0b42d08ee3398fac80f55`、`675fb3aef100d79389603daf5cdef31699ce397fec2100ec7ed290013b2bc690`。JK 现有发布 V2 标示 76 步，当前大纲有 85 步，封面忠实保留已发布版本，不冒充新片。保留蝴蝶结、陶瓷杯的有意精修 override；以后默认使用已验证的成品概念首屏，只有明确的精修图才应覆盖它。


## 教学成片统一呈现接口（隔离实验，2026-12-26）

当前有两个实际成片入口：Blender DSL 的 `engine/film.py` / `engine/cut.py` / `engine/render_plan.py`（960×810 模型视口 + 480×810 固定右栏），原生 Arachne 的 `scripts/arachne_native_render.mjs`（固定 upstream `lesson-visuals.mjs` Git blob `590ad52aaef95db5e66cc5150ce9d190803174a6`）。不要把一个入口的视觉改进误称为另一个入口的线上更新。

本实验在 `scripts/arachne_floating_hud.mjs` 复用 pinned V8 overlay 实际生成的键帽、卡片、引导线和文字。标题区仅作品/当前操作/可信等级及章节；按键和尺寸分别进入浮窗。真实定位点可用才画线，否则使用无引导卡；无安全空间保留证据而不强行覆盖当前目标。归档候选只展示形体入口、未实测的原始路径，不亮起键帽。`scripts/blender_verified_hud.mjs` 已使用同一浮窗模块与真实 Blender 4.0.2 回执及截图验证 `S → 0.25 → Enter`，不能用 Blender 回执冒充 Arachne GUI 实测。

给 Blender DSL 接入的最小边界（尚未接线）：`film.frame()` 的真实 `gpu.render_terminal` 结果、`overlay.editstate`、同一相机 `right/up/eye/zoom/origin` 与目标投影，在画旧品牌顶栏和 `cut._lesson_panel` 之前导出。保留原真实选区、几何/倒角特写和坐标轴。`lesson_ir.sample` 和 `viewtime` 提供时间轴，生成现有 V8 `f`/`plan`/`r` 观测数据，调用同一个 `floatingHudOverlay`；不裁切已烧入旧 UI 的成片、不重复标题/按键、不重建导演系统。当前 Blender GPU 读回为 RGB，保持真实底图；真正有原生 RGBA 时才可复用 V8 背景和 alpha 空白判定。真实 GUI 状态必须有 independently verified receipt，不从编译器键帽推断已实测。八角笔筒 `hex-cup-v2` 未进入正式发布索引，需兄弟会话真实构建资产或统一入口实跑后验收；不将实验 UI 宣称已上线。
