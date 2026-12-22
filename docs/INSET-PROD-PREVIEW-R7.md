# 第七轮：add_inset 单步生产预览原型（opt-in）

> 范围：只把 `add_inset`（Goblet #12「挤出梗身下段」）放进真实方形分享编码链路做一次单步预览；不修改默认 `studio.py build --share` / `share.build_share` 路径，不晋升 `replacement_1ring` / `replace_builtin_detail` / `ring_context`，不扩大触发集合，不重渲染整门课程，不建立新的布局/渲染抽象，不引入自动教学评分。

## 1. 这一步验证什么

第五/六轮已经回答了静态帧与连续片段的表达差异；本轮只验证工程上能否把单个 `add_inset` 步骤送进生产分享编码，同时满足：

1. 编码前完成真实方形布局预检与 Inset 计划校验，失败时在启动 ffmpeg 之前拒绝。
2. 与生产默认方形路径保持同一舞台/合成/编码/音频切片契约，面板外像素与生产 plain 方形帧逐帧一致。
3. 复用已渲染的 960×810 主视频帧，不额外做 GPU 场景渲染；量化单步与整课的增量成本。

## 2. 改动

- `engine/detail_inset.py`（新）：引擎侧共享校验/绘制内核。`apply_inset` 负责将主视频源窗粘贴到方形帧并绘制统一描边/倍率标签；`validate_add_inset_plan` 只接受 `add_inset` + `square`，检查标题/步骤、placement 与主视频裁剪边界、`display_magnification` 与几何的一致性（容差 0.08）、影子碰撞字段，并逐 local 帧调用 `render_plan.square_layout` 检查所有 HUD 区域；同时通过 `op_hud_zone_master` 复用 `render_plan.op_hud_layout()` + `master_shell_plan().region("op_hud")` 的真实操作卡矩形，拒绝与烘焙操作卡重叠。替换类动作（`replacement_1ring` / `replace_builtin_detail` / `ring_context`）在启动编码器前明确拒绝。
- `engine/share.py`（改，新增 opt-in 入口）：`encode_square_inset_preview(video, plan, path, total, meta, inset_plan, on_frame=None)`。在启动 ffmpeg 前做计划校验；视频侧使用与 `encode_square` 相同的 ffmpeg 舞台裁切/缩放流，同时只为目标步骤打开一路 960×810 原始主帧解码流；逐帧调用 `square_frame` 后叠加 `detail_inset.apply_inset`；复用现有 `_start_mp4`/音频切片/收尾逻辑。默认 `build_share` 不调用它。
- `tools/semantic_inset_shadow.py`（改）：`apply_inset` 与 `_op_hud_zones` 委托 `engine/detail_inset.py`，消除影子/生产两套绘制与操作卡区域推导；影子报告和触发结果不变。
- `tools/inset_production_preview.py`（新）：第七轮 opt-in CLI。从第五轮影子报告取单个 `add_inset` 计划，运行 `share.layout_preflight` 与 `detail_inset.validate_add_inset_plan`，调用 `encode_square_inset_preview` 生成单步视频，同时校验：面板外与生产 plain 方形帧逐字节一致、面板内确实变化、与第六轮 PIL 舞台参考的像素差异、单步墙钟与 plain 方形对比、额外原始主帧解码基准、按触发帧的整课边际成本投影。不修改触发集合与生产默认渲染。
- `tests/test_detail_inset.py`（新，8 项）：覆盖绘制不修改原图、从主帧重建 1080×880 舞台、合法 `add_inset` 校验、替换/碰撞标记/边界/倍率/表面/步骤拒绝、真实烘焙操作卡区域碰撞与无操作卡放行、替换计划在 ffmpeg 启动前拒绝、从影子报告提取 Goblet step 12 并拒绝 T-shirt step 29。已注册进 `run_tests.py` fast gate。
- `.gitignore`（改）：放行 `docs/media/evidence/inset-prod-preview-*.mp4`。

## 3. 真实结果（Goblet #12，方形）

证据：[`inset-prod-preview-goblet-step12-square.json`](media/evidence/inset-prod-preview-goblet-step12-square.json) 与 [`inset-prod-preview-goblet-step12-square.mp4`](media/evidence/inset-prod-preview-goblet-step12-square.mp4)。

| 项目 | 结果 |
| --- | --- |
| 计划 | `add_inset`，placement `{x:603.0, y:61.9, size:264}`，主帧源窗 `[444.13, 345.76, 55.74]`，`x4.21` |
| 预检 | 方形 `layout_preflight` 205.79ms 通过；`inset_validate` 58.69ms 通过（逐 local 帧 HUD + 操作卡矩形） |
| 替换拒绝 | `replacement_1ring` / `replace_builtin_detail` 在启动 ffmpeg 前拒绝 |
| 输出探测 | 1080×1080、30fps、84 帧、2.8s、H.264/yuv420p + AAC，267,952 bytes |
| 面板外一致性 | 84/84 帧与生产 plain 方形帧逐字节一致 |
| 面板内变化 | 84/84 帧发生变化 |
| 与第六轮参考的差异 | 84 帧平均通道差 0.7671/255，最大 69，差值 >8 的采样占比 0.2126% |
| 单步墙钟 | inset 2.130s vs plain 1.121s，delta +1.009s（+90.0%，单步含固定启动与额外解码流，不作为门禁） |
| 逐帧叠加 | 中位 2.094ms，P95 2.729ms（84 帧总计 189.6ms） |
| 额外主帧解码基准 | 84 帧 0.410s，4.883ms/帧 |
| 整课边际投影 | `(4.883 + 2.094) × 323 = 2.254s`，相对 66.244s 参考墙钟 **3.403%**（<5% 首轮实验目标，非硬门禁） |
| 额外 GPU 场景渲染 | 0 |

差异口径：生产预览的舞台由 ffmpeg 裁切/缩放流生成，第五/六轮影子参考用 PIL LANCZOS 重建舞台，所以本轮**不宣称与第六轮影子画面逐字节一致**；报告改为给出面板外生产不变量（84/84 精确一致）与对第六轮参考的像素差异统计（平均 <1/255，最大差集中在高对比边缘）。面板内容使用同一个 `detail_inset.apply_inset` 内核绘制。

## 4. 边界与未决风险

- **仍只是显示放大**：源窗 55.74px → 面板 264px 是 4.74× 显示上采样，复用 960×810 已渲染主帧，没有新增原生高分辨率几何细节。
- **默认生产路径未改**：`build_share` / `studio.py build --share` 不调用新入口；本轮没有全课程重新渲染，也没有改动触发集合。
- **替换类能力继续暂缓**：旧圆标仍需要 `film.py` / `overlay.py` 在绘制阶段条件化，当前只用单步前帧覆盖的离线对照方法不能进入生产。
- **人工教学评价仍待完成**：第六轮三段连续 A/B 的四维人工评审（辨认、邻接、前后变化、是否重看）仍为 `pending_human_review`；本预览不宣称学习效果提升。
- **性能投影不是生产门禁**：参考墙钟来自不同环境/阶段；单步短编码的固定启动开销会放大百分比，整课投影按触发帧边际成本估算，后续接入整课分享编码时需再测真实增量。

## 5. 复现

```bash
# 单元测试（本轮 + 影子/反事实/连续片段）
python3 -m unittest tests.test_detail_inset tests.test_semantic_inset_shadow \
  tests.test_semantic_inset_counterfactual tests.test_semantic_inset_clip_ab -v

# 重新生成单步预览与报告（只读复用 Goblet 已构建产物与第五轮影子报告）
python3 tools/inset_production_preview.py \
  --course-dir build/goblet/output/goblet \
  --shadow-json docs/media/evidence/semantic-inset-goblet.json \
  --step 12 \
  --out docs/media/evidence/inset-prod-preview-goblet-step12-square.mp4 \
  --json docs/media/evidence/inset-prod-preview-goblet-step12-square.json

# 探测成片
ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,pix_fmt -show_entries format=duration \
  -of json docs/media/evidence/inset-prod-preview-goblet-step12-square.mp4
```
