# 卧室系列 · 01 双人床与软体（Bed 01–05）

> 状态：实验记录（2026-12-23，分支 `exp/bedroom`）。范围：真实尺度床架 + 床垫 + 枕头/被子三路软体实验 + 与已发布床头柜/台灯的同框装配。不改引擎、不加课程步骤，先拿作品和知识。

## 1. 结论速览

| 项 | 结果 | 读数 |
| --- | --- | --- |
| 床架结构 | 16 根排骨架 + 4 腿 + 2 侧梁 + 2 端梁 + 床头板（面板+双立柱+顶帽） | 外廓 1.62 × 2.195 × 0.97 m，`nonmanifold_edges = 0` |
| 与床头柜的关系 | 床头柜顶 0.54，床垫顶 0.505 → 高 3.5 cm | 床架到柜体净距 **0.090 m**，被角到柜体 **0.038 m** |
| 台灯归位 | 双轴台灯底面与柜顶 **0.000 m**（贴合） | 覆盖 0.30 × 0.35 m 柜面（柜面 0.48 × 0.44） |
| 枕头三路 | C 参数化最稳、A 手工可读、B 布料最有“织物味”（重新归因后：压力把枕头吹大，不是收缩） | 见 §4 表 |
| 被子两路 | **布料模拟胜出**；参数化只做到“贴合的罩子”，褶皱偏假 | 见 §5 表 |

一句话：**床架是已有知识的复用，真正的新知识在枕头和被子上，而这两处的结论相反**——枕头用参数化曲面更划算，被子必须交给原生 Cloth。

![卧室同框图](media/evidence/bedroom/bedroom_hero.webp)

## 2. 尺寸规格（米，与 nightstand / desk 课程同单位）

| 部件 | 尺寸 | 说明 |
| --- | --- | --- |
| 床垫 | 1.50 × 2.00 × 0.22，顶面 0.505 | 顶面手工比例编辑鼓起 12 mm（峰值在中心） |
| 床架外廓 | 1.60 × 2.10，梁上沿 0.30 | 侧梁/端梁 0.05 厚、截面 0.17 高 |
| 支撑腿 | 0.06 × 0.06 × 0.30，四角内缩 0.01 | 腿在梁外侧，视觉上是“外露腿” |
| 排骨架 | 16 根 × 0.065 宽 × 0.02 厚，z = 0.262–0.282 | 载荷路径：床垫 → 排骨架 → 侧梁 → 腿 |
| 床头板 | 1.60 × 0.05，顶高 0.95（+双立柱 +顶帽） | 顶帽 1.62 × 0.10 收边 |
| 枕头 | 0.65 × 0.40，冠高 0.176 | 两只，间距 0.34 |
| 被子 | 2.00 × 2.30，垂落 0.29 | 布料模拟结果，含 Solidify 12 mm |

## 3. 床架：复用而非重写

所有部件都是 `bmesh` 立方体 + 活修改器（Bevel / Subsurf），`.blend` 里仍是可编辑状态，没有 Apply、没有手写最终顶点。16 根排骨架与 4 条腿说明装配关系是“尺寸驱动 + 阵列”，与 desk/nightstand 的抽屉阵列同一套思路。

![线框](media/evidence/bedroom/bedroom_hero.webp)

读数（`bed_structure.json`）：整床 12,486 顶点 / 12,064 面，`nonmanifold_edges = 0`；736 条边界边全部来自“排骨架/抽屉这类独立薄板”，不是破面。

## 4. 枕头三路（同尺寸 0.65 × 0.40、同材质）

| 路线 | 方法 | 顶点/面 | 耗时 | 冠高 | 观感 |
| --- | --- | --- | --- | --- | --- |
| A 手工 | 立方体 → 比例编辑鼓起 + 收边 + Bevel + Subsurf | 16,226 / 16,224 | 0.01 s | 0.119 | 干净但偏“枕垫”，缺少织物感 |
| B 布料 | Cloth（无体积压力，uniform 18、mass 0.25、110 帧）+ Collision | 488 / 486 | 1.2 s | 0.238 | 有自然褶皱，冠高最高；0.648 × 0.381（比名义大 0.3%，底部略悬 3 cm） |
| C 参数化 | 超椭圆平面 + 厚度场 `(1-\|u\|^5)^0.4(1-\|w\|^5)^0.4`，生成后焊边界 | 16,130 / 16,128 | 0.04 s | 0.176 | 最规整、可复现、可参数化批量；`boundary_edges = 0` |

![枕头三路与剖面](media/evidence/bedroom/pillow_lanes_and_sections.webp)

剖面（下排）说明差异的本质：A 是“上鼓下平”的透镜，B 是布料张力下的不对称鼓起，C 是严格对称的透镜。**课程选择：C 作为正式路线**（可控、可参数化、能接 AI 生成），B 保留为“织物褶皱”参考实现，A 作为教学中的对照手工法。

## 5. 被子两路

| 路线 | 方法 | 顶点/面 | 耗时 | 尺寸 | 垂落 |
| --- | --- | --- | --- | --- | --- |
| 布料 | Cloth（44×50 网格）+ Collision（床垫 + 两只枕头）+ Solidify 12 mm | 4,590 / 4,588 | 20.7 s | 1.774 × 2.192 | 0.291 |
| 参数化 | 解析垂落场 + 双频褶皱 + Solidify + Subsurf | 33,666 / 33,664 | 0.03 s | 1.989 × 2.296 | 0.244 |

![被子对照](media/evidence/bedroom/duvet_compare.webp)

左布料、右参数化。布料有真实的重力垂坠与边角堆叠；参数化只是“贴合罩子 + 正弦波纹”，边缘过于规整。**课程选择：被子用原生 Cloth**，并把参数化版本保留为“快速预览/占位”方案（0.03 s vs 21 s，约 700× 速度差，适合装配阶段反复摆位）。

## 6. 卧室同框（复用已发布课程）

装配不是重新建模，而是 append 两门已发布课程的 `model.blend`：

| 来源 | 路径 | 摆放 |
| --- | --- | --- |
| `nightstand` 课程 | `build/nightstand/output/nightstand/model.blend` | x = 0.90–1.38，y = 0.17–0.77 |
| `dual-axis-lamp` 课程 | `build/lamp/output/dual-axis-lamp/model.blend` | 柜顶 z = 0.54 起，0.30 × 0.35 |

装配契约（`bedroom_scene.json`，全部 pass）：

| 关系 | 实测 | 判据 |
| --- | --- | --- |
| 床架 ↔ 床头柜 净距 | 0.090 m | ≥ 0.05 |
| 被角 ↔ 床头柜 | 0.038 m | ≥ 0 |
| 台灯底 ↔ 柜顶 | 0.000 m | ≤ 0.005（接触） |
| 柜顶 ↔ 床垫顶 | +0.035 m | ≤ 0.10（床头柜略高，符合真实习惯） |

![床头视角](media/evidence/bedroom/bedroom_hero.webp)

## 7. 复现

```bash
# 1 床架 + 床垫 + 枕头，出 34/侧/正/线框/剖面
blender -b --factory-startup --python-exit-code 1 -t 4 \
  --python workbench/bedroom/bed_build.py -- workbench/bedroom/out

# 2 枕头三路（含剖面）
blender -b --factory-startup --python-exit-code 1 -t 4 \
  --python workbench/bedroom/bed_pillow_lanes.py -- workbench/bedroom/out

# 3 被子两路
blender -b --factory-startup --python-exit-code 1 -t 4 \
  --python workbench/bedroom/bed_duvet_lanes.py -- workbench/bedroom/out

# 4 先导出要复用的两门课，再装配卧室
(cd build/nightstand && blender -b --factory-startup --python-exit-code 1 -t 4 \
  --python ../../engine/export.py -- nightstand.json)
(cd build/lamp && blender -b --factory-startup --python-exit-code 1 -t 4 \
  --python ../../engine/export.py -- dual-axis-lamp.json)
blender -b --factory-startup --python-exit-code 1 -t 4 \
  --python workbench/bedroom/bedroom_scene.py -- workbench/bedroom/out

# 5 定稿：烘焙被子 + 材质 + 两张交付渲染（加 --quick 出 880px 预览）
blender -b --factory-startup --python-exit-code 1 -t 4 \
  --python workbench/bedroom/bedroom_final.py -- workbench/bedroom/out
```

产物：`bed.blend`、`duvet_cloth.blend`、`duvet_param.blend`、`bedroom.blend` 均为可编辑工程；`out/` 被 `.gitignore` 忽略，读数与图片在 `docs/media/evidence/bedroom/`。

## 8. 未解决 / 下一步

1. **被子布料参数**：21 s / 90 帧、44×50 网格是“能看”的起点，边角仍偏硬；需要试 60×68 网格与 bending 0.5–1.2 的扫描。
2. **枕头布料缝边塌陷**：目标体积压力会让缝合边内收，正式课若走 B 需补“缝边约束”（vertex group + pin）。
3. **材质**：目前只有 4 个纯色 Principled，没有木纹方向、织物法线与缝线；用户默认贴图 2K，床品可先用 2K 织物法线贴图验证观感。
4. **角色坐床**：尚未加入二次元角色，接触关系（臀部压缩床垫、被子被压出凹陷）未验证；这需要软体 + 角色权重联动，属下一阶段。
5. **是否转正式课程**：本实验只证明“做得出、量得准”，未证明“按键高效、暂停点合理”；按 `experiment-course-promotion-readiness-gate` 应先做按键/暂停点统计再决定步数。
6. **引擎**：全程未改引擎，也未新增 DSL 动词。~~“布料缺 DSL 动词 = 下一个引擎缺口”~~ 这条判断**撤回**：作品能用原生 Cloth 做完，与教学引擎是否要收 Cloth 动词是两件事；本线不开发 Cloth DSL（见 §9.3）。
## 9. 收尾（Bed 05）：四处修正 + 一次美术提升

`workbench/bedroom/bedroom_final.py`（Bed 04 的 `bedroom_scene.py` 保留为纯装配演示）。四条修正都来自对 `acda48e` 源码的实际核查，不是重做实验：

| 修正 | 之前 | 现在 | 证据 |
| --- | --- | --- | --- |
| ① 参数化枕头上下面未焊接 | 两片独立网格，边界顶点重合但拓扑不连（细分前 368 条开放边） | `bmesh.ops.remove_doubles(dist=1e-5)` + `recalc_face_normals` | `C_parametric.boundary_edges = 0` |
| ② “布料收缩 14%”归因错误 | B 路线初始网格先乘了 0.84 / 0.78，尺寸差被误算成布料张力 | 起始网格改回名义 0.65 × 0.40；结论改为**压力把枕头吹大 0.3%**，冠高 0.238 | `B_cloth_pressure.size_m = 0.648 × 0.381` |
| ③ 被子碰撞条件不统一 | 卧室版只碰床垫；对照实验还碰两只枕头 | 统一为「床垫 + 两只枕头」，且结果**烘焙成静态网格**（打开 .blend 不再重跑模拟） | `bedroom_final.json`：`collision_objects`、`duvet_baked = true`、18,354 顶点 |
| ④ 装配契约只看包围盒 | 四项读数来自 bbox 与名义高度 | 新增 `gap_duvet_to_nightstand_m`，并把床头柜外移 4 cm 让出放样厚度 | `gap_duvet_to_nightstand_m ≈ 0.03` |

被子从“平贴布片”变成“被子”的两步，都不需要新算法：
1. **放样**：按到边界环的距离做 `smoothstep`，中间厚 55 mm、缝边收 0，再加 6 mm 低频起伏；直接 `Solidify 50 mm` 会得到一块“豆腐”，这是本轮唯一一次真实返工。
2. **缝边**：包边曲线贴在上沿（`bevel_depth 7 mm`），配合枕头的缝合环（`bevel_depth 5.5 mm`）——最便宜的一条“这是缝出来的”线索。

材质全部程序化、零外部贴图：木纹用**按构件长轴拉伸的各向异性噪波**（`X/Y/Z` 三套 Object 空间映射，床头板横向、排骨架纵向），布料用 micro-normal + slub + sheen，被子叠一层绗缝格。期间试过 `Wave` 纹理做木纹，出来是“豹纹/软木板”，已回退——**各向异性噪波比波纹纹理更像木头**。

同框读数：被子与床头柜净距 **0.042 m**，床头柜顶 0.54 与床垫顶 0.505 的高差不变。

![床品局部（缝合环、包边、织物粗节）](media/evidence/bedroom/bedroom_bedding.webp)

## 10. 能不能把脚本自动转成教程（研究结论）

结论：**几何部分能自动转，且能自动验收；分镜与教学叙事不能。** 收益集中在“起草 + 回归”两段，不在“成稿”那一段。

已在源码里核实的三处事实：

| 事实 | 位置 | 对自动化的影响 |
| --- | --- | --- |
| `ADD` 生成的是 2 m 立方体，尺寸靠 `S` 逐轴给，`APPLY` 后 `G` 归位 | `engine/command_catalog.py` | 一个 `C.box(size, loc)` 展开成 7 步（ADD / S X / S Y / S Z / APPLY / G…），28 个构件≈200 步；机械、可生成，**每步都是纯变换、没有教学意图** |
| 课程 `expect` 就是 `size / center / topology` | `courses/nightstand/nightstand.json` | 工作台脚本已经在写 `*_structure.json` / `*_lanes.json`，这些读数**可以直接喂给 `expect`**，不需要人抄 |
| 倒角、Subsurf、Cloth、Solidify 不是 DSL 动词 | 同上 | 枕头的厚度场、被子模拟、木纹材质**转不过去**，只能转“块面骨架” |

于是可行路线是「**生成草案 + 引擎自证**」而不是「一键出课」：

1. 用 `ast` 读脚本里的 `C.box/C.plane` 调用（尺寸/位置多为常量表达式，用脚本自身的常量表求值），生成 `ADD + S + APPLY + G` 的章节草案；
2. `expect` 由脚本已产出的 JSON 直接填（尺寸、中心、`components/boundaries/euler/nonmanifold`）；
3. 跑 `engine/export.py` 导出草案，用现成的几何比对（`engine/check.py`、`assembly_contract.py`）算出“草案 vs 工作台”的偏差；
4. 偏差为 0 的章节自动晋级，偏差非 0 的段落标 `TODO`，交给人补“为什么这样做”的叙事与镜头。

价值判断：这套东西省的是**尺寸誊抄与回归**（当前每次改尺寸都要人工同步文档、证据、课程三份数字），不省**教学表达**。建议先只做“`expect` 自动填充 + 偏差报告”这一半——它不生成课程，也能立刻止住三处数字漂移；完整草案生成等真的要把卧室转课程时再做。

### 10.1 已做出原型，并在床架上量过（`tools/scene_blocking_probe.py` + `tools/script_to_course_draft.py`）

不能只停留在判断，所以把「几何一半」真做出来了：探针给 `bed_common` 打补丁后**跑一遍原脚本**（循环、常量照常求值，不靠 AST 猜），录下每次 `C.box` 的尺寸与位置；生成器把它们翻成 `ADD / S / APPLY / G`，再用**真引擎** `engine/export.py` 导出、按物体比 bbox。

| 读数 | 值 |
| --- | --- |
| 录音到的构件 | 28 个 box（+1 个 Floor 平面，跳过：平面不能作首步） |
| 生成章节 / 步数 | 7 章 / 202 步全量、**72 步去重**（去重表见下） |
| 逐件 bbox 最大误差 | **0.00000 m**（28/28 全过，`--verify` 判定 pass） |
| 整体包围盒 | 草案 1.620 × 2.195 × 0.970 = 成品 **1.620 × 2.195 × 0.970** |
| 顶点覆盖 | 纯块面 224 v；镜像脚本倒角后 **1,648 v = 成品的 1,648 v**（见 §10.3） |

也就是说：**块面骨架 100% 可自动生成并可自证。**（先前这里写过「11.3% 顶点」，算错了：1,414 是把快照键当物体累加的结果，且分母含床垫/枕头的 10,838 个软体顶点，两者不可比；正确拆解见 §10.3，量出来的口径见 §10.4：评估后顶点 1,652 / 13,879 = 11.9%。）

### 10.3 硬表面的「美术步」也能自动，前提是抄脚本的参数

把倒角做成全局美术开关（`--bevel 0.004/3/40 --sub 1`）是错的：那样 28 件块面会胀到 **10,808 顶点**，是成品硬表面（1,648 v）的 **6.6 倍**——多出来的面既不改观感，又让课时变脏。

正确做法是让探针**顺手录下脚本给 `C.box` 的 `bevel/segments/subsurf`**，生成器按件发 `BEVMOD/SUB`。这样每条腿、每根梁都拿到它自己的 3 mm / 4 mm / 6 mm 与 2–3 段：

| 部件族 | 草案顶点 | 成品顶点 |
| --- | --- | --- |
| leg / side_rail / end_rail / slat / head_still | 56 | 56 |
| headboard / head_cap | 96 | 96 |
| **合计（28 件硬表面）** | **1,648** | **1,648** |

步数 72 → **79**（7 件各多 1 步 `BEVMOD`；成品没用 Subsurf，所以没有 `SUB` 步），逐件 bbox 误差仍 **0.00000 m**。

![块面 vs 倒角+细分（同一根 1 m 侧梁，后为 10 mm/3 段/2 级细分）](media/evidence/bedroom/bevel_ab.webp)

观感上有个反直觉的读数：成品用的 3–4 mm 倒角在这个尺度**几乎看不出来**（第一版 A/B 两张图肉眼无差），要看出圆角得放大到 10 mm + 2 级细分——也就是说，硬表面的自动化和观感提升**不是同一件事**：自动化已经能把参数照抄到位，观感要不要更圆，是美术决策，不是生成能力问题。

仍然转不过去的：床垫（手工 bmesh + Subsurf）、枕头（参数化壳）、被子（Cloth 120 帧）、缝边（Curve）、以及全部材质节点——它们不是 `box`，探针录不到。

### 10.4 「自动化程度」是被量出来的，不是被声称的

草案曾经会**默默**只教场景的一部分：床的脚本里床垫和两只枕头是 bmesh + Cloth 造的，探针看不见，于是「28 件、误差 0.00000 m」读起来像一门完整的课——其实只教了木架。现在探针在退出前把最终场景逐物体量一遍（**评估后**顶点数，倒角/细分都算进去），草案把覆盖率和缺口写进产物，命令行也打出来：

| 脚本 | 步数 | 物体 | 顶点 | 占场景 |
| --- | --- | --- | --- | --- |
| `bed_build.py`（床架块面） | 79 | 29/35 | 1,652/13,879 | **11.9%**（去掉剖面诊断件 13.2%） |
| `bed_duvet_lanes.py` | 27 | 4/5 | 10,018/43,684 | 22.9% |
| `bedroom_scene.py` | 76 | 28/39 | 1,548/25,844 | 6.0% |
| `bedroom_final.py` | 86 | 31/45 | 1,664/39,650 | 4.2% |
| `bed_pillow_lanes.py` | 10 | 4/10 | 292/50,102 | **0.6%** |

（证据：`media/evidence/bedroom/course-draft-coverage.json`，由同一条命令生成。）

缺口分三桶，按客观形状判，不按名字猜：

- **helper**：`*_section` / `*_sec` 剖面诊断件（床 3 件 1,389 v）——不是成品几何，永远不该进课。
- **box_shaped**：8 顶点、6 个四边面、每个顶点都落在包围盒角上——**这就是 ADD+S+G 能精确复刻的东西**，它没被记录只说明它没走共享 `box()`。`bedroom_scene` 里的 `DeskBase`/`Stem` 正是这一类：它们是**别的课（床头柜/台灯）的已发布资产**，被 `bpy.data.libraries.load` 装配进来。装配课重教别人的资产是错的，所以这一桶不是 bug，是「该走引用」。
- **procedural**：其余（床垫 2,402、枕头 4,218×2、被子 18,354、抽屉 36 v…）——bmesh/Curve/Cloth，探针录不到，是真缺口。

跨线验证（脚本完全不用共享 `box()`）与完整口径见 [SCRIPT-TO-COURSE.md](SCRIPT-TO-COURSE.md)：`workbench/kitchen/build_scene.py` 探针 0% 覆盖，`--derive-boxes` 从几何反推 60/107 件，逐件 bbox 误差 0.00000 m、顶点数最大差 0。

一个脚本的自动化程度差异可以有 20 倍：床架块面 11.9%，枕头脚本 0.6%（它 99% 是软体，草案实际只教了两个碰撞代理盒）。**所以「脚本转课程」不能笼统说能或不能，只能先说清这门课里有多少是方块。**

**去重（Shift+D）后步数再降 64%**：16 根排骨架、4 条腿、2 根侧梁这类同尺寸构件，生成器现在只教一次，其余用 DSL 既有的 `D <轴> <delta>` 复制并命名，且把重复件排成**单轴蛇形路径**（4 个角 → −X→+Y→+X→−Y，不做对角跳）。

| 版本 | 章节 | 教学件 | 复制件 | 步数 | 逐件误差 |
| --- | --- | --- | --- | --- | --- |
| 全量（`--no-dedupe`） | 7 | 28 | 0 | 202 | 0.00000 m |
| 去重（默认） | 7 | **7** | **21** | **72** | 0.00000 m |

72 步已经**低于**同期场景课 `study-scene` 的 183 步；也就是说"步数太多"这条理由现在连场景课的口径都不成立了，草案真正缺的是教学分工、倒角/细分与材质，而不是长度。

步数是否"太多"要按同类课比，不能按单物体课比：单物体课 31–73 步（台灯 31 / 椅子 38 / 床头柜 48 / 水龙头 73），而同期落地的场景课 `study-scene` 是 **22 章 / 183 步 / 21 物体 = 8.7 步/件**；草案是 **202 步 / 28 件 = 7.2 步/件**，密度与它同级（−17%）。所以"步数爆表"不成立（这一条先前写错，已按 `study-scene` 实测更正）；真正的差距是**每一步都是机械变换**，没有教学分工与叙事，也不含倒角/细分/材质。

用法（一条命令，实测 **4 s**：探针 + 生成 + 引擎导出 + 逐件比对）：

```bash
python3 tools/script_to_course_draft.py --from workbench/bedroom/bed_build.py \
  --out build/draft/bed-dedupe.json --verify --report build/draft/bed-dedupe-verify.json
```

也可以拆成两步（`--module` 指到任何暴露 `box/plane/shoot` 的共享模块，默认 `workbench/bedroom/bed_common.py`）：

```bash
blender -b --factory-startup --python-exit-code 1 -t 4 \
  --python tools/scene_blocking_probe.py -- workbench/bedroom/bed_build.py \
  build/draft/blocking/bed_build.json
python3 tools/script_to_course_draft.py build/draft/blocking/bed_build.json --verify
```

证据落盘：`docs/media/evidence/bedroom/course-draft.json`（草案本身）与 `course-draft-verify.json`（28 件逐件误差 + pass）。

`tests/test_script_to_course_draft.py`（7 项）锁住映射规则，并直接从 `engine/command_catalog.py` 读 `ADD` 的边长，防止「2 m 立方体」这个假设在两处各写一遍后漂移。

### 10.2 材质提到共享库（`workbench/materials.py`）

`wood()` / `fabric()` 原来写在 `bedroom_final.py` 里，等于在「每件作品都要重抄一遍材质」的老账上再加一笔。现已提到 `workbench/materials.py`，场景改为 `from materials import fabric, wood`：本文件 **−66 行 / +2 行**。

重构不改变画面，是量过的：同一份脚本在 `--quick` 下渲染两次 RMSE = **0**（Cycles 在本机确定性可复现），提到共享库前后同条件对照 RMSE = **0.000**；`bedroom_final.json` 逐字段相同。

仍未迁移：`workbench/` 下另有 **18 处** `def mat(name, rgb, rough…)`（body-gt 11 处、randoseru / r-experiments / student-study-corner 等），每条 4 行、签名略有差异；它们是别线的实验证据脚本，不在本线范围内，先记账不动。

本线到此收口：不新增 Cloth DSL、不做布料参数扫描、不做人体坐床、不强制转正式课程。
