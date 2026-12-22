# RenderPlan：统一内容呈现架构

[项目首页](../README.md) · [文档索引](INDEX.md) · [架构边界](ARCHITECTURE.md) · [Presentation 注册表](../engine/presentation.py) · [阶段 A 基线](../tests/render_plan_phase_a_baseline.json)

状态：当前手册（2026-12-22 阶段 D 完成）。本页记录 RenderPlan 的分层契约、三端布局事实、黄金基线，以及主视频 / 分享 / 网页适配器消费 `ResolvedPlan` 的实现与等价证据。**阶段 A/B/C 保持主视频、分享与网页跟练页的现有画面/布局不变；阶段 D 新增独立的 1:1 方形分享构图与离线自定义主题预览，不改变既有 16:9 主视频、9:16 竖屏和 480×537 紧凑卡的输出。**

## 1. 阶段 A 结论

| 端 | 现有实现 | 是否可共享布局语义 | 必须保留独立的部分 |
| --- | --- | --- | --- |
| 主视频 `engine/cut.py` + `engine/op_hud.py` | 1440×810，左 960×810 模型视口 + 右 480×810 面板；操作卡覆盖在视口内 | 可以：区域角色、优先级、最小尺寸、文本溢出策略 | Pillow/GPU 逐帧绘制、转场、操作弹窗、指针动画 |
| 分享卡/竖屏 `engine/share.py` | 480×537 紧凑卡与 1080×1920 竖屏；舞台裁切复用主视频 960×810 视口 | 可以：同一套步骤标题/按键/提示/进度语义与优先级 | FFmpeg 裁剪/缩放、GIF 调色板、WebP 压缩、视频编码、竖屏换行规则 |
| 跟练页 `engine/page.py` + `engine/viewer.css` | CSS Grid/Flex + 950/550px 媒体查询，三档实测宽度 | 可以：信息层级、区域命名、主题 token、字号/高对比偏好 | DOM/CSS/JS 交互、Three.js 视口、时间轴与练习状态机 |

**判断：** 三端共享的是「同一份教学内容如何分优先级、占哪些语义区域、最小可读尺寸与溢出策略」，不是固定像素坐标。阶段 B 应由 `LayoutSpec -> ResolvedPlan` 统一计算布局约束，各 Adapter 继续用自己的绘制/编码/交互实现。

## 2. 契约分层

```
Content IR (lesson.ir.json / lesson.meta.json，保持现有格式)
        ↓
LayoutSpec (engine/render_plan.py，纯标准库，未解析约束)
        ↓ validate_spec() / resolve()
ResolvedPlan (不可变坐标 + 优先级 + 最小尺寸 + 溢出策略)
        ↓
Render Adapters: cut.py (Pillow/GPU) | share.py (Pillow/FFmpeg) | page.py (HTML/CSS/JS)
```

`engine/render_plan.py` 现阶段提供：

- `validate_spec(spec)`：校验 schema、画布、安全区、区域范围、未知字段、字体/最小尺寸与溢出策略。
- `resolve(spec)`：按 `P0→P3` 稳定排序并冻结为 `ResolvedPlan`；无 Pillow/Blender/浏览器依赖。
- 优先级：`P0` 当前操作/模型主体，`P1` 步骤标题/按键/操作提示，`P2` 章节/进度/目录，`P3` 装饰/页脚。
- **P0 红线**：P0 区域必须声明 `min_size`；放不下直接抛 `LayoutError`，不允许静默缩小到不可读。

## 2.1 阶段 B：渲染器消费 ResolvedPlan

阶段 B 在 `engine/render_plan.py` 追加纯标准库的布局构建函数（字体度量由渲染器以 `measure` / `pixel_size` 回调注入，模块仍不依赖 Pillow/Blender/浏览器）：

| 函数 | 消费端 | 产物 |
| --- | --- | --- |
| `master_shell_plan()` | `cut.py`、`op_hud.py` | 主视频 1440×810 固定外壳 `ResolvedPlan` |
| `hero_layout(...)` | `cut.py` 片头/片尾 | 装饰线、眉题、主标题、副标题、引导、页脚槽位，模型贴图原点与渐变压暗矩形 |
| `lesson_panel_layout(...)` | `cut.py` 右侧面板 | 面板/头部/进度/步骤标题/按键行（键帽、键字号、标签字号、下划线、完成勾线） |
| `op_hud_layout(...)` | `op_hud.py` 操作卡 | 操作卡矩形、键帽矩形、键标签与三组缩字结果；不适用时返回 `None` |
| `compact_layout(...)` | `share.py` 紧凑卡 | 480×537 卡片的舞台/分隔线/标题/按键胶囊/提示槽位与动态区域计划 |
| `vertical_layout(...)` | `share.py` 竖屏 | 1080×1920 竖屏的头部/进度/步骤标题/换行按键/提示/页脚槽位与动态区域计划 |

同时收敛了共享内容派生：`label_of()`、`display_keys()`（含 `Enter→回车`、单击边/面→左键、BEVEL 段数文案）、`key_states()`（活跃/已完成/下一步与目标值替换）与 `compact_geometry()` 只保留一份实现；`share.py` 的原函数改为薄包装。

**契约测试**（`tests/test_render_plan.py`）：

- `master_shell_plan()` 指纹必须等于基线 `resolved_fingerprints.master_video`；主视频源码不得再保留硬编码面板/步骤标题/按键行坐标，操作 HUD 不得保留硬编码矩形或私有 `_fit`。
- `share.py` 必须调用 `render_plan.compact_layout` / `vertical_layout`，不得保留旧 `stage_top=236` / `left,right=64,150` / 脚页硬编码坐标；紧凑卡与竖屏运行时计划的画布与基线区域矩形必须一致。
- `cut.py` 的 `hero_layout` / `lesson_panel_layout` / `op_hud_layout` 槽位由单元测试覆盖：标题缩字、显式空字符串、BEVEL 键位、Enter 目标值替换与下划线、操作 HUD 确认态与缩字下限。

## 2.2 阶段 C：WebAdapter 消费布局契约

阶段 C 不重写 Three.js、播放器状态机或交互 JS，只把网页布局单源化：

- `render_plan.web_layout_facts()` / `web_layout_spec()` / `web_layout_plan()`：定义 1440 参考宽度、950/550 断点、页面/页头/双栏/条带/控件/目录等布局令牌，以及 9 个网页区域的静态 fallback 几何；纯标准库。
- `render_plan.web_layout_css()`：由布局令牌生成 `:root{--layout-*}` 与两个断点的覆盖值。
- `engine/page.py`：在主题 CSS 与 `viewer.css` 之间注入 `<style id="layout-plan">`，并在 `<html>` 标记 `data-layout-plan` 与布局指纹。
- `engine/viewer.css`：所有共享尺寸改为 `var(--layout-*, fallback)`；仅保留结构性的 `@media(max-width:950px)` / `@media(max-width:550px)` 规则（单列堆叠、隐藏英文眉题等）。
- `tools/layout_audit.py`：`web_player_spec()` 复用 `render_plan.web_player_fallback_regions()`，实测盒只做覆盖；新增 `compare-web` 比较两份 `measure-web` 输出。

**阶段 C 网页布局等价证据**：同一 `goblet` draft 快照分别用旧引擎与当前引擎生成本地真实跟练页，用 Chromium 在 1440/900/500 三档视口实测 20 个选择器的盒模型、计算样式与 scroll 尺寸，`compare-web` 报告 **0 处差异**（最大盒偏差 0px）。证据见 [`tests/render_plan_phase_c_web_parity.json`](../tests/render_plan_phase_c_web_parity.json)，并由 `tests/test_render_plan.py` 校验主要几何。

## 2.3 阶段 D：1:1 独立构图与自定义主题预览

阶段 D 不把 16:9 主视频或 9:16 竖屏机械缩放成方形，而是在 `render_plan.py` 新增独立的 `square_layout()`：

- **画布** 1080×1080，安全边距左右 48（usable=984）。
- **舞台** 1080×880：对主视频 960×810 视口做中心裁切 `SHARE_SQUARE_CROP = (0, 14, 960, 782)` 后等比放大；`share._stage_frames(..., crop=...)` 负责裁切，`square_frame()` 只负责文字带。
- **底部 200px 文字带**：进度条（48,886,984,4）、课程标题/章节 + `NN / 总数`、38px 步骤标题（缩到 24）、单行按键胶囊（32px 缩到 18，宽 `max(53.2, 文本宽+28)`，间距 16）、加粗活跃提示（26px 缩到 16）、固定页脚。按键在最小字号仍放不下时直接抛 `LayoutError("P1 region 'key_row' does not fit at minimum key size...")`，不静默缩到不可读。
- **独立于既有版式**：不复用紧凑卡或竖屏坐标，只复用 `key_states / display_keys / TextSlot / KeyCapsule / _fit_actual_font` 语义。
- **分享管线**：`share.py` 新增 `SQUARE_W/H = 1080`、`SQUARE_STAGE_H = 880`、`square_frame`、`encode_square`；`--share square` 生成每步 `square/step-NN.mp4` 与合并版 `square/full.mp4`（30fps、H.264 yuv420p + AAC 48kHz、faststart），manifest 记录 `square/square_bytes/square_frames`，顶层 `report["square"]` 记录画布。`--share all` 现在同时包含 gif/webp、vertical、square；`--only` 三选一互不覆盖旧产物。
- **主题边界**：阶段 D 不扩展主题到布局结构；主题仍只控制 `colors / fonts / typography / shape`。新增 `tools/theme_preview.py`：`python3 tools/theme_preview.py <预设名或主题 JSON>` 用真实分享渲染器在统一示意舞台上生成 `compact.png`、`vertical.png`、`square.png`、`contact-sheet.png`、规范化 `theme.json` 和无脚本 `preview.html`，让自定义主题在完整课程构建前就能预览三端 Token 效果。自定义主题可只写 `base` + 覆盖字段，验证与合并规则复用 `engine/theme.py`。

## 3. 三端布局事实

完整坐标、内容说明与源码行号见 [`tests/render_plan_phase_a_baseline.json`](../tests/render_plan_phase_a_baseline.json)。

### 3.1 主视频 1440×810

| 区域 | 框 `[x,y,w,h]` | 优先级 | 字号/规则 | 事实来源 |
| --- | --- | --- | --- | --- |
| `model_viewport` | `[0,0,960,810]` | P0 | 固定舞台 | `cut.py:50,61` |
| `lesson_panel` | `[960,0,480,810]` | P0 | 固定右侧面板 | `cut.py:66` |
| `op_hud` | `[22,64,268,88]`（视口内） | P1 | 按键最大 30，自动缩到 11px | `op_hud.py:35-59` |
| `step_title` | `[1000,170,400,62]` | P1 | 39px 固定，无缩放/换行；溢出策略 `clip`；锚点左中 y=201 | `cut.py:72` |
| `key_rows` | `[1001,287,371,400]` | P1 | 行距 108；按键块 151×76；键 ≤34px；标签 ≤23px | `cut.py:74-89` |
| `panel_header` | `[1002,67,394,36]` | P2 | 19px；进度右对齐 x=1396 | `cut.py:68-69` |
| `progress_rule` | `[1002,119,394,3]` | P3 | 底轨 394×3，填充按步骤进度 | `cut.py:70-71,111,118` |
| `hero_title` | `[76,254,540,120]` | P1 | `min(115,540//len(title))`；中心线 y=314 | `cut.py:55` |
| `hero_subtitle` | `[82,411,600,48]` | P2 | 38px，y=435+y | `cut.py:56` |
| `hero_meta` | `[82,156,560,34]` | P3 | 22px | `cut.py:54` |
| `hero_hint` / `hero_footer` | `[84,502,600,34]` / `[84,677,600,34]` | P3 | 22px / 19px | `cut.py:57-58` |
| `operator_overlay` | 动态，5 个分支 | P1 | 添加/应用/圆环/搜索 Checker 各自硬编码 | `cut.py:119-161` |

### 3.2 分享卡 480×537

| 区域 | 框 `[x,y,w,h]` | 优先级 | 字号/规则 |
| --- | --- | --- | --- |
| `stage` | `[0,0,480,405]` | P0 | 主视频 `crop=960:810:0:0` 裁切缩放 |
| `title_row` | `[12,417,456,34]` | P1 | 标题 22px 缩到 8px；计数 16px 固定右对齐 |
| `key_row` | `[12,459,456,42]` | P1 | 键字号 18px 缩到 11px；总宽 ≤456；圆角 `KEY_RADIUS×2/3` |
| `hint_row` | `[12,507,456,22]` | P2 | 活跃提示 16px 缩到 10px；缺失时留白 |

### 3.3 竖屏 1080×1920

| 区域 | 框 `[x,y,w,h]` | 优先级 | 字号/规则 |
| --- | --- | --- | --- |
| `stage` | `[0,236,1080,911]` | P0 | 主视频舞台裁切缩放 |
| `header_title` | `[64,139,866,52]` | P2 | 标题 32px、计数 30px，无溢出缩放 |
| `progress_bar` | `[64,200,866,6]` | P3 | 全片进度条 |
| `step_title` | `[64,1175,866,68]` | P1 | 68px 缩到 40px，单行；锚点左中 y=1209 |
| `key_grid` | `[64,1275,866,96]`（单行参考） | P1 | 44px；按键宽 `max(100.8, 文本宽+40)`；行高 96，行距 18，可换行；多行时高度动态增长 |
| `active_hint` | `[64,1390,866,46]`（单行参考） | P2 | 46px 缩到 28px；y=按键结束+42；多按键行时随之下移 |
| `footer` | `[64,1596,866,28]` | P3 | 28px，固定 y=1610 |

### 3.4 网页跟练页（真实线上高脚花器页实测）

| 视口 | 页头高 | `.pair` 布局 | 演示视频/模型视口 | 控制区高 | 横向溢出 |
| --- | --- | --- | --- | --- | --- |
| 1440px | 82px | 双列，间距 16px | 666.8×375.1 并排 | 42px | 无（scrollWidth=1440） |
| 900px | 60px | 单列堆叠 | 844×474.8 上下 | 36px | 无（scrollWidth=900） |
| 500px | 60px | 单列堆叠 | 468×263.2 上下 | 75px（换行） | 无（scrollWidth=500） |

CSS 布局变量由 `render_plan.web_layout_css()` 生成，页面注入后实测盒模型与阶段 A 一致（见阶段 C 等价证据 JSON）。证据截图（Playwright Chromium，真实 line 页面）：

- [1440px](media/evidence/layout-goblet-1440.webp)
- [900px](media/evidence/layout-goblet-900.webp)
- [500px](media/evidence/layout-goblet-500.webp)

### 3.5 方形分享 1080×1080（阶段 D 新增，独立构图）

| 区域 | rect `[x,y,w,h]` | 优先级 | 约束与说明 |
| --- | --- | --- | --- |
| `stage` | `[0,0,1080,880]` | P0 | 主视频 960×782 中心裁切缩放到 1080×880；`min_size [540,440]` |
| `stage_rule` | `[0,880,1080,2]` | P3 | 舞台与文字带分隔线 |
| `progress_bar` | `[48,886,984,4]` | P3 | 全片进度条，宽 `max(6, round(984*(index+(local+1)/length)/total))` |
| `header_row` | `[48,896,984,28]` | P2 | 左：`课程 / 章节` 22px 粗体；右：`NN / 总数` 20px 非粗体 |
| `title_row` | `[48,928,984,40]` | P1 | 38px 缩到 24px，单行，按可用宽度（扣除计数与 18px 间距）缩字 |
| `key_row` | `[48,972,984,56]` | P1 | 单行胶囊：32px 缩到 18px；宽 `max(53.2, 文本宽+28)`；间距 16；最小字号仍放不下报 `LayoutError` |
| `hint_row` | `[48,1028,984,28]` | P2 | 活跃按键提示：26px 缩到 16px，加粗，center y=1042 |
| `footer` | `[48,1058,984,22]` | P3 | `材质为效果预览 · 工程保留白模`，18px，center y=1068 |

阶段 D 基线指纹：`share_square = a156da28692fb021…`（完整值见基线 JSON）。真实 `goblet` 课程构建产出 35 条单步方形短片 + 1 条合并版（2931 帧、6.6 MB），由 `tests/test_share.py` 校验 H.264/AAC、1080×1080、帧数与 `--only` 隔离。真实抽帧：

- [步骤 04 方形构图](media/evidence/layout-square-goblet-step04.webp)
- [步骤 33 方形构图（模型主体 + 长按键）](media/evidence/layout-square-goblet-step33.webp)

## 4. 普查发现（阶段 B 的输入）

1. **语义可统一，坐标不能硬共享。** 三端都有「舞台/步骤标题/按键/提示/进度/页脚」角色，但主视频是左右分栏，紧凑卡是上下条带，竖屏是 9:16 单列，网页是 CSS Grid 响应式。
2. **固定坐标与动态内容之间缺少守卫。** `cut.py` 按键行 `y=322+j*108` 未限制最大行数；`share.py` 竖屏按键可换行但未限制行数，3 行以上时 `active_hint` 会压到固定页脚 `y=1610`；主视频片头标题字号直接由标题长度整除，极端长度可能低于可读阈值。
3. **重复解释仍在三处发生。** 按键显示文本（`Enter→回车`、单击边/面→左键、BEVEL 段数文案）在 `cut.py` 与 `share.py` 各有一份；提示/阶段状态也各自计算。**阶段 B 已收敛到 `render_plan.display_keys/key_states/label_of`，`share.py` 与 `cut.py` 复用同一派生。**
4. **操作弹窗未进入任何布局表。** `cut.py:119-161` 的添加菜单/应用/圆环参数/搜索 Checker 仍是分支内硬编码矩形，后续 9:16 / 1:1 需要把它们纳入区域分配或明确只服务 16:9。
5. **网页的「固定坐标」只存在桌面基准。** 实际布局由 CSS Grid + 950/550px 媒体查询产生；`ResolvedPlan` 对 Web 的适配必须输出响应式约束或断点变体，不能把 1440 实测盒当作唯一坐标。

## 5. 黄金帧基线

### 5.1 主视频（真实 Blender 抽帧，环境快照）

固定环境：Blender 5.2.5 LTS、`llvmpipe (LLVM 15.0.7, 256 bits)`、30fps、1440×810。每门课程记录 4 类帧：片头、首步中段、最长标题步骤中段、末步中段；完整 RGB SHA-256 与步骤名见基线 JSON。

| 课程 | 步数 | 时长 | 最长标题步骤 | 抽帧 |
| --- | --- | --- | --- | --- |
| `goblet` 高脚花器 | 35 | 103.2s | 33 `实体化 0.02 m 生成内壁` | 0 / 84 / 2820 / 2934 |
| `tshirt-d` T 恤 D | 49 | 145.43s | 10 `简易变形：绕 Z 轴弯 180°` | 0 / 84 / 1019 / 4171 |
| `skirt` 百褶裙 | 76 | 190.57s | 37 `选中裙身 Skirt_Main` | 0 / 84 / 2808 / 5610 |

> 风险说明：主视频 RGB SHA 依赖 GPU/llvmpipe 渲染器与本地 draft 缓存状态，只适合作为固定环境快照，不在 `--fast` 门禁里做逐字节断言；阶段 B/C 的黄金验证应增加区域级与语义布局差异（标题/按键/提示/模型区分别比较）。

**阶段 B 像素等价证据（同一 draft 快照只替换 `cut.py` / `op_hud.py` / `render_plan.py`）**：在 `goblet`（0/84/2820/2934）、`tshirt-d`（0/84/1019/2000/3500/4171）、`skirt`（0/84/1500/2808/4500/5610）共 16 帧上，改造前后 RGB SHA-256 **全部逐字节一致**。复现方法：复制对应 `build/<course>/draft-cache/<hash>/engine` 到临时目录，覆写当前 `engine/{cut,op_hud,render_plan}.py`，以 `MOTION_STUDIO_RUN_TRACK=read python3 <tmp>/engine/cut.py <course>.json --movie-frames <out> <frames...>` 运行，与缓存内旧引擎同帧输出比较 `frames.json` 的 `rgb_sha256`。

### 5.2 分享帧（固定字体 + Pillow，快速门禁可复现）

固定 `NotoSansCJK-{Regular,Bold}.ttc` 与 `studio` 主题：

- 既有合成夹具：compact 960×537 SHA `62e4c626…884c`，vertical 1080×1920 SHA `d64dda51…1dbc`（与 `tests/test_theme.py` 一致）；阶段 D 新增 square 1080×1080 合成夹具 SHA `24f31273…1e06`，三主题（studio/classroom/minimal）均验证方形帧消费主题颜色 Token 且字节哈希不同。
- 真实课程最长标题夹具（production 尺寸）：compact 480×537、vertical 1080×1920 与 square 1080×1080 各有 SHA，覆盖 `goblet` / `tshirt-d` / `skirt`，存入基线 JSON 并由 `tests/test_render_plan.py` 校验。
- 阶段 D 主题预览证据（`tools/theme_preview.py` 用真实分享渲染器 + 示意舞台生成，1640×760 对照图）：[Studio](media/evidence/theme-preview-studio.webp)、[Classroom](media/evidence/theme-preview-classroom.webp)、[Minimal](media/evidence/theme-preview-minimal.webp)。

### 5.3 网页（真实线上页面）

- 目标：`https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/practice/goblet/index.html`
- 记录：1440/900/500 三档视口下 header、demo、stage、scrub、controls、aside、footer 等盒模型与关键 computed style；三张 WebP 截图见上。

## 6. 复现与检查

```sh
# 快速门禁：契约 + 基线指纹 + 分享黄金哈希 + 源码事实守卫 + 网页等价证据
python3 -m unittest tests.test_render_plan -v
python3 -m unittest tests.test_theme tests.test_theme_preview -v
python3 tools/layout_audit.py check

# 离线预览内置或自定义主题（生成三端真实分享帧 + HTML + 对照图）
python3 tools/theme_preview.py studio
python3 tools/theme_preview.py path/to/my-theme.json --out build/theme-preview/my-theme

# 渲染前布局预检（无需 Blender；发现越界/状态碰撞直接非零退出）
python3 engine/layout_preflight.py courses/skirt/skirt.json --only square
python3 engine/layout_preflight.py courses/goblet/goblet.json --only all
python3 tools/layout_survey.py --json docs/media/evidence/layout-survey-14-courses.json
python3 -m unittest tests.test_layout_preflight -v

# 分享编码成本分解（真实 goblet 一步 + 2 步旧/新批处理对照，约 20s）
python3 tools/share_profile.py --course-dir build/goblet/output/goblet --json /tmp/share-profile.json
python3 -m unittest tests.test_share_batch -v        # 合成视频批处理等价性，约 5s

# 教学语义构图影子实验（只读，不写生产目录）
python3 tools/composition_shadow.py --course-dir build/goblet/output/goblet --json /tmp/shadow-goblet.json
python3 -m unittest tests.test_composition_shadow -v

# Semantic Detail Inset 离线影子（只读，真实帧对照；不改生产渲染/分享）
python3 tools/semantic_inset_shadow.py --course-dir build/goblet/output/goblet \
  --json /tmp/inset-goblet.json --images-dir /tmp/inset-preview --preview-all
python3 -m unittest tests.test_semantic_inset_shadow -v

# 方形分享端到端（三步合成课 + pack，约 3 分钟）
python3 tests/test_share.py
python3 studio.py build goblet --share square

# 对比两份网页实测（例如阶段 C 改造前后本地真实页面）
python3 tools/layout_audit.py compare-web --old /tmp/web-old.json --new /tmp/web-new.json

# 重新测量真实线上播放器（可选：保存 PNG 截图）
python3 tools/layout_audit.py measure-web \
  --url https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/practice/goblet/index.html \
  --out /tmp/web-measure.json --shots /tmp/layout-web

# 重新采集三门真实课程主视频黄金帧（Blender 与 draft 缓存环境；约 1 分钟）
python3 tools/layout_audit.py master-manifest --out /tmp/master-manifest.json

# 合并重建基线（传入真实抽帧清单与网页实测）
python3 tools/layout_audit.py collect \
  --master-manifest /tmp/master-manifest.json \
  --web-measure /tmp/web-measure.json \
  --out tests/render_plan_phase_a_baseline.json
```


## 7. 阶段状态与下一阶段边界

- **阶段 A（已完成）**：三端布局事实普查、纯标准库 `LayoutSpec -> ResolvedPlan` 契约、黄金帧基线。
- **阶段 B（已完成）**：`master_shell_plan` / `hero_layout` / `lesson_panel_layout` / `op_hud_layout` / `compact_layout` / `vertical_layout` 接入 `cut.py`、`op_hud.py`、`share.py`；共享按键内容派生；分享三主题 12 张夹具与主视频三门课程 16 帧像素逐字节一致。
- **阶段 C（已完成）**：`render_plan.web_layout_*` 提供响应式网页布局令牌与 CSS 变量；`page.py` 注入 `<style id="layout-plan">` 与布局指纹；`viewer.css` 消费 `--layout-*`；播放器 JS / Three.js 交互未改；三档视口盒模型与改造前 0 差异。
- **阶段 D（已完成）**：新增独立 1:1 方形分享构图（`share_square`，1080×1080 / 舞台 1080×880 / 200px 文字带）、`square_frame` / `encode_square` / `--share square` 管线和 `layout_audit.share_square_spec` 基线；真实 goblet 35 步方形构建、`test_share` 编解码与 `--only` 隔离通过；新增 `tools/theme_preview.py` 离线预览自定义主题（三端真实分享帧 + 对照图 + 无脚本 HTML）。
- **阶段 D 之后（生产质量补齐，已完成）**：布局失败前置检测与竖屏碰撞硬校验（8.1）、分享编码单次解码双路输出与等价性证据（8.2）、真实课程方形全量验证（8.3）、构图影子实验（8.4）、Semantic Detail Inset 离线影子实验（8.5）、第五轮细节表达反事实教学对照（8.6）；不开启阶段 E 架构扩张。
- **仍未统一（阶段 D 遗留风险，按「架构收口」处理）**：Web 的真实响应式仍由浏览器 CSS 媒体查询执行，`ResolvedPlan` 对网页是「令牌 + 断点 + 静态 fallback 区域」契约而非运行时布局引擎；`cut.py` 的 5 个操作弹窗仍是分支内硬编码矩形（仅在真实造成不一致时再迁移）；方形按键行在最小字号仍放不下时直接报 `LayoutError` 而非自动换行/隐藏低优先级内容。阶段 D 指出的「缩字无硬下限 / 竖屏挤压页脚无检测」已由 8.1 的布局预检与硬失败校验关闭；分享双路重复解码由 8.2 关闭。主视频区域级/语义布局差异的自动黄金检查尚未接入 CI；`share.py`（含方形）仍有意裁剪主视频舞台而非独立三维渲染；`theme_preview.py` 使用示意舞台与分享渲染器，不验证完整课程构建后的 Three.js 网页播放器或 16:9 主视频，需用 `studio.py preview/build --theme <JSON>` 做最终验收。

## 8. 阶段 D 之后：生产质量补齐（不开启阶段 E 架构扩张）

### 8.1 布局失败前置检测与竖屏碰撞硬校验（P0）

- **`engine/layout_preflight.py`**（纯标准库 + `render_plan`）：`compile_meta()` 把课程 JSON 复制到临时目录后以子进程导入 `scene` / `timeline`，编译出与 `page.py` 相同的标题、章节、步骤、按键、提示、帧数与 cue 帧号，不启动 Blender、不写课程输出目录；`preflight()` 对每步在 `{0, length-1, 每个 cue frame}` 采样，按 `--only` 映射检查 compact（GIF）/ vertical / square 布局。任何硬越界、竖屏页脚碰撞都会以 `LayoutError` 抛出首个失败步骤的 index、标题、local 帧和成片帧号。CLI：`python engine/layout_preflight.py courses/<id>/<id>.json --only all`（也支持 `--theme` / `MOTION_STUDIO_THEME`）。
- **接入**：`studio.py build --share` 在复制 engine 与启动 Blender 之前运行预检；`share.py` 在创建 `share/` 与启动任何 ffmpeg 之前再次预检；`engine/errors.py` 将 `layout-preflight` / `LayoutError` 归为 `E_LAYOUT` 并给出预检命令提示。`tests/test_layout_preflight.py` 用真实 `studio.py` 子进程证明坏课程会在 `blender-export` 之前被拒绝。
- **硬校验语义**：`render_plan.compact_layout` 标题到最小字号仍超宽、按键行在最小字号仍超出 `usable`、hint 超宽均抛 `LayoutError`；`vertical_layout` 标题/单键/hint 超可用宽度，`key_bottom` 或 `hint_bottom` 超过固定页脚顶 `1596` 抛 `LayoutError`；`square_layout` 标题在最小字号仍超出 `usable - counter.width - 18`、hint 超宽、按键行在 18px 下限仍超出抛 `LayoutError`。不再静默缩到不可读或覆盖页脚。
- **14 门真实课程布局普查**（`tools/layout_survey.py`；每步在起点/终点/cue 帧检查三版式；完整结果见 [`media/evidence/layout-survey-14-courses.json`](media/evidence/layout-survey-14-courses.json)）：`goblet`(35步)、`tshirt-d`(49)、`skirt`(76)、`bow`(78)、`lamp`(44)、`chair`(37)、`desk`(64)、`cup`(21)、`nightstand`(48)、`shelf`(31)、`tshirt-b`(64)、`tshirt-b2`(64)、`tshirt-c`(42)、`goblet_cavity`(44) 全部 **0 越界**（共 4,662 个状态样本，`tools/layout_survey.py` 全量运行 10.0s）。竖屏最多 2 行按键（`tshirt-d`、`tshirt-c`）；2 行时 `key_bottom=1485`、`hint_bottom=1554`，距页脚顶 `1596` 仍余 **42px**；其余课程单行 `key_bottom=1371`、`hint_bottom=1440`。真实 `skirt` 构建日志中 `layout-preflight` 76 步 379 状态样本耗时 **0.76s**。

### 8.2 分享编码性能普查与单次解码双路输出（P1）

`tools/share_profile.py` 在真实 `goblet` 第 6 步（100 帧源、compact 40 帧、1080 级舞台）分离阶段成本，并做「旧：每步单路 + 合并单路（两遍解码/合成）」对「新：单次解码/合成喂单步与合并双路」的 2 步实测；单次样本墙钟，只用于定位，不是统计门禁。完整报告：[`media/evidence/share-profile-goblet.json`](media/evidence/share-profile-goblet.json)。

| 版式 | 解码 s/100f | 合成 s/100f | 管道写 I/O s | 编码总墙钟 s（估算纯编码） | 全课重复解码+合成估算 | 2步旧→新 s | 加速比 / 墙钟下降 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| compact | 0.213 (40f) | 0.106 | 0.016 | 0.171 (0.155) | 9.34s | 2.477→1.798 | 1.38× / −27.4% |
| vertical | 0.944 | 0.909 | 0.488 | 1.125 (0.637) | 54.33s | 5.713→3.922 | 1.46× / −31.4% |
| square | 0.883 | 0.587 | 0.332 | 0.593 (0.261) | 43.08s | 3.672→2.459 | 1.49× / −33.0% |

- 结论：编码仍是最大头（H.264 双路输出与 GIF palette/WebP 仍需各编一次，无法省掉）；旧管线对每帧重复做两遍解码与布局合成，`goblet` 全课估算可省 **~106.8s** 的重复解码+合成工作，2 步真实子集墙钟下降 27–33%。
- 实现：`share.py` 新增 `encode_gif_with_merged` / `encode_vertical_with_merged` / `encode_square_with_merged`，每次 `_stage_frames` 解码并合成一帧后同时写入「当前步骤编码器」与「常驻合并编码器」，每格式只解码/合成一遍；旧的 `encode_gif` / `encode_vertical` / `encode_square` 单组 API 保留。另修复合并版 manifest 误写最后一步文件名的 bug（`square` 分支 `path.name` → `full_path.name`）。
- 等价性：`tests/test_share_batch.py`（合成 1440×810 测试视频，约 5s）断言每格式 `_stage_frames` 调用次数=步数（合并版复用帧），GIF/WebP 与旧单路输出**逐字节一致**，竖屏/方形与旧单路输出**解码后视频与音频流 MD5 完全一致**；真实 `goblet` 前两步对照同样通过，方形 2 步旧 4.334s→新 2.709s，GIF/WebP 字节一致。

### 8.3 真实课程全量方形验证（P1）

- **`tshirt-d`（49 步 / 4198 帧）**：复用已有真实成片输入运行新方形批处理，耗时 **70.22s** 生成 49 条 `square/step-NN.mp4` + `square/full.mp4`（6.38 MB / 4198 帧 / 139.934s）；全量 `ffprobe` 校验每条 H.264 1080×1080 30/1 yuv420p + AAC 48kHz、帧数等于 `lesson.meta.json` 的 `length`、清单字节数一致，首步/末步/合并版 `ffmpeg -xerror` 解码通过，0 异常。
- **`skirt`（76 步 / 5552 帧）**：真实完整构建 `python3 studio.py build skirt --share square` 成功，总墙钟 **429.47s**（`layout-preflight` 0.76s → `freeze-replay` 0.11s → `blender-export` 13.55s → `geometry-check` 13.41s → `render` 283.54s / 5717 帧喂入编码器 → `page` 10.39s → `share` 103.95s）；生成 76 条 `square/step-NN.mp4` + `square/full.mp4`，合并版 **8,807,050 bytes / 5552 帧 / 185.067s**。全量 `ffprobe` 校验 77 个文件全部 H.264 1080×1080 30/1 yuv420p + AAC 48kHz、每步帧数等于 `lesson.meta.json` 的 `length`（合计 5552）、清单字节数一致；首步/末步/合并版 `ffmpeg -xerror` 解码 0 异常。证据：[`media/evidence/skirt-square-validation.json`](media/evidence/skirt-square-validation.json)。
- **`goblet`（35 步 / 2931 帧）**：阶段 D 已生成方形全套并校验；本轮新增预检与三版式普查仍 0 越界。

### 8.4 教学语义驱动构图影子实验（不修改生产路径）

`tools/composition_shadow.py` 只读 `lesson.ir.json` / `mesh.json` / `topology.json` / `lesson.meta.json`，按 `focus.label` 选择教学区域（`操作区域/目标轮廓/倒角细节` 取 `topology.sel[0]` 对应顶点；其余步骤取整物体），复用主视频的正交视角与主舞台 fit 近似投影到当前 compact/vertical/square 舞台，统计教学区域点的可见比例、裁切与尺寸占比（阈值：<阶段短边 12% 记为过小，>2% 点出界记为裁切）；语义影子目标把候选区域重新居中并填到舞台短边 62%。它不修改任何生产渲染/布局代码，也不调用 GPU。

| 课程 | 版式 | 当前可见均值/最小 | 裁切步 | 过小步 | 全步尺寸中位 | 局部步骤尺寸中位（局部步数/过小） | 候选步 | 候选原尺寸中位 → 目标 0.62 | 全填充所需缩放中位 |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| goblet (35) | compact | 1.000/1.000 | 0 | 4 | 0.307 | 0.281（13 / 4） | 4 | 0.059→0.62 | ×10.65 |
| goblet (35) | vertical | 1.000/1.000 | 0 | 4 | 0.307 | 0.281（13 / 4） | 4 | 0.059→0.62 | ×10.65 |
| goblet (35) | square | 1.000/1.000 | 0 | 4 | 0.318 | 0.291（13 / 4） | 4 | 0.061→0.62 | ×10.29 |
| tshirt-d (49) | compact | 1.000/1.000 | 0 | 3 | 0.624 | 0.175（13 / 3） | 3 | 0.043→0.62 | ×14.27 |
| tshirt-d (49) | vertical | 1.000/1.000 | 0 | 3 | 0.624 | 0.176（13 / 3） | 3 | 0.043→0.62 | ×14.26 |
| tshirt-d (49) | square | 1.000/1.000 | 0 | 3 | 0.646 | 0.182（13 / 3） | 3 | 0.045→0.62 | ×13.78 |
| skirt (76) | compact | 1.000/1.000 | 0 | 4 | 0.624 | 0.414（16 / 4） | 4 | 0.090→0.62 | ×6.93 |
| skirt (76) | vertical | 1.000/1.000 | 0 | 4 | 0.624 | 0.414（16 / 4） | 4 | 0.090→0.62 | ×6.92 |
| skirt (76) | square | 1.000/1.000 | 0 | 4 | 0.646 | 0.428（16 / 4） | 4 | 0.093→0.62 | ×6.68 |

完整逐步结果：[`media/evidence/composition-shadow-goblet.json`](media/evidence/composition-shadow-goblet.json)、[`media/evidence/composition-shadow-tshirt-d.json`](media/evidence/composition-shadow-tshirt-d.json)、[`media/evidence/composition-shadow-skirt.json`](media/evidence/composition-shadow-skirt.json)。

- **单顶点目标口径**：`skirt` 有 4 步是「点选单个顶点」（`topology.sel[0]` 仅 1 个 index），单点包围盒为 0×0、无法计算尺寸，首版影子报告因此出现了 ×251–564 的失真假象。现已把单顶点选区的度量扩展为 **1-ring 邻接顶点邻域**（用 `topology.e` 求邻居；记录 `teaching_selected_points` 与 `teaching_expanded_to_neighbor_ring`，`teaching_point_count` 为邻域点数），并加入合成测试；多顶点选区保持原样。
- **发现**：(1) 按该投影近似，当前主视频 fit（790×505 安全框）加方形只裁上下 14px，教学区域点**零裁切**，这三门课的当前风险不是「被裁掉」而是「局部目标太小」；(2) `goblet`/`tshirt-d`/`skirt` 全步尺寸中位分别 0.31/0.62/0.62，整物体步骤足够大，但 4/3/4 个局部操作步骤选中区域仅占阶段短边 4–9%，确实过小；(3) 无上限语义重构图需要 7–14× 缩放，会丢失整物体上下文，因此不应直接替换生产管线；下一步影子方向应是**有上限的轻量重构（如 ≤2–3× 或局部放大镜/inset）+ 像素级遮挡检查**，而不是全幅猛推。
- **局限（未验证）**：正交投影为离线近似（未读实际逐帧 GPU 相机轨迹），按步骤终态采样、未计 HUD/指针遮挡与深度遮挡，点集而非像素分割，也未证明跨画幅复用同一几何/GPU 资源；因此仅作为候选筛选与量化基线，不能替代真实抽帧审阅。

### 8.5 Semantic Detail Inset 离线影子实验（P1，不改生产渲染）

针对 8.4 的结论「局部目标太小、但全幅猛推会丢上下文」，新增只读工具 `tools/semantic_inset_shadow.py`：复用 `composition_shadow` 的正交基/主舞台 fit，补齐 `engine/film.py layout()` 的 LOOK close-pan（`BOUNDARY`/`LOOP`/`EXIT`，含 `EXIT` 提前 0.45s 开始消退），按 `focus.label` 取 `topology.sel[0]`，并把**所有选中点**扩展 1-ring 邻接顶点作为教学区域。

- **触发规则**：选中点投影包围盒长边 `< 0.12 × 810 = 97.2px`，或选中点数 `≤2` 且短边 `< 0.04 × 810 = 32.4px`；整物体步骤不触发。源裁剪以「选中 ∪ 1-ring」包围盒居中，边长 `clamp(区域长边 × 1.25, 48, 405)`，保证邻接结构完整进入放大镜。
- **三画幅放置**：面板默认 `0.30 × min(stage_w, stage_h)`（compact 122px / vertical 273px / square 264px，回退 0.30→0.16），在每画幅 stage 内 5×5 候选位置搜索；与 `ResolvedPlan` 非 stage 区域（pad 2px）、教学 ROI（pad 6px）、stage 边界发生任何硬碰撞即拒绝该候选。顶栏 53px、右上坐标轴、烘焙操作卡 `op_hud`（`[22,64,268,88]`，仅步骤按键序列以 `Enter` 结尾时出现）与原片内置标注（`VERT`/`EDGE` 的 184px 圆形放大；`LOOP`/`BOUNDARY`/`BEVEL`/`CLEAR` 的矩形放大镜）作为软避让，记录 `frame_chrome_overlap_ratio`（含操作卡）与 `builtin_detail_overlap_ratio`。
- **内置标注决策**：原片已有细节标注的触发步骤记为 `replace_builtin_detail`（影子预览保留原标注仅作对照，生产集成建议是替换而非叠两个放大镜）；源片没有细节标注的步骤记为 `add_inset`。本实验**未改动**任何生产渲染、布局、分享编码路径。
- **指标口径**：`display_magnification = panel / (crop × 输出舞台/主舞台缩放)` 是相对该输出主画面的真实放大倍数，`key_element_gain` 与之相等；另有 `selected/region_major_px_main/inset`、`teaching_roi_visible_ratio`、`context_retention_ratio`（未被面板覆盖的全物体投影点比例）、`occlusion_ratio`、`adjacency_visible_ratio`、`selected_visible_ratio`、`inset_area_canvas_ratio`、`hard_collision` 与跨画幅一致性。

三门真实课程（只读既有成片与 IR/topology/meta；预览按精确帧号从 `lesson.mp4` 抽 960×810 主舞台，再用生产 `share.*_frame` 合成并叠主视频局部像素）结果：

| 课程（步数） | 局部选区步 | 触发步 / 触发 step | 动作拆分 | 版式 | 触发数 | 硬碰撞 | 显示放大中位 | 关键元素 px 中位（主→镜） | 画布占比中位 | 上下文保留 / 邻接可见 |
| --- | ---: | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| goblet (35) | 13 | 4 / 12,14,16,18 | 4 add | compact | 4 | 0 | ×3.28 | 23.8→84.4 | 5.8% | 1.000 / 1.00 |
| | | | | vertical | 4 | 0 | ×3.26 | 53.5→188.9 | 3.6% | 1.000 / 1.00 |
| | | | | square | 4 | 0 | ×3.15 | 53.5→182.7 | 6.0% | 1.000 / 1.00 |
| tshirt-d (49) | 13 | 3 / 27,29,31 | 1 add + 2 replace | compact | 3 | 0 | ×1.94 | 17.6→34.2 | 5.8% | 1.000 / 1.00 |
| | | | | vertical | 3 | 0 | ×1.93 | 39.6→76.5 | 3.6% | 1.000 / 1.00 |
| | | | | square | 3 | 0 | ×1.87 | 39.6→74.0 | 6.0% | 1.000 / 1.00 |
| skirt (76) | 16 | 4 / 67,69,71,73 | 4 replace | compact | 4 | 0 | ×2.69 | 36.5→97.6 | 5.8% | 1.000 / 1.00 |
| | | | | vertical | 4 | 0 | ×2.68 | 82.1→218.4 | 3.6% | 1.000 / 1.00 |
| | | | | square | 4 | 0 | ×2.59 | 82.1→211.2 | 6.0% | 1.000 / 1.00 |

- **规模与选择性**：三门课共 160 步，其中 42 步为局部选区；触发 11 步（局部步的 26%），其余 31 个局部步骤的选中目标已足够大，不增加视觉负担。
- **碰撞与一致性**：三课程 × 三画幅全部 `hard_collisions=0`、`hud=0`、`roi=0`、`out_of_stage=0`，`frame_chrome_overlap` 与 `builtin_detail_overlap` 中位均为 0；触发集合与主视频裁剪在 compact/vertical/square 完全一致（`same_trigger_set=true`、`same_master_crop=true`），面板占舞台短边比例 0.300–0.301（极差 0.001），`differing_placements` 三门均为 0（补齐操作卡避让后 goblet 4 步面板统一在 `top-inner-right`，不再压住 `op_hud` 操作卡）。
- **发现**：(1) `goblet` 4 步挤出与 `tshirt-d` 第 27 步领口挤出没有内置细节标注，是本方案最直接的新增价值（`add_inset` ×5，关键元素放大 1.87–3.28×）；(2) `tshirt-d` 29/31 与 `skirt` 67/69/71/73 原片已有 `overlay.paint_inset` 圆形放大（约 ×2.875），应优先研究 `replace_builtin_detail` 替换而非叠加；(3) 由于本方案强制纳入 1-ring 上下文，显示倍率（1.87–2.69×）低于内置圆形放大（约 ×2.875），但邻接可见率 1.00；在生产化前需权衡「放大倍数 vs 邻接上下文」，或按步骤选择/混合；`tshirt-d` 第 29/31 步选中仅 2 点、1-ring 展开后区域较大，是倍率最低的边界案例。
- **精确对齐**：新增 `close_factor()` 复现 `film.py` 的 LOOK close-pan；`tshirt-d` 第 27 步投影领口与主视频真实帧橙色领边精确对齐（旧 `composition_shadow.py` 未含该 158px 偏移，其 tshirt-d 旧证据的位置类指标可能受此影响，本轮未改动/重跑旧工具）。
- **可复现**：
  ```bash
  python3 tools/semantic_inset_shadow.py --course-dir build/goblet/output/goblet \
    --json docs/media/evidence/semantic-inset-goblet.json --images-dir docs/media/evidence --preview-all
  python3 tools/semantic_inset_shadow.py --course-dir build/skirt/output/skirt \
    --json docs/media/evidence/semantic-inset-skirt.json --images-dir docs/media/evidence --preview-all
  python3 tools/semantic_inset_shadow.py \
    --course-dir /home/user/motion-studio-tshirt-d/build/tshirt-d/output/tshirt-d \
    --json docs/media/evidence/semantic-inset-tshirt-d.json --images-dir docs/media/evidence --preview-all
  python3 -m unittest tests.test_semantic_inset_shadow -v
  ```


  证据：逐步骤 JSON [`media/evidence/semantic-inset-goblet.json`](media/evidence/semantic-inset-goblet.json)、[`semantic-inset-tshirt-d.json`](media/evidence/semantic-inset-tshirt-d.json)、[`semantic-inset-skirt.json`](media/evidence/semantic-inset-skirt.json)；每个触发步骤生成 `*-stepNN-square.webp`（原始 vs 叠加并排）与 `*-stepNN.webp`（三画幅原始/叠加联系表），例如 [`goblet step12`](media/evidence/semantic-inset-goblet-step12-square.webp)、[`tshirt-d step27`](media/evidence/semantic-inset-tshirt-d-step27-square.webp)、[`tshirt-d step29`](media/evidence/semantic-inset-tshirt-d-step29-square.webp)、[`skirt step67`](media/evidence/semantic-inset-skirt-step67-square.webp)。
- **局限（未验证）**：离线正交投影、按步骤终态采样，仍是顶点/点集近似而非像素分割；未计真实 GPU 逐帧相机轨迹、深度遮挡、指针轨迹与面板半透明/圆角；内置标注区域按固定矩形近似；预览在方/竖/紧凑画幅中保留原片内置标注仅作对照，并非成片。GPU、Windows 与完整 Release 门禁仍未在本轮验证（P2）。

### 8.6 第五轮：细节表达方式反事实对照（只读）

在 8.5 的 11 个触发步骤内选 3 类代表案例（`goblet #12` 新增细节、`tshirt-d #29` 替换标注、`skirt #73` 连续拓扑），用 `tools/semantic_inset_counterfactual.py` 生成真实方形帧并排对照与几何指标，回答「更大像素 vs 更多结构关系」：

- **T-shirt #29**：原圆形放大名义 ×2.88，但只显示 2/4 选中点、**0/4** 1-ring 邻接点、邻接 2/8；区域居中的 replacement 名义 ×1.87，却显示 4/4 选中点、4/4 邻接点、邻接 8/8，可见选中跨度 36.4→74.0px。
- **Skirt #73**：同面板同位置下，紧裁 48px 高倍率（×4.89）可见邻接 3/4、边可见 82%；1-ring 81.4px 上下文（×2.88，与旧圆标同显示密度）可见邻接 4/4、边可见 100%。
- **Goblet #12**：原视频选中跨度 48.4px、边中位 20.8px；add inset 后 203.9px / 87.5px，三画幅 0 碰撞。
- 结论：旧圆标的核心问题不只是倍率，而是以单点 `topology.target` 为裁剪中心；应按「选中 ∪ 1-ring」包围盒居中，再由操作类型决定 add / replace 与倍率。本轮不生产化、不扩大触发范围、不修改生产渲染；操作卡避让修复使 8.5 证据同步重跑（8 项影子测试）。详见 [`COUNTERFACTUAL-R5.md`](COUNTERFACTUAL-R5.md) 与 [`media/evidence/counterfactual-r5.json`](media/evidence/counterfactual-r5.json)。

### 8.7 第六轮：连续片段 A/B 教学验证与最小生产化原型（只读）

在 8.6 的 3 个代表案例上新增只读 `tools/semantic_inset_clip_ab.py`：以「前 24 帧 + 目标步骤全帧 + 后 24 帧」生成连续方形片段（1080×1080）并排成 2176×1136、30fps、H.264/AAC 的 A/B 视频（带 A/B 标题与操作前/中/后阶段标记）；A/B 在目标步骤外逐字节相同。Goblet #12 覆盖 84 帧动态挤出，橙色操作环 84/84 帧都在固定 55.7px 源窗内；T-shirt #29 与 Skirt #73 为静态点选，B 用同一步干净前帧遮盖旧圆标（仅离线对照，几何快照 >1 时工具拒绝）。原型采用「已渲染主视频帧 + 现有 share 合成 + 统一布局」后处理，`extra_gpu_scene_renders=0`；叠加成本中位 1.65–2.18ms/触发帧，投影三门课全部触发帧约 0.53–0.57s（参考墙钟的 0.20–0.80%，低于 5% 实验目标但不是硬门禁）。报告同时记录「显示倍率 vs 面板/主视频源像素上采样」（B 组 2.10–4.74×），明确当前只是显示放大、未新增原生渲染细节。操作卡避让改为读取 `render_plan.op_hud_layout()` 与 `master_shell_plan().region("op_hud").rect`，不再硬编码矩形。证据：`docs/media/evidence/clip-ab-r6.json`、`clip-ab-r6-*-square-ab.mp4`；详见 [`CLIP-AB-R6.md`](CLIP-AB-R6.md)。四维教学评价待人工观看；生产渲染与触发集合未改。

### 8.8 第七轮 add_inset 单步生产预览原型（opt-in，默认路径未改）

新增 `engine/detail_inset.py` 共享校验/绘制内核（只准入 `add_inset` + `square`；逐 local 帧检查 `render_plan.square_layout` HUD 区域，并复用 `render_plan.op_hud_layout()` 的真实操作卡矩形；替换类动作在启动 ffmpeg 前拒绝），`engine/share.py` 新增 opt-in `encode_square_inset_preview`（生产 ffmpeg 舞台流 + 只为目标步骤打开的 960×810 原始主帧流 + 既有方形编码器/音频切片），`tools/semantic_inset_shadow.py` 的绘制与操作卡推导委托内核，新增 `tools/inset_production_preview.py` 与 `tests/test_detail_inset.py`（8 项，已入 fast gate）。Goblet #12 实测：预检 205.79ms + 58.69ms 通过；输出 1080×1080 30fps 84 帧 H.264/AAC 267,952 bytes；面板外 84/84 帧与生产 plain 方形帧逐字节一致；对第六轮 PIL 舞台参考平均通道差 0.7671/255、最大 69（不宣称逐字节一致）；叠加中位 2.094ms/帧、额外主帧解码 4.883ms/帧，按 323 触发帧投影整课新增 2.254s，占 66.244s 参考墙钟 3.403%（<5% 实验目标，非硬门禁）；`extra_gpu_scene_renders=0`。默认 `build_share`/`studio.py build --share` 未调用新入口，触发集合、替换类能力、全课程重渲染均未变；四维人工教学评审仍待完成。证据：`docs/media/evidence/inset-prod-preview-goblet-step12-square.{json,mp4}`；详见 [`INSET-PROD-PREVIEW-R7.md`](INSET-PROD-PREVIEW-R7.md)。

### 8.9 第八轮 Goblet 全课程 opt-in add_inset 方形分享预览

在 8.8 单步原型基础上，`engine/share.py` 的 `_encode_mp4_groups` 支持可选 `inset_plans`/`on_frame`/`stats`（默认 None 行为不变），新增 opt-in `encode_square_with_merged_inset`：启动 ffmpeg 前统一校验所有 `add_inset` 计划，仅触发步骤打开 `format=rgb24,crop=side:side:x:y` 小源窗解码流，逐帧复用生产 `square_frame` + `detail_inset.apply_inset`。新增 `tools/inset_course_preview.py` 与 `tests/test_inset_course_preview.py`（2 项）+ `tests/test_detail_inset.py` 批量用例。Goblet 35 步/2931 帧/97.7s 实测：4 个触发步骤（#12/#14/#16/#18，323 帧）；面板外 323/323 帧逐字节一致、面板内 323/323 变化；31/31 未触发步骤 MP4 与 plain 字节一致；4/4 触发步骤不同；`full.mp4` 6,878,618→7,000,097 bytes；同轮墙钟 plain 51.031s vs inset 51.691s（+0.660s/+1.294%），叠加中位 1.772ms/P95 3.471ms（总 680.8ms），源窗读取中位 0.023ms（总等待 57.5ms），`extra_gpu_scene_renders=0`。修复奇数源窗在 yuv420p 下被 ffmpeg 取偶导致帧错位的问题（先 `format=rgb24` 再裁切）。默认 `build_share` / `studio.py build --share` 未改，触发集合与替换类能力未晋升，四维人工教学评价仍待完成。证据：`docs/media/evidence/inset-course-preview-goblet-square.json`；详见 [`INSET-COURSE-PREVIEW-R8.md`](INSET-COURSE-PREVIEW-R8.md)。

### 8.10 第九轮 opt-in add_inset 可播放预览包与清单

`tools/inset_course_preview.py` 新增可选 `--out-dir` 与 `publish_package()`：只有全部编码与一致性检查通过后才把 35 条分步 MP4、`full.mp4`、`manifest.json` 与 `使用说明.txt` 发布到新/空目录；非空目录直接拒绝覆盖。`manifest.json` 标记 `experimental=true`、`default_production_path=false`、`human_teaching_review=pending`，记录每步帧数/字节数/时长/`detail_inset` 标记及合并探测信息。Goblet 实测：35 步发布、4 个触发步骤（323 帧）；面板外 323/323 一致、31/31 未触发步骤字节一致、`full.mp4` 7,000,097 bytes/2931 帧/97.7s；同轮墙钟 plain 50.115s vs inset 50.728s（+0.613s/+1.224%），叠加中位 1.702ms/P95 3.252ms，`extra_gpu_scene_renders=0`；`tests/test_inset_course_preview.py` 增至 3 项。预览包位于本地 `build/goblet/inset-preview-r9/`（未纳入版本控制、不进入站点/发布）；默认 `build_share` / `studio.py build --share` 未改。证据：`docs/media/evidence/inset-course-preview-goblet-square-published.json`；详见 [`INSET-PREVIEW-PACKAGE-R9.md`](INSET-PREVIEW-PACKAGE-R9.md)。
