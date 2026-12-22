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

前两张来自不入 Git 的本机发布目录，需要先在本机用 Blender 重新出片才能得到同源原图；其余源文件都在仓库内（`courses/tshirt-b2/evidence/hero.png`、`workbench/skirt-spike/spike_out/spike.jpg`、`docs/media/bow-preview.gif`、`courses/tshirt-d/evidence/web_hud_d.png`）。封面优先级：`site_build.py` 先找 `docs/media/covers/<课程id>.*` 仓库小图；没有时若该课程镜像为 `ready`，直接复用构建时已从 Release 下载并校验的 `cover.jpg`（输出到 `practice/<id>/cover.jpg`）；两者都没有才退回带网格纹、分类与标题的 CSS 课程占位（手机端高 6.2rem）。因此新课程发版后不需要再往仓库补封面图，也不需要在 `site.json` 里逐门登记。

## 验收证据

每次独立的界面或渲染实验只在 [证据目录](evidence/) 新增自己的 `report-<主题>.md`，包含标题、`> 实验记录` 状态和复现实验命令。图像、JSON 与视频的原路径不变；裸文件名指本证据目录。旧的 14 段说明已完整迁入各自报告。

在仓库根目录运行 `python scripts/course_docs.py --media` 即时列出所有证据报告，无需在本页登记。报告只用于工程复核，不因被发现而自动发布到站点；正式公开入口仍由 site.json 决定。封面来源及宣传素材说明仍归本页管理。

## 旧版章节链接（固定兼容入口）

仅保留迁移时的旧标题锚点；新报告直接放 evidence 目录，不更新这一节。

### 首页改版前后截图（验证证据）

[查看迁移后的原始记录](evidence/report-home-reading.md)

### 开发者 / 参考文档与课程库窄屏改版截图（验证证据）

[查看迁移后的原始记录](evidence/report-narrow-pages.md)

### RenderPlan 阶段 A 布局基线截图

[查看迁移后的原始记录](evidence/report-renderplan-a.md)

### Goblet 在线跟练验收截图

[查看迁移后的原始记录](evidence/report-goblet-online.md)

### RenderPlan 阶段 D 证据

[查看迁移后的原始记录](evidence/report-renderplan-d.md)

### 页面去重基线与第一轮结果（验证证据）

[查看迁移后的原始记录](evidence/report-page-dedup.md)

### 课程学习内容优先与跟练中心收纳对照（真实浏览器）

[查看迁移后的原始记录](evidence/report-learning-layout.md)

### 学习者端信息架构收敛（首页 / 课程库 / 跟练中心 / 播放器壳）

[查看迁移后的原始记录](evidence/report-information-architecture.md)

### 第六轮连续片段 A/B 教学验证（验证证据）

[查看迁移后的原始记录](evidence/report-clip-ab-r6.md)

### 跟练页精简工具栏证据

[查看迁移后的原始记录](evidence/report-viewer-toolbar.md)

### 播放器壳与课程数据拆分证据

[查看迁移后的原始记录](evidence/report-viewer-split.md)

### 第七轮 add_inset 单步生产预览证据（验证证据）

[查看迁移后的原始记录](evidence/report-inset-r7.md)

### 第八轮 Goblet 全课程 opt-in add_inset 预览证据（验证证据）

[查看迁移后的原始记录](evidence/report-inset-r8.md)

### 第九轮 opt-in add_inset 可播放预览包证据（验证证据）

[查看迁移后的原始记录](evidence/report-inset-r9.md)

## 知识中心基础按键练习台

`basic-ops/lab.html` 是知识中心「常用建模术语」里五个基础按键的交互练习台：挤出 E、环切 Ctrl+R、内插 I、倒角 Ctrl+B、比例编辑 O。它不再使用多帧动画：每个按键只保留「操作前 / 操作后」两张单帧 WebP，由 `render_basic_ops.py` 调用真实 Blender 执行微型课程后从课程渲染器的 3D 视口截取；浏览器端由 `lab.js` 识别键盘按键、提示缺了哪个修饰键，鼠标步骤（左键 / 右键 / 滚轮）点击提示按钮或滚动完成。页面同源加载本地 `lab.css` / `lab.js` / `lab-data.js`，可离线使用。

生成脚本：

```sh
xvfb-run -a python3 docs/media/render_basic_ops.py --blender /path/to/blender --out docs/media/basic-ops
```

可用 `--only extrude` 等参数只重渲染单个演示；脚本内 `DEMOS` 同时是微型课程步骤、按键提示和 `lab-data.js` 的单一来源。
