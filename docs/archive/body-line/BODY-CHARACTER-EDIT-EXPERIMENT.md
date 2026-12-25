# 可编辑角色：参考系统与原生联动实验

本实验研究成熟捏人与换装工作流，不创建另一个 Blender 替代品，不把
通用捏脸器当作项目差异。优先复用 [E4](BODY-GT-E4-DIRECT-CONTROLS.md)、
[E5-D](BODY-GT-E5-INDEPENDENT-SOCK.md) 与
[裙装实测](../../../courses/skirt/variants/REAL-FOLD-EXPERIMENT.md)。

## 可借鉴的真实项目

| 系统 | 已公开能力 | BAMS 可参考的工程边界 |
|---|---|---|
| [VRoid Studio](https://vroid.pixiv.help/hc/en-us/articles/4405597663385-Getting-Started-with-VRoid) | 二次元脸、发、身材、衣饰滑块；[自定义部件](https://vroid.pixiv.help/hc/en-us/articles/900005583186-How-to-Use-Custom-Items)；[编辑源与 VRM 导出分离](https://vroid.pixiv.help/hc/en-us/articles/23731198070809-About-file-formats-used-by-VRoid-Studio) | 最合适的产品交互参考；不要把出口文件当作唯一编辑源 |
| [MakeHuman MPFB](https://github.com/makehumancommunity/mpfb2/blob/master/docs/services/humanservice.md) | Blender 内创建、装配和 JSON/MHM 重建；[服装顶点三点重心映射及缩放偏移](https://github.com/makehumancommunity/mpfb2/blob/master/docs/services/clothesservice.md) | 最贴近的原生工程参考；基网格/关键点身份稳定，部件拥有自身映射 |
| [MPFB MCP](https://github.com/makehumancommunity/mpfb-mcp) | agent 可通过工具调体型、装配、重拟合和检查资产；公开跨体型/姿态服装验收工作流 | 优先作为同条件对照，不再发明“AI 调 Blender” |
| [Unity UMA](https://github.com/umasteeringgroup/UMA/blob/master/UMAProject/Assets/UMA/Docs/%21README.md) | 角色 DNA、种族、衣柜槽位和角色配方，运行时保存/加载和部件替换 | 语义参数是持久状态而不是 GUI 私有字段；运行态与重建输入区分 |
| [MetaHuman Body Params](https://dev.epicgames.com/documentation/en-us/metahuman/metahuman-creator-body-params-tool-in-unreal-engine) | 全身/局部参数、固定体型起点、锁定尺寸；[可调尺码服装](https://dev.epicgames.com/documentation/metahuman/tailoring-your-own-wardrobe-items?lang=en-US) | 尺寸相关性、固定设计约束、不同衣物的适配政策，不照搬写实人体 |
| [AI Character Studio](https://github.com/houyu998/ai-character-studio) | AI 编排 MPFB/Rigify 等，在 Blender 中构建可编辑角色；公开展示身材与衣物联动 | 直接先例，项目 README 区分可跑的素体阶段与展示流程，不能把 AI 建角本身视为创新 |
| [Charakuru](https://github.com/nanocle/Charakuru) | 参考图到可编辑人物的多阶段 AI 工作流，已有裙腿碰撞处理和局部更新 | 对比艺术创作和修复流程；按其许可仅参考，不复制专有套件 |

从公开说明不能断言这些系统没有某个功能，也没有做同条件性能/生产质量
基准，因此当前并不宣称 BAMS 优于它们。MPFB MCP 是尤其重要的对照，
即使“跨体型与姿态验收”也不是独创能力。

## 能力与许可边界

已核对上游公开说明（未执行同条件外部基准）。

- [MPFB MCP 的服装验收](https://github.com/makehumancommunity/mpfb-mcp/blob/master/README.md#authoring-a-mesh-asset) 已包含跨体型/姿态换装和未遮罩面交对量测；重拟合保留当前姿态不等于证明旧 Action 全帧一致。此工具不承担通用建模、展 UV 或权重绘制。插件 [MPFB](https://github.com/makehumancommunity/mpfb2/blob/master/LICENSE.md) 代码 GPL-3.0-or-later、官方核心素材 CC0；[MCP](https://github.com/makehumancommunity/mpfb-mcp/blob/master/LICENSE) 为 GPL-3.0。仅以独立环境对照，不捆绑代码、依赖或素材；外部服装逐件确认许可。
- [AI Character Studio](https://github.com/houyu998/ai-character-studio) 已演示体型修改后衣物随动（Cloth + Surface Deform）；公开仓库区分可运行的素体阶段、模块和后续工作流说明。[MIT 许可](https://github.com/houyu998/ai-character-studio/blob/main/LICENSE) 与 [UMA MIT 许可](https://github.com/umasteeringgroup/UMA/blob/master/LICENSE) 均不自动覆盖独立安装组件和第三方衣柜。
- [VRoid 样例许可](https://vroid.pixiv.help/hc/en-us/articles/4402614652569-Do-VRoid-Studio-s-sample-models-come-with-conditions-of-use) 按资产核对；[MetaHuman](https://www.metahuman.com/license) 遵循 Unreal Engine 许可；[Charakuru 许可](https://github.com/nanocle/Charakuru/blob/main/LICENSE) 限制二次分发和集成。仅参考其交互及生产流程，不导入随附素材或源码。

## 外部可比较任务与停止条件

不要拿不同拓扑的人体的原始交面数进行排名。屏幕滑块不是标准物理单位，
记录实际量体变化、姿态、软件和素材版本。对照未实跑，以下是验收计划。

| 任务 | MPFB 外部对照 | BAMS 对照 | 证据 |
| --- | --- | --- | --- |
| 小腿变化与袜口 | 冻结独立场景、已确权服装；同量级局部调整及重拟合，没有对应控制则标不可比 | E4 0/0.5/1 与 E5-D 独立袜；旧袜负控 | 相对各自基线的袜口/膝地标、厚度、内点、未知、未遮罩交面及有符号间隙 |
| 保存编辑与动作 | 当前姿态保留与旧 Action 重放分开，重开检查关键帧，不支持则标明 | 同一原生 .blend 保存、重开、往返属性及未见动作 | 角色与部件身份、重建范围、关键帧、反复编辑漂移 |
| 设计保持 | 正常重贴流程及所需人工补救 | 只为无法满足的原创服装结构约束继续研发 | 腰/袜口尺寸、裙褶身份、鞋楦轮廓、厚度；不能以整体膨胀或隐藏面作为清碰通过 |

成熟系统不要求单一通用适配器。角色分四种职责：身体 rest 造型、服装 fit
适配、动作 pose、局部 correction。身体、衣物设计、动画和修正分别可编辑。
优先复用 Blender 原生数据结构，保留课程 JSON 设计来源，报告 JSON 只记录
身份、结果和失效条件。若简单重贴/端点形态键已达实际要求，就不新增求解器。

## 首次接口验证

一个在 Blender 自定义属性中可见、AI 也可设置的 `calf_girth`，
0..1 对应 E4 rest 空间小腿径向 +0..8%。不用临时 Python 回调：
标准 SINGLE_PROP 驱动两份独立网格的形态键；人体及袜片共用真实
Anny 骨架与原生 LBS。肩、脸、腿长和腰口不随此局部控件修改；
后续腿长需继续复用 E4 rest-space 骨骼重定位，而非盲目用形态键。

仅使用 E4 原始 3mm 表面偏移袜片（开放、源点同权），不冒充独立
E5-D 袜筒。对照原袜未联动、端点线性联动、同一中间体型独立重新派生
三个条件，并实际保存重开，乱序改变属性和跳转原生 Action。
用原生三角化的身体以及袜片测量内点、非接触交面、未知与间隙。
没有隐藏人体面，也不以保存重开单项作为生产验收。

## 复现

沿用 [Anny 本地参考](../../../courses/skirt/variants/REAL-BODY-EXPERIMENT.md)。
不上传人体、派生网格、权重或 .blend；输出目录必须尚不存在。

```sh
blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P workbench/body-gt/probe_calf_avatar.py -- --self-test
python workbench/body-gt/probe_anny_reference.py --out local-reference
python workbench/body-gt/prepare_calf_avatar.py \
  --reference local-reference/anny_reference.npz --out local-slider
blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P workbench/body-gt/probe_calf_avatar.py -- \
  --reference local-reference/anny_reference.npz --slider-data local-slider/calf-avatar.npz \
  --out local-native --views
```

默认 .blend 在私有临时目录完成重开试验后清理，仅保留读数 JSON。
若自行加 `--keep-local-blend`，包含原始人体的本地文件不得分享或提交。
该脚本不是正式课程、不是网页前端，也不能用两种离散 Action 关键帧
代替全帧碰撞、独立袜筒、鞋底和褶皱设计约束。

## 原生实测（Blender 4.3.2）

- 保存重开后 7 组乱序动作端点与滑块 0 / 0.5 / 1 均无内点、接触、
  相交三角或未知点，227 个袜片顶点的最小外部距离约 2.9407mm。
- +8% 时旧袜片不联动产生 40 内点、90 相交三角，最大深度 1.234mm；
  实际断开 Blender 驱动并重放原 Action 复现同样的内点和交面数。
- 独立重新派生对照同样不交叉；0.5 滑块处，形态键插值与重新派生
  最大顶点偏差约 0.000705mm。说明在此有限局部形变范围内端点形态键足够，
  不能推广到腿长、曲面大变形、独立蒙皮或服装厚度。
- 与已有独立 NumPy LBS oracle 对比，原生人体最大误差 0.443μm，
  袜片 0.158μm；7 个合成驱动/保存重开的控制也通过。
- 仍需 E5-D 独立袜/靴、腰臀尺寸与裙片局部避让、全帧未见动作，
  以及 MPFB 同规格基线。若简单映射已达标，则不新增求解器或捏人平台。

后续：[Character01 原生下半身组装、重复编辑与独立袜筒实验](BODY-CHARACTER01-ASSEMBLY.md)。
