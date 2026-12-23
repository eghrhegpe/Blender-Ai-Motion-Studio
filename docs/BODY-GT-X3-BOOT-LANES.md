# BODY-GT-X3：靴子三路建模方法竞争实验（A 传统挤出 / B 修正参数化 / C 成熟 CC0 资产）

> 状态：实验记录（2026-12-23，探索性，小规模单轮）。触发：用户审查 X2 后指出鞋面是封闭鞋楦实体、人体参数未真正驱动、材质分区索引有 bug，并要求开展 X3：保留 X2 为冻结对照，不再优化袜面派生靴，用同一人体、同一评价口径并行验证三条路线——A 传统 Blender 低模挤出（记录人类按键与操作意图）、B 修正 X2 参数化（鞋楦只是参考体 + 真鞋腔 + 量测驱动）、C 许可明确的成熟角色鞋靴资产（实际导入 Blender 研究拓扑/UV/鞋腔/绑定）。本会话定位为「建模知识研究」，不进统一角色 `round5/jk-girl-unified.blend`，不新增 DSL / 鞋靴专用引擎 / 治理框架。

## 1. 统一口径

| 项 | 取值 |
| --- | --- |
| 人体 | E6 右脚：`workbench/body-gt/out/e6/char/e6_character.npz` `sockR` rest 外壁（4144 点），实测脚长 **258.4 mm**、前掌宽 **112.3 mm**、踝心 (−178.6, −4.3) mm、踝半径 (34.7, 47.7) mm |
| 共同参考体 | `last_from_measure()`：实测 + 余量（鞋头 10 / 后跟 6 / 宽 4 / 踝 6 / 趾盒 13 / 上翘 11 mm）→ 楦长 **274.4 mm**、41 站 × 24 段；小腿 5 环绕 E6 实测小腿环 + 6 mm |
| A/B 共同工具 | 同一个 `extrude_shaft()`：把踝口边界环按角向匹配渐变到 5 个实测小腿环（连续踝-筒过渡，不再「靴筒管子直接插入鞋面」） |
| 权重/姿态 | 靴子按 KDTree 最近袜外壁顶点复制 top-8 权重 + Armature DQS；姿态取 E6 既有 `pose` 的 **D4（右髋 30° / 膝 40° / 踝 20°）** 单帧 |
| 间隙探针 | 外表面 BVH（去掉 Solidify 内衬后的单表面）+ 全局法线朝向检查；signed gap = (袜点 − 最近靴面)·外法线，>0 表示袜穿出靴面；只统计 rest z < 靴口顶 −5 mm 的 **3696** 个被覆盖袜外壁点 |
| 渲染 | 640×640、Cycles CPU 16 samples、AgX、黏土材质，`x3_common.py` 与 X1/X2 同机位约定 |
| 尺度说明 | C 路资产是 VRoid 矮身比例（鞋长 167.4 mm），与 E6 脚 258.4 mm 不同尺度，**未穿戴到 E6**，因此 C 无 gap/pose 数字；A/B 可穿戴对比 |

三路底模均保存为 `.blend`：`workbench/body-gt/out/e6/x3/x3_ab_static.blend`（A/B 静止 + 袜子参考）、`x3_ab_posed.blend`（A/B D4 姿态）、`out/e6/x3/C/c_shoes.blend`（C 原材质 + UV）。

## 2. 结果总表（实测，来自 `x3_boot_lanes_report.json`）

| 路线 | 基网格 | 求值后（modifiers） | 连通件 | 体积 | 静止穿戴：袜穿出点 / 最大穿入 / 中位间隙 | D4 姿态：袜穿出点 / 最大穿入 | 美术观感 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| X2（冻结对照，2329bcd） | 44 站超椭圆壳 + 靴筒 + 外底/跟/沿条/靴口 | 有 Subsurf 2 | — | — | 未测（封闭鞋楦，无真腔） | 未绑 | 棕色「简化卡通雨靴」；鞋面=封闭实体 |
| **A 传统挤出（A2 打磨后）** | 487 v / 478 f，边界 20（靴口），非流形 0 | 20,626 v / 20,624 f，边界 0，非流形 0 | **1** | 431.5 cm³ | **119 / 3696 (3.2%)**，最大 **0.98 mm**，中位 +8.28 mm | **119 / 3696** / 1.03 mm | 一眼是「靴」：圆润脚背穹顶、踝前转折、渐变靴筒、深色外底；仍有靴后浅纵棱、方头感与无鞋面分区/后跟块/纹理 |
| **B 修正参数化** | 3,420 v / 3,327 f，边界 52（靴口），非流形 0 | 108,270 v / 108,256 f，边界 0，非流形 0 | 9（靴壳+外底+后跟+沿条+靴口…） | 712.7 cm³ | **113 / 3696 (3.1%)**，最大 **1.00 mm**，中位 +3.98 mm | **108** / 1.00 mm | 有真鞋腔（剖面可见袜脚在腔内、薄壁+内衬+独立外底/后跟块/沿条/滚边、按面心分区的深色鞋头/后跟）；仍偏「白雨靴」，靴筒圆直缺造型；10.8 万面偏重 |
| **C 成熟 CC0 资产**（VRoid AvatarSample_E `F00_002_01_Shoes_01_CLOTH`） | 476 v / 724 tris（两只；每只 176+42+20），四边面 0，开放边界 216，非流形 0 | — | 6（每只 3） | — | 未穿戴（尺度不同） | 未绑 E6 | **成熟度最高**：短踝靴有造型（踝口收口、鞋面侧滚条、鞋头/鞋面分缝线、足弓缺口厚底、后跟台阶、原贴图分区），原贴图渲染即成品感 |

## 3. 三路细目

### A：传统 Blender 低模挤出路线（A1 原型 → A2 环切打磨，用户最期待的一路）

`workbench/body-gt/x3_lanes_ab.py::build_lane_a`，真实 bmesh 操作等价于 Blender 按键序列，`ops_log` 记录「人类操作意图 / 按键 / bmesh 实现」：

1. `Add Plane; Ctrl+R ×9; G/S 顶点` → **40 射线**脚底轮廓（实测袜子脚底云 + 3 mm 楦余量）`plane->loop-cut->outline(40 rays)`
2. `E Z 0.05; S 0.95` → 侧壁挤出 50 mm 并收 5% `extrude sidewall`
3. `X face; Grid Fill; G Z 比例编辑` → 删顶面、**8 圈同心环**补面 + 按**实测脚背/鞋头剖面 +10 mm 余量**抬成穹顶 `fill top + dome by profile`
4. 选踝椭圆区域面删除 → 真实踝口（删 23 面，开孔边界更接近椭圆）`delete ankle faces`
5. `Ctrl+B 0.004, 2 segments` → 踝口支撑环 `support loop at ankle`
6. `E Z 多步 + 每环 S` → 从踝口边界环渐变挤出到 5 个 40 点实测小腿环（环向对齐避免扭转接缝）`extrude shaft up from ankle opening`
7. `E Z -0.015; F cap` → 底环下挤出 15 mm 鞋底侧壁 + 底盖 `extrude sole down + cap`
8. 修改器：Solidify 2 mm（内衬）+ Bevel 1.5 mm（40°）+ Subsurf 2（Blender 原生能力，不新增动词）

**A1 → A2 打磨（同一脚本内两次实测）**：A1（24 射线 / 5 环穹顶 / +5 mm / 12 边踝口，226 v）静止袜穿出 160 点、最大 9.11 mm；A2 把轮廓加到 40 射线、穹顶 8 环并加 10 mm 余量、开孔 23 面、环向对齐后，静止 **119 点 / 最大 0.98 mm**（中位间隙 8.28 mm）、D4 姿态 **119 点 / 1.03 mm**，面数 11k→20.6k，仍 1 个连通件、非流形 0、体积 431.5 cm³。**这验证了用户判断**：不换算法，只在人类操作语义上「加环切 + 支撑环 + 余量」，A 路就能把贴合提高到与 B 同量级（B 113 点 / 1.00 mm），而面数是 B 的 **1/5.2**（20.6k vs 108k）。

**评价**：A 路证明了「AI 用人类通用操作序列（轮廓→挤出→开孔→支撑环→挤出筒→细分）能做出结构正确的靴子」。A2 后造型明显更像靴（圆润脚背、连续踝前过渡），但仍非成熟二次元皮靴：靴后仍有浅纵棱（环桥接接缝）、鞋头偏方、缺后跟块与鞋面分片/纹理，动态姿态脚背仍有小块袜透出（1 mm 量级）。下一步是补后跟块挤出、鞋头局部收窄、以及鞋面分区（材质按面心参数）。

### B：修正 X2 参数化路线

`build_lane_b()` 针对用户审查 X2 的三个问题逐条修：

| X2 问题 | X3 B 的修法 | 证据 |
| --- | --- | --- |
| 材质分区按面序号假设（`fi < nseg or fi >= len(F)-nseg`）→ 后跟带错配 | 按**面心沿楦轴参数 t** 分配：t>0.80 鞋头深色、t<0.12 后跟深色、其余皮革；Solidify `material_offset=1` 给内衬 | `x2_bugs_fixed[0]`；`x3_sheet_34_x2_A_B_C` 第 3 图可见鞋头/后跟色块边界与楦轴对齐 |
| 鞋面是封闭鞋楦实体 + 靴筒另生成 | 鞋楦/放样只作参考体：删踝椭圆上方 **123** 面留**真鞋腔**，再用同一个 `extrude_shaft` 从踝口连续渐变到实测小腿环；外底 15 mm / 后跟块 +8 mm（t<0.27）/ 沿条 / 靴口（r 6.5 mm 扫掠）为独立部件后 join | `corrections.ankle_hole_faces_deleted=123`；`x3_B_boot_section_with_sock.webp` 剖面可见袜脚在腔内、棕色内衬、独立鞋底/后跟 |
| `LAND`/`P` 手工填写，非人体驱动 | `measure_foot(sockR 外壁)` 实测脚长/前掌宽/中心线/脚背-鞋头剖面/踝椭圆/小腿 5 环 → `last_from_measure` 只保留美术余量为常数；改人体点云即联动楦与靴筒 | `measured_foot` 实测脚长 258.4 mm → 楦长 274.4 mm；`top_measured` 取自实测剖面 |

**评价**：B 的间隙读数最干净（静止 113 点 / 最大 1.0 mm，中位 4.0 mm；D4 姿态 108 点 / 1.0 mm），说明「鞋楦参考体 + 真鞋腔 + 连续过渡」口径下参数化可以做到很贴合。但（1）Subsurf 2 后 10.8 万面、9 连通件，对实时/课程资产偏重；（2）几何仍是「超椭圆放样 + 扫掠圆环」，靴筒笔直、缺二次元皮靴的踝口收腰与鞋面造型，离美术质量有本质距离。

### C：成熟美术资产参考路线

- 提取：本机 Blender 5.2 的 VRM add-on（`~/.config/blender/5.2/extensions/user_default/vrm`）未启用，`bpy.ops.import_scene.vrm` 不可用 → 改用 lochara 已生成的 CC0 GLB `r2-vroid-cc0.raw.glb`（`bpy.ops.import_scene.gltf`），按材质槽 `F00_002_01_Shoes_01_CLOTH`（slot 2，724 面）拆出两只鞋 → `out/e6/x3/C/c_shoes.blend`（保留 `UVMap` 图层、原贴图材质、156 个顶点组）。
- 结构：每只 = 主鞋壳 176 v + 独立鞋底/厚底 42 v + 后跟/饰件 20 v = 238 v；全三角（四边面 0）、开放壳（边界边 216、非流形 0）→ **单面壳，无建模内衬/鞋腔面**，无四边面边流；权重直方 {1 骨:172, 2 骨:278, 3 骨:26}，影响骨 `LeftFoot/RightFoot/LeftLeg/RightLeg/J_Sec_L_LowerLeg`。
- 视觉：`x3_c_shoe_34_textured.webp` 用原贴图渲染即呈现完整二次元短靴——踝口滚边、侧面双道滚条、鞋面分缝线、足弓内凹的厚底、鞋头与后跟分色。这是三路中唯一「看起来像成品商品」的。
- **可复用判断（按用户口径：仅当成熟资产明显优于自研时分析优势并考虑复用）**：美术观感 C ≫ A/B；但 C 是 14 岁体型 VRoid 的**静态三角低模**（鞋长 167.4 mm vs E6 脚 258.4 mm、无四边面边流、无内腔、开放壳），不能直接当 E6 的动态靴子穿——直接复用需要缩放 + 重拓扑 + 补内衬/鞋腔 + 重绑权重，工作量和从 A 路线继续打磨不是同一类；它最大的价值是**裁判与造型字典**（哪些线条/分区/比例让「靴子」好看），而不是即插即用资产。C 的鞋底/饰件分件组织也印证了 B 的「分件后 join」结构。

## 4. 对 X3 三问的结论

1. **哪一路最接近「成熟二次元角色皮靴」？** 外观 C 最成熟；A/B 都还是「结构正确、造型粗糙」的实验原型。A2 打磨后 A 在贴合（119/3696、1.03 mm）与 B（108/3696、1.00 mm）同量级的前提下，面数只有 B 的 1/5.2、单连通件、操作链可解释，**当前综合最优且最值得继续投入**。
2. **AI 该学的建模知识是什么？** A 路验证的通用操作链（轮廓→挤出→开孔→支撑环→渐变挤出→细分）与 `extrude_shaft`（环间桥接渐变）是通用几何能力；`last_from_measure` 属鞋靴领域知识；`sweep_rim`/靴口滚边是沿路径扫掠的特例，不独立成动词。B 的「鞋楦只作参考体、最终鞋面=开孔的放样壳 + 连续过渡」是鞋靴专用结构语义；材质按面心参数 t 分区是通用区域选择（`panel_by_param`）。
3. **是否直接复用 C？** 不作为 E6 的动态靴子直接复用（尺度/拓扑/内衬/权重均不匹配）；可作为后续美术评审的参照资产（独立导入，不进入统一角色）。

## 5. 动态测试（A/B，D4 单帧）

- 绑定：`bind_to_sock()` KDTree 最近袜外壁顶点复制 top-8 权重 + Armature DQS；`x3_ab_posed.blend` 内含人体 + 袜 + 靴（A/B）+ 骨架，可直接在 Blender 打开拖时间轴/摆姿态。
- 结果：A 姿态袜穿出 148/3696 点、最大 9.12 mm（脚背穹顶可见白袜透出）；B 108/3696、最大 1.00 mm（`x3_sheet_posed_A_B.webp` 脚背仍有小块透出）。两者踝屈 20° 时鞋面**没有**被 Shrinkwrap 拉走（保持靴自身造型），但脚背贴合区仍需加余量/纠正权重或补偿形态才能量产。

## 6. 未解决与下一步

- **A 路已做 A2 环切打磨**（40 射线 / 8 环穹顶 +10 mm / 23 面踝口 / 环向对齐）：最大穿入 9.11 → 0.98 mm。后续：鞋底加后跟块与足弓轮廓的分段挤出、鞋头局部收窄、鞋面分区（按面心参数给材质）、消除靴后纵棱；目标沉淀为可教学的按键序列课程。
- B 路保持冻结为参数化对照，不再投入美术打磨；若要减面，Subsurf 2→1 或只对靴筒/鞋面局部细分。
- 本轮只建了**右靴**（A/B），左靴镜像未做；C 未绑 E6；姿态只测 D4 单帧而非步态循环；未做 UV 展开（A/B 黏土材质无纹理）。
- `tests/test_x3_evidence.py` 只守数据不变量与产物存在性；真实几何质量（鞋腔、法线、分区）仍以实际网格探针/剖面图为准，未把统计当作美术验收。

## 7. 复现

```bash
cd /home/user/motion-studio-body-review
# A/B：构建 + 报告 + 静态/线框/剖面 + D4 绑定姿态（约 3.5 min，-t 4）
/home/user/blender-5.2.5-linux-x64/blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P workbench/body-gt/x3_lanes_ab.py -- \
  --npz workbench/body-gt/out/e6/char/e6_character.npz --out workbench/body-gt/out/e6/x3 --render
# C：从 CC0 GLB 提取鞋靴（VRM 扩展不可用时走 gltf）：GLB → vrm_e.blend → 按材质槽拆鞋
/home/user/blender-5.2.5-linux-x64/blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P workbench/body-gt/x3_lane_c_import.py
/home/user/blender-5.2.5-linux-x64/blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P workbench/body-gt/x3_lane_c_asset.py
# C：渲染（黏土三视图/线框/剖面/原贴图）
/home/user/blender-5.2.5-linux-x64/blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P workbench/body-gt/x3_lane_c_render.py -- \
  --blend workbench/body-gt/out/e6/x3/C/c_shoes.blend --out workbench/body-gt/out/e6/x3/C
# 证据打包（webp + 拼版 + 合并报告）
python3 workbench/body-gt/x3_pack_evidence.py
python3 -m unittest tests.test_x3_evidence -v
```

## 8. 交付物

| 文件 | 内容 |
| --- | --- |
| `workbench/body-gt/out/e6/x3/x3_ab_static.blend` | A/B 静止靴 + 袜参考 + 灯光相机 |
| `workbench/body-gt/out/e6/x3/x3_ab_posed.blend` | A/B + 人体骨架 D4 姿态（可拖动验证） |
| `workbench/body-gt/out/e6/x3/C/c_shoes.blend` | C 成熟资产（原 UV/贴图/顶点组） |
| `docs/media/evidence/body-gt/e6/x3/x3_sheet_34_x2_A_B_C.webp` | X2 冻结 / A / B / C 3/4 并排 |
| `…/x3_sheet_34_A_B_Ctex.webp` | A / B / C 原贴图 3/4 |
| `…/x3_sheet_side_A_B_C.webp`、`x3_sheet_wire_A_B_C.webp`、`x3_sheet_section_A_B_C.webp` | 侧视 / 线框 / 鞋腔剖面 |
| `…/x3_sheet_posed_A_B.webp` | A/B D4 穿戴动态（正面 + 侧面） |
| `…/x3_A_boot_*.webp`、`x3_B_boot_*.webp`、`x3_c_shoe_*.webp` | 各路单图（34/side/front/wire/section/section_with_sock/posed） |
| `…/x3_boot_lanes_report.json` | 合并数据（实测脚、楦参数、A ops_log、B 修正与间隙、C 资产统计） |