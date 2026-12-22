# 报错体系与诊断

[项目首页](../README.md) · [文档索引](INDEX.md) · [一轮写课要点](FIRST-PASS.md) · [命令参考](COMMANDS.md)

本页是 `studio.py` CLI 报错口径的当前手册：失败时输出什么、错误码怎么读、完整日志在哪里，以及怎么判断该改课程还是改环境。引擎脚本（`engine/*.py`）单独运行时仍抛出普通 Python 异常；统一报错只在 `studio.py` 边界生成，库测试不用依赖 CLI 格式。

## 失败时输出什么

失败只向 stderr 打印**一段**结构化摘要，不再把两段裸 `traceback` 直接甩给用户；stdout 保持正常阶段输出不变。摘要格式固定：

```
[studio] blender-export: start
[studio] blender-export: failed in 4.31s
[studio] ERROR [E_COURSE] (preview / bad / stage=blender-export)
  Invalid step 2 (chapter 1): invalid command or arguments: G W 2
  HINT: Fix the reported step/chapter in the course JSON (see docs/COMMANDS.md and docs/FIRST-PASS.md), then rerun preview.
  LOG: build/bad/preview/studio-error.log
```

- 第一行头：`[studio] ERROR [错误码] (动作 / 课程 / stage=失败阶段)`。
- 缩进正文：**异常摘要**，来自真实子进程输出，通常只有一行；多行断言会保留后续详情。
- `HINT:`：可操作的下一步；环境和状态类错误会给出具体命令或参数。
- `LOG:`：完整原始输出（含 traceback）落盘的相对路径；工具根本没启动、没有子进程输出时可能省略。
- 退出码：`2` 表示用法/启动前预检失败（`E_USAGE`，以及 CLI 预检发现的 `E_DEPENDENCY`）；其余运行期失败为 `1`。
- `[studio] <stage>: start|done|failed in X.XXs` 阶段日志顺序不变，失败阶段后面紧跟错误摘要。
- 成功的 `blender-export` / `draft-blender-export` 默认保持安静（不打印 Blender 横幅、`Read prefs`、进度或 `Blender quit`），但会打印明确警告标记（大小写敏感的 `Warning:`、`WARNING`、`DeprecationWarning:` 等）所在行及前后两行上下文（过滤横幅与噪声），避免丢掉对象名、修改器信息和「Modifier has unapplied scale」这类诊断；普通 `Info:` 文字里即使出现 `warning` 一词也不会误报。若进度和警告挤在同一超长行，只从警告词开始截取；每行摘要最多 300 字符（超出以 `…` 结尾），短 `file:line:` 的 Python warning 位置前缀会保留。子进程失败时仍把完整原始输出写进日志。

## 错误码

| 错误码 | 退出码 | 含义 | 常见阶段 | 你该做什么 |
| --- | --- | --- | --- | --- |
| `E_USAGE` | 2 | CLI 参数不合法或选项用错子命令（如 `preview --dest`、`pack` 的非法版本号） | 命令解析，未启动 Blender | 按 `HINT` 改命令行；`--dest` / `--version` 只属于 `pack`，`--frame` 只属于 `frames` |
| `E_DEPENDENCY` | 2（启动前预检）或 1（阶段内发现） | 缺 Python 运行时包（`numpy` / `Pillow` / `moderngl`） | 启动预检或 `geometry-check` 等 | `python -m pip install --group runtime`（`pip >= 25.1`），再重试；`pack` 不需要它们 |
| `E_TOOL` | 1 | 外部程序缺失或无法启动（Blender / ffmpeg / node） | `blender-export`、`render`、`page`、`cut`、`pack` 解码 | 安装对应工具、确认在 PATH，或用 `--blender <exe>` / `MOTION_STUDIO_BLENDER=<path>` 指定 |
| `E_COURSE` | 1 | 课程 JSON 写错、步骤非法、几何契约不满足 | `blender-export`、`draft-blender-export`、`geometry-check`、`draft-geometry-check`、`freeze-replay`、`native-replay` | 按报错里的 `step N` / `Chapter N` / 坐标或尺寸差异改课程，语法见 [COMMANDS.md](COMMANDS.md) |
| `E_LAYOUT` | 1 | 课程标题、按键或提示在目标分享版式中超出可用区域，或竖屏按键/提示与页脚碰撞 | `layout-preflight`、`share` 预检 | 按报错里的步骤/帧号运行 `python engine/layout_preflight.py courses/<id>/<id>.json --only all` 定位；缩短标题/提示、减少按键或调整主题字号后重试 |
| `E_STAGE` | 1 | 引擎执行期失败或当前环境不适合渲染（如 OpenGL/显示、渲染、网页生成、分享素材、视频合成） | `preview-frames`、`draft-frames`、`render`、`page`、`share`、`cut`、其他 | 先看 `LOG:` 里的完整 traceback；若是课程刚改过，先重跑 `preview`；OpenGL 报错换有可用 GPU/显示的环境 |
| `E_STATE` | 1 | 运行状态冲突：同名发布版本已存在、构建回执过期、引擎在草稿期间变化，或另一 `studio.py` 正占用课程锁 | `pack`、`frames`、锁等待 | 按 `HINT`：换一个 `--version`、重新 `build`，或等另一个运行结束（不要并发写同一课程） |
| `E_ARTIFACT` | 1 | 构建产物与回执不一致、视频解码失败、ZIP 校验失败 | `decode-lesson.mp4`、`decode-silent.mp4`、`zip-verify`、`pack` | 不要手改 `build/`；重新 `python studio.py build <id>` 后再打包 |

阶段到错误码的分类集中在 `engine/errors.py` 的 `classify_failure()`。`tests/test_errors.py` 的 `StageCoverageAuditTest` 会用 AST 从 `studio.py` 的实际 `run_stage()` / `call(stage=...)` 调用点提取全部阶段名（含动态 `stage_name = f"decode-..."` 前缀），再与 `STAGE_CODES` 分类断言表和直接构造的 `studio_error()` 阶段+错误码对逐项比对。审计只放行明确的转发写法（`call()` 里的 `stage or script`、`run_stage`/`studio_error` 包装层及其 `stage=stage`）；其他未知动态阶段表达式、非字面量错误码或阶段名会直接让门禁失败，不会静默跳过。新增或改名阶段却忘记补分类时，快速门禁会直接失败。

## 异常摘要怎么来的

`extract_cause()` 按 Python traceback 结构解析完整子进程输出，而不是只匹配以 `Error` / `Exception` 结尾的行：

- 跳过 `Traceback` 的源码、缩进帧和 `^^^^` 定位行；链式异常（`The above exception was the direct cause...` / `During handling of the above exception...`）按顺序取**最后一个**异常块，包含最后的 `SystemExit: <原因>`。
- traceback 内的第三方自定义异常类即使不以 `Error`/`Exception`/`Failure` 等任一白名单后缀结尾（例如 `vendor.errors.MeshRejected: ...`）也会被识别；独立的 `SystemExit: <原因>` 同样识别。没有 traceback 的单行异常则按已知异常后缀或回退行提取（例如 `vendor.errors.InvalidTopology: ...`）。
- `AssertionError` 后跟的多行数值差异会一起保留；超过 900 字符的摘要会截断并以 `…` 结尾，中文与 Unicode 路径不拆乱码。
- Blender 横幅、`Read prefs`、`Blender quit` 和 `Error: script failed` 页脚始终作为噪声过滤。
- 只有完全没有结构化异常行时（例如裸 `SystemExit("消息")` 输出的单行原因），才回退到最后一个非噪声行。

摘要优先展示异常链中**最后一个异常**（Python 最终向外抛出的那个）。如果最后一层只是包装异常（例如课程真实错误是网格拓扑问题，但外层只包装成 `RuntimeError: export failed`），摘要可能只看到 `RuntimeError: export failed`；此时**原始异常链以 `LOG:` 里的完整 traceback 为准**，不要把它当成对根因的推断。

- `LOG:` 文件包含 `stage`、完整 `command` 和捕获到的原始 stdout+stderr；定位行号或上下文时看它。
- 子进程被信号终止或没打印诊断行时，正文是 `stage exited with code N without a diagnostic line`，此时一定看 `LOG:`。
- 课程 JSON 在 Blender 内解析失败时，摘要会带上下文，例如 `Invalid step 2 (chapter 1): ...`、`Check edit mode before CUT (step 2: 直接环切)`；JSON 语法错误会指出行列：`Invalid JSON in <name> at line X, column Y: ...`。

## 日志放哪、何时清理

| 动作 | 失败日志路径 | 说明 |
| --- | --- | --- |
| `preview` | `build/<course>/preview/studio-error.log` | 每次启动时先删除上一份；Blender 导出失败和几何校验失败都写这里 |
| `build` | `build/<course>/runs/<YYYYMMDD-HHMMSS>-<pid>/studio-error.log` | 每次构建独立运行目录；失败 run 目录保留，方便看失败时的中间产物 |
| `frames` | `build/<course>/studio-error.log` | 草稿导出/校验/选帧阶段共用 |
| `pack` | `build/<course>/studio-error.log` | 打包、解码和 ZIP 校验阶段共用；`zip-verify` 无论因坏成员、CRC 不符、`testzip()` 解压异常（加密/`zlib.error`）、`BadZipFile`（截断或非 ZIP）还是打开时 `OSError` 失败，都会写入 `stage: zip-verify` 和具体异常摘要 |

`LOG:` 是相对仓库根目录的路径。`HINT` 和 `LOG` 不会写入 stdout；需要脚本化判断时读 stderr 的 `[studio] ERROR [CODE]` 与进程退出码即可。

## 常见例子

- **写错命令**：`G W 2` → `E_COURSE`、`stage=blender-export`、`LOG: build/<id>/preview/studio-error.log`，改课程后重跑 `preview`。
- **几何契约不符**：`Chapter 1 Cube size [2.0, 2.0, 2.0] != expected [4, 2, 2] (tol 0.01)` → `E_COURSE`、`stage=geometry-check`，改 `expect` 或建模步骤。
- **Blender 路径不对**：`Blender could not be started: [Errno 2] ...` → `E_TOOL`，`HINT` 提示 `--blender <exe>` 或 `MOTION_STUDIO_BLENDER`。
- **缺 Pillow 等依赖**：启动预检直接报 `[E_DEPENDENCY]` 退出码 2，或阶段内报 `[E_DEPENDENCY]` 退出码 1，都提示 `python -m pip install --group runtime`。
- **重复打包同名版本**：`E_STATE`，提示换 `--version`；`--dest` 指向已有同名发布目录时不会覆盖。
- **旧构建产物不匹配**：`E_ARTIFACT`，提示重新 `build` 后再 `pack`。

## 自测与回归

`tests/test_errors.py` 覆盖：复杂异常链与 `SystemExit` 混合、无白名单后缀的第三方自定义异常（traceback 内与无 traceback 回退）、多行断言、Unicode/超长截断、Blender traceback 摘要与日志落盘、成功导出的警告保留与普通 `Info:` 不误报/长混合行裁剪/连续警告、阶段分类 AST 覆盖审计（含未知动态表达式反例）、几何检查失败归因、缺失 Blender 的 `E_TOOL` 提示、`frames` 导出失败/旧日志清理/锁释放、`pack` 解码失败与真实 ZIP 损坏字节（CRC、加密、`zlib.error`、截断、非 ZIP、文件缺失）的 `E_ARTIFACT`/日志/锁释放/发布目录保护，以及课程 JSON 行列、缺标题和模式错误上下文。`tests/test_studio_timing.py` 断言失败阶段顺序、错误码、`HINT:`/`LOG:` 和退出码；`tests/test_studio_cli.py` 断言参数与依赖错误的 `E_USAGE`/`E_DEPENDENCY` 前缀。运行方式：

```sh
python tests/test_errors.py
python tests/test_studio_timing.py
python tests/test_studio_cli.py
```