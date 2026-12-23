# 折叠支架：轴心实验

> 实验记录：29 步、5 章，暂不进入公开课程库。不是机械结构设计或连续碰撞检测。

[课程源](folding-stand.json) · [专项验收](../../tests/test_folding_stand.py) · [命令参考](../../docs/COMMANDS.md)

从底座、圆柱轴线标记、活动折板三个物体出发，理解全局 X 轴和非原点 3D 游标。闭合、45°、90° 三姿态各自有几何断言，底座和轴固定。

F2 修复：原模型圆柱轴最低点 z=0.052 m、底座顶面 z=0.036 m，存在 16 mm 悬空；现在轴下增加 12×1.6×1.6 厘米的轴座块（步骤 5 个、对象 1 个、顶点 8 个），由测量间隙推导参数并编译为现有 ADD/S/G 命令，通过 `Base`–`轴座`–`Hinge` 间接触摸链连接底座与轴。圆柱仍是几何轴线标记，轴座只是最小装配支撑，不是紧固件或承载设计。

## 本轮发现

- Blender 4.3.2 后台仅指定 GLOBAL 和 orient_axis 时，实测 X/Y/Z 正负方向反转；显式 constraint_axis 后正确。共享导出和编辑模式均修复。旧杯把恢复 +90°，椅背恢复 −15°。旧正式发布产物不做覆盖。
- 物体模式绕游标旋转时，旧中间帧线性插值走弦，第一次 45° 旋转中点偏移约 15.1 mm；改为实际圆弧及世界轴矩阵，10 个采样时刻同时核验视频和 web_track 共用的位置，端点保留原生导出。
- 标注轴心从活动网格中心改为实际游标；相关预览帧经检查。独立 Blender 正例和错轴、错轴心、底座漂移反例验证，现有章节 expect 已能拦住三项反例，未新增 DSL 或检测框架。

## 复现

```sh
python -m pip install --group runtime
python tests/test_folding_stand.py --blender blender
python tests/test_primitives_stress.py --blender blender
python studio.py preview folding-stand --blender blender
python engine/native_replay.py courses/folding-stand/folding-stand.json --out folding-stand-replay.py
blender -b --factory-startup --python-exit-code 1 --python folding-stand-replay.py -- --output folding-stand-native
```

最后两个输出路径必须不存在。预览帧对应闭合/半开/竖直姿态（加入轴座后章节步骤顺延）；31 张图片为步骤及片头片尾。独立重放的 model.blend 可在 Blender 中重新打开。

Linux Blender 4.3.2：原生脚本与预览的 29 步签名、网格/拓扑、变换及修改器对照一致；7 门含 R 操作的旧课（chair、cup、bow、tshirt-b、b2、c、d）真实导出及 geometry-check 通过。未验证 Windows/其他 Blender 版本、人工 GUI 跟练、完整视频或公开发布；编辑模式中间帧插值仍使用旧路径。
