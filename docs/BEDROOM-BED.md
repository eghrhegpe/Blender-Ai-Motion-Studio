# 卧室系列 · 01 双人床与软体（Bed 01–04）

> 状态：实验记录（2026-12-23，分支 `exp/bedroom`）。范围：真实尺度床架 + 床垫 + 枕头/被子三路软体实验 + 与已发布床头柜/台灯的同框装配。不改引擎、不加课程步骤，先拿作品和知识。

## 1. 结论速览

| 项 | 结果 | 读数 |
| --- | --- | --- |
| 床架结构 | 16 根排骨架 + 4 腿 + 2 侧梁 + 2 端梁 + 床头板（面板+双立柱+顶帽） | 外廓 1.62 × 2.195 × 0.97 m，`nonmanifold_edges = 0` |
| 与床头柜的关系 | 床头柜顶 0.54，床垫顶 0.505 → 高 3.5 cm | 床架到柜体净距 **0.090 m**，被角到柜体 **0.038 m** |
| 台灯归位 | 双轴台灯底面与柜顶 **0.000 m**（贴合） | 覆盖 0.30 × 0.35 m 柜面（柜面 0.48 × 0.44） |
| 枕头三路 | C 参数化最稳、A 手工可读、B 布料最有“织物味”但需调参 | 见 §4 表 |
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
| A 手工 | 立方体 → 比例编辑鼓起 + 收边 + Bevel + Subsurf | 7,778 / 7,776 | < 0.1 s | 0.119 | 干净但偏“枕垫”，缺少织物感 |
| B 布料 | Cloth + Pressure（目标体积 0.045）+ Collision | 488 / 486 | 1.1 s | 0.253 | 有自然褶皱，冠高最高；但布料张力把平面尺寸缩到 0.56 × 0.34（−14%），缝边略塌 |
| C 参数化 | 超椭圆平面 + 厚度场 `(1-\|u\|^5)^0.4(1-\|w\|^5)^0.4` | 16,498 / 16,128 | 0.03 s | 0.176 | 最规整、可复现、可参数化批量；略“塑料” |

![枕头三路与剖面](media/evidence/bedroom/pillow_lanes_and_sections.webp)

剖面（下排）说明差异的本质：A 是“上鼓下平”的透镜，B 是布料张力下的不对称鼓起，C 是严格对称的透镜。**课程选择：C 作为正式路线**（可控、可参数化、能接 AI 生成），B 保留为“织物褶皱”参考实现，A 作为教学中的对照手工法。

## 5. 被子两路

| 路线 | 方法 | 顶点/面 | 耗时 | 尺寸 | 垂落 |
| --- | --- | --- | --- | --- | --- |
| 布料 | Cloth（44×50 网格）+ Collision + Solidify 12 mm | 4,590 / 4,588 | 21 s | 1.774 × 2.192 | 0.291 |
| 参数化 | 解析垂落场 + 双频褶皱 + Solidify + Subsurf | 33,666 / 33,664 | 0.03 s | 1.998 × 2.298 | 0.307 |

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
```

产物：`bed.blend`、`duvet_cloth.blend`、`duvet_param.blend`、`bedroom.blend` 均为可编辑工程；`out/` 被 `.gitignore` 忽略，读数与图片在 `docs/media/evidence/bedroom/`。

## 8. 未解决 / 下一步

1. **被子布料参数**：21 s / 90 帧、44×50 网格是“能看”的起点，边角仍偏硬；需要试 60×68 网格与 bending 0.5–1.2 的扫描。
2. **枕头布料缝边塌陷**：目标体积压力会让缝合边内收，正式课若走 B 需补“缝边约束”（vertex group + pin）。
3. **材质**：目前只有 4 个纯色 Principled，没有木纹方向、织物法线与缝线；用户默认贴图 2K，床品可先用 2K 织物法线贴图验证观感。
4. **角色坐床**：尚未加入二次元角色，接触关系（臀部压缩床垫、被子被压出凹陷）未验证；这需要软体 + 角色权重联动，属下一阶段。
5. **是否转正式课程**：本实验只证明“做得出、量得准”，未证明“按键高效、暂停点合理”；按 `experiment-course-promotion-readiness-gate` 应先做按键/暂停点统计再决定步数。
6. **引擎**：全程未改引擎，也未新增 DS​​L 动词；若要把“床”做成课程，排骨架阵列与被子布料都需要新的原生操作接入（`ARRAY` 已有，布料无）。