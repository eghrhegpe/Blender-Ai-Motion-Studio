# 播放器壳与课程数据拆分证据

> 实验记录 · 当轮原始验收说明，不代表当前版本。

`docs/media/evidence/viewer-split-site-{1070-step10,390-moves,skirt-1070,learn-390}.webp` 与 `viewer-split-bad-pool.webp` 是 split 播放器接入 `site_build.py` 后的真实 Chromium 截图（本地 HTTP + Range：Goblet V3 390/1070px 出招表与暂停跳步、Skirt V1 packed geometry 三维渲染、390px `learn` iframe 壳、越界池引用错误页），仅作验收对照，不被站点页面引用。读数与产物记录在 `docs/media/evidence/viewer-split-site-build.json`、`docs/media/evidence/viewer-split-site-report.json` 与 `docs/media/evidence/viewer-split-manifest.json`；上一轮缓存实验（`viewer-split-cache.json`、`viewer-split-{390,1070}-{page,moves}.webp`、`viewer-split-incompatible.webp`、`viewer-offline-v3-release-390.webp`）保留作原理对照。复现命令与指标口径见 [VIEWER-SPLIT.md](../../VIEWER-SPLIT.md)。
