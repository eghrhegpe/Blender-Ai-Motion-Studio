# Blender 建模速查

在仓库根目录用 Blender Python 运行。工作台新资产约定 Z 向上、长度用米，`_mm` 用毫米，`_deg` 用度。先选择可导入模块，再查作品里的局部做法。部分作品脚本在导入时就会清场、建模或渲染。

## 从两端点生成杆件，保留倒角和扫掠曲线

```python
from pathlib import Path
import sys
from mathutils import Vector
wb = Path.cwd() / "workbench"
sys.path[:0] = [str(wb / d) for d in ("", "modeling-knowledge", "curve-knowledge")]
import materials
import mk_lib as mk
import curve_lib as cv

parts = mk.ensure_collection("Example")
oak = materials.wood("Oak", axis="X")
plate = mk.prism_from_profile("Plate", mk.rounded_rect_profile(.12, .06, .008),
                              thickness=.006, collection=parts, material=oak)
mk.add_bevel(plate, width=.001, segments=3, apply=False)
metal = mk.make_material("Brass", (.62, .34, .12), metallic=.85)
a, b = Vector((-.05, 0, .03)), Vector((.05, 0, .04))
rod = mk.cylinder_between("Bar", center=(a+b)/2, axis=b-a, radius=.003,
                          length=(b-a).length, collection=parts, material=metal)
strap = cv.build_curve_sweep("Strap", parts, materials.fabric("Sage", (.2,.3,.2)),
    points=[(-.04,0,.05), (0,0,.09), (.04,0,.05)],
    width_mm=12, thickness_mm=2, profile="ribbon", route="curve")
print(mk.exact_intersections(plate, rod, limit=1))
```

## 公共入口

- [mk_lib.py](modeling-knowledge/mk_lib.py) 的 `cylinder_between` 需要中心、非零方向和全长。沿 X 变半径用 `tapered_tube_x`。圆角矩形每圈有 `4*(corner_n+1)` 点，`ring_prism_from_profiles` 要求内外轮廓等点数，按相同绕序和起点配对。`add_bevel` 和 `add_solidify` 默认应用修改器，需可编辑时传 `apply=False`。
- [materials.py](materials.py) 的 `wood` 顺物体局部 X/Y/Z 轴，`fabric` 用程序凹凸。基础色用 `mk.make_material`，同名会返回已有材质。
- [curve_lib.py](curve-knowledge/curve_lib.py) 的 `points` 是局部米制坐标，`radius_keys` 为倍率，`tilt_deg_keys` 为角度，均逐控制点对应。可传 `profile_object` 或改用 `route="gn"`。`profile_cyclic` 控制生成的截面，`cyclic` 控制路径；原生曲线路线默认开启端盖。更多用例见 [曲线资产](curve-knowledge/build_assets.py) 和 [几何资产](modeling-knowledge/build_assets.py)。
- 每次 `scene.frame_set(f)` 后可用 `mk.exact_intersections(a,b,limit=1)` 对求值后的世界空间三角面先查 BVH 再精检，读 `pairs_exact`。达到上限即截断；零命中不能排除完全包含或帧间碰撞。

## 作品中的局部做法
- [KAZE 自行车](city-bike/build.py) 用一个位移通道驱动车轮、曲柄和踏板。见[关联车轮](city-bike/wheels.py)及[滚动验收](city-bike/check.py)。
- [NAGI 耳机](headphones/model.py) 示范循环扫掠、共用可编辑截面和双侧伸缩。滑轨用空心环，装配时以 [ray_cast](headphones/build.py) 定位头垫下沿，见[行程检查](headphones/check.py)。

- [MORI 桌钟](desk-clock/model.py) 用同一组等点数圆角轮廓制作外壳和嵌框，表盘局部 XY 绕 X 转 90° 面向 −Y，三个指针绕世界 Y 轴线性转动。见[复用记录](desk-clock/README.md)。

- [书房](student-study-corner/build_scene.py) 的 `cube` 用完整尺寸和独立倒角宽度，`cylinder(name, a, b, r, material, coll, verts=32, r2=.021)` 的 `r2` 是终点半径。`curve` 用 POLY 路径和圆形倒角半径，`vessel` 绕 Z 旋转一列 (半径, 高度) 并封两端，内腔需让母线折回。
- [眼镜](glasses/build_glasses.py) 的 `pt`、`wire` 使用桥位相对毫米，`tube` 使用米。镜腿绕 Empty 局部 Z 旋转，挂接时用静止姿态逆矩阵保持位置。[铅笔盒](pencil-case/build.py) 的盒盖绕 X 旋转，原始坐标用毫米，书房装配只在根对象缩放一次 0.001。书房抽屉沿 Y 平移，只给父对象对应的单个分量打关键帧。
- 显式轮廓参考 [水槽](kitchen/build_scene.py) 的 `sink_asset`、[书包](randoseru/build_randoseru.py) 的 `make_shell`。铅笔盒局部 `loft` 的截面始终闭合，`closed=True` 连接首尾环，`False` 封两端，不能直接用于两端开放的水槽。

- [台灯装配](student-study-corner/build_scene.py) 的旋转副用固定轴架对齐局部 Z，三个 Empty 逐级继承，Limit Rotation 取 LOCAL。移动副用抽屉父对象的局部 Y 和 Limit Location。限位是造型范围，不能保证任意组合无碰撞。

## Arachne 显式环对账

从 BAMS 根目录运行 `node workbench/modeling-knowledge/probe_bridge.mjs /path/to/arachne/workbench/console`，需 Blender 4.3.2、Node 24 和 Arachne 的原始 WASM。实测本地归档 `98fadbc`（指定的 `c8a31c7` 原始文件访问返回 503）。探针从 .blend 读取修改器前的局部顶点，按各资产生成脚本的连续编号分环。NAGI 毫米乘 0.001，全部坐标按 (x,z,−y) 转入米制内核。

| 基础网格 | 环数 × 点数 | 首尾相接 | 原作封盖 | 对齐侧面 |
|---|---:|---|---|---:|
| 水槽 | 9 × 64 | 否 | 无，排水口开通 | 512 |
| 铅笔盒托盘 | 4 × 52 | 否 | 内外底 | 156 |
| 铅笔盒轴套 | 4 × 48 | 是 | 无 | 192 |
| 书包主体 | 4 × 24 | 否 | 内外底 | 72 |
| 曲木椅背 | 33 × 4 | 否 | 左右端 | 128 |

五例截面自身都闭合。沿用 `tests/mesh-open-edges.test.mjs` 的临时反向面策略，成对提供边界，调用 `public/uv-selection-geometry.mjs` 的 `planMeshFaces`（bridgeEdges、segments=1）。丢弃临时面后，50 段共 1060 个四边面与原作逐面核对通过，允许循环移位，禁止翻面和重复。仅核对逐带 UV 顶点覆盖，未验证全局接缝、材质、端盖生成或 GLB 回放。

**复用边界**　`mesh-loft.mjs` 的 sections 为 Z-up 毫米 [x,y,z,rx,ry]，position 用米。保留 Catmull-Rom、平行移动和扭转入口；显式环可先用已有桥接规划器，调用方明确截面闭合、首尾环相接、端盖三项。遇到对称错位要核对起点和绕序。若必须严格保持指定点对应，再考虑把 loft 已有的同索引连面阶段独立出来。现有 `mesh-assembly.mjs` 可处理父子、原点与变换，未验证关节限位。此次未改动 Arachne，未运行其完整测试套件。

## 三层橡皮擦复用实测

仓库根目录执行 `blender -b --factory-startup --python-exit-code 1 -P workbench/modeling-knowledge/compare_eraser.py`。脚本从书包、书房源码按函数名提取两个本地实现作基线，避免运行会清空场景的顶层逻辑。结果留在内存，后台退出时不保存。

50 × 21 × 12 mm，圆角 4 mm，分三层独立网格，共用材质和未应用的 0.25 mm 倒角。Blender 4.3.2 本机单次运行，各路线交替预热 3 次，记录 21 次中位数，含整件创建与视图层更新，不计启动、导入、材质准备、清理和验收。

| 路线 | 生成时间 | 每层构造函数体行数 | 最大同位置角法线差 |
|---|---:|---:|---:|
| 书包 rounded_rect + 书房 shell | 7.78 ms | 3 | 基准 |
| mk_lib 默认平滑 | 8.01 ms | 2 | 16.38° |
| mk_lib 关默认平滑，仅四边面平滑 | 8.25 ms | 5 | < 0.000002° |

三组求值后每层均为 224 顶点、198 面，顶点位置双向匹配误差小于 0.0001 mm。法线差衡量高光风险，未做渲染像素对比。旧轮廓 n=7 表示每角点数，公共轮廓 corner_n=6 表示每角分段数。直接复用可免搬运两个资产脚本内的 8 + 16 行函数（本实验动态加载，实际复制为零），仍需检查平滑策略。每层两次几何助手调用不变，行数和调用数只是操作成本代理，未测 AI token 或人工耗时。本样本未显示生成提速，不建议据此批量迁移。

## Arachne 原生薄壳与工程复开（2026-12-26）

官方 Linux 0.4.0 CI 构建（源提交 `fefa56c33d593cef0d112ed7af4baac38e156b97`，并非 v0.4.0 精确 tag）可解包运行 CLI 和同源 Rust paint-tools，见 [官方 CI](https://github.com/AvroraCL/arachne/actions/runs/51912209788)。应核对 build-info、CLI 与 paint-tools 版本及二进制 SHA；不要把不同源提交的内核和工具混用。

单开口卡槽的同源 `solidify direction=out rim=true` 实验中，名义 0.8 mm 产生实际正交厚度 0.529–0.788 mm，名义 1.1 mm 为 0.728–1.084 mm；内表面保持不动、边界封闭，并不等价于等厚。顶点法线偏移在倾斜或转角处会改变实际壁厚。严格尺寸的卡槽优先显式构造内外轮廓及口沿，分别验证厚度、开口、贯穿/包含和实际插拔；薄壳封闭不是堵住使用开口。厚度参数的源代码重算不等于 F9 修改器回改。

经 CLI `project open`、`project save`、全新数据目录复开，带 `asset.extras.arachneHardSurface` 的实际 13 步建模 GLB 在 ARCD 内的 registration/model.glb 字节一致，`mesh --request` 的 history 可读原始完整配方；在副本追加一次 weightedNormals 后，908 个有向三角面的 POSITION、UV、材质一致，真实工程 undo/redo 恢复前后 GLB 字节。导入配方历史与项目撤销历史是两层，不能互称。原归档不因验证而写入。

## 生成物与原始输入

可从仓内源码重建的影片、渲染截图及工程输出默认留在本地生成目录，不再强制 `git add -f`。要提供历史版本下载，使用 GitHub Release，记录来源提交、原目录和 SHA-256；正式课程仍使用唯一的 `releases.index.json`。作为其他脚本实际输入的 .blend / .arcd，以及不可重建的原始素材，不能仅凭扩展名删去。

[首批历史生成物 Release](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/tag/workbench-generated-817cbd3) · [归档清单](generated-archive-817cbd3.json)。自行车四段从源码重建并重新打开检查，书房原始输入保留。
Blender 4.3.2 独立目录重建并重开：KAZE / S 弯 / 骑手 / 街景分别产生 421 / 491 / 582 / 2475 个对象。按名称排序，网格顶点、面、材质槽与第 1、25、97、末帧世界变换（6 位小数）指纹与历史工程逐项相同；check.py、check_ride.py、check_rider.py、check_street.py 均通过。这里没有宣称新编码视频像素一致；Release 保留的是历史原字节。
