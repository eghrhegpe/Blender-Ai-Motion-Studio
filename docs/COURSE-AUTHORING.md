# 写课详表（按需进阶）

[项目首页](../README.md) · [写课入口](FIRST-PASS.md) · [命令速查 · 分组入口](COMMAND-QUICKREF.md) · [报错与诊断](ERRORS.md) · [文档索引](INDEX.md)

> 当前手册 · 从 [FIRST-PASS.md](FIRST-PASS.md) 拆出的进阶细节：几何口径、画面陷阱、验证产物与并行写课门禁。普通课程先读入口页与主题分组即可，不必一上来通读本页。

## 几何口径速查

| 事实 | 口径（正文没直说的部分） |
| --- | --- |
| 原语默认尺寸 | `ADD` 立方体边长 **2 m**（所以 `S X 0.24` 得到宽 0.48 m）；`CYL` 半径 1、深 2；`TOR` 主 1、次 0.25；`CIRC` 半径 1；`PLANE` 2 m |
| 缩放轴心 | 物体模式 `S/G/R` 以物体原点为准，原点在几何中心：`ADD` 后几何中心在原点，落地要 `G Z 高度/2` |
| 圆环细管 | `TOR` 主 1、次 0.25；紧接 `RAD [半径]` 改次半径（省略 = 0.2 m，中间不能插别的命令），细管写 `RAD 0.015` 后 `S` 缩外径 |
| `near` 坐标 | **所有**选择器（`VERT`/`EDGE`/`FACE`/`BOUNDARY`/`CUT`/`LOOP`）统一是局部包围盒归一化 `[-1,1]`。`cup.json` 里 `CUT near [0.382683,-0.92388,0]` 看着像实际坐标，其实是 r=1 圆柱归一化后与坐标重合，不是另一套口径 |
| 倒角前置 | `BEVEL` 要求单位缩放 → 先 `APPLY`；宽度小于相邻面间距一半 |
| 复制继承 | `D` 复制整个物体（含已做倒角与修改器）→ **先精修一块再复制**，比逐块精修省一半步骤 |

**先决定哪些参数一起变，再选复制方法**：异形用独立复制，同形独立位置（如抽屉）用关联复制，对称用镜像，等距数量用恒定偏移阵列；对照与可复现任务见[家具路线](../courses/nightstand/variants/README.md)。Alt+D 仅为原生实验，不是课程 DSL；“修改器更多”不是质量指标。

## 画面陷阱（geometry OK ≠ 画面合格）

| 陷阱 | 做法 |
| --- | --- |
| 新 `ADD` 的 2 m 坯体会把已有模型整块盖住 | 创建那一步的单帧遮挡是预期（下一步 `G` 移开即消失）；持续遮挡才处理：先 `G` 移到旁边加工，最后移回（`nightstand`、`shelf` 先例） |
| `TOP`/`FRONT` 只切轮廓视角 | 不写 `view` 时默认 `[0,90]`（俯视）/ `[0,0]`（正视）；别拿它们当造型验收帧 |
| `expect` 对不上 | `size`/`center` 默认 `tol` 0.01 m；旋转物体用 `frame` 或写世界轴包围盒；六边形 `CYL` 顶点朝 ±Y |
| 取景按整体包围盒自动 fit，毫米级细节在整景里极小 | 无法手动局部放大；靠放大镜面板展示，别在 `result` 里承诺「看清倒角」 |
| `preview` 校验通过不代表教学合格 | **每章至少打开一张 `preview/frame-NN.png`**；遮挡问题只有看图才能发现 |

## 产物与验证

| 项 | 口径 |
| --- | --- |
| 工作目录 | `build/<course>/preview`。`--dest`、`--version` 只适用于 `pack`；传给 `preview`/`build`/`frames` 会直接报错，不再静默忽略 |
| preview 帧 | `frame-NN.png`：`NN=0` 片头；`NN=k` 是第 k 步结束前 0.6 s 的定格；`NN=步数+1` 片尾。N 步共 N+2 张（31 步 → `frame-00..32` 共 33 张） |
| 依赖 | `python -m pip install --group runtime`（Pillow/moderngl/numpy）；`preview`/`frames`/`build` 与 `engine/check.py` 缺失时会报同一安装命令；`studio.py new` 无需运行时依赖 |
| 失败排错 | `studio.py` 失败时只打印一段 `[studio] ERROR [错误码]` 摘要（含失败阶段、根因、`HINT:` 和完整日志 `LOG:`），完整 traceback 在 `studio-error.log`；按 [ERRORS.md](ERRORS.md) 判错误码再改课程或环境 |
| 几何产物 | `mesh.json` = `[meshes, snaps]`：`snaps` 第 0 项为空场景、之后每步一项（共步数+1）；`wire.json` 按网格键存顶点/边/三角面；`stacks.json` 第 0 项为空、之后每步一项；完整结构见 [COMMANDS.md](COMMANDS.md) |
| `topology.json` | 只记编辑模式选区；纯物体模式课程整份是 `null`，别拿它验最终几何 |
| 最终几何验证 | 原生重放后用 Blender 重开 `model.blend` 实测包围盒：脚本把结果写 JSON 文件再读，装了插件的 Blender 会刷屏 stdout |
| 原生重放 | `--out` 脚本与 `--output` 目录都必须不存在（先删）；Blender 两次调用都带 `--python-exit-code 1` |
| 新增动词 | 改 `engine/scene.py`（校验+执行）→ `engine/command_catalog.py` 登记 → `python3 scripts/doc_contract.py --write` 统一刷新分组文档与语义台账 → 写课程 JSON 与 `tests/test_<id>.py`（自动发现）；`catalog.json`、`run_tests.py`、`docs/INDEX.md` 不用改。正式构建只读 `courses/manifest.json`，实验课用 `--extra-course`；`tests/test_command_catalog_drift.py` 校验目录与 `scene.py` 的模式、默认值、`expect` 一致 |

## 并行写课不抢共享登记表

- 新课使用本目录内的 `catalog-entry.json`（站点分类、可见状态）及可选 `DOCS.md`（报告、实验及历史说明）；全仓类别、公开站点入口和共享原语仍要共同审核。
- 课内 Blender 门禁需默认回归时，在本课 `course-gate.json` 声明，例如 `{"gates":[{"test":"test_example.py","domain":"course-example","order":100,"scope":"course","depends_on":[]}]}`（可多条；文件放 `tests/` 用独一名字，自动校验路径/依赖域，不接受任意命令）。共享渲染证据用 `render-runtime`、直线净空用 `straight-clearance`，蝴蝶结用 `course-bow` 保留三项联跑。默认在基础原语后、原生回放前，可显式 `"phase":"after-native-replay"`；多课程耦合/快测/可选研究仍归全仓。椅子/书架派生实验会随原课源改动被选中。
- 起步跑 `python run_tests.py --changed origin/master --plan` 看范围；`--fast`/`--geometry` 不执行课内 Blender 套件。共同引擎改动必须完整验证，不以少跑测试换冲突减少；删除既有门禁会列出退出项并停止，有意退役须单独评审。CI fast 不跑 Blender，新增/改动门禁的集成验证走变更域入口。
- `artifacts.index.json` 与 `releases.index.json` 归发布任务维护，课程作者别手改，也别按目录存在推断已发布。

## 本轮验证过的命令序列

```sh
python -m pip install --group runtime
python studio.py preview <id> --blender <blender.exe>          # 产物在 build/<id>/preview
python engine/native_replay.py courses/<id>/<id>.json --out build/<id>-replay.py
rm -rf build/<id>-native
blender -b --factory-startup --python-exit-code 1 \
  --python build/<id>-replay.py -- --output build/<id>-native
```
## 课程署名：作品、修订与验收分开（2026-12-25）

署名登记维护在 `courses/attribution.json`，不是建模 DSL、课程执行输入或视频重建输入。`python scripts/course_attribution.py --sync` 可为尚未登记的主课程源以及原生场景补空行，并保留已有记录；普通运行只校验、汇总。课程目录、详情、在线播放器和原生场景的公开入口从同一登记表派生；不为补署名重写或重渲既有成片，原始离线归档保持原样。

- `creators`：实际负责原始几何创作的个人/AI 或协同身份；只有直接创作记录或可核验声明才登记。`model` 填**真实可确认的实际模型标识和版本**，不明则 `null`，不是推测的路由或型号。同一作品后续修改不能覆盖原始创作者。
- `contributors`：针对有意义的一轮修改追加记录。`modeling_revision` 为实际模型/操作修改；`teaching_presentation` 为文案、封面、播放和语义呈现；`engineering` 为工具、CI等维护；`verification` 为实际验证。公开 Git author 只可按 `source_registration`（首次课程源入库）或 `source_revision`（代表性课程源修改）记录，**不是已证明的 AI 身份**；不要把提交帐号当作建模模型，也不用为同一身份的每个琐碎提交重复署名。`source` 写公开证据说明/仓库相对路径；可选完整 `commit` 和 `note`。
- `evidence` 是简短、已有证据的边界说明；提示如未核验角色穿戴、未实际 GUI 跟练等。不把经验性模型名称或主观评价当成几何正确性证据。
- 模型更换不降低验收要求：真实几何、尺寸与拓扑/穿插（按作品适用）、原生操作重放或 GUI 等效证明、成片来源检查均按原课程门禁判定。若无相应证据，不宣传精度或跟练能力。不要根据 DeepSeek、GPT 等名称先验地给作品分数。

首轮登记涵盖 45 个主课程源（37 个已注册、8 个未注册）及 3 个独立原生场景。旧课的 `doubao-agent`、`studio` 等是实际 Git 署名；裙课提交 `2e498585` 明确来自 GPT 教程，但不证明具体版本或 GPT 独立建模。Dot 协同创作记录有明确的八个原生项目，模型版本同样未登记。其余历史作品先保留「未登记」；需要补确切模型时由作者提供原始执行/创作记录再修订，不逆向猜测。

## 目录标签由证据派生

目录不需要为每件作品手写标签。快捷键课程按真实课程步骤和数值输入量分档；代码建模记录显示构建事件数，只有源码、事件、时间轴和成片绑定通过才显示「源码同步 / 视频教程」，不计入人工练习难度。实验/基线是课程维护状态，不能代替跟练能力。拍摄点、逐帧证据仍在播放器或详情内。原生场景按部件数展示；完整视频的下载、播放、逐件定位分别取实际发布回执、镜像校验和导航校验，未就绪时只显示归档章节导览。短片时长不冒充完整作品时长；有完整导航时章节数取该导航。

## 面向学习者的作品命名

- 课程本地 `catalog-entry.json` 可选 `display`（作品名）、`subtitle`（实际造型/学习目标）、`closing`（目录成品说明）。发布过的课程如果仅调整网页标题或成品说明，写入这些展示字段，不修改已由 Release 绑定的课程 JSON。如「海风百褶裙」／「从收腰轮廓塑造十六道单向折褶」。名称与副题需有真实建模证据；不将 N 编号、软件名、记录机制、事务数量或未验证的能力塞入名称。
- 目录和在线详情、程序化播放器共享展示元数据；原始课程标题、下载 JSON、操作记录、工程 ID、封面和影片字节不变。原始名称与技术说明在证据详情可查。已烧录旧标题的封面/影片保留历史版本，网页公开名称单独可见。新作从开始即以人能理解的名称创作，避免之后产生两套名字。
- 不用名称覆盖验收：未做穿戴、绑定或人工 GUI 跟练的作品不能在文案里声称这些能力。

## 每日内容生产（全量发现，按需升版）

每日定时 `Course production` 与不指定 base 的手动运行扫描全部正式、可见 Blender 课程。默认手动运行仅出计划，明确 execute=true 才实际生产；定时任务执行生产。已有 release/tag 不是永久跳过条件：缺首发/资产不完整/有效构建输入不同即分配下一可用版本；旧失败标签不覆盖。只跳过已登记、发布资产完整且当前有效指纹相同的最新版本。GitHub Release 清单通过实际 API 分页读取，异常终止计划而非误判缺片。

有效依赖按实际生产阶段的 Python import 闭包、原生 replay 内嵌源码、浏览器资源、课程选用的主题和保守未知依赖计算，原始每文件完整输入回执仍用于打包校验。无关研究模块不触发重建；当前仍是模块级而非每个函数的动态调用证明，无法静态判定时保守使用完整 map。共享真正渲染模块变更可影响多门课程。

批次数量不限于两门（遵循 Actions 平台矩阵上限），渲染最多两路；首次缺片优先，过时/失败版本随后。同批不重复触发独立发布，Pages 随每次索引更新滚动发布，目录优先新核验封面，当前影片精确帧封面仍优先。计划报告扫描/待产/复用与预算；终态报告逐门已登记的影片和封面、版本升级、失败原因及 Pages 派发状态，线上可见性需部署验收，不将派发等同于上线。
