# 短袖 T 恤 A/B 方案对照报告（连续服装拓扑验证 · 第二轮修订）

> **状态：已由正式版 D 取代（`courses/tshirt-d`，C 的方法 + B2 的造型，49 步 / 240 暂停点）。** 本报告保留为逐列搬点基线的对照记录；课程库把它标为「对照基线 · 已由 tshirt-d 取代」。正式课见 [courses/tshirt-d/REPORT.md](../tshirt-d/REPORT.md)。

**结论：方案 B 保留连续服装拓扑路线，共 64 步 / 7 章 / 376 个暂停点。实体化前是 1 个连通分量、恰好 4 个开口（下摆 48 边、领口 48 边、左右袖口各 24 边）、Euler χ = -2、非流形边 0、退化面 0、自相交 0；2 mm 实体化后是 1 个闭合壳，边界边 0、非流形边 0、自相交 0、Euler χ = -4。建议以方案 B 作为正式 T 恤课程的结构路线，方案 A 保留在 `course-tshirt` 分支作对照。**

## 1. 路线与规模

| 项目 | 方案 A（`course-tshirt` 分支，`courses/tshirt`） | 方案 B（`course-tshirt-b` 分支，`courses/tshirt-b`） |
| --- | --- | --- |
| 起步 | 32 边圆环压扁、逐圈挤出 | 半身平面网格，两次环切成 7 列 × 6 排，逐列弯成半圈 |
| 袖子 | 独立圆环挤出袖筒，旋转定位后镜像 | 在肩侧直接选中 2 块面，向外挤出袖筒并删掉端面留袖口 |
| 领口 | 从衣身领口边界 `LOOP boundary` → `DUPE` → `SEP` 分离，再逐圈挤出并实体化 | 连续曲面的领口边界环；第 5 章下挖前领中点 4.5 cm、前领两侧过渡点 1.2 cm，后领保持高位 |
| 对称 | 袖子 `MIRROR`（不合并），衣身本为完整圆环 | `MIRROR 0.001` 镜像并焊接中线；最终只关于 X 平面对称 |
| 细分/厚度 | 衣身 `SUB 2`（单面，无厚度）；仅领口 `SOLID 0.0025` | `SUB 2` → `SMOOTH` → `SOLIDIFY 0.002`，整衣 2 mm 布料厚度 |
| 步数 / 章数 / 暂停点 | 84 步 / 6 章 / 404 | **64 步 / 7 章 / 376** |
| 整体尺寸（宽×深×高，m） | 0.882 × 0.336 × 0.688 | 0.872 × 0.292 × 0.681 |
| 最终求值顶点 / 面 | 4704 / 4514（4 个对象） | 3084 / 3088（1 个对象） |

两方案都是落肩短袖 T 恤器型，宽度与高度差 <1.5%；B 为聚焦结构验证暂未加领口条与胸袋装饰（可后续作为独立零件补上）。

## 2. 上一轮静态审核的逐条核验与处理

| 审核项 | 核验结果 | 本轮处理 |
| --- | --- | --- |
| 1. 缩放枢轴/中线补偿（审核称 7 列 X 均值 0.14928，残余 0.32–5.80 mm） | **未复现。** Blender Median Point 是逐轴**中位数**而非均值：7 列 X 为 `0 / 0 / 0.14 / 0.14 / 0.2425 / 0.2425 / 0.28`，中位数恰为 `0.14`。逐排 `S XY` 绕 0.14 缩放后按 `0.14×(1−s)` 补偿，6 排实测 X 最小值全部为 **0**（残差 0.00000 m），镜像合并阈值 0.001 足够。 | 保留路线与补偿值；新增章节级拓扑门禁锁住 `components=1 / boundaries=4 / euler=-2`，若未来网格列数变化导致中位数漂移，预览会在验收阶段直接失败。 |
| 2. 领口只是最上排统一缩放，过于规则 | **属实。** 原第 6 排统一 `S XY 0.375`，前后领口同高。 | 新增第 5 章「领口前后差」：前领中点 `G Z -0.045`、前领两侧过渡点 `G Z -0.012`，后领保持 `z=0.68`。细分后领口环中心 `z=0.663`、高差 `0.034 m`，正面可见下挖领口，背面保持高位。 |
| 3. 只有 5 排塑形，缺少第 5 排（z≈0.544） | **属实。** 原脚本跳过了第 5 排环线。 | 第 3 章新增第 5 排 `S XY 0.94` + `G X -0.0084` 肩胸过渡，腰部保留 `0.88` 收腰；前后衣片不再出现未塑形的整宽肩胸台阶。 |
| 4. 袖根只挤一次，肩腋可能鼓包/拉扯 | 连续拓扑可运行，但原肩胸台阶让袖根过渡生硬。 | 用第 5 排肩胸过渡修顺袖根；未增加细分等级或环切。实体化前自相交 0、非流形 0、无内部面；证据图见 `03-armpit.png`。 |
| 5. 验收只查尺寸/中心/对称，无法证明拓扑 | **属实。** 原 `expect` 只有包围盒与数量检查。 | 通用拓扑契约合入主线：章节 `expect.<object>.topology` 支持 `components / boundaries / euler / nonmanifold_edges / degenerate_faces / self_intersections`；`tshirt-b.json` 第 3–7 章全部写入对应断言。 |
| 6. 4 mm 实体化偏厚，建议试 1–2 mm | **属实。** | 改为 `SOLIDIFY 0.002`。射线壁厚中位数 **1.89 mm**、P90 **1.98 mm**，1–3 mm 区间占比 **80.3%**（`min/max` 含开口包边与擦边射线异常值，不作厚度判据）。 |
| 7. 参数化控制网格 / 拓扑身份选择 / 长袖·V 领泛化 | 属于下一阶段能力，不在本轮改动。 | 见第 5 节后续能力清单；本轮未加任何 T 恤专用建模命令。 |

补充：审核给出的 `X=0` 固定轴心建议在数学上等价于当前精确补偿，但改为固定轴心需要给 `S` 增加通用枢轴参数；当前拓扑门禁已经能防住中位数语义变化，因此本轮不增加新参数，避免扩大教学命令面。

## 3. 拓扑与几何验收结果

| 检查项 | 方案 A | 方案 B（本轮） |
| --- | --- | --- |
| 袖子与衣身是否真实拓扑连接 | **否**。4 个独立对象；衣身/袖子 BVH 跨对象相交 **200 对**，衣身/领口 156 对，口袋/衣身 20 对 | **是**。最终 1 个对象 1 个连通分量；非相邻三角面自相交 **0 对** |
| 腋下是否存在多余内部面 | 袖筒内端悬在衣内，带开口 | **无**。实体化前 1 连通分量，无端面盖片；袖筒与衣身共用连续四边面 |
| 镜像接缝是否真正焊接 | 袖筒对象 `MIRROR` 关闭合并，左右袖是 2 个分离壳 | **是**。实体化前边界环 4 个（无中线缝边界环），Euler χ = -2；`components=1` + `euler=-2` 联合证明中线已焊接 |
| 实体化前是否恰好 4 个开口 | 否：衣身 2 + 袖筒 4 + 领口条 2 = 8 个边界环分散在 4 个对象 | **是**：下摆 48 边（z=0）、领口 48 边（中心 z=0.663，高差 0.034 m）、左右袖口各 24 边；全部顶点度数 2 |
| 实体化后是否闭合 / 非流形 / 自相交 | 衣身与袖子为单面开放曲面，没有布料厚度；仅领口条有 2.5 mm 厚度 | 闭合壳边界边 0、非流形边 0、退化三角面 0、自相交 0；Euler χ = -4（4 开口曲面加厚后的亏格 3 实体） |
| 壁厚 | 衣身无厚度 | 2 mm 设定：中位 **1.89 mm**、P90 **1.98 mm**，1–3 mm 占 80.3% |
| 尺寸（宽×深×高，m） | 0.882 × 0.336 × 0.688 | 实体化前 0.8723 × 0.2903 × 0.6800；实体化后 0.8724 × 0.2923 × 0.6808 |

审计原始数据：`evidence/audit_A.json`、`evidence/audit_B.json`（Blender 对求值后网格逐对象统计 + BVH 相交检测）。

核心几何数据：

| 阶段 | 顶点 | 边 | 面 | 连通分量 | 边界环数 | Euler χ | 非流形边 | 退化面 | 自相交 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 实体化前（SUB 2 后） | 1542 | 3016 | 1472 | 1 | 4（48/48/24/24） | -2 | 0 | 0 | 0 |
| 实体化后（2 mm） | 3084 | 6176 | 3088 | 1 | 0 | -4 | 0 | 0 | 0 |

## 4. 对照截图（同一相机位与器型）

### 项目 preview 封面对照

![preview 封面对照](evidence/00-preview-cover.png)

### 正面 / 背面

![正面对照](evidence/01-front.png)

![背面对照](evidence/02-back.png)

### 腋下 / 内部视角 / 线框控制笼 / 侧面

![腋下对照](evidence/03-armpit.png)

![内部视角对照](evidence/04-interior.png)

![线框对照](evidence/05-wire-cage.png)

![侧面对照](evidence/06-side.png)

## 5. 教学价值与引擎能力

**教学价值**

- 方案 B 把“一张平面怎么长出袖子和领口”落成可跟做路线：平面网格 → 弯成半圈 → 逐排收轮廓（含第 5 排肩胸过渡）→ 肩侧选面挤出成袖 → 删端面留袖口 → 前领下挖 → 镜像合并 → 细分 → 2 mm 实体化。分支拓扑、镜像焊接、开口边界、前后领差和布料厚度都能在每章 `expect` 与线框/内部截图中直接验证。
- 方案 A 的圆环挤出、边界复制分离、比例编辑下摆仍有教学价值，但袖子独立插入的结构对后续绑定、布料变形与领口/袖口制作是错误基础；可作为“先外观后结构”的反面案例，不宜作为正式拓扑路线。
- 同器型下 B 步数更少（64 vs 84）、网格更省（3088 面 vs 4514 面且含 2 mm 厚度壳），说明分支拓扑路线并不以增加步骤为代价。

**本轮在 B 分支/主线新增的通用能力（无 T 恤专用建模命令）**

1. 通用拓扑契约 `expect.<object>.topology`：`components`、`boundaries`、`euler`、`nonmanifold_edges`，本轮扩展 `degenerate_faces`、`self_intersections`；在 `engine/check.py` 求值网格上统一计算，`engine/scene.py` 做字段校验。
2. `engine/topology_math.py`：纯 NumPy 均匀网格宽相 + 17 轴 SAT（含共面边法线）非相邻三角面自相交检测，不新增第三方依赖；`tests/test_edits.py` 增加立方体无相交、空间交叉三角形 1 对、共面分离三角形 0 对，以及非法/负值字段反例。
3. 原有通用建模原语继续复用：`FACE` 多 `near` + `normal_tol`、`DEL` 删除面、`MIRROR <阈值>` 镜像焊接；本轮没有为 T 恤新增命令。

**后续正式课程仍可继续投入的引擎能力**

- 参数化截面控制：用表格给出每排宽/深/高自动生成精确控制点，替代手写每排 `S XY` + `G X` 补偿；可扩展长袖、V 领、宽松/修身版型。
- 拓扑身份选择：以“第 k 排环线 / 边界环”代替依赖归一化坐标的 `near`，减少网格分辨率变化时的目标漂移。
- 可选通用“世界原点缩放”枢轴：让逐排收轮廓无需手工补偿（当前补偿已精确，优先级低于拓扑身份与参数化）。
- 多面框选/区域选择画笔：当前用多个 `near` 目标模拟 Shift 加选。
- 袖片独立材质、领口条/卷边与胸袋作为独立装饰章节。

## 6. 复现方式

```sh
# 在 /home/user/motion-studio-tshirt-b（分支 course-tshirt-b）
/opt/python3.12/bin/python studio.py preview tshirt-b --blender /home/user/blender-5.2.5-linux-x64/blender

# 拓扑审计（Blender 后台脚本）
/home/user/blender-5.2.5-linux-x64/blender -b --factory-startup --python \
  courses/tshirt-b/tools/audit_blend.py -- \
  build/tshirt-b/preview/output/tshirt-b/model.blend /tmp/audit_B.json B

# 对照截图（同一脚本渲染 A/B，参数为 model.blend、输出目录、A|B）
/home/user/blender-5.2.5-linux-x64/blender -b --factory-startup --python \
  courses/tshirt-b/tools/render_evidence.py -- \
  build/tshirt-b/preview/output/tshirt-b/model.blend /tmp/screens_B B

# 合成 A/B 对照图版并刷新封面 B 半区
/opt/python3.12/bin/python courses/tshirt-b/tools/compose_evidence.py \
  /tmp/screens_A /tmp/screens_B courses/tshirt-b/evidence \
  --cover-source courses/tshirt-b/evidence/00-preview-cover.png
```

方案 A 位于 `/home/user/motion-studio-next`（分支 `course-tshirt`，已合并最新 `origin/master`）：`/opt/python3.12/bin/python studio.py preview tshirt --blender ...` 已复跑通过（84 步；404 暂停点；geometry OK）。方案 B 分支已合并最新 `origin/master`（含 `7d5ec5d` 建模前查找优化）并复跑 preview、审计与测试。

## 7. 改动清单、测试结果与未解决风险

**改动清单**

- `courses/tshirt-b/tshirt-b.json`：64 步 / 7 章 / 376 暂停点；补第 5 排肩胸过渡（`S XY 0.94`），新增第 5 章「领口前后差」（前领中点 -4.5 cm、两侧 -1.2 cm），`SOLIDIFY 0.002`，第 3–7 章写入拓扑验收期望，同步尺寸/中心/对称期望。
- `engine/check.py`、`engine/scene.py`、`engine/topology_math.py`、`tests/test_edits.py`、`README.md`：通用拓扑契约扩展退化面与自相交，纯 NumPy 实现与回归测试。
- `courses/tshirt-b/tools/audit_blend.py`：壁厚统计新增 `within_1_3mm`。
- `courses/tshirt-b/tools/compose_evidence.py`：可复现生成 A/B 证据图版。
- `courses/tshirt-b/evidence/*`：按 64 步 / 2 mm / 前领下挖版本刷新截图与审计数据。
- `courses/catalog.json`：登记 `tshirt-b` 到 `apparel` 分类，满足主线课程目录覆盖测试。
- `courses/tshirt-b/REPORT.md`：本报告。

**测试结果**

- `preview tshirt-b`：`64 steps; 376 pause points; geometry OK`。
- `python tests/test_edits.py`：通过（含多面选择、删除面、镜像焊接、非法参数、拓扑契约正反例、合成三角面自相交数学测试）。
- 默认测试套件 `python run_tests.py --keep-going --blender /home/user/blender-5.2.5-linux-x64/blender`：10 项全部 PASS（`tests/test_docs.py`、`tests/test_perf_contract.py`、`test_perf_verdict`、unit tests 70 项、`tests/test_edits.py`、`tests/test_topology_ops.py`、`tests/test_native_replay.py`、`tests/test_bow_intent.py`、`tests/test_goblet_intent.py`、`tests/test_course.py`）。
- 审计：实体化前 `components=1, boundaries=4 (48/48/24/24), euler=-2, nonmanifold=0, self_intersections=0`；实体化后 `components=1, boundaries=0, euler=-4, nonmanifold=0, self_intersections=0`；壁厚中位数 1.89 mm、P90 1.98 mm。

**未解决风险**

1. 控制笼仍为 7 列 × 6 排，领口下挖依赖前领中点与两侧三个顶点，形成的是风格化 scoop 领；若正式课程要更圆顺的领口弧线，需要增加一排领口控制点或引入参数化控制网格。
2. 逐排缩放仍依赖 Blender Median Point（当前 7 列中位数恰为 0.14 m，补偿精确）；若以后改变列数，需要同步修改补偿量，或实现通用世界原点枢轴。现有拓扑契约会在预览期拦截错误。
3. 2 mm 射线壁厚统计的 `min/max` 受开口包边与擦边射线影响（0.31–43.79 mm），`within_1_3mm=80.3%`；中位数与 P90 稳定在设定厚度附近，但若要更严格的壁厚门禁，需要改用体积/表面积或双向主法线采样。
4. B 尚无领口条、袖口卷边与胸袋，最终外观装饰少于 A；按“先结构后装饰”留作后续独立零件章节。
5. 本轮未实现参数化截面生成、拓扑身份选择和长袖/V 领泛化，这些是下一阶段方向。