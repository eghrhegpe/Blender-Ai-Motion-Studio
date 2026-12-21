# 短袖 T 恤 A/B 方案对照报告（连续服装拓扑验证）

**结论：方案 B 用 57 步做出真正的连续分支服装拓扑——衣身与双袖共用一个网格，实体化前恰好 4 个开口，镜像中线已焊接，4 mm 实体化后是 1 个无自相交、无非流形的闭合壳。建议以方案 B 作为正式 T 恤课程的结构路线，方案 A 保留在 `course-tshirt` 分支作对照。**

## 1. 路线与规模

| 项目 | 方案 A（`course-tshirt` 分支，`courses/tshirt`） | 方案 B（`course-tshirt-b` 分支，`courses/tshirt-b`） |
| --- | --- | --- |
| 起步 | 32 边圆环压扁、逐圈挤出 | 半身平面网格，两次环切成 7 列 × 6 排，逐列弯成半圈 |
| 袖子 | 独立圆环挤出袖筒，旋转定位后镜像 | 在肩侧直接选中 2 块面，向外挤出袖筒并删掉端面留袖口 |
| 领口 | 从衣身领口边界 `LOOP boundary` → `DUPE` → `SEP` 分离，再逐圈挤出并实体化 | 领口/双袖口/下摆就是连续曲面的 4 个边界环 |
| 对称 | 袖子 `MIRROR`（不合并），衣身本为完整圆环 | `MIRROR 0.001` 镜像并焊接中线 |
| 细分/厚度 | 衣身 `SUB 2`（单面，无厚度）；仅领口 `SOLID 0.0025` | `SUB 2` → `SOLIDIFY 0.004`，整衣 4 mm 布料厚度 |
| 步数 / 章数 / 暂停点 | 84 步 / 6 章 / 404 | **57 步 / 6 章 / 334** |
| 整体尺寸（宽×深×高，m） | 0.882 × 0.336 × 0.688 | 0.891 × 0.300 × 0.682 |
| 最终求值顶点 / 面 | 4704 / 4514（4 个对象） | 3084 / 3088（1 个对象） |

两方案都是落肩短袖 T 恤器型，宽度与高度差 <1.5%；B 为聚焦结构验证暂未加领口条与胸袋装饰（可后续作为独立零件补上）。

## 2. 五项重点核查结果

| 核查项 | 方案 A | 方案 B |
| --- | --- | --- |
| 袖子与衣身是否真实拓扑连接 | **否**。4 个独立对象：衣身 1 壳、袖筒 2 个分离壳、领口 1 壳、口袋 1 壳；衣身/袖子 BVH 表面相交 **200 对**（穿插） | **是**。最终 1 个对象 1 个连通分量；衣身与袖子 BVH 自相交 **0 对** |
| 腋下是否存在多余内部面 | 袖筒内端悬在衣内，带 2 个多余开口 | **无**。实体化前 1 连通分量、Euler χ = -2（等价于亏格 0、4 边界）；无端面盖片 |
| 镜像接缝是否真正焊接 | 袖筒对象 `MIRROR` 关闭合并，左右袖是 2 个分离壳 | **是**。`MIRROR 0.001` 合并；实体化前边界环 4 个（无中线缝边界环） |
| 实体化前是否有领口+2 袖口+下摆共 4 个开口 | 不是 4 个：衣身 2 个（领口/下摆）+袖筒 4 个（每袖 2 个：内端悬浮口+袖口）+领口条 2 个 = 8 个边界环分散在 4 个对象 | **恰好 4 个**：下摆 48 边、领口 48 边、左右袖口各 24 边；全部顶点度数为 2 |
| 实体化后是否自相交/异常壁厚/非流形 | 衣身与袖子为单面开放曲面，**没有布料厚度**；跨对象 376 对表面相交；仅领口条有 2.5 mm 实体化厚度 | 闭合壳边界边 0、非流形边 0、自相交 0；1 连通分量；Euler χ = -4（4 孔曲面加厚后的亏格 3 实体）；壁厚射线中位数 **3.86 mm**、P90 **3.98 mm**（设定 4 mm；开口包边处少量射线偏短） |

审计原始数据：`evidence/audit_A.json`、`evidence/audit_B.json`（Blender 对求值后网格逐对象统计 + BVH 相交检测）。

## 3. 对照截图（相同相机位与器型）

### 项目 preview 封面

![preview 封面对照](evidence/00-preview-cover.png)

### 正面 / 背面

![正面对照](evidence/01-front.png)

![背面对照](evidence/02-back.png)

### 腋下 / 内部视角 / 线框控制笼

![腋下对照](evidence/03-armpit.png)

![内部视角对照](evidence/04-interior.png)

![线框对照](evidence/05-wire-cage.png)

## 4. 教学价值与引擎能力缺口

**教学价值**

- 方案 B 把“一张平面怎么长出袖子和领口”落成可跟做路线：平面网格 → 弯成半圈 → 逐排收轮廓 → 肩侧选面挤出成袖 → 删端面留袖口 → 镜像合并 → 细分 → 实体化。关键概念（分支拓扑、镜像焊接、开口边界、布料厚度）都能在每章 `expect` 与线框/内部截图中直接验证。
- 方案 A 的圆环挤出、边界复制分离、比例编辑下摆仍有教学价值，但袖子独立插入的结构对后续绑定、布料变形与领口/袖口制作是错误基础；可作为“先外观后结构”的反面案例，不宜作为正式拓扑路线。
- 同器型下 B 步数更少（57 vs 84）、网格更省（3088 面 vs 4514 面且含 4 mm 厚度壳），说明分支拓扑路线并不以增加步骤为代价。

**本次在 B 分支新增的通用基础原语（无 T 恤专用命令）**

1. `FACE` 支持多个 `near` 目标（配合 `normal_tol` 法线容差）选择区域面片；单目标默认行为保持 0.999 不变。
2. `DEL` 删除选中面（按 X → F，对应 Blender 删除面菜单），用于挤出后打开袖口。
3. `MIRROR <阈值>` 可选开启镜像合并焊接（默认无参数仍不合并，旧课程不受影响）。
4. 修复 `PLANE` 在 `film.py` 中未被列入 `NO_MORPH_OPS` 导致平滑过渡读取空快照的问题。
5. `test_edits.py` 增加多面选择、删除面打开边界、镜像合并焊接与非法参数的回归测试。

**后续正式课程仍可补的引擎能力**

- 章节 `expect` 目前只有尺寸/中心/对称/收腰/缺口，不能直接断言“边界环数=4、连通分量=1、自相交=0”；建议增加通用拓扑结果门禁。
- 编辑模式 `S` 的枢轴是统计中位点，逐排收轮廓需要再 `G X` 补偿回中线；可提供通用的“绕世界原点缩放”枢轴选项，或让 `LOOP` 行环线缩放一步到位。
- 网格环切只能均分；若要更自然的肩斜，需要非均匀环切/滑移或顶点调整步骤。
- 未加多面区域选择画笔/框选；当前用多个 `near` 目标模拟 Shift 加选。
- 暂未做袖片独立材质（整衣单色）；后续可在挤出后选中袖面赋予材质槽。

## 5. 复现方式

```sh
# 在 /home/user/motion-studio-tshirt-b（分支 course-tshirt-b）
/opt/python3.12/bin/python engine/scene.py courses/tshirt-b/tshirt-b.json
/opt/python3.12/bin/python studio.py preview tshirt-b --blender /home/user/blender-5.2.5-linux-x64/blender

# 拓扑审计（Blender 后台脚本）
/home/user/blender-5.2.5-linux-x64/blender -b --factory-startup --python \
  courses/tshirt-b/tools/audit_blend.py -- \
  build/tshirt-b/preview/output/tshirt-b/model.blend /tmp/audit_B.json B

# 对照截图（同一脚本渲染 A/B，参数为 model.blend、输出目录、A|B）
/home/user/blender-5.2.5-linux-x64/blender -b --factory-startup --python \
  courses/tshirt-b/tools/render_evidence.py -- \
  build/tshirt-b/preview/output/tshirt-b/model.blend /tmp/screens_B B
```

方案 A 位于 `/home/user/motion-studio-next`（分支 `course-tshirt`，已合并最新 `origin/master`）：`/opt/python3.12/bin/python studio.py preview tshirt --blender ...` 已复跑通过（84 步；404 暂停点；geometry OK）。方案 B 分支已变基到同一 `origin/master` 并复跑 preview 与默认测试套件。

## 6. 测试与未解决风险

- 默认测试套件 `run_tests.py --keep-going`（离线，Blender 5.2.5）：`test_docs.py`、`test_perf_contract.py`、`test_perf_verdict`、unit tests、`test_edits.py`、`test_native_replay.py`、`test_bow_intent.py`、`test_course.py` 全部 PASS（EXIT=0）。方案 B `preview tshirt-b` 为 57 步 / 334 暂停点 / geometry OK；方案 A rebase 后复跑 `preview tshirt` 为 84 步 / 404 暂停点 / geometry OK。
- 风险 1：B 的控制笼仅 7 列 × 6 排，肩部斜面偏直、领口略宽，属于风格化轮廓；正式课程可加一排肩部控制线或细调领围缩放。
- 风险 2：B 尚无领口条、袖口卷边与胸袋，最终外观装饰少于 A；按“先结构后装饰”原则留作后续独立零件章节。
- 风险 3：4 mm 实体化在薄布参数下偏厚（视觉更像厚棉）；可按最终镜头和布料设定改 2.5–3 mm，并复跑壁厚/自相交审计。
