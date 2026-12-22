# 蝴蝶结宣传动图

`bow-preview.gif` 是真实课程的节选，不是 Blender 原生界面录屏。镜头取自第 1、6、8、9、11 步和片尾，跳过了其余建模操作。

按项目 README 装好 Blender、Python 渲染依赖、FFmpeg 与字体后，在项目根目录用一份临时课程副本生成：

```sh
mkdir -p build/bow-teaser
cp courses/bow/bow.json build/bow-teaser/bow.json
blender -b --factory-startup --python-exit-code 1 --python engine/export.py -- build/bow-teaser/bow.json
python docs/media/render_bow_preview.py build/bow-teaser/bow.json docs/media/bow-preview.gif
```

无窗口 Linux 使用主 README 中的 EGL 和字体配置。不同 Blender、字体和渲染环境不保证输出文件逐字节相同。

## 站点封面与跟练界面图

`docs/media/covers/*.webp` 与 `practice-view.webp` 都是真实渲染或真实界面截图的压缩副本（供 GitHub Pages 小体积加载，均在 ~6–40 KB），不是设计稿或占位插画。原图/初版来源如下，统一按 ≤920px 宽、WebP 有损压缩生成：

| 文件 | 来源 | 说明 |
| --- | --- | --- |
| `covers/goblet.webp` | 本机发布 `releases/goblet-V2/cover.jpg` | 高脚花器（薄壳版）成片封面，35 步 |
| `covers/lamp.webp` | 本机发布 `releases/lamp-V1/cover.jpg` | 蘑菇台灯成片封面，44 步 |
| `covers/cup.webp` | `build/cup/preview/frame-22.png`（本机 Blender 预览帧） | 陶瓷杯建模过程帧 |
| `covers/tshirt-d.webp` | `courses/tshirt-b2/evidence/hero.png` | **诚实说明**：取自同方向 T 恤 B2 基准渲染的主视觉，不是 D 版逐帧成品；等 D 版出正式封面后替换 |
| `covers/skirt.webp` | `workbench/skirt-spike/spike_out/spike.jpg` | JK 百褶裙试作渲染 |
| `covers/bow.webp` | `docs/media/bow-preview.gif` 最后一帧（蝴蝶结完成镜头） | 蝴蝶结最终成品封面；原先第 18 帧只是起形阶段的长方体，已替换 |
| `covers/skirt.webp` | `workbench/skirt-spike/spike_out/spike.jpg` 右下「阶段结果 · 16 褶 A 字裙」面板 | 百褶裙最终成品封面（裁切 16:9）；原先用整张六格拼接，已替换 |
| `showcase/bow-step08.webp` | `docs/media/bow-preview.gif` 第 21 帧（步骤 08 / 78） | 首页「教学差异」三帧对比：起形长方体 |
| `showcase/bow-step11.webp` | `docs/media/bow-preview.gif` 第 61 帧（步骤 11 / 78） | 首页「教学差异」三帧对比：收腰 + 二级细分 |
| `showcase/skirt-process.webp` | `workbench/skirt-spike/spike_out/spike.jpg` 整图缩放到 820px 宽 | 首页「教学差异」六阶段真实操作画面（间隔式弃选 → 16 点内收 → 向下挤出 → 放大下摆 → 正视图检查 → 16 褶 A 字裙） |
| `practice-view.webp` | `courses/tshirt-d/evidence/web_hud_d.png` | 跟练页实拍：左侧演示、右侧同步三维模型、下方时间线与步骤切换 |
| `presentation-settings.webp` | 本机 Chromium 对 `build/block --theme classroom` 跟练页的实拍截图 | Classroom 主题与右上角「播放设置」入口；裁掉底部留白后压缩至 920px 宽 |

前两张来自不入 Git 的本机发布目录，需要先在本机用 Blender 重新出片才能得到同源原图；其余源文件都在仓库内（`courses/tshirt-b2/evidence/hero.png`、`workbench/skirt-spike/spike_out/spike.jpg`、`docs/media/bow-preview.gif`、`courses/tshirt-d/evidence/web_hud_d.png`）。封面优先级：`site_build.py` 先找 `docs/media/covers/<课程id>.*` 仓库小图；没有时若该课程镜像为 `ready`，直接复用构建时已从 Release 下载并校验的 `cover.jpg`（输出到 `practice/<id>/cover.jpg`）；两者都没有才退回带网格纹、分类与标题的 CSS 课程占位（手机端高 6.2rem）。因此新课程发版后不需要再往仓库补封面图，也不需要在 `site.json` 里逐门登记。

## 首页改版前后截图（验证证据）

`docs/media/evidence/home-{before,after}-{390,420,1280}.webp` 是首页视觉升级前后的整页截图（Playwright Chromium，已滚动加载懒加载图片），只作验收对照，不被站点页面引用：

| 宽度 | 改版前 | 改版后 |
| --- | --- | --- |
| 390px | `home-before-390.webp`（顶栏高 318px） | `home-after-390.webp`（顶栏高 156px，五屏齐全） |
| 420px | `home-before-420.webp`（顶栏高 207px） | `home-after-420.webp`（顶栏高 156px） |
| 1280px | `home-before-1280.webp`（无对比屏、无跟练屏） | `home-after-1280.webp`（五屏齐全） |

复现：`python tools/verify_home_reading.py --shots DIR --chromium /usr/local/bin/chromium`。

## 开发者 / 参考文档与课程库窄屏改版截图（验证证据）

`docs/media/evidence/narrow-{before,after}-{dev,courses,release-ci,architecture,contributing}.webp` 是开发者入口、课程库、参考/开发者文档在 390px 下的整页截图对照（Playwright Chromium，懒加载图片已展开；改版前取自 `origin/master@1b8bb5e` 本地构建），只作验收对照，不被站点页面引用：

| 页面 | 改版前 | 改版后 |
| --- | --- | --- |
| `dev/index.html` | 17 张等权纯文本卡平铺；展开「参考」菜单右侧到 401px（390px 视口外 11px） | 按「开发者文档 / 参考文档 / 更多工程档案」分组的文档卡，带摘要、统计与返回入口；390px 菜单左右 15px 内收不越界 |
| `courses/index.html` | 纯文字目录页；6 张无封面课程卡为 200px 高暗色空白块 | 与首页一致的 hub 头部与学习成果行；无封面卡改为 99px 高网格纹课程卡 |
| `docs/RELEASE-CI.html` | 整页宽 591px（390px 下横向溢出 201px），表格需内部横滚 246px，3 个代码块被裁切 | 文档页宽 390px 无溢出；表格按行堆叠为带列名的卡片，代码块自动换行 |
| `docs/ARCHITECTURE.html` | 1 个表格需横滚 131px，1 个 ASCII 流程图被裁切 | 表格堆叠、代码块换行，无页面溢出 |
| `CONTRIBUTING.html` | 2 个代码块横向被裁切 | 代码块自动换行 |

完整 13 页 × 390/420/768/1024/1280 与 320–1440 顶栏扫描读数在 `docs/media/evidence/narrow-pages-report.json`（`ok: true`：页面溢出 0、手机端表格横滚 0、代码块裁切 0、菜单越界 0、顶栏品牌/菜单重叠 0；`docs/INDEX.html` 已合并为跳转壳并单独校验不在 sitemap）。复现：`python tools/verify_narrow_pages.py --shots DIR --json-out report.json --chromium /usr/local/bin/chromium`。

顶栏菜单另存 `docs/media/evidence/header-{before,after}-{390,768,1070}.webp`（`courses/goblet/index.html` 首屏，844px 高视口）对照：

| 宽度 | 改版前 | 改版后 |
| --- | --- | --- |
| 1070px | 顶栏 96px；「开发者 / 参考」是双层边框 + 外层 padding 的大按钮（高 51px），和纯文字主导航不齐 | 顶栏 61px；两个菜单改为与主导航同字号的无边框链接，和品牌、7 个主导航同处一行 |
| 1024px | 顶栏 170px；品牌被挤到第二行，「参考」被挤到下一行左侧成孤立按钮 | 顶栏 61px；单行对齐无换行 |
| 768px | 顶栏 175px；品牌纵向居中在主导航旁，两个菜单在下方右侧 | 顶栏 84px；品牌与菜单同一行靠右，主导航独占下一行 |
| 390px | 顶栏 156px；主导航横滚，「开发者 / 参考」在下一行左侧各占一大块按钮 | 顶栏 84px；品牌左、两个紧凑菜单右，主导航独占下一行横向滚动 |

顶栏扫描覆盖 320 / 390 / 600 / 768 / 900 / 1070 / 1440：品牌与菜单不重叠、垂直中心差 ≤9px、菜单全部在视口内。

## RenderPlan 阶段 A 布局基线截图

`evidence/layout-goblet-{1440,900,500}.webp` 是真实线上高脚花器跟练页在 Chromium 1440/900/500px 视口下的整页截图（由 `python3 tools/layout_audit.py measure-web --url https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/practice/goblet/index.html --out /tmp/web-measure.json --shots /tmp/layout-web` 生成，再压缩到 ≤920px 宽），用于阶段 A 三端布局事实普查与响应式断点核对，不被站点页面引用。

## Goblet 在线跟练验收截图

`docs/media/evidence/goblet-online-{390,420,1280}.webp` 是线上 Pages 的 `practice/goblet/index.html` 在真实 Chromium 中完成交互验收后的整页截图（依次点过下一步/上一步、播放、±1 帧），只作验收证据，不被站点页面引用：

| 宽度 | 证据文件 | 实测读数 |
| --- | --- | --- |
| 390px | `goblet-online-390.webp` | 无横向溢出，canvas 365×205，视频 1440×810 / 103.2s |
| 420px | `goblet-online-420.webp` | 无横向溢出，canvas 393×221，视频 1440×810 / 103.2s |
| 1280px | `goblet-online-1280.webp` | 两栏跟练界面，canvas 592×333，视频 1440×810 / 103.2s |

复现：`python tools/verify_goblet_online.py --shots DIR --json-out report.json --chromium /usr/local/bin/chromium`。完整读数另存 `docs/media/evidence/goblet-online-report.json`。

## RenderPlan 阶段 D 证据

- `evidence/layout-square-goblet-step04.webp`、`evidence/layout-square-goblet-step33.webp`：真实 `goblet` 课程 `python3 studio.py build goblet --share square` 的方形短片抽帧（1080×1080，仅缩为 WebP 压缩副本），用于核对 1080×880 舞台 + 200px 文字带的标题、按键、提示与页脚间距；不被站点页面引用。
- `evidence/theme-preview-{studio,classroom,minimal}.webp`：`python3 tools/theme_preview.py <主题> --out /tmp/theme-preview-<主题>` 生成的 1640×760 合并对照图（紧凑 480×537、方形 1080×1080、竖屏 1080×1920 真实分享渲染帧，示意舞台），用于验证自定义主题只替换视觉 Token、不改变 RenderPlan 布局；不被站点页面引用。

## 页面去重基线与第一轮结果（验证证据）

`tools/audit_site_dedup.py` 对构建产物做页面级去重审计：唯一 `title` / `h1` / `meta description`、旧入口跳转壳与 canonical/sitemap 一致性，并列出正文 token 重合度候选对（只报告，不自动删页）。基线报告 `docs/media/evidence/page-dedup-before.json`，第一轮结果 `docs/media/evidence/page-dedup-report.json`：

| 指标 | 改版前 | 改版后 |
| --- | --- | --- |
| 总页面 / 可索引页面 | 39 / 38 | 39（含 1 个跳转壳）/ 37 |
| 重复 `title` / `h1` | 0 / 0 | 0 / 0 |
| 重复 `meta description` 组 | 1 组（22 个页面共用全站 tagline） | 0（全部派生唯一描述） |
| 文档目录入口 | `dev/index.html` 与 `docs/INDEX.html` 两份目录 | 唯一目录 `dev/index.html`；`docs/INDEX.html` 为跳转壳，旧链接可达且不进 sitemap |
| 正文高重合候选对（containment ≥0.65 且 Jaccard ≥0.35） | 9 对 | 9 对（均为课程详情页的共享模板骨架，保留人工判断） |

复现：`python tools/audit_site_dedup.py --fail-on-duplicates --json-out docs/media/evidence/page-dedup-report.json`；真实浏览器窄屏检查：`python tools/verify_narrow_pages.py --chromium /usr/local/bin/chromium --json-out docs/media/evidence/narrow-pages-report.json`。


## 课程学习内容优先与跟练中心收纳对照（真实浏览器）

同一 Goblet V3 课程与跟练中心在 390px / 1070px 的真实 Chromium 整页截图；改版前取自同一 `origin/master` 基线提交的构建，改版后取自本分支构建，两侧挂载同一份 `release-assets`（Goblet V3 + 上游同轮发布的 Lamp V2），只比较布局变化：

| 页面 | 390px 前 → 后 | 1070px 前 → 后 |
| --- | --- | --- |
| Goblet 课程页 | `learning-before-390-course.webp`（6741px）→ `learning-after-390-course.webp`（4054px） | `learning-before-1070-course.webp`（4160px）→ `learning-after-1070-course.webp`（2721px） |
| 跟练中心 | `learning-before-390-practice.webp`（5788px）→ `learning-after-390-practice.webp`（1927px） | `learning-before-1070-practice.webp`（3428px）→ `learning-after-1070-practice.webp`（1561px） |

指标记录：`learning-layout-before.json`（报告模式，旧布局）与 `learning-layout-report.json`（新布局契约，`failures: []`）。同轮上游登记的 Lamp V2 使未发布课程由 11 门变为 10 门，列表内容由 `releases.index.json` 动态派生。

复现：

```bash
# 1) 本地构建与线上等价的跟练镜像（只拉 viewer 所需的 HTML / MP4 / 封面）
python scripts/play_mirror.py --index releases.index.json --assets-dir /tmp/release-assets --fetch --course goblet
python scripts/site_build.py --out /tmp/site-learning-after --no-releases --release-assets /tmp/release-assets

# 2) 390 / 1070 真实浏览器截图 + 学习顺序/首屏/收纳契约检查
python tools/verify_learning_layout.py --site-dir /tmp/site-learning-after \
  --shots /tmp/learning-shots --chromium /usr/local/bin/chromium \
  --json-out docs/media/evidence/learning-layout-report.json

# 3) 对照同一 master 基线的旧布局（只记录指标，不执行新契约断言）
git worktree add --detach /tmp/baseline-master origin/master
(cd /tmp/baseline-master && python scripts/site_build.py --out /tmp/site-learning-before --no-releases --release-assets /tmp/release-assets)
python tools/verify_learning_layout.py --site-dir /tmp/site-learning-before \
  --shots /tmp/learning-shots-before --chromium /usr/local/bin/chromium \
  --json-out docs/media/evidence/learning-layout-before.json --tag before --report-only
```

## 学习者端信息架构收敛（首页 / 课程库 / 跟练中心 / 播放器壳）

基线 `origin/master`（`f0bd1c0`）与收敛提交、同一份本地 `release-assets`（仅 Goblet V3 ready）下，用 Playwright 对 390px 与 1280px 做整页截图和高度统计，并用 `tools/verify_home_reading.py`、`tools/verify_learning_layout.py`、`tools/verify_narrow_pages.py` 校验新契约：

| 页面 | 390px 总高 | 1280px 总高 | 变化要点 |
| --- | --- | --- | --- |
| 首页 | `ia-before-home-390.webp`（7295px）→ `ia-after-home-390.webp`（4333px，-41%） | `ia-before-home-1280.webp`（5481px）→ `ia-after-home-1280.webp`（4609px，-16%） | 删除方向卡、能力卡、四步流程；DOM 图片 17 → 10；主 CTA 改为「开始选课」；≤640px 的 4 张精选课程为横向吸附卡片带（82% 宽，封面 eager），首屏下方不再纵向铺开四张卡 |
| 课程库 | `ia-before-courses-390.webp`（6250px，旧基线）→ `ia-after-courses-390.webp`（6542px，当前 13 门；同一 13 门改动前 6945px） | `ia-before-courses-1280.webp`（3357px，旧基线）→ `ia-after-courses-1280.webp`（3734px，当前 13 门；同一 13 门改动前 4173px） | 唯一课程总目录；头部压成一行标题/统计/CTA；路线只留路线名、难度与课程顺序，三条说明合并折叠（≤640px 仍为 84% 宽横向吸附卡片带）；难度筛选 + 题材锚点 + 「难度说明」合并同一工具栏；少一个独立页面 |
| 作品实践 | `ia-before-projects-390.webp`（4964px）→ `ia-after-projects-390.webp`（3307px，-33%） | `ia-before-projects-1280.webp`（2821px）→ `ia-after-projects-1280.webp`（1903px，-33%） | 去掉学习方法与参考成品行，只保留目标、技术要求、检查清单、先修课程 |
| 跟练中心 | `ia-before-practice-390.webp`（6314px）→ `ia-after-practice-390.webp`（949px，-85%） | `ia-before-practice-1280.webp`（3418px）→ `ia-after-practice-1280.webp`（844px，-75%） | 只列 ready 课程（本地 11 → 1 张卡）；删除未发布/降级目录、大图与界面预览入口 |
| 课程详情（390，Goblet） | `ia-before-course-390.webp`（4054px）→ `ia-after-course-390.webp`（3228px，-20%） | `ia-layout-after.json` 1070px：2755 → 2244px | 新增路线上一门/下一门；ready 入口指向播放器壳；镜像受限指向降级说明；学习目标改为章节里程碑链接（不再逐字重复章节结果），练习检查清单与发布包默认折叠 |
| 课程详情（斜背椅，390 / 1772 同素材） | `course-density-before-chair-390.webp`（2467px）→ `course-density-after-chair-390.webp`（2013px，-18%） | 1772×909：`course-density-before-chair-1772.webp`（1862px，主栏 1088px / 61.4%）→ `course-density-after-chair-1772.webp`（1257px，主栏 1408px / 79.5%，首章 top 619→165px） | 删除重复的「学习目标」里程碑列表与 `.chapter-preview` 结果预览（正文可见文本 765→575 字，-25%）；≥1000px 宽屏改为左栏概览 + 右栏章节双栏，手机保持单栏；1070px 课程详情 1862→1512px |
| 课程详情入口去重（斜背椅镜像 ready） | `course-actions-before-chair-390.webp`（2272px）→ `course-actions-after-chair-390.webp`（1644px，-28%） | `course-actions-before-chair-1772.webp`（1257px）→ `course-actions-after-chair-1772.webp`（994px，-21%） | 删除底部 `#start-learning` 三张学习方式卡（在线跟练 / 离线 ZIP / 模型与回放），顶部概览栏直接放唯一主按钮「打开在线跟练 →」；下载链接只在默认折叠的 `#releases`「课程文件与发布包」列一次：页内重复 release URL 4 → 0，`.entry` 3 → 0；390 / 1772 首屏即可见主操作（top 350 / 336px） |
| 播放器壳 | 无独立壳页 → `ia-after-shell-390.webp`（1121px） | 无独立壳页 → `ia-after-shell-1070.webp`（1001px） | 轻量导航条 + 只列 ready 的课程切换器 + iframe 嵌入原始镜像 |

指标记录：`ia-layout-before.json`（旧布局报告）、`ia-layout-after.json`（新布局契约，`failures: []`）与 `ia-convergence-report.json`（两版上述读数 + `mobile_card_strips` 横向卡片带的宽度/吸附/验收入口汇总 + `course_detail_density` 宽屏双栏/去重读数）。`verify_learning_layout.py` 现在同时检查 390 / 1070 / 1772，宽屏要求双栏、主栏占比≥72%、首章进入首屏；页面内重复的「学习目标」、里程碑链接与 `.chapter-preview` 数量必须为 0（`course_detail_density.before/after` 留存同素材对照）。本轮再增加页内功能重复守卫：`#start-learning` 与 `.entry-grid` 必须为 0；主操作必须在概览栏、指向播放器壳、文案为「打开在线跟练」且首屏可见；`#releases` 必须默认折叠且其中每个 href 只出现一次，整个 `main` 中同一 `releases/download` URL 也不得重复（`course_detail_actions` 留存本轮读数）。这种检查比纯文本相似度更可靠：它抓的是“同一用户动作/同一资源被渲染成多个入口”的结构性重复，`audit_site_dedup.py` 仍负责跨页重复，二者互补。手机端横滑带由 `verify_home_reading.py` 真实滑到末卡并确认落入视口；`verify_narrow_pages.py` 只豁免 `overflow-x:auto/scroll` 且 `scrollWidth > clientWidth` 的真实横向滚动容器子孙，文档与容器自身越界仍判失败。线上首轮验收记录：`ia-online-verify.json`（Pages 部署后 `verify_goblet_online.py` 在 390/420/1280 全部通过，`failures: []`）。

复现：

```bash
# 1) 当前新架构构建（本机已有 release-assets/course-goblet-V3）
python scripts/site_build.py --no-releases --release-assets release-assets --out build/ia-after

# 2) 旧架构基线构建（f0bd1c0 为 origin/master 收敛前提交）
git worktree add --detach /tmp/ia-baseline f0bd1c0
(cd /tmp/ia-baseline && python scripts/site_build.py --no-releases --release-assets /home/user/motion-studio/release-assets --out /home/user/motion-studio/build/ia-before)

# 3) 新契约真实浏览器验收（截图与指标）
python tools/verify_home_reading.py --chromium /usr/local/bin/chromium --shots /tmp/ia-after-shots
python tools/verify_learning_layout.py --site-dir build/ia-after --chromium /usr/local/bin/chromium \
  --shots /tmp/ia-after-shots --json-out /tmp/ia-after-layout.json --tag after
python tools/verify_narrow_pages.py --chromium /usr/local/bin/chromium --json-out /tmp/ia-narrow.json
python tools/audit_site_dedup.py --fail-on-duplicates

# 4) 线下对比（旧布局只记录指标，不套新契约）
python tools/verify_learning_layout.py --site-dir build/ia-before --chromium /usr/local/bin/chromium \
  --shots /tmp/ia-before-shots --json-out /tmp/ia-before-layout.json --tag before --report-only

# 5) 线上验收（GitHub Pages 部署完成后）
python tools/verify_goblet_online.py --chromium /usr/local/bin/chromium \
  --json-out docs/media/evidence/ia-online-verify.json
```

## 第六轮连续片段 A/B 教学验证（验证证据）

`evidence/clip-ab-r6-{goblet-extrude,tshirt-collar,skirt-hem}-square-ab.mp4` 是 `python3 tools/semantic_inset_clip_ab.py` 从真实主视频帧只读生成的 3 段连续方形 A/B 对照（每段 4.3–4.4s；左 A / 右 B，2176×1136 30fps H.264 yuv420p + AAC，带常驻标题和操作前/中/后阶段标记），只用于人工评审，不被站点页面引用。`evidence/clip-ab-r6.json` 记录逐帧等价、Goblet 动态操作环连续追踪（84/84 帧在固定裁剪窗内）、显示倍率 vs 主视频像素上采样、零额外 GPU 渲染的逐帧叠加成本与参考墙钟投影。离线对照中输入均为已渲染主视频帧（不含新 GPU 渲染）；脚本不修改生产渲染、分享编码或触发集合。详见 [CLIP-AB-R6.md](../CLIP-AB-R6.md)。
## 跟练页精简工具栏证据

`evidence/viewer-toolbar-1070.webp`、`viewer-toolbar-390.webp`、`viewer-toolbar-1070-view.webp` 与 `viewer-toolbar-1070-settings.webp` 是精简工具栏后的真实 Chromium 截图：三维视图的 6 个辅助按钮收进单个「视图」弹层，播放节奏与速度收进头部「播放设置」浮层，主操作行只保留上一步 / 重播本步 / 下一步与出招表（逐帧改用左右方向键或拖动时间轴）；当前步骤信息只在底部步骤条高亮显示一次，不再在控制行重复。`evidence/viewer-moves-practice-1070.webp` 与 `viewer-moves-practice-390.webp` 是 Chair 第 37 步「向后倾斜」进入「出招表 → 练」后的真实按键跟练截图：答案先遮罩，操作提示仅给语义线索，按提示键后逐项点亮，支持提示、重来、看视频这一步；390px 下无横向溢出。

## 播放器壳与课程数据拆分证据

`evidence/viewer-split-site-{1070-step10,390-moves,skirt-1070,learn-390}.webp` 与 `viewer-split-bad-pool.webp` 是 split 播放器接入 `site_build.py` 后的真实 Chromium 截图（本地 HTTP + Range：Goblet V3 390/1070px 出招表与暂停跳步、Skirt V1 packed geometry 三维渲染、390px `learn` iframe 壳、越界池引用错误页），仅作验收对照，不被站点页面引用。读数与产物记录在 `evidence/viewer-split-site-build.json`、`evidence/viewer-split-site-report.json` 与 `evidence/viewer-split-manifest.json`；上一轮缓存实验（`viewer-split-cache.json`、`viewer-split-{390,1070}-{page,moves}.webp`、`viewer-split-incompatible.webp`、`viewer-offline-v3-release-390.webp`）保留作原理对照。复现命令与指标口径见 [VIEWER-SPLIT.md](../VIEWER-SPLIT.md)。

## 第七轮 add_inset 单步生产预览证据（验证证据）

`evidence/inset-prod-preview-goblet-step12-square.mp4` 与同名 `.json` 是 `python3 tools/inset_production_preview.py` 对 Goblet #12 生成的 opt-in 单步方形预览（1080×1080、30fps、84 帧、H.264/yuv420p + AAC）。报告记录编码前真实布局/操作卡预检、面板外 84/84 帧与生产 plain 方形帧逐字节一致、对第六轮 PIL 参考的像素差异、叠加/额外主帧解码耗时与整课边际成本投影（3.403%，<5% 实验目标但非硬门禁）。该视频仅作工程验证证据，不被站点引用；默认生产路径与触发集合未改。详见 [INSET-PROD-PREVIEW-R7.md](../INSET-PROD-PREVIEW-R7.md)。

## 第八轮 Goblet 全课程 opt-in add_inset 预览证据（验证证据）

`evidence/inset-course-preview-goblet-square.json` 是 `python3 tools/inset_course_preview.py` 对 Goblet 完整课程（35 步/2931 帧）生成的 opt-in 全课程方形对比证据：4 个 `add_inset` 触发步骤共 323 帧面板外与 plain 同帧逐字节一致、31/31 未触发步骤 MP4 字节一致、同轮墙钟 51.031s→51.691s（+1.294%）、零额外 GPU 场景渲染。该证据仅记录工程一致性与成本，不包含教学效果结论，不被站点页面引用；默认生产路径与触发集合未改。详见 [INSET-COURSE-PREVIEW-R8.md](../INSET-COURSE-PREVIEW-R8.md)。

## 第九轮 opt-in add_inset 可播放预览包证据（验证证据）

`evidence/inset-course-preview-goblet-square-published.json` 记录第九轮 `tools/inset_course_preview.py --out-dir` 生成的 Goblet 全课程 opt-in 方形预览包验证结果：35 条分步 MP4 + `full.mp4` + `manifest.json` + `使用说明.txt`，manifest 标记 4 个 `add_inset` 触发步骤；面板外 323/323 帧一致、31/31 未触发步骤字节一致、同轮墙钟 +1.224%、零额外 GPU 场景渲染。预览包位于本地 `build/goblet/inset-preview-r9/`（不随仓库跟踪、不被站点或 release 引用）；默认生产路径未改。详见 [INSET-PREVIEW-PACKAGE-R9.md](../INSET-PREVIEW-PACKAGE-R9.md)。
