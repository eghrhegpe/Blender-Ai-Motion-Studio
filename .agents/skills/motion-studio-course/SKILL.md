---
name: motion-studio-course
description: 在 Blender AI Motion Studio 中编写或修订 JSON 课程、验证原生 Blender 回放，以及构建和打包离线跟练课。适用于明确请求制作、复现或交付课程；不用于通用 Blender 操作、仅改宣传文案或仅查看已有成品。
---

# Blender AI Motion Studio 课程工作流

从仓库根目录执行。先确认课程 ID、用户需要的成品，以及可用的 Blender 版本。三种任务各走所需的路径，不必每次都渲染、打包。

## 编写或修订课程

- 新课先读[一轮通过的写课要点](../../../docs/FIRST-PASS.md)（第一层，约 1.2k tokens：最小结构、规则与查询方式），再对照一门最接近的 `courses/<id>/<id>.json`；不用先通读 README、`engine/scene.py` 或 COMMANDS.md。按需查第二层/第三层：`python3 scripts/command_quickref.py --list` 列 6 个主题，`--group materials` 打印一组，`--show MATPROP` 只打印一个命令的精确契约与示例（或打开 [COMMAND-QUICKREF.md](../../../docs/COMMAND-QUICKREF.md) 的主题链接）。新课运行 `python studio.py new <id>` 生成课程骨架（含 materials 与 MATNEW/MATCOLOR/MATPROP/MAT 示例）与 catalog-entry.json（默认 furniture / experiment / hidden），只改 `courses/<id>/<id>.json` 即可；拒绝覆盖已有目录。现有操作能实现时，不新增 DSL 指令或复制建模引擎；只有必须新增动词时才改 `engine/scene.py` 并同步补 `engine/command_catalog.py`，再运行 `python3 scripts/doc_contract.py --write`。课内报告写本课 DOCS.md；需要默认 Blender 集成门禁时按 FIRST-PASS 的 course-gate.json 声明，避免每次修改共享索引和运行器。需核对画面表达或 Blender 操作等价性时读 [MODELING.md](../../../docs/MODELING.md)。
- 编辑模式的选择依赖当前模式、活动元素、物体局部坐标和前序拓扑。改动这些条件时，检查实际选区与动作前后的模型；不要用标题、渲染画面或相同选中数量代替几何验证。核对课程已有的 `expect` 断言。
- 在隔离工作区先跑 `python studio.py preview <id> --blender <exe>`（产物固定在 `build/<id>/preview/`；`--dest`/`--version` 仅 `pack` 可用）。预览后每章至少打开一张 `frame-NN.png` 查遮挡：新 `ADD` 的 2 m 坯体常盖住已有模型，先 `G` 移到旁边加工再移回。失败先读 stderr 的 `[studio] ERROR [错误码]` 摘要与 `HINT:`/`LOG:`，按[报错与诊断](../../../docs/ERRORS.md)定位具体步骤、恢复条件或缺失依赖（完整 traceback 在 `studio-error.log`）；不要靠跳过断言宣称成功。

## 原生重放或验证兼容性

- 只要建模重放，就不需要成片：运行 `python engine/native_replay.py courses/<id>/<id>.json --out <id>-replay.py`，再用 `blender -b --factory-startup --python-exit-code 1 --python <id>-replay.py -- --output <新目录>`。脚本和输出路径必须未被占用；不要在现有编辑会话执行。
- 验收至少核对 `replay.json` 的实际 Blender 版本、步骤数、无 `.incomplete`，并重新打开 `model.blend`。需要声称与原导出或另一个 Blender 版本一致时，对照对应课的逐步几何、拓扑和选区；`tests/test_native_replay.py` 的内置夹具不替代这门课的对照。不要把后台脚本重放写成 GUI 快捷键已验证。

## 构建与离线交付

- 需要跟练页和视频时运行 `python studio.py build <id>`。只有要分享素材时才加 `--share` 或选择 `--share gif`、`--share vertical`。
- `python studio.py pack <id> --version V<新版本号>` 从正式构建打包；遇到旧回执、变动的课程/引擎或不匹配的文件，先重建，别手改 `build/` 或混装。不要删除待恢复的 `.publishing` 标记和备份。
- 用产物而非工作树验收：完整解压 ZIP，打开相对路径的 `index.html`；若交付独立回放，从解压结果取出该份 `replay.py` 验证。多版本本地存档可运行 `python scripts/course_library.py`，如用 `pack --dest` 就给生成器同一目录。目录能打开不代表内容已核验。
- 交接记录实际跑过的命令、版本、产物和未验证项。离线打包不等于公开发布，仓库写入和外部分发按用户授权另行处理。
- 源码推送不等于新版课程上线。仅修改站点/播放器时，让 master 的 Pages 自动派生更新，核对实际部署及 published 状态，不重复渲染视频；课程建模或时间轴变化时，按用户已授权范围使用现有课程生产流程生成并登记同版本产物，核对实际在线版本、步骤和章数。不把旧视频配新版几何，不重复询问已明确授权的推送，也不把仅源码提交写成已交付。
