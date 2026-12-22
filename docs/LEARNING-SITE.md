# 教学门户设计：GitHub Pages 承载学习体验

[项目首页](../README.md) · [静态站](SITE.md) · [线上构建与发布](RELEASE-CI.md) · [架构边界](ARCHITECTURE.md) · [云主机交接](CLOUD_DEV.md) · [文档索引](INDEX.md)

> **状态：设计基线（历史）。** 本页保留教学门户初期的设计思考、页面规划与实验记录，不作为当前实现手册，也不独立维护最新工作流、Runner、缓存键、页面生成或清单实现的详细说明；当前事实以 [SITE.md](SITE.md)（页面生成、导航、URL 与镜像三态）和 [RELEASE-CI.md](RELEASE-CI.md)（工作流、Runner、缓存、发布清单与发布判据）为准。

本页是“把 Blender AI Motion Studio 做成面向学习者的 3D 教学网站”的综合设计稿，合并了产品定位、页面结构、视觉体系与存储/缓存/发布架构。只描述设计基线与当时的方案记录；现状以 [SITE.md](SITE.md) 与 [RELEASE-CI.md](RELEASE-CI.md) 为准。

## 1. 定位与边界

| 层 | 职责 | 学习者是否感知 |
| --- | --- | --- |
| GitHub 仓库 | 可信的内容生产、版本管理、质量门禁与自动发布 | 否（只在页脚“源码/贡献”入口出现） |
| GitHub Pages | 面向学习者的完整教学体验：首页、课程库、跟练、路线、作品实践、知识中心 | 是；不需要理解 Markdown、JSON 或 CI |

三条原则：**可学习**（不要求先懂 Blender）、**可复现**（每一步都能看到真实几何变化）、**可验证**（不仅展示结果，还能检查过程与结构）。第三点是现有引擎（Blender 实际执行、几何快照、拓扑检查、独立重放）带来的核心竞争力。

三个已定方向：网站首先服务零基础初学者并保留进阶入口；课程以 Blender 实际生成的三维过程为核心载体（视频只是辅助）；最终目标是学习者独立完成作品，过程指标可验证。

明确不做：用户账户、云端进度数据库、服务器实时评分、在线运行 Blender、社交系统。浏览器回放的是已生成的课程证据，**不读取学员本机 Blender 的操作**；页面上的“本步检查”只能是来自课程源提示的静态对照清单，不假装实时评分。

## 2. 设计基线时的现状与缺口（历史，已过期）

| 已有能力（设计基线时） | 事实源 / 实现 |
| --- | --- |
| 声明式静态站：文档白名单、课程目录/详情、在线发布下载、章节深链、上下篇、Open Graph/canonical、404、sitemap/robots、浅色与打印样式 | [site.json](../site.json)、[scripts/site_build.py](../scripts/site_build.py) |
| 课程源与目录：分类、操作量难度档、显示名、`status`/`hidden` 过滤 | [courses/catalog.json](../courses/catalog.json)、`courses/<id>/<id>.json` |
| 成片发布（设计基线时）：自托管 runner 构建 → GitHub Release → 清单回写，可复用判据；现行实现已迁到 GitHub 托管 runner，见 [RELEASE-CI.md](RELEASE-CI.md) | [course-release.yml](../.github/workflows/course-release.yml)、[scripts/releases_index.py](../scripts/releases_index.py)、[scripts/release_check.py](../scripts/release_check.py)、[releases.index.json](../releases.index.json) |
| 跟练页：`studio.py build` 产出单文件自包含 HTML（内联 CSS/JS/WebGL 几何，无外链），同目录只需 `cover.jpg` 与 `lesson.mp4` | [engine/page.py](../engine/page.py)、[engine/viewer.css](../engine/viewer.css) |
| 校验：docs/site 契约、纯 Python 快检、完整回归 | [run_tests.py](../run_tests.py)、[tests/test_site_build.py](../tests/test_site_build.py) |

设计基线时的缺口（均已实现或已被现行方案取代，不再代表当前缺口）：首页仍是 `README.md` 渲染；导航偏工程视角；课程库没有封面和筛选/搜索；课程详情缺少“学习目标/入口”分区；跟练页只在 Release 与离线包里，未在站点直接打开；没有学习路线、作品实践与学习者/开发者分区；当时自托管 runner 的 `build/` 草稿与 `releases/` 资产在每次 checkout 时被清空，磁盘缓存未利用。

## 3. 信息架构：六个学习者入口 + 开发者区

保留 `site.json` 白名单与 `site_build.py` 派生机制，只重组“从哪进入、按什么组织”。根目录白名单由 `tests/test_repo_layout.py` 守住，新增声明数据一律放到 `courses/` 或 `docs/` 下，不新增顶层条目。

| 入口 | 路径 | 事实源 | 生成方式 |
| --- | --- | --- | --- |
| 首页 | `/` | `site.json` 的 `home` 段 + 课程目录 + 发布清单 | 新模板（不再渲染 README） |
| 课程库 | `/courses/` | `courses/catalog.json` + 各课程源 + 发布清单 | 现页面升级：大卡片、封面、筛选、搜索 |
| 学习路线 | `/paths/` | 拟新增 `courses/paths.json` | 按路线顺序串联课程与技能点 |
| 跟练中心 | `/practice/` | `releases.index.json` + 从 Release 镜像的 viewer 资产 | 每门已发布课程一个在线跟练入口 |
| 作品实践 | `/projects/` | 拟新增 `courses/projects.json` | 以作品任务为中心的任务卡 |
| 知识中心 | `/learn/` | `site.json` 白名单中的学习者向文档 | 现 docs 页面按读者重新分组 |
| 开发者区 | `/dev/`（页脚与独立导航） | README、架构、性能、发布、贡献等现有文档 | 现有文档页移出主学习导航 |

导航重排为六个一级入口；桌面端用分组下拉（`<details>` 或 CSS `:focus-within`，零脚本），移动端用 `<details>` 折叠菜单；源码仓库、贡献指南与架构文档收进页脚。

## 4. 页面设计规格

### 4.1 首页（五屏）

1. 作品驱动：真实 Blender 成品做主视觉，副标题直接说明与普通教程的区别；主按钮直达跟练中心，下方显示由数据统计的课程/路线/作品任务数。
2. 课程探索：四张精选课程大卡（真实封面、学习成果、难度、步数、方法选型入口）+ 按方向浏览（家具、器皿、服饰）。
3. 教学差异：同一个模型从初始形态到最终几何的真实画面——蝴蝶结三帧（08 → 11 → 78 步）与 JK 百褶裙六阶段过程图，下方是三点机制说明（每步可回看、几何变化可观察、可离线复现）。
4. 在线跟练：跟练页真实界面大图、三条能力卡、进入跟练中心主按钮与四步学习流程。
5. 独立创作：来自 `courses/projects.json` 的作品任务卡（封面、难度、目标、验收示例、对照课程）。

### 4.2 课程库

每张卡片展示：封面、标题与一句话简介、难度（按操作量分档，而非只看步数）、步数与章节数、分类标签、状态（可在线跟练 / 可下载离线包）、CTA“查看课程 →”。支持按分类、难度、长度筛选与按名称搜索：默认是纯 HTML 分组列表，内联小脚本只做渐进增强（无脚本时内容全部可见）。

### 4.3 课程详情

上半部分：作品封面、课程名、简介、学习目标、Blender 版本、难度与预计步数；下半部分：章节表（章节号、标题、学习内容、步数）与三个入口——在线查看操作过程、下载离线跟练包、下载可编辑模型或独立回放脚本（以实际发布资产为准）；末尾放“本步检查清单”说明与相关作品任务。

### 4.4 跟练中心（核心页面）

直接托管 `studio.py build` 生成的 viewer：`/practice/<id>/` 打开即用，保留现有布局（步骤/章节导航、WebGL 三维演示、操作解释、时间线、逐帧、线框、前后对照）。视觉 token 统一来自 [engine/viewer.css](../engine/viewer.css)（改样式需按版本号重建发行版）。

边界：浏览器回放的是课程证据；“本步检查”只展示课程源 `hints`/`cues` 派生的静态对照清单，标注“对照提示”，不显示分数、不读取学员本机 Blender。

### 4.5 作品实践

以作品任务为中心，每个任务声明：目标作品、起始素材、关键技术要求、检查清单、参考成品。首批任务从现有正式课程派生变体（例如独立做一只不同结构的杯子、改变蝴蝶结宽度与飘带、换领口做 T 恤、独立完成一件家具），不凭空新增尚未验收的课程。

### 4.6 知识中心与开发者区

知识中心只放学习者向内容（Blender 基础、建模操作、拓扑知识、常见问题、素材下载）；开发者向的架构、性能、发布、贡献文档保留但移到 `/dev/` 与页脚。`site.json` 的 `docs` 白名单继续决定哪些文档公开。

## 5. 视觉系统

延续现有深色风格并整理为设计 token（全部沿用 `site_build.py` 的 CSS 变量，浅色模式走 `prefers-color-scheme` 覆盖）：

| 角色 | Token 方向 | 参考值 |
| --- | --- | --- |
| 背景 | 深蓝灰，非纯黑 | `--bg: #10171e`、`--panel: #0d1319` |
| 主色（Learning） | 薄荷绿 | `--link: #8ce4db` |
| 操作强调（Key Input） | 暖橙 | 拟新增 `--accent: #f2a65a`，用于关键输入与当前步骤 |
| 结构（Structure） | 中性卡片，弱化边框 | `--surface: #141f27`、`--line: #24343e` |
| 文字层级 | 主/次/弱 | `--fg: #e9f2f4`、`--soft: #c3d2d8`、`--muted: #8fa3ad` |

作品展示优先真实 Blender 渲染图：小尺寸 WebP（单张 ≤200 KB）放 `docs/media/` 入 Git；大图/视频走 Release 资产并按清单镜像。动效只用于状态变化；保留焦点可见、对比度与打印讲义能力。

## 6. 数据契约演进

| 文件 | 变更 | 兼容性 |
| --- | --- | --- |
| `site.json` | 新增 `home`（hero 文案、`featured` 课程、作品图引用）、`nav` 重组、文档分组 | 现有字段不变；全部走 `load_manifest` 严格校验 |
| `releases.index.json` | schema 1 → 1.1：每资产新增 `sha256` 与 `size`；新增 `viewer` 指向 `index.html`/`lesson.mp4`/`cover.jpg` | 1.0 清单仍可读（校验型字段缺省时镜像步骤跳过并降级） |
| `courses/catalog.json` | 沿用 `load`/`status`/`hidden`；可选 `cover`（仓库小图路径） | 现有字段不变 |
| `courses/paths.json`（拟新增） | 学习路线：节点 = 课程 + 顺序 + 说明 | 缺文件不生成 `/paths/` |
| `courses/projects.json`（拟新增） | 作品任务：目标、起始素材、技术要求、检查清单、参考成品 | 缺文件不生成 `/projects/` |

设计基线时拟新增的生成步骤（现行实现见 SITE.md / RELEASE-CI.md）：`scripts/play_mirror.py` 按 `releases.index.json` 校验 `sha256` 并把 viewer 资产装配到 `_site/practice/<id>/`；资产不齐时课程页只显示“尚未发布在线跟练”，不阻断部署。设计稿当时设想的 `site-manifest.json` 回执段现名为 `mirror`。若启用筛选/搜索，契约测试改为“禁止外部资源；内联脚本仅允许 site_build 生成的白名单片段”，并保留无脚本可读断言。

## 7. 存储、缓存与硬盘布局（设计基线）

> 以下为设计基线时的分层设想与方案记录；现行缓存键、Runner、清单与工作流事实统一见 [RELEASE-CI.md](RELEASE-CI.md)。

| 层 | 位置 | 放什么 | 容量与生命周期 | 入 Git |
| --- | --- | --- | --- | --- |
| L1 源码 | GitHub 仓库 | Markdown、JSON 声明、脚本、测试、小图（WebP ≤200 KB） | 小、版本化 | 是 |
| L2 成片归档 | GitHub Releases | 每版：`index.html`、`lesson.mp4`、`cover.jpg`、离线 ZIP、回执、`SHA256SUMS.txt` | 每版约 25 MB；tag 不可覆盖 | 否 |
| L3 Actions 缓存 | GitHub 托管缓存（`actions/cache`） | Pages 构建所需的 viewer 资产（设计设想按 `releases.index.json` 哈希缓存；现行实现只按 `artifacts.index.json` 哈希缓存，Release 资产另行拉取校验，见 RELEASE-CI.md）、Python 依赖 | 仓库级缓存额度内，长期未用自动淘汰；纯派生、丢了可重建 | 否 |
| L4 构建 runner 工作区 | 本地开发机或托管 runner 的 `build/`、`releases/` | 增量构建草稿缓存、已打包目录 | 每课程多版累积；本地 `releases/` 作为历史归档人工保留，不自动删除 | 否 |
| L5 Pages 站点 | GitHub Pages | 文档/课程页 + 镜像的跟练页（HTML + 封面 + 视频） | 每门约 16–19 MB；站点建议 ≤1 GB，流量有软上限 | 否 |

规则：

1. **Git 永不进生成 HTML 与视频**；缓存与镜像全部以清单里的 `sha256` 为校验根，缓存丢失可重建、内容错了校验会拦住。
2. **Pages 构建缓存（设计设想）**：缓存键曾在基线方案里设想取 `releases.index.json` 的文件哈希；现行实现键为 `hash(artifacts.index.json)`，`releases.index.json` 的 Release 资产由 `play_mirror.py --fetch` 单独下载并逐个校验，详见 RELEASE-CI.md。
3. **自托管磁盘复用（设计设想）**：基线方案曾设想 checkout 时保留被忽略目录（`clean: false`，只清 tracked 改动），让 `build/<id>` 草稿与 `releases/` 跨发布保留；现行 `course-release.yml` 使用 GitHub 托管 runner，不跨运行保留本地磁盘，断点恢复改由 BuildID 与 Actions Cache 实现（`clean: false` 不等于磁盘复用），详见 RELEASE-CI.md。
4. **Pages 体积与流量**：先镜像 `index.html + cover.jpg + lesson.mp4`；接近站点配额或流量时降级为只镜像 HTML 与封面，视频回退到 Release 下载或离线包。
5. 预算数字以上线后实测与 GitHub 当天文档为准，本页只保留基线期的分层思路。

## 8. 工作流编排（设计基线）

> 以下为基线期编排思路；现行工作流步骤、Runner 与缓存参数统一见 [RELEASE-CI.md](RELEASE-CI.md)。

- [pages.yml](../.github/workflows/pages.yml)：契约测试 → 缓存/校验 viewer 资产 → `site_build.py --no-releases --release-assets` → 装配 `_site/practice/` 与镜像回执 → 上传部署；仍不需要 Blender。
- [course-release.yml](../.github/workflows/course-release.yml)：设计基线时设想复用 runner 本地缓存做 `release_check` → 按需 build → pack → 发布 Release → 回写清单；现行实现运行在 GitHub 托管 `ubuntu-24.04` runner 上，以 BuildID + Actions Cache 做断点恢复。
- [ci.yml](../.github/workflows/ci.yml)：`run_tests.py --fast` 快检保持不变。

## 9. 分阶段路线与验收

- **Phase 0（已完成）**：声明式静态站、成片发布管线、阅读体验（章节/步骤深链、上下篇、Open Graph/canonical、404、sitemap/robots、浅色与打印）。
- **Phase 1（门户骨架）**：首页五屏、六入口导航、课程库大卡片、课程详情分区、跟练中心镜像、设计 token。验收：docs/site 契约与快检通过；线上 404/sitemap 正常；桌面与 420 宽无横向溢出；镜像资产 `sha256` 校验通过。
- **Phase 2（学习增强）**：真实渲染封面、常见错误与纠正、打印讲义、静态操作检查清单、viewer 视觉统一。
- **Phase 3（能力扩展）**：学习路线、作品实践任务、纯前端搜索、本地学习进度（`localStorage`）、AI 教学检查点。

每一阶段都按“先补契约测试 → 本地与线上验证 → 推送 master → Pages 自动部署”推进。

## 9.1 设计基线期实现记录（2026-12-22，历史）

> 以下为基线阶段当时的实现记录，不是当前状态；后续 Goblet V3 已正式发布并登记，在线跟练、发布清单与缓存实现均已演进，以 [SITE.md](SITE.md) / [RELEASE-CI.md](RELEASE-CI.md) 为准。

- **Phase 1A 已实现**：首页五屏（`site.json.home` + catalog/课程源派生）、六入口导航（学习 6 项平铺 + 开发者/参考 `<details>` 分组）、`courses/paths.json`（3 条路线）与 `courses/projects.json`（4 个实践任务）、`docs/LEARN.md` 知识中心、`dev/index.html` 开发者文档总览、课程库卡片化（学习难度词义 + 操作量次要 + 分类锚点）、课程详情分区（当前为学习内容优先：学习目标 → 课程章节 → 开始学习 → 独立实践 / 检查清单 / 发布包 → 默认折叠工程验证记录）、真实渲染封面 6 张、统一设计 Token 与 900/640px 响应式。
- **Phase 1B 已实现并本地验证**：`releases.index.json` 升至整数 schema 2（`assets{sha256,size}` 覆盖 `files`，`viewer{html,video,poster?}`，schema 1 旧条目仍可读为仅下载）；新增 `scripts/play_mirror.py`（`ready` / `video_missing` / `unavailable` 三态，`--fetch` 下载后二次校验、坏文件删除）；`site_build.py --release-assets` 在 ready 时字节复制 `index.html + lesson.mp4 + cover.jpg` 到 `practice/<id>/`，否则生成明确降级页；`pages.yml` 已接 `play_mirror.py --fetch` 再构建。用本机真实 `goblet-V2` 发布目录（HTML 7.5 MB + 视频 11.2 MB + 封面 143 KB）做过端到端试验：三态页面、SHA-256 校验、浏览器视频 seek/线框/420px 均通过。
- **Pages 直连课程产物最小实验（2026-12-22，已上线验证）**：新增根清单 `artifacts.index.json`（schema 1）与 `scripts/course_artifacts.py`（缓存逐文件重算 SHA-256、缺失/不符才从声明源拉取并二次校验）；`site_build.py` 优先使用 Pages 课程产物、无需 `releases.index.json` 条目也不伪造 Release 下载链接；`pages.yml` 恢复 `actions/cache` 缓存 → stage/verify → `site_build.py --release-assets` → 部署。goblet-V2 的 3 个 viewer 文件（HTML 7,573,237 B + lesson.mp4 11,201,759 B + cover.jpg 143,403 B，共约 19 MB）经一次性受控传递分支 `ci-artifacts` 提供（不合并进 master）；线上 `/practice/goblet/index.html` 返回 200，HTML 与 MP4 的 SHA-256 与清单一致，真实浏览器实测 103.2 s、36 步、Range seek 至 30 s、线框/单独看切换、420px 无横向溢出；`/practice/` 显示“完整在线跟练 · 资产 SHA-256 校验通过”，课程页出现“打开在线跟练”。随后完成 P0 缓存独立部署实验：删除远程 `ci-artifacts` 分支后 Pages workflow #36 成功、缓存 `lastAccessedAt` 从 03:00:20Z 更新到 03:02:52Z，线上 `/practice/goblet/` 三个文件 SHA-256 仍全部一致；冷缓存演练（临时使缓存键失配，等价缓存被驱逐）workflow #37 正常部署但如实降级（降级页 + `lesson.mp4` 404 + 跟练中心显示“镜像未就绪 · 降级”），撤销后 #38 命中暖缓存恢复完整在线播放（103.2 s / 36 步 / Range seek / 420px 无溢出）。（基线期时 Release 归档尚未发布；后续 Goblet V3 已通过正式发布流程登记。）
- **基线期后续事项（历史）**：当时记录的 `course-release.yml` 磁盘复用、缓存分键与专用生产者等事项已后续演进；现行实现以 RELEASE-CI.md 为准（GitHub 托管 runner + BuildID 断点缓存 + 清单缓存键）。<!-- 保留基线期记录，避免把当时状态误读为当前结论 -->
- **Goblet 在线闭环验收与作品实践闭环（2026-12-22，基线期记录）**：`tools/verify_goblet_online.py` 对线上 Pages 做 390/420/1280 真实浏览器验收（视频 1440×810 / 103.2 s、Range 206、三维 canvas 像素方差 ≥38、下一步 01→02→上一步 01、播放推进、±1 帧、无横向溢出、三条学习闭环链接全部通过；证据 `docs/media/evidence/goblet-online-{390,420,1280}.webp`）；`courses/projects.json` 新增 `goblet-variant` 任务，作品实践页每项任务增加“学习方法”行（课程副标题派生），课程详情页新增“学完之后的独立实践”反向列出任务目标与检查条件；`scripts/course_artifacts.py record` + 当时的 `.github/workflows/course-artifacts.yml` 提供不依赖 Release 的在线产物构建/记录流水线（该自托管工作流已于 2026-12-22 移除，仅保留手工 record 能力）；`ci-artifacts` 回源分支已恢复以消除暖缓存单点。
- 设计稿中“Phase 2 真实渲染封面”已提前到 Phase 1A 完成（6 张真实封面 + 1 张跟练界面图，来源见 `docs/media/README.md`）；`site-manifest.json` 回执字段名为 `mirror`（记录 `{version, state, reason}`）。

## 10. 风险与取舍

- 放宽“零脚本”契约需要显式白名单与无脚本可读断言，避免为了搜索/进度引入不可控脚本。
- 跟练页由 `studio.py` 在发版时生成，改其样式或结构需要递增版本号重出 Release；不能在清单里原地覆盖旧 tag。
- Pages 站点体积与流量受配额约束，视频类资产必须可降级；Hero 大图不直接入库。
- 根目录只保留入口脚本与仓库级声明；新增根清单必须同步更新 `tests/test_repo_layout.py` 白名单与 README 布局说明；清单 schema 演进保持向后兼容，旧字段缺失或资产不可达时显式降级而不是崩溃。
- **课程学习内容优先与跟练中心收纳（2026-12-22）**：课程详情把学习目标（390px top 3290→651px）、五章目录（第一章展开真实步骤与结果，其余章带真实结果摘要）与开始学习（在线跟练 / 观看成片 / 离线包）移到默认折叠的工程验证记录（完整专家判断卡）之前，移除重复 TOC，课程页 390px 总高 6741→4054px；跟练中心就绪课程置顶（首个就绪课程卡 top 853→235px，进入 390px 首屏），未发布课程收进默认折叠紧凑列表（10 门链接全部保留，390px 页面总高 5788→1927px；上游同轮发布 Lamp V2，列表数量由发布清单派生），课程详情入口全部保留。真实浏览器对照截图与指标见 `docs/media/evidence/learning-{before,after}-*.webp`、`learning-layout-*.json`，验收工具 `tools/verify_learning_layout.py`（另：`tools/audit_site_dedup.py` 的跳转壳校验补上 canonical 精确指向目标的负样本）。
