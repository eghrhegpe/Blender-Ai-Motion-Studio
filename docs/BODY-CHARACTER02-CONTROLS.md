# Character02：体型、服装设计与姿态控制独立实验

延续 [Character01 装配](BODY-CHARACTER01-ASSEMBLY.md) 和 [角色参考](BODY-CHARACTER-EDIT-EXPERIMENT.md)，不是新捏人平台。冻结 Anny 与真实 Blender 4.3.2，复用既有几何探头、原生 replay、E5-D DQS、服装笼。人体、衍生网格及私有 .blend 不纳入仓库。

## 腰围与设计裙长

原生属性分别驱动身体/裙身/腰带的腰围键（锚点 +8%，局部衰减）和裙身作者长度（+15mm），用绝对设计笼生成九组独立 refit 对照。0.5/1 存档重开误差 0；七组乱序切换、回零无漂移。拓扑、材质、折痕、2/4mm 层厚不变，腰缝 0。长度 399.245→414.245mm，裙摆 528×528mm 不变。逐环褶皱高频 RMS 最大约 0.38mm，裙摆小于 0.00001mm；半腰围的裙身插值对绝对 refit 最大差 0.000277mm，**腰带半量仍约 0.732mm**，不能把裙身误差当全件。

| 腰围键 / 长度键 | 裙身内点 / 交面 |
| --- | --- |
| 0 / 0 | 0 / 0 |
| 1 / 0 | 0 / 0 |
| 0 / 1 | 2 / 16 |
| .5 / .5 | 0 / 4 |
| 1 / 1 | 0 / 6 |

仅断开衣物腰围驱动：裙身 227/497、腰带 73/209，裙笼偏差 11.382mm。envelope 候选不清除独立加长后的交面。故保留设计编辑及诚实拒绝清碰，不整体扩大裙摆。

## 原生裙摆自动与手动控制

非变形 Auto 父骨 + 保留可编辑的 Sector 子骨，腰骨原生 COPY_TRANSFORMS 跟随骨盆。以本地有符号髋四元数驱动 10°–50° smoothstep，伸展不触发、超过上限封顶；同姿态 q/-q 一致。仅使用 Blender simple expressions，禁用 autoexec 实验。neutral/weight_med 两体型各 13 次原生对照（含重复非默认姿态、4 个真实冻结姿态），最大笼误差 0.083µm，腰环 0.025µm；非默认骨盆与手动子骨姿态保存重开均 0µm。手动 +12° 产生 88.323/88.149mm 的独立改变量。

| 姿态 | neutral 内点 / 交面 | weight_med 内点 / 交面 |
| --- | --- | --- |
| 站立 | 0 / 0 | 0 / 1 |
| 左30° | 0 / 0 | 1 / 6 |
| 左50° | 392 / 325 | 412 / 328 |
| 右50° | 392 / 375 | 413 / 380 |

50° 仍穿入约48–49mm；不是自动清碰。原生驱动只读取直接编辑的髋四元数，并不覆盖约束后旋转或复合姿态的通用解算。

## 上身局部适配（明确拒绝）

正式 T-shirt D 半笼 67 点经原生 Mirror/Subsurf/Solidify；实际保留四开口、拓扑、材质和约3mm层厚。先固定肩袖几何意图，再约束笼点移动，使用真实中面求值的线性基与邻边正则；未增加课程命令。

| 路线 | 内点 / 交面 | 最深穿入 |
| --- | --- | --- |
| 原仿射 | 996 / 470 | 44.886mm |
| 单独对齐袖口 | 780 / 534 | 45.170mm |
| 局部拟合（7mm guide） | 106 / 138 | 16.910mm |

袖口偏差从31.615降到2.335mm，袖口周长变化+4.32%，下摆−0.10%，领口+15.2%；局部拟合未观察到非邻接服装三角自交。106 内点中 100 在领口高度波段，剩余两袖各3。原生键关闭再打开能复现试算；两组下半身姿态不是肩臂运动测试。不能宣称上身成衣或完整角色成功。下一步优先重做领口/肩片，保留袖口及布厚，不继续整体放大。

## E5-D 独立袜筒小腿体型

固定8960点闭合袜筒，同拓扑 +8% 小腿围，0/4/8% 对照 stale、端点形态键、固定权重 refit、重算权重 refit。静态 +8% stale 最小采样间隙 0.511mm、1758 三角未达3mm，形态键 4.027mm、0 个，均无人体交面；+4% 全幅同侧弯曲时 stale/key/fixed refit/reweighted 最小整袜间隙 1.030/1.262/1.262/1.268mm，小腿中段 2.418/3.644/3.642/3.648mm，均无人体交面。中点 key 对直接 refit 的顶点误差 p95 0.00146mm、最大0.762mm。固定权重并非等价于重算权重。真实 Blender 九组原生 Basis+shape key 对离线 LBS/DQS 最大误差分别 0.000495/0.000315mm（此袜筒试验没有保存重开，也没有属性驱动验收）。完整 21 组离线对照均未检出袜/人体交面或穿入采样。+8% 全屈 stale/key/fixed refit/reweighted 整袜最小间隙分别 0.507/1.229/1.229/1.244mm，小腿中段 0.507/3.635/3.635/3.645mm；低于3mm的整袜三角 1957/97/97/95。不能把小腿外部间隙当整袜满足3mm；连续运动、自交、不同体型仍需测。 

## 复现

按 [Character01 装配](BODY-CHARACTER01-ASSEMBLY.md) 先本地生成 reference、skirt 与 tshirt-d replay。冻结基线输入收据由 engine/native_replay 的 SOURCES 单源生成校验；F2 增加依赖后旧硬编码清单会错误拒绝新收据，本轮响应地修复所有旧探针消费者。无需修改正式课程或发布产物。

```sh
blender -b -t 2 --factory-startup --python-exit-code 1 -P courses/skirt/variants/probe_waist_length_avatar.py -- --reference local-reference/anny_reference.npz --baseline local-skirt/model.blend --out local-waist --views
blender -b -t 2 --disable-autoexec --python-exit-code 1 -P courses/skirt/variants/probe_native_skirt_controls.py -- --reference local-reference/anny_reference.npz --baseline local-skirt/model.blend --out local-native-skirt.json
OPENBLAS_NUM_THREADS=1 blender -b -t 1 --python-exit-code 1 -P workbench/body-gt/probe_character_upper_local.py -- local-reference/anny_reference.npz local-skirt/model.blend local-tshirt-d/model.blend
# 在已有 Anny/scipy/trimesh 环境中安装 rtree；长试算逐条输出 JSON
python workbench/body-gt/probe_sock_morph.py --reference local-reference/anny_reference.npz
python workbench/body-gt/probe_sock_morph.py --reference local-reference/anny_reference.npz --native --blender blender
python -m unittest discover -s tests -p 'test_waist_edit_geometry.py'
python -m unittest discover -s tests -p 'test_replay_receipt_sources.py'
```

新增 4 项独立编辑测试、2 项收据回归、17 项文档测试全部通过；上衣局部拟合及裙摆原生对照由整合版本实跑复验，脚本编译通过。三路局部证据不能代替统一角色装配、动画全帧接触验证及 Blender 跨版本验收。正式课程、网页和上游人体文件保持不变。
