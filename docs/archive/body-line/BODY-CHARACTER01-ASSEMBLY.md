# Character01：同骨架下半身原生装配与重复编辑

[角色外部参考](BODY-CHARACTER-EDIT-EXPERIMENT.md) · [裙装](../../../courses/skirt/variants/REAL-FOLD-EXPERIMENT.md) · [独立袜筒](BODY-GT-E5-INDEPENDENT-SOCK.md) · [E6 风格化人体](BODY-GT-E6-FULLBODY.md)

原课程85步裙、E5-D 独立袜筒、冻结 Anny 中性104骨在同一 Blender 文件中装配，保留独立网格、修改器、权重和 Action。只有一条袜筒，没有鞋头/鞋底；靴筒单独对照，不作为第二层衣物。本轮是 Blender 4.3.2 局部角色组装研究，不是生产级清碰或完整服装交付。

## 原生同体型组装

按冻结参考坐标和拓扑身份核对袜筒与人体同源，拒绝混用 +5% 腿长袜筒。裙采用已知动态失败的三骨基线，袜筒采用 E5-D 平滑权重 + Preserve Volume。实际保存重开，乱序播放80→20→40→60→1→80，结构约束均过、32对腰缝间隙0，人体最大误差0.503μm。

| 测量姿态 | 裙身人体内点 / 交面 | 袜筒人体内点 / 交面 | 裙袜交面 | 袜最小外部顶点距离 |
| --- | --- | --- | --- | --- |
| 站立/回零 | 0 / 0 | 0 / 0 | 0 | 4.999mm |
| 左30°髋 | 3 / 16 | 0 / 0 | 0 | 4.999mm |
| 右50°髋 | 324 / 287 | 0 / 0 | 0 | 4.999mm |
| 袜筒同侧髋30°/膝40°/踝20° | 3 / 16 | 0 / 0 | 0 | 1.283mm |

腰带各样本均无测量内点/交面；人体仍有52对非邻接自交。如果只报告裙袜0交面，会隐藏裙与人体的失败。袜顶点距离不是内壁连续距离。完整帧间穿插和裙自交未检查。

## 重复适配与实际作者修改

在原始裙笼制作裙长+15mm的明确作者编辑，两路各执行 neutral→weight_med→neutral→neutral→neutral→neutral。

- 每次从保存编辑的设计笼绝对重算：6次拟合最大重复误差0，保持414.245mm裙长、528×528mm裙摆、16褶峰与32对腰缝。
- 增量负控（用上次拟合结果继续拟合）：回到neutral时已漂移2.852mm；随后同体型3次拟合漂移3.480、3.855、4.079mm，而材料、拓扑、腰缝、裙长及褶峰数仍通过。旧指标不能单独拦截路径依赖。保留人工编辑设计，从设计而非上一次适配重算。

增强 E4 原生小腿探针：0.5滑块值、动作30帧保存非默认项目，重开属性及 Action 身份一致、坐标误差0；10次0→1→0往返漂移0。联动和重新派生清碰、真实断开驱动穿入和交面均转成失败断言。这仍只验证开放袜片接口。

## 上身负控，不展示为成衣

正式 T恤D 四开口用于领口、下摆和袖口的仿射定位。实际袖口距臂链目标31.615mm；站立有人体穿入996点/470交面、最大44.886mm。按实际衣身中央表面射线安装115mm蝴蝶结（名义2mm余量）仍使翼/束带/飘带分别产生227/89/156对衣身相交三角。这不代表所有装饰接触都有问题，但单中心射线不能证明整个装饰接口，仿射上身本身明确失败。保留负控，下一步局部肩袖胸围适配。

## E5-D 原生再验收

复用 E5-D 截面生成、平滑权重、NumPy DQS，实际在 Blender 里独立测试袜筒8960顶点和靴筒5632顶点。冻结参考与原始 Anny 绕Z轴180°：原始 .R 在负X，冻结 .L 在负X。以实物所在腿验证同侧活动与对侧不动，避免用错误的骨骼名字造成假通过。本轮冻结参考 +X 动作与原始 Anny +X 并非同一方向，因此**不用于否定历史原始报告**。

+5% 腿长实际重开 Action，乱序30→1→15→45→30，首尾指标相同。DQS 对离线最大误差0.000372mm，LBS 对离线0.000258mm，证明测试范围内原生计算一致。全幅同侧动作袜/靴筒最大实际移动684/691mm，DQS与用相同权重的LBS顶点最大差4.125/4.208mm。

| 采样姿态 | 袜筒 DQS 最小采样间隙 | 靴筒 DQS 最小采样间隙 |
| --- | --- | --- |
| rest | 4.0275mm | 3.9699mm |
| 半幅同侧动作 | 3.6554mm | 4.0166mm |
| 全幅同侧30/40/20 | **1.4803mm** | **2.5159mm** |
| 对侧负控 | 4.0275mm | 3.9699mm |

8个独立部件/姿态组合均0内点、接触、未知、人体交面，71680/45056个边中点和面心亦无内点等；全幅未达到3mm设计预算。相同权重原生LBS全幅为1.4613/2.4498mm。不是连续表面精确最小距离，也没有检查衣物自交或中间帧。不要为达到数字就整体扩大鞋或袜。

## 复现

沿用 [Anny 参考、E4 滑块实验](BODY-CHARACTER-EDIT-EXPERIMENT.md)。新目录仅本地私有使用；不要分享人体、衍生网格、权重或 .blend。

```sh
python workbench/body-gt/probe_anny_reference.py --out local-reference
for c in skirt tshirt-d bow; do
  python engine/native_replay.py courses/$c/$c.json --out "$c-replay.py"
  blender -b -t 2 --factory-startup --python-exit-code 1 -P "$c-replay.py" -- --output "local-$c"
done
python workbench/body-gt/prepare_native_e5d.py --reference local-reference/anny_reference.npz --leg-delta 0 --out local-e5d-neutral
python workbench/body-gt/prepare_native_e5d.py --reference local-reference/anny_reference.npz --leg-delta .05 --out local-e5d-long
blender -b -t 2 --factory-startup --python-exit-code 1 -P workbench/body-gt/probe_native_e5d.py -- --inputs local-e5d-long --out local-e5d-native --views
blender -b -t 2 --factory-startup --python-exit-code 1 -P workbench/body-gt/probe_character01_assembly.py -- --reference local-reference/anny_reference.npz --baseline local-skirt/model.blend --tube-dir local-e5d-neutral --out local-character01 --views
blender -b -t 2 --factory-startup --python-exit-code 1 -P courses/skirt/variants/probe_repeat_fit.py -- --reference local-reference/anny_reference.npz --baseline local-skirt/model.blend --out local-repeat-fit.json
blender -b -t 2 --factory-startup --python-exit-code 1 -P workbench/body-gt/probe_character_upper_staging.py -- local-reference/anny_reference.npz local-skirt/model.blend local-tshirt-d/model.blend local-bow/model.blend
```

默认角色 .blend 在临时目录生成与重开，最终保留JSON和可选截图。仅自行明确指定 `--keep-local-blend` 才保留含原始人体的本地私有项目。下一步以真正角色的缺陷驱动设计保持与原生动作验收，不重复造捏人平台。
