# 依赖协同与双轨分歧审计（R9）

> 审计日期：2026-12-23 · 分支 `audit/dependency-cooperation`（基于 `origin/master` `27aa9c0`）
> 范围：全仓 Python/JS 外部依赖、Blender 执行层、几何内核、网页 Viewer/播放器、测试调度器、人体形态实验。
> 约束：R8 播放器为稳定基线，不做立即重写；不改生产运行时依赖，不引入 npm；以实测证据决定保留/替换。

## 0. 结论先行

1. **项目不是“闭门造车”**：Blender 执行层健康（`export.py` 走 `bpy` 求值 depsgraph，`native_replay.py` 直接打包同一份冻结执行源码）；HTML/JS 与 3D 渲染之外的大部分数值/测试能力已使用成熟生态（NumPy 198 文件、Pillow 44、Playwright 24、Trimesh 15、SciPy 12、Anny 21、PyTorch 26 等）。
2. **真正需要警惕的自研面只有两块**：`engine/geometry_math.py`（696 行，纯 Python，30 个引用文件）与浏览器自研 JS（10 文件 2,865 行 / 130.7 KB raw，零 npm/CDN）。本次实测结论都是 **保留为主，加独立裁判/复核触发条件**，不是替换。
3. **路线 A 实测**：用 Trimesh 点-三角最近点 + SciPy 边优化构造独立距离 oracle，80 对随机三角 + 9 个边界样例上 `geometry_math` 距离最大误差 `2.22e-16`、0 个距离/相交不一致；BVH 8×8 查询与独立 oracle 误差 0。MeshLab 自相交过滤在横穿样本上与 gm 80/80 一致，但对共面重叠、顶点接触、退化三角 4 类接触全部漏报——**不能把 MeshLab 单独当作接触裁判**，这是裁判自身的适用边界，不是 gm 错误。
4. **路线 B 实测**：几何替换后端（Trimesh/SciPy 组合）比自研慢 **约 148 倍**且无即用低层 API；Three.js 0.188.0 渲染探针可跑，但打包体 2,125 KB raw / 420.5 KB gzip，是当前全部 engine JS 的 **16.3 倍 raw / 8.9 倍 gzip**，且替代不了 R8 的 536 行播放状态机；pytest 能收集/运行现有 unittest 测试，但裸 pytest 不提供变更域规划、分层指令与证据 JSON。
5. **路线 C 实测结论**：现成人体参考已由 `docs/BODY-CHARACTER-EDIT-EXPERIMENT.md` 做过公开能力调研，但**对照未实跑**；最值得优先做的小实验是 **MPFB2 CC0 核心 target delta 作为 E4 直接语义形变的独立语义裁判**（GPLv3 代码不捆绑，仅外部环境/数据对照）。Three.js/three-mesh-bvh 留作未来拾取/高级渲染触发项，不现在引入。
6. **建立退出机制**：`docs/dependency-exit-register.json` 已把 5 个核心自研面按四问登记，并由 `tools/dependency_cooperation_audit.py --check` 强制校验路径、证据与字段完整；缺失或漂移会直接失败。

## 1. 审计方法与已有基础复用

- 复用 `tools/engine_layers_audit.py` 的 runtime/tooling/test_only 分层与 `docs/ARCHITECTURE.md` 的几何能力边界；本次不重建分层工具。
- 新增 `tools/dependency_cooperation_audit.py`：AST 扫描全仓 `.py`，显式剔除仓库本地模块（`body_sdf`、`course_*`、`site_*`、`environment` 等）后统计真实第三方 import；解析 `pyproject.toml` PEP 735 依赖组并比对声明；扫描 `engine/*.js` 的第三方 specifier/URL/npm 特征；校验退出台账。
- 新增 `tools/geometry_judge_bench.py`：路线 A/B 的独立裁判基准（Trimesh/SciPy 距离 oracle、MeshLab 横穿裁判、退化/共面/接触负控、BVH 小网格与耗时）。
- 新增 `tools/three_viewer_probe.py`：在真实 Chromium 中加载本地 Three.js 包做 180 三角渲染探针，并量化包体积/加载/首帧耗时；不修改线上 Viewer，不加 npm 依赖。
- 证据 JSON（可复现命令见 §7）：
  - `docs/media/evidence/dependency-audit/dependency-audit.json`
  - `docs/media/evidence/dependency-audit/geometry-judge.json`
  - `docs/media/evidence/dependency-audit/three-probe.json`

## 2. 依赖地形：实际 import 与声明

扫描结果：624 个 Python 文件，AST 解析失败 0；主要区域行数：tests 34.6k、scripts 23.8k、courses 20.7k、engine 19.1k、workbench 13.3k、tools 13.0k。

| 外部模块 | 引用文件数（含审计工具） | 分布（主要） | pyproject 声明 | 本机版本 |
|---|---:|---|---|---:|
| numpy | 198 | engine 23、workbench 49、courses 45、tests 47、scripts 21 | runtime | 2.5.4 |
| bpy / mathutils / bmesh | 101 / 71 / 34 | courses、workbench、engine 3 等 | Blender 内置，非 pip | — |
| PIL | 44 | engine 8、tests 11、tools 12 等 | runtime（Pillow） | 13.0.0 |
| playwright | 24 | tools 13、tests 8 等 | dev | 1.66.0 |
| torch | 26 | workbench 22、tools 3、tests 1 | **UNDECLARED**（pyproject 注释要求 CPU Torch 手动官方源安装） | 2.16.0+cpu |
| anny | 21 | workbench 20、tools 1 | **UNDECLARED** | 0.6.2 |
| trimesh | 15 | workbench 10、tools 4、tests 1 | body-sdf | 5.2.2（声明 5.2.6） |
| scipy | 12 | workbench 10、tools 2 | body-sdf | 1.17.1（声明 1.17.0） |
| matplotlib / mpl_toolkits | 7 / 3 | scripts/courses/workbench | **UNDECLARED** | 3.11.0 |
| brotli | 2 | tools | **UNDECLARED** | 1.2.1 |
| scikit-image | 2 | tools | body-sdf | 0.26.0 |
| moderngl | 1 | engine (`gpu.py`) | runtime | 5.13.0 |
| cv2 | 1 | tools | **UNDECLARED** | 4.11.0.86（headless） |
| pymeshlab | 1 | tools（本次审计裁判） | **UNDECLARED** | 2025.7.post1 |

**判读**：
- 生产运行时（runtime/engine 实际发布路径）只依赖 numpy/Pillow/moderngl + Blender 内置；`anny`、`torch`、`trimesh`、`scipy` 集中在 workbench/tools/实验，不进入 `engine/` 运行时闭包，符合“实验不反向绑住引擎”的边界。
- 声明漂移真实存在：`anny`/`torch`/`matplotlib`/`brotli`/`cv2`/`pymeshlab` 未进任何依赖组；`pyproject.toml` 的 body-sdf 版本与当前机器实测有小版本差（trimesh 5.2.2 vs 5.2.6、scipy 1.17.1 vs 1.17.0）。建议后续单列 `body-gt`/`audit` 可选组并锁版本，**不要**把它们塞进 runtime；torch 继续保留手动 CPU 安装说明，避免默认拉 CUDA 包。
- 前端：`engine/*.js` 10 文件 / 2,865 行 / 130.7 KB raw（47.3 KB gzip），`package.json=False`、`node_modules=False`、第三方 import 0、外链 URL 0。这是优点（静态站点零 npm 锁链），也意味着 WebGL 资源生命周期由自研代码承担。

## 3. 双轨分歧风险矩阵

| 模块 | 现状（实测） | 双轨分歧风险 | 现有防线 / 本次动作 | 结论 |
|---|---|---|---|---|
| Blender 执行 / 原生回放 | `export.py` 用 `bpy.ops.wm.read_factory_settings`、`evaluated_depsgraph_get`、`evaluated_get().to_mesh()`、`calc_loop_triangles()`；`native_replay.py` 的 `SOURCES` 原样打包 `scene.py/mesh_ops.py/.../geometry_math.py/export.py` | 低：没有第二套建模内核 | 既有原生回放/指纹测试；本次确认依赖确实落在 evaluated depsgraph | 保持 |
| 几何内核 `geometry_math.py` | 696 行纯 Python；30 引用文件（engine 9，其中生产 3：assembly_contract/geometry_intent/vessel_geometry；其余为零规则/实验/脚本/测试） | 低~中：数值语义若漂移会静默影响接触/间隙判定；外部成熟库无即用低层 API | 新增独立裁判 bench；80 随机 + 9 边界全部一致；退出台账列入 | **保留 + 定期裁判** |
| 浏览器 Viewer / 播放器 | `viewer.js` 705 行 / 93 次 WebGL 调用 / 38 个 distinct `gl.*`；`playback.js` 536 行含 R8 分块提交状态机；`practice.js` 767 行；全部零 npm | 中高维护面：资源生命周期/缓存/R8 等待层都在自研；但 Three.js 只替换渲染底层 | R8 13 场景真实故障注入 + 同帧像素验收保持；本次 Three.js 体积/首帧探针 | **保留 R8 基线，暂不替换** |
| 人体直接形态控制 | Anny 只在 workbench/tools 出现（engine 0 引用）；E4 在固定 13,718 顶点 Anny 素体上做语义场、量体泄漏矩阵与 LBS 对照；`docs/BODY-CHARACTER-EDIT-EXPERIMENT.md` 已调研 MPFB/VRoid/UMA/MetaHuman，但对照未实跑 | 中：若逐步脱离 Anny 拓扑/绑定或 target 语言，长期可能形成独立人体体系 | 本次核对 MPFB2 许可与能力；退出台账列“先做 MPFB2 target 外部语义裁判” | **做小规模外部对照，不重写** |
| 测试调度 `run_tests.py` + `tests/runner` | 6 文件 1,015 行（run_tests 850 + runner 165）；变更域规划实测 3.9s；`--fast` 既有 981 项门禁 | 低~中：自研 discovery/证据格式有维护成本，但裸 pytest 无分层/变更域/证据契约 | pytest 9.2.0 兼容探针（16 项 1.29s 通过）；完整 collect >90s；退出台账列入 | **保留混合方案** |

## 4. 路线 A 实测：成熟库作为独立裁判

### 4.1 方法与裁判边界

- 点-三角最近点：`trimesh.triangles.closest_point`（200 个随机查询）。
- 三角-三角距离：对 6 条边用 `scipy.optimize.minimize_scalar(method="bounded")` 调用 Trimesh 最近点，退化三角退化为线段距离；**这是独立数值 oracle，不是形式化证明**。
- 横穿型自相交：PyMeshLab `compute_selection_by_self_intersections_per_face()` 批量判定（按 x 偏移 10 隔离 pairs）。
- 已知裁判盲区（实测）：MeshLab 对 `coplanar_overlap`、`vertex_touch_nonplanar`、`degenerate_point_on_face`、`degenerate_segment_cross_face` 全部返回 False；这些样本由 Trimesh/SciPy 距离 oracle 判定。

### 4.2 结果

| 指标 | 结果 |
|---|---:|
| 点-三角随机查询 | 200，最大误差 0.0，0 不一致 |
| 随机三角对（80 对）最大距离误差 | 2.22e-16 |
| 距离不一致 / 相交布尔不一致 | 0 / 0 |
| 自研单对耗时 / 独立 oracle 耗时 | 87.2 µs / 12.874 ms（gm 快 147.6×） |
| MeshLab 随机横穿裁判一致 | 80/80（8 个正例，0 个 ml+gm-，0 个 ml-gm+） |
| BVH 8×8 查询（64 对） vs 独立 oracle | 误差 0.0，candidates 32/64，pruned_nodes 2，耗时 1.39 ms |

Crafted 负控（节选，完整见 `geometry-judge.json`）：

| 样例 | gm distance / kind | oracle distance | MeshLab |
|---|---:|---:|---|
| 横穿边-面 | 0 / intersect | 0 | True |
| 共面重叠 | 0 / coplanar_overlap | 0 | **False（漏报）** |
| 非共面顶点接触 | 0 / intersect | 0 | **False（漏报）** |
| 平行间隙 0.5 | 0.5 / vertex_face | 0.5 | False |
| 近平行薄间隙 1e-5 | 1e-5 / vertex_face | 1e-5 | False（未相交） |
| 退化点落在面内 | 0 / degenerate | 0 | **False（漏报）** |
| 退化线段穿面 | 0 / degenerate | 0 | **False（漏报）** |

**判读**：在当前采样范围（80 随机 + 9 边界）未发现 `geometry_math` 的自研偏差；其价值是纯 Python、零依赖、可冻进 Blender 回放，替换为 Trimesh/SciPy 组合反而慢 150× 并增加 108MB+ 依赖。**保留内核，外部库只做审计裁判**。限制：样本量有限且 oracle 为数值优化，不能宣称对所有输入形式化正确；未来扩大随机种子/真实课程网格对照。

## 5. 路线 B 实测：成熟实现作为可替换后端

### B1 几何后端

- Trimesh 当前没有直接的两两三角距离 API；本次裁判把 Trimesh 最近点 + SciPy 优化组合起来才得到 oracle，实测 12.874ms/对 vs gm 87.2µs/对（147.6× 慢）；Trimesh 4.6MB、SciPy 104MB 已安装体积，PyMeshLab 还占 281MB（仅审计需要）。
- 若把 `geometry_math` 换成 Trimesh/SciPy：删掉 696 行，但失去零第三方依赖/原生回放可冻结性，速度数量级下降，且仍要保留独立裁判证明等价。**结论：不替换。**

### B2 浏览器渲染（Three.js）

- 包：`three@0.188.0`，本地实测 build ES modules `three.module.js` 675,006 B + `three.core.js` 1,500,994 B = **2,125 KB raw / 420.5 KB gzip**；当前全部 engine JS **130.7 KB raw / 47.3 KB gzip**（16.3× raw / 8.9× gzip）。
- 真实 Chromium（WebGL 2.0，headless）探针：加载 180.1 ms、首帧渲染 28.2 ms、1 draw call / 180 三角；说明 Three.js 在本机可运行，不是“不能跑”，而是**当前窄 Viewer 引入它没有净收益**。
- 结构原因：Three.js 可以替换 `viewer.js` 的底层 GL/着色器/缓冲区管理（705 行中的一部分），但不会替换 `playback.js` 的 536 行 R8 原子帧/超时/缓存状态机，也不能替代 13 场景故障注入；还要引入 npm/打包链并增加首屏载荷。**结论：保留 R8 基线；只有出现 PBR/glTF/拾取/阴影等真实需求且预算允许约 420KB gzip 时再评估，优先先评估 MIT 的 `three-mesh-bvh` 做拾取/空间查询。**

### B3 测试调度器（pytest）

- 自研：`run_tests.py` 850 行 + `tests/runner` 6 文件 165 行 = 1,015 行；`python3 run_tests.py --changed HEAD --plan` 实测 3.9s，能按变更域/tier 生成 suite 列表并输出证据。
- 成熟后端：pytest 9.2.0 直接收集运行现有 unittest 风格测试：`tests/test_geometry_math.py` + `tests/test_lesson_chunks.py` 共 16 项、30 subtests，1.29s 通过；收集阶段 0.22s。完整 `python3 -m pytest --collect-only -q tests` 在本机 90s 内未完成（原因未隔离，可能是全部模块导入成本/副作用；不能据此断言 pytest 本身慢）。
- 裸 pytest 没有仓库现有 `# test-suite:` 分层、`--changed` 域映射、`--evidence` 输入稳定性和 Blender/浏览器可选层。**结论：保留混合方案；pytest 作为兼容性探针，不替代 runner。** 退出触发：自研调度/证据代码 > 1,500 行或域规则频繁误报，再考虑 pytest 插件化。

## 6. 路线 C：成熟生态能力直接迁移评估

### 6.1 已核对的外部能力与许可

- **MPFB2（MakeHuman Plugin for Blender）**：Blender Extensions 平台 [v2.0.18](https://extensions.blender.org/add-ons/mpfb/versions/)，Blender 4.2 LTS+，扩展包约 43.8 MB，**代码 GPL-3.0-or-later，核心素材 CC0**；提供 MakeTarget / MakeClothes / MakeWeight 等资产制作工具，支持 target 形态、服装顶点组/重心映射与改体型后重拟合资产（见 Blender Extensions、[MakeHuman MakeClothes 文档](https://static.makehumancommunity.org/assets/creatingassets/makeclothes/introduction.html)、[iRender 核对文章](https://irendering.net/exploring-new-plugin-mpfb-2-for-rendering-in-blender/)）。[资产包页](https://static.makehumancommunity.org/assets/assetpacks.html) 中 system assets/target 资产标注 CC0，部分第三方包为 CC-BY。
- **three-mesh-bvh**（MIT）：为 Three.js 提供 MeshBVH、acceleratedRaycast、shapecast/bvhcast、intersectsGeometry 等空间查询/碰撞加速（[文档](https://gkjohnson.github.io/tools/docs/three-mesh-bvh/)）；如果未来 Viewer 要做拾取、框选、距离/间隙实时查询，这是比继续手写 BVH 更成熟的候选。
- **Blender 原生 / Geometry Nodes**：当前执行层已经用 Blender 求值 depsgraph（修改器结果进入快照），无需再建第二套求值；Geometry Nodes 仅在需要新的程序化编辑语义时评估，不应现在引入。
- **CGAL/libigl**：适合未来鲁棒谓词、布尔/参数化/ARAP 等大需求；当前直接替换收益不成立，作为 `geometry_kernel` 退出触发项保留。
- **Bazel / pytest-xdist**：当前仓库规模与测试运行形态下引入成本大于收益；保留为规模触发备选。

> 现有人体调研 `docs/BODY-CHARACTER-EDIT-EXPERIMENT.md` 已比较 VRoid Studio、MPFB/MPFB MCP、UMA、MetaHuman 等，并明确“对照未实跑”。本次不重复铺调研，只收敛最值得实跑的一项：

### 6.2 建议的首个 C 路线小实验（尚未执行）

1. 在**独立外部环境**安装 MPFB2 / 获取 MakeHuman system assets（CC0），不把 GPL 代码或 CC-BY 素材提交进仓库。
2. 从 CC0 target 数据里抽取与腿长/身高、小腿围、肩宽/胸宽相关的 target delta（若无同名 target，先登记不可比，不硬凑）。
3. 在各自拓扑上计算同一量体向量的响应方向，与 E4 的 `leg_len`/`calf_girth`/`shoulder_width` 做**语义签名对照**（方向余弦/幅值/泄漏），而不是比较原始交面数或顶点数。
4. 只有出现“E4 缺失的语义方向”或“MPFB2 已有可替换的成熟形态目标”时，才把对应能力接入 `workbench/body-gt` 实验；引擎契约与课程 JSON 不变。

**结论**：C 路线暂不引入仓库依赖；MPFB2 target 作为下一轮人体语义的外部裁判候选，优先于继续自研通用捏人。

## 7. 自研能力退出机制与四问台账

`docs/dependency-exit-register.json` 已登记全部 5 个受监控自研面（`geometry_kernel`、`browser_viewer`、`native_replay`、`test_scheduler`、`body_direct_controls`），每个模块回答四问：

1. **成熟生态是否已解决**（`external_solved`）
2. **自研不可替代能力**（`unique_value`）
3. **独立正确性裁判**（`independent_judge`）
4. **未来替换/退出成本**（`exit_cost`）
   + `decision` 与 `revisit_triggers`（何时重新评估）

`tests/test_dependency_cooperation_audit.py` 以及 `tools/dependency_cooperation_audit.py --check` 会检查：台账字段非空、受监控模块全覆盖、路径与证据文件存在。新增重要自研模块时，先补台账再写实现评审。

## 8. 复现方式（交接）

环境：Linux 云主机，本机已装 Python 3.12、Chromium（`/usr/local/bin/chromium`）、Node/npm；可选裁判库：trimesh 5.2.2、scipy 1.17.1、pymeshlab 2025.7.post1。

```bash
cd /home/user/motion-studio

# 1) 依赖声明/引用/前端/退出台账审计（无第三方 Python 依赖）
python3 tools/dependency_cooperation_audit.py --check \
  --json-out docs/media/evidence/dependency-audit/dependency-audit.json

# 2) 路线 A/B 几何独立裁判（需要 trimesh + scipy；有 pymeshlab 才跑 MeshLab）
python3 tools/geometry_judge_bench.py --pairs 80 --seed 20261223 \
  --json-out docs/media/evidence/dependency-audit/geometry-judge.json
# 仅快速检查：python3 tools/geometry_judge_bench.py --pairs 8 --skip-meshlab

# 3) 路线 B Three.js 探针（先准备 unpacked 包；不写入仓库依赖）
mkdir -p /tmp/three_probe && cd /tmp/three_probe
npm pack three@0.188.0 && tar -xzf three-0.188.0.tgz
cd /home/user/motion-studio
python3 tools/three_viewer_probe.py --three-dir /tmp/three_probe/package \
  --json-out docs/media/evidence/dependency-audit/three-probe.json

# 4) 测试调度器兼容性探针（pytest 9.2.0，可选）
python3 -m pytest -q tests/test_geometry_math.py tests/test_lesson_chunks.py
python3 run_tests.py --changed HEAD --plan

# 5) 本次新增单测与快速门禁
python3 -m unittest tests.test_dependency_cooperation_audit -v
python3 run_tests.py --fast
```

## 9. 本次改动清单、测试结果、未解决风险

### 改动清单

- 新增 `tools/dependency_cooperation_audit.py`：AST 依赖/声明/前端/退出台账审计与 `--check` 门禁。
- 新增 `tools/geometry_judge_bench.py`：路线 A/B 独立裁判基准（Trimesh/SciPy/MeshLab）。
- 新增 `tools/three_viewer_probe.py`：路线 B Three.js 真实 Chromium 渲染探针。
- 新增 `docs/dependency-exit-register.json`：5 个自研面四问退出台账。
- 新增 `tests/test_dependency_cooperation_audit.py`：10 项单测（审计器、JS 零依赖、四问台账、几何裁判、MeshLab 盲区）。
- 新增证据 JSON：`docs/media/evidence/dependency-audit/{dependency-audit,geometry-judge,three-probe}.json`。
- 新增本报告 `docs/DEPENDENCY-COOPERATION-AUDIT.md`。
- **未改**生产运行时依赖、`engine/` 代码、播放器 Viewer/Playback、R8 门禁和课程构建；R8 基线不回退。

### 测试结果

- `python3 -m unittest tests.test_dependency_cooperation_audit -v`：10 项全部通过（约 9s）。
- `python3 tools/dependency_cooperation_audit.py --check`：通过（退出台账 5 模块，JS 第三方 0，外链 0）。
- `python3 tools/geometry_judge_bench.py --pairs 80 --seed 20261223`：通过；随机距离/布尔不一致 0，点-三角最大误差 0，BVH 误差 0。
- `python3 tools/three_viewer_probe.py`：Chromium WebGL 2.0 探针通过（1 draw call / 180 三角）。
- pytest 兼容探针：16 passed, 30 subtests passed, 1.29s。
- 快速门禁 `python3 run_tests.py --fast`（变基到 `adec271` 后的最终提交）：**1006 项全部 PASS，211.8s**（unit tests 217.4s；本地临时日志 `/tmp/r9_fast_final.log`）。

### 未解决风险

1. **oracle 仍是数值采样/优化**：80 对随机 + 9 边界不足以覆盖所有退化/尺度区间；下一步扩大种子、增加实际课程网格的接触对对照，并评估 CGAL 作为 rare 边界第二裁判。
2. **MeshLab 盲区已确认**：不能单独用其自相交过滤器判定共面重叠/顶点接触/退化；已在报告与单测显式固定，不可在后续门禁中省略 Trimesh/SciPy 距离裁判。
3. **依赖声明漂移**：anny/torch/matplotlib/brotli/cv2/pymeshlab 未声明；body-sdf 版本与实测有小版本差。本轮为避免改动 CI 安装行为未改 `pyproject.toml`，建议下一轮单独收敛可选依赖组。
4. **pytest 完整收集超时原因未定位**（90s 未完成）；目前仅证明小规模兼容，不能据此直接迁移 runner。
5. **Three.js 探针只渲染 180 三角简单几何**，未做真实课程网格/材质/移动端功耗/帧率对照；目前只能支持“当前窄 Viewer 不替换”的体积与结构判断，不支持“Three.js 在所有场景更差”。
6. **C 路线 MPFB2 target 对照尚未执行**（仅完成许可/能力核对与实验设计）；需要独立外部环境与素材包，且跨拓扑只比较语义签名，不能直接比较原始网格。
