# 贡献指南

感谢你愿意改进 Motion Studio。参与前请阅读 [行为准则](CODE_OF_CONDUCT.md)；安全漏洞请不要公开提交 Issue，按 [安全策略](SECURITY.md) 私下报告。

## 先了解项目

- [README.md](README.md)：项目目标、构建与打包命令、课程 JSON 语法和查看器操作。
- [MODELING.md](MODELING.md)：建模命令与 Blender 操作的对应关系。
- [docs/CLOUD_DEV.md](docs/CLOUD_DEV.md)：Linux 云主机的依赖位置与复现环境。
- [docs/PERFORMANCE.md](docs/PERFORMANCE.md)：性能哨兵、L0 操作次数契约与 L1 探针。
- 编写或修订课程时，先读 [.agents/skills/motion-studio-course/SKILL.md](.agents/skills/motion-studio-course/SKILL.md)。

## 准备开发环境

需要 Python 3.12+、Blender 5.2、FFmpeg、Node.js（构建跟练页）、中文字体与 OpenGL 3.3。支持 Windows、macOS 与无窗口 Linux；程序查找顺序与环境变量见 README 的「构建与打包课程」。

```bash
python -m pip install --group runtime   # 运行、构建与打包课程
python -m pip install --group dev       # 追加 Playwright，跑浏览器回归
```

`pip` 需要 25.1 及以上以支持 PEP 735 依赖组。没有安装 Blender、FFmpeg 或中文字体时，相关构建与测试无法执行；请先按 README 配置。

## 工作方式

- 从最新 `master` 拉出短生命周期分支；多人或多个代理同时修改 `engine/` 时，按 README「并发」一节用 `git worktree` 各开独立目录，完成后合回 `master`。
- 改动尽量小而聚焦，一个 Pull Request 只做一件事；不要顺手格式化无关文件或改变既有换行符（例如 `engine/page.py` 使用 CRLF）。
- 不要提交 `build/`、`releases/`、`archive/`、`__pycache__/`、`.venv/`、生成的视频/图片或 Blender 备份文件，它们已被 `.gitignore` 忽略或应当只在本地保留。
- 提交信息用简洁的英文或中文说明「改了什么、为什么」；不要把未验证的推断写成结论。

## 测试要求

默认离线回归入口是：

```bash
python run_tests.py
```

它会依次运行单元测试、性能契约、编辑/构建/打包/分享与原生重放等套件。按改动范围追加：

- 改了跟练页或浏览器交互：`python run_tests.py --browser`，或单独运行 `test_viewer_keyboard.py`、`test_focus.py`、`test_practice.py`、`test_transfer.py`。
- 改了课程、导出或引擎的几何行为：运行对应测试，必要时运行 `python run_tests.py --full`（完整构建 cup/chair/desk/bow，较慢）。课程变更后同步核对 `test_lessons.py` 中的预期步数、暂停点与对象数。
- 改了渲染、`gpu.py`、`film.py`、`cut.py` 等热路径：运行 `python test_perf_contract.py` 与 `python perf_probe.py`。

### 性能改动的规则

- 先量后改：先用 `python perf_probe.py` 或阶段耗时确认瓶颈，再修改。
- **禁止通过减少帧数、降低正式画质、删减教学效果来冒充架构优化。**
- `perf/contracts.json` 的 L0 操作次数是最优先的确定性门禁；不要为了通过而抬高 ceiling。确需调整契约或基线时，在同一个 PR 里说明原因并更新 `perf/baseline.json`。
- 新增绘制、上传、字体、快照或历史扫描路径时，补上 `engine/perf.py` 计数，并让哨兵（含故障注入）能覆盖它。
- L1 斜率与墙钟受共享机器负载影响，只作参考；判断回归以确定性操作次数为主。

### 视觉与数据基线

渲染或查看器画面改动可能与固定帧号/逐字节像素基线冲突。若画面变化是有意的，请在同一 PR 中重新生成相关基线并明确说明差异；不要静默修改基线或放宽断言。与画面无关的重构应保持像素输出一致（可用 `cut.shot` / `cut.hero` 对同一组帧做改前改后哈希比对）。

## 修改课程

- 课程放在 `courses/<id>/<id>.json`，目录名、文件名使用小写英文字母、数字与短横线。
- 优先复用已有命令与几何检查；需要新 DSL 指令或修改建模引擎时，先在 Issue 或 PR 中说明为什么现有能力不足。
- 用 `python studio.py preview <id>` 或 `python studio.py frames <id> --frame ...` 检查局部画面；需要完整成片时再 `build`，交付用 `pack` 生成正式版本。
- 依靠 `expect`（步骤级与章节级）验证几何结果，不要只靠标题、选中数量或肉眼截图判断正确。
- 多章节/多步骤课程改动后，核对暂停点、步骤数与原生重放测试。

## 文档与界面文本

- 文档以中文为主，命令、路径、环境变量与代码标识符保持原样，方便直接复制执行。
- 新功能或行为变化要同步更新 README、`docs/` 或 [.agents/skills/motion-studio-course/SKILL.md](.agents/skills/motion-studio-course/SKILL.md) 中受影响的说明。
- 面向学员的提示语保持具体、可操作，并与实际按键、鼠标动作一致。

## 提交 Pull Request

在 PR 描述中写清楚：

1. 改了什么、解决什么问题；
2. 实际运行过的测试命令与结果（未运行或失败的项要注明）；
3. 是否改变画面、性能或课程步骤，以及如何验证；
4. 仍未验证的平台、环境或已知风险。

维护者可能要求拆分改动、补充测试或更新文档。代码贡献按本仓库的 [MIT 许可证](LICENSE) 授权；课程、独立文档与素材的授权范围见 [许可范围](LICENSE-SCOPE.md)。