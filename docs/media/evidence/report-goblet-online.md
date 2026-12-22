# Goblet 在线跟练验收截图

> 实验记录 · 当轮原始验收说明，不代表当前版本。

`docs/media/evidence/goblet-online-{390,420,1280}.webp` 是线上 Pages 的 `practice/goblet/index.html` 在真实 Chromium 中完成交互验收后的整页截图（依次点过下一步/上一步、播放、±1 帧），只作验收证据，不被站点页面引用：

| 宽度 | 证据文件 | 实测读数 |
| --- | --- | --- |
| 390px | `goblet-online-390.webp` | 无横向溢出，canvas 365×205，视频 1440×810 / 103.2s |
| 420px | `goblet-online-420.webp` | 无横向溢出，canvas 393×221，视频 1440×810 / 103.2s |
| 1280px | `goblet-online-1280.webp` | 两栏跟练界面，canvas 592×333，视频 1440×810 / 103.2s |

复现：`python tools/verify_goblet_online.py --shots DIR --json-out report.json --chromium /usr/local/bin/chromium`。完整读数另存 `docs/media/evidence/goblet-online-report.json`。
