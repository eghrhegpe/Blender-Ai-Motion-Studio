# 第九轮：Goblet opt-in add_inset 可播放预览包与清单

> 范围：在第八轮全课程 opt-in 方形编码工具上增加可选 `--out-dir`，把已通过一致性验证的预览输出保留为可播放的方形分享包（35 条分步 MP4 + `full.mp4` + `manifest.json` + `使用说明.txt`）。默认 `studio.py build --share` / `share.build_share` 仍未改动；不晋升 `replacement_1ring`，不扩大触发集合，不重做 GPU 场景渲染，不引入教学评分；预览包不进入站点或 release。

## 1. 这一步解决什么

第八轮证明全课程 opt-in 编码可行，但编码产物在临时目录中随验证结束被删除，人工评审没有可直接播放的预览包。本轮把第八轮工具的输出沉淀为可复现的预览目录，同时保持只读、可验证、不覆盖已有文件：

- `--out-dir` 必须是不存在或空目录；非空目录直接 `FileExistsError` 拒绝，避免覆盖用户文件。
- 只有全部编码与一致性检查通过后才复制文件并写清单；如果中途失败，不会留下半成品发布目录。
- `manifest.json` 标记 `experimental=true`、`default_production_path=false`、`human_teaching_review=pending`，并记录每个分步文件的帧数、字节数、时长与 `detail_inset` 标记，以及合并版探测信息、选定计划和触发步骤。
- `使用说明.txt` 说明这是 opt-in 实验包、面板只是显示放大、非默认生产输出。

## 2. 改动

- `tools/inset_course_preview.py`：新增 `publish_package()`、`--out-dir` 参数与 `published_package` 证据字段；打印发布路径与清单校验结果。默认不传 `--out-dir` 时行为与第八轮保持一致（临时目录验证后清理）。
- `tests/test_inset_course_preview.py`：新增发布封装测试（写入清单、复制步骤/合并文件、`detail_inset` 标记、字节数一致、非空目录拒绝且不改已有文件）。

## 3. 真实结果

证据：[`inset-course-preview-goblet-square-published.json`](media/evidence/inset-course-preview-goblet-square-published.json)。生成命令：

```bash
python3 tools/inset_course_preview.py \
  --out-dir build/goblet/inset-preview-r9 \
  --json docs/media/evidence/inset-course-preview-goblet-square-published.json
```

| 项目 | 结果 |
| --- | --- |
| 发布包 | 35 条分步 MP4 + `full.mp4` + `manifest.json` + `使用说明.txt`（共 38 个文件） |
| 触发步骤 | #12 / #14 / #16 / #18，共 323 帧；manifest 中 `detail_inset=true` 的步骤正好这 4 步 |
| 清单校验 | `manifest_steps=35`，35 个步骤字节数全部与发布文件一致 |
| 面板外一致性 | 323/323 帧与同帧 plain 方形合成逐字节一致；面板内 323/323 帧变化 |
| 未触发步骤 | 31/31 个分步 MP4 与 plain 字节一致 |
| 合并成片 | `full.mp4` 7,000,097 bytes、2931 帧、97.7s、1080×1080、H.264/yuv420p + AAC |
| 同轮墙钟 | plain 50.115s vs inset 50.728s，delta **+0.613s（+1.224%）**，低于 5% 首轮实验目标（非硬门禁） |
| 逐帧叠加 | 中位 1.702ms，P95 3.252ms，总计 607.1ms |
| 源窗读取 | 中位 0.022ms，P95 0.036ms，总等待 93.7ms（与舞台解码并行） |
| 额外 GPU 场景渲染 | 0 |

说明：`build/goblet/inset-preview-r9/` 是本地生成产物，未纳入版本控制；`full.mp4` 与第八轮证据中的 `full.mp4` 字节数一致（7,000,097 bytes）。`full.mp4` 可直接播放审阅，分步片段可按 manifest 定位触发步骤。

## 4. 边界与未决风险

- **仍只是显示放大**：面板复用 960×810 主视频像素，没有原生高分辨率几何细节重渲染。
- **默认生产路径未改**：`build_share` / `studio.py build --share` 仍不启用 Inset，预览包也不被站点或 release 引用。
- **仅 Goblet 4 个 add 步骤**：`replacement_1ring` / `replace_builtin_detail` / `ring_context` 继续暂缓，等待旧圆标绘制阶段控制。
- **人工教学评价仍待完成**：本包提供连续可播放审阅材料，但四维教学评分尚未完成，不宣称学习效果提升。
- **单核/高并发风险**：源窗解码与舞台解码是并行进程，多核环境墙钟增量约 1.2%；单核或高负载下可能接近叠加成本上限，正式接入前需在目标机器复测。

## 5. 复现

```bash
# 单元测试（选择、发布封装、共享内核、影子/反事实/连续片段）
python3 -m unittest tests.test_inset_course_preview tests.test_detail_inset \
  tests.test_semantic_inset_shadow tests.test_semantic_inset_counterfactual \
  tests.test_semantic_inset_clip_ab -v

# 重新生成预览包（out-dir 需不存在或为空）
python3 tools/inset_course_preview.py \
  --course-dir build/goblet/output/goblet \
  --shadow-json docs/media/evidence/semantic-inset-goblet.json \
  --out-dir build/goblet/inset-preview-r9-new \
  --json docs/media/evidence/inset-course-preview-goblet-square-published.json
```

默认生产路径复现（不启用 Inset）：

```bash
python studio.py build courses/goblet/goblet.json --share
```
