# 无障碍说明 / Accessibility

坦白说，这是一个用 Blender 画面和视频来教建模的视觉向项目，目前对读屏用户还不友好。我们愿意一点点把它改好，也想知道哪里卡住了你。

## 已经做的

- 跟练页是中文界面（`lang="zh-CN"`），按钮、步骤跳转、时间轴、速度等控件都有可读名称或状态。
- 步骤切换会用礼貌状态区读出步骤号、标题和课程写好的空间说明；三维画布在无障碍树中提供名称，并关联当前对象摘要。
- 不再放常驻的「当前步骤说明」空面板或重复的「播报当前步骤」按钮：读屏用户通过步骤切换时的状态区直接获取当前步骤；课程作者填写了可选空间说明（如方向、缩放前后关系、上下层次和拓扑结果）时，说明会随步骤切换进入状态区，并作为对应步骤按钮的悬停文本显示。
- 播放、步骤跳转、重播、逐帧检查都能用键盘：焦点不在控件上时左右方向键逐帧，聚焦的按钮/滑块/模态框保留自己的键盘行为，空格不会误触全局快捷键。
- 三维视口可获得键盘焦点：方向键旋转，Shift 加方向键平移，加减键缩放，0 或 Home 复位；操作结果会更新可读的视角摘要。
- 自动聚焦尊重系统的「减少动态效果」设置（`prefers-reduced-motion`），开启时直接切换机位，不做平滑过渡。
- 按键提示、步骤标题尽量用文字说明，关键信息不只靠颜色区分。
- 生成的离线页面不依赖联网资源。
- 知识中心「五个基础按键」练习台支持键盘输入与错误提示，鼠标步骤可用按钮或滚轮触发；标签页支持左右方向键 / Home / End，当前步骤和完成状态有 `aria-current`、`✓` 标记与状态播报，Tab 键不会被练习台拦截；动效遵循减少动态效果设置，并提供高对比模式（forced-colors）轮廓。

这些有 `tests/test_viewer_keyboard.py` 等浏览器测试兜底，但**还没有做过独立的 WCAG 2.2 审计**，不敢说已经符合哪一级标准。

## 还不够好的地方

- 目前只为 Goblet 高脚花器的 35 步逐条撰写了空间说明；其他课程只有步骤标题和按键提示，对应步骤按钮也没有空间说明悬停文本。文字能解释方向、尺寸和前后关系，但仍不是触觉模型，也无法验证读屏用户是否能仅凭它独立完成每一步。
- 视角键盘操作按固定步长变化，不能直接输入角度或缩放比例，也没有保存视角组合；触控手势尚未单独验证。
- 课程视频本身仍没有旁白和音频描述，音频里只有提示音；页面上的步骤状态区播报与悬停文本不会写回已发布的 MP4。
- 视频是 30fps 固定节奏，片头片尾和镜头运动不会跟随「减少动态效果」变化。
- 在软件渲染或没有硬件加速的浏览器上，WebGL 2 画面会比较吃力。
- 字号、对比度和高倍缩放下的布局还没有做过系统性的全平台验证。
- 自动回归只覆盖桌面版 Chromium/Chrome / Edge；Firefox、Safari、移动端触控和屏幕阅读器都还没专门测过。

## 遇到障碍，告诉我

开个 GitHub Issue 就行，标题带上 `[Accessibility]` 比较显眼；不想公开的话，就在 GitHub 私下联系 [@eghrhegpe](https://github.com/eghrhegpe)。

如果方便，带上这些信息更好复现：

- 浏览器/系统版本，用的读屏或辅助技术（名称与版本）；
- 哪门课、第几步/哪个时间点，或者离线包里的哪个页面；
- 你想做什么、实际卡在哪；
- 有没有开系统放大、减少动态效果、高对比度等设置。

我会尽量确认并修；个人项目，响应时间不打包票。

## 写给贡献者

- 别弄坏现有的键盘和焦点行为；动查看器交互时跑一下 `tests/test_viewer_keyboard.py`，新增快捷键或焦点逻辑补个测试。
- 新增按钮、下拉框、进度条时给个可读名称或状态，别抢原生控件的方向键/空格。
- 动画和自动镜头继续尊重 `prefers-reduced-motion`。
- 状态别只靠颜色（当前按键、选中、错误尽量同时有文字或形状区别）。
- 如果改动影响了上面这些问题，顺手在同一个 PR 里更新本文件，并注明还没验证的平台或辅助技术。

第三方工具（Blender、FFmpeg、浏览器）自身的无障碍问题，请反馈给对应上游。

---

## English

Honestly: this is a visual project that teaches modeling through Blender renders and video, and it's not screen-reader friendly today. We'd like to improve it bit by bit — and we'd love to hear where it gets in your way.

**What works today:** the viewer is in Chinese (`lang="zh-CN"`) with readable names/states on controls; step changes politely announce the number, title and the course author's spatial description through the existing live status region; the 3D canvas has a semantic name and is associated with a current-object summary; there is no permanent empty “Current step” panel or duplicate “Announce current step” button — screen-reader users get the current step from the existing status region, while optional authored spatial descriptions are also exposed as hover text on their step buttons; playback, step jumps, replay and frame stepping work from the keyboard while focused controls keep their native keys; the focused 3D viewport supports arrow-key rotation, Shift+arrow panning, plus/minus zoom and 0/Home reset with a readable view summary; auto-focus respects `prefers-reduced-motion`; key hints and step titles carry text, not only color; generated pages need no network; the Learn page's five basic-key practice lab accepts real keyboard input with Chinese error hints, lets mouse steps run from buttons or the wheel, supports Arrow/Home/End tab navigation with `aria-current`, `✓` markers and polite status updates, never traps Tab, respects `prefers-reduced-motion`, and draws outlines in forced-colors mode. Browser checks like `tests/test_viewer_keyboard.py` cover some of this, but **no independent WCAG 2.2 audit has been done**, so we don't claim conformance.

**Known gaps:** only Goblet's 35 steps currently have authored spatial descriptions; other courses have only their title and key hints, and their step buttons have no spatial-description hover text. The descriptions explain direction, dimensions and before/after relationships, but they are not a tactile model and have not been shown to let a screen-reader user complete every step independently. Keyboard view controls use fixed steps and have no direct numeric entry or saved view presets, while touch gestures aren't separately verified; the published videos themselves still have no narration or audio description (only cue sounds), and the page status announcement/hover text does not alter the MP4; fixed 30fps intro/outro and camera motion don't adapt to reduced-motion; software WebGL is slow; font sizes, contrast and zoom layout aren't systematically verified; automated tests only cover desktop Chromium/Chrome and Edge — Firefox, Safari, mobile and screen readers aren't tested yet.

**Feedback:** open a GitHub issue with `[Accessibility]` in the title, or contact [@eghrhegpe](https://github.com/eghrhegpe) privately. If you can, include browser/OS, assistive tech and version, course/step or page, what you tried and where it broke, and any zoom/reduced-motion/high-contrast settings. It's a one-person project, so replies may take a while.

**For contributors:** keep keyboard and focus behavior intact and run `tests/test_viewer_keyboard.py` when touching viewer interaction; give new controls readable names; keep respecting `prefers-reduced-motion`; don't use color alone for state; update this file in the same PR if behavior changes, and note what you couldn't verify. Upstream issues in Blender, FFmpeg or browsers belong upstream.
