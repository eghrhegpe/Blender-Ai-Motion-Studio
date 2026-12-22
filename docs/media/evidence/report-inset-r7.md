# 第七轮 add_inset 单步生产预览证据（验证证据）

> 实验记录 · 当轮原始验收说明，不代表当前版本。

`docs/media/evidence/inset-prod-preview-goblet-step12-square.mp4` 与同名 `.json` 是 `python3 tools/inset_production_preview.py` 对 Goblet #12 生成的 opt-in 单步方形预览（1080×1080、30fps、84 帧、H.264/yuv420p + AAC）。报告记录编码前真实布局/操作卡预检、面板外 84/84 帧与生产 plain 方形帧逐字节一致、对第六轮 PIL 参考的像素差异、叠加/额外主帧解码耗时与整课边际成本投影（3.403%，<5% 实验目标但非硬门禁）。该视频仅作工程验证证据，不被站点引用；默认生产路径与触发集合未改。详见 [INSET-PROD-PREVIEW-R7.md](../../INSET-PROD-PREVIEW-R7.md)。
