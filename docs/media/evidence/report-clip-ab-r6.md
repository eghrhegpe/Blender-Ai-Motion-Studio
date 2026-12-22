# 第六轮连续片段 A/B 教学验证（验证证据）

> 实验记录 · 当轮原始验收说明，不代表当前版本。

`docs/media/evidence/clip-ab-r6-{goblet-extrude,tshirt-collar,skirt-hem}-square-ab.mp4` 是 `python3 tools/semantic_inset_clip_ab.py` 从真实主视频帧只读生成的 3 段连续方形 A/B 对照（每段 4.3–4.4s；左 A / 右 B，2176×1136 30fps H.264 yuv420p + AAC，带常驻标题和操作前/中/后阶段标记），只用于人工评审，不被站点页面引用。`docs/media/evidence/clip-ab-r6.json` 记录逐帧等价、Goblet 动态操作环连续追踪（84/84 帧在固定裁剪窗内）、显示倍率 vs 主视频像素上采样、零额外 GPU 渲染的逐帧叠加成本与参考墙钟投影。离线对照中输入均为已渲染主视频帧（不含新 GPU 渲染）；脚本不修改生产渲染、分享编码或触发集合。详见 [CLIP-AB-R6.md](../../CLIP-AB-R6.md)。
