# 线上构建与发布

[项目首页](../README.md) · [静态站](SITE.md) · [云主机交接](CLOUD_DEV.md) · [构建与打包课程](../README.md#构建与打包课程) · [课程节奏](COURSE-PACING.md)

Blender 跟练课的源码入 Git，`releases/` 下的成片、离线 ZIP 与回执不入 Git；程序化课程和原生作品画廊另有实际源与资产登记路径，见下文。本页是 Runner、工作流、缓存键、发布清单生产、资产传递/回源、BuildID/断点恢复与发布判据的唯一详细说明属主；镜像三态的页面表现与生成契约见 [SITE.md](SITE.md)，教学门户的设计基线见 [LEARNING-SITE.md](LEARNING-SITE.md)。下面先介绍 Blender 正式跟练课程的线上自动构建（其他作品类型见下一节）：

| 层 | 位置 | 做什么 |
| --- | --- | --- |
| 静态站（GitHub 托管 runner） | `.github/workflows/pages.yml` + `site.json` + `scripts/site_build.py` | 每次推 master 从仓库源派生 `_site/` 并部署 Pages，秒级、只读标准库 |
| 课程成片（GitHub 托管 runner，现装工具链） | `.github/workflows/course-release.yml` + `scripts/course_tag.py` + `scripts/build_identity.py` + `scripts/releases_index.py` | 推送 `course-<课程>-V<版本>` Tag 或手动指定课程/版本，在 `ubuntu-24.04` 上安装 Blender 5.2.5/FFmpeg/字体/Xvfb 后校验 Tag → 计算 BuildID → build → pack → 发 GitHub Release → 回写发布清单 |

Pages 工作流本身不跑 Blender，保持无渲染静态构建（全量 11 门含 split 派生本机约 11s）；成片构建由独立的 `course-release.yml` 作业在 GitHub 托管 `ubuntu-24.04` runner 上临时安装 Blender 5.2.5、FFmpeg、CJK 字体与 Xvfb（llvmpipe 软件渲染）完成，产物挂到 GitHub Release。静态站再从提交进仓库的 `releases.index.json` 读出下载链接展示到课程页，并在构建时从 Release 拉取通过 SHA-256 校验的跟练资产镜像到 Pages（失败则显式降级）。

## 作品制作与发布规范

**统一证据和制作习惯，不强行统一执行器、渲染器和播放器。** 建模时先产生可编辑工程，再预览，最后发布。不应为每轮改一个参数都重渲完整视频。

### 输入、回放与验收

1. 保留同一构建的可编辑原生工程（Blender 的 `.blend`、Arachne 的 `.arcd`）、原始建模源码及所需依赖、能获得的真实操作日志、执行环境版本和最终工程哈希；保留原始文件，不以新构建覆盖历史证据。课程内的 README/报告应由本课 `DOCS.md` 三列表登记，见[课程文档](../courses/README.md)。
2. 日常创作只渲必要的关键帧或连续小段用于看形、取景和验证变更；正式发布按明确覆盖范围生成完整时间轴及影片，记录帧数、时长、采样点与 SHA-256。视频若只采样部分事件，标明覆盖量；不把零件数、事务数、拍摄镜头数、教学步骤数或编码帧数当成同一指标。
3. 每次正式出片由固定版本的源码、日志/时间轴、项目与渲染环境绑定。同一作品的横竖屏、短片与全片应复用原始几何证据；若时间轴或覆盖范围不同，分别保存对应回执。记录运行时间、验证条件和未核验边界。源工程本身不一定保存原始全局操作顺序、键鼠、选区、相机及材料变化；从最终工程恢复前缀或依结构重建的阶段应标注实际来源。
4. 发布前检查源码可复现、原生项目能打开、实际视频与采样状态对应，测试关键位置（起、中、末，含跨章节）和窄屏阅读；失败先收口，不发布伪造的 GUI 快捷键或未核验全片。当前程序化契约校验脚本、事件、时间轴和主视频，**尚未自动校验 ARCD、运行时版本或全部辅助文件**；这些事实须随课程复现说明、工程包及校验记录保存，不要声称已全部机器验证。
5. 制作流程可以不同，但正式公开产物只通过 GitHub Release 发布，统一登记到 `releases.index.json`。旧传递分支只保留历史，不是网页回源：

| 类型 | 源和发布路径 | 门禁与边界 |
| --- | --- | --- |
| Blender DSL 跟练 | `courses/<id>/<id>.json` → `studio.py check/build/pack` → `course-release.yml` → `releases.index.json` | 使用 BuildID 和正式发布回执；有跟练页 |
| 程序化源码同步课程 | `tools/import_build_film.py` 导入真实事件+时间轴+原始脚本 → `tools/build_procedural_player.py` → 已验证 GitHub Release → `releases.index.json` 的 typed `artifacts` 记录 | `engine/procedural_contract.py` 与 `studio.py check <id>`；不进入 Blender DSL 编译/批量发布矩阵；当前需要在外部实际完成建模和成片，不是 Pages 自动生产视频 |
| Arachne 作品画廊 | `docs/media/arachne/catalog.json` 登记原始工程/媒体；`arachne-full-release.yml` 全片、`arachne-publish-existing.yml` 验收既有成片 | 已核验全片绑定源码提交、原始 archive/source/tutorial ZIP、视频哈希及覆盖步数，通过 `scripts/arachne_release_index.py` 与 `releases.index.json` 的 `arachne_full` 切片登记 |

程序化课程示例（已有源目录及实测同源 MP4）：

```sh
python studio.py check n28-native-sailor
python tools/build_procedural_player.py --course courses/n28-native-sailor/n28-native-sailor.json --mp4 /path/to/verified/lesson.mp4 --out /path/to/new-player
# 先把已验证产物上传到该课唯一 Release（固定 tag、不可覆盖旧版本）。
python scripts/migrate_artifact_releases.py register-release --entry /path/to/verified-release-entry.json
```

最后一条先校验实际公开 Release 的 SHA-256、影片与课程源绑定及封面像素，才更新唯一清单。已有同版本禁止覆盖；新版本使用新 tag。之后提交清单并通过 Pages 和实际网页验收。旧 `ci-artifacts` 只可作为迁移传递或历史证据。

程序化课程的成片也可以挂在 GitHub Release 上，由 Pages 构建按写死的 tag 取回并逐个校验 SHA-256，而不是把 MP4 提交进仓库（`quarry-procedural` 即此形态）：

```json
{
  "course": "quarry-procedural",
  "version": "V1",
  "source": {"kind": "github-release", "repo": "eghrhegpe/Blender-Ai-Motion-Studio",
             "tag": "course-quarry-procedural-V1"},
  "assets": {"index.html": {"sha256": "4216…2ee", "size": 253008},
             "lesson.mp4": {"sha256": "7d87…e8f", "size": 1860423}},
  "viewer": {"html": "index.html", "video": "lesson.mp4"}
}
```

程序化课程可以再声明一个可选的 `viewer.geometry`：同一批渲染帧重编码出的"无面板"成片（本仓库为 `lesson-geometry.mp4`，1080×1080），网页默认播它，源码由页面面板负责；`viewer.video` 仍是绑定证据的完整片，切换按钮在两版之间换 src 并保留播放头。声明了 `geometry` 却没取到通过校验的字节时，站点构建直接失败，不会悄悄退回带面板的那版。

`source.tag` 必须等于 `course-<课程>-<版本>`，`latest`、分支名、别的课程的 tag 一律拒绝；下载 4xx 视为资产缺失，字节不符则丢弃并记为 mismatch。Pages 工作流的 `verify --strict-release` 只对 release 来源的条目判死：成片缺失或摘要不符时构建失败，不会上线一个没有视频的课程页。上述 V1 是已发布示例的输入布局，重新出片应提升版本并按新证据登记，不覆盖旧版本。仓库只登记实际可获取的资产。

Arachne 画廊日常可用 `python scripts/arachne_preview.py --scene n19 --plan` 查源与覆盖而不渲染；`--sample` 按有界连续区间显式渲染到新的临时目录。云端 **Arachne native V8 full lesson** 工作流默认 `mode=smoke`、`publish=false`；完整片需要手动指定 `mode=full` 和一个 `format`，不自动在每次改建模源码时全量渲染。已有成功全片可用 **Publish existing verified Arachne full lesson** 按 run_id、scene、format 进行校验和登记，无需重复渲染；不自动发布另一方向或其他场景。这条链目前支持已登记画廊项目，不能直接作为新程序化课程自动出片工具。

## Tag 驱动的正式课程发布（Commit-driven Course Release）

Blender DSL 课程正式发布继续复用现有 `course-release.yml`，不新建第二套构建流水线。已确认的设计方向：

| 决策 | 采用方案 |
| --- | --- |
| 什么信号触发正式构建 | 推送课程 Release Tag：`course-<course>-V<version>`（如 `course-goblet-V3`、`course-tshirt-d-V2.1`）；`workflow_dispatch` 仅保留作调试与补救入口 |
| 自动构建哪些课程 | 所有被显式打 Tag 的课程；首轮实验只对 Goblet 打 Tag，验证后再扩展 Bow 与 T-shirt D |
| 正式构建成功后更新哪些出口 | Pages 在线跟练与 GitHub Release 归档同时更新；两条出口独立，Release 失败不撤下已由 Pages 资产清单发布的在线课程 |
| 是否需要人工批准 | 由受保护 Tag 的创建权限控制发布意图，Tag 推送后自动执行，不额外加 Environment 人工审批 |

Tag 只是**发布意图**：它指向的提交 SHA 才是源码身份；`BuildID`（课程源 + 引擎 + Blender/FFmpeg 版本 + 字体 + 主题 + 配置）是产物身份；`course-<course>-V<version>` 是正式版本号。

Tag 校验规则（`scripts/course_tag.py`，只读、不创建或移动 Tag）：

- 严格匹配 `^course-(?P<course>[a-z0-9][a-z0-9-]*)-(?P<version>V[0-9]+(?:\.[0-9]+)*)$`；拒绝 `course-goblet-latest`、`course-goblet-V3-test`、`course--V1` 等。
- Tag 指向的提交必须包含 `courses/<course>/<course>.json`，且位于 `origin/master` 历史中；默认要求 annotated Tag（`git tag -a`）。
- 现有 Release 同名不可覆盖；源提交与 BuildID 完全一致时按幂等成功处理，不一致则拒绝并要求提升版本号。
- 同一课程用 `concurrency: course-release-<course>` 串行；`releases.index.json` 继续用 reset + 重新登记 + 推送重试。
- 发布状态机：`DETECTED → VALIDATED → BUILDING → VERIFIED → PUBLISHED → REGISTERED`，失败记录阶段；上传失败重试上传不重跑 Blender，登记失败只重试登记。

实施分三个阶段推进：

1. **Phase 1（已完成）**：`scripts/course_tag.py` 解析与校验 Tag，`tests/test_course_tag.py` 覆盖合法/非法格式、课程源缺失、非 master 提交与 annotated Tag 要求；已纳入 `run_tests.py --fast`。
2. **Phase 2（代码已接入；Goblet V3 已按此流程发布并登记）**：`course-release.yml` 增加 `push.tags: ["course-*-V*"]`，由 `prepare` 作业校验 Tag 并解析课程/版本/源提交，`release` 作业按课程串行（`course-release-<course>`）；接入 `scripts/build_identity.py` 生成并写入 `build-inputs.json` 的 `build_identity`（源提交、课程源哈希、引擎文件哈希、`studio.py` 哈希、Blender/FFmpeg 版本、字体哈希、主题指纹、`share` 配置与 `build_id`）。`checkout` 使用 `clean: false` 只用于兼容作业工作区内可能残留的文件；**托管 runner 每次作业仍是干净机器，`clean: false` 不等于跨运行磁盘复用**。跨运行的构建/打包断点恢复由 BuildID 与 Actions Cache 实现（见下文「托管 runner 构建环境」）。已有同名 Release 时下载其 `build-inputs.json` 对比 BuildID 与源提交，一致则跳过构建直接补登记，不一致则拒绝覆盖；本地 pack 经 `SHA256SUMS.txt` 与身份复核后可断点跳过构建/打包。Pages 合并 `releases.index.json` 与 `artifacts.index.json` 时按版本号取新（同版本仍以 Pages 产物为准），因此 Release 登记 V3 后在线跟练自动切到 V3。
3. **Phase 3（待做）**：完成真实 runner 上的失败注入与恢复演练（上传失败、登记失败、重复触发、并发版本），并补齐 Tag 权限规则（Rulesets 限制 `course-*` 创建）与发布运行记录。

## 托管 Runner 构建耗时基准与已落地优化（2026-12-22）

在 GitHub 托管 `ubuntu-24.04`（4 核，llvmpipe 软件渲染）上用临时基准工作流连续实测 Goblet 构建；临时工作流与结果分支已清理，数据保留于此供回归对照。

| 配置 | build wall（含 export/check/page） | render | page | frame_s | pipe_write_s | 备注 |
| --- | --- | --- | --- | --- | --- | --- |
| baseline（同步写编码器） | 52.917s | 47.15s | 1.80s | 36.64s | 8.18s | 同一作业内对比 |
| `MOTION_STUDIO_ENCODER_OVERLAP=1` | 47.205s（−10.8%） | 42.96s | 1.69s | 38.11s | 26.15s | 写管道与渲染重叠，pipe_wait 2.37s；帧循环略慢但总耗时最短 |
| `MOTION_STUDIO_TERMINAL_FRAME=1` | 49.878s | 45.66s | 1.68s | 35.45s | 8.00s | 对 Goblet 收益与噪声同量级，无计数器变化 |
| `LP_NUM_THREADS=2` | 55.771s | 51.54s | 1.70s | 41.32s | 8.00s | 明显变慢，保持默认线程数 |

- 渲染占 build 约 89%，其中 3096 帧固定 GPU 合成/overlay 是主成本；`overlap` 仅隐藏编码写入等待，不改画面，但现有文档只验证过 cup/skirt 逐字节一致，且本轮不同配置间容器哈希也受上游构建非确定性影响，故**不默认开启**，留作后续按课程做等价性验证后的候选开关。
- 工具链准备实测：Blender 缓存命中后安装 0.01s；pip 约 2.2–5.1s；`apt-get update` + 安装约 16–39s（随 Runner 网络波动）。2026-12-22 探针确认：未装 `libegl1/libegl-mesa0` 时 `xvfb-run` 下 moderngl 默认后端也能用 llvmpipe 创建 GL 4.5 上下文（`moderngl` 5.13 不支持 `glx` 后端名），因此 EGL 包不是必需；`apt-get install` 跳过 update 会失败（rc=100），必须保留 update。
- 已落地优化：
  1. `course-release.yml` 工具链安装改为 `dpkg-query` 逐个检查，只安装真正缺失的包（当前托管镜像缺失 `ffmpeg`、`fonts-noto-cjk`），其余已预装包不再进入 apt 事务。
  2. Noto CJK 字体改由 master 作用域的 `warm-course-cache.yml` 从 Ubuntu 包提取到 `~/.cache/motion-studio-fonts` 并缓存（key `fonts-noto-cjk-20220127-v1`）；Tag 运行只读恢复后复制到系统字体目录，保持与 apt 包相同的字体字节与 BuildID 字体哈希，同时跳过字体包下载与解包。
  3. 删除 build 前单独启动 Xvfb 的 GL 自检（约 4.5s），只保留 Python 依赖 import 检查；真正 GL 上下文由 `studio.py build` 验证，失败仍会阻止发布。
- 未采用：`LP_NUM_THREADS=2`（更慢）、预构建容器镜像（需额外维护 GHCR 镜像与权限，当前 apt 剩余开销约 10s 级，暂不划算）。
- **Encoder Overlap 已通过完整课程门槛（2026-12-22）**：三门真实课程 Goblet/Cup/Skirt 冻结快照实验逐帧等价、音频一致、无损乱序/死锁，6 轮平衡交叉计时墙钟收益 2.4–6.0s（3.4%–6.7%，均超过各自 A/A 噪声），已默认开启 `MOTION_STUDIO_ENCODER_OVERLAP=1`，可用 `=0` 回退；详见 [OVERLAP-EXPERIMENT.md](OVERLAP-EXPERIMENT.md) 与归档报告 `docs/evidence/overlap-report-50977686831.json`。

## 一条发布链路

1. 正式发布：在 master 对应提交上创建 annotated Tag 并推送，例如 `git tag -a course-goblet-V3 -m "Release goblet V3" && git push origin course-goblet-V3`；调试/补救也可在 GitHub Actions 页面选 **Course release** → Run workflow，填 `course`、`version`（新版本号，如 `V3` 或 `V3.1`）与 `share`（`none` / `all` / `gif` / `vertical`）。需要发布已验收的历史提交时可填写完整 40 位 `source_commit`（必须仍在 master 历史上）；留空固定为触发时提交。
2. `prepare` 作业用 `scripts/course_tag.py` 校验 Tag 格式、课程源存在、源提交位于 `origin/master` 历史（Tag 事件还要求 annotated Tag）；`release` 作业先计算 BuildID，检查同名 Release 是否已是同一 BuildID/源提交，再判断本地是否有可复用的已验证 build/pack。实际检出已验证的源 SHA；构建验收后、上传前创建同 SHA 的注解 Tag（如缺失），已有 Tag 须核对目标一致，不移动或覆盖；以 `--verify-tag` 发布。
3. `python studio.py build <course>`（需要时加 `--share`），再 `python studio.py pack <course> --version <版本> --dest releases`。pack 会核对回执里的 `course_sha256` / `engine` / `pipeline_sha256` 与当前源码，不一致直接拒绝打包。
4. `gh release create course-<course>-<version>`：把 `releases/<course>-<version>/` 顶层文件（`index.html`、`lesson.mp4`、`silent.mp4`、`cover.jpg`、`model.blend`、`replay.py`、`replay.json`、`build-inputs.json`、`SHA256SUMS.txt`、`<course>-<version>-offline.zip`）挂成 Release 资产。`index.html`、`lesson.mp4`、`cover.jpg` 同时是跟练镜像的 viewer 资产。
5. `python scripts/releases_index.py add --course <id> --version <版本> --repo <owner/repo> --folder releases/<id>-<版本>` 读取打包目录与回执，把条目写进 `releases.index.json` 并提交。推送失败时用 **fetch → `reset --hard origin/master` → 重新 `add --replace` → commit → push** 重试最多 5 次：清单是派生数据，永远不需要人工解冲突。
6. 清单推上 master 后，工作流显式调用 GitHub API 派发 `pages.yml`（`GITHUB_TOKEN` 推送的提交不会触发 `on: push` 工作流，因此不能依赖自动触发）：`play_mirror.py --fetch` 按清单和 `site.json.practice.mirror_budget_mb` 的同一套预算顺序，只把预算内课程在 `release-assets/<tag>/` 中缺失或不符的 viewer 资产从 Release 下载并二次校验（坏文件删除），预算外课程明确跳过下载并在日志中标记；`site_build.py --release-assets release-assets` 生成跟练中心与三态镜像页，并在 `site-manifest.json` 的 `mirror` 段记录每门课状态；开启 `practice.split_viewer` 时再从已校验旧 HTML 派生最新播放器壳 + `lesson.data.js` + 共享 `_viewer/<fingerprint>/`（`split` 段记录指纹与来源，失败自动回退原 monolithic HTML）。

## 发布清单 `releases.index.json`

提交在仓库根目录，`site.json` 用 `"releases_index": "releases.index.json"` 声明它。

```json
{
  "schema": 2,
  "releases": [
    {
      "course": "goblet",
      "version": "V2",
      "tag": "course-goblet-V2",
      "release_url": "https://github.com/<owner>/<repo>/releases/tag/course-goblet-V2",
      "receipt": true,
      "inputs": {"course_sha256": "…", "engine": {"page.py": "…"}, "pipeline_sha256": "…"},
      "files": {
        "index.html": "https://github.com/<owner>/<repo>/releases/download/course-goblet-V2/index.html",
        "lesson.mp4": "https://github.com/<owner>/<repo>/releases/download/course-goblet-V2/lesson.mp4",
        "cover.jpg": "https://github.com/<owner>/<repo>/releases/download/course-goblet-V2/cover.jpg",
        "goblet-V2-offline.zip": "https://github.com/<owner>/<repo>/releases/download/course-goblet-V2/goblet-V2-offline.zip"
      },
      "assets": {
        "index.html": {"sha256": "…", "size": 7573237},
        "lesson.mp4": {"sha256": "…", "size": 11201759},
        "cover.jpg": {"sha256": "…", "size": 143403}
      },
      "viewer": {"html": "index.html", "video": "lesson.mp4", "poster": "cover.jpg"}
    }
  ]
}
```

| 字段 | 含义 |
| --- | --- |
| `schema` | **整数** `2`（不是 1.1）；schema 1 旧清单仍可读，旧 Release 继续可下载，不需要重新出片，但不会镜像成在线跟练 |
| `course` / `version` | 课程 id 与版本（`V` 开头）；同一个 `(course, version)` 只允许一条 |
| `tag` / `release_url` | 固定命名 `course-<course>-<version>`；`scripts/releases_index.py` 生成并校验 |
| `receipt` | 打包时是否带有效 `build-inputs.json`；课程页据此显示“附构建回执” |
| `inputs` | 打包回执里的输入身份，供 `scripts/release_check.py` 判断是否可复用 |
| `files` | 资产文件名 → 下载 URL；名字必须是 Release 顶层文件，URL 必须是同 tag 的 `releases/download` 前缀 |
| `assets` | 与 `files` 一一对应的 `{sha256, size}`；由 `releases_index.py add` 从打包目录计算，是所有镜像/缓存校验的根 |
| `viewer` | 跟练资产指针：`html` 与 `video` 必填，`poster` 可选（有 `cover.jpg` 时自动写入），都必须出现在 `files` 中 |

站点侧的边界：清单**声明了但文件不存在**视为“尚无线上发布”；清单**损坏、字段不合法或指向不存在的课程**时 `site_build.py` 直接报错（不让链接静默丢失）。`--no-releases` 只忽略本机 `releases/` 目录，线上清单照常显示，所以 Pages 上的课程页也能直接下载。

### 历史双出口方案（已退役；仅供迁移记录）

以下是迁移前的历史设计，不是当前操作说明。当前唯一入口为 GitHub Release 与 `releases.index.json`，见文末迁移章节。

```
课程源 / Blender 构建产物
   ├─ 出口 A（在线）：artifacts.index.json → Pages Artifact（_site/practice/<course>/{index.html,lesson.mp4,cover.jpg}）
   └─ 出口 B（归档）：releases.index.json  → GitHub Release（离线 ZIP、模型、回放脚本、正式版本）
```

- `artifacts.index.json`（schema 1）由 `scripts/course_artifacts.py` 校验；条目记录 `source` 与每个 viewer 文件的 `sha256`/`size`。`source.kind` **只接受 `github-release`** 并必须钉住 `course-<course>-<version>`：`git-branch` 会直接被拒绝（`已停用`），避免同一门课在分支和 Release 上各发一次、两份字节各自漂移。
- `pages.yml`：`actions/checkout` 使用 `fetch-depth: 0`（`split_viewer` 按发布回执的 `course_sha256` 在历史中定位旧版课程 JSON）→ 恢复 `release-assets/` 缓存 → `course_artifacts.py stage`（缓存逐个重算 SHA-256，缺失/不符才从固定 tag 的 Release 下载）→ `verify` → `play_mirror.py --index releases.index.json --assets-dir release-assets --fetch` 单独拉取 Release 清单里的 viewer 资产 → `site_build.py --no-releases --release-assets release-assets` 构建并随 Pages Artifact 一次部署。页面如何呈现三态与降级由 [SITE.md](SITE.md) 定义；split 派生细节与回退边界见 [VIEWER-SPLIT.md](VIEWER-SPLIT.md)。
- `scripts/course_artifacts.py record --course <id> --version <V> --folder <构建产物目录>` 从本地构建目录读取 `index.html` / `lesson.mp4` / 可选 `cover.jpg`，计算 SHA-256 与字节数并确定性写回 `artifacts.index.json`（同课程同版本替换、其它条目保留、排序稳定；缺必需文件/空文件/非法 id 直接报错）。
- **单一来源（2026-12-25 收敛）**：渲染器统一后，课程产物只走 GitHub Release。原先 5 门程序化课（n26/n28/n29/n30/n31）的 viewer 资产是从受控传递分支 `ci-artifacts` 直接读的，与 DSL 课程的 Release 通道并行——同一门课存在两条发版路径，封面与视频可能各取一边。现已逐字节原样发布成 `course-<id>-V1` 的 Release（sha256 与清单一致，见 `stage`/`verify` 输出），清单 `source` 全部改成 `github-release`，并把 `git-branch` 从 schema 里移除；`goblet` V2 的清单条目删除（已被 Release `course-goblet-V5` 取代）。`ci-artifacts` 分支保留只作历史，不再被 Pages 读取。
- 冷缓存从同一个 Release 回源：`course_artifacts.py stage` 下载缺的或摘要不符的文件并写回缓存，`verify --strict-release` 让已发布课程缺片直接构建失败。迁移前缓存键曾包括两个清单的哈希，所以清单变更会重算全部资产（Release 侧随时可取回，不会因缓存冷掉而降级）。
- 旧的在线产物专用流水线 `course-artifacts.yml` 因自托管 runner 已停用、历史上 0 次运行，于 2026-12-22 从 `.github/workflows/` 删除，避免 Actions 侧边栏出现无用入口。新课程统一走 `Course production` / `Course release`；`scripts/course_artifacts.py record` 现在只写清单（`source` 固定为该课程自己版本的 Release tag），资产必须先上传成 Release 资产。
- **Pages 资产使用滚动缓存（v2）**：key 为 `pages-course-assets-v2-${{ hashFiles('releases.index.json') }}`，并以 `restore-keys: pages-course-assets-v2-` 回退到最近的缓存；清单变化时先恢复上一版目录，再由 `course_artifacts.py stage` / `play_mirror.py --fetch` 只补缺失或 SHA-256 不符的文件，最后保存新 key。缓存只加速、不可信：命中仍逐文件重算 SHA-256，源不可达时页面明确降级（页面契约见 [SITE.md](SITE.md)）。Pages 构建结束后由 `scripts/asset_budget.py` 把 Release 资产总量、Pages 镜像总量、站点大小写入 Job Summary，并以 `--warn-pages-mb 850 --max-pages-mb 950 --strict` 作为部署前硬护栏：超过 950 MB 直接失败并阻止 Pages 部署（低于 GitHub Pages 约 1 GB 的硬上限，给打包留出余量）。`site.json.practice.mirror_budget_mb`（当前 850 MB）由 `scripts/mirror_budget.py` 统一驱动：`play_mirror.py --fetch` 在下载前就按学习路径顺序筛选预算内课程，预算外课程不进入 `release-assets`；`site_build.py` 渲染前用同一选择再裁剪在线镜像，预算外的已发布课程不复制 viewer 资产进 Pages，只保留 Release 下载入口与降级页。`practice.split_viewer` 只改变已选 `ready` 课程的在线页面表达，不改变预算选择与 Release 资产校验。
- **Arachne 完整影片**：所有当前、来源与 Release SHA/大小均匹配的横竖屏成片都进入 Pages 镜像，不再按旧版 64 MiB 局部额度逐场景删除。完整影片超限由实际 _site 的 950 MiB 硬护栏统一阻止部署；旧站保持在线。仅独立派生的布局观摩摘要保留 16 MiB 可选预览预算。遇到视频或章轴传输失败，目录及详情继续使用同一已验证首帧，分别明示仅下载或仅视频，不借用历史导览冒充完整回放。容量估计只计算现行标准镜像（复用同一选择规则）及完整场景影片，历史版本只计入 Release 归档。

- Pages 容量预算：GitHub Pages 建议站点 ≤1 GB（推荐单文件 <100 MB、仓库/发布包尽量小）；当前 11 门 Release viewer 资产合计 174,788,468 B（166.69 MiB），Pages 全量站点（含 split 派生）150 files / 178,492,773 B（170.22 MiB）。Goblet V3 在线页面为 23 KB 播放器壳 + 7.53 MB `lesson.data.js` + 全站共享 51.8 KB CSS/JS（旧 monolithic 为 7.58 MB HTML）。未来按课程重要性与站点体积预算决定纳入哪些课程，超出预算时显式降级而不是悄悄丢文件。
- **旧 Release 保留策略**：`scripts/release_retention.py` 从 GitHub Releases API 元数据计算每门课保留最新 `--keep`（默认 2）个版本；`releases.index.json` 当前引用的 tag 始终受保护，草稿/预发布/非课程 tag 永不进入删除候选。`release-retention.yml` 为手动工作流，默认 `apply=false` 仅输出 Job Summary 与剪枝字节数；管理员确认后显式 `apply=true` 才执行 `gh release delete <tag> --yes`（不加 `--cleanup-tag`，Git tag 保留用于审计与版本规划）。`--apply` 需要 `GH_TOKEN`/`GITHUB_TOKEN`。
- **Actions 缓存保留策略**：`scripts/cache_retention.py` 读取 Actions caches API 元数据，只管理两类临时缓存：`pages-course-assets-*` 保留最新 `--pages-keep`（默认 2）条，`course-release-state-v1-*` 保留最新 `--release-state-keep`（默认 10）条；Blender、字体、pip 等未管理缓存（toolchain 缓存）与未知前缀默认永不删除。`.github/workflows/cache-retention.yml` 每周一自动执行一次**只读 dry-run**（只写 Job Summary，不调用 DELETE），也支持手动 `workflow_dispatch`：默认 `apply=false`；仅当手动 `apply=true` 时才执行删除。`--apply` 在删除前会重新通过 `gh api --paginate --slurp repos/<owner>/<repo>/actions/caches?per_page=100` 获取实时库存，按同一策略重新规划，只允许删除原计划中仍存在、完整 key 与受管分类一致且仍属于 prune 候选的 ID，并可用 `--only-id`（工作流输入 `only_ids`，逗号分隔）限定 canary 白名单；删除后再次读取库存核对目标已消失并在 Job Summary 报告结果。调度运行在 shell 层强制 `APPLY=false`，`actions: write` 只用于手动审批后的删除（需要 `GH_TOKEN`）。
- **增长测试分析**：`tests/test_asset_scale_report.py`、`tests/test_mirror_budget.py`、`tests/test_release_retention.py` 覆盖镜像预算边界、隐藏课程、精确预算、贪心跳过超大课程、保留版本语义顺序、索引 tag 保护、部分删除失败与 60 门×5 版本的大规模幂等性；`scripts/asset_scale_report.py` 输出可复现的容量投影（Markdown / JSON / Job Summary）。

### 跟练资产校验、镜像输入与降级

Release 是权威资产源，Git 与 Pages 都不保存第二份课程成片；镜像只是构建期派生物。页面三态的表现与生成契约见 [SITE.md](SITE.md)，本页只记录资产校验、下载与缓存：

- `python scripts/play_mirror.py --index releases.index.json --assets-dir release-assets` 只读校验，输出每门课 `ready` / `video_missing` / `unavailable`（`--json` 机器可读，`--strict` 有非 ready 即退出 1）。
- 加 `--fetch [--course <id>]` 时只下载缺失或校验不符的文件到 `release-assets/<tag>/<name>`（原子写、下载后二次校验、失败删除），命中已有文件时直接复用。
- 实测边界（本地 goblet-V2 样本）：视频直链需支持浏览器 `Range` 请求才能正常拖动；GitHub Release 资产支持 Range，但 Pages 产物必须与 `index.html` 同目录携带 `lesson.mp4`（当前 ready 镜像方案）。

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
6. **门禁分级。** `.github/workflows/ci.yml` 在 PR 和推送 `master` 时自动跑 `python run_tests.py --fast`：只运行纯 Python 单元测试，不需要 Blender/浏览器/性能探针；文档/静态站细节审计保留为本地工具，Pages 工作流只负责构建与部署，不再重复运行测试。新增纯 Python 核心检查放进 `run_tests.py` 的 `unit tests` 即可继承，不另写一份列表。

## 托管 runner 构建环境

`course-release.yml` 的 `release` 作业运行在 `ubuntu-24.04`，无需预先注册自托管 Runner：

1. 按 `dpkg-query` 逐个检查并按需安装缺失的系统包（`ffmpeg`、`xvfb`、`xz-utils`、Mesa/EGL/X11 库）；Noto CJK 字体优先从 `~/.cache/motion-studio-fonts` 恢复（缓存缺失时由 `fonts-noto-cjk` 包补装）；Blender 5.2.5 Linux x64 从 `~/.cache/blender-5.2.5-linux-x64` 恢复，缓存缺失时下载官方压缩包并校验 SHA-256 后解压，链接到 `/usr/local/bin/blender`。
2. 使用 Python 3.12 安装 `Pillow==13.0.0`、`moderngl==5.13.0`、`numpy==2.5.4`，并只做 Python 依赖导入检查；不再单独启动 Xvfb 做 GL 自检，真实 GL 上下文由 `studio.py build` 验证。
3. `studio.py build` 在 `xvfb-run` 下执行，由 Mesa llvmpipe 软件渲染；`prepare` 作业仍负责 Tag 校验，`release` 作业负责构建、打包、发布与登记。
4. `gh` 由工作流注入的 `GH_TOKEN` 认证，无需额外登录；工作流声明 `permissions: contents: write`。
5. CI 缓存：
   - **工具链缓存存放在默认分支作用域**：GitHub Actions 的缓存按 ref 隔离，Tag 工作流只能读取“当前 Tag + 默认分支（master）”的缓存，不能读取其他 Tag 的缓存。因此由 `.github/workflows/warm-course-cache.yml` 在 master 上预热（`workflow_dispatch` 可手动触发），Tag 发布作业直接恢复。
   - `actions/setup-python` 按 `pyproject.toml` 缓存 pip wheels；`actions/cache` 按 Blender 版本缓存已解压的 `~/.cache/blender-5.2.5-linux-x64`（key `blender-5.2.5-linux-x64-Linux-v1`），后续作业跳过 Blender 下载与解压；缓存缺失或损坏时自动回退下载并校验 SHA-256。
   - **托管 runner 不跨运行保留本地磁盘**：`checkout clean: false` 只影响当前作业工作区里可能残留的文件，不构成跨运行复用。真正的构建/打包断点恢复来自 BuildID 与 Actions Cache：计算 BuildID 后，用 `actions/cache/restore` 恢复 `build/<course>` 与 `releases/<course>-<version>`（key `course-release-state-v1-<BuildID>`）；通过 `build_identity.py verify` 后立即用 `actions/cache/save` 保存。若后续上传或登记失败，重跑同 Tag 时 BuildID 相同，可直接命中已验证产物跳过 Blender 构建/打包；不同 Tag 不复用旧构建。

## 课程生产自动化（增量计划器，默认干跑）

`scripts/course_production.py` 把“哪些课真的需要重新生产”做成只读计划：

```sh
python3 scripts/course_production.py --root . --base HEAD~1 --head HEAD
python3 scripts/course_production.py --files courses/goblet/goblet.json README.md --json
```

1. 先用 `scripts/course_impact.py` 按路径依赖判断候选课程：课程源只影响该课程，`studio.py` / `engine/**` 影响全部课程，文档/站点输入不触发 Blender。
2. 再用 `scripts/release_check.py` 把当前树与 `releases.index.json` 里该课程最新发布回执逐个比对；输入一致的课程直接跳过，只有真正不一致或缺发布的课程才进入矩阵并取下一个主版本（`V3` → `V4`）。
3. `.github/workflows/course-production.yml` 是唯一的批量生产入口（手动 `workflow_dispatch`，默认 `execute=false` 干跑；或推送单个 `batch-release-<base>` tag 触发，例如 `git tag -a batch-release-1d709d7 -m batch && git push origin batch-release-1d709d7`）：单条 workflow run 内完成 plan → 校验并创建全部 annotated tag（`GITHUB_TOKEN` 推送不会触发 tag workflow）→ 以 `max-parallel: 2` 调用可复用 `course-release.yml`（`dispatch_pages=false`）。**并行启动的 `rolling-pages` 会监视 `releases.index.json`，每完成一门课就把 Pages 刷新一次（15 s settle 合并同一时刻完成的课程，Pages 正在构建时排队等其结束再刷新，因此不必等整批结束才能预览）；全部 Release job 结束后再做一次最终同步，`refresh-pages` 只在 rolling publisher 失败时兜底。** 13 门课程仍只产生 1 条 Course production run，不会产生 13 条 release run。单门发布仍走单个 `course-*-V*` tag 触发。

**定时全量发现与受控生产**：Course production 每日 10:07 UTC（北京时间 18:07）重新读取最新 master 与 GitHub Release inventory，扫描全部正式、可见 Blender 课程。缺首发、缺失/不完整产物、有效输入指纹不一致均自动进入批次；只有完整且匹配当前有效输入才跳过。批次规模不限制两门，实际 Release matrix 最多两路并行；逐课完成后滚动刷新 Pages。手动触发不填 base 默认使用同样的全量发现；`first_release_pilot=true` 仅保留给显式诊断，不是定时默认。GitHub cron 可能延迟，Dot 的外部监控不能替代 Actions 生产。**批量发布严禁一次推多个课程 tag**，由统一工作流创建与执行。
5. 可行性边界：`engine/**` 任一文件变化都会使所有课程的 `engine` 哈希失配，因此“共享引擎改动”在变更路径审查中会将全部可见课程纳入候选；日常全量计划再按有效依赖指纹筛选；缓存已有按课程 BuildID 的断点恢复（`course-release-state-v1-<BuildID>`），Pages 资产使用单一发布清单 key + 滚动恢复缓存，但阶段耗时/P95 与真正的按课程分片缓存尚未实现。计划摘要与 Pages 构建都会调用 `scripts/asset_budget.py` 报告 Pages 镜像/Release 总量和本次预估增长（600 MB 预警 / 850 MB 警告）；Pages 部署额外使用 `--strict --max-pages-mb 950` 作为硬护栏，超过 950 MB 会阻止上传。规模增长分析可运行 `python scripts/asset_scale_report.py --root .`：基于当前实测 Release/viewer 均值、镜像预算与 `keep` 保留策略，确定性投影 12/24/48/60/96/120 门课程下的 Pages 入选数量、仅 Release 课程数与 Release 归档体积。

## 权限、失败与边界

- 如果 master 开了分支保护、禁止 `github-actions[bot]` 直接推送，清单提交会被拒；处理方式是在保护规则里放行该机器人，或把“注册清单”一步改为开 PR。
- 资产已经上传但清单推送 5 次仍失败：重跑工作流会因 Release 已存在而报错；此时在本地 `python scripts/releases_index.py add` 提交清单即可（或删掉该 Release 重跑）。
- GitHub Release 单文件上限 2GB；`releases/` 整目录不进 Git。分享素材的 `share/` 子目录内容打进离线 ZIP，不单独挂为 Release 顶层资产。
- 站点生成的普通页面保持无脚本、不加载第三方外部资源：公共样式统一引用同源 `site.css`（所有页面共享一份 `<link rel="stylesheet">`，不再逐页内联；界面预览额外引用同源 `presentation.css`，HTML 内同样无内联样式），下载链接只是普通 `<a href>` 指向 GitHub 的 Release 资产；例外是 `ready` 镜像的跟练页：默认由 `viewer_shell` 派生 split 页面（外部 `lesson.data.js` + 共享 `_viewer/<fingerprint>/{viewer.css,player.js}`，媒体仍原样复用 Release），提取失败时回退为 Release 中 Blender 生成的跟练页字节副本。
## 单一发布事实源迁移（2026-12-25）

统一 `releases.index.json`：`releases` 保留严谨的 Blender BuildID 记录；`artifacts` 保存已核验的程序化/历史 viewer-only Release 记录（不是伪造 Blender 回执）；`arachne_full` 保存原生长片登记。不同课程/长片类型保留各自证据语义，不另设发布清单。两种生产方式均只认固定 GitHub Release；Pages 只是 SHA 校验后的派生镜像。旧 `artifacts.index.json` 在迁移成功后删除活跃登记，分支与旧资产保留。程序化封面仅有一个活跃 poster；原片没有真片头时，使用真实成品结束帧并明确 completion，不能冒充标题首帧。已存在的有效片头如 N26 复用精确 frame0。后续制作真实片头应先生成单一影片，再提取其封面，不另造独立宣传封面。
迁移工作流使用与 Blender 批次相同的并发组，先完成旧写入者，再逐文件核验既有公开 Release（匹配直接复用，缺失资产仅追加，不覆盖历史资产），在核验完成后原子切换索引和站点配置。若源或登记并发变动则停止并重查，不强推。旧归档缺少原生工程时明确说明，不宣称完整可编辑资产。


### 复用已完成的 Arachne 长片

对已成功完成且未过期的 full-render Actions Artifact，优先使用 `arachne-publish-existing.yml`：填写原 run ID、scene 和 format；默认只验证，`publish=true` 才按现有流程公开原始成片。验证及公开后生成 `release-registration.json`，随后独立 register job 校验该回执的 SHA-256，通过既有 `register-arachne-full` 写入唯一清单，使用正常快进推送和并发重试，再触发 Pages。登记失败只重跑失败作业，不重新发布；不得创建第二个索引或重渲染已有合格影片。直接 full-render 发布作业尚未产出相同登记回执，优先使用前述复用入口。


### 正式导演版（逐场景生产验收）

原生长片仍从同一个 `arachne-full-release.yml` 入口生产。老版本及日常 smoke 保留固定节奏；手动 `scene=n19|n20|n21`（一次只选一件）、`mode=full`、`format=landscape`、`presentation=directed`、`publish=false` 才启动新版。复用导演章节工作流，按真实源章节分片，最多两路 Windows 原生采集并行。实验 workflow 单独手动运行仍然只能生成 proof，不得直接发布。

正式生产在 Windows 原生采集之前先通过完整章节的 CPU 几何投影预检（`scripts/arachne_detail_preflight.py --input <derived> --require-pass`），报告所有不能达到 1.25× 的细节窗、原因及实际像素需求，不降低门槛。该报告只是预判，不替代原生取帧、遮挡、GUI 证据和独立像素验收。

导演版在采集作业中逐帧验证原生画面、HUD 和编码顺序，合成时再核对章节计划；前置 72 帧原生相机环绕（15°、3 秒）不计为建模操作，正文保留完整原生状态及精确时间范围。封面直接提取最终成片第 0 帧，目录和正式播放器取同一登记资产。发布验收重新推导原 source commit 的章节计划，核对生产回执、影片和首帧，再由已有发布工作流写入同一个 `releases.index.json`；需提供当前的 `expected_previous_tag`。验收失败时保留原线上长片与跟练，不以实验分片、旧式拼图或新封面替代完整成果。

横屏生产入口支持三个已登记场景，各自的章索引由原工程重新生成；正式回执绑定请求场景、源提交和运行编号。N21 的最后一个状态是独立玻璃材质派生附录（24 帧），不算额外零件或 GUI 操作。入口接通并不代表实拍验收已经完成，不自动启动其他场景；先确保 N19 整体通过，再逐件调度 N20、N21。正式导演影片已烘入首件详解与重复件快进的时间分配，播放器不可再叠加旧版 4 倍变速。


### 未发布的原生存档首发

原生工程未曾发布时，不必先制造临时 V1 再升版。已获得公开许可且内容摘要固定的原始存档证据包，通过现有 `procedural-cover-release.yml` 的 `native_archive=true, first_archive=true, recover_intro=false, version=V1` 入口首发。目前仅登记 N24 的批准包；其他课需独立确认源文件与授权。旧原始操作与摄像机读回保留，新正文由同一 archive-prefix 渲染器实际生成，时间轴按本次真实帧号派生；源码窗显示存档配方投影，不虚称历史作者行号或 GUI 输入。片头和正文通过独立跨平台检查、实际浏览器跳转检查才进入 Release。首发正文为唯一 `lesson.mp4`，geometry 角色引用同一文件，完整含片头影片另存。封面由正式片头 frame 0 生成；网页只从同一 Release 登记取得完整来源。课程文件与 manifest 在正式登记时提交，不把短预览冒充已发布课程，不把生成 MP4 放进 Git。

**批量原生首发**：经明确批准的最小原档候选才进入 `scripts/native_first_source_pins.json`（仅源文件审核清单，不是第二发布索引）。`python scripts/native_first_batch.py` 全量发现已批准但未登记的课程并对账实际存档、配方与历史报告；已经登记的课程跳过首发，继续走升级路径。单个损坏或未批准的输入直接停止规划。手动触发 `native-first-batch.yml` 时，默认仅扫描；勾选 `execute` 生产，明确勾选 `publish` 才发布。矩阵调用原有发布工作流，最多两路原生渲染并行、每课冻结证据独立命名和校验、失败不取消其它课；批次完成后仅统一刷新一次 Pages。不同历史报告格式必须在审核 pin 内明确登记，原报告不覆盖，规范化比对仍以真归档、原状态与新官方实际回放逐项对账。
