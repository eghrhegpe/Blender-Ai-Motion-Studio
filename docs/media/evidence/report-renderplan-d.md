# RenderPlan 阶段 D 证据

> 实验记录 · 当轮原始验收说明，不代表当前版本。

- `docs/media/evidence/layout-square-goblet-step04.webp`、`docs/media/evidence/layout-square-goblet-step33.webp`：真实 `goblet` 课程 `python3 studio.py build goblet --share square` 的方形短片抽帧（1080×1080，仅缩为 WebP 压缩副本），用于核对 1080×880 舞台 + 200px 文字带的标题、按键、提示与页脚间距；不被站点页面引用。
- `docs/media/evidence/theme-preview-{studio,classroom,minimal}.webp`：`python3 tools/theme_preview.py <主题> --out /tmp/theme-preview-<主题>` 生成的 1640×760 合并对照图（紧凑 480×537、方形 1080×1080、竖屏 1080×1920 真实分享渲染帧，示意舞台），用于验证自定义主题只替换视觉 Token、不改变 RenderPlan 布局；不被站点页面引用。
