# N19/N20 离线排查交接

本记录只覆盖离线抽样与两份原生探针的交叉检查。试拍结果见[本轮实测](../NEXT-N19.md)。

所有离线几何结果均为候选诊断，`nativeProof: false`，`publicReleaseEligible: false`。已有探针只覆盖抽样帧，两份 manifest 的 `complete` 均为 `false`。

## 已交接代码与测试

- 自有扫描工具：`workbench/native-visibility-rescue/scan_offline.py`。它绑定输入文件、章节计划与可选的原生清单，做精确可见前缀三角面射线检查。
- 已有独立像素检查工具：`workbench/native-visibility-rescue/audit_pixels.py`。它调用原生探针验证和几何首交点检查。
- 已运行 `python -X utf8 -m py_compile workbench/native-visibility-rescue/scan_offline.py`，通过。
- 已运行 `python -X utf8 workbench/native-visibility-rescue/test_check_anchors.py`，设置原生样本路径后 24 项全部通过。
- 已运行 `python -X utf8 workbench/native-visibility-rescue/test_rescue.py`，7 项全部通过。

## 计划与大文件位置

本次自有扫描结果位于 `build/native-visibility-rescue`。已把此前生成的 `n19-all-chapters` 从 `workbench/native-visibility-rescue` 移到该 build 目录。

- `scan-n19-545-583.json` 和 `scan-n20-939-971.json` 使用当前 `build/explore19/chapter-plans`、`build/explore20/chapter-plans` 的章节计划。
- `scan-n19-545-583-probe.json` 和 `scan-n20-939-971-probe.json` 使用与原生 manifest 哈希匹配的计划，并附带实际相机读取复核。
- `n19-all-chapters` 中的 14 个文件与 `build/explore19/chapter-plans` 的同名文件 SHA-256 全部一致。
- 交接时 `workbench/native-visibility-rescue` 中只有脚本、测试、说明和 Python 缓存，没有章节计划或扫描 JSON。缓存文件不属于本轮生成的计划或大文件。

## 已有原生探针结果

### N19 545–583，雨夜书店

证据目录：`build/probe19/anchor-probe-n19-000545-000583`。

范围是 545–583，共 28 个代表步骤。报告显示 25 个 legacy 命中、3 个缺失，`recovered: 0`，`unchanged: 25`，`stillMissing: 3`，`dimensionVisible: 0`。缺失步骤为 547、549、583。所有 28 个步骤的尺寸栏均未通过可见性检查。`probeResults` 为 `requested: 28, anchored: 25`。

### N20 939–971，午夜钟表工坊

证据目录：`build/probe20/anchor-probe-n20-000939-000971`。

范围是 939–971，共 27 个代表步骤。报告显示 25 个有定位点，`recovered: 1`，`unchanged: 24`，`stillMissing: 2`，`dimensionVisible: 27`。缺失步骤为 964、966。967 通过 `projected-grid-native-first-hit-v1` 恢复，定位像素为 `[582.5, 193.5]`。所有 27 个步骤的尺寸栏均可见。`probeResults` 为 `requested: 27, anchored: 25`。

### 探针文件与绑定复核

对 N19 的 28 张合成 PNG 和 28 张原生探针 PNG，以及 N20 的 27 张合成 PNG 和 27 张原生探针 PNG，逐张核对 SHA-256，全部匹配。所有 PNG 都是 1280×720 RGBA。没有发现缺失或损坏的探针图片。

两份原生 manifest 均未绑定当前 `explore` 章节计划。已找到与 manifest 哈希精确匹配的计划：

- N19 探针计划是 `build/input19/n19/camera-plan.json`，SHA-256 为 `5688bd4a1b787bbc8d743a2a83f7da1f916ad8031fda114c0e00170a68482050`。
- N20 探针计划是 `build/probe20/v8-derived-inputs/n20/chapter-plans/chapter-000939-000971.json`，SHA-256 为 `55d170c383d5989f9c770ba6573d8f9f15a8b1cf768b9e01996bc396736ffa02`。

按 `sourceStep` 比较，N19 的 376 帧和 N20 的 360 帧全部存在，代表步骤相机没有差异。N19 只有两个非代表帧出现末位浮点或取整差异，N20 也只有两个非代表帧出现这类差异。探针实际绑定来源已明确，但不能把旧探针声称为直接绑定当前章节计划文件。

## 当前计划的离线结论

### N19 545–583

原登记机位离线无风险，计划机位有 14 个代表步骤没有安全 HUD 带内的采样点。安全带为 `0 <= px < 1280`、`255 <= py <= 666`，每个目标使用 7 个采样点。

- 547：0/7 目标命中，中心首个命中是步骤 545 的陈列桌桌面，7 条射线全部被其遮挡。
- 564、565、567、568、571、572：目标有命中，但没有安全带采样点，多数投影位置过低。565 仅 4/7 目标命中。
- 577、578、579：各有 3/7 目标命中，没有安全带采样点。射线被步骤 575 的斜放架底座和步骤 576 的斜放架前挡遮挡。
- 580、581、582：7/7 目标命中，但没有安全带采样点，投影位置约为 y=177–225。
- 583：0/7 目标命中，中心首个命中是步骤 579 的斜放插画集上封面。

549 是原生探针缺失但当前离线扫描有 1/7 安全命中的样本。按原生结果记录为缺失，不能把离线扫描当作完整判定。

### N20 939–971

当前计划机位离线标出 962、964、965、966、967、968、969，共 7 个代表步骤没有安全带采样点。原登记机位离线标出 950、962、964、965、966、967、968、969，共 8 个。

- 950：原登记机位 0/7，被步骤 670 的钟面遮挡。计划机位 7/7 安全命中，说明计划机位在离线检查中消除了该风险。
- 962：计划机位 5/7 目标命中，2 条射线被步骤 961 的上箱体遮挡，安全采样点为 0。
- 964、965、966、967：中心射线被步骤 962 的上圆顶木质帽遮挡。964 和 967 为 0/7 目标命中，965 为 2/7 目标命中。
- 968：5/7 目标命中，2 条射线被上圆顶木质帽遮挡，中心仍命中目标。
- 969：6/7 目标命中，1 条射线被步骤 968 的中央冠头座遮挡，中心仍命中目标。

原生探针中 967 已恢复且尺寸栏可见，而离线 7 点扫描未找到安全命中。964、966 在两个结果中都缺失。不能把离线标出的 7 步直接视为 7 个原生缺陷，需要结合原生定位方法、实际像素和补采证据判断。

## 最可疑章节与优先级

1. **N19 545–583**：这是目前唯一已有本轮原生抽样证据、同时出现真实定位缺失和尺寸栏缺失的章节。优先检查 547、549、583 的定位缺失，以及 564–572、577–582 的尺寸栏不可见。离线高风险集中在陈列桌和斜放架。
2. **N20 939–971**：已有原生证据覆盖，定位缺失是 964、966，967 已通过 projected-grid 恢复。优先复核 964、966、967 的补采定位和尺寸栏位置，不能仅按离线 7 点扫描扩大为 7 步缺陷。
3. **其余 N19 章节**：本轮没有形成完整离线风险排序，不能给出可靠的次优章节名。N19 其余章节计划尚未逐章运行离线扫描，N20 其他章节也未逐章扫描。没有证据支持把它们直接列为下一处可复现遮挡。

## 既有侧柜证据

本轮没有重跑原生验证，以下是已有产物摘要，不构成本轮新的原生实测。

- `build/n19-rescue-20261227/render/frame-manifest.json`
- `build/n19-rescue-20261227b/render/frame-manifest.json`
- `build/arachne-proof-20261227-n19-255-544/frame-manifest.json`
- `build/arachne-n19-side-view-20261227/comparison.json`

既有记录显示侧柜 255–544 覆盖 175 个代表步骤，原宽机位的 11 个历史缺失点已通过同一侧柜章节视图覆盖，切镜点为 421，切镜前 1344 帧保持不变，切镜后 1004 帧摘要一致，另有 75 个独立像素或射线检查、906 张侧柜段原生帧。侧柜计划的 SHA-256 为 `40df009bf4f2c0c0959da5875ac47dfada4bd1d8881dc6e0f882e5db835dc9ba`。这些旧产物不能替代 545–583 或 939–971 的新补采。

## 哈希清单

- `build/explore19/steps.json`：`76007d04a1afb914d72aacf9756f4a34e819ad88e148aa21577dac5b83a2b276`
- `build/explore19/model.glb`：`4a7c0ff16f8fa8d631dc58e821b1298fcf30fad02f03ee39eea55c5d5a26edcc`
- `build/explore19/chapter-plans/chapter-000545-000583.json`：`98f45020af484f58d174f0c31254529834ae1a32880071a8d69cbb0675cf9634`
- `build/input19/n19/camera-plan.json`：`5688bd4a1b787bbc8d743a2a83f7da1f916ad8031fda114c0e00170a68482050`
- N19 manifest：`88e1677de73bbada83f0c0b9cf3b8a535476b0aa3564d44067eb13e71c156e9b`
- N19 report：`dab4e80f68218b6dc7a0b3ca612265c1df7e1fcae53f23c2e2aa8862360e3b12`
- `build/explore20/steps.json`：`620458d6608e8b34c7b9051cc9bc91dc7f843e79355363f84140fccb8b19e910`
- `build/explore20/model.glb`：`9193f0670a84a8672f22afafcba1edc27dd8d3e5b62095b15d115fd6b3576414`
- `build/explore20/chapter-plans/chapter-000939-000971.json`：`bbe3fedcefe23a55c16e92c88c34d6fcf6c2afb610f38e41125e7c47f4023475`
- `build/probe20/v8-derived-inputs/n20/chapter-plans/chapter-000939-000971.json`：`55d170c383d5989f9c770ba6573d8f9f15a8b1cf768b9e01996bc396736ffa02`
- N20 manifest：`9f7658c7c5e3184337e1e157132f9d174ddd9d4a4d4f9fc82e9cfc9fa989dc78`
- N20 report：`f59c12776302518d326fac0961ddd0ed71203f1e2cde133465d77e91d13b2502`

## 未覆盖范围

- 仅完成两段已有原生探针的读取、哈希与几何复核，没有重新运行任何原生采集。
- 其余 N19 和 N20 章节尚未逐章形成离线扫描排名。它们的状态应记为未完成本轮排查，不能记为无缺陷。
