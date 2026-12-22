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

`_site/` 与 `build/site-preview/` 都是可重新生成的临时预览，不是公开发布出口；公开门户的唯一出口是 GitHub Pages。默认构建会把本机 `releases/` 归档链接写进页面，仅供本机预览；对外预览/验收统一使用 `--no-releases --release-assets release-assets`，页面不出现任何本机归档链接。`scripts/course_library.py` 生成的 `releases/index.html` 只用于浏览本地历史归档，不是公开课程库。产物全部用相对链接，整个输出目录可以离线拷贝（在线跟练页需要的 `lesson.mp4` 在 ready 时一并复制进 `practice/<id>/`）。

## 六入口与界面预览

| 入口 | 输出 | 唯一事实源 |
| --- | --- | --- |
| 首页 | `index.html` | `site.json` 的 `home` 声明 + `courses/catalog.json` + 可见课程源 |
| 课程库 | `courses/index.html` | `courses/catalog.json` + 各课程 JSON（自动发现） |
| 学习路线 | `paths/index.html` | `courses/paths.json`（声明了才生成） |
| 跟练中心 | `practice/index.html`、`practice/<id>/index.html` | `artifacts.index.json`（Pages 直接消费的课程产物）或 `releases.index.json`（schema 2）+ `--release-assets` 镜像目录；同课程按版本号取新，同版本 Pages 产物优先 |
| 界面预览 | `presentation/index.html` | `site.json` 的 `presentation` 声明 + `engine/themes/*.json`（声明了才生成） |
| 作品实践 | `projects/index.html` | `courses/projects.json`（声明了才生成） |
| 知识中心 | `learn/index.html` | `docs/LEARN.md`（走普通文档管线，slug 为 `learn/index`） |

开发者与参考文档保留为顶栏分组菜单（`<details>` 纯 HTML，无需脚本，包在 `.nav-docs` 里；当前分组带 `aria-current="true"` 高亮）：桌面端两个菜单去掉外层边框/内边距，与主导航同字号、同一行靠右；宽度 ≤980px 时品牌与两个菜单同一行靠右、主导航独占下一行横向滚动，下拉菜单相对顶栏铺满并留在视口内（320–1440px 均无重叠或溢出）。`dev/index.html` 是开发者文档总览，按顶栏「开发者 / 参考」分组渲染带自动摘要的文档卡片（摘要取 Markdown 第一段正文，其余归「更多工程档案」），`README.md` 归到 `dev/README.html`；`docs/*.html` 等文档页统一包进 `.doc-page` 并带「开发者文档 / 分组 / 源文件」面包屑。Markdown 表格生成时包进 `.table-scroll` 且每个 `<td>` 带 `data-label`，宽度 ≤640px 时表格改为带列名的纵向卡片、代码块换行，避免窄屏页面横向溢出（不再用脚本）。

## 派生关系

| 输出 | 唯一事实源 | 复用的现有逻辑 |
| --- | --- | --- |
| 首页五屏 | `site.json.home` + catalog + 课程源 | 标题/步骤数/分类/封面/发布状态全部派生，不建第二份课程库 |
| 文档页 `*.html` | `site.json.docs` 指向的 Markdown | `slug()` 与 `test_docs.py` 的 GitHub 锚点规则一致；链接与 `#锚点` 改写到输出布局 |
| 课程库 `courses/index.html` | `courses/catalog.json` + `courses/<id>/<id>.json` | `course_library.load_catalog` / `difficulty` / `source_meta`；卡片展示学习难度词义，操作量降为次要工程指标 |
| 课程详情 `courses/<id>/index.html` | 同名课程 JSON + 清单 + 镜像状态；可选 `courses/<id>/selection.json` 方法选型、`courses/<id>/judgment.json` 专家判断卡；`courses/projects.json` 中指向该课的任务 | 默认顺序：标题与学习目标（章节 `result` 派生）→ 课程章节（第一章展开真实步骤与结果，其余章折叠但摘要显示真实 `result`/`prep` 一行）→ 开始学习（在线跟练 / 观看成片 / 离线 ZIP / 模型与回放，复用发布入口）→ 独立实践 → 检查清单 → 发布包 → 默认折叠的工程验证记录（完整专家判断卡）；方法选型操作量由 `course_library.selection_stats` 实时统计，坏文件直接报错；“学完之后的独立实践”把该课对应任务的 学习方法（课程副标题派生）→ 实践目标 → 检查条件 反向链回课程页 |
| 跟练中心 `practice/index.html` | 镜像状态 + 可见课程源 | 就绪课程置顶（首屏可见），降级次之；未发布课程收进默认收起的 `<details id="unpublished-courses">` 紧凑列表（课程名链接、简介、步数/章数），保留全部课程详情入口，不铺空白封面 |
| 封面 | 优先 `docs/media/covers/<id>.*` 仓库小图；否则用已校验 `ready` 镜像的 Release `cover.jpg`（`practice/<id>/cover.jpg`，见 [media/README.md](media/README.md)） | 仓库封面优先；没有时复用 Bundle 已下载的 Release 封面，不为已发版课程往仓库补图；两者都没有才渲染带分类与标题的 CSS 占位 |
| 发布包列表 · 本机 | 本机 `releases/<课程>-V<版本>/`（可选） | `course_library.release_entry`，与本机课程库同一套判定 |
| 发布包列表 · 线上 | `releases.index.json`（schema 2） | `releases_index.load_index` 严格校验；链接指向 GitHub Release 资产 |
| 跟练镜像 | `artifacts.index.json`（Pages 产物出口）或 `releases.index.json` 的 `viewer` + `assets` + `--release-assets DIR`；按版本号取新，同版本 Pages 产物优先 | `play_mirror.inspect_entries` 校验 SHA-256 与大小，给出 `ready` / `video_missing` / `unavailable` 三态 |
| 路线 / 实践 | `courses/paths.json` / `courses/projects.json` | `load_declared_data` 校验 schema 与引用；引用不存在/隐藏课程直接报错；作品实践页每项任务展示 学习方法（课程副标题派生）与课程步骤链接，课程详情页反向列出对应任务 |
| 界面预览 | `engine/themes/*.json` 的色板与圆角、`engine/presentation.py` 的主题/控件/高对比注册表、`site.json.presentation` 的标题/说明/实拍图 | 无脚本 HTML + CSS `:has()` 点选主题与播放设置；主题、字号、开关、速度控件与规则现场派生并进入 `site-manifest.json` 输入 |
| 链接到的本地资源 | 被 Markdown 引用的仓库文件，按原相对路径拷贝 | — |
| `site-manifest.json` | 所有输入、输出与 `mirror` 状态的 SHA-256 | 无时间戳，重复构建逐字节一致 |
| `404.html` / `sitemap.xml` / `robots.txt` | 站点首页 / 入口页 / 所有 HTML（不含 404）+ `base_url` | sitemap 覆盖新门户全部页面 |

## 首页五屏视觉结构

首页（`index.html`）由 `render_home` 从 `site.json.home` + catalog + 课程源 + `courses/projects.json` 派生，无脚本、无外部依赖、只引用仓库内小图：

| 屏 | 锚点 | 内容 | 事实源 |
| --- | --- | --- | --- |
| 01 作品驱动 | `.hero` | 真实成品渲染做主视觉；副标题直接说明与普通教程的区别；主按钮直达跟练中心，下方是从数据实时统计的课程/路线/任务数 | `home.hero_*`、`home.ctas`、可见课程数、`paths.json`、`projects.json`、镜像状态 |
| 02 课程探索 | `#courses-showcase` | 四张精选课程大卡（真实封面、学习成果、难度、步数、方法选型入口）+ 三张方向卡 | `home.featured`、`home.directions`、`home.direction_covers`、课程源 |
| 03 教学差异 | `#teaching-difference` | 同一模型的真实前后对比：蝴蝶结三帧（08 → 11 → 78 步）+ 百褶裙六阶段过程图；下方三点机制说明 | `home.compare`（真实课程截帧与过程图）、`home.why` |
| 04 在线跟练 | `#practice` | 跟练页真实界面大图 + 三条能力卡 + 进入跟练中心主按钮（已发布镜像时追加直达课程跟练）+ 四步学习流程 | `home.practice_*`、`home.practice_features`、`home.flow`、镜像状态 |
| 05 独立创作 | `#projects-showcase` | 四张作品任务卡（课程成品封面、难度、目标、验收示例、对照课程） | `courses/projects.json` + 课程封面 |

移动端（≤640px）顶栏改为单行横向滚动的主导航 + 紧凑分组菜单；对照表改为纵向卡片；蝴蝶结三帧改为左图右文的横向条目。课程库复用与首页一致的 `.hub-head` / `.hub-stats` / 学习成果行，缺封面课程不再用 16:9 大暗块，改为手机端 6.2rem 高的网格纹课程卡。浏览器读数由 `tools/verify_home_reading.py` 检查首页（390 / 420 / 1280 无横向溢出、图片全部解码、五屏顺序、主按钮到跟练中心 1 次点击），`tools/verify_narrow_pages.py` 检查 13 个入口/课程库/知识页与开发者/参考文档页（390 / 420 / 768 / 1024 / 1280 无页面溢出、手机端表格不横滚且带列名、代码块换行、顶栏品牌与菜单不重叠且同一行对齐，另对 320 / 390 / 600 / 768 / 900 / 1070 / 1440 做顶栏与下拉菜单扫描，站点保持无脚本）。页面去重与跳转由 `tools/audit_site_dedup.py` 审计，见下节。

## 跟练镜像三态

`play_mirror.py` 对清单里每门课程取最新带 `viewer` 的条目，逐文件校验 `assets[name].sha256` 与 `size`。本页只定义校验后的页面表现与生成契约；资产如何被 stage、缓存、回源与从 Release 拉取，见 [RELEASE-CI.md](RELEASE-CI.md)。

| 状态 | 条件 | 页面行为 |
| --- | --- | --- |
| `ready` | `index.html` + `lesson.mp4`（+ 声明了的 `cover.jpg`）全部校验通过 | 字节原样复制到 `practice/<id>/`，完整在线跟练；课程页出现“打开在线跟练” |
| `video_missing` | HTML 与封面通过，但视频缺失或哈希不符 | 生成降级页：说明视频不可用、同步依赖与 Release 下载链接，不伪装完整播放 |
| `unavailable` | 没有 `viewer`（旧 schema 1）、HTML 缺失/不符，或未提供资产目录 | 生成降级页：镜像未就绪与重试说明；已发布过的 Release 仍可下载 |

`site-manifest.json` 的 `mirror` 段记录每门课的 `{version, state, reason}`，便于 Pages 构建后核对。站点生成的页面全部不含 `<script>`；仅 `ready` 镜像的 `practice/<id>/index.html` 是 Release 中 Blender 生成的跟练页原样副本（自带内联脚本），不接受手改。

## 跟练资产输入（页面消费侧）

公开构建 `site_build.py --no-releases --release-assets DIR` 只消费清单声明并已按 SHA-256 校验的 viewer 资产（`index.html` / `lesson.mp4` / `cover.jpg`）：

- `artifacts.index.json`（Pages 产物出口）与 `releases.index.json` 的 `viewer` + `assets` 都经 `play_mirror.inspect_entries` 校验；同一课程按版本号取新，同版本 Pages 产物优先。
- 页面侧不读取未声明或未校验的本地文件；`artifacts.index.json` 的生产、`course_artifacts.py stage/record`、受控传递分支 `ci-artifacts`、缓存键与回源、Release 资产下载全部由 [RELEASE-CI.md](RELEASE-CI.md) 统一说明。

## 页面去重与旧入口跳转

公共页面的 `title`、`h1`、`meta description` 必须唯一，文档页描述由 `_doc_description` 从文档首段正文派生（不再回退到全站 tagline）；旧入口统一登记在 `site.json.redirects`（输出 slug → 目标 slug），构建时生成无脚本跳转壳：`<meta name="robots" content="noindex,follow">`、指向目标页的 `rel="canonical"`、`<meta http-equiv="refresh" content="0; url=...">` 与可见链接，并且不写入 `sitemap.xml`。Markdown 中指向被合并源文件（如 `docs/INDEX.md`）的链接会自动改写到跳转壳，再跳到新页。

当前已合并：`docs/INDEX` → `dev/index`。`dev/index.html` 成为站点唯一的文档目录；`docs/INDEX.md` 保留在仓库作状态与职责表，开发者总览底部提供 GitHub 源链接，不再作为独立站点目录页。`tools/audit_site_dedup.py` 汇总页面清单、重复 `title`/`h1`/description、跳转壳与 canonical/sitemap 一致性（canonical 必须精确等于目标页绝对地址，而不只是非空；负样本覆盖指向其它页面的情况），以及正文 token 重合度候选对（只报告接近重复的课程页，不自动删页）；报告在 `docs/media/evidence/page-dedup-{before,report}.json`，`--fail-on-duplicates` 作为回归门禁。

## 课程学习内容优先与跟练中心收纳

课程详情按学习路径排序：标题与摘要 → **学习目标**（由章节 `result`/`prep` 派生）→ **课程章节**（全部章节可见，第一章默认展开真实步骤与章节结果；其余章折叠，`<summary>` 带一行真实 `result`/`prep` 摘要）→ **开始学习**（在线跟练 / 观看课程成片 / 离线 ZIP / 模型与回放，复用现有发布入口）→ 学完之后的独立实践 → 练习检查清单 → 发布包 → 默认折叠的 **工程验证记录 · 专家判断卡**（`judgment.json` 全部内容与锚点保留）。移除与章节列表重复的 TOC；不改课程 JSON、不改几何引擎、不新增课程专用 Python。

跟练中心首屏先展示就绪课程（当前为 Goblet V3 与 Lamp V2，数量与顺序由发布清单动态派生），未发布课程收进默认收起的 `<details id="unpublished-courses">` 紧凑列表（课程名链接、简介、步数/章数），保留全部课程详情入口，不再铺无封面大卡；降级课程仍单独列出。

真实浏览器验证由 `tools/verify_learning_layout.py` 完成（390 / 1070 Chromium，整页与首屏截图 + 指标 JSON），同一 Goblet V3 改版前后对照：

| 指标（真实浏览器） | 改版前 | 改版后 |
| --- | --- | --- |
| 390 课程页总高 / 学习目标 top | 6741px / 3290px | 4054px / 651px（首屏） |
| 390 课程页 章节 / 开始学习 top | 4806px / 3960px | 1321px / 2172px |
| 390 课程页 专家判断卡 | top 651px 直接铺开 | 末尾默认折叠（top 3786px） |
| 390 跟练中心总高 / 首个就绪课程卡 top | 5788px / 853px（首屏外） | 1927px / 235px（首屏内） |
| 1070 课程页总高 / 学习目标 top | 4160px / 1789px | 2721px / 425px |
| 1070 跟练中心总高 / 首个就绪课程卡 top | 3428px / 969px | 1561px / 227px |
| 390 跟练中心 未发布课程 | 10 张空白封面大卡铺开 | 默认收起列表，10 个课程详情链接保留（上游同轮发布 Lamp V2，数量由清单派生） |

证据：`docs/media/evidence/learning-layout-before.json`、`learning-layout-report.json` 与 `learning-{before,after}-{390,1070}-{course,practice}.webp`；复现见 [media/README.md](media/README.md)。

## 声明文件 `site.json`

| 字段 | 作用 |
| --- | --- |
| `redirects` | 已合并旧页 → 新页的输出 slug 映射（如 `"docs/INDEX": "dev/index"`），生成 `noindex` + `canonical` + `meta refresh` 跳转壳且不进 sitemap |
| `title` / `lang` | 站点名与 `<html lang>` |
| `home` | 首页五屏：`eyebrow` / `headline` / `subheadline`、`hero_image` + `hero_alt` + `hero_caption`、`ctas`（`label` + `target` 指入口 slug）、`showcase_title` / `showcase_lead`、`featured`（课程 id 顺序）、`directions` 与可选 `direction_covers`（分类 id → 课程 id）、`compare`（`strip.frames[]` 三帧对比：`image` / `step` / `label`；`sheet` 真实过程图：`image` / `title` / `note` / `alt` / `badge` / `course`）、`why`、`practice_title` / `practice_lead` / `practice_image` + `practice_alt` + `practice_caption`、`practice_features`、`projects_title`、`flow` |
| `nav` | 顶栏分组；带 `"primary": true` 的组平铺，其余组收进 `<details>`；`items` 填文档 slug 或入口 slug（`index`、`courses`、`paths`、`practice`、`presentation`、`projects`、`learn`、`dev`） |
| `docs` | 公开的 Markdown 页面清单（**白名单**）；`slug` 决定输出路径，`nav` 覆盖导航文案 |
| `courses` / `paths` / `projects` / `practice` / `presentation` / `dev` | 各入口标题、描述与（路线/实践）数据源路径；`presentation` 可带 `image` / `image_alt` / `image_caption` 实拍图 |
| `exclude` | 仓库相对路径或通配符；命中目标的链接降级为纯文本、资源不拷贝 |
| `output` | 默认输出目录，`_site` |
| `description` / `tagline` | 站点描述（`<meta name="description">` 与 Open Graph） |
| `base_url` | 站点绝对地址：canonical、`og:url`、`og:image`、`sitemap.xml`、`robots.txt` 与 404 绝对链接 |
| `repository` | `owner/name`：页脚源码/编辑链接与开发者页 Issues 链接 |
| `releases_index` | 线上发布清单路径；声明了但文件不存在视为暂无线上发布，损坏或不合法直接报错 |
| `artifacts_index` | Pages 直接消费的课程产物清单路径（`artifacts.index.json`）；声明了但文件不存在视为暂无课程产物，损坏或不合法直接报错 |

## 改内容时怎么做

- **改首页文案/顺序**：改 `site.json.home`；精选课程顺序、方向数量、步骤数、难度都从课程源重新派生。对比屏图片路径必须留在仓库内且存在（`_validate_home` 校验字段，`register_asset` 复制）；新增图片按 [media/README.md](media/README.md) 压成 ≤40 KB WebP 并登记来源。
- **新增/修改文档**：照常改 Markdown；页内链接、图片与跨页锚点自动改写。`docs/LEARN.md` 是知识中心，工程文档放 `docs/` 并通过 `dev` 入口聚合。
- **新增课程**：照常加 `courses/<id>/<id>.json` 并在 `courses/catalog.json` 登记分类；如需封面放 `docs/media/covers/<id>.webp`。课程库、首页方向计数、路线/实践引用校验自动生效。
- **新增封面/插图**：按 [media/README.md](media/README.md) 压缩成 ≤40 KB 的 WebP 并登记来源；不要直接入库大图。
- **深链接与无脚本降级**：章节 `#chapter-<n>`、步骤 `#step-<章>-<步>` 保留；导航下拉、章节折叠都用 `<details>`，禁用脚本也能完整阅读。
- **方法选型与判断卡**：课程目录旁可放 `courses/<id>/selection.json`（`course_library.load_selection` 校验）。课程页在操作量标签后渲染 `.method-callout` 入口（链接到 `#method-selection`），正文在摘要后渲染四方法对照表（判断顺序、非互斥说明、何时选/何时不选/验收锚点）；课程库卡片保留 `.method-entry` 入口与对比句。宽度 ≤640px 时对照表按 `data-label` 改为纵向卡片（无脚本）。步数、数值输入字符、手动选点由 `selection_stats` / `resolved_selection` 从课程 JSON 实时统计，仓库内无对照课程的方法不列实测数字；`courses/<id>/judgment.json`（`load_judgment` 校验）在课程页末尾的默认折叠 `<details>`（「工程验证记录 · 专家判断卡」）中完整保留专家判断卡：顶层 `probes` 是共享的声明式几何探头（`scripts/loop_probe.py`：开口环签名 `loops`（可选有向环法线 `normal`、面内主轴扭转 `twist` 与左右开口分别签名）、连通分量 `components`、中线带顶点数 `seam`、收腰比 `waist`、壳厚度 `thickness`），卡片用 `probe` 引用其 id（所有探头至少被一张卡引用），每条失效信号（`failures`）命名一个由 `scripts/judgment_gate.py` 实测的负样本变异（`--survey` 跑无卡章节的候选普查）；`selection.json` / `judgment.json` 都进入 `site-manifest.json` 的 `inputs`。分别由 `tests/test_method_selection.py`、`tests/test_loop_probe.py`（探头数学与反向可信度）与 `tests/test_judgment_cards.py`（来源、变异落点与实测证据对账）门禁。`judgment_gate.py` 对负样本只区分 caught / survived / inconclusive 三态：只有 caught 算检出，实验未完成记为 inconclusive 并使门禁 `ok=false`；Goblet 只用 `courses/goblet/judgment.json` 声明即复用同一套探头（`vessel-openings`），`loop_probe.py` 无课程专用分支；`describe_probe` 会把法线与扭转阈值写到课程页。未实施的检测扩展（`thickness` 分位数、`seam` 拓扑、Goblet 方向语义、6/6 补卡、AI 自动生成卡）已在 `courses/tshirt-d/REPORT.md` 第 13.8 节记录为否决关闭，不再作为待办；重启条件见该表。
- **被取代的课程**：`catalog.json` 里旧版标 `status: "baseline"`（或 `"experiment"`）并写 `superseded_by`，课程库与详情页标注「已由 <课程> 取代」且排在正式课之后；中间实验可加 `"hidden": true`。
- **校验**：`python tests/test_site_build.py` 覆盖确定性、内部链接与锚点、旧契约、首页五屏/六入口/路线/实践/知识中心/开发者页、首页视觉契约（五屏顺序、真实资产、派生统计、对比配置校验）、界面预览（三主题 Token 单源、控件/标签/高对比色由 `engine/presentation.py` 注册表生成、主题文件校验）、镜像三态（ready / video_missing / unavailable / 哈希不符）、公开构建不泄漏本机归档链接、声明数据校验；`python tools/verify_home_reading.py --chromium /usr/local/bin/chromium` 用真实浏览器检查首页 390 / 420 / 1280 阅读与点击路径；`python tools/verify_narrow_pages.py --chromium /usr/local/bin/chromium` 检查课程库、开发者入口与开发者/参考文档的窄屏布局契约；`python tests/test_play_mirror.py` 覆盖 `play_mirror.py`；`python tests/test_docs.py` 核对文档白名单与索引；`python tools/audit_site_dedup.py --fail-on-duplicates` 检查重复元数据、跳转壳和 sitemap 一致性；`python tools/verify_learning_layout.py` 用真实浏览器检查课程详情学习顺序、章节展开/折叠、工程验证记录折叠与跟练中心首屏/未发布收纳（390 / 1070 截图 + JSON）。

## 本地预览与发布边界

- **唯一公开出口是 GitHub Pages**：由 `.github/workflows/pages.yml` 从同一提交、同一清单与已校验资产构建并部署；工作流步骤、Runner、缓存键、发布清单生产、资产传递/回源与发布判据统一以 [RELEASE-CI.md](RELEASE-CI.md) 为准，本页不重复维护。
- **本地只做预览与校验**：使用上面 `--no-releases --release-assets release-assets --out build/site-preview` 与 Pages 同参；`_site/` 是默认可丢弃临时输出，不作为交付物。
- **本地目录分工**：`build/` 是构建/测试中间产物，完整保留；`releases/` 是本地历史归档（不可由源码自动重建的资产不能按临时目录清理），人工保留、不自动删除；`scripts/course_library.py` 是本地归档浏览工具，其输出 `releases/index.html` 不属于公开门户。
- 生成 HTML 与 `releases/` 不入 Git；内容继承仓库的[许可范围](LICENSE-SCOPE.md)。
