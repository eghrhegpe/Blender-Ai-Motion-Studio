# 性能显微镜实测日志

[项目首页](../README.md) · [文档索引](INDEX.md) · [性能显微镜](PERFORMANCE.md) · [架构边界](ARCHITECTURE.md) · [课程节奏](COURSE-PACING.md)

> **历史快照（2026-12-22）**：汇总性能显微镜的设计动机、多轮优化过程与真实裙课实测记录，保留当时的测量条件与证据。当前契约、计数器、运行方式与未解决风险以 [PERFORMANCE.md](PERFORMANCE.md) 为准；新实测只追加到本页末尾并注明日期与机器。

## 1. 为什么这样设计（来自实测，不是假设）

云主机实测环境：4 核 Linux、7 GB 内存、**llvmpipe 软件光栅化**（Mesa 23.2.1，无硬件 GPU）。
本仓库的离线渲染链路是 `cut.shot(t)` → `film.frame(t)` → `gpu.render()`（moderngl 独立上下文 + 全屏片元着色 + 读回）+ PIL 侧栏/HUD/指针合成；视频由 `render.py` 逐帧送入 ffmpeg。

初探（详见 `perf/baseline.json`）结论：

- **单帧耗时的大头是固定像素成本**：空场景 `gpu.render` 也要 ~57 ms（片元着色 + `out.read` 回读），小立方体 ~105 ms。几何从 100 面涨到 16,000 面，扣除固定成本后只增加约 9 ms（α≈0.11）；所以"面数多"不是当前主因。
- **分辨率近似线性**：480×405→960×810→1440×1215，α≈0.86。
- **叠加层不可忽略**：裙子级极端快照（50,688 行 / 16,896 三角面）主渲染只比空场景多 ~9 ms，但密集 `gpu.overlay`（1920×1620 RGBA 回读 + PIL 缩放）要 ~42 ms。
- **随步数超线性的是导入期全局预计算**：`film` 导入时为每一帧预算相机轨迹 `fit_track()`，每帧 `data(t)` 又线性扫描全部 `starts`/`S`。夹具步数 1→12 时，`import cut` 的净耗时从 0 涨到 ~586 ms（α≈1.64），历史扫描步数 427→20,964（α≈1.56）。真实 76 步的 skirt 课程有 5,717 帧、最大快照 50,688 行，这项是数量级放大。
- **确定性操作次数暴露的架构债**（机器快慢无关，第一轮标定时的状态）：
  - `camera_only`：同一份几何 5 帧，`gpu.mesh_upload` = 5、`gpu.material_data` = 5（当时目标各 1）。→ **第二轮已修**：均为 1，5 帧 render/draw 保持 5。
  - `distinct_frames`：每帧固定 3 次全量历史扫描（5 步夹具 15 次/帧），`history.scan_steps` 随步数线性放大（目标 bisect O(log n)）。→ **第二轮已修**：`history.scan_steps` 75→15（3/帧），`_state` 改 `bisect_right`；上传/材质计数 = 1。
  - `hero_frame`：片头每帧重复调用 2 次 `film.data(end)`（目标 0；实测 165 帧/课 × 2 次）。→ **第二轮已修**：片头所需终态几何/斑点/名称/色调/材质在 `cut.py` 导入时预计算一次，`film.data` = 0、`history.scan_steps` = 0，渲染/上传保持 1。
  - `page.py` 末尾 `for idx,s in enumerate(S): im=shot(...)` 只做尺寸断言，却把每步整帧重渲染一遍（计数器 `page.verify_shot` = 步数；78 步课 ≈ 11 s，目标 0）。→ **第二轮已修**：默认关闭该空转循环，仅在 `MOTION_STUDIO_VERIFY_SHOTS=1` 时执行（调试开关）；cup 课程 page 阶段 5.73 s→1.76 s。
  - 放大镜帧（BEVEL 等带 target 的步骤）每帧多一次整场景渲染（`film.magnifier` = 1，`gpu.render` = 2）→ 这是功能所需的真实第二次渲染，保留；但主视图与放大镜共享 upload 缓存，`gpu.mesh_upload/mat_upload/material_data` 均为 1。
  - 导入期 `fit_track()` 曾对每帧调用完整 `data(t)`（含表面行构建）并重复解算；→ **第二轮已修**：新增 `surface=False` 轻量几何路径 + 按 (几何 key, 相机 right/up) 记忆化，P08 的 `film.data` 从 214/394/634/874 降为恒定 1，`history.scan_steps` 从 427/3148/10136/20964 降为 427/787/1267/1747（夹具 1/4/8/12 步）。
  - 浏览器跟练页：`present()` 每视频帧线性 `findLast`/`findLastIndex` → **第二轮已改** 二分 `lastAtMost`；`assist.occluded()` 每条候选边重复投影全部顶点 → **第二轮已改** `paint()` 内缓存一次投影点列；`viewport.load` 的非活动物体层每姿态全量重建 bins → **第四轮已改** 快照静态层预编译并复用 scratch（见 1.8），活动物体仍按姿态重建。

所以门禁**优先使用确定性的操作次数**（不受远端负载波动影响），绝对耗时只作为 L1 参考数据；斜率在扣除固定成本后用多次采样中位数计算，首轮只记录、不设硬门禁（阈值待更多机器标定）。

### 1.1 第二轮优化策略（零视觉变化约束）

本轮只做**不改变任何像素、视频帧、几何轨迹与数据文件**的架构优化，改的是"重复做同一件事"与"每帧扫描全历史"：

| 优化 | 位置 | 确定性收益 | 视觉影响 |
| --- | --- | --- | --- |
| page 阶段断言空转默认关闭（`MOTION_STUDIO_VERIFY_SHOTS=1` 才执行） | `engine/page.py` | `page.verify_shot` 步数→0；cup page 5.73 s→1.76 s | 无（断言只检查尺寸） |
| 片头终态几何/斑点/名称/色调/材质导入时预计算 | `engine/cut.py` | `hero()` 内 `film.data` 2→0、`history.scan_steps` 10→0 | 无（同一 `data(end)` 返回值） |
| 网格/材质/材质 palette 字节比较缓存（payload 相同跳过 GL 写入） | `engine/gpu.py` | `camera_only`/`magnifier`/`distinct_frames` upload=1；drift 场景省 CPU→GL 拷贝 | 无（写入字节完全相同则跳过） |
| 几何缓存（表面/轻量双缓存 LRU）+ `fit_track` 轻量路径与拟合记忆化；轻量路径跳过 fit 不需要的逐物体 min/max/blob 扫描与单物体 `vstack` 拷贝 | `engine/film.py` | 静态快照与 hero 复用；P08 `film.data` 214→1 / 874→1；cup `camera_track write` 0.260→0.188 s | 无（同一 `_evaluate` 计算结果按 key 复用；cup preview 25 个产物含轨迹逐字节一致） |
| `_state` 用 `bisect_right`；`camera`/`layout` 只遍历预过滤步骤列表 | `engine/film.py` | `distinct_frames` history 75→15；P08 scan 20964→1747 | 无（与线性扫描同值，边界保持一致） |
| preview 阶段 `check` 写相机轨迹、`cut samples` 读取复用 | `studio.py` | check 阶段 fit_track 只算一次（fit=True 时 0.246 s + 0.000 s） | 无（同一 `run_track` 结果） |
| `present()` 用二分 `lastAtMost` 替代线性 `findLast`/`findLastIndex` | `engine/playback.js` | 6,026 组帧号/步骤/字幕查询结果与原实现 0 差异；O(log n) | 无（逐帧结果等价已验证） |
| `assist.occluded` 接收预投影点列，`paint()` 缓存一次投影 | `engine/assist.js` | 悬停候选边遮挡测试从 O(E·(V+F)) 投影降为一次 O(V) + O(E·F) 数值判定 | 无（200 组随机点新旧函数 0 差异） |

---

### 1.2 固定画质下的额外去重

- 离线渲染：镜头变化的五帧仍绘制、读回各五次，材质顶点数据只打包一次。材料变更、几何变更仍重新判定；材质写入失败不保留旧缓存命中。
- 跟练页：同一姿态下误选或重复选边只更新反馈，不重建几何。换选区、换回合或切换隔离会按新状态上传。缓存仅保留当前缓冲的对应状态。
- 测试入口：`python run_tests.py --keep-going` 可在失败后继续报告其他已选的独立套件。任何阻断项失败时仍退出 1；不加此参数时维持原有的首个错误即停止。原生 Blender 回放判据未放宽。

复验：`python tests/test_perf_contract.py`、`python -m unittest tests.test_run_tests`、
`python run_tests.py --keep-going --strict-perf --browser`（需要 Blender、FFmpeg 和 Chromium/Edge）。这些是操作次数和结果一致性证据，不是整课耗时推算。

### 1.3 镜头密集课件、转场和盲选

- **镜头轨迹**：按原计算顺序记录已完成的镜头状态，查找当前位置后只重放尚在插值的镜头事件。起止边界和同时开始的事件必须与旧算法一致；不得把浮点更新替换成直接赋值。原有少镜头夹具继续保留，新增密集镜头测试，检查每帧不扫全课程。
- **片头与片尾转场**：每个课程进程最多保留两张固定锚点画面，窗外不填缓存。真实裙课使用同一份 Blender 快照，5,937 帧拟合轨迹和 30 张代表帧原始 RGB 逐字节一致；这批帧的 GPU 绘制和读回各 36→30，不是整课测速。
- **盲选**：只有至少 64 条边的盲选点击才先查最近候选；若被遮挡，仍以旧顺序处理其余候选，同距离时保留后者优先。普通悬停不走此分支。杯子历史网格的 Chrome 对照（480 边、508 三角、1,440 个采样位置）选中结果一致；全遮挡不减少三角检查，不据此承诺浏览器尾延迟。

本节回归：`python -m unittest tests.test_camera_track tests.test_perf_contract tests.test_perf_verdict`。
浏览器验证：`python run_tests.py --keep-going --strict-perf --browser`。性能比较固定 Blender 快照、机位、分辨率和采样输入；正式发布仍需要完整构建与打包。

### 1.4 合成、投影与跟练页出件

- **片头合成**：固定渐变每个课程进程只生成一次；侧栏按字体对象和文本复用宽度测量。真实像素对照仍涵盖两种字体路径（缓存和原始度量）。
- **盲选投影**：一次盲选点击内共享已投影顶点，普通悬停不变。仅当网格至少 64 条边、顶点不多于边时启用；孤立顶点密集时保留旧路径。不跨相机或姿态复用投影。
- **跟练页出件**：同 mesh key、同一个不变的渲染行才复用投影结果。每帧仍读选区，换 key、变形或首个不一致的索引不会借用上一个结果。
- **原生回放**：保持既有坐标容差，按面边数分别匹配，消除 n 边形的排列穷举。多重集数量与材料类别仍严格对照。

复验：`python -m unittest tests.test_web_track tests.test_native_signature tests.test_perf_contract`；
实物与浏览器：`python run_tests.py --keep-going --strict --browser --research`。

### 1.5 长课：选区读回、页面几何与构建反馈

- **选区叠层**：深度、线宽、采样与渲染分辨率不变。只在可证安全且读取面积小于一半时裁剪 RGBA 读回，覆盖范围大或条件不明则整帧读取。裁剪保留 Pillow 原始 2:1 双线性采样相位。
- **页面编译**：跟练轨道只需要世界坐标，不再重复为它生成法线、材质、对象编号与阴影信息。继续逐帧核对选区；仅只读快照行可按身份复用。
- **正式构建**：渲染期间报告已送进编码器的帧数，这不是编码完成帧数。设 `MOTION_STUDIO_RENDER_STATS=1` 可在渲染成功后得到一行 JSON：帧合成（含 OpenGL 等待与读回）、RGB 序列化、管道写入（会含编码器背压）、等待编码器结束、无声视频封装。不要把管道写入耗时当成编码器总耗时。

复验：`python -m unittest tests.test_render_feed tests.test_web_track tests.test_perf_contract tests.test_native_signature`；
正式长课原样复验：`python studio.py build skirt`，完成后 `python studio.py pack skirt --version V<新版本号>`。
这是固定输入和像素的局部去重，不用不同帧数或重载缓存的构建时间计算提速。

### 1.6 省掉不可见的绘制

- **不使用面材质的课程**：未注册可选材质（槽 0 只代表基础色）时，跳过第二次几何绘制。主几何通道本身提供选区遮挡所需的深度。保留有材质、换调色板和换回默认色的回归。
- **放大镜**：保留全尺寸几何、材质、深度和原 AO 采样，只在最终显示的 300×270 窗口执行着色及 RGB 读回。每次 RGB 读回从 2,332,800 到 243,000 字节；这不代表整个帧或整课等比例加速。
- **固定帧草稿**：只改明确属于网页的 CSS、JS 和交互模板不触发 Blender、几何校验。正式构建与打包仍按所有引擎文件校验；草稿键升级后旧缓存首次需重建。

复验：`python -m unittest tests.test_perf_contract tests.test_perf_verdict tests.test_frame_preview tests.test_publish`。

### 1.7 长课放大镜与跟练提示

- **放大镜选区**：叠层也按最终可见窗口读回，仍以全尺寸绘制、保持原深度与采样相位。真实裙课放大镜的 RGBA 读回从 12,441,600 降为 1,332,736 字节；7 张真实放大镜帧和 9 张普通对照帧，完整画面 RGB 均一致。该数字只统计放大镜选区层，不代表整帧加速。
- **背景着色**：空背景不参与模型轮廓判定，不取无效材质或轮廓样本。地面、接触阴影、几何区域的 AO、4 次子像素采样均保留。材质和轮廓固定用最近邻、0 级纹理。
- **跟练页提示**：固定相机下只更新黄色选边的 WebGL 脉冲，不重新布局静止提示；换视角、换姿态、缩放、悬停及练习模式仍响应。真实裙课第 13 步的 12 帧 Chromium 对照：提示重绘 12→0，uniform 位置查询 264→0，GL 绘制 84→84；3 张对照画布 PNG 一致。未以此推出浏览器墙钟收益。

复验：`python -m unittest tests.test_perf_contract tests.test_perf_verdict`；
浏览器：`python run_tests.py --browser`（参见浏览器依赖配置）。
正式裙课复验使用 `MOTION_STUDIO_RENDER_STATS=1 python studio.py build skirt`、相同 Blender 和 GL 后端；以 FFprobe 核对帧数，不把相机轨迹项数当视频帧数。

### 1.8 跟练页静态场景预编译（第四轮）

- **一次编译，跨姿态复用**：`viewport.load()` 原先每次姿态变化都把所有物体的三角/边展开进 10 个临时 JS 数组，`flat()` 后再建 `Float32Array`。现在把每个几何 key 的三角/边坐标编译为紧凑 `Float32Array`；把快照里非活动物体（`frames[snap-1]` 除最后一个物体）合并成一份静态层，按快照缓存 4 项 LRU（仅保留最近 4 项，避免裙课累积快照占满内存）。同一快照内发生顶点覆盖、选区/选边/提示变化时，静态层只做 `TypedArray.set` 拷贝，只有活动物体重新分类；上传仍是一次 `gl.bufferData`、字节数和旧实现完全一致。
- **复用缓冲**：装配用一份只增不减的 `Float32Array` scratch，避免每姿态构造大型临时数组和 `flat()` 造成 GC 抖动。三角面的选区分组按 wire 数据的第 4 项面标签匹配，而不是数组下标；覆盖层（pose 顶点）与基础层几何分别走各自路径。
- **可观测操作计数**：`viewport.stats` 暴露 `loads / cacheHits / builds / sceneBuilds / sceneHits / uploads / uploadBytes / uploadBytesMax` 以及内存观测 `pieceBytes / sceneBytes / scratchCapacityBytes / evictions / peakCacheBytes`（见 1.10），用于确定性回归；不改变渲染与缓存命中语义（重复姿态仍 0 次上传）。`tests/test_viewer_keyboard.py` 新增 `test_static_scene_reuse`：同一快照两个姿态只编译一次静态层、同 key 重复加载不重建也不上传、画面逐像素一致。
- **实测（同一台云主机、同一 Chromium headless SwiftShader、同一份杯课几何）**：
  - 真实杯课页 179 个 track 姿态 × 2 轮：中位耗时 0.9→0.1 ms，358 次姿态总耗时 284.9→81.8 ms（~3.5×）；单轮 178 次姿态构建只触发 7 次静态场景编译（只有 7 个快照含多个物体；其余单物体快照只重建活动物体）；`uploads=356`、上传字节 `21,939,024 B` 两版完全相同（平均 61,626 B/次，p95/max 98,928 B）。
  - 合成大场景（基于杯课几何复制为 30 个物体、末快照 15,376 三角面）：中位 8→0.3 ms，总耗时 2,214→152 ms（~14.5×）；单轮 178 次构建中 157 次命中已编译静态层；`uploads=356`、上传字节 `209,869,392 B` 完全相同（平均 589,520 B/次）。
  - 口径更正：早期报告把拦截到的 `Float32Array` 浮点元素个数（`5,484,756` / `52,467,348`）误标为“上传字节”；真实字节数是元素数 ×4，与 `viewport.stats.uploadBytes` 的 `total * 4` 一致，即 `21,939,024 B` / `209,869,392 B`。两者相差正好 4×，不是测量漂移。
  - 画面一致性：杯课 12 个代表姿态 × 10 种状态（自动提示/无提示、选边三轮、误选、隔离、线框）共 120 张 canvas 截图逐像素 0 差异；另 44 张遍历截图亦 0 差异。这是浏览器姿态重建的局部对比，不是整课或完整构建测速。

复验：`python -m unittest tests.test_docs`、`python tests/test_viewer_keyboard.py <构建出的 index.html> --chromium <浏览器>`；或 `python run_tests.py --browser` 在临时两步课构建后一起跑。浏览器控制台可直接查看 `viewport.stats` 的累计值。

### 1.9 跟练页内的网格去重

页面快照仍保留原模型键、物体名和出现顺序。坐标、边与三角面数组只有在 JSON 字节相同时才共享一份，打开页面时恢复原来的读法。不舍入坐标、不修改选区、不引入外部资源请求或压缩 API，`lesson.ir.json` 格式与内容不变。小课、不足 10% 的体积收益或包含非标准 JSON 数值时，沿用原页面写法。

裙课实测有 77 份模型快照片段，但分别只有 30 份不同的坐标、11 份边和 10 份三角面数组。另有 304 份动态姿态坐标，全部不同，并未池化。共享的数组是只读数据：以后要编辑，请先复制。页面减小不等于成片渲染变快。

复验：`python -m unittest tests.test_geometry_pool tests.test_web_track`；`python studio.py build skirt` 后可断网从解压目录打开 `index.html` 检查拖动、跳步与选边。

### 1.10 浏览器确定性性能契约与内存观测（第五轮 A 路）

- **统计字段**：`viewport.stats` 在保留既有 `loads / cacheHits / builds / sceneBuilds / sceneHits / uploads / uploadBytes / pieceFlatBytes / piece*Builds` 的基础上新增：
  - `uploadBytesMax`：单次 `gl.bufferData` 的最大字节数；均值由 `uploadBytes / uploads` 得到。
  - `pieceBytes`：已分配进 WeakMap 几何扁平缓存的唯一 `Float32Array` 字节总和（弱引用缓存无法枚举回收，这是保守的累计分配量；与既有 `pieceFlatBytes` 同步）。
  - `sceneBytes`：当前 `sceneCache` 中静态场景层的实时字节总和；LRU 淘汰和 `replacePiece` 清空都会扣回/归零。
  - `scratchCapacityBytes`：装配复用 scratch 的当前容量字节；`peakCacheBytes`：`pieceBytes + sceneBytes + scratchCapacityBytes` 的历史峰值；`evictions`：场景层 LRU 淘汰次数。
- **确定性契约**（复用 `tests/test_viewer_keyboard.py`，不引入绝对毫秒门禁）：
  - 字节口径：`gl.bufferData` 拦截到的 `byteLength` 总和必须等于 `stats.uploadBytes` 增量，且单次最大值等于 `uploadBytesMax`（防止再次把浮点数个数当字节）。
  - 视图操作零重建：缩放、复位、线框开关前后 `builds / uploads / sceneBuilds / sceneHits / evictions` 增量全为 0。
  - LRU 淘汰与冷加载一致：构造 5 个不同静态场景快照，前 4 次只 build 不淘汰，第 5 次淘汰 1 项；返回已淘汰的快照必须重新 `sceneBuilds+1`（不能读脏缓存），且截图与首次加载逐像素一致；每步 `peakCacheBytes >= 当前常驻字节`。
- **实测（`/tmp/cup_latest.html` = 杯课几何 + 本提交 `engine/viewer.js`，headless SwiftShader）**：
  - 真实杯课 178 次上传：总 `10,969,512 B`，均值 `61,626.5 B`，p50/p95/max 均 `98,928 B`；单轮 7 次 `sceneBuilds`、90 次 `sceneHits`、4 次 LRU `evictions`，`sceneBytes` 峰值控制在 4 个快照内，`peakCacheBytes=641,136 B`（增量口径）。
  - 合成 30 物体 / 17,340 三角面、同一快照 24 个姿态：1 次场景编译 + 23 次命中，但每姿态仍整包上传 `1,456,560 B`（均值/p95/max 相同）；`scratchCapacityBytes=1,357,632 B`、`sceneBytes=1,408,008 B`。这量化了下一步静态 VBO 分离可消除的重复上传。
- **复验**：`python run_tests.py --browser`（临时两步课执行 `tests/test_viewer_keyboard.py`，含新增 `test_upload_and_memory_contract`、`test_scene_cache_lru_and_memory`）。

### 1.11 建模前的查找与选择器

- **Blender 可执行文件查找**：`toolchain._blender_candidates()` 改为按优先级惰性产出安装位置，固定路径命中后不再扫描 HOME（云主机 HOME 的 `listdir` 约 8 ms）。同一台机器、未设 `MOTION_STUDIO_BLENDER`、`/home/user/bin/blender` 存在时，`find_blender()` 中位耗时 38.4→13.6 ms（约 2.8×）；剩余主要成本是必须保留优先级的 `PATH` 查找。`studio.py --help` 整进程墙钟 157→88 ms（含约 50 ms Python 启动，约 1.8×）。
- **课程名与 Blender 参数延迟解析**：`studio.py` 不再在 argparse 建表时 glob 全部 `courses/*/*.json`（该机器约 21 ms），也不在 `--help`/`pack`/显式 `--blender` 时解析默认 Blender；正常课程只做一次直接文件检查，非法课程名仍列出可选课程并返回 2。正常 preview 的建模前查找从约 59 ms 降到约 15 ms；端到端仍由 Blender 启动、逐步快照和渲染主导，不能把两者相加当作整课加速。
- **目标选择器 `nearest`**：一次编辑内的多个 `near` 目标共享同一次包围盒扫描；包围盒改为单趟遍历，顶点/边/面中心直接算标量平方距离，仍保留原顺序与并列时先到优先。80×80 网格合成夹具：单目标顶点 4.4→2.0 ms、边 8.3→6.0 ms、面 4.3→2.3 ms；4 个目标顶点 17.6→4.1 ms（约 4×）。真实 T 恤/裙课的控制笼较小，查找本身仅约 7/13 ms，属于可扩展性整理，不构成端到端提速。

复验：`python -m unittest tests.test_toolchain tests.test_studio_timing tests.test_edits`；`python run_tests.py --keep-going`。

### 1.12 静态 VBO 常驻与动态缓冲分离（第五轮 B 路）

- **GPU 层生命周期**：`sceneCache` 里每个静态层首次被用到时上传到独立 VBO（布局为静态三角顶点在前、静态边顶点在后，均按顶点计数 `len/3`），之后同一快照跨姿态、导览提示、隔离/线框/练习切换都直接复用；只有 LRU 淘汰、`replacePiece` 或 WebGL 上下文丢失才 `deleteBuffer` 并扣回 `staticGpuBytes`。
- **动态缓冲**：`scratch` 与 `dynamicBuffer` 只装活动物体的 10 个绘制分区；同一快照换姿态时不再重复构造或上传静态物体。场景的静态 bounds 仍参与中心/半径计算，保持相机取景不变。
- **绘制顺序不变**：`plan` 按原分区 k=0..9 生成段列表：bin0 静态三角→活动三角 bin1/2；bin3 先静态边段再动态边段（保持原单缓冲中“静态边在前、活动边在后”的顺序），无实体三角且非线框/练习时仍跳过 bin3；bin6 仍先对全部分段做关闭颜色写入的深度预写，再混合绘制；bin7 静态 ghost 边；bin8/4/9 保持 5 次 pan 偏移描边；bin5 点保持原样。切换 VBO 时重新执行 `vertexAttribPointer`，uniform 查询缓存不受影响。
- **新增统计**：`staticUploads / staticUploadBytes / dynamicUploads / dynamicUploadBytes / staticGpuBytes / peakStaticGpuBytes`；既有 `uploads / uploadBytes / uploadBytesMax` 统计全部 `gl.bufferData` 调用（冷加载可能为 2 次：静态 VBO + 动态缓冲）。
- **浏览器回归**：`tests/test_viewer_keyboard.py` 新增 `test_static_vbo_reuse_across_poses`（冷加载静态+动态各 1 次上传，随后同快照换姿态静态上传 0 次、只传动态、画面随姿态变化）；`test_scene_cache_lru_and_memory` 更新为冷快照 2 次上传、LRU 淘汰后重新进入重新上传静态 VBO 且截图一致。
- **实测（同一云主机 headless Chromium SwiftShader）**：
  - 真实杯课 178 个 track 姿态：总上传字节 `8,286,792 B`（旧 10,969,512 B，降低 24.5%），`uploads=185`（7 次多物体快照静态 VBO 共 208,656 B + 178 次动态 8,078,136 B），单次上传均值 44,793.5 B、最大 69,120 B（旧均值 61,626.5 B、最大 98,928 B）。
  - 合成 30 物体 / 17,340 三角面、同一快照 24 姿态：旧版 24 次 × 1,456,560 B = 34,957,440 B；新版 1 次静态 1,408,008 B + 24 次动态 48,552 B = 2,573,256 B（降低 92.6%，13.6×）；热姿态单次上传 48,552 B，是旧版的 1/30；浏览器内姿态耗时中位 4.40→0.50 ms（只作同机参考）。
  - 像素一致性：杯课 44 姿态遍历 + 12 个代表姿态 × 12 种状态（导览 ghost/无导览、线框、隔离、导览+线框/隔离、三轮选边/已选/误选等）共 188 张 `#model` 截图与基线逐像素 0 差异；其中 9 个代表姿态命中多物体快照的 ghost 透明静态层（bin6/7）。

### 1.13 选区索引解耦、顶点 VBO 缓存与跨快照静态层复用（第五轮 C 路）

- **活动几何索引化**：活动物体不再把三角/边坐标展开重复写入每姿态缓冲；改为把活动顶点坐标（`pose[3] || g.base`）打包成顶点 VBO，再用 `Uint16Array/Uint32Array` 索引按原 bin1..9 分类写入 `ELEMENT_ARRAY_BUFFER`，绘制改为 `gl.drawElements`。索引按顶点编号直接引用 `tris/edges/vs`，不复制、不重排坐标。
- **选区与几何解耦**：只有顶点坐标对象变化时才上传 ARRAY_BUFFER（`vertexUploads`）；换选区/轮次/高亮/已选/误选只重写并上传索引（`indexUploads`）。若索引缓冲内容与上次完全相同则跳过上传（例如已选边从 bin8 末尾移到 bin9 开头时平铺索引顺序未变，只改 `plan` 的分段范围与颜色，反馈仍逐像素变化）；隔离/线框等纯视图切换可做到 ARRAY 与 ELEMENT 均 0 上传。
- **顶点 VBO 缓存与跨快照复用**：`baseVertexBuffer` 按基础坐标数组身份做 8 项 / 8 MB 上限的 LRU 缓存（淘汰或上下文丢失时 `deleteBuffer`）；`piece` 池化后的相同 `base` 跨快照/跨物体直接复用同一份 GPU 顶点数据。姿态覆盖坐标用独立 override 顶点缓冲，按上次对象引用复用；同姿态选区变化不会重传覆盖坐标。静态场景层改按“静态物体 key 序列”做缓存键（而非快照号），相邻快照共享相同静态物体时只编译/上传一次；`replacePiece` 仍清空静态场景缓存与 VBO。
- **绘制计划兼容**：`plan` 的静态段继续 `drawArrays`（静态 VBO 布局不变），活动段改为 `drawElements`（`ELEMENT_ARRAY_BUFFER` 偏移按索引字节宽度换算）；bin0/3/6/7 的静态段插入、bin6 全段预写后混合、bin8/4/9 五遍 pan 描边与 bin3 跳过条件均保持原顺序。
- **新增统计**：`vertexUploads / vertexUploadBytes / indexUploads / indexUploadBytes / vertexCacheBytes / peakVertexCacheBytes / vertexCacheEvictions / indexScratchCapacityBytes`；既有 `uploads / uploadBytes` 同时统计 ARRAY 与 ELEMENT 的 `gl.bufferData`；`dynamicUploads / dynamicUploadBytes` 为活动顶点与索引上传之和；`peakCacheBytes` 纳入索引 scratch 与顶点缓存。
- **浏览器回归**：`test_resident_pose` 更新为“隔离 0 上传、选区变化仅 ELEMENT 上传且 ARRAY 坐标上传恒为 0”；`test_stable_view_redraw` 同时统计 `drawElements`；`test_upload_and_memory_contract` 拦截两种 target 校验字节口径；`test_scene_cache_lru_and_memory` 验证后续冷快照只上传新静态 VBO、活动顶点/索引复用；`test_static_vbo_reuse_across_poses` 验证覆盖坐标变化只传顶点；新增 `test_cross_snapshot_and_selection_reuse` 验证跨快照共享静态 VBO 与选区只传索引。
- **实测（同一云主机 headless Chromium SwiftShader）**：
  - 真实杯课 178 个 track 姿态：总上传字节 `874,266 B`（B 路 8,286,792 B，-89.4%；第四轮基线 10,969,512 B，-92.0% / 12.5×）；`uploads=184`（静态 VBO 1 次 29,808 B + 活动顶点 162 次 788,736 B + 索引 21 次 55,722 B）；单次最大上传 29,808 B（基线 98,928 B）；`sceneBuilds=1`（从 7 降到 1，7 个共享 `Cylinder-14` 的多物体快照共享静态层）、`sceneHits=96`、`evictions=0`。
  - 合成 30 物体 / 17,340 三角面、同一快照 24 姿态：总上传字节 `1,509,412 B`（B 路 2,573,256 B，-41.3%；第四轮基线 34,957,440 B，-95.7% / 23.2×）；`uploads=26` = 静态 1 次 1,408,008 B + 活动顶点 24 次 93,312 B（每姿态 3,888 B）+ 索引 1 次 8,092 B；热姿态动态字节是 B 路的 1/12.5、第四轮基线的 1/374.7；浏览器内姿态耗时中位约 0.50 ms（与 B 路持平，收益主要在上传与内存）。
  - 像素一致性：杯课 44 姿态遍历 + 12 个代表姿态 × 12 种状态共 188 张 `#model` 截图与原始基线逐像素 0 差异（含导览 ghost 透明静态层 bin6/7、线框、隔离、三轮选边/已选/误选）。

## 2. 多轮实测记录（2026-12-22，云主机 4 核 / 7 GB / llvmpipe Mesa 23.2.1）

### 2.1 第一轮：测量/插桩与测试架构

- `tests/test_perf_contract.py`：8 项测试全部通过，~5.5 s；五类故障注入全部被对应契约抓到。
- `perf/perf_probe.py` 整轮：L0 2.5 s + L1 ~15 s = ~18 s（上限 58 s）。
- 视觉回归：对同一合成夹具渲染 19 张帧（含片头、片尾、逐步时间点、BEVEL 放大镜帧），改动前后 `cut.shot/hero` 像素字节 SHA-256 **完全一致**。
- 本轮只做测量/插桩与测试架构，**未实施优化**；下一轮优化的确定性入口来自 L0 的债与 L1 数据（见 1.1 与第二轮结果）。

### 2.2 第二轮：零视觉变化架构优化

**契约与探针**

- `python perf/perf_probe.py --level L0 --init-contracts` 重标定 `perf/contracts.json`；`perf/perf_probe.py --level all --json perf/baseline.json` 刷新基线（独占，无并发负载）。
- L0 全部确定性 ceiling 通过（2.5 s）：`static_shot` 首帧 render/upload/draw=1、history=3，后续 render/upload/font/film.frame/history=0；`camera_only` render=5 但 mesh/mat/material_data=1；`distinct_frames` render=5、upload/mat/material_data=1、history=15；`hero_frame` render/upload=1、`film.data=0`、history=0；`magnifier_frame` render=2、upload=1、`film.magnifier=1`、history=3、film.data=1。
- `python tests/test_perf_contract.py`：**9 项全部通过**（~8 s），含五类故障注入与新增 `test_page_stage_skips_verify_renders`。

**视觉与数据逐字节一致性**

| 对象 | 对比方法 | 结果 |
| --- | --- | --- |
| 合成夹具 19 帧（片头/片尾/逐步/放大镜） | 优化前后 `cut.shot/hero` 输出 PNG 像素 SHA-256 | 19/19 逐字节一致 |
| cup 真实课程 23 张 `cut samples` PNG | 优化前副本与优化后 SHA-256 逐文件对比 | 23/23 一致 |
| cup 相机轨迹 `.camera-track.npy` | 文件 SHA-256 / 字节长度 | 39,944 字节，完全一致 |
| cup page 产物 `lesson.ir.json` / `index.html` / `cover.jpg` | 逐文件对比 | 一致 |
| 跟练页 JS：`lastAtMost` 二分 | 在 cup preview 页对 `ir.steps/ir.track/cues` 6,026 组帧号对比原生 `findLastIndex` | 0 差异 |
| 跟练页 JS：`occluded` 预投影缓存 | 200 组随机查询点对比旧线性实现（同一随机顶点/三角面/投影） | 0 差异 |
| 浏览器键盘回归 | `tests/test_viewer_keyboard.py` 跑 2 步 block 课真实构建产物 | 通过 |

**真实耗时（cup 课程 21 步 / 61 s / 1828 帧，llvmpipe）**

| 项目 | 优化前 | 优化后 | 说明 |
| --- | --- | --- | --- |
| `preview` 总耗时 | 13.2 s | 12.8 s | export 5.05 / check 1.91→1.36（check 写轨迹 0.246 s，cut read 0.000 s）/ frames 6.44→6.14；总耗时中 6 s 为 22 张样张固定像素成本，故净改善被稀释 |
| cup `page` 阶段 | 5.73 s | **1.76 s** | 主因删除每步整帧断言空转（21 步 × ~142 ms） |
| 2 步 block 全量 build（验证用） | — | 34.0 s | export 4.36 / check 1.25 / render 27.19 / page 0.98 |

**L1 关键变化（本轮基线 vs 第一轮，详见 `perf/baseline.json`）**

- P08 导入期确定性操作：`film.data` 214/394/634/874 → **1/1/1/1**；`history.scan_steps` 427/3148/10136/20964 → **427/787/1267/1747**（scan slope 1.557→0.557）；墙钟净增长 0/98/342/586 ms（α≈1.64）→ 0/126/191/265 ms（α≈0.67，另一次独占运行 0/62/172/285、α≈1.40；含进程底噪与共享 CPU 噪声，以 ops 为主）。
- P04 镜头旋转 counters：`mesh_upload 5→1`、`mat_upload 5→1`、`material_data 5→1`，render/draw 仍为 5（必要像素成本）。
- P01/P02/P03/P06/P07 基本持平（llvmpipe 固定像素/回读与叠加层 2× 超采样路径未改，符合"零视觉变化"边界）。

**回归测试结果**

- `run_tests.py` 默认套件：unit tests（22 tests, OK）、`tests/test_perf_contract.py`（9 tests, OK）、`tests/test_edits.py`（PASS, 75.1 s）；`tests/test_native_replay.py` 停在已知上游偶发 `AssertionError: ('skirt same-version', 50)`（已在未修改提交上复现）。
- 其余套件单独跑全部通过：`tests/test_bow_intent.py`、`tests/test_bow_transfer.py`、`tests/test_course.py`（隔离构建/page/package/overwrite/stale/lock/失败构建检查通过）、`tests/test_share.py`（逐步骤 + 合并 GIF/WebP、1080×1920 竖屏、pack 与 `--only` 模式通过）、`tests/test_camera_track.py`（3 tests OK）、`tests/test_studio_timing.py`（3 tests OK）、`tests/test_frame_preview.py`（1 test OK）。
- 浏览器：`tests/test_viewer_keyboard.py` 通过（2 步 block 课构建产物）；cup preview 页（无 mp4）加载无 JS 报错（`initialized=true, gl=true`，仅 `lesson.mp4` 404 导致 readyState=0）。

### 2.3 第三轮微调：fit 轻量路径去冗余扫描

- 改动：`engine/film.py` 的 `_evaluate(surface=False)` 不再执行 fit 结果不需要的逐物体 `pts.min/max`、blob 统计与 `pos.copy()`；`_fit_values` 对单物体避免 `np.vstack` 拷贝。计数器与视觉路径不变。
- 验证：合成夹具 20 帧像素 SHA-256 与优化前一致；cup `preview` 产物 25 个文件（`.camera-track.npy`、`cup.json`、22 张样张等）逐文件 SHA-256 完全一致；`camera_track write` 0.260→0.188 s（-28%）。
- `perf/baseline.json` 已在变基到最新 `origin/master` 后独占刷新（第三轮）：P08 净导入 0/26/98/152 ms（墙钟 α 1.63，单样本有噪声；确定性 ops 仍为 `film.data=1/1/1/1`、`history.scan_steps=427/787/1267/1747`、scan slope 0.557）。
- 变基后复跑：`tests/test_perf_contract.py` 13 项通过、`tests/test_camera_track.py` 6 项通过、`tests/test_perf_verdict.py` 11 项通过；`studio.py preview cup` 25 个产物逐字节一致（含 `.camera-track.npy`）。
- 回归：`tests/test_perf_contract.py` 11 项通过、`test_perf_verdict`+`test_run_tests` 15 项通过、`tests/test_docs.py` 6 项通过、`tests/test_camera_track.py` 3 项通过、`tests/test_frame_preview.py` 1 项通过、`tests/test_course.py` 通过。`tests/test_native_replay.py` 的已知 `skirt same-version` 漂移仍未纳入本轮改动；`test_focus/practice/transfer` 仍依赖 `build/desk`，本工作区未构建。

### 2.4 第四轮：跟练页静态场景预编译

- 改动：`engine/viewer.js` 增加按几何 key 的扁平化 `Float32Array` 缓存、按快照静态层缓存（LRU=4）和复用 scratch 装配；`viewport.stats` 提供确定性计数；`tests/test_viewer_keyboard.py` 新增 `test_static_scene_reuse`。
- 验证：杯课 179 姿态 × 2 轮中位 0.9→0.1 ms、总 284.9→81.8 ms；合成 30 物体大场景中位 8→0.3 ms、总 2,214→152 ms；两版上传次数（356）与真实字节数（杯课 21,939,024 B、合成 209,869,392 B）完全相同；120 张交互状态截图逐像素一致。早期文档把浮点元素个数误写成字节，已按 `byteLength` 更正。
- 复验：`python run_tests.py --browser`（会临时构建两步课并跑 `tests/test_viewer_keyboard.py`），或对任意带 `lesson.mp4` 的完整构建执行 `python tests/test_viewer_keyboard.py <index.html> --chromium <浏览器>`；查看 `viewport.stats` 可核对静态层编译/命中次数。

### 2.5 第五轮 A 路：浏览器性能契约与内存观测

- 改动：`engine/viewer.js` 新增 `uploadBytesMax / pieceBytes / sceneBytes / scratchCapacityBytes / evictions / peakCacheBytes`，LRU 淘汰/清空时同步维护 `sceneBytes`；`tests/test_viewer_keyboard.py` 新增 `test_upload_and_memory_contract`（字节口径 + 视图零重建）和 `test_scene_cache_lru_and_memory`（5 快照淘汰 + 冷加载像素一致 + 峰值账目）。
- 验证：`python3 -c "import run_tests; print(run_tests.browser_smoke())"` 通过（键盘/驻留/静态复用/字节内存契约/LRU/盲选/播放/转移缓存）；杯课 178 次上传字节均值 61,626.5 B、p95/max 98,928 B；合成 24 姿态整包上传 1,456,560 B/次。
- 结论：P0 先锁住确定性操作计数和真实字节口径，不设绝对毫秒门禁；下一步 B 路再拆静态 VBO。

### 2.6 第五轮 B 路：静态 VBO 常驻与动态缓冲分离

- 改动：`engine/viewer.js` 将静态场景层拆为按快照懒上传的独立 VBO（三角+边按顶点计数分段），动态分区改走 `dynamicBuffer` 与独立 scratch；`draw()` 改为按原 k=0..9 顺序消费静态/动态分段计划，保留 bin3 混合顺序、bin6 深度预写+透明混合、bin7 ghost 边、bin8/4/9 五遍 pan 描边；新增静态/动态上传与 GPU 字节统计，LRU/清空/上下文丢失释放静态 buffer；`tests/test_viewer_keyboard.py` 新增 `test_static_vbo_reuse_across_poses` 并更新 LRU 计数契约。
- 验证：`python3 run_tests.py --keep-going --strict-perf` 全 PASS；`python3 -c "import run_tests; print(run_tests.browser_smoke())"` 全 PASS；`python3 /tmp/compare_pages.py /tmp/cup_base.html /tmp/cup_b.html` 188 张截图 0 像素差异。
- 量化：杯课上传字节 10,969,512→8,286,792 B（-24.5%）；合成大场景 34,957,440→2,573,256 B（-92.6%，13.6×），热姿态单次上传 1,456,560→48,552 B（1/30）。
- 风险：静态 VBO 按 LRU=4 场景数而非字节设限；`scene.tri/edge` CPU 副本仍保留（`sceneBytes` 仍计入）；选区/顶点覆盖仍会重建并重传活动物体动态缓冲（下一路 C 处理）。

### 2.7 第六轮 B 路：`film.cage` 空间分格与逐字节回归

- **改动**：新增 `engine/cage_surface.py` 作为 `film.cage` 的最近面投影实现：目标顶点先按原始字节去重（保留 `-0.0` / NaN payload 区分），再落入均匀网格；每个三角形只在自身 AABB 外扩一格的候选点里求最近点，最近距离仍大于一格的点走全量补算。平局保持最小三角形索引，三角形跨度超过 `SPAN_GUARD_CELLS=4096` 时退回全量候选，防止细长面枚举大量空格。`engine/cage_motion.py::project_surface` 保留作 oracle，逐字节对照。
- **正确性边界**：发现 NumPy 单行 matvec 与 ≥2 行批量的 FMA/舍入路径相差 1 ULP；因此每次评估批不足两行时复制到两行（仅当调用方原本至少有两个目标顶点），并增加单行候选/单行回退回归。另一处边界是目标点大面积落在网格远处时回退会变慢：预检目标到笼包围盒的距离，若 ≥25% 目标已超出一格（且唯一目标 ≥16），直接执行一次全批基准投影，避免“网格扫描 + 全量回退”双份成本；退化面、零面积面、等距面、连续修改器变形与跨度保护均有字节一致测试。
- **合成与真实对照**（`python3 perf/bench_cage_surface.py --trials 2 --build-root build --json build/cage-bench.json`；同机 4 核 Linux/Blender 5.2.5，oracle 为原参考循环）：
  - 真实最大对：高脚花器 `T=6400 / 去重目标 U=3202 / 原始目标 19200`，oracle 32.07 s、旧去重参考 4.57 s、分格 0.601 s（相对旧去重 7.61×，相对原循环 53.4×）；台灯 `T=3328 / U=1666`：8.89 s → 1.37 s → 0.309 s；花器 cavity `T=3712 / U=1858`：10.72 s → 1.65 s → 0.330 s；三者位置与法线均与参考循环逐字节一致。
  - 分格统计：花器最大对索引构建 6.8 ms、候选测试 324,823 次（占 `T·U=20,492,800` 的 1.6%）、每三角形候选 p50=8 / p90=96 / max=163、回退 0、跨度退回 0、占用网格 1498 个；峰值内存由 `tracemalloc` 计 1.97 MB → 2.87 MB（索引与唯一目标常驻）。
  - 极端场景：均匀面片 5.08×；密集团簇（目标离笼较远）自适应全批 0.305→0.309 s；细长三角面/多尺度/回退场景与参考一致，耗时与旧参考相当（约 0.97–0.89×，因候选几乎无剪枝或回退主导）；跨度保护极小样本仍正确退回全量。
- **端到端回归**：在 508daae 基线与 B 工作区各自全新构建 `lamp` / `goblet` / `goblet_cavity` preview，三课 `.camera-track.npy` 逐字节完全一致（maxdiff=0，分别 73,784 / 58,808 / 75,512 字节）；`geometry-check` 5.33→2.73 s、3.99→2.69 s、2.69→2.20 s。Blender 原生导出的 `mesh.json` 行顺序与 llvmpipe 预览 PNG 像素存在既有非确定性，因此不以它们做字节基线；以参考循环输出、相机轨迹和几何测试为准。
- **复验**：`python3 -m unittest tests.test_cage_surface tests.test_cage_motion`；`python3 perf/bench_cage_surface.py --trials 2 --json build/cage-bench.json`；`python3 run_tests.py --strict --keep-going`。下一步暂不引入 BVH，先用 `stats`（候选分位、回退点、跨度网格数、索引/搜索耗时）监控真实课程；若出现候选数长期高位或回退占比 >25% 的课程，再评估分层结构。

### 2.8 第五轮 C 路：选区索引解耦与跨快照复用

- 改动：`engine/viewer.js` 把活动几何改为“顶点 VBO + 索引缓冲 + drawElements”，静态层按静态物体 key 序列共享缓存，加入基础顶点 VBO 的 8 项/8 MB LRU 缓存、覆盖坐标引用复用与索引内容去重；新增顶点/索引上传与缓存统计；`tests/test_viewer_keyboard.py` 更新驻留/稳定重绘/字节/ LRU/静态 VBO 契约并新增 `test_cross_snapshot_and_selection_reuse`。
- 验证：`python3 tests/test_viewer_keyboard.py <两步课 index.html> --chromium /usr/local/bin/chromium` 通过；`python3 run_tests.py --keep-going --strict-perf`、浏览器 smoke（见交付日志）通过；188 张截图像素 0 差异。
- 量化：杯课总上传字节 8,286,792→874,266 B（-89.4%），较第四轮基线 -92.0%；合成大场景 2,573,256→1,509,412 B（-41.3%），较第四轮基线 -95.7%；杯课静态场景编译 7→1。
- 结论：P1 选区零坐标上传已落地（选区/反馈只改索引，隔离/线框可 0 上传）；P2 跨快照静态层与池化顶点复用已落地。离线绘制计划与按字节静态缓存预算仍属后续。

### 2.9 第七轮 C 路：原生重放浮点标定与几何意图变异测试

- **原生重放验收契约**：旧 `signature()` 先把坐标 `round(..., 5)` 再按 Counter 精确比较，`1e-7 m` 的浮点抖动跨过十进制舍入边界会放大成 `1e-5 m` 的伪差异（见 `skirt same-version`）。新实现保留离散字段精确比较（顶点/边/面/三角数量、面度数分布、边度数分布、连通分量、选择重数、修改器栈与 `stacks.json` 字节），仅对原始顶点/边/面坐标、选择点与 target 坐标做容差比较；`TOLERANCE = 5e-7 m`，`tests/test_native_signature.py` 先锁住“离散字段拒绝、超容差拒绝、修改器顺序拒绝、stacks 精确比较”。
- **实测标定**（`python3 scripts/calibrate_native_replay.py --runs 3 --json build/topology-report/native-calibration.json`，Blender 5.2.5 LTS，同一门课 3 次独立原生回放，两两对比）：`cup` 2 组对比共 2,880 匹配点，坐标最大漂移 0；`skirt` 2 组对比共 18,816 匹配点，最大漂移 `3.332e-8 m`；合计 21,696 匹配点，target 最大 `4.912e-9 m`，变换漂移 0，离散不匹配 0，未匹配点 0，`stacks.json` 逐字节一致、签名全一致。`5e-7` 约为观测最大值的 15.0 倍，同时比旧 `5e-6` 紧 10 倍；`tests/test_native_replay.py` 真实通过（67.4 s）。
- **几何意图变异测试**：`scripts/intent_mutations.py` 在真实 Blender 导出与 `engine/check.py` 上构造 10 个错误变体（台灯 5：封底、删 `MODUP` 错序、删灯罩 `BEVMOD`、灯罩上移 0.10 m、壁厚 0.025→0.002 m；花器 5：删 `FILL`、删 `SOLID`、删 `SUB`、底环上移、杯口缩放 1.036→0.80）。两门正式课原始模型控制组均 `geometry OK`；错误变体 **10/10 拒绝（100%）**，无导出失败或存活变体。实际首先拦截层：`size` 5、`center` 2、`modifiers` 1、`rays` 2（部分变体会先被外层尺寸/中心契约拦下，属于纵深防御；指定层的正反例另由 `expect.modifiers`/`expect.rays` 单元与 `test_goblet_intent.py` 保证）。并行补充的 `tests/test_goblet_mutations.py` 另对 cavity 探针证据与模型做 19 个变异，全部 19/19 拒绝。
- **全量严格门禁**（提交 `1b0717f` 合入后 `python3 run_tests.py --strict --keep-going`）：12 个套件全 PASS（总 549.3 s），包含新增 `test_goblet_mutations.py`（63.7 s）、`test_goblet_variants.py`（31.8 s）、`test_native_replay.py`（67.4 s）与 unit tests（8.9 s，含 `test_intent_mutations`/`test_native_calibration`）；此前失败的 `skirt same-version` 已修复。
- **真实成片与离线包复验**（同一台 4 核 Linux / llvmpipe，Blender 5.2.5 LTS）：`python3 studio.py build lamp` 178 s（render 165.25 s，geometry-check 3.20 s，44 步/196 暂停点）与 `build goblet` 147 s（render 133.37 s，geometry-check 3.11 s，35 步/207 暂停点）均成功；`preview` 复核 geometry-check 2.94 s/2.82 s、preview-frames 8.67 s/6.91 s。`pack lamp --version V1`（8 s）与 `pack goblet --version V2`（6 s）生成离线包；完整解压后校验 9 条 SHA-256、`ffprobe` 1440×810/h264/yuv420p/30 fps/AAC（`silent.mp4` 无音轨）、`ffmpeg -v error -xerror` 全片解码、Chromium 146 实际网页回放（`tests/test_lessons.py::playback`，44 步/196 cues 与 35 步/207 cues，无 pageerror/失败请求）及解压包内 `replay.py` 独立原生重放（44/35 步，Blender 5.2.5 LTS，无 `.incomplete`）全部通过；成片时长 133.67 s / 103.20 s，离线包 13.18 MB / 12.14 MB。

## 3. 真实裙课：构建速度和改稿反馈

以下是 2026-12-22 记录的另一组 Linux Blender 4.3.2 / llvmpipe 实跑，不与上面的合成探针耗时混算，也不能与云主机 Blender 5.2.5 或 `docs/COURSE-PACING.md` 的高脚花器记录直接比较。

| 对照 | 结果 | 边界 |
| --- | --- | --- |
| 76 步同节奏整课，1440×810、7,205 帧 | 完整构建 18 分 13 秒 → 9 分 34 秒 | 同机实跑；只比较构建，不含另行打包，也不外推到硬件 GPU |
| 含更新节奏的 [7858ad8](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/commit/7858ad88af8555b62e2ba18cef8892fea7f75b66) | 构建 9 分 31 秒，产物 5,717 帧 | 帧数不同，不用来计算等画幅、等帧数的优化收益 |
| [b65a4b1](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/commit/b65a4b115a7ea0be6f7014d4a96334291d891533) 的三张指定帧 | 首次约 64 秒，同一快照命中约 5.3 秒 | 两次原始 RGB 一致；衡量的是改稿反馈，不是整课提速 |

在独立工作目录、同一 Blender 和 GL 后端下复测。第一次 `frames` 会准备并校验草稿快照，第二次用相同帧号复用；报告位于 `build/skirt/draft-frames/` 下本次出图目录的 `frames.json`。比较完整构建时，先固定课程步数、分辨率、帧数与选区内容，再比较各阶段日志。

```sh
python studio.py frames skirt --frame 30 3000 5675
python studio.py frames skirt --frame 30 3000 5675
python studio.py build skirt
```

指定帧使用 [README 的草稿入口](../README.md#构建与打包课程)，不替代正式构建验收。播放节奏、时间轴改动和分享素材体积见 [课程节奏与成片记录](COURSE-PACING.md)。

### 跟练页：复用已展开的网格组件

同一份 76 步裙课快照，离线 Chromium 各跳 76 次：计算包围盒、展开面、展开边均由 77 次降到 30 次，展开数组累计分配 22,431,744 → 6,210,048 字节。该计数不是浏览器峰值内存；GPU 上传次数和字节数不变。
76 次上传逐次比对均一致，另抽查六张 3D 视口 PNG 全部逐字节一致。常规回归：`python tests/test_viewer_keyboard.py <本地 index.html>` 验证共享与独立拓扑/坐标的上传数据，`python tests/test_transfer_cache.py` 验证换题和换视角的失效边界。

### 原生导出：减少重复读取求值网格

在 Blender 4.3.2 单线程的同一次裙课导出中，对每份求值网格交替运行旧、新三角行生成逻辑。77 份结果完全相同（66 份三角面、11 份无三角面的快照），读取与组装子阶段 4.210 → 1.860 秒。本次 `mesh.json` 序列化另用 6.773 秒，未改变格式或门禁，不将子阶段收益视为整课加速。

`python -m unittest tests.test_snapshot_rows tests.test_native_signature` 验证读数复用和行顺序；`python studio.py build skirt` 走正式的独立 Blender 重放入口。用 `MOTION_STUDIO_RENDER_STATS=1` 查看成片阶段读数；使用同一冻结快照，前后抽查 12 张裙课原始 RGB 完全一致。

### 成片合成：复用操作栏与重复面角投影

- 裙课 5,552 个步骤帧中，右侧操作栏实际绘制 1,438 次；进度条、指针及浮层仍逐帧绘制。固定非均匀视口输入的 528 帧 A/B/B/A 合成对照约 2.69–2.74 → 1.19–1.38 秒，不含三维绘制。独立差分覆盖 5,717 个时间轴帧与 300 次乱序跳帧。指定自定义字体时保留直接绘制。
- 细分、实体化和倒角的过渡投影在测过的常规 float64 行布局下复用同字节的 XYZ 查询，按原角点顺序还原。实际投影公式和平局遍历保持不变；特殊布局及批次见本节末的数值护栏。冻结裙课四个过渡的 13,056 个角点合为 2,240 个查询；最近面投影阶段约 3.07 → 0.52 秒，两个输出数组逐字节一致。另一份真实高脚杯快照的细分过渡为 11,136 → 1,858 个查询，冷投影约 4.29 → 0.59 秒，输出同样逐字节一致。以上不是整课构建计时。

复验：`python -m unittest tests.test_cage_motion tests.test_perf_contract`。真实帧可用 `python studio.py frames skirt --frame 165 2640 2757 2886 3518 5716` 在同一冻结快照上核对 `frames.json` 的 RGB 摘要；不要用两次独立 Blender 求值替代同源差分。

### 裙课完整成片同源对照

同一台 Linux 软件渲染机（Blender 4.3.2、llvmpipe LLVM 19.1.7、FFmpeg 7.1.6），先跑 `cb8d7f6`，再跑 `4a2448b`。两次读取同一份 76 步课程、同一份 Blender 求值快照和相机轨迹，输入 SHA-256 在对照期间没有变化；都是 1440×810、30fps、5,717 帧。

| 成片阶段 | 旧版 | 新版 |
| --- | ---: | ---: |
| 渲染入口到输出就绪（不含 Blender 导出、几何检查、网页或打包） | 249.23 s | 226.12 s |
| 帧生成及其 GPU 同步 | 217.81 s | 193.67 s |
| 向 FFmpeg 写入 RGB（含回压，不等于编码耗时） | 21.56 s | 23.02 s |

有声、静音 MP4 各自逐字节相同。单轮 A/B 的成片阶段少约 23 秒（9.3%）；不外推到其他机器，也不把随后修复 `python -O` 等待编码器的改动算作提速。

复测用两个独立检出，在同一冻结输出目录串行运行各自的 `engine/render.py skirt.json`，设置 `MOTION_STUDIO_RUN_TRACK=read`、`MOTION_STUDIO_RENDER_STATS=1`。每轮单独保留日志、`lesson.mp4` 和 `silent.mp4`，用 `cmp` 对照，避免第二轮覆盖第一轮。

### 分格投影复核：由暂缓到带护栏上线

同一 Blender 4.3.2 / NumPy 2.5.4 云端环境，固定灯、FILL 花器、裙课的十个修改器过渡，对去重全扫描与实验分格做单线程 A/B/B/A 比较。实际样本的投影点和法线逐字节一致。最大花器实体化局部约 3.37 → 0.48 秒，台灯倒角约 1.68 → 0.44 秒；这些是冷投影，不是整课加速。

但合成反例已证实：NumPy 的矩阵向量乘法随数据类型、布局和批次变化，可能使近等距面选到另一条法线；实验分格甚至在默认 32 格时也出现过。该轮暂缓分格（f97042a），之后 B 路提交 7944345 处理了两行批次补齐、布局回退和跨度保护，并已接入 `film.cage`。不要以新候选作为旧输出的验收真值；以原全批次 `_project_surface` 作参照，运行 `python -m unittest tests.test_cage_motion tests.test_cage_surface`。跨 Windows/BLAS 尚未由本轮独立复测。

f97042a 另行确证了单目标去重、float32 和列优先布局的变化，因此该版本的去重路径仅限原生 float64 行优先 XYZ（含普通跨列步幅）且至少两个唯一查询；其他输入直接保留原批次。本机对上述十个实际修改器快照，去重路径与未去重参考的完整投影点、法线也均逐字节一致。

后续独立复审在普通尺度下构造两片近等距候选面：格号舍入可把实际更近的一片移出一格候选邻域，产生错误位置和法线。另有混合非有限坐标、有限跨度溢出、极远点的索引越界反例。现已把候选 AABB 扩至两格，保留一格距离的全扫回退，并检查索引安全与坐标分辨率；有疑问的输入保留原全批次计算。此外按三角面统计逻辑候选数量（含零候选，密集面不重复计数），不会将单行补齐当作实际逻辑目标。

Linux Blender 4.3.2 / NumPy 2.5.4 同一冻结快照单线程复验：十个台灯、FILL 花器、裙课过渡仍与未去重全扫的投影点及法线逐字节一致；新增护栏前后 A/B/B/A 的每课冷投影中位数之和分别为 0.549→0.613 s、0.724→0.857 s、0.222→0.263 s（单组本机测量，不代表整课耗时）。独立复核 600 组近边界及 100 组混合布局合成测试也一致；花器两张实际过渡 RGB 帧一致。近边界修正的开销可接受，现有几何缓存已经把单阶段冷成本压低，不再增加跨阶段持久投影缓存。Windows/其他 BLAS 尚需单独运行差分。

### Viewer：固定课程轨迹复测入口

生成两份来自同一 Blender 快照与 Lesson IR 的跟练页（仅替换受测 Viewer 实现），然后在同一台机器、同一浏览器、同一渲染后端运行：

\`\`\`sh
python perf/bench_viewer.py candidate/index.html --baseline baseline/index.html --pixels --framebuffer --gpu-timer --json build/viewer-report.json
# 快速抽样：每隔 4 个可见 track 姿态取一个，最后一个总保留
python perf/bench_viewer.py candidate/index.html --stride 4 --json build/viewer-sample.json
\`\`\`

工具固定视口、DPR 与 reduced-motion，直接加载完整可见 track 姿态，不包含视频解码、网页构建与首次网络加载。每页新建独立浏览器 context；拒绝比较不同几何/IR SHA256、渲染器、画布尺寸或帧序列。报告包含 CPU 提交、显式 GL finish 等待的 P50/P95/P99、实际 draw call/三角面/线/点提交数量、GL 上传字节、分配字节以及 Viewer 统计的开始/结束值。\`gpu_timer_ms=null\` 表示未测真实 GPU 时间，不能用 finish 等待替代。\`--pixels\` 单独执行截图遍历，并等待两个浏览器绘制帧再抓取画布（GL finish 不代表浏览器合成完成），对解码后的 RGBA 而非 PNG 文件字节取摘要；像素差异产生非零退出。`--framebuffer` 另外在同一个 JS 绘制任务中调用 readPixels，并报告完全透明帧；原始 GL RGBA 与合成截图分别比较，不互相替代。墙钟受 CPU/GPU 与浏览器调度影响，仅作同机诊断；绝对毫秒不进入门禁。真实驱动显存不由 Viewer 自带计数完整覆盖，因此保留可观察的资源统计而不冒称进程/显存峰值。

静态索引布局、动态脏区候选在上线前可以先从真实跟练页估算：

```sh
python perf/bench_viewer_geometry.py build/cup/output/cup/index.html build/skirt/output/skirt/index.html
```

它按 Float32 字节身份和连续区间估计局部上传的字节/调用量，包含正负零差别、16/32 位索引边界和静态场景 LRU；不包含选区索引、跳步、片头片尾、驱动开销，也不代表真实渲染速度。初步真实杯课、裙课的一段更新仅省约 6.7% / 6.2% 的 **override 坐标**字节；裙课使用最多四段可将 5.123MB 降到 3.795MB，但估计调用量从 304 增至 1189。暂不增加这条复杂路径。仿射拟合（Float64 拟合并只舍入一次至 Float32）也没有得到真实杯课全部坐标严格一致的证据；未启用矩阵化。合并的静态索引布局仍有空间，但要与绘制次序、缓冲生命周期、像素一致及实测内存一起验证，不把理论 73% 当作整机收益。

**生产渲染复核（7c5af81，同一冻结花器快照）**：llvmpipe / 2 软件渲染线程、OpenBLAS 单线程，原 `movie_frame` + `feed_encoder`，抽取横屏 1440×810 的 48 帧（0–11、907–918、2805–2816、2991–3002），libx264 veryfast CRF15 输出 null sink。准备 0.808 s；48 帧 feed 5.378 s，其中画面生产 4.743 s（88.2%），嵌套的 GL 渲染及同步读回 3.687 s（占 feed 68.5%，不可再与画面生产相加），RGB 序列化 0.065 s，写编码器管道 0.479 s，末尾等待编码器 0.090 s。这个抽样有意混合片头片尾及造型阶段，不代表整课渲染速度，也不包含音频和封装。相同花器快照的最新几何检查 35 步通过，3.612 s。尝试为片尾背景样式绕过将被覆盖的 shader 分支，釉面与普通材质代表帧均像素一致，但 ABBA / BAAB 耗时差异不稳定，故未合入。

可用已构建的同一课程快照在其目录运行 `MOTION_STUDIO_RENDER_STATS=1 python /path/to/engine/render.py goblet.json` 检查整片生产、RGB 序列化、编码器管道和收尾时间；不要把管道写耗时误称为独立编码耗时。课程正常构建和打包入口仍是 `python studio.py build goblet` 与 `python studio.py pack goblet --version V1`（使用尚不存在的发布版本号）。

**整课基线复跑（2f323ea，杯课，Blender 4.3.2 / llvmpipe EGL）**：本机单课串行，LP_NUM_THREADS=2、OpenBLAS/OMP 单线程，无分享衍生片。21 步、79 暂停点；实测输出 1440×810、30 fps、1828 帧。
| 阶段 | 实测秒 |
|---|---:|
| 冻结原生回放 | 0.05 |
| Blender 导出 | 2.15 |
| 几何校验（通过） | 0.77 |
| 渲染、编码、音频与发布 | 124.77 |
| 网页生成 | 2.53 |
| build 总墙钟（含未单列开销） | 130.58 |
| pack 总墙钟（双视频解码与 ZIP 校验均过） | 3.07 |

build 的渲染阶段占总墙钟 95.5%。进程树 RSS 每 0.3 秒采样，build 峰值采样约 661 MiB、pack 约 135 MiB（相加的 RSS 可重复计共享页，不是精确的私有内存峰值）。跟练页为 2,070,642 字节。该整片基线不是本轮 Viewer 改动的前后渲染速度实验，不外推到其他课程/显卡。

方法参考：[AI-All-Round-Bench 性能题说明](https://github.com/Wendystar0628/AI-All-Round-Bench/blob/main/topics/%E5%8D%81%E9%A1%B9%E5%85%A8%E8%83%BD/README.md)。借鉴其同场交错基线、把预处理与传输纳入成本、每次性能实验同时验正确性的评测思路；它的 CUDA 光追任务与本项目软件/硬件 OpenGL 教学渲染不同，不直接套用其算法或目标倍数。

**Viewer 实际无用展开与恢复验证（同一杯课 track，Chromium 143 / SwiftShader）**：178 个可见姿态从相同几何与 IR 加载，新增 tri/edge 展开构建各 11→0 次、轨迹中的展开字节 471,600→0，基础包围盒构建保持 11 次。上传保持 861,892 B，drawArrays 291、drawElements 584、提交三角面 233,332，未减少实际绘制或几何。相同工作负载的 CPU/GPU 时间受软件渲染调度影响，两次测量方向不一致，故不宣称 FPS 提升。独立的同步 WebGL readPixels 对照 178/178 帧 RGBA 一致且无空帧、无 GL 错误。浏览器合成截图首轮 176/178 一致；两帧逐一重新绘制并等待后，旧/新各四次截图完全一致。第二轮整轨迹仍见 4 个差异，同一版本跨轮也各出现 2 个不同摘要，不能宣称整轨迹截图逐字节全同；原因未最终证实，原始帧缓冲与合成截图需分别验收。

真实 WebGL_lose_context 测试覆盖丢失时请求新姿态（无 GPU 上传）、恢复后重建 shader/uniform/vertex/index buffer、保留线框/隔离、空场景重新进入，以及真实双物体裙课的静态 VBO 重传；这些定点恢复截图一致、无 GL 错误。迁移题既有离线回归通过。当前仍缺物理 GPU / Windows / Safari 及长课程进程内存实测，未把计数估算为真实驱动显存。

正式工具的 readPixels 复验再次得到杯课 178/178、裙课抽样 29/29 非空且原始 RGBA 完全一致；后者新增展开 27→2 次，5,133,312→538,368 B，上传 1,448,992 B、绘制调用数不变。裙课合成截图 28/29 一致，单个未稳定摘要仍独立记录。杯课 1705 帧另用相同先前 16 个姿态序列重试（旧/新各两遍），截图、提示文本、对象及聚焦状态均一致。实际杯课完整 MP4 + 同一冻结几何的候选 Viewer 页面已通过 `tests/test_viewer_keyboard.py` 全套；核心单元门禁 111 项、离线迁移回归、L0 与全部 8 项 L1 性能探针通过。渲染器未改；以上不代替 Windows/硬件 GPU 或全套 Blender 原生课程回归。

网页版复审后补强：`--framebuffer` 的可见姿态不允许完全透明，也必须提供完整采样及非空记录；相同空白缓冲不能通过。真实杯课抽样正控（13 个非空姿态）仍通过，两份同一人为禁止 draw 的页面负控在两帧均透明、RGBA 哈希完全相等时返回退出码 1。这一负控验证的是诊断工具，不代表生产页面曾出现空白。

后续实验优先级（复审建议，尚未实现）：先对整课帧输入作只读依赖分布分析，确认现有帧缓存还漏掉多少完全重复的真实 GL 工作；第二，单独测量生产、读回、合成与编码的异步重叠是否能在同样顺序、像素、音轨下缩短整片；第三，用真多物体课程验证静态索引化的首次上传与驻留收益是否抵消资源管理复杂度。Viewer 当前同步诊断的 CPU 提交时间含 GL 包装计数开销，而且逐姿态调用 gl.finish 改变正常流水线；需要另设自然播放/交互的独立计时模式，不将这些数直接解释为 FPS。

复审恢复分支：空场景调用 assist.clear 后正常恢复原提示（真实测试补精确断言，原先怀疑未复现）；实际 WEBGL_lose_context 恢复时故障注入 createBuffer 返回 null，旧逻辑未报告失败，新逻辑清理部分 program/index，禁用绘制并显示「3D 恢复失败，请刷新页面」，随后请求姿态不再上传 GPU 数据。实际杯课 MP4 的正常恢复、空场景、失败负控均通过。未声称真实驱动曾发生该注入故障。

### Overlay 图层完整课程实验

基于 f4b976d 的三份真实冻结课首次完整普查：

| 课程 | overlay 请求 | 相同上一 overlay 完整依赖 | 最近两条完整依赖候选 | 上一条候选计划读回 / 总量 |
|---|---:|---:|---:|---:|
| 杯 | 687 | 309 | 477 | 1,061,965,776 / 2,046,399,248 B |
| 花器 | 1081 | 207 | 306 | 269,745,632 / 1,442,226,032 B |
| 裙 | 2959 | 1408 | 2269 | 5,847,317,536 / 11,054,707,296 B |

**完整冻结裙课 A/B（同机串行，两次各一轮）**：f4b976d 与候选 c90fac6；相同 Blender 4.3.2 导出快照及已验证相机轨迹、5717 帧、1440×810、30 fps、llvmpipe LLVM 19.1.7（LP_NUM_THREADS=2，OpenBLAS/OMP 单线程），原同步编码器且原 RGB 缓存打开。记录的是完整 `render.py` 墙钟（含编码、音轨、remux/发布），不含 Blender 重新导出、网页或 pack；非统计置信区间。全部输入 SHA256 前后复核一致。

| 指标 | f4b976d | 候选 |
|---|---:|---:|
| 完整成片墙钟 s | 324.124 | 305.505 |
| 画面生产 s | 286.433 | 264.297 |
| 写编码器 s | 25.849 | 27.649 |
| 场景绘制 / 全屏着色 | 3750 / 1923 | 3750 / 1923 |
| Overlay 绘制请求 | 2959 | 2959 |
| Overlay 实际读回 | 2959 | 1551 |
| Overlay 读回字节 | 11,054,707,296 | 5,207,389,760 |

净墙钟减少 18.619 秒（5.74%）；画面生产减少 22.136 秒（7.73%）。1408 次真实图层缓存命中与初轮完整依赖普查一致，实际读回量下降 52.89%，不代表墙钟同比下降。包含同轮冻结数组加固的净结果，未单独隔离冻结拷贝成本；未跳过任何一层深度绘制。

两份有声成片逐字节相同（SHA256 `435c0f371b74876c234bdad9bd564f4f8b903e207666b99baeb79eccfb5bcd79`），两份静音成片亦逐字节相同（`8e7c0aa4f6c14c1cc5a9d65be391b470765f9b740eabb6359e33bd0f842658d4`）。测试命令见 PERFORMANCE.md；未验证物理 GPU/Windows 等其他后端的墙钟。

补充未编码像素验收：使用现有 `cut.py --movie-frames`，同一冻结花器 29/29 帧、裙课 24/24 帧 RGB SHA256 与旧版一致；合成负控在旧版确实失败。

### R21 封闭场景联合 RGB / Overlay 试验（独立分支，默认关闭）

基于 a6a758ac。A（R20）只省无 Overlay 的场景，整片未达到预期，因此不纳入通用延迟深度状态机。假设从零设计，渲染器应显式拥有一个完整的消费者计划：同一个主视口最多一条叠加；细节视口独立；CPU inset 在合成图之后执行。四个问题：能否完全删除无消费者的 GL 工作？能否用原有精确键证明而不是猜测？通用调用者怎样保持共享深度？删除绘制是否真的能缩短真实完整轨迹？

`render_terminal` 仅接受完整零/一 Overlay 命令；原 RGB 与原始精度 Overlay 图层必须同时精确命中（无叠加时仅需 RGB）。命中直接返回新 RGB 与原 Pillow 直 alpha 合成；未知、不匹配、超过容量或关开关即走普通 eager render + overlay。终端结束不暴露深度；再次通用 Overlay 必须先成功渲染，异常不保留可用键。不改变几何、影像尺寸、帧率、画质或音轨。默认 `MOTION_STUDIO_TERMINAL_FRAME=0`；不接受通用 pending depth recipe，不扩容缓存。

重新以 Blender 4.3.2 导出并核对三课几何，冻结课件、相机轨迹和四个快照文件。全序列无绘制普查（缓存策略与精确键不变，非实际速度）：

| 课程 | 成片帧 | 场景请求 | RGB 无 overlay | RGB + 精确单次 overlay | 终端候选 | RGB 命中但 overlay miss |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 杯 | 1828 | 1146 | 86 | 309 | 395 | 7 |
| 花器 | 3096 | 1437 | 63 | 207 | 270 | 0 |
| 裙 | 5717 | 3750 | 400 | 1408 | 1808 | 19 |

三课每个场景至多一个 Overlay 消费者；裙课 1808 个候选同样具有材质绘制。完整杯课同构建、同机 EGL llvmpipe，单进程顺序新进程观测 A/A/B/B（相同候选源，A 关开关，B 开开关，未编码；RGB SHA-256 另计时）。

| | A1 | A2 | B1 | B2 |
| --- | ---: | ---: | ---: | ---: |
| 画面生产 s | 66.346 | 71.171 | 75.496 | 74.965 |
| 轨迹墙钟 s（含原始RGB哈希） | 72.060 | 76.783 | 81.610 | 81.199 |
| 场景深度构建 | 1146 | 1146 | 751 | 751 |
| Overlay 实际栅格化 | 687 | 687 | 378 | 378 |
| 原 RGB/Overlay readback | 744/378 | 744/378 | 744/378 | 744/378 |

全 1828 帧 concatenated RGB SHA256 一致：`ebe8fde839164cb3248358327d5dc4e6d77da9baa51584dfeddaa596e848bce8`。A/A 已有约 7% 生产时间跨度，B 两次均慢于 A 两次（生产中位 68.758→75.231 s，+9.41%）。因此不能结论为优化成功。无编码轨迹也不替代完整成片效果和耗时。三门课的实际 GPU 绘制次数须分别验证，不能把普查计数算实测。

57 项专项测试通过：实际 EGL joint/crop/disabled/故障/新 eager 场景，计划 CUT/WIRE/TAB/inset，性能契约；修复主题字体间接缓存导致的既有故障注入误测；针对旧缓存独立测试，显式关闭新的终端开关以保持隔离，不放宽原断言。全套 Blender 生产、硬件 GPU 与 Windows 未验收。

复现（在 Blender 已导出并由 `check.py` 写好 `.camera-track.npy` 的独立课程目录下，每次新进程串行运行；两份输出路径不能相同）：

```sh
export MOTION_STUDIO_GL_BACKEND=egl EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 LP_NUM_THREADS=2 PYTHONHASHSEED=0 MOTION_STUDIO_COLOR_CACHE=1 MOTION_STUDIO_OVERLAY_CACHE=1
python /path/to/repo/perf/bench_render_dependency.py cup.json --track read --overlays --json census.json
MOTION_STUDIO_TERMINAL_FRAME=0 python /path/to/repo/perf/bench_render_trace.py cup.json --json trace-A.json
MOTION_STUDIO_TERMINAL_FRAME=1 python /path/to/repo/perf/bench_render_trace.py cup.json --json trace-B.json
# 在仓库根目录
MOTION_STUDIO_TERMINAL_FRAME=1 python -m unittest tests.test_terminal_render tests.test_overlay_plan tests.test_perf_contract tests.test_render_dependency tests.test_perf_verdict
```

**原 master vs 实验的截图复验**：`cut.py --movie-frames` 按普查各类代表帧前后及固定等距采样，杯 74、花器 66、裙 74（共 214）全部 RGB SHA256 一致。冻结文件汇总校验前后通过，无减少帧率/分辨率/画质。

**完整裙课无编码轨迹同机单次 A/B（与杯课同候选开关）**：全部 5717 帧 1440×810 RGB 按序 SHA256 `5043c73c3c77468398cf0ba6a704f68bf92d3e12b428a044400bc934f9b0d974` 相同，中途每 300 帧哈希也相同；6 份冻结输入完全相同（其中新的 mesh SHA256 `8608359c8de91f87c15b219e269697b3c9c6e87c77674d5e344cfbe266b1c543`，相机 `4f5607f5b4c8017cd21547aa912399a2e3827fda61c6688f0b5252e359988537`）。

| 指标 | A | B |
| --- | ---: | ---: |
| 画面生产 s | 240.679 | 190.621 |
| 轨迹墙钟含原始 RGB 哈希 s | 258.857 | 208.425 |
| 场景深度构建 | 3750 | 1942 |
| 材质绘制 | 3747 | 1939 |
| Overlay 栅格化 | 2959 | 1551 |
| 终端命中 / 其中联合 Overlay | 0/0 | 1808/1408 |
| 全屏着色/Overlay 实际读回 | 1923/1551 | 1923/1551 |
| 峰值 RSS KiB | 689604 | 690152 |

画面生产 −20.80%，轨迹墙钟 −19.48%；单次 A/B 非置信区间，且不含编码。与杯课两次反慢形成明确的工作负载差异；不能全局默认启用。真实有声/静音成片 A/B 及质量验证是下一道门禁。

**完整裙课成片复验**（同六份冻结输入、同一候选源，开关 0/1，各单次串行；同步 FFmpeg，EGL llvmpipe，30 fps、1440×810，统计不含 Blender/网页/pack）：

| 指标 | A 关闭 | B 开启 |
| --- | ---: | ---: |
| render.py 完整墙钟 s | 258.161 | 222.093 |
| 画面生产 s | 226.617 | 192.324 |
| 写编码器 s | 21.219 | 20.069 |
| 场景深度构建 / 材质 | 3750/3747 | 1942/1939 |
| Overlay 栅格化 | 2959 | 1551 |

成片墙钟节省 36.068 s（−13.97%），画面生产 −15.13%。两种成品逐字节比较（`cmp`）均一致：有声 MP4 SHA256 `cdfb6e2103c785e2ca4dd3d0757446e6653b8b32e22a6d7d933c2c860af32e6f`，静音 MP4 SHA256 `05fcef39aa8ff0018a9ecc2b0b174fae7ae26e8da75ef5f07af10deee454b22f`；两端 ffprobe count_frames H.264 5717 帧，含音轨 AAC 8933 帧，静音无音轨。6 份冻结输入结束复核一致。此数据支持重型裙课的显式可选模式，不支持全局默认加速（杯课反例）。单次成片两臂，另有完整未编码 A/B 作交叉证据，仍不替代硬件 GPU / Windows 或更广泛课程验证。

成片复现：创建两个独立目录，各放同一课件与冻结的 `.camera-track.npy`、`output/skirt/{mesh,topology,wire,stacks}.json`。沿用上面环境变量，分别执行 `MOTION_STUDIO_RUN_TRACK=read MOTION_STUDIO_RENDER_STATS=1 MOTION_STUDIO_ENCODER_OVERLAP=0 MOTION_STUDIO_TERMINAL_FRAME=0 python /path/to/repo/engine/render.py skirt.json`（另一目录末项开关为 1）；对两个 `output/skirt/lesson.mp4` 和 `silent.mp4` 分别 `cmp`，用 `ffprobe -v error -count_frames -show_entries stream=codec_name,codec_type,nb_read_frames,width,height,r_frame_rate -of json FILE` 核对流。

**合入前复审与最新布局集成**：网页版独立只读审核确认重型课程显式可选有价值，并提出普通 Overlay 部分写入后失败、eager→reset→overlay 的深度契约缺口。新真实 EGL 反例在旧候选失败（重置后仍能叠加），修正为重置和失败一律关闭深度代、新成功普通渲染才开放。资源身份代理替换 pmat/depth/overlay shader/framebuffer 也不得联合命中。针对 `1fe19ef` RenderPlan Phase B 重新隔离集成，仅替换片头/片尾 GPU 调用，保留全部布局改动；最新原版 vs 集成候选三门课再抽 74/66/74 帧，全 RGB 哈希一致，专项开关 0/1 各 59 项通过，RenderPlan 独立 21 项、fast 核心 292 项、文档及站点审计通过。将独立 RenderPlan golden 与 perf fixture 混在同一 Python 进程时曾出现 compact hash 差异，按原测试入口独立运行即通过，未修改 golden 或放宽断言。上述 258.16→222.09 s 及完整 MP4 证据来自实验基线 a6a758a 的同代码开关对照，非最新布局提交整片再测。后续 a336e02 仅新增课件与发布/文档等变更，对本轮改动文件无重叠；以最终 core gate 重验。暂不默认启用，不自动做课程成本判定。下一步优先用反向 A/B 和阶段级成本采样解释杯/裙差异，拒绝为追逐命中率扩展 LRU。

### R22：成本诊断与反序完整 RGB（不改变生产渲染）

在 18dde3b（包含 R21 master 49533c7）重新冻结三门真实课：Blender 4.3.2 导出、几何检查、已验证相机轨迹，6 文件每课前后 SHA256 一致。仅添加诊断，不改渲染执行、缓存容量、选择策略或画质。四个问题：命中次数能否代表实际负载？主机 CPU 时间是否与墙钟同向？怎样区分已有读回等待与绘制提交？哪些 CPU 优化虽然看起来减少次数却不值得引入缓存？

**确定性工作量**：扩展既有 `bench_render_dependency.py --overlays` 普查，计算几何展开顶点（GL 顶点提交数，不是拓扑顶点或 GPU 时间）；只统计完整零/一次叠加、精确命中、满足原入场上限的候选。

| 冻结课 | 场景构建可省 | 几何展开顶点可省 / 总量 | 材质展开顶点可省 |
| --- | ---: | ---: | ---: |
| 杯 | 395/1146 | 500604/2555436（19.59%） | 0 |
| 花器 | 270/1437 | 396126/6074562（6.52%） | 0 |
| 裙 | 1808/3750 | 41927712/59367744（70.63%） | 41927712 |

**同源反序完整无编码 B→A**：B 终端模式开启，A 关闭，软件 EGL llvmpipe LLVM19.1.7；LP_NUM_THREADS=2，OMP/OpenBLAS=1，新的云环境，两个独立新进程且无重型并发；时间单位秒。同一新冻结输入 A/B 的原始 1440×810 RGB 全轨迹和每 300 帧 checkpoint 一致；绝对耗时不能跨环境/不同导出直接比较，单次 B→A 不代表统计置信区间。

| 指标 | 杯 A | 杯 B | 裙 A | 裙 B |
| --- | ---: | ---: | ---: | ---: |
| 画面生产 | 66.244 | 66.430 | 216.285 | 186.303 |
| 轨迹墙钟（含 RGB/hash） | 71.727 | 71.879 | 233.041 | 203.078 |
| 全轨迹进程 CPU（含序列化/hash及软件 GL worker） | 128.043 | 122.421 | 398.854 | 333.751 |
| 非自愿 context switches | 442 | 755 | 1399 | 1063 |
| minor faults | 231826 | 452987 | 350516 | 322469 |
| 场景构建 | 1146 | 751 | 3750 | 1942 |
| 材质绘制 | 0 | 0 | 3747 | 1939 |
| Overlay 栅格化 | 687 | 378 | 2959 | 1551 |

杯课墙钟接近相同（生产 +0.28%，进程 CPU −4.39%），R21 顺序 A/A/B/B 的 +9.41% 观测没有稳定复现，不应视为已证明的性能回归原因；调度/内存页计数差异仅为相关，不是因果。裙课生产 −13.86%、进程 CPU −16.32%，反向复测继续确认重型课收益方向。杯 1828 帧 SHA256 `ebe8fde839164cb3248358327d5dc4e6d77da9baa51584dfeddaa596e848bce8`，裙 5717 帧 SHA256 `7ea8375f0ef6ae8e8950195b28ebd61100339ee737c7de9fbeebee6136a977b1`。本轮 **没有重新编码成片**，R21 成片 258.16→222.09 s 仍是此前独立冻结输入的已记录证据。

**独立宿主 scope 诊断（非正式性能计时）**：`bench_render_trace.py --scopes --window START:STOP`，连续窗口 90 帧，8 帧上限前置预热，独立重建 GL/viewport cache，CPU 几何/字体缓存可继续温热；不执行额外 GL 同步，不替换原有 GL 资源身份，嵌套 exclusive 时间和根 scope 可加总。现有 `gpu.*` 实际 clear/draw/read 及字节计数和拦截所得独立计数在每个窗口一致。三个课分别 3 窗，合计 810 对应 RGB 帧相同。以下是每课三个窗口合计**宿主调用 exclusive 墙钟毫秒**：

| scope | 杯 A→B | 花器 A→B | 裙 A→B |
| --- | ---: | ---: | ---: |
| 几何提交调用 | 55.0→35.0 | 16.0→13.0 | 108.2→36.7 |
| 材质提交调用 | 0→0 | 0→0 | 103.1→35.7 |
| Overlay 栅格提交调用 | 39.8→26.7 | 49.4→55.1 | 59.4→16.4 |
| 全屏提交调用 | 1839.1→1747.1 | 387.4→411.0 | 955.9→859.8 |
| RGB 读回调用（含可能等待） | 5497.2→5457.9 | 2036.0→2122.3 | 3016.4→2943.4 |
| Overlay resize | 798.1→880.3 | 337.6→372.7 | 1209.9→1203.1 |
| 全窗口有插桩生产 | 10246.3→9924.9 | 4406.1→4657.3 | 8232.7→7382.8 |

窗口用于定位工作、非速度验收，不能把 GL API 调用时间称为硬件 GPU 独立耗时；软件 worker 并发、readback 可能等待 earlier draws，阶段耗时不能外推整个课程，更不能把短花器样本当做完整反慢。真实提交量解释了优化候选的差异，但不足以证明材质是唯一原因，也不足以自动启用。另一路 no-GL HUD 诊断用实际课程 timeline、相同字体、仅替换 `face.getlength` 为 512 项 LRU、保留 Pillow 动态底图合成：杯 2340→60 与裙 6000→115 次真正测宽，1663+5552 个布局和 116+109 张不同底色 HUD 像素一致，单门布局微测均 <0.25s，因此拒绝新生产缓存；不是完整成片 A/B 或单机置信区间。三个子代理分别复核计算、资源/GL 插桩和 UI，未并发计时。

复现：冻结 `COURSE.json`、`.camera-track.npy` 和 `output/COURSE/{mesh,topology,wire,stacks}.json`，在独立目录轮流设置 `MOTION_STUDIO_TERMINAL_FRAME=1/0`，其他 EGL/CPU/缓存环境同 R21，分别运行：

```sh
python /path/to/repo/perf/bench_render_dependency.py cup.json --track read --overlays --json census.json
MOTION_STUDIO_TERMINAL_FRAME=1 python /path/to/repo/perf/bench_render_trace.py cup.json --json reverse-B.json
MOTION_STUDIO_TERMINAL_FRAME=0 python /path/to/repo/perf/bench_render_trace.py cup.json --json reverse-A.json
MOTION_STUDIO_TERMINAL_FRAME=0 python /path/to/repo/perf/bench_render_trace.py cup.json --scopes --window 250:340 --window 820:910 --window 1450:1540 --json scope-A.json
MOTION_STUDIO_TERMINAL_FRAME=1 python /path/to/repo/perf/bench_render_trace.py cup.json --scopes --window 250:340 --window 820:910 --window 1450:1540 --json scope-B.json
# 花器窗口 400:490 1400:1490 2520:2610；裙课 600:690 2500:2590 4900:4990
```

每轮 `--json` 写新报告，不覆盖证据；profile JSON 的 `kind` 标明 instrumented_host_scopes。推荐继续保持终端开关默认关闭、重型裙课明确 opt-in。之后只有在真实第三种重型/多材质课程及物理 GPU 的反向对照稳健时才讨论自动候选。未验证 Windows/hardware、生产 release pipeline、新自动规则；不为追逐数字扩大 LRU。

**网页版复审补强（不重跑整课、不动生产代码）**：复审认可应收敛 R21/R22，建议下一阶段仅在消费者能延迟时研究读回等待与跨帧重叠，暂停自动开关/扩大缓存。补齐诊断身份（Git commit/dirty、既有 release identity 的 engine 摘要、诊断脚本摘要、Python/NumPy/Pillow/ModernGL、GL 厂商/版本、实际选中字体文件 SHA256/index、可读 CPU affinity 与挂载根配额）。身份采集在计时之后，避免预热干扰。Linux cgroup 指标明确为挂载根统计，不推断当前进程所属层级。Scope 门禁将未知顶点数与漏拦截显式判错；真实 EGL 单三角材质两 pass + 两条边绘制已验证分别提交 3/3/4 个顶点，联合命中无第二次提交、RGB 相等、资源身份及补丁还原。重新跑杯课实际 10 帧开关差分，身份字段可读且 RGB 一致，实际 mesh 1896 顶点、Overlay 1280 顶点（开启终端时无对应绘制提交）。新增诊断检查不会把此前报告的独立窗口推断为全轨迹，也不把提交时间当独立 GPU 时间。

### R23 同帧读回排队实验收敛（未采用生产改动）

完整复现、实验代码及故障/边界回归保留在 [experiment/readback-pbo-r23 固定提交 ba78b6d](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/commit/ba78b6d529222d68bab05bee31904a92d44db5a5)。主线仅记录结论，不引入探针、PBO 模式或运行时状态。基于 `bed13d9`，重新 Blender 4.3.2 导出、几何检查，三课 18 份冻结输入摘要前后一致。RGB 未命中后确有单叠加的机会为杯371/744、花器874/1167、裙1532/1923；其他像素消费者必须等待原始成图，不能跨帧直接重排。

独立软件 EGL llvmpipe 同机独立进程串行四路（D=直接读回、I=PBO立即取回、Q=RGB排队后绘制Overlay、P=RGB/RGBA分别排队），每课三段连续90帧、原缓存及R21开关不变，两个直接基线夹住候选；三课 810 对应 RGB 帧、全部生产操作计数及转移字节一致。结果为累计画面生产秒，不含哈希/序列化：

| 课 | D1 | I | Q | P | D2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 杯 | 9.826 | 10.284 | 9.763 | 9.807 | 9.998 |
| 花器 | 4.680 | 4.933 | 4.382 | 4.819 | 4.722 |
| 裙 | 7.631 | 7.845 | 7.681 | 7.988 | 7.888 |

花器额外 Q-D-D-Q 4.553/4.471/4.390/4.270 s（中位 −0.42%，进程 CPU +1.13%）；未稳定复现首轮窗口改善。Q 在杯/裙相对于两个 D 均值仅 −1.50%/−1.01%，杯和裙 RGB `read_into` 提交/Buffer.read 取回累计 3726.5/11.5、2864.4/20.4 ms，软件 GL 的等待大部分已发生在提交调用中。不是独立 GPU 时间或物理 GPU 结论。P 需要两槽 14,774,400 B，未减少实际读回字节/次数。见 [Khronos PBO 文档](https://wikis.khronos.org/opengl/Pixel_Buffer_Object)，PBO 不保证异步收益。

实验分支六项真实 EGL/容量/失败回归通过，三路独立复审后加固实际已分配容量、完整 crop、RGBA 格式、两槽释放和异常原样传播。同一裙三窗270帧再次复验，完整操作字典及RGB同一。实验分支 fast 334 核心、文档与站点通过。**停止当前软件 GL 的 PBO 整课实验，不改生产，不扩大 LRU。** 物理 GPU 或新的不同负载出现时才采用同样测试协议独立复测。无整片 PBO 编码、硬件 GPU 或 Windows 性能结论。上一轮 R21 可选优化保持不变。

### R24：RenderPlan 收口后的分享编码普查与布局预检（不扩张架构）

阶段 D 收口后按质量优先级补齐：`engine/layout_preflight.py` 在渲染前用临时目录子进程编译 `scene/timeline` 同源步骤元数据，逐步骤起点/终点/cue 帧检查 compact/vertical/square 布局；`render_plan` 增加标题/按键/提示硬越界和竖屏页脚碰撞 `LayoutError`；`studio.py build --share` 在 Blender 前调用，`share.py` 在 ffmpeg 前再校验，`errors.py` 报 `E_LAYOUT`。14 门真实课程三版式普查 0 越界（4,662 个状态样本，`tools/layout_survey.py` 10.0s；证据 `docs/media/evidence/layout-survey-14-courses.json`）；竖屏最多 2 行按键（tshirt-d/tshirt-c），`key_bottom=1485`、`hint_bottom=1554`，距页脚顶 1596 余 42px；真实 skirt 76 步/379 样本预检 0.76s。

分享编码成本用 `tools/share_profile.py` 在真实 goblet 第 6 步（100 源帧，compact 40 帧）分离（单次样本墙钟，仅定位非门禁）：compact 解码 0.213s / 合成 0.106s / 管道 0.016s / 编码 0.171s；vertical 0.944 / 0.909 / 0.488 / 1.125；square 0.883 / 0.587 / 0.332 / 0.593。旧管线每格式「逐步+合并」两遍解码/合成，全课重复工作量估算 compact 9.3s、vertical 54.3s、square 43.1s，合计 ~106.8s。改为 `encode_*_with_merged` 单次解码/合成同时喂单步与合并编码器（保留旧单组 API）；真实 goblet 前两步旧→新：gif 2.477→1.798s（−27.4%）、vertical 5.713→3.922s（−31.4%）、square 3.672→2.459s（−33.0%）；GIF/WebP 逐字节一致，MP4 解码流 MD5 一致（`tests/test_share_batch.py` 5s 合成视频回归）。报告 JSON：`docs/media/evidence/share-profile-goblet.json`。

真实课程全量方形验证：`tshirt-d` 49 步/4198 帧复用成片输入 70.22s 完成，帧数/编码/字节/解码全通过；`skirt` 完整构建 429.47s（预检 0.76s、Blender 导出 13.55s、几何 13.41s、主视频渲染 283.54s、页面 10.39s、方形分享 103.95s），76 步/5552 帧 + `full.mp4`（8,807,050 bytes / 185.067s），77 个文件全部 1080×1080 30fps H.264 yuv420p + AAC 48kHz、帧数=meta length、字节=manifest、解码 0 异常（证据 `docs/media/evidence/skirt-square-validation.json`）。

只读构图影子 `tools/composition_shadow.py` 复用主视频正交 fit 近似与 topology 选中语义，量化当前 master-crop 与 62% 语义重构图：goblet 35 步 / tshirt-d 49 步 / skirt 76 步在当前三版式教学点可见率均 1.000、0 裁切；局部选中步骤尺寸中位 0.281/0.175/0.414，过小步分别 4/3/4（<0.12 短边），候选原尺寸中位 0.059/0.043/0.090，全填充需 ×10.65/×14.27/×6.93，说明不能直接全幅猛推，下一步应做有上限重构/放大镜 inset 与像素遮挡验证。skirt 的单顶点选区（4 步）改为 1-ring 邻接顶点邻域度量，修复单点 0×0 包围盒导致的 ×251–564 失真假象。局限：离线正交近似、终态采样、点集、未计 HUD/深度遮挡。证据：`docs/media/evidence/composition-shadow-{goblet,tshirt-d,skirt}.json`。

### R25：Semantic Detail Inset 离线影子实验（不修改生产渲染）

沿 8.4 结论新增只读 `tools/semantic_inset_shadow.py`：补齐 `film.py` LOOK close-pan（`tshirt-d` 存在 158px 位移）后，以 `topology.sel` + 全选中点 1-ring 为教学区域；选中包围盒长边 <97.2px（或 ≤2 点短边 <32.4px）触发；裁剪 `clamp(区域长边×1.25,48,405)` 复用同一主视频像素到 compact/vertical/square 分享帧；面板为舞台短边 30%，5×5 候选位置，硬拒绝 ResolvedPlan HUD/ROI/stage 碰撞，并软避让 53px 顶栏、坐标轴、烘焙操作卡 `op_hud`（按键以 Enter 结尾时）与原片内置圆形/矩形标注。

三门真实课程（goblet 35 / tshirt-d 49 / skirt 76 步，共 160 步、42 个局部选区）触发 11 步：goblet `[12,14,16,18]`（4 add）、tshirt-d `[27,29,31]`（1 add + 2 replace_builtin_detail）、skirt `[67,69,71,73]`（4 replace_builtin_detail）；三画幅 `hard_collisions=0`、`hud=0`、`roi=0`、`out_of_stage=0`，上下文保留/邻接可见均 1.000，chrome/builtin 重叠中位 0；显示放大中位 compact/vertical/square：goblet ×3.28/3.26/3.15，tshirt-d ×1.94/1.93/1.87，skirt ×2.69/2.68/2.59；关键元素像素中位：goblet 23.8→84.4（53.5→188.9/182.7），tshirt-d 17.6→34.2（39.6→76.5/74.0），skirt 36.5→97.6（82.1→218.4/211.2）；画布占比中位 5.8%/3.6%/6.0%。同触发集、同主视频裁剪，面板占舞台短边 0.300–0.301。

关键发现：源片自身对 `VERT/EDGE` 有 184px 圆形放大（约 ×2.875）、对 `LOOP/BOUNDARY/BEVEL/CLEAR` 有矩形放大；tshirt-d 29/31 与 skirt 67/69/71/73 应替换而非叠置；因保留 1-ring 上下文，语义 Inset 显示倍率低于内置圆形标注，生产化前需权衡或按步混合。tshirt-d step27 真实帧领口投影与主视频对齐；旧 `composition_shadow.py` 未含 close-pan，其 tshirt-d 位置类旧证据可能偏 158px（本轮未改）。新增 `tests/test_semantic_inset_shadow.py`（8 项，含操作卡避让）并纳入 fast gate。证据：`docs/media/evidence/semantic-inset-{goblet,tshirt-d,skirt}.json` 与 11 步 ×2 张 WebP；不修改生产渲染/分享路径，GPU/Windows/Release 门禁仍属 P2 未验证。

### R26：第五轮细节表达方式反事实对照（只读）

新增只读 `tools/semantic_inset_counterfactual.py`，在 11 个触发步骤内取 3 类案例生成真实帧并排对照（方形 1080，复用生产 share 帧函数）：

- `goblet #12`（新增细节）：原视频选中跨度 48.4px、边中位 20.8px；add inset（55.7px 源窗→264px，×4.21）后 203.9px / 87.5px，64/64 邻接点全可见；三画幅面板 122/273/264px 均 0 碰撞、操作卡避让 0 重叠。
- `tshirt-d #29`（替换标注）：原圆形标注（64px 圆窗→207px，×2.88）只显示 2/4 选中点、1-ring 0/4、邻接 2/8、边可见 38%、可见选中跨度 36.4px；replacement（125.7px 源窗→264px，×1.87）显示 4/4、4/4、8/8、边可见 100%、可见选中跨度 74.0px。旧圆标去除用同一步 0.30 帧掩盖圆窗+引线（仅离线示意）。
- `skirt #73`（连续拓扑）：同面板同位置下，紧裁 48px（×4.89）邻接 3/4、边可见 82%、边像素中位 118.2px；1-ring 81.4px（×2.88）邻接 4/4、边可见 100%、边像素中位 69.7px。
- 结论：像素增益不是教学效果；旧圆标问题是以单点 `target` 为裁剪中心而非倍率本身。多选点/邻接步骤应使用区域居中的 1-ring replacement；纯挤出新增细节用 add；单顶点连续边界用 1-ring 上下文保持旧圆标同密度并补全邻接。新增 `tests/test_semantic_inset_counterfactual.py`（5 项）并纳入 fast gate；证据：`docs/media/evidence/counterfactual-r5*.webp`、`counterfactual-r5.json` 与 `docs/COUNTERFACTUAL-R5.md`。仍未改生产渲染，四维教学结论待人工观看确认。

### R27：第六轮连续片段 A/B 与零额外 GPU 渲染成本投影

新增只读 `tools/semantic_inset_clip_ab.py`，对 3 个代表步骤生成「24 帧前置 + 完整目标步骤 + 24 帧后置」连续方形 A/B 片（132/129/129 帧，4.30–4.40s；并排 2176×1136、H.264/AAC），复用主视频帧与生产 share 方形帧合成，不新增 GPU 场景渲染。目标步骤内每帧只做选区/1-ring 透明叠加：B 组叠加中位 1.648/2.182/1.749ms（P95 1.819/2.461/1.972ms），复用基础合成中位约 18.7–20.0ms，即叠加约为基础合成 8–11%。按现有触发帧（goblet 4 步/323 帧、tshirt-d 3 步/255 帧、skirt 4 步/324 帧）投影整课新增 CPU 叠加 0.532/0.556/0.567s；相对历史参考墙钟 66.244/70.22/283.54s 为 0.804%/0.792%/0.200%（参考分属不同环境/阶段，`is_hard_gate=false`，低于 5% 仅首轮实验目标，不是生产门禁）。显示倍率与原生细节分离：源窗 55.7/125.7/81.4px 面板 264px 对应主视频像素上采样 4.74×/2.10×/3.24×（另 Skirt A 紧裁 48px 为 5.50×），本轮无原生高分辨率重渲染。证据：`docs/media/evidence/clip-ab-r6.json` 与 3 段 MP4；四维教学评价仍待人工观看。

### R28：第七轮 add_inset 单步生产预览性能（opt-in）

生产预览复用 ffmpeg 舞台流 + 仅目标步骤的 960×810 原始主帧解码流，零额外 GPU 场景渲染。Goblet #12（84 帧）：单步墙钟 inset 2.130s vs plain 1.121s（+1.009s/+90.0%，短编码固定启动开销占比高，非门禁）；逐帧叠加中位 2.094ms/P95 2.729ms，额外主帧解码 4.883ms/帧；按整课 4 个触发步骤/323 帧边际投影新增 2.254s，占 66.244s 参考墙钟 3.403%（<5% 首轮实验目标，参考来自不同环境/阶段，`is_hard_gate=false`）。面板外 84/84 帧与生产 plain 方形帧逐字节一致；对第六轮影子参考平均通道差 0.7671/255、最大 69（ffmpeg 舞台 vs PIL LANCZOS，不宣称逐字节一致）。证据：`docs/media/evidence/inset-prod-preview-goblet-step12-square.json`。

### R29：第八轮 Goblet 全课程 opt-in add_inset 方形分享（同轮对比）

复用已有 `lesson.mp4`，同一进程先后跑 plain 与 opt-in `encode_square_with_merged_inset`（Goblet 35 步/2931 帧/97.7s，4 个 add_inset 步骤共 323 帧）。墙钟 plain 51.031s vs inset 51.691s（+0.660s/+1.294%，<5% 首轮实验目标，`is_hard_gate=false`）；逐帧叠加中位 1.772ms/P95 3.471ms（总 680.8ms），源窗读取中位 0.023ms/总等待 57.5ms（小源窗解码与舞台解码并行，读等待被重叠）；`extra_gpu_scene_renders=0`。一致性：面板外 323/323 帧逐字节一致、面板内 323/323 变化、31/31 未触发步骤 MP4 字节一致、`full.mp4` 6,878,618→7,000,097 bytes。证据：`docs/media/evidence/inset-course-preview-goblet-square.json`。

### R30：第九轮 opt-in 预览包发布（无额外编码路径）

在第八轮工具上增加 `--out-dir` 发布已编码的方形预览包；发布仅是 36 个 MP4 的本地复制 + manifest/说明写入，不改变编码路径。Goblet 同轮复测：plain 50.115s vs inset 50.728s（+0.613s/+1.224%）；叠加中位 1.702ms/P95 3.252ms（总 607.1ms），源窗读取中位 0.022ms/总等待 93.7ms；面板外 323/323 一致、31/31 未触发步骤一致、`full.mp4` 7,000,097 bytes/2931 帧；非空发布目录拒绝覆盖。证据：`docs/media/evidence/inset-course-preview-goblet-square-published.json`。

### 2026-12-27 · Arachne 预览计划与 N19 书柜原生实测

Windows，Intel Core i7-13700HX，Python 3.14.5。在同一台机器、同一份作品目录上比较 `f04c45f` 和 `f24d8a9`。将新版的 `perf/bench_arachne_preview.py` 原样复制到旧工作树的 `perf/`，分别在两棵工作树根目录运行 `python perf/bench_arachne_preview.py --repeats 5`。每次用新临时目录，从验证归档到生成所有原生章节的默认预览计划（每章最多 5 个状态），不含玻璃附录、原生抓帧或编码。各场景只建一次索引，解析和摘要复用同一份归档成员字节。

| 场景 | 零件 / 原生章节 | 原中位耗时 | 新中位耗时 | 降幅 | 两版计划 SHA-256 前 12 位 |
| --- | ---: | ---: | ---: | ---: | --- |
| N19 | 829 / 13 | 487.52 ms | 402.48 ms | 17.4% | `6806ec3669b2` |
| N20 | 1195 / 16 | 640.04 ms | 510.86 ms | 20.2% | `ccb536c3d056` |
| N21 | 1504 / 14 | 836.36 ms | 680.14 ms | 18.7% | `8481c59c50b8` |

比较时先核对完整的 `catalogSha256` 和每个场景的 `plansSha256`，本轮均一致。测量期间机器还在渲染和测试，耗时仅供参考，不作为 CI 阈值，也不推算整片加速比例。

**原生验证** 使用 Arachne 0.4.0、Node 24.22.3、sharp 0.35.6、Python 3.12.13。按 [导演预览工作流](../.github/workflows/arachne-directed-preview.yml) 选 `scene=n19-all-chapters`、`render_all=false`、`chapter_start=255`，其余选项保留默认值，分三次分别启用下表的一项。以下是本地 Windows 实测，未触发云端渲染。

| 单次选项 | 验证结果 |
| --- | --- |
| `hold_ab_probe=true` | [小样 A/B](../workbench/director-capture-hold/README.md) 比较 10 次原生抓帧与 4 次抓帧加 6 帧复用。10 对合成画面均通过误差预算，RGB 平均绝对误差最大为 0.275456。 |
| `capture_hold=true` | 《雨夜书店》第八章第 255–544 步，290 步全部保留。2348 个逻辑帧中有 1943 次真实相机回读，405 个复用帧逐帧通过像素校验。渲染 301.85 秒，编码 4.17 秒。输出 1280×720、24 fps、4696 帧、195.67 秒。 |
| `anchor_probe=422,425,438,458,466,475,485,493,539,541,543` | 章节中 175 个代表步骤有 164 个成功定位，共验证 1726 个锚点帧。对剩余 11 步单独重跑，尺寸标注均可见，两种定位方法都未获得可靠锚点。 |

本地预览 `lesson.mp4` 的 SHA-256 为 `a65ed9867846d5bb0a6a4a41fc5b3ec196bc167243422afb3a38e566af528b8b`，仅标识本次输出。预览保持 `publicReleaseEligible=false`，不替换已发布课程。下一次画面排查优先看左侧双格书柜的 9 处纸页和 2 处左封皮，逐帧区分遮挡和投影过小，再决定是否调整机位。保留现有可见性判据。
