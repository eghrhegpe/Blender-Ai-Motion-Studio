# 蝴蝶结宣传动图

`bow-preview.gif` 是真实课程的节选，不是 Blender 原生界面录屏。镜头取自第 1、6、8、9、11 步和片尾，跳过了其余建模操作。

按项目 README 装好 Blender、Python 渲染依赖、FFmpeg 与字体后，在项目根目录用一份临时课程副本生成：

```sh
mkdir -p build/bow-teaser
cp courses/bow/bow.json build/bow-teaser/bow.json
blender -b --factory-startup --python-exit-code 1 --python engine/export.py -- build/bow-teaser/bow.json
python docs/media/render_bow_preview.py build/bow-teaser/bow.json docs/media/bow-preview.gif
```

无窗口 Linux 使用主 README 中的 EGL 和字体配置。不同 Blender、字体和渲染环境不保证输出文件逐字节相同。

## 站点封面与跟练界面图

`docs/media/covers/*.webp` 与 `practice-view.webp` 都是真实渲染或真实界面截图的压缩副本（供 GitHub Pages 小体积加载，均在 ~6–40 KB），不是设计稿或占位插画。原图/初版来源如下，统一按 ≤920px 宽、WebP 有损压缩生成：

| 文件 | 来源 | 说明 |
| --- | --- | --- |
| `covers/goblet.webp` | 本机发布 `releases/goblet-V2/cover.jpg` | 高脚花器（薄壳版）成片封面，35 步 |
| `covers/lamp.webp` | 本机发布 `releases/lamp-V1/cover.jpg` | 蘑菇台灯成片封面，44 步 |
| `covers/cup.webp` | `build/cup/preview/frame-22.png`（本机 Blender 预览帧） | 陶瓷杯建模过程帧 |
| `covers/tshirt-d.webp` | `courses/tshirt-b2/evidence/hero.png` | **诚实说明**：取自同方向 T 恤 B2 基准渲染的主视觉，不是 D 版逐帧成品；等 D 版出正式封面后替换 |
| `covers/skirt.webp` | `workbench/skirt-spike/spike_out/spike.jpg` | JK 百褶裙试作渲染 |
| `covers/bow.webp` | `docs/media/bow-preview.gif` 最后一帧（蝴蝶结完成镜头） | 蝴蝶结最终成品封面；原先第 18 帧只是起形阶段的长方体，已替换 |
| `covers/skirt.webp` | `workbench/skirt-spike/spike_out/spike.jpg` 右下「阶段结果 · 16 褶 A 字裙」面板 | 百褶裙最终成品封面（裁切 16:9）；原先用整张六格拼接，已替换 |
| `showcase/bow-step08.webp` | `docs/media/bow-preview.gif` 第 21 帧（步骤 08 / 78） | 首页「教学差异」三帧对比：起形长方体 |
| `showcase/bow-step11.webp` | `docs/media/bow-preview.gif` 第 61 帧（步骤 11 / 78） | 首页「教学差异」三帧对比：收腰 + 二级细分 |
| `showcase/skirt-process.webp` | `workbench/skirt-spike/spike_out/spike.jpg` 整图缩放到 820px 宽 | 首页「教学差异」六阶段真实操作画面（间隔式弃选 → 16 点内收 → 向下挤出 → 放大下摆 → 正视图检查 → 16 褶 A 字裙） |
| `practice-view.webp` | `courses/tshirt-d/evidence/web_hud_d.png` | 跟练页实拍：左侧演示、右侧同步三维模型、下方时间线与步骤切换 |
| `presentation-settings.webp` | 本机 Chromium 对 `build/block --theme classroom` 跟练页的实拍截图 | Classroom 主题与右上角「播放设置」入口；裁掉底部留白后压缩至 920px 宽 |

前两张来自不入 Git 的本机发布目录，需要先在本机用 Blender 重新出片才能得到同源原图；其余源文件都在仓库内（`courses/tshirt-b2/evidence/hero.png`、`workbench/skirt-spike/spike_out/spike.jpg`、`docs/media/bow-preview.gif`、`courses/tshirt-d/evidence/web_hud_d.png`）。封面统一按课程 id 命名：`site_build.py` 按 `docs/media/covers/<课程id>.webp` 自动发现，缺封面时退回带分类与标题的 CSS 占位，不需要在 `site.json` 里逐门登记。

## 首页改版前后截图（验证证据）

`docs/media/evidence/home-{before,after}-{390,420,1280}.webp` 是首页视觉升级前后的整页截图（Playwright Chromium，已滚动加载懒加载图片），只作验收对照，不被站点页面引用：

| 宽度 | 改版前 | 改版后 |
| --- | --- | --- |
| 390px | `home-before-390.webp`（顶栏高 318px） | `home-after-390.webp`（顶栏高 156px，五屏齐全） |
| 420px | `home-before-420.webp`（顶栏高 207px） | `home-after-420.webp`（顶栏高 156px） |
| 1280px | `home-before-1280.webp`（无对比屏、无跟练屏） | `home-after-1280.webp`（五屏齐全） |

复现：`python tools/verify_home_reading.py --shots DIR --chromium /usr/local/bin/chromium`。

## RenderPlan 阶段 A 布局基线截图

`evidence/layout-goblet-{1440,900,500}.webp` 是真实线上高脚花器跟练页在 Chromium 1440/900/500px 视口下的整页截图（由 `python3 tools/layout_audit.py measure-web --url https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/practice/goblet/index.html --out /tmp/web-measure.json --shots /tmp/layout-web` 生成，再压缩到 ≤920px 宽），用于阶段 A 三端布局事实普查与响应式断点核对，不被站点页面引用。

## Goblet 在线跟练验收截图

`docs/media/evidence/goblet-online-{390,420,1280}.webp` 是线上 Pages 的 `practice/goblet/index.html` 在真实 Chromium 中完成交互验收后的整页截图（依次点过下一步/上一步、播放、±1 帧），只作验收证据，不被站点页面引用：

| 宽度 | 证据文件 | 实测读数 |
| --- | --- | --- |
| 390px | `goblet-online-390.webp` | 无横向溢出，canvas 365×205，视频 1440×810 / 103.2s |
| 420px | `goblet-online-420.webp` | 无横向溢出，canvas 393×221，视频 1440×810 / 103.2s |
| 1280px | `goblet-online-1280.webp` | 两栏跟练界面，canvas 592×333，视频 1440×810 / 103.2s |

复现：`python tools/verify_goblet_online.py --shots DIR --json-out report.json --chromium /usr/local/bin/chromium`。完整读数另存 `docs/media/evidence/goblet-online-report.json`。

## RenderPlan 阶段 D 证据

- `evidence/layout-square-goblet-step04.webp`、`evidence/layout-square-goblet-step33.webp`：真实 `goblet` 课程 `python3 studio.py build goblet --share square` 的方形短片抽帧（1080×1080，仅缩为 WebP 压缩副本），用于核对 1080×880 舞台 + 200px 文字带的标题、按键、提示与页脚间距；不被站点页面引用。
- `evidence/theme-preview-{studio,classroom,minimal}.webp`：`python3 tools/theme_preview.py <主题> --out /tmp/theme-preview-<主题>` 生成的 1640×760 合并对照图（紧凑 480×537、方形 1080×1080、竖屏 1080×1920 真实分享渲染帧，示意舞台），用于验证自定义主题只替换视觉 Token、不改变 RenderPlan 布局；不被站点页面引用。
