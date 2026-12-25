# 百褶裙：标准四边面人体参考、原生骨权、站姿适配与留出姿态

本实验从合成凸代理推进到 Anny 0.6.2 的真实参数化人体参考。它不是实拍人体或二次元成品角色，也不是正式课程、生成式模型、动画绑定或服装交付。85 步裙课、引擎、Pages 成片均不修改。源人体模型及权重只在本地生成，不提交、不打包再分发；上游代码许可与具体资产许可分开核对，见 [GT 探针](../../../docs/archive/body-line/BODY-GT-PROBE.md)。

## 源身份与坐标

复用现有 `workbench/body-gt/probe_anny.py` 的 Anny 版本、拓扑和中性/weight_med 形态参数，新增 `probe_anny_reference.py` 将真实 **rest** 顶点、四边面原序、104 骨的名字/父节点/真实 bind matrices、原始权重及四个源世界姿态封存在同一 NPZ。既有 neutral OBJ 是默认 identity 参数化的 `vertices`，不等于 bind-time `rest_vertices`；不可混用原点。趾骨实测源 −Y 朝前，以 180° Z 刚体旋转到 +Y 前、+Z 上、左腿 −X；不缩放或平移源人体。左右髋/膝链有实际位置和方向反例。

实际两个体型均为 13,718 顶点、13,710 原生四边面、104 骨。四个封闭朝向一致的连通分量中，主体躯干及双腿 13,348 顶点/13,346 四边面；其余小分量不参与裙碰撞。不重拓扑，不估计新权重，不在正式引擎加入导入命令。以骨骼 `spine04` 的 rest 高度 +0.123 mm 作为事先冻结的近似裙腰接口平面（微小偏移避免恰过顶点），每个体型另读上下 20 mm 截面。它是可复现的工程定位假设，不是人体测量学腰线真值。

## 原生 Blender LBS 对照（Linux、4.3.2）

`blender_anny_binding.py` 直接用源顶点索引、骨矩阵、父节点和权重建立 Blender Armature、EditBone、Vertex Groups，普通线性混合蒙皮（不使用 envelope、不启用 Preserve Volume）。对四个姿态（站立、左 30°/右 −8.4°、左50°/右−14°、右50°/左−14°）逐顶点比较 Anny 的 LBS 输出。原生编辑骨显示尾长只是显示，不改变蒙皮。两种体型八组全部通过 10 μm 上限；最坏误差 0.659 μm；重开后留出右50°误差最大 0.514 μm。把站姿错作右跨步的负对照最大误差超过 0.73 m，明确被拒绝。证明 native Blender 可表达该源体的骨权与姿态，不证明源骨的美术表现或商用许可。

## 真实比例站姿适配

使用同一冻结 85 步 native replay 源 .blend。三组：O 原裙只对齐腰口；L 只改裙身、遗漏裙带；F 按 32 个腰方位采样身体截面最远半径并加固定 10 mm 余量，两裙片共用一点一对应接口，向下平滑衰减至原裙摆。E 只在上部 140 mm 增补同高度的身体截面径向下界（同 10 mm 余量），每个额外调整均有测量来源。

| 体型 | O 内点 / 交三角 | F 内点 / 交三角 | E 内点 / 交三角 | F 裙腰 X×Y |
| --- | ---: | ---: | ---: | ---: |
| neutral | 0 / 5 | 0 / 0 | 0 / 0 | 308.78×205.33 mm |
| weight_med（仅 weight .65） | 30 / 110 | 0 / 1 | 0 / 1 | 315.18×209.19 mm |

两体型 F/E 接口 32 对零错位、裙摆刚体平移保持原来尺寸、16 褶相位、裙长、腰带高与材质/面序/折痕、实际世界层距 2/4 mm 保持；保存重开通过。L 漏改腰带负控接口分别差 46.07/44.30 mm。E 新增最大径向补偿 3.00/3.27 mm，但未改善偏重体型剩余 1 交面，不推荐把它默认接入生产。径向预留不是实际最小法向间隙。

## 移动人体、裙子静止的压力读数（F）

| 体型 | 左30° 内点 / 交三角 / 最大深度 | 左50° | 右50° |
| --- | --- | --- | --- |
| neutral | 500 / 290 / 43.48 mm | 277 / 200 / 69.11 mm | 277 / 238 / 69.10 mm |
| weight_med | 534 / 286 / 43.49 mm | 283 / 202 / 70.57 mm | 283 / 240 / 70.57 mm |

裙腰所有上述移动姿态均无测得穿交。这里的裙子未绑定、未做布料模拟；移动人体来自 Anny 自己的骨权姿态，已另用 Blender LBS 正交验证。50° 位置深穿明确，不把当前适配称为可动服装。相似的左右内点与深度仍有不同交面计数，不以镜像读数代替右侧运行。

判据：按照现有 `engine.geometry_structure` 验证闭合及绕序并分件；主体组件同时覆盖事先定义的腰和双腿高度。BVH 面候选以共享精确三角谓词复核；三个非共线射线严格一致才确认内外，票不一致时用完整 float64 有向固体角求和，非 0/±1 保持未知。顶点到该主体三角的最近距离只对确认为内点报告深度，非全表面的连续最大深度。5 项分离、穿面全外点、全内无交面、接触、开口壳负控均通过。测试并不保证身体本身在极端动作无自交、重边界的精确接触、所有非采样穿深、动态碰撞，或两对象 UV / 绑定安装；未知不视为清碰。

## 复现（新目录，非正式课程构建）

```sh
# 独立 Python 科学环境（以下 CPU wheel 为 Linux 示例，按 OS 选官方 PyTorch）
python -m pip install --group body-sdf
python -m pip install "torch==2.16.0+cpu" --index-url https://download.pytorch.org/whl/cpu
python -m pip install "anny==0.6.2"
python -m unittest tests.test_anny_reference_contract tests.test_body_sdf_boundary -v
python -m unittest tests.test_body_sdf -v
python workbench/body-gt/probe_anny_reference.py --out local-reference
blender -b -t 2 --factory-startup --python-exit-code 1 -P workbench/body-gt/blender_anny_binding.py -- --reference local-reference/anny_reference.npz --out local-native-body
python engine/native_replay.py courses/skirt/skirt.json --out skirt-replay.py
blender -b -t 2 --factory-startup --python-exit-code 1 -P skirt-replay.py -- --output skirt-baseline
blender -b -t 2 --factory-startup --python-exit-code 1 -P courses/skirt/variants/run_real_body_fit.py -- --reference local-reference/anny_reference.npz --baseline skirt-baseline/model.blend --out local-skirt-fit
blender -b -t 2 --factory-startup --python-exit-code 1 -P courses/skirt/variants/real_body_views.py -- --reference local-reference/anny_reference.npz --baseline skirt-baseline/model.blend --out local-skirt-views
```

目录参数应位于仓库外，生成的参考 NPZ 和 native body .blend 具有源数据授权边界，不应推送。脚本输出的 garment-only .blend 不含源身体对象；保存前显式删除参考对象及 mesh，并在重开时检查不存在；仍不提交任何实验 .blend，公开仅脚本及统计。实际可从 report.json 审阅每个 pose 的指标及输入 SHA-256。检验过源骨身份、左右反向和闭合/绕序的 3 项纯 Python 测试，以及 9 项独立 SDF 测试；旧运行时无 Torch 916 项 fast 单测通过，新加纯 Python 测试单独通过。未跑全仓 Blender/浏览器正式发布套件。本轮下一步应把裙子真正绑定到上述来源明确的骨架，固定站姿后使用留出动作、原生 Blender 蒙皮与局部修正作对照，不再单纯增加静态余量。

后续：真实骨权驱动、局部形状键及原生 Cloth 的实测对照见 [动态裙装实验](REAL-DRIVE-EXPERIMENT.md)。
