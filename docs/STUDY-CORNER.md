# S1 书房角 · 五件课程资产的真实尺度装配

**状态**：实验记录（2026-12-23）。目的不是新增引擎能力，而是回答一个此前没有验证过的问题：**现有单体课程资产，能不能在 Blender 原生装配下直接拼成一个可用的书房角**。

结论：能。五个课程（desk / study-chair / shelf / dual-axis-lamp / cable-tray）以 `bpy.data.libraries.load`（Append 等价）原样导入，未改任何网格、未加任何 `IMPORT`/`PLACE` 命令、未动课程 DSL。8 项装配度量全部通过。

![书房角四视角与度量](../media/evidence/furniture/study-corner.webp)

## 1. 布局与度量

场景：一面 4.2 m 墙（内表面 y=1.00），家具背靠留 0.10–0.15 m；地面 z=0；米制。

| 物体 | 外廓（m） | 关键面 | 位置（中心） |
| --- | --- | --- | --- |
| 办公桌 `desk` | 1.60 × 1.035 × 0.76 | 桌面 0.72–0.76，桌沿 y=0.09 | (−0.30, 0.47) |
| 书房椅 `study-chair` | 0.46 × 0.47 × 0.86 | 座面 0.40–0.44，座垫顶 0.48 | (−0.62, −0.16) |
| 书架 `shelf` | 0.80 × 0.30 × 1.20 | 三层板 0.11 / 0.60 / 1.09 | (1.02, 0.75) |
| 台灯 `dual-axis-lamp` | 0.35 × 0.36 × 0.378 | 底座落在桌面 0.76 | (−0.92, 0.60) |
| 理线夹 `cable-tray` | 0.012 × 0.18 × 0.013 | 桌板下沿 0.72 下挂 | (−0.45, 0.80, 0.704) |

| 度量 | 读数 | 判定 |
| --- | --- | --- |
| 座垫顶 | 0.480 m | — |
| 桌面上沿 / 下沿 | 0.760 / 0.720 m | — |
| 膝空间（桌下沿 − 座垫顶） | 0.240 m | pass（≥0.20） |
| 膝深（桌沿 − 座面前沿） | 0.450 m | pass（≥0.45） |
| 靠背与桌沿净距 | 0.030 m | pass（≥0.015，靠背 0.86 高于桌面，不能塞到桌下） |
| 椅 × 桌包围盒冲突 | 0 个部件 | pass |
| 书架与桌净距 | 0.120 m | pass（≥0.10） |
| 台灯底座 − 桌面 | 0.000 m | pass（接触） |
| 理线夹与桌板下沿 | 0.004 m 间隙 | pass（0–0.02） |
| 家具距墙 | 桌 0.15 / 架 0.10 | pass（≤0.16） |

## 2. 两个真实发现

**（1）桌的顶层抽屉是「拉开」状态，而且正好卡在大腿高度。**
`courses/desk` 的侧柜顶层抽屉建模为拉出态：前伸 0.275 m，高度 0.475–0.685 m。这个区间与坐姿大腿（座高 0.48 起）完全重叠，因此**柜体那一侧不能坐人**。这不是场景摆位错误，是资产本身的建模意图；场景里椅子只能放在左侧开放桌下。如果以后要做「可坐下办公」的书桌，需要给课程补一个抽屉关闭态（或把该步改成可选）。

**（2）整件包围盒 ≠ 可用尺寸。**
第一版度量用整件 bbox 判「靠背是否让开桌沿」，得到 −0.245 m 的假冲突、以及「膝空间」算成桌腿高度差。改成读**语义部件**（`桌面` / `上层抽屉` / `座垫` / `靠背竖档`）的包围盒后，读数才与肉眼一致。装配门禁要按部件量，按整件量会把开抽屉当成桌体。

## 3. 复现

```bash
# 1) 导出五个课程资产（build/ 不入库）
mkdir -p build/scene-lab/build && for id in desk shelf cable-tray dual-axis-lamp; do
  cp courses/$id/$id.json build/scene-lab/build/; done
cd build/scene-lab/build
for id in desk shelf cable-tray dual-axis-lamp; do
  /home/user/blender-5.2.5-linux-x64/blender -b --factory-startup --python-exit-code 1 -t 3 \
    --python ../../../engine/export.py -- $id.json; done
cd ../../../build/study-chair/build && /home/user/blender-5.2.5-linux-x64/blender -b --factory-startup \
  --python-exit-code 1 -t 3 --python ../../../engine/export.py -- study-chair.json

# 2) 装配 + 四视角渲染 + 度量
cd workbench/study
/home/user/blender-5.2.5-linux-x64/blender -b --factory-startup --python-exit-code 1 -t 4 \
  --python study_scene.py -- out
# 产物：out/{study_corner.blend, study_scene.json, V1_corner34.png, V2_front.png, V3_plan.png, V4_knee.png}
```

脚本：[`workbench/study/study_scene.py`](../workbench/study/study_scene.py)。复用 `workbench/bedroom/bed_common.py` 的场景/材质/相机工具，Append 用与 `bedroom_scene.py` 相同的 `libraries.load` 模式。

## 4. 边界

- 房间里只有一面墙、一块地板；没有门、窗、自然光、踢脚线、地毯。
- 没有角色。JK 角色进场景后才有坐姿、视线、肘部与桌面的真实对照。
- 灯是灰模材质（`Metal`），台灯未打实际照明；渲染光源来自场景三点布光。
- 书籍、文具、杯子等桌面小物尚未摆放——`cup` / `mug` 课程已经具备，可以下一步直接复用。
