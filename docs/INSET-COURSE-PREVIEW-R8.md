# 第八轮：Goblet 全课程 opt-in add_inset 方形分享预览

> 范围：在第七轮单步预览基础上，把 Goblet 的 4 个 `add_inset` 触发步骤（#12 / #14 / #16 / #18，共 323 帧）以 opt-in 方式接入完整方形分享批量编码；仍不修改默认 `studio.py build --share` / `share.build_share`，不晋升 `replacement_1ring`，不扩大触发集合，不重做 GPU 场景渲染，不引入教学评分。

## 1. 这一步验证什么

第七轮证明了单个 `add_inset` 步骤可以通过生产编码链路且面板外与 plain 帧一致；本轮回答整门课程层面的三个问题：

1. 一次方形批量编码同时产出 35 条分步视频和 `full.mp4` 时，只有 4 个触发的 `add_inset` 步骤改变，其余步骤是否完全不受影响。
2. 全课程同轮 plain 对比下，新增成本是否仍低于 5% 首轮实验目标（非硬门禁）。
3. 编码前是否仍能对全部计划做统一校验，且不新增 GPU 场景渲染。

## 2. 改动

- `engine/detail_inset.py`：新增 `crop_window()`，统一绘制/解码使用的整数源窗；校验增加取整后裁剪窗边界检查（防止取整越界）。
- `engine/share.py`：`_encode_mp4_groups` 增加可选 `inset_plans` / `on_frame` / `stats` 参数；默认 None 时路径和返回契约不变。仅方形输出允许传 inset 计划；只在触发步骤打开一条 `format=rgb24,crop=side:side:x:y` 的小源窗解码流（不改变其他步骤解码路径），逐帧在生产 `square_frame` 结果上调用 `detail_inset.apply_inset`。新增 opt-in `encode_square_with_merged_inset(...)`：启动任何 ffmpeg 前统一校验所有 `add_inset` 计划（动作/边界/倍率/HUD/操作卡），拒绝替换类动作；返回逐步骤帧数、合并帧数和逐帧计时统计。`build_share` 未调用新入口。
- `tools/inset_course_preview.py`（新）：读取影子报告，默认选取全部 `add_inset` 触发步骤；同一进程内先后运行 plain 与 opt-in 全课程方形批量编码，验证面板外帧一致、未触发步骤文件字节一致、触发步骤文件变化、成片探测、性能墙钟与逐帧叠加/读取成本，并写入 JSON 证据。
- `tests/test_detail_inset.py`：新增 1 项合成课程批量测试，验证仅目标步骤变化、非目标步骤解码视频/音频流一致、目标步骤音频不变、替换计划在任何 ffmpeg 启动前被拒绝。
- `tests/test_inset_course_preview.py`（新，2 项）：验证 Goblet 默认选择 `[12,14,16,18]` 且全部为 `add_inset`，以及 T-shirt #29 替换步骤被拒绝。两个测试套件均已注册进 fast gate。

## 3. 真实结果（Goblet，35 步 / 2931 帧 / 97.7s）

证据：[`inset-course-preview-goblet-square.json`](media/evidence/inset-course-preview-goblet-square.json)。

| 项目 | 结果 |
| --- | --- |
| 选定步骤 | #12 / #14 / #16 / #18，共 323 帧（84+84+77+78） |
| 预检 | 方形 `layout_preflight` 218.29ms；4 份 Inset 计划校验 305.13ms；全部通过 |
| 面板外一致性 | 323/323 帧与同帧 plain 方形合成逐字节一致；面板内 323/323 帧发生变化 |
| 未触发步骤 | 31/31 个 `step-NN.mp4` 与 plain 输出字节完全一致 |
| 触发步骤 | 4/4 个文件与 plain 不同（#12 229,754→267,952；#14 252,248→268,367；#16 195,010→215,505；#18 236,538→249,863 bytes） |
| 成片探测 | plain / inset 均 1080×1080、30fps、2931 帧、97.7s、H.264/yuv420p + AAC；`full.mp4` 6,878,618→7,000,097 bytes（+1.74%） |
| 同轮墙钟 | plain 51.031s vs inset 51.691s，delta **+0.660s（+1.294%）**，低于 5% 首轮实验目标 |
| 逐帧叠加 | 中位 1.772ms，P95 3.471ms，总计 680.8ms |
| 源窗读取 | 中位 0.023ms，P95 0.034ms，总等待 57.5ms（小源窗解码与舞台解码并行，读等待被重叠） |
| 额外 GPU 场景渲染 | 0 |

说明：修正过一个实际问题——直接对 yuv420p 源裁奇数尺寸源窗会被 ffmpeg 自动取偶导致帧读取错位；改为先 `format=rgb24` 再裁切后，4 个步骤的源窗帧数与舞台流一致（323/323）。性能数字来自同一进程同轮对比；5% 是首轮实验目标，不是生产门禁，跨环境/并发负载下仍需复测。

## 4. 边界与未决风险

- **仍只是显示放大**：所有面板复用已有 960×810 主视频像素源窗，没有原生高分辨率几何细节重渲染。
- **默认生产路径未改**：`build_share` / `studio.py build --share` 仍不调用 opt-in 入口；触发集合、`replacement_1ring`、全课程默认重渲染均未改变。
- **仅 Goblet 4 个 add 步骤验证**：T-shirt / Skirt 的替换/上下文步骤未准入；旧圆标绘制阶段控制仍未实现。
- **四维人工教学评价仍待完成**：第六轮连续 A/B 片段仍是人工评审载体；本轮只验证工程一致性、成本和可重复性，不宣称学习效果提升。
- **并发/单核环境风险**：小源窗解码与舞台解码是并行进程；多核环境墙钟增量约 1.3%，单核或高并发下可能接近叠加成本上限（约 0.68s/51s，仍低于 5% 目标），正式接入前需在目标机器复测。

## 5. 复现

```bash
# 单元测试（本轮 + 第七轮共享内核 + 影子/反事实/连续片段）
python3 -m unittest tests.test_inset_course_preview tests.test_detail_inset \
  tests.test_semantic_inset_shadow tests.test_semantic_inset_counterfactual \
  tests.test_semantic_inset_clip_ab -v

# 全课程 opt-in 预览（从已有 Goblet lesson.mp4 与影子报告生成证据 JSON）
python3 tools/inset_course_preview.py \
  --course-dir build/goblet/output/goblet \
  --shadow-json docs/media/evidence/semantic-inset-goblet.json \
  --json docs/media/evidence/inset-course-preview-goblet-square.json
```

默认生产路径复现（不启用 Inset）：

```bash
python studio.py build courses/goblet/goblet.json --share
```
