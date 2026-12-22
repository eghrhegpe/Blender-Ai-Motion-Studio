# RenderPlan 阶段 A 布局基线截图

> 实验记录 · 当轮原始验收说明，不代表当前版本。

`docs/media/evidence/layout-goblet-{1440,900,500}.webp` 是真实线上高脚花器跟练页在 Chromium 1440/900/500px 视口下的整页截图（由 `python3 tools/layout_audit.py measure-web --url https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/practice/goblet/index.html --out /tmp/web-measure.json --shots /tmp/layout-web` 生成，再压缩到 ≤920px 宽），用于阶段 A 三端布局事实普查与响应式断点核对，不被站点页面引用。
