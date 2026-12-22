# 学习者端信息架构收敛（首页 / 课程库 / 跟练中心 / 播放器壳）

> 实验记录 · 当轮原始验收说明，不代表当前版本。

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
