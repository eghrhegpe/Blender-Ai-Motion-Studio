# 三路建模实验记录（袜子 · 靴子 · 人体衍生探针）

> 后续（2026-12-23）：A 路把课程优化为袜子 59 步 / 靴子 117 步，见 [ROUTE-OPT.md](ROUTE-OPT.md)；B 路真实人体鞋楦见 [BODY-FOOT-LAST-EXPERIMENT.md](../../docs/archive/body-line/BODY-FOOT-LAST-EXPERIMENT.md)；C 路可靠性见 [SOCKBOOT-RELIABILITY.md](../../docs/SOCKBOOT-RELIABILITY.md)。本文件保留 f0d2dcd 基线口径的旧数字。


> 状态：实验记录。两门隐藏实验课已通过 `studio.py check`、`studio.py preview`、Blender 原生重放与五视角截图；
> 路线 C 为**引擎外** Blender 探针，不对应课程 JSON。定量表由 `courses/sock-loop/tools/compare_routes.py`
> 从课程 JSON 与 `build/probe/` 探针产物实测生成，不手填。
> 三路共用同一腿脚尺寸基准：`courses/sock-loop/baseline.json`（右腿中心 x=0.085、踝心 y=0.022、踝高 z=0.078、脚长 0.220 m）。

| 路线 | 产物 | 定位 | 建模方法 |
| --- | --- | --- | --- |
| A 袜子 | `courses/sock-loop/`（隐藏课，7 章 74 步） | 教学主线候选：连续边环、脚踝 90° 转折 | 16 点圆环 → 逐圈 `E Z`/`E Y` + `S X/Y` 塑小腿与脚背 → 两个 45° 环绕 `R X -45` 转折 → 趾根/趾尖收口 → `LOOP boundary` + `FILL` 封趾 → `MIRROR 0.001` → `SU B 1` → `SMOOTH` → `SOLID 0.002 0` → 2 材质槽（棉袜/袜口） |
| B 靴子 | `courses/boot-sole/`（隐藏课，6 章 142 步） | 硬表面→鞋类分件结构 | 鞋底轮廓环（16 点、逐环 `S X` 改半宽、后跟 5 点抬成楔形）→ `E Z` 拉侧壁 + `FILL` 干湿封顶 → `I` 内插台阶 → 复制顶面边环 `DUPE`/`SEP` 成 `Boot_Upper` → 逐圈挤出鞋面/靴筒（9 个截面，含踝褶、翻边放量）→ `MIRROR`/`SUB 1`/`SMOOTH`/`SOLID 0.003 0` → 独立 `Boot_Heel` 倒角、外底 `BEVEL`、金属 `Boot_Buckle` → 3 材质槽（皮革/橡胶/金属） |
| C 人体衍生 | `courses/sock-loop/tools/route_c_probe.py`（引擎外探针） | 可行性/能力缺口探针 | 由 A 的袜筒放样面内缩 1.5 mm + 封顶 + 向上延伸 + `SUBSURF 1` 造出“人体腿面” → 复制 z∈(0.005, 0.400] 的 **848 个面** 为独立袜壳 → 沿顶点法线整体外偏 1.5 mm（Alt+S 等价）→ 对 A/C 两片袜面做脚踝弯曲穿模对照 |

## 复现方式

```bash
# 0) 生成器（改尺寸/步骤后重新出课）
python3 courses/sock-loop/tools/gen_sock.py
python3 courses/boot-sole/tools/gen_boot.py

# 1) 静态校验 + 预览导出（Blender 子进程，约 5–15 s 一门）
python3 studio.py check sock-loop
python3 studio.py check boot-sole
python3 studio.py preview sock-loop
python3 studio.py preview boot-sole

# 2) 网格质量探针（非流形 / 边界 / 退化面 / 修改器后自相交）
blender -b build/sock-loop/preview/output/sock-loop/model.blend --python courses/sock-loop/tools/mesh_quality_probe.py -- build/probe/quality-sock-loop.json
blender -b build/boot-sole/preview/output/boot-sole/model.blend --python courses/sock-loop/tools/mesh_quality_probe.py -- build/probe/quality-boot-sole.json

# 3) 路线 C 探针（腿面 + 袜壳 + 脚踝弯曲 0°/±15°/±30°）
blender -b build/sock-loop/preview/output/sock-loop/model.blend --python courses/sock-loop/tools/route_c_probe.py -- build/probe

# 4) 三路定量对照
python3 courses/sock-loop/tools/compare_routes.py --json build/sock-boots-compare.json

# 5) Blender 原生重放（不经过 export.py，逐键脚本直接重建）+ 五视角截图
python3 engine/native_replay.py courses/sock-loop/sock-loop.json --out build/sock-loop-replay.py
blender -b --factory-startup --python-exit-code 1 --python build/sock-loop-replay.py -- --output build/sock-loop-native
python3 engine/native_replay.py courses/boot-sole/boot-sole.json --out build/boot-sole-replay.py
blender -b --factory-startup --python-exit-code 1 --python build/boot-sole-replay.py -- --output build/boot-sole-native
blender -b --factory-startup --python scripts/form_shots.py -- build/form-shots-sock-native build/sock-loop-native/model.blend
blender -b --factory-startup --python scripts/form_shots.py -- build/form-shots-boot-native build/boot-sole-native/model.blend
```

## 三路定量对照（由 compare_routes.py 生成）

| 指标 | A 袜子 `sock-loop` | B 靴子 `boot-sole` | C 人体衍生 `route-c-probe` |
| --- | ---: | ---: | ---: |
| 运行方式 | 课程 JSON 原生重放 | 课程 JSON 原生重放 | 引擎外 Blender 探针 |
| 章节 / 步数 | 7 / 74 | 6 / 142 | —（脚本 1 步：复制 1 次 + 法线偏移 1 次） |
| 数值输入字符 | 321 | 348 | — |
| 操作量（步数+数值字符） | 395 | 490 | — |
| 物体数 | 1 | 4 | 2（腿 + 袜壳） |
| 基础网格 顶点 / 面 | 224 / 209 | 456 / 426 | 865 / 848 |
| ├ 四边面 / n-gon | 208 / 1 | 416 / 2 | 848 / 0 |
| 修改器后三角面 | 6,912 | 7,180 | 1,696（仅 1 级细分，未实体化） |
| 非流形边 | 0 | 0 | 0 |
| 开口边界边 | 16（袜口） | 32 | 32（袜口 + 脚底切口） |
| 退化面 | 0 | 0 | 0 |
| 自相交（修改器后） | 0 | 0 | 需实体化后再测 |
| 修改器栈 | MIRROR / SUBSURF / SOLIDIFY | MIRROR / SUBSURF / SOLIDIFY | 无（探针中直接偏移，课程里需再 SOLID） |
| 材质槽 | 2：M_Sock_Cotton, M_Sock_Cuff | 3：M_Boot_Leather, M_Boot_Sole, M_Boot_Buckle | 无 |

### 脚踝弯曲测试

把 z<0.078 的顶点绕踝轴 `(0.085, 0.022, 0.078)` 绕 X 旋转（负角 = 脚尖上抬），统计袜面顶点到腿面的有符号距离（负 = 穿入腿内）：

| 角度 | A 袜子 穿入顶点 / 最深 (mm) | C 袜壳 穿入顶点 / 最深 (mm) |
| ---: | ---: | ---: |
| +0° | 32 / 0.25 | 0 / 0.00 |
| +15° | 32 / 0.25 | 0 / 0.00 |
| -15° | 41 / 1.06 | 5 / 0.97 |
| +30° | 32 / 0.25 | 0 / 0.00 |
| -30° | 54 / 2.36 | 12 / 1.48 |

> A 袜子是 2 层壳（SUBSURF + SOLIDIFY 0.002 m），内壁距腿面只有约 0.5 mm，静止时就有 32 个内壁顶点在 0.25 mm 量级擦入；
> C 袜壳是单层、沿腿面法线整体外偏 1.5 mm（贴合误差 1.47–1.50 mm），静止与 +15°/+30° 均 0 穿入。
> 两条路线在 −15°/−30° 都会在踝前褶皱处穿入 1–2.4 mm：硬铰链旋转 + 无权重/矫正变形时，1.5 mm 放量不够抵消折痕挤压。
> 结论：脚踝弯曲指标目前只能作为**拓扑/放量体检**，要真正达标需要骨架权重或关节处额外截面（引擎暂无）。

## 设计验收指标对照（用户方案第六节）

| 指标 | 方案目标 | 实测 | 结果 |
| --- | --- | --- | --- |
| 基础袜子面数 | 200–500 四边面 | 209 面（208 四边 + 1 趾尖 n-gon；2 层前单层） | 达标（趾端为 16 边 n-gon，非四边） |
| 基础单只靴子面数 | 400–1,000 面 | 426 面（416 四边 + 2 n-gon，4 个物体合计） | 达标 |
| 非预期非流形边 | 0 | A 0 / B 0 / C 0 | 达标 |
| 退化面 | 0 | A 0 / B 0 / C 0 | 达标 |
| 法线错误 | 0 | 由 geometry OK 的定向检查把关；A/B 均通过 | 达标 |
| 脚踝弯曲 0°/±15°/±30° | 不穿模 | 见上表：A −15° 1.06 mm、−30° 2.36 mm；C −15° 0.97 mm、−30° 1.48 mm | **未完全达标**（无权重，见上） |
| UV | 无非预期重叠、无翻面 | 引擎无 UV 展开动词，未测 | 未验证 |
| Blender 原生重放 | 通过 | A、B 均 EXIT 0；原生与 preview 的质量探针 JSON 完全一致 | 达标 |
| 教学真实性（无隐藏几何替换） | 无替换 | 全程课程动词生成；C 为明确标注的引擎外探针 | 达标 |
| 五视角截图 | 正视/侧视/顶视/45°/背 45° | `build/form-shots-sock-native/`、`build/form-shots-boot-native/` | 达标 |

## 引擎能力核对与本次改动

核对 68 个课程动词后确认的**缺口**（路线 C 依赖、本次未实现）：

- 无外部网格/人体导入：课程首步必须是 `ADD/CYL/TOR/CIRC`，无法从已建人体腿脚出发；
- `FACE/EDGE/VERT` 只支持法线方向 + 归一化 `near` 点选，没有区域框选，无法一次选中 848 个脚腿面；
- 无 Alt+S 沿局部法线偏移（只有比例编辑 `PG/PS/SOFT`、球形化 `TS`、`SOLIDIFY`）；
- 无顶点权重/骨架/绑定，路线 C 的“权重继承、蒙皮变形”无法在课程内验证（探针只能验证几何贴合）。

已落地的最小引擎改动（为袜子/靴子两门课的 16 点圆环服务）：

- `engine/export.py`：`CIRC` / `CRAD` 不再硬编码 `vertices=32`，改用步骤的 `segments`；
- `engine/scene.py`：`CRAD` 重建圆环时，`vertices` 缺省继承前一步 `CIRC`（显式写 `vertices` 可覆盖），避免「CIRC 16 点 → CRAD 悄悄变回 32 点」；
- `engine/command_catalog.py` 同步 `CIRC`/`CRAD` 的默认与要点文案；
- 回归测试：`tests/test_circle_vertices.py`（`# test-suite: blender order=28`）覆盖 `CIRC vertices 16/24/缺省 32`、裸 `CRAD` 继承、`CRAD vertices` 覆盖。

## 路线结论（供正式课取舍）

- **A 袜子适合做正式基础课**：74 步、395 操作量，单一物体、单一连续边环，把「截面转向」讲得最直观；代价是脚踝段每圈都要手工调 `G Y`/`R X`，且趾尖是 n-gon。
- **B 靴子适合做分件进阶课**：142 步偏长，硬表面轮廓（鞋底）+ 软结构（靴筒）+ 独立硬零件（跟/扣）的组合最接近商业角色鞋做法；可拆成“鞋底+鞋面”与“靴筒+配件”两课降低单课体量。
- **C 不具备做课条件**：几何贴合最好（静止 0 穿入、贴合误差 ±0.03 mm），但完全依赖引擎缺失的 4 项能力；在补齐“导入 + 区域框选 + 法线偏移”之前，只作为角色绑定阶段的真实生产路线说明。
- 待对齐：`baseline.json` 中 `boot.heel_block_height` 0.022 / `shaft_top_z_short` 0.200 是初期预算，实测成品跟块高 0.038、靴筒顶 z≈0.220（为盖过基准袜面放量并托住楔形鞋底后跟），正式发布前统一基准或改写说明。