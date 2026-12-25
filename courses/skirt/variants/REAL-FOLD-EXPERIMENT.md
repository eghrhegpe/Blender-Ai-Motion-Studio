# 真实裙装：可逆旋转、褶皱恢复与表面判据

本轮以 278d6cc 的真实人体对照为基础，实际运行 Blender 4.3.2；冻结
两种 Anny 体型、85 步裙课原始产物、288 点控制笼、104 骨源姿态。
**只归档可复现实验，不更换正式裙课、发布文件或生产绑定。**

## 测量事实

- 四个独立裙骨以拟合腰口为支点，各绕切向轴旋转；仅用 neutral 左50°
  的同时间静止扣除教师残差拟合两个角（+26.009°、−5.912°）。
  拟合 RMS 83.33→57.62mm，未撞 35° 上限。两体型10组结构约束全过，
  16个褶峰与顶点身份均保持。neutral 左30° 0内点/0交面，
  偏重左30° 1/6/0.0385mm；偏重右50° 413/380/49.14mm。
  静态偏重右50° 为283/240/70.57mm：深度下降却交面增加，不能上线。
- 偏重体型真实身体和裙骨的原生四元数 Action 保存重开后乱序
  60→32→1→32→60，独立笼误差≤0.075μm，源人体≤0.514μm，
  回零≤0.004μm。关键帧是离散端点，并非已实现髋部实时驱动或时间重映射。
- 角度弯曲刚度 0.25→1.0 使两体型回零后相对同时间静止组的最大残余
  97.24→1.64mm、77.51→1.54mm，16 个原褶峰身份全部恢复；但保持抬腿的
  第38帧偏重交面0→2，neutral 4→6。原裁剪笼幅度比在回零时约110%，
  因此“恢复”仅指匹配静止控制，不等于精确恢复裁剪形状。
  保持原默认0.25，1.0为实验选项。
- 从九个32点闭环的实际边图推导环/列身份，用环向低通和切向、经向局部
  正交框架携带原始高频细节。全局恢复在偏重右50°第32帧使原始局部褶皱
  误差9.96→3.21mm，却引入62内点/135交面；不采用。
  四个固定重叠扇区各尝试一次半强度恢复，只保留实际求值裙身仍无
  内点/接触/交面/未知、结构不变量通过且局部褶皱误差下降的尝试：
  第32/38帧各3个扇区被保留，误差9.96→8.65、10.29→9.08mm，
  XY褶峰11→12，均0内点/0交面，最大边长比1.0675→1.0664、
  1.0724→1.0712。neutral 原帧未清碰，不启用此恢复。此方法不是全局求解，
  未检查全时间线、最终裙身自交和原生驱动连续性。
- Blender 原生四边面三角化审计：合成非平面盒子负控中旧固定对角线将
  距原生表面2.355mm的真实内点判外。此次两体型8个静态裙姿态、每个
  13346个选中人体四边面，站立和30°不换对角线，50°各有1个换对角线；
  原生/固定两套全部静态裙和腰带读数相等。原生人体有52对非邻接相交
  三角（站立足部），偏重50°各增1对、交点在裙身垂直区间，距静态裙壳
  约84mm。故全局人体无自交假设不成立；不能将对照中的零读数升级为
  生产清碰证明。邻接面相交未检查。

## 复现

先按 [真实骨骼动态三路对照](REAL-DRIVE-EXPERIMENT.md) 生成本地
`local-reference/anny_reference.npz` 与 `skirt-baseline/model.blend`，
并生成两组布料教师（含 `--cloth-teacher --cloth-no-negative`，刚度.25/1.0）。
下面目录必须尚不存在；只输出本地证据，不提交模型源文件。

```sh
python -m unittest tests.test_fold_transport tests.test_skirt_rotation_fit tests.test_cloth_shape_metrics
blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P courses/skirt/variants/probe_real_body_oracle.py -- \
  --reference local-reference/anny_reference.npz --baseline skirt-baseline/model.blend --out local-oracle.json
blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P courses/skirt/variants/run_real_skirt_rotation.py -- \
  --reference local-reference/anny_reference.npz --baseline skirt-baseline/model.blend \
  --teacher local-cloth-.25/cloth-teacher-neutral.npz --out local-rotation --views
blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P courses/skirt/variants/probe_real_skirt_action.py -- \
  --reference local-reference/anny_reference.npz --baseline skirt-baseline/model.blend \
  --report local-rotation/report.json --out local-action
blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P courses/skirt/variants/run_fold_transport.py -- \
  --reference local-reference/anny_reference.npz --baseline skirt-baseline/model.blend \
  --teacher-dir local-cloth-.25 --out local-fold --views
```

Action 默认仅保留 JSON 证据；`--keep-local-blend` 会在指定本地目录保留
包含原始人体的私有 .blend（不要分享、上传或提交）。不依赖实验脚本播放
已生成的关键帧，但还没实现从髋部局部旋转实时自动驱动裙骨，也未验收
真实骨盆运动、跨 Blender 版本、未见体型的全帧碰撞。优先尝试可逆原生
骨骨驱动搭配有条件的局部避让/褶皱恢复，不继续提高全局刚度或角度上限。

后续：[Character01 裙装重复适配、腰部以下组装实验](../../../docs/archive/body-line/BODY-CHARACTER01-ASSEMBLY.md)。
