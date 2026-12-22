# 开发者 / 参考文档与课程库窄屏改版截图（验证证据）

> 实验记录 · 当轮原始验收说明，不代表当前版本。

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
