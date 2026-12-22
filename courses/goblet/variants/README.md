# 高脚花器参数化目标实验（FILL 路线）

[项目首页](../../../README.md) · [文档索引](../../../docs/INDEX.md) · [高脚花器正式版](../README.md)

> 研究资料 / 目标驱动规划实验，不属于 35 步主课程，也不进入 `studio.py build goblet` 成片。
> 本页回答：蝴蝶结那套「目标声明 → 规划器 → 冻结契约」能不能复用到器皿上。

## 结论

能。把高脚花器的 13 个控制环写成 `(radius, z)` 剖面目标后，规划器推导出全部 35 步，与正式
`courses/goblet/goblet.json` **逐字段相等**（命令、标题、`near` 锚点、章节 `expect`、射线契约全部一致）；
换一份矮腹比例目标可在真实 Blender 5.2.5 里导出并通过 `engine/check.py`（35 步 / 205 暂停点），
3 个语义反例全部被冻结契约拦下。

## 文件清单

| 文件 | 角色 |
| --- | --- |
| `plan_vessel.py` | 规划器：读取目标 + 冻结契约，推导每一条 `S` / `G Z` / `E Z` / `S XY` / `SUB` / `SOLID` / `SMOOTH` 指令、底环 `LOOP` 的 `near` 锚点、控制网格章节 `expect` |
| `vessel_target.json` | 基准目标：正式高脚花器的 13 环剖面与章节文案（不含任何 `cmd` / `steps` / `near` / `expect`） |
| `vessel_target_squat.json` | 变体目标：矮腹高脚花器，13 环比例整体改写，同一套章节骨架 |
| `vessel_contracts.json` | 冻结契约：`fill` / `finish` 两章的射线命中距离、修改器栈与评估后包围盒，按目标 `name` 索引 |
| `goblet_parametric.json` | 基准目标生成物，与正式 `courses/goblet/goblet.json` 字段相等 |
| `goblet_squat.json` | 变体目标生成物，35 步 / 205 暂停点 |
| `measure_contracts.py` | 一次性测量脚本：真实导出后量 `fill` / `finish` 的评估级数值，人工复核后写入 `vessel_contracts.json`；测试不调用它反写契约 |

## 规划器推导了什么

1. **指令与魔法数**：`S XY` 因子由目标剖面相邻环半径相除得到并四舍五入到 3 位（`1.30` 保留两位），
   与正式课程手写的 `0.945 / 0.712 / 0.257 / 0.895 / 1.353 / 1.217 / 2.857 / 1.30 / 1.132 / 0.951 / 0.898 / 1.036`
   逐条一致；`E Z` 由相邻环高度差得到。
2. **选择锚点**：填补章只有最底部一圈边界，`LOOP boundary` 的 `near` 由分段数直接推导为
   `[cos(π/32), sin(π/32), -1] = [0.9952, 0.098, -1]`，不再手写归一化坐标。
3. **控制网格契约**：前四章的 `size` / `center` 由「已落地环链」实时算出的最大半径与最高 z 推导
   （基准目标得到 `1.1 / 1.1 / 0.11`、`1.1 / 1.1 / 0.74`、`1.1786 / 1.1786 / 1.84` 等，与正式课程一致）。
4. **评估级契约冻结**：细分 + 实体化后的包围盒、修改器栈与射线命中距离依赖 Blender 求值，不由规划器推导，
   由 `measure_contracts.py` 实测一次后人工冻结进 `vessel_contracts.json`。
5. **目标校验**：目标里出现 `cmd` / `steps` / `near` / `expect`、环半径非正、环高度不递增、未知章节类型、
   缺少冻结契约，规划器都直接拒绝。

## 实测结果

| 检查 | 结果 |
| --- | --- |
| 基准目标重建 vs 正式 `goblet.json` | `plan(base) == formal` 逐字段相等，35 步 |
| 基准生成物提交文件 | `plan(base) == goblet_parametric.json` |
| 变体目标真实 Blender 导出 + `engine/check.py` | `35 steps; 205 pause points; geometry OK` |
| 变体冻结值（实测一次） | 控制网格底封后：上→底 1.9 m、下→底 0.32 m、z=1.10 径向 0.5295 m；成品：size `[1.0656, 1.0656, 1.5792]`，center `[0, 0, 0.7904]`，杯壁 ±X 射线 `[0.5105, 0.5308]` |
| 反例 `belly_shrunk`（`S XY 1.104 → 0.95`） | 被 Chapter 3 `size [1.0, 1.0, 1.56] != [1.0591, 1.0591, 1.56]` 拦下 |
| 反例 `no_fill`（删掉 `FILL`） | 被 Chapter 4 射线 `hits [] != [1.9]` 拦下 |
| 反例 `wall_too_thick`（`SOLID 0.05 -1`） | 被 Chapter 5 `size [1.1253, 1.1253, 1.6092] != [1.0656, 1.0656, 1.5792]` 拦下 |
| 端到端门禁耗时 | 约 26 s（1 次通过导出 + 检查，3 次反例导出 + 检查） |

## 复现方式

在仓库根目录（需要 Python 3.12 + numpy + Blender 5.2；本机默认能定位到 Blender）：

```sh
# 1) 重新生成两份课程（基准与变体，各 35 步）
python3 courses/goblet/variants/plan_vessel.py \
  --target courses/goblet/variants/vessel_target.json \
  --contracts courses/goblet/variants/vessel_contracts.json \
  --out courses/goblet/variants/goblet_parametric.json
python3 courses/goblet/variants/plan_vessel.py \
  --target courses/goblet/variants/vessel_target_squat.json \
  --contracts courses/goblet/variants/vessel_contracts.json \
  --out courses/goblet/variants/goblet_squat.json

# 2) 一键验收（纯 Python 规划器断言 + 变体真实 Blender 导出 + 3 个反例）
python3 tests/test_goblet_parametric.py

# 3) 只跑不需要 Blender 的规划器部分
python3 tests/test_goblet_parametric.py --no-blender

# 4) 改了目标比例后，如何冻结新的评估级契约（只做一次，人工复核数字）
mkdir -p /tmp/goblet-variant && cp courses/goblet/variants/goblet_squat.json /tmp/goblet-variant/
/home/user/bin/blender -b --factory-startup -t 2 --python-exit-code 1 \
  --python engine/export.py -- /tmp/goblet-variant/goblet_squat.json
python3 courses/goblet/variants/measure_contracts.py \
  --target courses/goblet/variants/vessel_target_squat.json \
  --lesson /tmp/goblet-variant/goblet_squat.json
# 把输出的 goblet_squat 块写回 vessel_contracts.json，再重新生成课程并跑第 2 步
```

## 未解决风险

1. **只覆盖 FILL 路线**：`CYL → CUT → FACE → I → E` 的 cavity 路线仍由
   `courses/goblet_cavity/variants/make_variants.py` 的专用函数生成，尚未统一到 `plan_vessel.py`。
2. **评估级契约依赖一次真实导出**：新目标第一次仍需导出测量后冻结；测试不会从导出反写契约，避免「自证」。
3. **口沿与收颈形状是契约盲区**：变体的第 3 章 `expect` 只有包围盒与对称性，第 4 章射线只打底部与杯腹；
   只改杯口/杯颈半径（不影响最大半径）不会被这份契约拦住——与正式高脚花器需要判断卡补盲区的原因相同，
   该判断卡目前只挂在 `courses/goblet/goblet.json`。
4. **`near` 仍是坐标锚点**：底环 `near` 已由分段数推导，但其它课程的手写 `near` 尚未换成语义选择器。
5. **单一变体样本**：矮腹目标只验证了「比例改写」这一种目标变化；尚未覆盖腔体路线、非圆截面或带把手器型。