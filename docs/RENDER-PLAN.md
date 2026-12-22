# RenderPlan：统一内容呈现架构

[项目首页](../README.md) · [文档索引](INDEX.md) · [架构边界](ARCHITECTURE.md) · [Presentation 注册表](../engine/presentation.py) · [阶段 A 基线](../tests/render_plan_phase_a_baseline.json)

状态：当前手册（2026-12-22 阶段 C 完成，阶段 D 待做）。本页记录 RenderPlan 的分层契约、三端布局事实、黄金基线，以及主视频 / 分享 / 网页适配器消费 `ResolvedPlan` 的实现与等价证据。**阶段 C 保持主视频、分享与网页跟练页的现有画面/布局不变。**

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

- 既有合成夹具：compact 960×537 SHA `62e4c626…884c`，vertical 1080×1920 SHA `d64dda51…1dbc`（与 `tests/test_theme.py` 一致）。
- 新增真实课程最长标题夹具（production 尺寸）：compact 480×537 与 vertical 1080×1920 各有 SHA，覆盖 `goblet` / `tshirt-d` / `skirt`，存入基线 JSON 并由 `tests/test_render_plan.py` 校验。

### 5.3 网页（真实线上页面）

- 目标：`https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/practice/goblet/index.html`
- 记录：1440/900/500 三档视口下 header、demo、stage、scrub、controls、aside、footer 等盒模型与关键 computed style；三张 WebP 截图见上。

## 6. 复现与检查

```sh
# 快速门禁：契约 + 基线指纹 + 分享黄金哈希 + 源码事实守卫 + 网页等价证据
python3 -m unittest tests.test_render_plan -v
python3 tools/layout_audit.py check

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
- **阶段 D（未做）**：16:9 / 9:16 / 1:1 独立构图、自定义主题预览。
- **仍未统一（阶段 C 遗留风险）**：Web 的真实响应式仍由浏览器 CSS 媒体查询执行，`ResolvedPlan` 对网页是「令牌 + 断点 + 静态 fallback 区域」契约而非运行时布局引擎；`cut.py` 的 5 个操作弹窗仍是分支内硬编码矩形；`min_size` 尚未接入各渲染器缩字循环的硬下限；竖屏多行按键挤压固定页脚仍无碰撞检测；主视频区域级/语义布局差异的自动黄金检查尚未接入 CI；`share.py` 仍有意裁剪主视频舞台而非独立三维渲染。
