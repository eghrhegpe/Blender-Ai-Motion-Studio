# 页面去重基线与第一轮结果（验证证据）

> 实验记录 · 当轮原始验收说明，不代表当前版本。

`tools/audit_site_dedup.py` 对构建产物做页面级去重审计：唯一 `title` / `h1` / `meta description`、旧入口跳转壳与 canonical/sitemap 一致性，并列出正文 token 重合度候选对（只报告，不自动删页）。基线报告 `docs/media/evidence/page-dedup-before.json`，第一轮结果 `docs/media/evidence/page-dedup-report.json`：

| 指标 | 改版前 | 改版后 |
| --- | --- | --- |
| 总页面 / 可索引页面 | 39 / 38 | 39（含 1 个跳转壳）/ 37 |
| 重复 `title` / `h1` | 0 / 0 | 0 / 0 |
| 重复 `meta description` 组 | 1 组（22 个页面共用全站 tagline） | 0（全部派生唯一描述） |
| 文档目录入口 | `dev/index.html` 与 `docs/INDEX.html` 两份目录 | 唯一目录 `dev/index.html`；`docs/INDEX.html` 为跳转壳，旧链接可达且不进 sitemap |
| 正文高重合候选对（containment ≥0.65 且 Jaccard ≥0.35） | 9 对 | 9 对（均为课程详情页的共享模板骨架，保留人工判断） |

复现：`python tools/audit_site_dedup.py --fail-on-duplicates --json-out docs/media/evidence/page-dedup-report.json`；真实浏览器窄屏检查：`python tools/verify_narrow_pages.py --chromium /usr/local/bin/chromium --json-out docs/media/evidence/narrow-pages-report.json`。
