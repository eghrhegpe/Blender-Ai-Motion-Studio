# 第十轮：Inset 计划来源绑定（Provenance）与 T-shirt-d #27 全课程预览

> 实验记录 · 当轮原始验收说明，不代表当前版本。

> 范围：在 Inset 预览工具启动 ffmpeg 之前，强制证明影子报告属于当前课程构建与当前 engine/pipeline；补齐 T-shirt-d #27 第二门真实课程全课程方形预览。默认 `studio.py build --share` / `share.build_share` 未改；`replacement_1ring` 未晋升；不修改 `film.py`/`overlay.py` 主画面绘制；不新增布局/渲染抽象。

## 1. 这一步解决什么

旧影子报告只包含几何计划，无法证明它来自当前 `lesson.meta.json` / `lesson.ir.json` / `mesh.json` / `topology.json` / `lesson.mp4`，也没有绑定生成这些数据的构建身份。课程重建、步骤变化或引擎变化后，旧计划仍可能通过几何校验，却裁剪到错误区域。

本轮新增 `engine/inset_provenance.py`，复用项目已有 `build-inputs.json` 合约（`course_sha256`、`engine`、`pipeline_sha256`、`artifacts`）：

- `build_provenance(course_dir, build_inputs=None, repo_root=None)`：读取并校验 `build-inputs.json`（schema `inset-provenance-v2`）；**从磁盘重新计算** `lesson.meta.json`、`lesson.ir.json`、`mesh.json`、`topology.json`、`lesson.mp4` 的实际 SHA256；要求 `lesson.mp4` 与回执 `artifacts["lesson.mp4"]` 一致、`built.sha256` 与 `course_sha256` 一致；从回执的 `engine` 映射中按运行时依赖闭包计算规范化 `engine_sha256`，另记录规划器静态源码身份 `planner_sha256` 与 `pipeline_sha256`。
- `validate_provenance(report, current)`：缺失、格式错误或与当前构建不一致的 provenance 一律拒绝。
- `runtime_engine_modules(repo_root)`：从预览/编码入口用 AST 自动探测静态 import 闭包，实际得到 10 个 engine 模块；`planner_source_files(repo_root)` 则从 `tools/semantic_inset_shadow.py` 自动探测 `tools/` 与 `engine/` 两套命名空间的 import 闭包（包含 `tools/composition_shadow.py`、`engine/detail_inset.py`、`engine/render_plan.py` 等，排除验证器 `inset_provenance` 本身），计算 `planner_sha256`。`validate_runtime_identity(provenance, repo_root)` 要求运行时闭包模块、规划器源码闭包与 `studio.py` 的哈希全部等于报告身份；无关的 engine 研究模块变化不再迫使课程重建。
- 新增共享入口胶水 `tools/inset_preview_shared.py`：`verify_preview_report()` 统一执行「重算构建身份 → 校验报告 → 校验运行时身份」，`default_shadow_report()` 按 `--course-dir` 自动探测 `docs/media/evidence/semantic-inset-<course>-provenance.json`（缺失时回退旧报告，让 provenance 校验报出清晰错误）。
- 影子报告生成时写入 `provenance` 字段；`inset_course_preview.py` 与 `inset_production_preview.py` 复用共享门禁，在布局预检、计划校验和任何 ffmpeg 启动之前独立重新计算并核验；`--shadow-json` 可省略。

## 2. 改动清单

- 新增 `engine/inset_provenance.py`：独立构建身份采集与校验函数。
- 修改 `tools/semantic_inset_shadow.py`：`analyze_course()` 输出顶层 `provenance`。
- 修改 `tools/inset_course_preview.py`：编码前 provenance 门禁；证据 JSON 记录 `provenance` 与 `validation.provenance_verified`；默认影子报告改为 `semantic-inset-goblet-provenance.json`。
- 修改 `tools/inset_production_preview.py`：单步入口同样在编码前核验 provenance 与运行时身份。
- 新增 `tests/test_inset_provenance.py`（20 项）：覆盖文件变化、回执不一致、缺少/畸形 provenance、同标题不同来源、runtime 依赖闭包范围、无关 engine 文件不误伤、渲染依赖变化被拒、规划器源码变化被拒、静态闭包禁止动态/相对导入以防 AST 漏检（含 tools/ 规划器依赖的反事实注入与包限定导入发现）、共享门禁与影子报告自动探测，以及失败时 ffmpeg/布局预检均未启动。
- 修改 `tests/test_semantic_inset_shadow.py`：夹具提供 `build-inputs.json`，断言报告携带 provenance。
- 不修改 `run_tests.py`：测试由仓库的模块元数据/约定自动发现，未加特殊指令即为普通 fast unit 测试；同样不修改 `docs/INDEX.md`、`docs/RENDER-PLAN.md`、`docs/PERFORMANCE-LOG.md`，详细证据只放在本自动发现报告。
- 新增 `docs/media/evidence/semantic-inset-goblet-provenance.json`、`docs/media/evidence/semantic-inset-tshirt-d-provenance.json`：带来源身份的新影子报告（历史报告保留不动）。
- 新增 `docs/media/evidence/inset-course-preview-goblet-square-provenance.json`、`docs/media/evidence/inset-course-preview-tshirt-d-square-provenance.json`：最新 master 构建上的全课程预览证据（由自动探测影子报告的命令生成）。

## 3. 真实结果

### 3.1 旧报告被拒之门外

用第九轮旧报告对旧构建运行新预览工具：

```text
detail_inset.DetailInsetError: missing inset provenance in shadow report; regenerate the report
```

未写出 JSON，未进入布局预检或 ffmpeg。对应单元测试还显式 mock `subprocess.Popen` 与编码函数并断言未调用。

### 3.2 Goblet（新构建，带 provenance）

- 新构建回执（构建时 HEAD `22ef076`（其后 `1e01fa2` 仅 CI workflow 变更），含闭包守卫与远端课程旁白修正）：`lesson.mp4` 11201952 bytes；`engine` 71 个文件；`course_sha256` 前缀 `f4dd1ac12f63`、运行时 `engine_sha256` 前缀 `a48db6c6144d`、`planner_sha256` 前缀 `78053bbee609`、`pipeline_sha256` 前缀 `5957539d1c58`；开启 `provenance` 的阴影报告触发步骤仍为 `#12 / #14 / #16 / #18`，动作全部 `add_inset`。影子报告、构建回执与预览报告三处身份重算完全一致。
- 全课程预览：35 步 / 2931 帧 / 97.7s；触发 4 步 323 帧。
- 面板外一致：323/323；面板内变化：323/323；未触发步骤：31/31 分步 MP4 与 plain 字节一致；触发步骤文件全部不同。
- 合并视频：1080×1080、30fps、H.264/yuv420p + AAC，2931 帧。
- 同轮墙钟（最新构建重建，共享云主机）：plain 50.034s → inset 49.523s（-0.511s / -1.022%）；逐帧叠加总计 595.4ms（中位 1.671ms，P95 2.869ms）；源窗读取总计 53.3ms；额外 GPU 场景渲染 0。负墙钟差来自同机并发负载波动，不进入 5% 硬门禁。
- 证据：`docs/media/evidence/inset-course-preview-goblet-square-provenance.json`。

### 3.3 T-shirt-d #27（第二门真实课程）

- 新构建（`1771bce` 构建；合并后 `22ef076` 的 T-shirt-d 课程源与 engine 闭包未变，重算身份仍与三份证据一致）：`course_sha256` 前缀 `1b931002f037`，运行时 `engine_sha256` 前缀 `a48db6c6144d`、`planner_sha256` 前缀 `78053bbee609`、`pipeline_sha256` 前缀 `5957539d1c58`；49 步 / 240 暂停点；方形完整输出 4198 帧 / 139.933s / 1080×1080 / 30fps / H.264/yuv420p + AAC。影子报告、构建回执与预览报告三处身份重算完全一致。
- 影子报告触发 `#27 / #29 / #31`：`#27` 为 `add_inset`（沿领口挤出简洁领边，93 帧，源窗 `[218.69, 128.71, 98.65]`，倍率 `×2.379`，placement `(603.0, 61.9, 264)`）；`#29/#31` 仍为 `replace_builtin_detail` 并拒绝准入。
- 全课程预览只选 `#27`：面板外 93/93 帧一致；面板内 93/93 帧变化；未触发步骤 48/48 分步 MP4 与 plain 字节一致；触发步骤文件不同；完整视频探针帧数/音频/编码通过。
- 同轮墙钟（最新构建重建，共享云主机）：plain 65.304s → inset 65.485s（+0.181s / +0.277%）；逐帧叠加总计 166.0ms（中位 1.670ms，P95 2.732ms）；源窗读取总计 2.1ms；额外 GPU 场景渲染 0。逐帧叠加成本仍是稳定可复现的增量。
- 证据：`docs/media/evidence/inset-course-preview-tshirt-d-square-provenance.json`。

### 3.4 墙钟测量结论

同一共享云主机上跨多次构建观察到 `wall_delta_percent` 在 `-4.1%`～`+12.1%` 之间波动（最新一次为 Goblet `-1.022%`、T-shirt-d `+0.277%`）；而同轮逐帧叠加总耗时稳定（Goblet 约 0.61s，T-shirt-d 约 0.17s），读取等待也仅在毫秒级。说明共享云主机上的整课墙钟差主要被并行编码负载噪声淹没（约 ±2–3s 波动），不能把单次 5% 当作已证明的稳定门禁；生产性能以目标机器/隔离环境复测为准。

## 4. 交接状态（已完成 / 已验证 / 尚未验证）

> 交接口径：只有“尚未验证”才进入下一轮待办；“已完成”已合入主线并有代码与证据，不得重复列为待修。

### 4.1 已完成（已合入主线，不在待办）

- Inset provenance v2：绑定课程构建产物、`build-inputs.json`、运行时 engine 闭包、规划器完整静态源码闭包与 `studio.py`，两个预览入口在任何 ffmpeg 之前统一 fail-closed；旧报告与任意身份不一致均拒绝。
- 规划器完整静态依赖闭包：覆盖 `tools/semantic_inset_shadow.py`、`tools/composition_shadow.py` 及 engine 依赖；支持包限定导入发现；`static_import_violations()` 对动态/相对导入显式拒绝，并有反事实测试。
- 生产采样端点契约：`courses/lathe_intent/variants/lathe_intent.py::dense_samples()` 已闭合显式终点 `top - 0.015`（保留 `np.arange` + 追加，未替换为 `linspace`）；见 `courses/lathe_intent/README.md` 第 8 节。九形状真实 Blender 几何检查 9/9；0.01 m 与 0.005 m 覆盖验收 9/9；0.001 m 压力层 8/9（唯一失败 `blind_lower_sharp_waist` P95 0.0061 > 0.006，保留为压力预警）。该 P0 已完成，不再列为未解决风险。

### 4.2 已验证（本轮有执行证据）

- 文件级失效：meta / ir / mesh / topology / lesson.mp4 任一变化都会使旧报告被拒绝（单元测试）。
- 回执级失效：`build-inputs.json` 的 `lesson.mp4` 与实际文件不一致、缺少回执、缺少 provenance、格式错误、同标题不同构建均被拒绝。
- 运行时身份：当前运行时依赖闭包（10 个 engine 模块）、规划器静态源码闭包（`tools/semantic_inset_shadow.py` + `tools/composition_shadow.py` + 引擎依赖）或 `studio.py` 与报告不一致会被拒绝；无关的 engine 研究模块变化不触发重建。
- 真实双课程链路：合并后 HEAD `22ef076`（其后 `1e01fa2` 仅 CI workflow 变更）上 Goblet 重新构建并刷新影子报告与完整方形预览编码；T-shirt-d 在 `1771bce` 构建，合并后课程源与 engine 闭包未变，重算三处身份仍一致。重算 `build_provenance()` 与影子报告 `provenance`、预览报告 `provenance` 逐字段相等（`engine_sha256` 前缀 `a48db6c6144d`、`planner_sha256` 前缀 `78053bbee609`、`pipeline_sha256` 前缀 `5957539d1c58`；Goblet `course_sha256` 前缀 `f4dd1ac12f63`、T-shirt-d 前缀 `1b931002f037`）。
- 自动化门禁：`tests.test_inset_provenance` 20 项、`tests.test_semantic_inset_shadow` 8 项通过；fast gate 702 项通过（在 `1e01fa2` 上执行；之后仅 CI 文件变更，受影响生产配置测试 7 项补跑通过）。
- 失败路径：所有失效测试通过 mock 断言 `subprocess.Popen`、布局预检和编码函数均未调用。
- 默认生产路径：`studio.py build --share` / `share.build_share` 未修改；Inset 仍为 opt-in。

### 4.3 尚未验证 / 仍需后续处理

- 人工教学评价仍为 `pending_human_review`；不宣称学习效果提升。
- 远端 Actions 本轮未独立核验，不记为已通过。
- 面板复用 960×810 主视频像素，仅显示放大，没有原生高分辨率细节。
- 共享云主机整课墙钟差观察范围 -4.1%～+12.1%，而逐帧叠加总耗时稳定（Goblet 约 0.61s、T-shirt-d 约 0.18s）；5% 不是硬门禁，需在目标机器/隔离环境复测墙钟。
- `replacement_1ring` / `replace_builtin_detail` 仍等待 `film.py` / `overlay.py` 绘制阶段条件化；A′ 生产优化暂缓。
- 1 mm 覆盖证书可信度（特征宽度、峰值位置容差、采样间距关系）仍需独立研究；多尺度共识仍有拒绝与歧义问题。
- provenance 的 AST 静态闭包不能自动覆盖动态加载；当前策略是守卫测试拒绝，未来如确需动态加载必须显式登记并升级身份机制。`build-inputs.json` 的完整生成契约仍依赖 `studio.py`，本轮只读复用。

## 5. 复现

```bash
# 1) 在最新 master 工作树中准备 Blender（示例路径）
export MOTION_STUDIO_BLENDER=/home/user/bin/blender

# 2) 重新构建两门真实课程（生成与当前 engine/pipeline 匹配的 build-inputs.json）
python3 studio.py build goblet --blender "$MOTION_STUDIO_BLENDER"
python3 studio.py build tshirt-d --blender "$MOTION_STUDIO_BLENDER"

# 3) 生成带 provenance 的影子报告
python3 tools/semantic_inset_shadow.py \
  --course-dir build/goblet/output/goblet \
  --json docs/media/evidence/semantic-inset-goblet-provenance.json
python3 tools/semantic_inset_shadow.py \
  --course-dir build/tshirt-d/output/tshirt-d \
  --json docs/media/evidence/semantic-inset-tshirt-d-provenance.json

# 4) 全课程 opt-in 方形预览（任何编码前先验证 provenance）
#    --shadow-json 可省略：按 --course-dir 课程名自动探测 semantic-inset-<course>-provenance.json
python3 tools/inset_course_preview.py \
  --course-dir build/goblet/output/goblet \
  --json docs/media/evidence/inset-course-preview-goblet-square-provenance.json
python3 tools/inset_course_preview.py \
  --course-dir build/tshirt-d/output/tshirt-d \
  --steps 27 \
  --json docs/media/evidence/inset-course-preview-tshirt-d-square-provenance.json

# 5) 相关测试
python3 -m unittest tests.test_inset_provenance tests.test_inset_course_preview \
  tests.test_detail_inset tests.test_semantic_inset_shadow \
  tests.test_semantic_inset_counterfactual tests.test_semantic_inset_clip_ab \
  tests.test_dependency_boundary -v
python3 run_tests.py --fast

# 6) 报告无需集中登记，自动发现列表：
python3 scripts/course_docs.py --media | grep report-inset-r10
```
