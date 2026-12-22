# 贡献指南 / Contributing

这是个还很年轻的小项目，没什么大厂流程。无论你是来修错字、提课程想法，还是想动渲染和引擎，都欢迎；不用有压力。

只有两条小底线：对人友善（见[行为准则](CODE_OF_CONDUCT.md)）；安全漏洞别公开发（见[安全策略](SECURITY.md) 私下说）。

## 先逛逛

- [README.md](../README.md)：项目在做什么、构建与打包命令、课程 JSON 语法、查看器操作，以及按角色整理的文档入口。
- [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)：各层管什么，以及改动后先验证哪一层。
- [docs/PERFORMANCE.md](../docs/PERFORMANCE.md)：性能哨兵、L0 操作次数契约与 L1 探针。
- [docs/CLOUD_DEV.md](../docs/CLOUD_DEV.md)：Linux 云主机的依赖位置和复现环境。
- [docs/SOURCES.md](../docs/SOURCES.md)：现有素材的可核对出处与待确认的授权范围。
- [MODELING.md](../docs/MODELING.md)：建模命令与 Blender 操作怎么对应。
- 写课或改课前，可以看看 [.agents/skills/motion-studio-course/SKILL.md](../.agents/skills/motion-studio-course/SKILL.md)。

## 把环境跑起来

需要 Python 3.12+、Blender 5.2、FFmpeg、Node.js（生成跟练页）、中文字体和 OpenGL 3.3；Windows、macOS、无窗口 Linux 都行。依赖版本和找不到程序时怎么指定，统一见 README 的[构建与打包课程](../README.md#构建与打包课程)；云主机的固定环境见 [docs/CLOUD_DEV.md](../docs/CLOUD_DEV.md)。

```bash
python -m pip install --group runtime   # 运行、构建与打包课程
python -m pip install --group dev       # 额外装 Playwright，跑浏览器回归
```

`pip` 需要 25.1+（PEP 735 依赖组）。少了 Blender、FFmpeg 或中文字体时，相关构建会跑不起来，先按 README 配好即可。

## 怎么改比较顺

- 从最新 `master` 拉个短分支就好；如果几个人（或几个 AI）同时在改 `engine/`，按 README「并发」一节用 `git worktree` 各开一个目录，最后合回 `master`。
- 一次 PR 做一件事，小而清楚最好；别顺手格式化无关文件，也别改动既有换行符（比如 `engine/page.py` 是 CRLF）。
- `build/`、`releases/`、`archive/`、`__pycache__/`、`.venv/`、生成的视频/图片和 `.blend1` 不用提交，本地留着就行。
- 提交信息说清楚「改了什么、为什么」即可；没验证过的事别写成结论。

## 测试

默认完整核心回归由集成节点在固定候选提交上执行（不要求每个并行任务重复运行）：

```bash
python run_tests.py
```

CI 在 `pull_request` 和推送到 `master` 时跑轻量快速门禁 `python run_tests.py --fast`（只运行纯 Python 单元测试，不需要 Blender；文档与静态站细节保留为本地审计）；CI 的 Ubuntu runner 会安装 `fonts-noto-cjk` 以覆盖字体测试，本地最小化 Linux 环境缺少中文字体时，对应字体用例会跳过，可安装该包或设置 `MOTION_STUDIO_FONT` 后复跑。本地完整回归仍用 `python run_tests.py`。

默认回归会先跑审计项（`tests/test_docs.py`、`tests/test_perf_contract.py`、`tests.test_perf_verdict`，默认只警告不阻断），再跑核心离线门禁（单元测试、编辑、原生重放、蝴蝶结意图、课程构建，任一失败即停），最后提示未启用的按需套件。各脚本覆盖什么见 README 的[回归测试](../README.md#回归测试)。按你改的地方再补：

- 只改文档或文档链接：跑 `python tests/test_docs.py`（约 1.3 s；在 `run_tests.py` 里默认是审计项，加 `--strict-docs` 或 `--strict` 才当硬门禁），会查相对链接、图片、页内锚点、README 入口、入链/孤立文档、历史文档状态标记、`site.json` 公开文档索引与命令参考覆盖；重复内容与超长文档只打印报告。
- 改了跟练页或浏览器交互：`python run_tests.py --browser`，或单独跑 `tests/test_viewer_keyboard.py`、`tests/test_focus.py`、`tests/test_practice.py`、`tests/test_transfer.py`。
- 改了课程、导出或几何行为：跑对应测试，必要时 `python run_tests.py --full`（会完整构建 cup/chair/desk/bow，慢一点）。课程步骤或暂停点变了，记得同步核对 `tests/test_lessons.py` 里的预期步数、暂停点和对象数。
- 改了渲染或 `gpu.py`、`film.py`、`cut.py` 这些热路径：跑 `python tests/test_perf_contract.py` 和 `python perf/perf_probe.py`；想让性能审计在整轮套件里拦住，加 `--strict-perf` 或 `--strict`。
- 改了分享素材或迁移实验：`python run_tests.py --share` / `--research`（都属按需套件，默认不跑）；发布前自检用 `--all`。

### 并行开发：按影响范围验证与收口（试行）

开发期间先用最小相关测试做 TDD，提交前按实际改动及传递依赖选测；不因主线前进就重跑完整回归。测试范围可以缩小，已有断言和发布标准不能放宽。

| 改动 | 开发 / 提交前验证 |
| --- | --- |
| 纯文档 | `python tests/test_docs.py`；影响公开页面、导航、链接或派生内容时再跑 `python tests/test_site_build.py` |
| 静态站 / 页面生成 | docs、site 测试；涉及布局或交互时补真实浏览器对应场景 |
| 纯几何算法 | 开发用 `python run_tests.py --geometry`，提交前 `python run_tests.py --fast`（已包含几何测试，不必重复跑两遍） |
| 几何输出契约、Blender 命令、课程步骤或导出/回放 | fast + 对应真实 Blender 套件、目标课程 preview/原生回放（如 `python tests/test_native_replay.py`）；不能用纯 Python 夹具代替 |
| 渲染、主题、播放器、编码或打包 | fast + 对应视觉/像素、性能契约、浏览器或实际编码/打包测试；按受影响的链路补齐 |
| 共享契约、测试运行器、依赖、工作流或影响不明 | 由集成节点保守扩大验证，必要时默认完整核心门禁 |
| 正式发布 | 对固定源运行 `python run_tests.py --all`，再验收实际目标课程、离线包、回放与分发产物；--all 不是全课程、跨平台或线上部署证明 |

复用现有 `--changed`（按路径域建议套件）与 `--evidence`，不另设运行器。在**已提交、干净的候选 worktree**中执行（将 BASE 换成实际已验基线 SHA，不用推送后已指向候选的 origin/master）：

```sh
BASE=已验证的实际基线SHA
CANDIDATE=$(git rev-parse HEAD)
git status --short                    # 必须无输出（含未跟踪文件）
git merge-base --is-ancestor "$BASE" "$CANDIDATE" # 非祖先则另行核对实际比较范围
git diff --name-status --no-renames "$BASE" "$CANDIDATE"
python run_tests.py --changed "$BASE" --plan
python run_tests.py --changed "$BASE" --strict --keep-going --evidence "/tmp/motion-test-$CANDIDATE-$(date +%s).json"
```

`--plan` 仅列计划，不执行；零路径/零测试不是验收。选测不能与 fast/geometry/all 等 profile 混用。路径域不是传递依赖证明：已纳入未跟踪文件及重命名的旧/新路径，但仍须检查所有实际输入；站点消费的 Markdown、Blender/浏览器/性能实际消费、共享依赖与工作流变化按上表补测。不要用另一候选的比较范围替当前 checkout 盖章；`--changed` 接收单个基线引用，候选由当前 HEAD 决定。证据文件须用新路径（建议在工作树外），`--strict` 让审计失败阻断。前后身份核验失败不能出具干净通过证据；边界快照无法察觉中途改后还原、被忽略的文件或外部环境变化，仍需隔离和记录实际输入。

**证据与合入：**

1. 各任务在独立 worktree/分支上冻结候选提交，记录被测 SHA、测试命令和结果、环境（依赖/Blender/GL/字体等适用项）、夹具/输入与产物摘要或日志。记录未运行的测试；未提交的改动不能冒充已测试 SHA。
2. 合入前 fetch 并在隔离分支整合；对比原被测候选与整合后的候选树（`git diff --name-status <tested-sha> <candidate-sha>`），不仅检查新进主线的提交标题或本任务文件。代码、传递依赖、测试/夹具、配置、工具版本及实际输入均未改变时，已有**该范围**证据可复用；相关变化只重测受影响范围。不确定、冲突或共享契约变化则扩大验证。复用不等于新 SHA 全量通过，也不能替代正式构建身份、回执或已发布产物的验收。
3. 独立任务最多两次正常合入尝试（建议 15 分钟内），遇到持续相关变更时保留已验证的候选分支或普通 PR，由单一集成者约定短暂收口窗口；不要无限追赶 HEAD、强推或跳过失败门禁。完整核心回归由集成者对固定合成候选负责；合入后核对实际主线 SHA 和远端 CI。正式发布仍走完整门禁，不将开发期间的局部/草稿证据冒充发布证据。
4. 报告分别列实际跑通、经差异核对复用、未跑/失败的测试和 CI 状态；`--fast` 或 Pages 成功不代表 Blender/视频/离线包通过，取消的 CI 不是通过也不是测试失败。性能/截图实验只有在实际输入和依赖相同才复用。

先试行三个开发周期，记录重复验证发生次数与耗时；如仍频繁阻塞，再考虑固定 SHA 的独立重门禁或更细的自动选测。不新增测试调度平台，不把长套件接入会被下一次推送取消的快速 CI。

### 性能改动的小规矩

- 先量再改：先用 `python perf/perf_probe.py` 或阶段耗时看看瓶颈在哪。
- **别靠减少帧数、降低正式画质、删教学效果来「优化」**。
- `perf/contracts.json` 的 L0 操作次数是性能改动的首要门禁（默认审计项，改渲染时用 `--strict-perf` 或 `--strict` 拦整轮）；别为了过测试偷偷抬高 ceiling。确实要调契约或基线，同一个 PR 里说明原因并更新 `perf/baseline.json`。
- 新增绘制、上传、字体、快照或历史扫描路径时，记得在 `engine/perf.py` 补计数，并让哨兵（含故障注入）覆盖到。
- L1 斜率和墙钟会受机器负载影响，当参考就好；判断回归主要看确定性操作次数。

### 画面基线

改渲染或查看器画面时，可能会撞上固定帧号/逐字节像素基线。如果画面变化本来就是你想要的，同一个 PR 里重新生成相关基线并写清楚差异；别静默改基线或放宽断言。和画面无关的重构应该保持像素不变（可以拿 `cut.shot` / `cut.hero` 对同一组帧做改前改后哈希对照）。

## 写课 / 改课

- 课程放在 `courses/<id>/<id>.json`，目录名和文件名用小写英文字母、数字、短横线。
- 先看看已有命令够不够用；确实需要新 DSL 指令或改建模引擎时，在 Issue 或 PR 里说一句为什么现有能力不够。
- 看局部画面用 `python studio.py preview <id>` 或 `python studio.py frames <id> --frame ...`；要完整成片再 `build`，对外交付用 `pack`。
- 几何对不对靠 `expect`（步骤级和章节级）验证，别只看标题、选中数量或截图「看起来差不多」。
- 课程有多个章节/步骤改动后，顺手核对暂停点、步骤数和原生重放测试。

## 文案和界面提示

- 文档主要是中文，命令、路径、环境变量和代码标识符保持原样，方便直接复制。
- 新功能或行为变化，记得同步更新 README、`docs/` 或 [.agents/skills/motion-studio-course/SKILL.md](../.agents/skills/motion-studio-course/SKILL.md) 里受影响的说明。
- 新增或移动文档时，顺手更新 README 的“按角色找文档”入口，并在 `docs/` 专题文档标题后留一行链回 README 的顶栏导航；改完跑一下 `python tests/test_docs.py` 查链接和锚点。
- 给学员看的提示语尽量具体、能照着做，和实际按键、鼠标动作对得上。

## 提 PR 时写这些就够了

1. 改了什么、想解决什么；
2. 实际跑过哪些测试、结果怎样（没跑或失败的也如实写）；
3. 有没有改画面、性能或课程步骤，怎么验证的；
4. 还有哪些平台/环境没验证，或已知的小风险。

维护者可能请你拆小一点、补个测试或补句文档，都不算刁难。代码贡献按本仓库的 [MIT 许可证](../LICENSE) 授权；课程、独立文档和素材的授权范围见[许可范围](../docs/LICENSE-SCOPE.md)。提交文档或课程内容时，默认沿用该文件原有的权利声明；想保留别的授权，在 PR 里说一声就行。用第三方素材前，先按[素材出处](../docs/SOURCES.md)记下来源、确认能不能再分发。个人维护，回复可能慢一点，见谅。

---

## English

Motion Studio is a small, young project — no corporate process here. Typos, course ideas, renderer or engine fixes are all welcome, no pressure.

Two small ground rules: be kind (see [Code of Conduct](CODE_OF_CONDUCT.md)), and report security issues privately (see [Security](SECURITY.md)).

**Setup.** You need Python 3.12+, Blender 5.2, FFmpeg, Node.js, Chinese fonts and OpenGL 3.3 (Windows, macOS and headless Linux work). Then:

```bash
python -m pip install --group runtime   # build and pack courses
python -m pip install --group dev       # plus Playwright for browser tests
```

**Working style.** Branch off latest `master`; when several people or agents touch `engine/`, use `git worktree` (see README “并发”). Keep PRs small and focused; don't reformat unrelated files or change existing line endings (`engine/page.py` uses CRLF). Don't commit `build/`, `releases/`, `archive/`, generated media or `__pycache__/`. Say what changed and why in commits; don't present guesses as verified facts.

**Tests.** Use focused tests first and the scope-based workflow above; `python run_tests.py --fast` includes the geometry proof tests, and the integration owner runs the default full core gate on a pinned candidate. Record actual test SHA, inputs, environment and results. Reuse scoped evidence only when its dependency closure is unchanged; retry integration at most twice, then hand off a verified branch/PR without force-pushing. Fast CI and Pages are not native Blender or release-artifact verification. `python run_tests.py`: core offline gates are blocking, while audits (docs links, performance contracts) only warn unless you pass `--strict` (or `--strict-docs` / `--strict-perf`). Opt-in suites: `--browser` for viewer/keyboard changes, `--full` for full course builds, `--share` for share assets, `--research` for the bow transfer benchmark; `--all` enables everything with strict audits for releases. For render hot paths (`gpu.py`, `film.py`, `cut.py`), run `python tests/test_perf_contract.py` and `python perf/perf_probe.py`. Measure first, never fake performance wins by cutting frames, quality or teaching content, and don't raise contract ceilings without explaining why in the same PR. Intentional visual changes should update locked baselines in the same PR; refactors should keep pixels identical.

**Courses.** Put lessons in `courses/<id>/<id>.json`, check frames with `python studio.py preview <id>` or `frames`, verify geometry with step/chapter `expect` assertions, and use `build`/`pack` when you need a full release. Read the course skill before writing or revising one.

**PRs.** Tell us what changed, which tests you actually ran, whether visuals/performance/steps changed, and what remains unverified. Code contributions are licensed under [MIT](../LICENSE); course content, standalone docs and assets are outside that grant — see [license scope](../docs/LICENSE-SCOPE.md). Doc and course contributions keep the file's existing rights notice unless you say otherwise in the PR; record third-party sources in [docs/SOURCES.md](../docs/SOURCES.md) before reusing them. Replies may be slow: this is a one-person project.