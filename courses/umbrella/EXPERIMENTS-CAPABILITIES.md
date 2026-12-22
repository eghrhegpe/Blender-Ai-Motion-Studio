# 三路引擎能力实验（重复变换 · 共享网格 · 结构选择）

> 状态：实验记录。六门隐藏实验课均通过 `studio.py check/preview`、真实 Blender 验收
> `tests/test_capability_runtime.py` 与三门代表课的独立原生重放。下方定量表由
> `courses/umbrella/tools/capability_compare.py` 从课程源与 preview 产物实时统计，不手填。

## 一、实验清单

| 路线 | 课程 id | 验证能力 | 课程定位 |
| --- | --- | --- | --- |
| A1 | `fan-radial-array` | `ARRAY RADIAL Z 6 60`（空物体 Object Offset） | 隐藏实验（`furniture`） |
| A2 | `spiral-stair` | `ARRAY SPIRAL Z 12 30 0.2`（旋转 + 升高） | 隐藏实验（`furniture`） |
| A3 | `round-railing` | 径向阵列 + 圆环扶手 | 隐藏实验（`furniture`） |
| B1 | `fan-shared-edit` | 关联复制 6 片后进入编辑模式改共享网格 | 隐藏实验（`furniture`） |
| B2 | `louver-shared-edit` | 12 片百叶共享网格一次改宽 | 隐藏实验（`daily`） |
| C1 | `umbrella-structural` | `LOOP where boundary-top/bottom`、`CHECKER 4`、`EDGE where open-chains every:4` | 隐藏实验（`daily`） |

新增语法/字段（完整文案见 `docs/COMMAND-QUICKREF.md` 与 `engine/command_catalog.py`）：

- `ARRAY RADIAL <轴> <数量> <每级角>`、`ARRAY SPIRAL <轴> <数量> <每级角> <每级升高>`：
  保留 Blender 原生 `ARRAY` 修改器 + `use_object_offset` 空物体，不是烘焙复制。
- `where`: `boundary-top` / `boundary-bottom` / `boundary-all` / `open-chains`（`EDGE`/`LOOP`，与 `near` 互斥），
  `every: N` 仅用于 `open-chains`，按极角每 N 条开放边环链取 1 条。
- `CHECKER N`（N=2..12，默认 2）统一“按极角排序后每 N 点留 1 点”，`expect.verts` 校验。
- `vertices`（`CIRC`/`CRAD`/`CYL`，3..256）：课程可直接声明边数。
- 共享网格：`TAB`/`SMOOTH`/`MAT`/`LINKMAT` 等编辑传播到所有引用同一 Mesh 的别名；快照里同
  `id(ob.data)` 的别名复用同一个 mesh key；多用户网格上的 `APPLY`/`MODAPPLY` 仍明确拒绝
  （`... is not available on a shared mesh; sharing only propagates mesh edits`）。

## 二、定量结果（preview 实测）

| 指标 | 基线 | 新能力 | 收益 |
| --- | ---: | ---: | --- |
| 风扇 6 片：步数 / 操作量 | `fan-linked` 33 / 115 | `fan-radial-array` 17 / 49 | −16 步（48.5%）/ −66（57.4%） |
| 螺旋楼梯 12 级：重复章节 | 逐件复制下界 ≥ 48 步 | 2 步（`ARRAY SPIRAL`） | 实测 16 步，至少省 32 步（66.7%） |
| 圆形栏杆 12 柱：重复章节 | 逐件复制下界 ≥ 45 步 | 2 步（`ARRAY RADIAL`） | 实测 13 步，至少省 32 步（71.1%） |
| 24 件重复规模外推 | 23 副本 × 3 步 = 69 步 | 重复章节固定 2 步 | −67 步（97.1%） |
| 风扇共享编辑：6 片同步 | 6×4 = 24 步 | 1 次编辑 4 步 | −20 步（83.3%） |
| 百叶共享编辑：12 片同步 | 12×4 = 48 步 | 1 次编辑 4 步 | −44 步（91.7%） |
| 雨伞结构选择：硬编码 `near` 数字 | 150 个 | 0 个（3 个拓扑选择器） | 总步数 61 → 60，操作量 179 → 179 |
| 雨伞参数变体通过率 | near 版 1/2（40 顶点变体 Hidden target） | 结构版 2/2（r=1.2、40 顶点） | +50 个百分点 |

补充证据：

- C1 结构版与原 `umbrella` 最终 4 个对象评估顶点一致（逐对象 Hausdorff < 1e-4）；
  r=1.2 变体边界 32/32、开放链 48/48；40 顶点变体边界 40/40、`CHECKER 4` 10 点、每 4 取 1 得 60 边。
- B 路 preview 实测：`fan-shared-edit` 最终 6 个扇叶别名共享 1 个 mesh key，宽 0.1600 → 0.1360 m；
  `louver-shared-edit` 最终 12 个百叶别名共享 1 个 mesh key，宽 1.2000 → 1.3200 m。
- 独立原生重放（`engine/native_replay.py` 生成的单文件）与导出产物比对：
  `fan-radial-array`、`fan-shared-edit`、`umbrella-structural` 修改器栈一致，逐对象 Hausdorff < 1e-4。

完整表格与 JSON：

```bash
python3 courses/umbrella/tools/capability_compare.py
python3 courses/umbrella/tools/capability_compare.py --json build/capability-report.json
```

## 三、复现方式

```bash
# 1) 静态检查 + 六门预览（产物在 build/<id>/preview/）
python3 studio.py check fan-radial-array spiral-stair round-railing fan-shared-edit louver-shared-edit umbrella-structural
for id in fan-radial-array spiral-stair round-railing fan-shared-edit louver-shared-edit umbrella-structural; do
  python3 studio.py preview "$id"
done

# 2) 真实 Blender 验收（A 路修改器/组件、B 路共享 key/同步宽度、C 路几何一致 + 两种变体 + 三门原生重放）
python3 -m pytest -q tests/test_capability_syntax.py
python3 tests/test_capability_runtime.py --blender /home/user/bin/blender

# 3) 定量对照
python3 courses/umbrella/tools/capability_compare.py

# 4) 共享网格/旧课程回归
python3 tests/test_chair_mirror.py --blender /home/user/bin/blender
```

重新生成六门实验课源（脚本会覆盖 `courses/<id>/<id>.json` 与 `catalog-entry.json`）：

```bash
python3 build/ability-experiments/make_courses.py
```

## 四、排查中修掉的真实缺陷

- **极角周期相位漂移**：`open-chains` 与 `CHECKER` 按 `atan2(y-cy, x-cx)` 排序时，圆环上 ±180° 顶点
  的 `y` 浮点噪声约 `1e-8`，跨过 `±π` 会让排序起点在 0° 与 11.25° 之间漂移，导致每 4 选 1 落到错误伞骨列。
  修复为统一 `polar_angle()`：把 `-π+ε`（ε<1e-3 rad）吸附到 `+π`，连续三次裸导出与 preview 均稳定
  选中 11.25°+45k 的 8 根伞骨。
- **CRAD 重建圆环**：`CRAD` 预设会重新创建圆环并用默认 32 顶点；要用 `vertices` 扩边必须同时在
  `CIRC` 与 `CRAD` 上声明（测试变体已按此设置）。
- **共享快照重复行**：旧导出会给每个关联副本各生成一份 `Cube-N`/`Cube-N-copy`，现在共享 mesh
  只保留一行 key，避免“同一 Mesh 在快照里出现多份”。

## 五、已知边界与未解决风险

- `ARRAY RADIAL/SPIRAL` 目前只支持绕单一世界轴 + 单一平移升高；未支持 Object Offset 链、非均匀
  角度/缩放渐变或任意空物体旋转。螺旋轴心空物体在快照中是辅助对象，不在最终 `stacks.json` 的网格栈里。
- `open-chains` 要求四边形网格且分叉即报错，非四边面/非流形结构不适用；`boundary-top/bottom`
  在最高/最低环 Z 值并列时要求改用 `near` 消歧。
- 结构选择器目前不提供“按上一步生成结果/按连通关系”等更通用的语义来源；`where` 仍是枚举。
- `near` 会归一化包围盒，因此对纯尺度变体不敏感（near 版 r=1.2 也能通过）；它的真实脆弱点在布线/
  密度变化（40 顶点变体 Hidden target）。
- 原生重放只对三门代表课做了自动比对，其余三门已跑 preview + 运行时测试但未逐门做重放比对。