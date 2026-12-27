# 教学门户静态站：从仓库源声明式派生

[项目首页](../README.md) · [知识中心](LEARN.md) · [教学设计](LEARNING-SITE.md) · [架构边界](ARCHITECTURE.md) · [发布与 CI](RELEASE-CI.md) · [素材出处](SOURCES.md)

站点不保存第二份内容。本页是静态站生成器与页面契约的唯一属主：页面生成、导航、URL/跳转、以及跟练镜像三态的页面表现与生成契约。Runner、工作流、缓存键、发布清单生产与资产传递/回源以 [RELEASE-CI.md](RELEASE-CI.md) 为准；教学门户的历史设计见 [LEARNING-SITE.md](LEARNING-SITE.md)（设计基线）。所有页面都由 `site_build.py` 从仓库现有源派生，只读标准库，不联网、不引入 Node 或第三方静态站框架：

```sh
mkdir -p release-assets
python scripts/site_build.py --no-releases --release-assets release-assets --out build/site-preview  # 与 Pages 同参的本地预览（产物归入 build/）
python scripts/site_build.py                       # 生成 _site/（已在 .gitignore；默认可丢弃临时输出）
python scripts/site_build.py --check               # 在内存里重新派生并与默认输出逐字节比对，过期则返回非零
python scripts/site_build.py --out DIR             # 写到别的目录
python scripts/site_build.py --no-releases         # 忽略本机 releases/（云端 / 公开构建）
python scripts/site_build.py --release-assets DIR  # 装配已校验的跟练资产（目录布局 DIR/<tag>/<文件>）
python tools/verify_goblet_online.py --chromium /usr/local/bin/chromium   # 线上 Goblet 真实浏览器验收（390/420/1280）
```

`_site/` 与 `build/site-preview/` 都是可重新生成的临时预览，不是公开发布出口；公开门户的唯一出口是 GitHub Pages。默认构建会把本机 `releases/` 归档链接写进页面，仅供本机预览；对外预览/验收统一使用 `--no-releases --release-assets release-assets`，页面不出现任何本机归档链接。`scripts/course_library.py` 生成的 `releases/index.html` 只用于浏览本地历史归档，不是公开课程库。产物全部用相对链接，整个输出目录可以离线拷贝（跟练页页需要的 `lesson.mp4` 在 ready 时一并复制进 `practice/<id>/`）。

## 三种学习入口与证据边界

| 学习者目的 | 实际入口 | 可以声称什么 | 不应混称 |
| --- | --- | --- | --- |
| 开始跟练 | `practice/index.html` → `learn/<id>/index.html` → `practice/<id>/index.html`（DSL 课程、镜像 ready） | Blender 实际执行的快照与按键/选区教学演示；可在 Blender 跟做 | 网页不会读取或校验学员本地 Blender 的实际操作 |
| 查看制作过程 | `courses/<id>/index.html`（`kind=procedural`） | 原始脚本、事件和采样时间轴与成片绑定；可定位源码、跳转成片 | 不等于原生键鼠录制或已证明的 GUI 快捷键等价操作；仅有摘要记录不能称完整过程 |
| 观看作品成片 | `courses/index.html#cat-scenes` → `arachne/<id>/index.html`（单件作品详情） | 按已登记的原生工程与素材展示短片、部件阶段或已核验全片 | 派生部件顺序不等于原始全局操作栈；没有全片证据不显示全量影片 |

程序化课程在课程库可见性仍由 `courses/manifest.json`、`catalog-entry.json` 控制，使用 `tools/build_procedural_player.py` 与 `engine/procedural_contract.py` 校验。无匹配媒体则显示 unavailable；校验失败显示 invalid_evidence，并明确不提供播放；不生成虚构的跟练入口。Arachne 画廊由 `scripts/site_arachne.py` 从 `docs/media/arachne/catalog.json` 及唯一发布清单 `releases.index.json` 的 `arachne_full` 切片派生；已有短片与对应完整影片独立登记，无完整媒体的项目不冒称已上线全片。

横屏/竖屏、短片/完整片、源码分屏/纯操作画面都是**同一作品的展示变体**，并非新增课程类型。来源、步骤覆盖及时间对应有差异时分别标示，不以长宽比或视觉风格决定证据等级。每种入口可以使用现有独立播放器，不强行合并渲染器。

## 收敛后的学习入口与界面预览

主导航只保留首页、全部课程、知识中心、作品实践四个学习入口（由 `site.json.nav` 声明）：首页负责发现作品与开始学习，课程库负责课程总目录，作品实践承接独立变体任务。学习路线不再是独立整页，而是内嵌在课程库顶部的轻量顺序推荐（旧地址 `/paths/index.html` 保留为跳转壳）；课程详情是每门课的唯一说明与学习决策页；跟练中心只列已发布的 ready 课程，学习者从首页、课程详情或跟练中心进入 `learn/<id>/index.html` 播放器壳；`界面预览` 固定放在页脚（`presentation/index.html`）；`docs/LEARN.md` 输出为 `learn/index.html`，即知识中心。

| 入口 | 输出 | 唯一事实源 |
| --- | --- | --- |
| 首页 | `index.html` | `site.json` 的 `home` 声明 + `courses/catalog.json` 类别 + 本课 `catalog-entry.json` + 可见课程源 |
| 课程库（唯一课程总目录） | `courses/index.html` | 类别定义与本课 `catalog-entry.json` + 各课程 JSON（自动发现）；顶部内嵌 `courses/paths.json` 路线推荐，并提供无脚本难度筛选（`data-level` + CSS `:has()`） |
| 跟练中心（已发布课程快捷入口） | `practice/index.html` | 镜像状态：只列 `ready` 课程并链接到 `learn/<id>/index.html`；不重复未发布课程目录，不放大图或界面预览 |
| 播放器壳 | `learn/<id>/index.html`（仅 `ready` 课程生成） | `course_library` 路线顺序 + 已校验/派生的 `practice/<id>/index.html`（iframe 嵌入）；只列已发布课程，提供上一门/下一门与课程切换器 |
| 界面预览 | `presentation/index.html`（页脚入口） | `site.json` 的 `presentation` 声明 + `engine/themes/*.json`（声明了才生成） |
| 作品实践（独立创作） | `projects/index.html` | `courses/projects.json` 启用发现、本课 `projects.json` 登记任务（声明了才生成）；每项只保留目标、技术要求、检查清单与先修课程链接 |
| 知识中心 | `learn/index.html` | `docs/LEARN.md`（走普通文档管线，slug 为 `learn/index`） |
| 已合并旧入口 | `paths/index.html` | `site.json.redirects` 生成跳转壳 → `courses/index.html` |

开发者与参考文档保留为顶栏分组菜单（`<details>` 纯 HTML，无需脚本，包在 `.nav-docs` 里；当前分组带 `aria-current="true"` 高亮）：桌面端两个菜单去掉外层边框/内边距，与主导航同字号、同一行靠右；宽度 ≤980px 时品牌与两个菜单同一行靠右、主导航独占下一行横向滚动，下拉菜单相对顶栏铺满并留在视口内（320–1440px 均无重叠或溢出）。`dev/index.html` 是开发者文档总览，按顶栏「开发者 / 参考」分组渲染带自动摘要的文档卡片（摘要取 Markdown 第一段正文，其余归「更多工程档案」），`README.md` 归到 `dev/README.html`；`docs/*.html` 等文档页统一包进 `.doc-page` 并带「开发者文档 / 分组 / 源文件」面包屑。Markdown 表格生成时包进 `.table-scroll` 且每个 `<td>` 带 `data-label`，宽度 ≤640px 时表格改为带列名的纵向卡片、代码块换行，避免窄屏页面横向溢出（不再用脚本）。

## 派生关系

| 输出 | 唯一事实源 | 复用的现有逻辑 |
| --- | --- | --- |
| 首页五屏 | `site.json.home` + catalog + 课程源 + `projects.json` | 标题/步骤数/分类/封面/发布状态全部派生；顶栏主按钮直达课程库；首页只做精选与直接开始时不再铺方向卡、能力卡或四步流程 |
| 文档页 `*.html` | `site.json.docs` 指向的 Markdown | `scripts/site_markdown.py` 单一纯渲染器，站点生成器仅传入链接解析； `slug()` 与 `test_docs.py` 的 GitHub 锚点规则一致；链接与 `#锚点` 改写到输出布局 |
| 课程库 `courses/index.html` | 类别定义 + `courses/<id>/catalog-entry.json` + `courses/<id>/<id>.json` + `courses/paths.json` | `course_library.load_catalog` / `difficulty` / `source_meta`；唯一课程总目录：头部一行标题 + 课程/题材/在线数量 + 内联 CTA，顶部路线只保留路线名、难度与课程顺序（三条路线说明合并为一个折叠项），难度筛选、题材锚点与「难度说明」折叠项同一工具栏；卡片展示学习难度词义、操作量降为次要工程指标 |
| 课程详情 `courses/<id>/index.html` | 同名课程 JSON + 清单 + 镜像状态；可选 `courses/<id>/selection.json` 方法选型、`courses/<id>/judgment.json` 专家判断卡；本课 `projects.json` 中的任务；`paths.json` 的路线邻接 | 桌面宽屏（≥1000px）为双栏：左栏吸顶课程概览（面包屑、标题、难度/步数/章数标签、摘要、唯一主操作按钮、成品封面、路线上一门/下一门），右栏为唯一学习主列：课程章节（不再有重复的「学习目标」里程碑；第一章展开真实步骤与结果，其余章折叠为单行标题，`result`/`prep` 只在展开后的正文出现一次）→ 独立实践（目标→检查条件）→ 默认折叠的练习检查清单 → 默认折叠的「课程文件与发布包」唯一文件清单 → 默认折叠的工程验证记录（完整专家判断卡）。主操作按钮就是学习者唯一入口：`ready` 时顶部直接打开播放器壳 `learn/<id>/index.html`；镜像受限时进入自身降级说明页 `practice/<id>/index.html`；没有跟练时跳到文件清单。离线 ZIP、成片、模型与回放只在 `#releases` 列一次，不再保留底部「开始学习」三卡；未就绪课程的降级说明页只直链主下载项（离线 ZIP/成片），其余文件回到课程详情 `#releases`；降级页使用无全站 chrome 的窄壳（保留面包屑与返回课程详情，不重复 header/nav/footer）。手机单栏顺序为概览→章节→独立实践→检查清单→文件清单。方法选型操作量由 `course_library.selection_stats` 实时统计，坏文件直接报错 |
| 跟练中心 `practice/index.html` | 镜像状态 + 可见课程源 + `site.json.practice.mirror_budget_mb`（当前 850 MB）+ `practice.split_viewer`（当前开启） | 只列 `ready` 且未超出镜像预算的课程（链接到 `learn/<id>/index.html`）；按学习路径顺序优先纳入预算，预算外的已发布课程不复制 viewer 资产进 Pages，生成“仅提供 Release 下载”的降级页；不列未发布或降级课程进入跟练中心 |
| 播放器壳 `learn/<id>/index.html` | `ready` 镜像 + 可见课程源 + `paths.json` | 无脚本外壳（iframe 指向字节校验后的 `practice/<id>/index.html`）；不重复全站页头导航与页脚，返回入口由 `learn-bar` 的课程详情链接、上一门/下一门与切换器承担；顶部显示当前学习、上一门/下一门（按路线顺序）与只读已发布课程的切换器；未发布或隐藏课程不进入切换列表；页面标题/描述按课程唯一派生以便通过去重审计 |
| 封面 | 取图顺序：① 当前影片绑定且核验的精确帧封面；② 已校验 `ready` 镜像的最新 Release 封面（`practice/<id>/cover.jpg`，见 [media/README.md](media/README.md)）；③ 仓库备用小图；④ 都没有才渲染分类占位。仓库小图两条来源：有预览片的课直接用它自己片头的标题帧（`build/<id>/preview/frame-00.png`，与 `cup.webp` 同做法，不要重排字）；只有渲染图的课用 `python3 tools/make_course_cover.py --still <渲染图> --eyebrow "BLENDER / 建模练习" --title … --subtitle … --note … --out docs/media/covers/<id>.webp`。发布包里的 `cover.jpg`（`release-assets/` 不入库）核验并镜像后自动在 Pages 生效，无需重复转存。影片精确帧用 `--film --course --release --source-video-sha256`，宣传合成影片截帧需显式 `--composite`，不添加精确帧来源记录。编排时别把 `courses/<id>/<id>.json` 的 `number` 当唯一编号——`bow`/`desk`、`lamp`/`shelf`/`tshirt-*`、`breakfast-tray`/`study-scene` 上是重复值 |
| 发布包列表 · 本机 | 本机 `releases/<课程>-V<版本>/`（可选） | `course_library.release_entry`，与本机课程库同一套判定 |
| 发布包列表 · 线上 | `releases.index.json`（schema 2） | `releases_index.load_index` 严格校验；链接指向 GitHub Release 资产 |
| 跟练镜像 | `releases.index.json` 的 `viewer` + `assets`（包含类型化程序化产物）；按版本号取新，同版本冲突拒绝 | `play_mirror.inspect_entries` 校验 SHA-256 与大小，给出 `ready` / `video_missing` / `unavailable` 三态；`practice.split_viewer=true` 时再从已校验旧 HTML 派生最新播放器壳（失败则原样回退） |
| 路线 / 实践 | `courses/paths.json` / `courses/projects.json` | `load_declared_data` 校验 schema 与引用；引用不存在/隐藏课程直接报错；路线只内嵌进课程库顶部，不再单独成页；作品实践每项只保留目标、技术要求、检查清单与先修课程链接，课程详情页反向列出对应任务 |
| 界面预览 | `engine/themes/*.json` 的色板与圆角、`engine/presentation.py` 的主题/控件/高对比注册表、`site.json.presentation` 的标题/说明/实拍图 | 无脚本 HTML + CSS `:has()` 点选主题与播放设置；页脚「界面预览」进入；主题、字号、开关、速度控件与规则现场派生并进入 `site-manifest.json` 输入 |
| 链接到的本地资源 | 被 Markdown 引用的仓库文件，按原相对路径拷贝 | — |
| `site-manifest.json` | 所有输入、输出、`mirror` 状态与 `split` 派生结果（fingerprint/source/大小）的 SHA-256 | 无时间戳，重复构建逐字节一致 |
| `404.html` / `sitemap.xml` / `robots.txt` | 站点首页 / 入口页 / 所有 HTML（不含 404）+ `base_url` | sitemap 覆盖新门户全部页面 |

## 首页五屏视觉结构

首页（`index.html`）由 `render_home` 从 `site.json.home` + catalog + 课程源 + `courses/projects.json` 派生，无脚本、无外部依赖、只引用仓库内小图：

| 屏 | 锚点 | 内容 | 事实源 |
| --- | --- | --- | --- |
| 01 作品驱动 | `.hero` | 真实成品渲染做主视觉；副标题直接说明与普通教程的区别；主按钮直达课程库，下方只保留课程数与有跟练页的课程数 | `home.hero_*`、`home.ctas`、可见课程数、镜像状态 |
| 02 精选作品 | `#courses-showcase` | 四张精选课程大卡（真实封面、学习成果、难度、步数、方法选型入口）；不再重复方向卡，全部课程统一到课程库按题材与难度筛选 | `home.featured`、课程源 |
| 03 教学差异 | `#teaching-difference` | 同一模型的真实前后对比：蝴蝶结三帧（08 → 11 → 78 步）+ 百褶裙六阶段过程图；下方三点机制说明 | `home.compare`（真实课程截帧与过程图）、`home.why` |
| 04 跟练页 | `#practice` | 跟练页真实界面大图 + 直接打开《已发布课程》的主按钮（没有 ready 课程时回退到跟练中心）+「查看全部有跟练页的课程」链接；不再重复三条能力卡与四步流程 | `home.practice_*`、镜像状态 |
| 05 独立创作 | `#projects-showcase` | 四条紧凑作品任务链接（标题、难度、目标），明细放在作品实践页；不再用四张封面大卡重复课程库视觉 | `courses/projects.json`、课程源 |

移动端（≤640px）顶栏改为单行横向滚动的主导航（首页 / 课程库 / 作品实践）+ 紧凑分组菜单；对照表改为纵向卡片；蝴蝶结三帧改为左图右文的横向条目。手机端首页的 4 张精选课程改为横向吸附卡片带（每张占 82% 宽、露出下一张卡边、`scroll-snap-type:x mandatory`，封面 eager 加载），课程库顶部的 3 条路线推荐同样改为横向卡片带（84% 宽、`scroll-snap-type:x proximity`），让「精选/轻量推荐」不再把手机页面纵向拉成长目录；桌面端保留原网格。课程库头部压缩为一行 `.courses-title-row`（标题 + 统计 + 内联 CTA，不再重复 kicker、长导语、独立统计条与按钮组），顶部 `.paths-embed` 只保留路线名/难度/课程顺序，三条长说明合并进一个「路线说明」折叠项；难度筛选、题材锚点与「难度说明」折叠项并排在同一 `.catalog-bar`，缺封面课程不再用 16:9 大暗块，改为手机端 6.2rem 高的网格纹课程卡。浏览器读数由 `tools/verify_home_reading.py` 检查首页（390 / 420 / 1280 无横向溢出、图片全部解码、五屏顺序、主按钮「开始选课」1 次点击进入课程库、课程库路线内嵌与难度筛选真实生效，并在手机宽度把精选课程带与路线带滑到末项确认其落入视口），`tools/verify_learning_layout.py` 从 `site-manifest.json` 自动发现就绪且带工程档案的课程（可用 `--course` 覆盖），检查该课程详情、跟练中心、播放器壳与界面预览的学习顺序与 390 / 1070 / 1772 布局（课程详情额外断言宽屏双栏、主栏占比≥72%、首章进入首屏、重复「学习目标」与里程碑链接为 0），`tools/verify_narrow_pages.py` 检查 13 个入口/课程库/知识页与开发者/参考文档页（390 / 420 / 768 / 1024 / 1280 无页面溢出、仅豁免真实横向滚动容器的子元素、页面与容器自身仍须落在视口内；手机端表格不横滚且带列名、代码块换行、顶栏品牌与菜单不重叠且同一行对齐，另对 320 / 390 / 600 / 768 / 900 / 1070 / 1440 做顶栏与下拉菜单扫描，站点保持无脚本）。页面去重与跳转由 `tools/audit_site_dedup.py` 审计，见下节。

## 跟练镜像三态

`play_mirror.py` 对清单里每门课程取最新带 `viewer` 的条目，逐文件校验 `assets[name].sha256` 与 `size`。本页只定义校验后的页面表现与生成契约；资产如何被 stage、缓存、回源与从 Release 拉取，见 [RELEASE-CI.md](RELEASE-CI.md)。

| 状态 | 条件 | 页面行为 |
| --- | --- | --- |
| `ready` | `index.html` + `lesson.mp4`（+ 声明了的 `cover.jpg`）全部校验通过 | 开启 `practice.split_viewer` 时，从已发布 HTML 提取版本化 `practice/<id>/lesson.data.js` 与最新播放器壳 `practice/<id>/index.html`，共享资源放在 `_viewer/<fingerprint>/`；`lesson.mp4` / `cover.jpg` 原样复制；派生失败则回退为原 monolithic HTML 字节。生成播放器壳 `learn/<id>/index.html`（iframe 指向跟练页），首页、课程页、跟练中心主链接都指向壳页，课程页标注“打开跟练页” |
| `video_missing` | HTML 与封面通过，但视频缺失或哈希不符 | 生成降级页 `practice/<id>/index.html`：说明视频不可用、同步依赖与 Release 下载链接；课程页链接到自身降级说明页，不伪装完整播放；不进入跟练中心与播放器壳 |
| `unavailable` | 没有 `viewer`（旧 schema 1）、HTML 缺失/不符、未提供资产目录，或超出 `practice.mirror_budget_mb` 镜像预算 | 生成降级页 `practice/<id>/index.html`：镜像未就绪/仅 Release 下载说明；已发布过的 Release 仍可下载；不进入跟练中心与播放器壳 |

`site-manifest.json` 的 `mirror` 段记录每门课的 `{version, state, reason}`；`split` 段记录 `{state, fingerprint, source, data_bytes, steps}` 或回退原因，便于 Pages 构建后核对。站点生成的普通页面全部不含 `<script>`；`ready` 镜像的 `practice/<id>/index.html` 是派生的 split 播放器壳（加载外部 `lesson.data.js` 与 `_viewer/<fingerprint>/{viewer.css,player.js}`），回退时则是 Release 中 Blender 生成的跟练页原样副本，两者都不接受手改。`learn/<id>/index.html` 是无脚本包装页：按 `courses/paths.json` 的课程顺序计算上一门/下一门，只列出 `ready` 课程，并用 iframe 加载同一个 `practice/<id>/index.html`；该页使用无全站 chrome 的窄壳（只保留 `<head>` 元信息与 `learn-bar`），不重复输出全站 header/nav/footer。站点公共样式由 `scripts/site_styles.py` 生成唯一的 `site.css`，所有生成页面只通过 `<link rel="stylesheet" href="…/site.css">` 引用一次，不再把 35 KB 样式内联进每个 HTML；`presentation/index.html` 的界面预览样式由同一构建从主题与偏好注册表生成 `presentation/presentation.css` 外链，HTML 内同样不内联样式。站点图标也由 `scripts/site_styles.py` 的 `FAVICON_SVG` 生成唯一 `favicon.svg`，每页以 `<link rel="icon" type="image/svg+xml" href="…/favicon.svg">` 引用，不再逐页内联 base64 data URI；课程页的 `judgment.json` 探头若被多张判断卡共用，完整阈值只在页尾「共用探头定义」区渲染一次，卡片内用锚点链接到该定义（单卡探头仍内联完整说明）。

## 跟练资产输入（页面消费侧）

公开构建 `site_build.py --no-releases --release-assets DIR` 只消费清单声明并已按 SHA-256 校验的 viewer 资产（`index.html` / `lesson.mp4` / `cover.jpg`）；开启 `practice.split_viewer` 时，`index.html` 仅作为旧页数据源，输出改为当前 `viewer_shell` 播放器 + 版本化 `lesson.data.js`：

- 唯一 `releases.index.json`（包含类型化程序化产物）的 `viewer` + `assets` 经 `play_mirror.inspect_entries` 校验；同一课程按版本号取新，同版本冲突拒绝。
- 页面侧不读取未声明或未校验的本地文件；唯一发布清单的生产、`course_artifacts.py stage`、缓存键与回源、Release 资产下载（唯一来源）全部由 [RELEASE-CI.md](RELEASE-CI.md) 统一说明。
- 播放器壳与课程数据分离（最新兼容播放器 + 版本化 `lesson.data.js` + 原样媒体；单课 CLI 为 `scripts/split_viewer.py`，生产路径为 `site_build.py` 的 `derive_split_practice()`）见 [VIEWER-SPLIT.md](VIEWER-SPLIT.md)。Pages 工作流以 `fetch-depth: 0` 支持按 `course_sha256` 解析历史课程源；失败时自动回退原 monolithic HTML 并在 manifest 记录。

## 页面去重与旧入口跳转

公共页面的 `title`、`h1`、`meta description` 必须唯一，文档页描述由 `_doc_description` 从文档首段正文派生（不再回退到全站 tagline）；旧入口统一登记在 `site.json.redirects`（输出 slug → 目标 slug），构建时生成无脚本跳转壳：`<meta name="robots" content="noindex,follow">`、指向目标页的 `rel="canonical"`、`<meta http-equiv="refresh" content="0; url=...">` 与可见链接，并且不写入 `sitemap.xml`。Markdown 中指向被合并源文件（如 `docs/INDEX.md`）的链接会自动改写到跳转壳，再跳到新页。

当前已合并：`docs/INDEX` → `dev/index`，`paths/index` → `courses/index`（学习路线改为课程库顶部内嵌推荐，不再生成独立页面）。`dev/index.html` 成为站点唯一的文档目录；`docs/INDEX.md` 保留在仓库作状态与职责表，开发者总览底部提供 GitHub 源链接，不再作为独立站点目录页。`tools/audit_site_dedup.py` 汇总页面清单、重复 `title`/`h1`/description、跳转壳与 canonical/sitemap 一致性（canonical 必须精确等于目标页绝对地址，而不只是非空；负样本覆盖指向其它页面的情况），以及正文 token 重合度候选对（只报告接近重复的课程页，不自动删页）；报告在 `docs/media/evidence/page-dedup-{before,report}.json`，`--fail-on-duplicates` 作为回归门禁。

## 信息架构收敛与连续学习

学习者端收敛为一个发现与开始入口（首页）、一个课程事实入口（课程库）、一个课程说明页（课程详情）、一个实际播放器（`learn/<id>/index.html` 壳 + `practice/<id>/index.html`）与一个进阶任务入口（作品实践）：

- **首页**：只保留精选课程、教学差异、直接开始跟练与紧凑作品任务，不再铺方向卡、能力卡或四步流程；主 CTA「开始选课」直接进入课程库。
- **课程库**：唯一完整课程总目录。头部只保留标题、「N 门课程 · N 个题材 · N 门有跟练页」一行摘要和「立即跟练 / 独立创作任务」内联按钮；路线推荐不再单独占大块：只显示路线名、难度、课程顺序，三条长说明合并到一个默认折叠的「路线说明」`<details>`（不再每张路线卡重复一行折叠按钮）；难度筛选、题材锚点与默认折叠的「难度说明」并排在 `.catalog-bar`；下方用无脚本 CSS `:has()` 按 `data-level` 筛选难度；卡片同时展示学习难度词义，操作量降为次要工程指标。
- **课程详情**：移除与章节列表逐项重复的「学习目标」章节里程碑，章节列表成为唯一章节地图；再移除底部重复的「开始学习」三卡，有跟练页时把唯一主操作「打开跟练页 →」直接放到顶部概览栏（`ready` 指向 `learn/<id>/index.html`；镜像受限指向自身降级说明页 `practice/<id>/index.html`；无跟练时指向 `#releases`），不再把主入口缩成鸡肋锚点。桌面宽屏（≥1000px）用双栏吃掉横屏横向空间：左栏吸顶显示课程概览、主操作按钮、封面与路线上一门/下一门；右栏从顶部直接进入课程章节（第一章展开真实步骤与结果，其余章折叠为单行标题，`result`/`prep` 只在展开后的正文出现一次）→ 独立实践（目标→检查条件）→ 检查清单 → 默认折叠的「课程文件与发布包」唯一文件清单（离线 ZIP / 成片 / 模型与回放只在 `#releases` 出现一次）→ 默认折叠的工程验证记录（完整专家判断卡）。手机保持单栏，标题→摘要→主操作→封面→章节，首章仍在首屏内。方法选型操作量由 `course_library.selection_stats` 实时统计，坏文件直接报错。
- **跟练中心**：只展示可立即打开的 `ready` 课程卡片并链接到播放器壳；没有 ready 课程时说明原因并引导去课程库。未上线课程只在课程库与对应课程详情中说明学习方式，这里不再维护未发布目录、大图、降级列表或界面预览入口。
- **播放器壳**：无脚本包装页，与课程详情共用 `88rem` 宽屏内容区；顶部 `learn-bar` 显示返回课程详情、当前学习版本/步数/章数、按路线顺序的上一门/下一门，以及只列 `ready` 课程的 `<details class="learn-picker">` 切换器；该壳不重复全站 header/nav/footer，避免每门 ready 课再复制一份公共导航；下方 iframe 直接铺满内容区加载同一份字节校验后的 `practice/<id>/index.html`，不再套第二层边框或圆角内框。
- **作品实践**：每项任务只保留目标、技术要求、检查清单与先修课程链接，不再重复学习方法与参考成品行。

真实浏览器验收（390 / 1070 / 1772 Chromium 由 `tools/verify_learning_layout.py`；390 / 1280 全页高度由同一 Playwright 采集，原始数据见 `docs/media/evidence/ia-convergence-report.json`）：

| 指标（真实浏览器，本地同一 `release-assets` 仅 Goblet ready） | 改版前 | 改版后 |
| --- | --- | --- |
| 首页总高 390 / 1280 | 7295px / 5481px | 4333px / 4609px（390 较首轮收敛再降 1405px，精选课程横滑带） |
| 首页 DOM 图片数 | 17 | 10 |
| 课程库总高 390 / 1280 | 6250px / 3357px（旧基线 12 门） | 6542px / 3734px（当前 13 门；同一 13 门提交上改动前为 6945 / 4173px，降 403 / 439px；1772×909 首卡 top 877→463px，首行卡片完整进入首屏） |
| 作品实践总高 390 / 1280 | 4964px / 2821px | 3307px / 1903px |
| 跟练中心总高 390 / 1280 | 6314px / 3418px | 949px / 844px |
| 跟练中心展示卡片（本地） | 11（含未发布/降级） | 1（仅 ready） |
| 390 播放器壳总高 / 1070 总高 | 无独立壳页 | 1121px / 1001px |
| 课程详情总高 390 / 1070（目标 top） | 4054px / 2755px（390 目标 top 651px） | 3228px / 2244px（390 目标 top 仍为 651px；目标改为章节里程碑，检查清单与发布包折叠） |
| 课程详情（斜背椅，同素材本地构建）总高 390 / 1070 / 1772 | 2467px / 1862px / 1862px；1772 主栏 1088px（61.4%），首章 top 619px；正文可见文本 765 字 | 2013px / 1512px / 1257px；1772 主栏 1408px（79.5%），首章 top 165px；390 首章 top 858→542px；正文可见文本 575 字（-25%）；重复章节结果预览 4→0 |
| 390 / 1070 跟练中心首个 ready 卡 top | 235px / 227px | 330px / 267px（仍在首屏内） |

证据：`docs/media/evidence/ia-{before,after}-{home,courses,projects,practice}-{390,1280}.webp`、`ia-after-shell-{390,1070}.webp`、`ia-{before,after}-course-390.webp`、`course-density-{before,after}-chair-{390,1772}.webp`、`course-actions-{before,after}-chair-{390,1772}.webp`、`ia-{before,after}-practice-1070.webp`、`ia-layout-{before,after}.json`、`ia-convergence-report.json`、`ia-online-verify.json`；复现见 [media/README.md](media/README.md)。

线上 GitHub Pages 部署首轮收敛提交后用 `python tools/verify_goblet_online.py --chromium /usr/local/bin/chromium` 实测通过（390 / 420 / 1280）：`home → learn` 壳、`course → shell`、`practice → shell` 与 `projects` 链接全部命中；`learn` 壳 iframe 加载真实 viewer，视频 103.2s / 1440×810，步骤 00→01→02→01 正常，页面无横向溢出，Range 206 可用。

## 顶栏排列与校验

顶栏只有三段，顺序固定：

`品牌` | `首页 · 全部课程 · 知识中心 · 作品实践` | `开发者 ▾ · 参考 ▾`

- 原生场景不做顶栏入口，也不做绕过课程库的首页 CTA。N19–N21 三件 Arachne 场景也是教程（有章节、参数、播放器），所以和器皿/家具/服饰织物/日用品并列，作为「全部课程」里第五个题材 `#cat-scenes` 出现；每张卡直接进入该件自己的详情页 `arachne/n19/index.html`（n20、n21 同理），和 Blender 课程卡进入 `courses/<id>/index.html` 一致。详情页页首回链指向 `courses/index.html#cat-scenes`。顶栏只留四个学习入口，避免以后每加一类原生作品就多一个一级入口。
- `全部课程` 就是课程总目录 `courses/index.html`。旧名「课程库」与「知识中心」并排时看不出哪个是课程清单、哪个是概念文档，所以导航文案、课程目录页 H1、页脚链接、404 与课程页的返回链接统一叫「全部课程」。
- 断点只有一个（`max-width:720px`）。宽度不够时整条导航（主链接 + 文档菜单）一起换行：`header.top nav` 用 `min-width:max-content` 把两者当成一个整体，换行发生在品牌之外，而不是导航内部先断一行、把品牌夹在两组文字中间。
- 主链接不做横向滚动兜底（旧规则的 `overflow-x:auto` 会静默裁掉最后一项），`.nav-docs` 也不再绝对定位压在主链接那一行上。
- 通用 `details` 是卡片样式，导航菜单用 `details.nav-more` 显式清掉边框/底色/内边距，否则「开发者 / 参考」会渲染成两个独立按钮，和旁边的纯文字链接对不齐。

校验与证据：

```
python3 tools/site_header_probe.py --label after     # 11 档宽度：1440 / 1280 / 1100 / 1024 / 980 / 900 / 820 / 768 / 640 / 480 / 390
python3 -m pytest tests/test_site_nav.py -q          # 顺序、命名、无绝对定位、无滚动裁切、只有一个断点
```

探针会构建站点、逐档判定「整页横向溢出 / 主链接被裁 / 主链接与文档菜单矩形相交 / 品牌被夹在两行之间」并截图，结果写到 `docs/media/evidence/site-header/after.json` 与 `after-<宽度>.png`；改前基线用 `git worktree add /tmp/ms-before <base>` 在该工作树里跑同一脚本，产物存成 `before*`，可直接对照。

## 声明文件 `site.json`

| 字段 | 作用 |
| --- | --- |
| `redirects` | 已合并旧页 → 新页的输出 slug 映射（`"docs/INDEX": "dev/index"`、`"paths/index": "courses/index"`），生成 `noindex` + `canonical` + `meta refresh` 跳转壳且不进 sitemap |
| `title` / `lang` | 站点名与 `<html lang>` |
| `home` | 首页五屏：`eyebrow` / `headline` / `subheadline`、`hero_image` + `hero_alt` + `hero_caption`、`ctas`（`label` + `target` 指入口 slug，默认「开始选课 → courses」「直接跟练页 → practice」）、`showcase_title` / `showcase_lead`、`featured`（课程 id 顺序）、`compare`（`strip.frames[]` 三帧对比：`image` / `step` / `label`；`sheet` 真实过程图：`image` / `title` / `note` / `alt` / `badge` / `course`）、`why`、`practice_title` / `practice_lead` / `practice_image` + `practice_alt` + `practice_caption`、`projects_title` |
| `nav` | 顶栏分组；带 `"primary": true` 的组平铺为 首页 / 全部课程 / 知识中心 / 作品实践（原生场景不在这里，见上节），其余组收进 `<details>`；`items` 填文档 slug 或入口 slug（`index`、`courses`、`practice`、`presentation`、`projects`、`learn`、`dev`；`paths` 仍可作为旧 slug 解析，但不再单独生成页面） |
### 程序化课的引擎标签

程序化课的卡片第一个标签写清几何是谁生成的：`Arachne`（构建脚本经 `native_studio` 驱动
Arachne 官方 CLI）或 `Blender`，取不到依据时写 `程序化`。标签只写引擎名：加上「脚本」
两个字会让这张卡的三个标签在 272px 卡宽上折成两行。判断只看
`source.script` 自身，不新加课程字段——原先统一成「代码建模」之后，Arachne 课和 Blender
脚本课在目录里长得一样，只有每门都相同的副标题提到 Arachne，等于认不出来。

### 课程封面的两种状态

- **帧绑定封面**（`<id>.webp` + `<id>.webp.json`）：`schema=bams-film-frame-cover-v1`，帧号落在课程片头轨道里，`coverSha256` 必须等于发布包 `poster` 的摘要、`sourceVideoSha256` 等于该包片头轨的摘要。构建时逐项校验；校验不过的封面会被跳过（回落占位），不会带着错误来源上线。
- **过渡封面**（只有 `<id>.webp`，没有 sidecar）：按既有「有意保留的旧封面」处理，不做校验。`n28`/`n29`/`n30`/`n31` 现在属于这一类——它们取自各自 `artifacts.index.json` 登记成片的 95% 帧（摘要已核对一致），课程还没带片头重发，所以没有帧绑定 provenance。等这几门按新流程重发后，删除这四个文件并由帧绑定封面接管；**不要**给过渡封面补一个对不上的 sidecar，那样它会被判定为过期声明而直接不显示。

| `docs` | 公开的 Markdown 页面清单（**白名单**）；`slug` 决定输出路径，`nav` 覆盖导航文案 |
| `courses` / `paths` / `projects` / `practice` / `presentation` / `dev` | 各入口标题、描述与（路线/实践）数据源路径；`presentation` 可带 `image` / `image_alt` / `image_caption` 实拍图 |
| `exclude` | 仓库相对路径或通配符；命中目标的链接降级为纯文本、资源不拷贝 |
| `output` | 默认输出目录，`_site` |
| `description` / `tagline` | 站点描述（`<meta name="description">` 与 Open Graph） |
| `base_url` | 站点绝对地址：canonical、`og:url`、`og:image`、`sitemap.xml`、`robots.txt` 与 404 绝对链接 |
| `repository` | `owner/name`：页脚源码/编辑链接与开发者页 Issues 链接 |
| `releases_index` | 线上发布清单路径；声明了但文件不存在视为暂无线上发布，损坏或不合法直接报错 |
| `artifacts_index` | 统一发布清单路径（`releases.index.json`）；旧独立清单仅为切换前的兼容读取，切换后拒绝第二份清单 |

## 改内容时怎么做

- **改首页文案/顺序**：改 `site.json.home`；精选课程顺序、步骤数、难度都从课程源重新派生。对比屏图片路径必须留在仓库内且存在（`_validate_home` 校验字段，`register_asset` 复制）；新增图片按 [media/README.md](media/README.md) 压成 ≤40 KB WebP 并登记来源。
- **新增/修改文档**：照常改 Markdown；页内链接、图片与跨页锚点自动改写。`docs/LEARN.md` 是知识中心，工程文档放 `docs/` 并通过 `dev` 入口聚合。
- **新增课程**：照常加 `courses/<id>/<id>.json` 并在同目录 `catalog-entry.json` 登记分类与可见状态（schema 2 必须一课一条并显式写 category、status、hidden；缺失、重复所有权、格式错误直接失败）；如需封面放 `docs/media/covers/<id>.webp`。课程库、首页方向筛选、路线/实践引用校验自动生效。
- **新增独立创作任务**：在对应可见课程的 `projects.json` 写 schema 1/project rows（每项 course 必须是本课），order 非负整数用于跨课程排序，同优先级按唯一 id 排序。根 `courses/projects.json` 是启用开关，不再追加任务。首页、课程详情与作品实践共享一次读取；片段全部入站点输入回执。运行 `python scripts/course_projects.py` 查看现有完整任务。
- **新增封面/插图**：按 [media/README.md](media/README.md) 压缩成 ≤40 KB 的 WebP 并登记来源；不要直接入库大图。
- **深链接与无脚本降级**：章节 `#chapter-<n>`、步骤 `#step-<章>-<步>` 保留；导航下拉、章节折叠都用 `<details>`，禁用脚本也能完整阅读。
- **方法选型与判断卡**：课程目录旁可放 `courses/<id>/selection.json`（`course_library.load_selection` 校验）。课程页在操作量标签后渲染 `.method-callout` 入口（链接到 `#method-selection`），正文在摘要后渲染四方法对照表（判断顺序、非互斥说明、何时选/何时不选/验收锚点）；课程库卡片保留 `.method-entry` 入口与对比句。宽度 ≤640px 时对照表按 `data-label` 改为纵向卡片（无脚本）。步数、数值输入字符、手动选点由 `selection_stats` / `resolved_selection` 从课程 JSON 实时统计，仓库内无对照课程的方法不列实测数字；`courses/<id>/judgment.json`（`load_judgment` 校验）在课程页末尾的默认折叠 `<details>`（「工程验证记录 · 专家判断卡」）中完整保留专家判断卡：顶层 `probes` 是共享的声明式几何探头（`scripts/loop_probe.py`：开口环签名 `loops`（可选有向环法线 `normal`、面内主轴扭转 `twist` 与左右开口分别签名）、连通分量 `components`、中线带顶点数 `seam`、收腰比 `waist`、壳厚度 `thickness`），卡片用 `probe` 引用其 id（所有探头至少被一张卡引用），每条失效信号（`failures`）命名一个由 `scripts/judgment_gate.py` 实测的负样本变异（`--survey` 跑无卡章节的候选普查）；`selection.json` / `judgment.json` 都进入 `site-manifest.json` 的 `inputs`。分别由 `tests/test_method_selection.py`、`tests/test_loop_probe.py`（探头数学与反向可信度）与 `tests/test_judgment_cards.py`（来源、变异落点与实测证据对账）门禁。`judgment_gate.py` 对负样本只区分 caught / survived / inconclusive 三态：只有 caught 算检出，实验未完成记为 inconclusive 并使门禁 `ok=false`；Goblet 只用 `courses/goblet/judgment.json` 声明即复用同一套探头（`vessel-openings`），`loop_probe.py` 无课程专用分支；`describe_probe` 会把法线与扭转阈值写到课程页。未实施的检测扩展（`thickness` 分位数、`seam` 拓扑、Goblet 方向语义、6/6 补卡、AI 自动生成卡）已在 `courses/tshirt-d/REPORT.md` 第 13.8 节记录为否决关闭，不再作为待办；重启条件见该表。
- **被取代的课程**：旧课程的 `catalog-entry.json` 里标 `status: "baseline"`（或 `"experiment"`）并写 `superseded_by`，课程库与详情页标注「已由 <课程> 取代」且排在正式课之后；中间实验可加 `"hidden": true`。
- **测试分工**：站点审计入口 `tests/test_site_build.py` 自动发现首行标记 `# test-suite: helper` 的 `tests/test_site_*.py`；新增审计类或模块无需手工登记。普通 `test_site_*.py` 仍由 fast gate 自动发现，不重复进入站点审计。站点变更的 `python run_tests.py --changed BASE --plan` 同时选择这些普通站点单测；若完整单测已被其他变更域选中，则不重复执行子集。运行 `python -m unittest tests.test_site_suite_discovery` 验证无遗漏、无重复及入口未被旧分支覆盖。
- **校验**：`python tests/test_site_build.py` 覆盖确定性、内部链接与锚点、旧契约、首页五屏/三入口/课程库内嵌路线与难度筛选/作品实践/知识中心/开发者页、首页视觉契约（五屏顺序、真实资产、派生统计、对比配置校验）、界面预览（三主题 Token 单源、控件/标签/高对比色由 `engine/presentation.py` 注册表生成、主题文件校验）、镜像三态（ready / video_missing / unavailable / 哈希不符）、ready-only 跟练中心、播放器壳跨课程导航与切换器只列已发布课程、公开构建不泄漏本机归档链接、声明数据校验；`python tools/verify_home_reading.py --chromium /usr/local/bin/chromium` 用真实浏览器检查首页 390 / 420 / 1280 阅读、主 CTA 落到课程库与难度筛选点击路径；`python tools/verify_narrow_pages.py --chromium /usr/local/bin/chromium` 检查课程库、开发者入口与开发者/参考文档的窄屏布局契约；`python tests/test_play_mirror.py` 覆盖 `play_mirror.py`；`python tests/test_docs.py` 核对文档白名单与索引；`python tools/audit_site_dedup.py --fail-on-duplicates` 检查重复元数据、跳转壳和 sitemap 一致性；`python tools/verify_learning_layout.py` 用真实浏览器检查课程详情学习顺序、无重复学习目标、宽屏双栏与主栏占比、章节展开/折叠、工程验证记录折叠、跟练中心只展示 ready 与播放器壳首屏/跨课程导航、88rem 宽屏主区占比（≥72%）、iframe 直接铺满内容区且无 `.learn-frame-wrap` 内框（390 / 1070 / 1772 截图 + JSON）；`python tools/verify_goblet_online.py` 对 GitHub Pages 线上检查首页/课程/壳/跟练/作品实践链接、Range 与三档视口播放。

浏览器 QA 小实验由 `python tools/browser_qa_pilot.py --out build/browser-qa` 驱动，默认检查线上首页、Goblet 课程页和 Goblet 跟练页在 390 / 1070 px 的截图、ARIA snapshot、可访问角色、axe-core、Tab 顺序及语义操作，并把证据写到已忽略的 `build/browser-qa/`。步骤切换后直接核对现有 `#stepStatus` 状态区进入无障碍树，不再维护单独的空说明面板或重复播报按钮；课程作者填写的可选空间说明随步骤进入状态区，并作为对应步骤按钮的悬停文本。它可直接复用现有 Playwright，不引入新的服务或测试平台；`--base-url _site` 可改查本地静态站。axe-core 版本与 SHA-256 固定，扫描结果只是诊断证据，不等同于 WCAG 合规认证。

## 本地预览与发布边界

- **唯一公开出口是 GitHub Pages**：由 `.github/workflows/pages.yml` 从同一提交、同一清单与已校验资产构建并部署；工作流步骤、Runner、缓存键、发布清单生产、资产传递/回源与发布判据统一以 [RELEASE-CI.md](RELEASE-CI.md) 为准，本页不重复维护。
- **本地只做预览与校验**：使用上面 `--no-releases --release-assets release-assets --out build/site-preview` 与 Pages 同参；`_site/` 是默认可丢弃临时输出，不作为交付物。
- **本地目录分工**：`build/` 是构建/测试中间产物，完整保留；`releases/` 是本地历史归档（不可由源码自动重建的资产不能按临时目录清理），人工保留、不自动删除；`scripts/course_library.py` 是本地归档浏览工具，其输出 `releases/index.html` 不属于公开门户。
- 生成 HTML 与 `releases/` 不入 Git；内容继承仓库的[许可范围](LICENSE-SCOPE.md)。

## Arachne 场景详情页

每件原生场景有独立详情页 `arachne/n19/index.html`、`arachne/n20/index.html`、`arachne/n21/index.html`，由 `scripts/site_arachne.py`（`render_detail`）从 site.json 的 gallery 声明与 `docs/media/arachne/catalog.json` 派生：站点外壳、作品介绍、该件的实证范围、下载区都在这页。目录只有完整原生场景，不新增 Blender 课程、不写入课程产物或 release 清单。媒体与归档按固定角色、大小和 SHA-256 校验，缺失或改变会停止建站；原有 Pages 资产预算继续适用。

旧的 `arachne/index.html` 保留为历史地址的索引：只列出三件作品并指到各自详情页，不再承载第二份播放器、下载与证据说明，避免同一个作品出现两套内容。历史链接 `arachne/index.html#n19` 仍能落到对应作品条目。

播放器不重做：详情页用 iframe 载入 `docs/media/arachne/<id>/embed.html`，它是既有 `docs/media/arachne/<id>/view.html`（Studio 主题、章节导航、参数面板）去掉页头后的同一份派生结果，脚本、相对媒体路径与 `view.html` 完全一致。`view.html` 保留可单独打开，其页首与页内回链都指向该件详情页。

画幅：归档播放器是竖屏优先（`player.html` 的 `portrait.mp4` 与 `player.js` 的 `format='portrait'` 同时打进 tutorial.zip，改它就要动离线包与 SHA-256），所以派生层不写第二套切源逻辑，只在 `arachne/scene-player.js` 里于容器宽度 ≥900px 时点一次归档自己的「横屏」按钮；之后仍由 `竖屏 / 横屏` 按钮决定。iframe 高度据此分档：≥900 用 640（帧宽上限 960），761–899 用 900，≤760 保持竖屏用 860，≤360 用 940，数值为实测出来的贴合高度。视频不是 GUI 录屏，原生 CLI 批次和 GUI 实证的范围逐件写在各自详情页，模板不会把三件的结论合并成一句。

发布物和源码许可请见 LICENSE-SCOPE.md；Arachne 上游链接保留在详情页。

完整逐件播放器另由已验证长片的 `frame-manifest.json` 与 `steps.json` 生成，不替换短片章轴。原生批次导航使用真实回执的修订和累计部件数，并逐件检查来源索引；可在逐件与原批次完成态间选暂停粒度，独立材质派生仍单列。相同参数、同轴等距的相邻部件仅给出观察规律及误差，不伪造阵列或 GUI 行为。建模时可将同一设计章节的新增部件合批，保留章末检查点；不要求作者为每件保存或渲染。历史原逐件影片、来源文件和修订记录不得因合批而改写。

完整播放器可选“智能观摩”：同一原生批次内的编号族，先展示代表件；同参件或截面不变、仅单轴尺寸变化的立方体族可用 4× 播放（保留各材质首次出现、尺寸极值及批次首尾）。这只是观摩节奏，不证明几何等价或历史复制操作。普通速度与逐件/批次自动暂停保持原时间轴；开启自动暂停会退出智能观摩。当前操作及参数直接投影已验证来源；界面候选值仅按记录显示，仍未核验，不创建按键序列，不生成新影片或发布索引。
