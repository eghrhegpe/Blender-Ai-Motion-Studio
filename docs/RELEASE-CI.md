# 线上构建与发布（自托管 runner）

[项目首页](../README.md) · [静态站](SITE.md) · [云主机交接](CLOUD_DEV.md) · [构建与打包课程](../README.md#构建与打包课程) · [课程节奏](COURSE-PACING.md)

仓库里只有可复现的课程源码；`releases/` 下的成片、离线 ZIP 与回执不入 Git。线上自动构建由两块拼成：

| 层 | 位置 | 做什么 |
| --- | --- | --- |
| 静态站（GitHub 托管 runner） | `.github/workflows/pages.yml` + `site.json` + `scripts/site_build.py` | 每次推 master 从仓库源派生 `_site/` 并部署 Pages，秒级、只读标准库 |
| 课程成片（自托管 runner） | `.github/workflows/course-release.yml` + `scripts/releases_index.py` + `releases.index.json` | 手动选课程与版本，在已装 Blender/FFmpeg/字体的云主机上 build → pack → 发 GitHub Release → 回写发布清单 |

Pages 工作流本身不跑 Blender：托管 runner 没有 Blender 与 OpenGL 渲染栈，成片构建很重。成片由自托管 runner 产出并挂到 GitHub Release，静态站再从提交进仓库的 `releases.index.json` 读出下载链接展示到课程页。

## 一条发布链路

1. 在 GitHub Actions 页面选 **Course release (self-hosted)** → Run workflow，填 `course`（如 `goblet`）、`version`（新版本号，如 `V1` 或 `V2.1`，不能与已有版本重复）、`share`（`none` / `all` / `gif` / `vertical`）。
2. 工作流先校验参数并运行 `python scripts/release_check.py <course>`，在日志里打印当前源码是否与已有回执一致（见下文“不重建判据”）。
3. `python studio.py build <course>`（需要时加 `--share`），再 `python studio.py pack <course> --version <版本> --dest releases`。pack 会核对回执里的 `course_sha256` / `engine` / `pipeline_sha256` 与当前源码，不一致直接拒绝打包。
4. `gh release create course-<course>-<version>`：把 `releases/<course>-<version>/` 顶层文件（`index.html`、`lesson.mp4`、`silent.mp4`、`cover.jpg`、`model.blend`、`replay.py`、`replay.json`、`build-inputs.json`、`SHA256SUMS.txt`、`<course>-<version>-offline.zip`）挂成 Release 资产。
5. `python scripts/releases_index.py add --course <id> --version <版本> --repo <owner/repo> --folder releases/<id>-<版本>` 读取打包目录与回执，把条目写进 `releases.index.json` 并提交。推送失败时用 **fetch → `reset --hard origin/master` → 重新 `add --replace` → commit → push** 重试最多 5 次：清单是派生数据，永远不需要人工解冲突。
6. 清单推上 master 后 Pages 自动重建；`scripts/site_build.py` 读取 `site.json` 的 `releases_index`，在课程页“发布包”里列出“线上发布”的版本与下载链接。

## 发布清单 `releases.index.json`

提交在仓库根目录，`site.json` 用 `"releases_index": "releases.index.json"` 声明它。

```json
{
  "schema": 1,
  "releases": [
    {
      "course": "goblet",
      "version": "V1",
      "tag": "course-goblet-V1",
      "release_url": "https://github.com/<owner>/<repo>/releases/tag/course-goblet-V1",
      "receipt": true,
      "inputs": {"course_sha256": "…", "engine": {"page.py": "…"}, "pipeline_sha256": "…"},
      "files": {"goblet-V1-offline.zip": "https://github.com/<owner>/<repo>/releases/download/course-goblet-V1/goblet-V1-offline.zip"}
    }
  ]
}
```

| 字段 | 含义 |
| --- | --- |
| `course` / `version` | 课程 id 与版本（`V` 开头）；同一个 `(course, version)` 只允许一条 |
| `tag` / `release_url` | 固定命名 `course-<course>-<version>`；`scripts/releases_index.py` 生成并校验 |
| `receipt` | 打包时是否带有效 `build-inputs.json`；课程页据此显示“附构建回执” |
| `inputs` | 打包回执里的输入身份，供 `scripts/release_check.py` 判断是否可复用 |
| `files` | 资产文件名 → 下载 URL；名字必须是 Release 顶层文件，URL 必须是同 tag 的 `releases/download` 前缀 |

站点侧的边界：清单**声明了但文件不存在**视为“尚无线上发布”；清单**损坏、字段不合法或指向不存在的课程**时 `site_build.py` 直接报错（不让链接静默丢失）。`--no-releases` 只忽略本机 `releases/` 目录，线上清单照常显示，所以 Pages 上的课程页也能直接下载。

## 不重建判据：`scripts/release_check.py`

回执 `build-inputs.json` 已经记录了输入身份；`release_check.py` 只读地把它和当前工作树对比，规则与 `studio.py` 完全一致：

| 身份字段 | 来源 |
| --- | --- |
| `course_sha256` | `courses/<id>/<id>.json` |
| `engine` | `engine/` 下每个文件的 SHA-256（跳过 `__pycache__` 与 `*.pyc`） |
| `pipeline_sha256` | `studio.py` |

```sh
python scripts/release_check.py                 # 全部课程
python scripts/release_check.py goblet chair    # 指定课程
python scripts/release_check.py --json goblet   # 机器可读
python scripts/release_check.py --strict        # 有任何课程没有可复用项时退出码 1
```

每门课程会检查三类候选，并逐项列出差异（课程源 / `studio.py` / engine 新增、删除、修改的文件）：

- `本地构建 build/`：`build/<id>/output/<id>/build-inputs.json`
- `本机发布 releases/`：`releases/<id>-V*/build-inputs.json`
- `线上清单 releases.index.json`：已发布的条目

判读方式：只要有候选显示“一致（无需重建，可直接复用）”，当前源码就已有对应产物；显示“不一致（…）”时看差异文件——只改文档或其它课程不会出现在这里，出现什么才说明什么输入真的变了。`--strict` 适合放进脚本：没有可复用产物就返回 1。

## 合并冲突时怎么不反复重建

症状：解决冲突 / rebase 后，AI 看到“源码改了”就重新 build；与此同时上游继续优化，构建追着移动的 master 跑，永远追不完。约定如下：

1. **冲突解决只处理文本，先完成 rebase 与提交，不顺手触发构建。** 构建的输入是一棵确定的树，不是“正在变化的 origin/master”。
2. **rebase 完成后先跑 `python scripts/release_check.py <课程>`。** 它不启动 Blender、不写任何文件：一致就直接复用已有回执/发布；不一致就按列出的差异文件判断是否需要重出片（例如只有 `studio.py` 或某个 engine 文件真的变了）。
3. **不追移动的上游。** 需要发布时，在发版那一刻用 workflow_dispatch 构建固定提交；`studio.py pack` 会拒绝过期回执，避免把旧产物贴上新版本号。上游之后继续前进属于下一版（新版本号）的事。
4. **发版与合成分离。** 版本化目录 `releases/<id>-V<n>/` 与 Release tag `course-<id>-V<n>` 都不可覆盖；输入变了就发新版本，不改写旧版本。
5. **并发串行化。** 同一课程的工作流用 `concurrency: course-release-<course>` 排队；`releases.index.json` 的提交用“reset 到 origin/master + 重新生成 + 推送重试”，并发注册不会产生合并冲突。同一课程本机构建另有 `build/<id>/.lock` 文件锁。
6. **门禁分级。** `.github/workflows/ci.yml` 在 PR 和推送 `master` 时自动跑 `python run_tests.py --fast`：文档、静态站契约与纯 Python 单元测试（含布局、发布清单、只读检查），约 20–30 秒、不需要 Blender/浏览器/性能探针；新增纯 Python 检查放进 `run_tests.py` 的 `unit tests` 即可继承，不另写一份列表。重的 Blender/浏览器套件保留在本地完整回归与发版节点；Pages 工作流仍保留自己的秒级结构检查后再部署。

## 自托管 runner 一次性准备

在已装好 Blender 的云主机上（环境要求见 [CLOUD_DEV.md](CLOUD_DEV.md)）：

1. 仓库 Settings → Actions → Runners → New self-hosted runner（Linux），按页面给出的命令在云主机解压并 `./config.sh --url https://github.com/<owner>/<repo> --token <TOKEN> --labels self-hosted,linux --name motion-studio`。
2. 确认 runner 服务的 `PATH` 里有 `python3`（3.12+）、`blender`、`ffmpeg`、`node`、`gh`，并能用 `MOTION_STUDIO_BLENDER` 指定 Blender 路径；系统需有中文字体（如 Noto Sans CJK SC）。runner 以服务方式运行时未必继承登录 shell 的 `PATH`，用 `sudo ./svc.sh install` 后以 `./run.sh` 前台试跑一次最稳。
3. `gh` 由工作流注入的 `GH_TOKEN` 认证，无需额外登录；工作流声明 `permissions: contents: write`。
4. 持久化与清理：`actions/checkout` 默认 `clean` 会清掉工作区未跟踪文件（包括 `build/`、`releases/`），每次发布是从源码重新构建的冷启动；耗时课程（如 44 步课程约 4~5 分钟）请给足 `timeout-minutes: 180`。

## 权限、失败与边界

- 如果 master 开了分支保护、禁止 `github-actions[bot]` 直接推送，清单提交会被拒；处理方式是在保护规则里放行该机器人，或把“注册清单”一步改为开 PR。
- 资产已经上传但清单推送 5 次仍失败：重跑工作流会因 Release 已存在而报错；此时在本地 `python scripts/releases_index.py add` 提交清单即可（或删掉该 Release 重跑）。
- GitHub Release 单文件上限 2GB；`releases/` 整目录不进 Git。分享素材的 `share/` 子目录内容打进离线 ZIP，不单独挂为 Release 顶层资产。
- 站点保持无脚本、无外部资源加载：下载链接只是普通 `<a href>` 指向 GitHub 的 Release 资产。