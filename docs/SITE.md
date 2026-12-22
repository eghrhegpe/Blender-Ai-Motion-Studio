# 静态站：从仓库源声明式派生

[项目首页](../README.md) · [架构边界](ARCHITECTURE.md) · [课程节奏](COURSE-PACING.md) · [性能显微镜](PERFORMANCE.md) · [拓扑原语交接](TOPOLOGY_OPS_HANDOFF.md) · [云主机交接](CLOUD_DEV.md) · [素材出处](SOURCES.md) · [静态站](SITE.md) · [课程工作流](../.agents/skills/motion-studio-course/SKILL.md)

站点不保存第二份内容。所有页面都由 `site_build.py` 从仓库现有源派生，只读标准库，不联网、不引入 Node 或第三方静态站框架：

```sh
python scripts/site_build.py            # 生成 _site/（已在 .gitignore）
python scripts/site_build.py --check    # 在内存里重新派生并与 _site/ 逐字节比对，过期则返回非零
python scripts/site_build.py --out DIR  # 写到别的目录
python scripts/site_build.py --no-releases   # 忽略本机 releases/（云端 / 公开构建）
```

用 `python -m http.server 8000 -d _site` 或直接打开 `_site/index.html` 预览；产物全部用相对链接，整个 `_site/` 可以离线拷贝。

## 派生关系

| 输出 | 唯一事实源 | 复用的现有逻辑 |
| --- | --- | --- |
| 文档页 `*.html` | `site.json` 的 `docs` 列表指向的 Markdown | `slug()` 与 `test_docs.py` 的 GitHub 锚点规则一致；链接与 `#锚点` 改写到输出布局 |
| 课程目录 `courses/index.html` | `courses/catalog.json` + `courses/<id>/<id>.json` | `course_library.load_catalog` / `difficulty` / `source_meta` |
| 课程页 `courses/<id>/index.html` | 同名课程 JSON 的 title/subtitle/summary/chapters/steps；可选 `courses/<id>/selection.json` 方法选型、`courses/<id>/judgment.json` 专家判断卡 | `course_library.release_entry` / `release_folders`；方法选型的操作量由 `course_library.selection_stats` 从对应课程 JSON 实时统计，`load_selection` 校验坏文件直接报错 |
| 发布包列表 · 本机 | 本机 `releases/<课程>-V<版本>/`（可选） | `course_library.release_entry`，与本机课程库同一套“文件是否齐全 / 是否附回执”判定 |
| 发布包列表 · 线上 | 仓库根的 `releases.index.json`（由发版工作流回写，`site.json` 用 `releases_index` 声明） | `releases_index.load_index` 校验清单；链接直接指向 GitHub Release 资产 |
| 链接到的本地资源 | 被 Markdown 引用的仓库文件，按原相对路径拷贝 | — |
| `site-manifest.json` | 所有输入与输出的 SHA-256 | 无时间戳，重复构建逐字节一致 |
| `404.html` | 站点首页 / 课程目录 / 第一篇文档 | 始终生成；声明 `base_url` 时用绝对地址，否则用相对链接 |
| `sitemap.xml` / `robots.txt` | 所有 HTML 输出（不含 404）+ `base_url` | 只在声明 `base_url` 时生成 |

## 声明文件 `site.json`

| 字段 | 作用 |
| --- | --- |
| `title` / `lang` | 站点名与 `<html lang>`；首页标题取自 `README.md` 的一级标题 |
| `docs` | 公开的 Markdown 页面清单（**白名单**：不列入的文档不会生成页面）；`slug` 决定输出路径，`nav` 覆盖导航文案 |
| `nav` | 顶栏分组；`items` 填文档 slug（如 `docs/ARCHITECTURE`）或 `courses` |
| `courses` | 课程目录的 slug 与标题；课程页由 `courses/*/*.json` 自动发现 |
| `exclude` | 仓库相对路径或通配符；命中目标的链接降级为纯文本、资源不拷贝（用于把内部文件挡在站点外） |
| `output` | 默认输出目录，`_site` |
| `description` | 站点描述（写入 `<meta name="description">` 与 Open Graph；未填时退回 `tagline`） |
| `base_url` | 站点绝对地址（不含末尾 `/`，如 `https://<用户>.github.io/<仓库>`）：生成 canonical、`og:url`、`sitemap.xml`、`robots.txt` 与 404 的绝对链接 |
| `repository` | `owner/name`：每页页脚追加“查看源码 / 在 GitHub 编辑”两个指向 `master` 的链接 |
| `releases_index` | 线上发布清单路径（`releases.index.json`）；声明了但文件不存在视为暂无线上发布，清单损坏或指向不存在的课程会直接报错 |

## 改内容时怎么做

- **新增/修改文档**：照常改 `README.md`、`docs/*.md` 或 `.github/` 里的社区文档，运行 `python scripts/site_build.py`。页内链接、图片与跨页锚点自动改写；不在 `docs` 列表里的被链接文件会按原路径作为原始文件拷贝。文档列表顺序同时决定每页底部的“上一篇 / 下一篇”。
- **深链接**：课程页的章节带 `#chapter-<n>`、每步带 `#step-<章>-<步>` 锚点（每步尾部有 `#` 链接），页顶有纯 HTML 的“章节导航”；页面内不出现任何脚本。
- **主题与打印**：颜色全部走 CSS 变量，`prefers-color-scheme: light` 下自动切换浅色方案；`@media print` 隐藏顶栏、页脚、章节导航与锚点，适合把课程页打印成讲义。
- **新增课程**：照常加 `courses/<id>/<id>.json` 并在 `courses/catalog.json` 登记分类；课程目录与课程页自动出现。
- **被取代的课程**：`catalog.json` 里旧版标 `status: "baseline"`（或 `"experiment"`）并写 `superseded_by`，课程目录和课程页会标注「已由 <课程> 取代」且排在正式课之后；中间实验可加 `"hidden": true`，不生成课程页、不进课程目录（课程源保留在仓库，链接会退化为纯文本或原始文件）。
- **方法选型**：课程目录旁可放 `courses/<id>/selection.json`（`course_library.load_selection` 校验，坏文件直接报错）。课程页在操作量标签后渲染醒目入口 `.method-callout`（链接到 `#method-selection`），正文在摘要后渲染「方法选型」：四个方法的判断顺序（`decisions`）、非互斥说明（`combine`）与对照表（`methods` 的何时选 / 何时不选 / 验收锚点）。课程目录页对应卡片带 `.method-entry` 入口与「推荐方法 vs 对照方法」的操作量对比句（`entry` + `contrast_sentence`）。步数、数值输入字符、手动选点由 `course_library.selection_stats` / `resolved_selection` 从对应课程 JSON 实时统计，不在 `selection.json` 里手抄；仓库内没有对照课程的方法（曲线、布料模拟）不列实测数字。宽度 ≤640px 时对照表按 `data-label` 改为纵向卡片（`@media(max-width:640px)`，无脚本）。`tests/test_method_selection.py` 校验来源结构、命令锚点、证据指标与渲染结果；`python courses/tshirt-d/tools/verify_selection_reading.py --shots <dir>` 用真实浏览器在 390 / 420 / 1280 px 下检查无横向溢出、手机端为堆叠卡片、目录卡片入口与顶部锚点存在。
- **方法选型**：课程目录旁可放 `courses/<id>/selection.json`（`course_library.load_selection` 校验，坏文件直接报错）。课程页在摘要后渲染「方法选型」：判断顺序（`decisions`）与四方法对照表（`methods` 的何时选 / 何时不选 / 验收锚点）。步数、数值输入字符、手动选点由 `course_library.selection_stats` 从对应课程 JSON 实时统计，不在 `selection.json` 里手抄；仓库内没有对照课程的方法（曲线、布料模拟）不列实测数字。`tests/test_method_selection.py` 在单元门禁里校验来源结构、课程命令锚点、证据指标一致性与页面渲染结果。
- **专家判断卡**：课程目录旁可放 `courses/<id>/judgment.json`（`course_library.load_judgment` 校验，坏文件直接报错）。课程页在「方法选型」之后、章节之前渲染「专家判断卡」：每张卡对应一个章节，含动手前判断（`gate`）、观察信号（`signal`）、决策与理由（`decisions`）、被否决的替代做法（`alternatives`）、失效信号与诊断修复（`failures`，每条命名一个负样本变异）、可选边界环探头（`probe`）与可迁移场景（`transfer`）。负样本由 `scripts/judgment_gate.py` 在真实 Blender 导出上逐个验证，`judgment.json` 进入 `site-manifest.json` 的 `inputs`，`tests/test_judgment_cards.py` 对账判断卡来源、变异落点、探头数学与已记录实测结果。
- **不想公开某页**：从 `docs` 移除并把路径加入 `exclude`，链接会变成纯文本，文件也不会进 `_site/`。
- **校验**：`python tests/test_site_build.py` 覆盖确定性、内部链接与锚点可解析、课程页派生、排除规则、发布包相对链接、元信息/上下篇/章节锚点/404/sitemap、`--check`、拒绝覆盖非站点目录。`python tests/test_docs.py` 另外核对 `site.json` 的 `docs` 清单里每个源文件真实存在，且公开的 Markdown 都能在 [docs/INDEX.md](INDEX.md) 找到索引。`run_tests.py` 默认把两者当审计项（`WARN`），`--strict` 或 `--strict-site` / `--strict-docs` 升级为门禁。

## 部署与边界

- `.github/workflows/pages.yml` 在推送到 `master` 或手动触发时运行 `python tests/test_docs.py`、`python tests/test_repo_layout.py`、`python tests/test_site_build.py` 与 `python scripts/site_build.py --no-releases`，用官方 Pages 工作流发布 `_site/`；产出目录不入库。首次启用需在仓库 Settings → Pages 把 Source 设为 GitHub Actions。
- `.github/workflows/ci.yml` 在 `pull_request` 与推送到 `master` 时运行不依赖 Blender 的 `python run_tests.py --fast`（文档、静态站与纯 Python 单元测试），作为合入前的快速门禁；Pages 工作流保留自己的三项结构检查后再部署。
- `releases/` 不在 Git 里。云端构建（`--no-releases`）只忽略本机目录，仍会读提交进仓库的 `releases.index.json`，在课程页列出线上发布的版本与 GitHub Release 下载链接；本机构建时会额外列出 `releases/` 下的版本（这些相对链接只在 `_site/` 与 `releases/` 同级的本机布局下有效）。线上构建流程、runner 准备与“何时真的需要重建”的判据见 [RELEASE-CI.md](RELEASE-CI.md)。
- 站点内容继承仓库的[许可范围](LICENSE-SCOPE.md)：公开部署前先确认要公开的页面清单。
- 不要把生成后的 HTML 手改回仓库，也不要给站点加第二份手写目录或课程元数据。