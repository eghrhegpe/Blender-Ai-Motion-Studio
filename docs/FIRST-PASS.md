# 一轮通过的写课要点

[项目首页](../README.md) · [命令速查表](COMMAND-QUICKREF.md) · [命令参考](COMMANDS.md) · [通用建模提示词](MODELING.md) · [报错与诊断](ERRORS.md) · [文档索引](INDEX.md) · [课程工作流](../.agents/skills/motion-studio-course/SKILL.md)

本页是**写课契约**：从空目录到 `preview` + 原生重放通过，先读本页、[命令速查表](COMMAND-QUICKREF.md)（由 `engine/command_catalog.py` 生成）和一门最接近的 `courses/<id>/<id>.json`；不用先通读 README/源码，卡住按链接查字段与案例 [COMMANDS.md](COMMANDS.md)。硬口径来自 `courses/shelf` 实跑。

## 30 秒起步

```sh
python studio.py new <id>        # 生成 courses/<id>/<id>.json 骨架 + catalog-entry.json（默认 furniture / experiment / hidden）
# 改 JSON：标题、章节、步骤。约 300 行 / 7 KB 的课程源就够一门新课
python studio.py check <id>      # 0.2 秒静态预检（不启动 Blender）：命令/参数/模式/对象引用/expect 写法，报错附合法写法
python studio.py preview <id>    # 产物在 build/<id>/preview/；每章至少打开一张 frame-NN.png 查遮挡
python run_tests.py --changed origin/master --plan
```

新课程只需两个必填文件：`courses/<id>/<id>.json` 和 `catalog-entry.json`（category/status/hidden 显式写）。可选：本课 `DOCS.md`（三列表至少一行，见[课内文档](../courses/README.md)）、`course-gate.json`、`variants/`。全仓 `catalog.json`、`run_tests.py`、`docs/index.d/` 自动发现不用改；课内新 `.md` 在本课 `DOCS.md` 挂链，仓库级文档挂 [docs/index.d/](index.d/courses.md)，由 `tests/test_docs.py` 门禁。只有现有动词拼不出造型才改 `engine/`，并同提交补 [engine/command_catalog.py](../engine/command_catalog.py)（漏登记会被拦）。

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
| 新增动词 | 改 `engine/scene.py`（校验+执行）→ `engine/command_catalog.py` 登记 → `python3 scripts/doc_contract.py --write` 统一刷新速查/语义台账 → 写课程 JSON 与 `tests/test_<id>.py`（自动发现）；`catalog.json`、`run_tests.py`、`docs/INDEX.md` 不用改。正式构建只读 `courses/manifest.json`，实验课用 `--extra-course`；`tests/test_command_catalog_drift.py` 校验目录与 `scene.py` 的模式、默认值、`expect` 一致 |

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