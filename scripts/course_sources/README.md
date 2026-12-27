# 从固定 GitHub 提交生成源码跟练包

仓库根目录执行。当前适配器需要 Python 3.10+、Playwright Python 包、Chromium（默认 /usr/bin/chromium；可通过 BAMS_SOURCE_CHROMIUM 指定路径，设为空则使用 Playwright 管理的浏览器）、Node.js 与 npm。测试环境为 Linux 和 Node.js 24。

```sh
python studio.py import-source opus-atelier
python studio.py import-source opus-atelier --offline
python studio.py import-source opus-park
```

首次运行下载清单内的模块（画室 14 个，乐园 4 个），按文件校验 SHA-256。GitHub 原始文件服务不可用时尝试清单内的 Git blob。每次在临时目录运行锁定依赖的 npm ci，禁用安装脚本。浏览器在离线模式中由 Playwright 提供本地模块。离线重建需要保留 build/<课程名>/source/ 下的源码及 npm 缓存。未命中或校验失败会中止。

命令末行输出 releases/source-lessons/<课程名>/摘要/index.html。可复制整个摘要目录离线使用。course.json 提供课程页面的导航、步骤和源码范围，source.json 保留来源与指纹，checksums.json 记录文件摘要，目录名为该清单的 SHA-256。相同输出复用目录，不覆盖既有版本。浏览器或图形驱动差异可能导致图片摘要变化。

已接入[已审阅的秋庭画室提交](opus-atelier.json)和[对应适配器](../../workbench/benchmark-to-tutorial/atelier/opus/)。第二个样本是[晴空水上乐园](opus-park.json)的[体素小模型](../../workbench/benchmark-to-tutorial/park/)，运行家具、泳圈与皮筏、机械件三节。命令不接受任意 URL 或执行仓库安装脚本。新增作品前要审核源码、第三方素材授权、依赖以及适配器的观察点和署名链接。验证摘要只证明输入匹配。

源码页使用 source-viewer-v1 导航格式，不能作为 Blender 按键课程回放。本地导入默认只生成实验包，不写正式 releases.index.json。经核验的完整源码研习包通过 source-lesson-release.yml 进行云端重建与浏览器检查，以 GitHub Release 为唯一资产源，在 releases.index.json 的 artifacts 中登记 kind=source-viewer-v1，再由 Pages 逐文件核验和镜像。此类不需要也不允许伪造视频，由课程总目录的「源码研习」进入。

### 变体练习

导入时，画室和乐园共用 [practice.py](practice.py) 在目录页生成练习。展开源码可离线阅读节选，行号链接跳到固定提交。先预测参数变化，再展开参考答案。观星球和水轮标明对应步骤，天窗属于同一作品的建筑源码拓展，室内图册未演示它。

每页的 `course.json → pages[].practice` 保存文件、SHA-256、行号与节选，以及参数、推导、题目、答案和数值结果。step 从 1 开始，拓展题为 null。三个提取器针对已审核的写法，匹配不到关键公式时中止生成。题目与讲解模板由 BAMS 编写，数值从源码计算。答案没有重渲染变体，不验证整个场景复位、屋面碰撞或取整后的体素接触。

### 跨文件识别

导入器复用锁定的 Acorn，遍历已校验的 JS 和 MJS 语法树。[scan.mjs](scan.mjs) 只解析源码，原课程构建器仍会执行已审核的作品。目录页按公式分组，展开可比较节选和参数。每个命中的 `course.json → patterns[]` 包含规则名、文件指纹、原文、解释、参数和起止位置。行从 1 开始，列按 UTF-16 从 0 开始，结束位置不含在内。页面列号从 1 开始。

- spacing 匹配从零递增的循环和首个等角初始化式，假设 TAU 为整圈。支持 i/N*TAU、TAU*(i/N)、i*TAU/N 和 TAU*i/N，坐标半径可写在三角函数前后。未检查提前退出、后续偏移或最终物体数量。
- angular 匹配半圈倍数的轴角表达式。需另行确认转轴和时间参数是否固定。
- projection 匹配除以夹角余弦的表达式。需结合上下文判断长度、角度及单位。

这些候选不会自动成为练习答案。当前两份固定提交的作品共命中 10 处等角、1 处轴角、3 处余弦投影，只有等角写法在两份作品中都出现。可在本目录运行 `npm ci --ignore-scripts` 后执行 `node test_scan.mjs`，检查变量改名、同一行多处命中和反例。

[radial.mjs](radial.mjs) 在 spacing 命中后检查同一角变量的余弦和正弦。若两个坐标共用固定正半径，记录 `parameters.layout.mode = fixed`。若半径随内层循环变化，三个坐标均按同一格距向下取整写入，记录 radial 和采样范围。紧接循环的同对象原点 cylZ 调用可提供轴半径。当前识别限定直接相邻的写法，不推断最终体素是否连通。可对照乐园第 56 行的四人筏与第 68 行的水轮。

安装本目录依赖后，在仓库根目录运行 `python studio.py compare-sources`，生成 `build/source-comparison.html`。首次运行下载并校验两门课的固定源码，缓存完整后可加 `--offline`。页面按公式分组，保留各课命中位置和原文件链接。

四人筏练习可展开「在 Blender 中检查座位」，下载由 [模板](check_seats.py.in) 和扫描参数生成的独立脚本。在 Blender 中选中座位网格后运行，按当前帧世界 XY 坐标检查物体原点是否各占一个目标位置，容差 0.001。筏心位于世界原点，首座在正 X 轴。脚本不检查高度、形状或朝向。

水轮练习按源码半开区间计算首末采样半径，用独立长方体连接两点。[检查脚本](check_wheel.py.in) 将当前帧的网格顶点投影到世界 XY 平面，检查每个方向是否恰有一片，径向范围及两端中心是否符合练习。它不复原体素取整结果，也不检查轴和叶片连接。

### 回归验证

运行 `python studio.py compare-sources --offline --check-blender`，先在临时目录生成页面，再用 Blender 后台验证座位和叶片脚本。全部通过后才替换 `build/source-comparison.html`。首次下载去掉 `--offline`。可追加 `--blender "可执行文件路径"` 指定版本。省略 `--check-blender` 时只生成页面。

后台检查限时 120 秒。即使启动程序正常退出，也要收到本次检查完成的标记才会更新页面。超时、脚本报错或缺少标记时，命令返回非零退出码并保留已有页面。

在仓库根目录运行 `python -m unittest scripts.course_sources.test_scan_bridge scripts.course_sources.test_verify`。原有的 `python -m scripts.course_sources.compare --offline` 入口仍可用。

生成页面后，运行以下命令，在独立的 Blender 后台进程中验证页面内嵌的两个脚本。请使用本地刚生成的页面，测试会执行其中的 Python 代码。

```sh
blender --background --factory-startup --python-exit-code 1 --python scripts/course_sources/blender_checks.py
```
