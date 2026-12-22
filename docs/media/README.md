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
| `covers/bow.webp` | `docs/media/bow-preview.gif` 第 18 帧 | 蝴蝶结真实课程节选画面 |
| `practice-view.webp` | `courses/tshirt-d/evidence/web_hud_d.png` | 跟练页实拍：左侧演示、右侧同步三维模型、下方时间线与步骤切换 |
| `presentation-settings.webp` | 本机 Chromium 对 `build/block --theme classroom` 跟练页的实拍截图 | Classroom 主题与右上角「播放设置」入口；裁掉底部留白后压缩至 920px 宽 |

前两张来自不入 Git 的本机发布目录，需要先在本机用 Blender 重新出片才能得到同源原图；其余源文件都在仓库内（`courses/tshirt-b2/evidence/hero.png`、`workbench/skirt-spike/spike_out/spike.jpg`、`docs/media/bow-preview.gif`、`courses/tshirt-d/evidence/web_hud_d.png`）。封面统一按课程 id 命名：`site_build.py` 按 `docs/media/covers/<课程id>.webp` 自动发现，缺封面时退回带分类与标题的 CSS 占位，不需要在 `site.json` 里逐门登记。
