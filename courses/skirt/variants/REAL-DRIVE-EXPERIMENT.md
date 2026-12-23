# 百褶裙：真实人体驱动三路对照

接续 [真实人体静态适配](REAL-BODY-EXPERIMENT.md)。目的不是生产级穿模门禁，而是区分直接腿骨蒙皮、人体反馈形状键与原生布料的实际收益和失败。85步正式裙课、引擎、线上产物均未变。本轮不分发 Anny 身体、权重、Armature、参考 NPZ 或生成的 Blender 场景。

## 设计

* A：从真实父层级寻找左右大腿共同祖先；裙带全固定到该骨，裙顶35mm固定，裙身随深度与左右位置平滑赋予至多0.70单侧（不跨腿）权重。Blender Armature 在 SUB/SOLIDIFY 前；与独立 LBS 矩阵逐顶点对照。是直接腿骨的对照基线，不是独立裙骨。
* B：只从中性体型真实左50°固定裙的277个内点学习向外射线出口，生成连续径向场，固定32点腰口、不改变 Z、应用为原生 Shape Keys；左30°按实测骨角比例0.6，右50°仅反射字段，weight_med 完全留出。140mm 限制拒绝6点（最大真实出口150.51mm），有记录地仅放宽至160mm；最大建议位移156.51mm。独立横向试验虽最长出口缩为133.62mm，偏重左50°实测最大深穿60.65mm，比径向更糟，未采纳。
* C：复用288点单层布料模拟笼，32点腰部锁定，原生104骨 Action 驱动真实 Anny 网格 Collider。24fps，68帧逐帧前进，帧1–14预沉降，24=30°，32–38=50°，56回零，68再沉降；中性左、偏重右，另各自静止同时间对照，以及中性关闭人体碰撞负控。裙子的最终细分、厚度、材质不变。该 Action 是局部髋摆实验，不是完整走路动作；实际骨盆不动经矩阵验证，否则本验收器拒绝。
* 两路无历史方案对四个冻结源姿态分别测量；布料逐帧推进，但只测7个明确采样帧，不能声称未采样帧清碰。模型原生骨权的最大误差0.659µm；A裙控笼独立矩阵对照最坏0.105µm。所有59个报告姿态/时间点的结构硬约束（含32对接口、实际2/4mm层间距、材质、面序）通过、未知点0；形态警告仍独立保留。

## 结果

读数：裙身内点 / 相交三角数 / 已确认内点的最大深度（mm；—为无内点，不代表无交面）。C左/右的50°从第32帧读，时序依赖不能与静态姿态视为完全相同算法输入。

| 体型 / 真实姿态 | 静态 | A 直接骨 | B 径向键 | C Cloth |
| --- | --- | --- | --- | --- |
| neutral 左30° | 500 / 290 / 43.48 | 3 /16 /1.82 | 54 /75 /32.90 | 0 /0 /— |
| neutral 左50° | 277 /200 /69.11 | 324 /273 /35.20 | 151 /170 /47.79 | 0 /1 /— |
| weight_med 右50° | 283 /240 /70.57 | 348 /309 /36.35 | 156 /179 /48.84 | 0 /0 /— |

中性左50°保持段末帧38，布料仍有1内点/6交三角，深度0.028mm；关闭人体碰撞的第32帧则有856内点/993交三角/69.46mm，证实不是姿态未执行或检测器漏报。A在强姿态边长最大2.83倍、褶峰16→14；B褶峰保持16，但边长最大1.687倍且清碰失败。C强姿态边长最大约1.07倍，褶峰却16→11，动作回零后的第68帧仅恢复14峰，较各自同时间静止笼最大剩余位移97.29mm（中性）/77.68mm（偏重），不是可直接部署的角色绑定。站姿偏重有一个原始交面，模拟沉降后消失；不意味着所有动作都清碰。

结论：**优先把 Cloth 当运动教师，独立裙骨应学习可逆旋转/展开而不是追加位移。** 不推荐直接腿骨或径向键生产化，也不应把所有布料姿态固化为大量键。下一步应先查布料褶皱的弯曲与约束、局部阻尼/复位（对照固定时间静止），再尝试低密度可逆独立裙骨和实际局部修正；测试应增加姿态变化（包括骨盆运动）、布料自交、人体自身表面的自交、实际求值三角化一致性、未采样动作与可编辑场景重开。当前无锁定骨盆外运动、全帧无穿模或商用许可的证明。

## 复现

Linux Blender 4.3.2，用上一轮复现步骤生成相同源 NPZ 与正式裙 replay，不把人体文件放入版本库。输出目录必须新建：

```sh
python -m unittest tests.test_real_skirt_rig tests.test_anny_reference_contract tests.test_body_metrics tests.test_run_tests
python tests/test_docs.py
python workbench/body-gt/probe_anny_reference.py --out local-reference
python engine/native_replay.py courses/skirt/skirt.json --out skirt-replay.py
blender -b -t 2 --factory-startup --python-exit-code 1 -P skirt-replay.py -- --output skirt-baseline
blender -b -t 2 --factory-startup --python-exit-code 1 -P courses/skirt/variants/run_real_skirt_drive.py -- --reference local-reference/anny_reference.npz --baseline skirt-baseline/model.blend --out local-drive --routes static bone corrective cloth --views
```

依赖安装见 [真实人体静态实验](REAL-BODY-EXPERIMENT.md)。`--routes` 可单路运行；`--views` 写相同正交侧视的实际图片。report.json 含原始身份 hash、每个姿态/帧的深度、警告、结构约束、键训练规模和同时间静止对照，不把失败候选转换成 PASS。实验本身5项碰撞控制、5项径向场控制通过，52项相关 Python 单测、17项文档检查通过。完整正式发布门禁未本地重跑。
