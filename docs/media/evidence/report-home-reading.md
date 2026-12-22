# 首页改版前后截图（验证证据）

> 实验记录 · 当轮原始验收说明，不代表当前版本。

`docs/media/evidence/home-{before,after}-{390,420,1280}.webp` 是首页视觉升级前后的整页截图（Playwright Chromium，已滚动加载懒加载图片），只作验收对照，不被站点页面引用：

| 宽度 | 改版前 | 改版后 |
| --- | --- | --- |
| 390px | `home-before-390.webp`（顶栏高 318px） | `home-after-390.webp`（顶栏高 156px，五屏齐全） |
| 420px | `home-before-420.webp`（顶栏高 207px） | `home-after-420.webp`（顶栏高 156px） |
| 1280px | `home-before-1280.webp`（无对比屏、无跟练屏） | `home-after-1280.webp`（五屏齐全） |

复现：`python tools/verify_home_reading.py --shots DIR --chromium /usr/local/bin/chromium`。
