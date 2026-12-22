# 课程学习内容优先与跟练中心收纳对照（真实浏览器）

> 实验记录 · 当轮原始验收说明，不代表当前版本。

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
