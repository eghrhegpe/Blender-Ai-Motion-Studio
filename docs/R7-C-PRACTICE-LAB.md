# R7-C · 下一代实践界面（实践面板）

> 最终口径以 [R7-INTEGRATED.md](R7-INTEGRATED.md) 为准；集成修复了首步差分空指针、参数试验改为相对教案值增量、前帧未载入显示“载入中”。

分支：`exp/r7-lab`（基线 `master@71525a7`）。本轮在现有 split 播放器与离线
monolithic 运行时上，叠加一套纯展示层的「实践辅助面板」，不改动课程数据、不新增
逐课程文件，也不修改既有建模几何。

## 改动清单

| 文件 | 说明 |
| --- | --- |
| `engine/lab.js` | 新增。实践面板模块：几何差分、目标对照、参数试验、章节导航；挂载到 `main` 内 `.pair` 之后。 |
| `engine/viewer.js` | 新增试验顶点覆盖钩子 `trialVerts` 与对外 `setTrial(verts|null)`；上下文丢失时清空。 |
| `engine/playback.js` | 步骤切换时调用 `labSync(i, ending)` 同步面板（缺失时安全跳过）。 |
| `engine/viewer_shell.py` | 最小改动：在共享 `player_runtime_js` 末尾并入 `lab.js`，split 与离线 monolithic 同一条运行时链路。 |
| `engine/viewer.css` | 面板、差分/目标/试验卡片、章节进度条与 950px / 550px 响应式规则。 |
| `tests/test_practice_lab.py` | 纯 Python 静态契约测试（不依赖浏览器/Blender）。 |
| `tools/r7_lab_verify.py` | Playwright 实测脚本（chair / goblet × 桌面 / 手机）。 |

## 四项能力

### 1. 操作前后几何差分
- 以当前步 `n` 取 `frames[n-1]`（前）与 `frames[n]`（后）最后一个活动物体，
  对比顶点 / 边 / 面数量，面板以 `前 → 后` 与 `Δ` 彩色徽章显示（增绿、减红、持平灰）。
- 数量相同时给出包围盒对角尺寸前后对比；数量变化的步骤显示新增拓扑计数。
- 状态降级：首步显示「从空场景建立几何」；数量无变化标注「视角或选择操作」；
  成品预览（`#progress` 为 `00 / N`）显示「无可对比的前后步骤」。
- 可开关：勾选框关闭后只保留视口，不渲染差分统计。

### 2. 目标轮廓 / 操作目标对照
- 读取 `ir.steps[n].focus.edges` 作为本步目标边集合，面板显示目标边数量与当前状态
  （待选择 / 无标注）；视口原有黄色目标边线与焦点行为保持不变。
- 无标注步骤明确说明「本步未标注目标边，黄色提示由操作焦点决定」，不伪造选中结果。

### 3. 实时参数试验
- 从 `ir.steps[n].operation` 的 `op/args` 识别可安全参数化的变换：
  - `G` 沿轴移动（轴 + 距离）；`S` 缩放（X/Y/Z/XY/等比 + 系数）；`R` 绕轴旋转（轴 + 角度）。
  - 提供滑杆 + 数值输入，实时生成一份**临时克隆顶点**交给 `viewer.setTrial` 预览；
    「重置为教案值」清空覆盖并严格还原到教案状态。
- 不可安全参数化的步骤（挤出 `E`、倒角 `BEVEL`、填面 `FILL`、应用 `APPLY`、镜像
  `MIRROR`、实体化、平滑、细分、环切、切割、新建几何体、桥接等）降级为只读说明，
  注明原因，不伪造效果。
- 原课程 `pieces / frames / track` 全程不被写入；试验顶点在重置、切步、上下文丢失时丢弃。

### 4. 可视化章节导航
- 由 `chapters` 与 `steps` 生成章节胶囊（章名 + 步数）、步骤进度条与「上一步 / 下一步」。
- 点击章节胶囊跳到该章首步；当前章 `aria-current="chapter"`，进度条带 `role="progressbar"`，
  全部为真实 `<button>`，可键盘访问。
- 390px 手机宽度下胶囊换行、卡片单列堆叠，`max-width:100%` + `overflow:hidden`，无横向溢出。

## 数据驱动原则
- 面板只消费课程自带的 `geometry[0]`（pieces）、`geometry[1]`（frames）、
  `geometry[2]`（ir: track / steps.operation / focus）与 `STEP_META`，不出现任何课程 id 特判，
  不新增逐课程文件；新课程只要 IR 字段齐全即可复用同一面板。

## 实测结果（Playwright + `/usr/local/bin/chromium`）

脚本：`tools/r7_lab_verify.py`；本地静态服务根目录 `build/site-preview`。

| 课程 | 视口 | 页面错误 | 横向溢出(px) | 章节胶囊 | 差分行 | 试验状态 | 重置还原 | 只读降级 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| chair | 1440×900 | 0 | 0 | 10 | 3 | 可试算 | 是 | ADD → 只读 |
| chair | 390×844 | 0 | 0 | 10 | 3 | 可试算 | 是 | ADD → 只读 |
| goblet | 1440×900 | 0 | 0 | 5 | 3 | 可试算 | 是 | CIRC → 只读 |
| goblet | 390×844 | 0 | 0 | 5 | 3 | 可试算 | 是 | CIRC → 只读 |

证据：
- 截图 `docs/media/evidence/r7-ui-chair-desktop.png`、`r7-ui-chair-mobile.png`、
  `r7-ui-goblet-desktop.png`、`r7-ui-goblet-mobile.png`
- 指标 `docs/media/evidence/r7-ui-c.json`

## 复现步骤

```bash
# 1. 重建 preview
python3 scripts/site_build.py --no-releases --release-assets release-assets --out build/site-preview
# 2. 起静态服务（端口按脚本内 8731）
python3 -m http.server 8731 --directory build/site-preview
# 3. Playwright 实测并产出截图 / JSON
python3 tools/r7_lab_verify.py
# 4. 纯 Python 契约测试（--fast 门禁，无浏览器）
python3 -m unittest tests.test_practice_lab
```

## 风险与已知限制
- 差分目前在面板层给出数量 / 包围盒对比与位移说明；变化顶点/边线的视口内高亮
  复用既有 assist 投影链路尚未接入，后续可按同一投影函数叠加临时高亮层。
- 参数试验仅覆盖刚体类变换（移动 / 缩放 / 旋转）；拓扑变更类操作一律只读，未做近似试算。
- 无头环境下视频自身 seek 节奏沿用既有播放器行为；面板状态通过共享 `#progress`
  读数 200ms 轮询对齐，真实浏览器与离线 monolithic 页面同一链路。
- `viewer_shell.py` 仅增加一行 `_read("lab.js")` 并入共享运行时，未改 split 页面模板结构。
