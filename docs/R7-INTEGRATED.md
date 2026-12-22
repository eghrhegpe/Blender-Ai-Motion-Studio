# R7 渐进式几何引擎与实践工作台 · 集成收口

基线 `master@71525a7`，已合并收口时的最新 `origin/master@0038821`（含上游参数实验室、研究模式实践工作台与雨伞/新材料命令）。本文件是第七轮三路实验与工程契约修复的唯一最终口径；
A/B/C 各自的过程文档（`R7-A-PROGRESSIVE.md`、`R7-B-CODEC.md`、`R7-C-PRACTICE-LAB.md`）中
与本文冲突的旧数字/旧限制，以本文为准确认。

> **R8 勘误与范围说明（2026-12-22，只读复核后修正）**
> 1. 本文“首屏数据 −70% / −89.6%”只统计 `practice/<cid>/lesson.data.js`（含 preview、chunk0、steps 元数据）；**不含**共享 `player.js`、`viewer.css`、`lesson.mp4` 与按需 chunk。全量首屏解码口径见 §一 新增行。
> 2. 表内 brotli 均为 **quality 11**（`tools/r7_verify.py`）；`R7-B-CODEC.md` / `r7-codec-bench.json` 的 B 路基线 brotli 为 **quality 9**（`tools/geometry_codec_bench.py`），两组数字不可跨表混比。
> 3. JS heap 只在首帧可交互时点取一次 `JSHeapUsedSize`，**不是全程峰值**。
> 4. 浏览器参数试验只实测了首个变换步（两门均为 S）与 SOLID 只读降级；G/R 是代码支持，不是浏览器实测覆盖。
> 5. 受控课程以 `courses/manifest.json` 为准共 **24** 门（formal 12 / baseline 2 / experiment 10；可见 14）；旧“19 门”已删除。
> 6. 本文保留 **R7 验收时点** 的构建/性能数字（chair 7 块等）；R8 已加入小课程单体内嵌门槛（≤12 步或单片几何 <200KB），chair 不再生成外部 chunk（单块 data 116,626B），goblet 仍分块。当前行为与 R8 指标见 `r8-audit/R8-READONLY-AUDIT.md`（对话产物，不入库）。

## 一、结论先行

| 验收项（建议值） | 结果 | 证据 |
| --- | --- | --- |
| 几何切片 `lesson.data.js` −70%（**仅切片口径，非整页首屏**） | goblet raw **−89.6%** / gzip −85.7% / brotli(q11) −82.7%；chair raw **−64.9%** / gzip −58.4% / brotli(q11) −53.6%；只含 base 整文件（含 preview/chunk0/元数据），不含 shared player/CSS/mp4/chunks | `docs/media/evidence/r7-integration.json` |
| 首屏全量解码（frame：`viewer.css + lesson.data.js + player.js`） | goblet 535,366 / 3,793,310 B = **−85.9%**；chair 186,707 / 200,257 B = **−6.8%**；共享 `player.js` +63.6%、`viewer.css` +48.0% 已计入（33,120+386,177+116,069；基线 22,385+3,699,961+70,964） | `r7-integration.json` 首屏资源项 + `r7-baseline/baseline-metrics.json` 复算；R8 另实测 learn 外层+frame 整页解码 goblet 583,565B / chair 234,903B |
| 首帧可交互 −50% | goblet desktop **−60.7%**、mobile **−51.3%**；chair mobile −36.7%、desktop −21.1%（R7 时点，R8 布局改动后会变化） | 同上，Chromium 1440×900 / 390×844 |
| 首帧可交互时点 JS heap 单次快照 −50%（**非全程峰值**） | goblet **−73.8% / −73.7%**；chair −6.6% / −5.7%（chair 基线本身仅约 3.1MB，合并上游工作台脚本后增量很小） | 同上，首帧可交互时 `JSHeapUsedSize` 单点读取，非峰值 |
| 缓存命中随机跳步 <100ms | **未达 <100ms**：缓存命中 146–162ms，但零 chunk 网络请求，相对基线跳步 **−58.3%~−72.2%**（4 个视口 1−命中/基线） | 同上；耗时含浏览器 `<video>` seek 与进度刷新 |
| 几何还原误差 0 | **0**：构建期 base+全部分块逐值深比较，不一致即中止；单测覆盖篡改拒绝 | `tests/test_lesson_chunks.py` |
| 新课程额外维护文件 0 | **0**：分块/面板/清单均由构建期自动生成；受控输入只用一份 `courses/manifest.json` | `scripts/course_catalog.py` |
| 横向溢出 0 | **0px**（4 个视口全部） | `r7-integration.json` |
| 离线契约不变 | `site_build --check` 与测试保持；monolithic 播放器字节与 base/chunk 双链路 | `tests/test_viewer_split.py` 等 |

**没有达到的部分要直说**：`chair` 的几何切片 raw 只降到 64.9%（合并上游契约字段后比合并前的 69.5% 略高），
按首屏全量解码口径只降 **6.8%**（共享 `player.js` 增长 63.6% 抵消了小课程的切片收益）；
缓存命中端到端 146–162ms，未进 100ms（瓶颈是视频 seek，不是分块读取）；大课程 `goblet` 冷跳
1→34 为 426–458ms，仍略慢于基线 350–421ms（约 +9%~+22%；目标块 chunk-7 单步载荷 1.56MB，无法再拆）。
B 路编码实验结论是**不替换现有传输**：无损方案 raw 虽然多数比基线小，但 gzip/brotli 只在
`raw_json`（及 q9 下的 `pool_json`）有小幅优势，解码更慢且 `raw_json` 无内联复用，收益不足以改协议；
有损方案不满足 0 误差教学口径。它的价值是把“何时换、换什么、误差代价”用基准钉死。

## 二、三路与工程修复落点

### A 路 · 渐进加载与随机访问（并入 `exp/r7-integration`）

- `engine/lesson_chunks.py`：解码 → 按步切片 → 复用 `geometry_pool` 压缩 → 生成清单 →
  `deepcopy` 后重建一致性校验（避免 `decode_pool` 原地展开污染待写出 payload）。
- 自适应分块：`DEFAULT_CHUNK_TARGET_BYTES=500_000` 递归切分超限步骤段。R7 时点 goblet 为 9 块、
  chair 为 7 块；base 另带最终帧 `preview` 快照，保证初始“成品预览”不是只显示前 6 步。
  （R8 起 `DEFAULT_MIN_SPLIT_BYTES=200_000`、`DEFAULT_MIN_SPLIT_STEPS=12`：chair 38 步但单片几何 <200KB，回退单体内嵌；goblet 仍 9 块、8 个外部文件，chunk-0 不再单独发布。）
- `engine/playback.js`：按需加载、LRU 容量 4、邻居预取、缺块/坏块中文提示、`lesson-chunk-loaded`
  事件；`__mergeChunk` 用 `chunk.frames[0]` 精确写全局下标、按 `pose[0]` 排序合并 track；
  embedded 块初始标记 loaded，避免重复请求 chunk-0。
- `scripts/site_build.py`：产出 base `lesson.data.js` + 非嵌入块 `practice/<cid>/chunks/<cid>-chunk-<i>.js`。
- `engine/viewer.js`：对随机跳到未预取邻块时缺失的 `frames[n-1]/frames[n]` 做保护。

### B 路 · 命令重放与混合几何编码（结论：不替换）

- 新增 `engine/geometry_codec.py`、`tools/geometry_codec_bench.py`、`tools/geometry_codec_bench_node.js`、
  `tests/test_geometry_codec.py`、`docs/R7-B-CODEC.md`、`docs/media/evidence/r7-codec-bench.json`。
- 无损方案 raw 体积：`raw_json` 6.08MB 大于基线 3.70MB；`pool_json` 3.36MB、`pool_json_delta` 2.91MB、
  `f64_bin` 2.71MB 均小于 3.70MB——不能写成“均显著大于”。按 `r7-codec-bench.json:336-444`：
  合计 gzip 仅 `raw_json` 671,443B（−2.9%）与 `pool_json` 676,646B（−2.1%）低于基线 691,456B，
  `pool_json_delta` 720,722B、`f64_bin` 725,273B 更高；同表 brotli(q9) 仅 `raw_json` 418,103B（−10.6%）与
  `pool_json` 458,551B（−2.0%）略低于 q9 基线 467,925B。集成脚本的 q11 基线 367,358B 是另一个
  压缩质量，不能与 B 路的 q9 值混比；未对全部方案统一重压 q11，不作跨质量结论。无损方案解码也更慢；
  f32（最大误差 6e-8m）与定点 1e-6（5e-7m）有损，不满足零误差教学口径。
  **结论：保留现有 JSON 坐标池 + 行内差分**（`raw_json` 需换协议且无内联复用、解码慢；收益不足以抵消风险）。
- 命令重放：拓扑/修改器/APPLY/选择上下文缺失必须保留快照；理论可派生变换段 goblet 388/557、
  chair 142/211，但需要 IR 补记选择遮罩/变换栈/舍入规则，当前不可实施。

### C 路 · 实践工作台

- `engine/lab.js`（新增）：几何差分（Δ顶点/边/面 + 包围盒对角）、目标边对照、G/S/R 参数试验、
  章节胶囊/进度条/上/下一步；纯数据驱动，无课程 id 特判。
- `engine/viewer.js`：试验顶点覆盖钩子 `trialVerts` 与 `setTrial(verts|null)`；上下文丢失清空。
- `engine/playback.js`：步骤切换调用 `labSync(i, ending)`；集成修复监听 `lesson-chunk-loaded`
  自动刷新差分，前帧未载入显示“载入中”而不是误算为 0。
- 参数试验按相对“教案结果（authored）”的增量计算（平移 `value-authored`、缩放 `value/authored`、
  旋转差值）；滑块等于教案值时无覆盖，重置 `setTrial(null)`。拓扑/挤出/倒角/填面/应用/镜像
  等步骤只读降级，不写入原几何。
- `engine/viewer.css`：面板样式 + 950px / 550px 响应式断点。

### 工程隐患修复

- `courses/manifest.json`：**24 门受控课程**（按 `catalog-entry.json` 统计：formal 12 / baseline 2 / experiment 10；可见 14 / hidden 10；旧“19 门”为不可复现的旧快照，已更正）；`scripts/course_catalog.py` 统一 `source_paths/read/selected_ids`，
  manifest 模式忽略未跟踪实验课程，sidecar 校验自动收窄；显式实验课程走 `--extra-course <id>`
  或 `MOTION_STUDIO_EXTRA_COURSES`；无 manifest 的临时夹具保留旧 glob 行为。
- `scripts/doc_contract.py`：统一 `--write/--check`，一次生成/校验 `docs/COMMAND-QUICKREF.md`、
  `docs/semantics-ledger.json`、`docs/SEMANTICS-LEDGER.md`，并检查课程动词全部登记于
  `engine/command_catalog.py`；`site_build / course_projects / release_check / command_quickref /
  semantics_ledger` 全部改接受控课程输入；`docs/FIRST-PASS.md` 控制在 2600 token 预算内。
- 测试：`tests/test_course_inputs.py`、`tests/test_doc_contract.py`，既有相关测试改用 `source_paths`。

## 三、真实浏览器实测（Playwright + 系统 Chromium，Range 服务器）

说明：下表为 R7 验收时点；`JS heap` 列是首帧可交互时点的一次 `JSHeapUsedSize` 快照，**不是全程峰值**。

| 课程 | 视口 | 首帧可交互 | JS heap（首帧单次快照） | 冷跳 1→34 | 缓存回跳 34 | 溢出 | pageerror |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| chair | 1440×900 | 686.3ms（基线 870.2，−21.1%） | 2.90MB（基线 3.11，−6.6%） | 466.0ms（基线 530.0） | 147.4ms，0 请求 | 0px | 0 |
| chair | 390×844 | 488.3ms（基线 771.8，−36.7%） | 2.93MB（基线 3.10，−5.7%） | 328.7ms（基线 427.9） | 147.3ms，0 请求 | 0px | 0 |
| goblet | 1440×900 | 564.1ms（基线 1436，−60.7%） | 4.31MB（基线 16.47，−73.8%） | 458.3ms（基线 420.9） | 161.8ms，0 请求 | 0px | 0 |
| goblet | 390×844 | 544.1ms（基线 1116.7，−51.3%） | 4.27MB（基线 16.25，−73.7%） | 425.6ms（基线 350.0） | 145.8ms，0 请求 | 0px | 0 |

- 首屏载荷（仅 `lesson.data.js` 切片，brotli 为 quality 11）：chair base 37,518B / gzip 7,506B / brotli 5,897B；goblet base 386,177B / gzip 98,876B / brotli 63,610B。另有共享 `player.js` 116,069B、`viewer.css` 33,120B 未计入该切片。
- 全量分块合计（R7 时点）：chair 110,822B raw；goblet **3,934,299B raw / 752,612B gzip / 367,392B brotli(q11)**（与 `r7-integration.json` 和构建产物文件合计一致；旧写 3,934,312 / 753,189 / 360,242 已作废）。
- 冷跳实际请求（R7 时点）：chair 预取/加载 chunk-4/5/6；goblet chunk-6/7/8；缓存回跳全部 0 请求。R8 起 chair 单块内嵌，无外部 chunk 请求。
- 几何差分：goblet 第 34 步 `顶点 1601→3202 / 边 3168→6400 / 面 3136→6400`（有变化）；
  chair 第 34 步是目标轮廓选择步骤，数量无变化并如实显示“无变化”。
- 参数试验：4 个视口均“可试算”，拖动后 canvas 像素变化 14.5%–23.5%，重置后恢复教案值；
  desktop 还原像素差 0，mobile 仅顶部 2px 布局边残差 0.36%（`reset_edge_only=true`，几何状态严格还原）。
  **覆盖边界**：`tools/r7_verify.py` 每门课只取第一个 `op∈{G,S,R}` 的步骤，两门首个均为 **S**（chair `S[Z,0.1]`、goblet `S[0.55]`）；浏览器实测只覆盖 **S + SOLID 只读降级**，R 旋转与 G 移动分支仅代码支持、未在浏览器实测（`r7-integration.json:207-212,405-409`）。
- 章节导航：点击第 2 章真实按钮，chair 到 `04 / 38`，goblet 到 `10 / 35`，`aria-current` 正确（R7 时点两面板并列；R8 起实践模式保留工作台上下步，隐藏 lab 章条/上下步并在 watch 保留）。
- 只读降级：回到首步（ADD）状态显示“只读”。

## 四、测试与证据

- `python3 -m unittest tests.test_course_inputs tests.test_doc_contract tests.test_lesson_chunks tests.test_practice_lab tests.test_geometry_codec tests.test_geometry_pool`（通过；最终结果见提交说明）
- `python3 scripts/site_build.py --check`、`python3 scripts/doc_contract.py --check`、`python3 run_tests.py --fast`（R7 收口时 868 tests OK；R8 复跑结果以当次提交说明为准）
- 证据 JSON：`docs/media/evidence/r7-integration.json`、`r7-codec-bench.json`、`r7-progressive.json`、`r7-ui-c.json`
- 截图：`docs/media/evidence/r7-integrated-{chair,goblet}-{desktop,mobile}.png`、
  `r7-trial-{chair,goblet}-{desktop,mobile}-{before,during,reset}.png`

## 五、未解决风险

1. **峰值 JS 内存只测了首帧可交互时点**。LRU 只淘汰解码缓存，已合并进 `frames/track/pieces`
   的几何不会随淘汰回收；长时间遍历全课程后内存会上升，不能把“首帧 −74%”当作全程峰值。
2. **缓存命中端到端 146–162ms**，主因是视频 seek；分块读取本身 0 网络请求。若硬性要求
   <100ms，需要先改播放器的 seek 流程（例如按帧号直出而不依赖 `<video>` seek）。
3. **goblet 冷跳比基线慢**：步骤 33 所在 chunk-7 为 1.56MB；下一步可评估把单步载荷做帧级
   差分/延迟加载，或对极大单步做帧级切片。
4. **全量遍历传输量高于基线**：分块各自携带局部零件池，goblet chunks raw 3.93MB > base 3.70MB；
   可抽出共享静态池或跨块去重。
5. **C 路差分是数量/包围盒级**，未做视口内变化顶点/边线的 GL 高亮；参数试验仅覆盖 G/S/R，
   旋转/缩放轴心按顶点质心近似。
6. 历史 `tools/r7_progressive_verify.py` / `tools/r7_lab_verify.py` 是各路过程脚本，结果已被
   集成脚本 `tools/r7_verify.py` 取代；不要再引用其旧“headless 无法 seek”结论。
7. 上游已合入的 `d4300be` 自带参数实验室与练习工作台（`engine/practice.js`、`#practiceWorkbench`），
   R7 时点与 C 路 `#practiceLab` 并列显示；二者不共享控件/状态，C 路聚焦几何差分与 G/S/R 试验。
   集成时已合并 `engine/playback.js`、`engine/viewer.js`、`engine/viewer.css` 的冲突并重跑实测。
   **R8 收敛**：步骤以播放器 `present()` 为单一源（`wbPracticeOnStep` 统一 #jump/lab/工作台导航）；实践模式保留 R7 `#practiceLab`（G/S/R + SOLID 只读），上游 `#wbLab` 禁用，切步/退出/切 watch 执行 `viewport.setTrial(null)` 并清空滑杆；lab 章条/上下步与 phaseRail 在实践模式隐藏，保留工作台上下步。
8. 既有测试隔离瑕疵已修：`test_viewer_split.py` CLI 用例的 `compile_course_steps` monkeypatch
   现在用 try/finally 还原，`test_viewer_split` 后接 `test_site_practice` 不再互相污染。

## 六、复现

```bash
cd /home/user/motion-studio
python3 scripts/site_build.py --no-releases --release-assets release-assets --out build/site-preview
python3 tools/r7_verify.py        # Range 服务器 + Chromium，四视口，写 docs/media/evidence/r7-integration.json
python3 scripts/site_build.py --check
python3 scripts/doc_contract.py --check
python3 run_tests.py --fast
```

注：`tools/r7_verify.py` 依赖 Playwright、`/usr/local/bin/chromium`、Pillow；
`release-assets` 是本地未跟踪资源目录，仅构建时读取，需先放入 `releases.index.json`
各课程当前版本（如 `course-goblet-V5` 的 `index.html`/`lesson.mp4`/`cover.jpg`）并通过校验。