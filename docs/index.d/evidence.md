# 文档索引：实验与证据

[项目首页](../../README.md) · [返回索引总览](../INDEX.md)

> 本页是 `docs/INDEX.md` 的自动发现分区索引（由 `tests/test_docs.py` 汇总校验）；新增条目改这里，不改总览页。

| 文档 | 状态 | 职责 |
| --- | --- | --- |
| [BODY-LINE.md](../BODY-LINE.md) | 当前入口 | 人体与膝部整条线的结论页：E1-E9 素体、X1-X3 靴子三条路、R10-R12 膝部 26 份实验各摘一段结论，附索引表、关键图与失败记录；原文在 `docs/archive/body-line/` |
| [ZERO-RULE-LINE.md](../ZERO-RULE-LINE.md) | 当前入口 | 零规则 21 轮研究一张表：每轮的标题、关键测量与原文链接；原文留在 `docs/` 原位未搬（测试逐份读取） |
| [HOSTING-BENCH.md](../HOSTING-BENCH.md) | 实验记录 | 交付基线竞争实验：用真实网络数据决定视频与几何分块由谁交付，三路对照与测量口径 |
| [pleated-skirt-art/README.md](../../workbench/pleated-skirt-art/README.md) | 实验记录 | 按角色尺度拼的百褶裙：参数化裙身加独立腰头替换原 700 三角的 Skirt（原对象只隐藏不覆盖），不是把 n29 缩放上去 |
| [arachne-course/README.md](../../workbench/arachne-course/README.md) | 实验记录 | 把 Arachne 的 .arcd 操作翻成课程按键：每步保住顶点对应关系，让 film.py 能插值出操作过程而不是静帧轮播 |
| [FURNITURE-SCALE-AUDIT.md](../FURNITURE-SCALE-AUDIT.md) | 当前事实源 | 家具资产尺度审计：原生实测外廓、单位/整体缩放/结构比例三分归因（chair 必须改结构、lamp 可等比）、装配距离契约的穿透盲区 |
| [L0 代码→模型原型](../../workbench/l0-code-film/README.md) | 实验记录 | 原始 Blender 构建与代码同步纪录片：事件分段缓存、累计几何签名与复现 |
| [kitchen/README.md](../../workbench/kitchen/README.md) | 实验记录 | 日式现代厨房场景第一阶段：全房间可编辑 .blend、三套 Scene（白模/日景/夜景）与概念布局 |
| [sink-tutorial.md](../../workbench/kitchen/sink-tutorial.md) | 实验记录 | 水槽建模教程：圆角盆腔、排水孔与 1.2 mm 钢板厚度的原生 Blender 操作步骤 |
| [INPUT-FORMAT-NOTES.md](../INPUT-FORMAT-NOTES.md) | 研究资料（观点记录，未验证） | 第三方观点：三视图一致性差、不适合 AI 360° 理解，建议改用环绕视频 + 正面图；记录其采集方法、与本项目管线的边界，以及要变成可验证结论所需的三组读数 |
| [OP-RECORDER-SPIKE.md](../OP-RECORDER-SPIKE.md) | 实验记录 | 操作录制器可行性：Blender 无可用事后历史接口（四处实测为空），只能调用边界录制；只录 bpy.ops 的 13 步重放 9/13 且末态不同，补录修改器属性后 13/13 一致；1847 步课程标题等意图信息仍须人写 |
| [COLLAR-KNOWLEDGE.md](../COLLAR-KNOWLEDGE.md) | 研究资料 | L7 折叠领与翻边知识专项：折叠截面（立领/翻折/翻领面）沿实测领线扫掠、根部承载区穿透语义、开放前襟 vs 闭合环拓扑、换参考帧的袖口迁移、4 个负控与统一 JK 穿戴实测 |
| [GARMENT-FIT.md](../GARMENT-FIT.md) | 研究资料 | 基础 JK 服装贴合体检：把 407 对服装×身体相交按「开口穿越 / 内衬层 / 外表面穿透」三分类，证明 335 对里只有 6 对是缺陷，并据此改写配件门禁口径 |
| [CURVE-KNOWLEDGE.md](../CURVE-KNOWLEDGE.md) | 研究资料 | L5 飘带 / L6 二次元发束的空间曲线与自由曲面知识专项：原生 Curve 中心线+截面 profile、扭转/收尖/自交门禁与统一 JK 穿戴实测 |
| [BEDROOM-BED.md](../BEDROOM-BED.md) | 实验记录 | 卧室系列 01：真实尺度双人床（排骨架/床头板）+ 枕头三路与被子两路软体对照 + 与已发布床头柜/台灯的同框装配契约；Bed 05 收尾（被子烘焙/放样/缝边、程序化木纹与织物）与「脚本转教程」可行性 |
| [zero-rule-experiment.md](../zero-rule-experiment.md) | 当前事实源 | 零规则课程影子语义实验：chair / desk / nightstand 的盲测缺陷、合法变体误报、零声明覆盖率与 PCHIP 边界 |
| [zero-rule-stress.md](../zero-rule-stress.md) | 当前事实源 | 零规则通用语义压力实验：几何/表示不变性、反事实连续变化与不确定性边界 |
| [zero-rule-topology-stress.md](../zero-rule-topology-stress.md) | 当前事实源 | 零规则第三轮压力实验：实体关系（接触/浅穿透/深嵌入/间隙）、非凸壁厚与结构角色 |
| [zero-rule-perf.md](../zero-rule-perf.md) | 当前事实源 | 零规则检测器统一性能基准：模型数、冷/热缓存、P50/P95 与成本分解 |
| [zero-rule-round4-stress.md](../zero-rule-round4-stress.md) | 当前事实源 | 零规则第四轮盲区与反事实压力实验：完全包含/尺度稳定、开放与非流形壁厚覆盖、装配反事实与跨模型盲测 |
| [COUNTERFACTUAL-R5.md](../COUNTERFACTUAL-R5.md) | 实验记录 | 第五轮 Semantic Detail Inset 细节表达反事实对照：高倍率 vs 1-ring 上下文的真实帧、几何 proxy 与四维教学评价初判 |
| [CLIP-AB-R6.md](../CLIP-AB-R6.md) | 实验记录 | 第六轮连续片段 A/B 教学验证：三案例 4.3–4.4s 并排视频、逐帧等价/连续追踪、显示上采样与原生细节区分及零额外 GPU 渲染成本投影 |
| [INSET-PROD-PREVIEW-R7.md](../INSET-PROD-PREVIEW-R7.md) | 实验记录（2026-12-22） | 第七轮 add_inset 单步生产预览原型：编码前真实布局/操作卡预检、面板外生产一致性与第六轮参考像素差异、零额外 GPU 渲染的边际成本投影；默认生产路径未改 |
| [INSET-COURSE-PREVIEW-R8.md](../INSET-COURSE-PREVIEW-R8.md) | 实验记录（2026-12-22） | 第八轮 Goblet 全课程 opt-in add_inset 方形分享预览：35 步/2931 帧批量编码、未触发步骤字节一致、面板外 323/323 一致、同轮墙钟 +1.294%；默认生产路径未改 |
| [INSET-PREVIEW-PACKAGE-R9.md](../INSET-PREVIEW-PACKAGE-R9.md) | 实验记录（2026-12-22） | 第九轮 Goblet opt-in add_inset 可播放预览包与清单：35 条分步 + full.mp4 + manifest/使用说明，非空目录拒绝覆盖；默认生产路径未改 |
| [zero-rule-identity-stress.md](../zero-rule-identity-stress.md) | 当前事实源 | 零规则第五轮结构身份与角色不变性实验：连通分量对象组织不变性、角色稳定性、四态适用范围、薄壳测量边界与最坏模型 P95 |
| [zero-rule-geometry-identity-stress.md](../zero-rule-geometry-identity-stress.md) | 当前事实源 | 零规则第六轮几何结构身份反事实实验：焊接/布尔并集角色丢失、拓扑表示不变性、整体旋转/重力/悬挂/倾斜支撑、碎片与微小间隙容差带 |
| [zero-rule-structure-fix-stress.md](../zero-rule-structure-fix-stress.md) | 当前事实源 | 零规则第七轮结构不变性修复：精确接触图消除旋转 AABB 假邻接、复合承载面簇总面积选择、54 姿态扫描与剩余边界 |
| [zero-rule-unseen-model-audit.md](../zero-rule-unseen-model-audit.md) | 当前事实源 | 零规则第八轮未见模型盲测：cable-tray / dual-axis-lamp / folding-stand 的结构检查适用边界，9 个结构性 fail 改为 not_applicable |
| [zero-rule-dual-frame-stress.md](../zero-rule-dual-frame-stress.md) | 当前事实源 | 零规则第九轮双帧语义：体坐标固有结构 vs 重力承载分别报告，18 例固有保持、12 倾斜例两帧角色全部不同 |
| [zero-rule-overhead-attachment-stress.md](../zero-rule-overhead-attachment-stress.md) | 当前事实源 | 零规则第十轮上方附着链关系：`overhead_attachment` 补充结构检查覆盖四态，不改写原四个下方支撑结构结论 |
| [zero-rule-internal-structure-probe.md](../zero-rule-internal-structure-probe.md) | 当前事实源 | 零规则第十一轮独立研究原型：单一焊接/并集网格内的体素区间分区、结构角色、接触关系与三角面见证；未接入正式判定 |
| [zero-rule-geometry-representation-study.md](../zero-rule-geometry-representation-study.md) | 当前事实源 | 零规则第十二轮独立几何表示研究：身体坐标系任意旋转、薄壳表面采样、8连通曲面分区与多证据账本、负向盲测；未接入正式判定 |
| [zero-rule-structure-stability-study.md](../zero-rule-structure-stability-study.md) | 当前事实源 | 零规则第十三轮结构身份稳定性研究：跨分辨率一致率 S、区域→组件聚合（保留见证）、曲面承载几何证据且不抢判角色；未接入正式判定 |
| [zero-rule-representation-invariance-study.md](../zero-rule-representation-invariance-study.md) | 当前事实源 | 零规则第十四轮表示不变性研究：任意非轴旋转/平移/重三角化/细分/分辨率/仅表面采样扰动矩阵；规范平面坐标架与歧义记录；未接入正式判定 |
| [zero-rule-multiscale-invariance-study.md](../zero-rule-multiscale-invariance-study.md) | 当前事实源 | 零规则第十五轮跨表示/跨采样/跨分辨率结构身份研究：网格表达扰动矩阵、多尺度结构共识（保留冲突与 withheld）、候选坐标架歧义与拒绝判定；未接入正式判定 |
| [zero-rule-trustworthiness-study.md](../zero-rule-trustworthiness-study.md) | 当前事实源 | 零规则第十六轮共识与表示实验可信度修复：缺失尺度拒绝/重复分辨率拒绝、右手 SO(3) 候选坐标架、共形 red-green 细分与 T-junction/Hausdorff 合法性、组件匹配反事实与高分辨率多相位对照；未接入正式判定 |
| [zero-rule-consensus-adjudication-study.md](../zero-rule-consensus-adjudication-study.md) | 当前事实源 | 零规则第十七轮共识裁决研究：证据化 split/merge 覆盖模式政策、8 场景受控合成真值对照、12 模型真实影响与多尺度相位共识检验；未接入正式判定 |
| [zero-rule-phase-stratified-study.md](../zero-rule-phase-stratified-study.md) | 当前事实源 | 零规则第十八轮相位分层共识稳健性审计与 grid-supersample 相位平滑实验：合成相位翻转/消失场景、12 模型 res16/24 相位分层影响、六模型 supersample 混合结果；未接入正式判定 |
| [zero-rule-phase-failure-anatomy-study.md](../zero-rule-phase-failure-anatomy-study.md) | 当前事实源 | 零规则第十九轮网格相位失效解剖与近阈值角色不确定性审计：12 模型 res16/24 相位对的占用/角色/接触/组件漂移解剖、opt-in `role_margin` sweep 与退化解警示；未接入正式判定 |
| [zero-rule-phase-partition-study.md](../zero-rule-phase-partition-study.md) | 当前事实源 | 零规则第二十轮网格相位区域切分失稳解剖与全局容差探针：精确体素重叠 split/merge/孤儿分类、稳定 1:1 角色翻转归因、interval tolerance=0 全模型对照；未接入正式判定 |
| [zero-rule-robust-extent-study.md](../zero-rule-robust-extent-study.md) | 当前事实源 | 零规则第二十一轮 opt-in 稳健区域几何描述子：按轴修剪分位 extent/fill sweep、未解析比例守卫与受控合成检查；未接入正式判定 |
| [R7-INTEGRATED.md](../R7-INTEGRATED.md) | 当前事实源（2026-12-22） | 第七轮总收口：渐进加载与随机访问、几何编码基准、实践工作台、受控课程输入与统一文档契约；含真实 Chromium 指标、三路取舍与未达项 |
| [R7-A-PROGRESSIVE.md](../R7-A-PROGRESSIVE.md) | 实验记录（最终口径见 R7-INTEGRATED） | A 路渐进加载与随机访问：分块编排、按需加载、LRU/预取、重建一致性；旧数字以总收口为准 |
| [R7-B-CODEC.md](../R7-B-CODEC.md) | 实验记录 | B 路命令重放与混合几何编码基准：无损/有损方案对比与不替换现有传输的结论 |
| [R7-C-PRACTICE-LAB.md](../R7-C-PRACTICE-LAB.md) | 实验记录（最终口径见 R7-INTEGRATED） | C 路实践面板：几何差分、目标对照、G/S/R 参数试验、章节导航与只读降级 |
| [BODY-SDF-EXPERIMENT.md](../archive/body-line/BODY-SDF-EXPERIMENT.md) | 实验记录（2026-12-22） | 体素/SDF 人体路线单腿复现：解析 SDF+marching cubes 对 Anny 参考腿，一次性先验 vs 参考拟合两路指标、语义关节漂移与拓扑风险 |
| [BODY-GT-PROBE.md](../archive/body-line/BODY-GT-PROBE.md) | 实验记录（2026-12-22） | 人体素体 GT 探针：Anny 0.6.2 可运行性与四边面素体数据、引擎缺基网格入场命令的兼容边界、tools/body_metrics.py 参考度量闭环与灵敏度自对照；未接入课程/引擎 |
| [BODY-GT-E1.md](../archive/body-line/BODY-GT-E1.md) | 实验记录（2026-12-22） | 人体素体 E1 参数盲测：隐藏 Anny 形态参数、absolute/aligned 两口径恢复、参数补偿(weight 错 0.32 仍 1.2 mm²)与 age-height 共线 0.978 |
| [BODY-GT-JACOBIAN-SVD.md](../archive/body-line/BODY-GT-JACOBIAN-SVD.md) | 实验记录（2026-12-23） | Anny phenotype Jacobian SVD：灵敏度差 66×、归一化后 σ_min 0.082-0.092（age-height 对消）、有效自由度 4-5/6、17 维粗量体坐标不更良态 |
| [BODY-GT-E1-OPTIMIZER.md](../archive/body-line/BODY-GT-E1-OPTIMIZER.md) | 实验记录（2026-12-22） | E1 优化器对照：仅用表面几何（可微 ICP Chamfer / 采样 Chamfer Powell / IoU+Chamfer Powell / 顶点 L2 oracle）恢复隐藏 phenotype 参数；可微 Chamfer 3/3 到 L2 0.007–0.020，Powell 停在补偿解；度量新增 --bands 分带 |
| [BODY-GT-E4-DIRECT-CONTROLS.md](../archive/body-line/BODY-GT-E4-DIRECT-CONTROLS.md) | 实验记录（2026-12-23） | E4 网格空间直接语义控制：腿长/小腿围/肩宽三个保拓扑形变场，18 个量体零泄漏、顶点 Jacobian 正交 cond 1.0、灵敏度差 64×、绑定姿态未验 |
| [BODY-REVIEW-FIXES-2026-12-23.md](../archive/body-line/BODY-REVIEW-FIXES-2026-12-23.md) | 实验记录（2026-12-23） | 代码审查修复：SVD 弱方向换回原始参数空间（weight 主导）、量体真实条件数、列归一化预条件重跑（未一致改善）、E4 rest 空间骨骼重定位 + Blender LBS 0.0005 mm 数值一致；Route C 真人与关节变形质量仍未做 |
| [BODY-GT-E3.md](../archive/body-line/BODY-GT-E3.md) | 实验记录（2026-12-23） | E3 拓扑迁移：风格化 SDF 腿为目标，Anny 四边面腿拓扑做 SDF 残差+ARAP 约束拟合；对照 6 参数 phenotype（IoU .90/.85、残差 4.74mm）；迁移后 IoU .979/.968、残差 0.815mm、同拓扑同顶点顺序、40° 屈膝 0 翻转；足部 32 翻转源于 SDF 无脚趾 |
| [BODY-GT-E1-CROSS.md](../archive/body-line/BODY-GT-E1-CROSS.md) | 实验记录（2026-12-23） | E1 交叉靶：上一会话失败的四参数目标 × 可微 ICP-Chamfer × 随机初值；中性/随机 400 步 6/7 恢复（L2 0.007–0.033），random_1 需 1200 步（0.014）；原 m² 路线 7/7 补偿，RMS mm 变体 2/7；归因优化器+损失缩放+对应关系 |
| [BODY-GT-E5-INDEPENDENT-SOCK.md](../archive/body-line/BODY-GT-E5-INDEPENDENT-SOCK.md) | 实验记录（2026-12-23） | E5 独立过膝袜筒 + 三种独立权重转移 + 三角级穿插验收（surface_interp 0 相交 0 自交、间隙 0.26 mm；B 旧袜 5.7/12.2 mm）；§7 E5-D：D 组（Laplacian 权重平滑 + DQS）设计档 静态 3.97 / 动态 3.02 mm、0 相交 0 自交、拉伸 1.79/0.53，靴筒泛化 动态 4.18 mm；贴体档动态 1.79 mm |
| [F1-ASSEMBLY-CONTRACT.md](../F1-ASSEMBLY-CONTRACT.md) | 当前事实源（2026-12-23） | F1 跨物体装配契约：章节 relations 表面距离测量、正式课程关系、16mm 负控、BVH 性能与复现命令 |
| [BODY-GT-E3-QUALITY.md](../archive/body-line/BODY-GT-E3-QUALITY.md) | 实验记录（2026-12-23） | E3 质量验收：足部三目标（椭球 32 翻转 / 加五趾 54 / 独立模板 0，模板前掌仍窄 6.1mm）；E3.2 质量扩展（模板 p95 长宽比 5.94、翘曲 23.5°、Jacobian p95 1.62、自交 0）；截断环阶梯审计与探针压塌边；E3.3 膝 40/60/90、踝四向、组合姿态全部 0 翻转 0 自交 |
| [BODY-FOOT-LAST-EXPERIMENT.md](../archive/body-line/BODY-FOOT-LAST-EXPERIMENT.md) | 实验记录（2026-12-23） | B 路实验 D：Anny 真实脚→袜壳→可复用鞋楦（五趾合并包络、高跟 pitch）→短靴/低帮派生；3 体型×左右脚，非流形/退化/自交/三角相交/内点全 0 |
| [SOCKBOOT-RELIABILITY.md](../SOCKBOOT-RELIABILITY.md) | 实验记录（2026-12-23） | C 路工程可靠性：Cursor Pivot 根因（几何正确、修 G 引导）、UV 2K 探针、Anny 权重 E0–E3 与三层精确穿模/动态步态/四类负控、门禁排序口径 |
| [BODY-CHARACTER-EDIT-EXPERIMENT.md](../archive/body-line/BODY-CHARACTER-EDIT-EXPERIMENT.md) | 实验记录（2026-12-23） | 成熟角色创建参考与 E4 原生滑块、袜片联动、Action 重开对照 |
| [BODY-GT-E6-FULLBODY.md](../archive/body-line/BODY-GT-E6-FULLBODY.md) | 实验记录（2026-12-23） | E6 完整人体局部拟合无切割：A 0翻转/1.18mm、腿外0位移/边界0；B足部低ARAP 8翻转；C 语义预形变 3翻转/1.61mm/极端面18未胜A；极端四边面与Blender原生LBS+细分验证（趾根2个>90°翘曲）；E5袜筒静态0穿插、膝90 178穿插80自交动态失败 |
| [BODY-GT-E7-KNEE.md](../archive/body-line/BODY-GT-E7-KNEE.md) | 实验记录（2026-12-23） | E7 膝部变形质量（含姿态方向审计）：旧 E7 写死 world X=-angle 为过伸已作废，Anny 原生 local-bone +X 确认屈膝；正确屈膝下原 Anny/E6 90° s2_min .059/.066；DQS oracle 0.0003mm；CS 60°好/90°折叠；helper 90° s2_min .277 但外膝 s1_max 2.858；PSD helper@90+LBS@120 回退；SurfaceDeform 袜筒 60°自交324、120°穿入-9.19mm |
| [BODY-GT-E8-KNEE-TARGET.md](../archive/body-line/BODY-GT-E8-KNEE-TARGET.md) | 实验记录（2026-12-23） | E8 膝部目标形态与袜筒变量隔离：MPFB 2.0.18 可无头运行但无默认膝部姿势修正；Blender 原生膝前/外 mask Corrective Smooth 做 T2 120° 目标（90° s2_min .066→.191、s1_max 2.352→1.581，120° s1_max 2.594→1.824），`e8_hero.blend` 可编辑连续屈膝；袜筒 gap/厚度/SD 拆分：gap 决定低角度穿体、wall 影响高角度应变、SD 把 60° 失败从穿体 38 改为自交 125，所有 gap 90° 仍自交 248–511 |
| [BODY-GT-E9-KNEE-EASE.md](../archive/body-line/BODY-GT-E9-KNEE-EASE.md) | 实验记录（2026-12-23） | E9 骨架推导屈膝轴 + 袜筒膝窝余量：由左右髋连线推导 lateral hinge（本 rig `[1,0,0]`、与 world X 踝点差 0.000mm，可迁移到旋转/摆髋角色）；后膝 0–4mm 余量在 60° 把间隙 −0.395→+0.114mm、相交 38→0，但 90° 反而 −2.86→−4.10mm、自交 303→378；90°/120° 折叠对 gap/wall/ease/SD 全部不敏感（90° 248–672、120° 799–883）；含内表面法向朝内必修 4556/8960 的方法学坑 |
| [CHARACTER-ASSET-INVENTORY.md](../CHARACTER-ASSET-INVENTORY.md) | 证据快照（2026-12-23） | 人物资产盘点：本仓库只跟踪 7 个 `.blend`（全是课程/道具，无角色头）；本机扫描 2,178 个模型（9.55 GiB，104 VRM / 149 GLB / 1,896 blend），34 个带面部形态键、197 个带骨架；R9 三角色 9 个产物字节数与旧记账逐字节一致（各 99 关节、`Face.baked` 形态键）；`tools/character_asset_inventory.py` 可复跑 |
| [BODY-R10-KNEE-BASELINE.md](../archive/body-line/BODY-R10-KNEE-BASELINE.md) | 实验记录（2026-12-23） | R10 R 线（VRoid 99 骨 `jk-girl-unified`，Body 4,648 v）膝部基线：骨架推导铰链轴 `[1,0,0]`、清零保存姿态漂移 0.00006mm、20° 踝后移 57.5mm/抬升 32.2mm 定符号；60° `s2_min 0.028`（3.9% 三角 <0.3）、90°/120° 膝带自交 **36/30 对**、120° `s1_max 1.782`（Anny 2.594）；自交判定抽到 `tri_intersect.py` 并修掉 E3 体素 SAT 漏报（E9 hero 60° 复算 198 不变） |
| [BODY-R11-KNEE-CORRECTIVE.md](../archive/body-line/BODY-R11-KNEE-CORRECTIVE.md) | 实验记录 | 把 E8 的膝部修正搬到 R 线：双键（60°+90°，CS 0.9/10）让 60° 膝带 `s2_min` 0.028→**0.457**（16×）、`<0.3` 占比 3.9%→0、90° 自交 36→24，30°/120° 逐位不动；代价是 `s1_max` 1.577→2.031（渲染上是膝窝鼓包）。膝带仅 140 顶点/230 三角 → 判定为**拓扑受限**，下一步是加环而非继续调掩码；另记录三条否掉路径（只修膝前 s1_max 5.4、空间羽化、Laplacian 平滑 delta）与三个实现坑（`pose@inv(rest)ᵀ` 1,920 mm、形态键需存原始网格、骨架空间 566 mm 幽灵位移） |
| [BODY-R12-KNEE-SKINNING.md](../archive/body-line/BODY-R12-KNEE-SKINNING.md) | 实验记录 | 四条路同口径对决：① 一级 Catmull-Clark 细分（4,648→24,718 顶点、膝带 230→1,401 三角）**让折叠更糟**（60° 自交 0→44、90° 36→99）；② Armature 的 Preserve Volume（对偶四元数，一个勾选项）把 60° 从 `.028` 抬到 `.066` 且自交保持 0，配 60/90° 修正键到 **`.384` / 0 自交**、90° 自交 36→**3**；③ 鼓包 `s1_max 2.21–2.26` 与修正强度无关（0.25→0.9 扫描稳定）→ 判定几何性而非参数性；④ R11 立的验收三条件无配置可全满足，给出「只开 DQS」与「DQS+键」两个可交付选项 |
| [CHARACTER-REUSE-PREREQS.md](../CHARACTER-REUSE-PREREQS.md) | 实验记录 | 角色脚本跨云端复用实测：`git archive` 纯克隆 118MB 只有 9 个课程 `.blend`、0 VRM/GLB（"仓库里没有角色"的物理原因）；膝部脚本资产改名换路径后五档读数逐位相同；R9 从模板 72.8s 生成 3 角色（57 键、GLB 回读通过、颌宽 111.31/100.75/128.82 与原始一致），但 `--factory-startup` 无 VRM 插件→未出 `.vrm` 且如实报 `vrm.ok=false`；R9 写死 `Face/Hair001/Body/Armature` 只接受该模板族 |
| [BODY-CHARACTER02-CONTROLS.md](../archive/body-line/BODY-CHARACTER02-CONTROLS.md) | 实验记录（2026-12-23） | 独立腰围与裙长、真实袜筒形态键、原生髋驱动、上身局部拟合负控 |
| [BODY-CHARACTER01-ASSEMBLY.md](../archive/body-line/BODY-CHARACTER01-ASSEMBLY.md) | 实验记录（2026-12-23） | 原生下半身组装、独立袜筒 DQS、反复适配漂移与上身摆位负控 |
| [F2-ASSEMBLY-REPAIR.md](../F2-ASSEMBLY-REPAIR.md) | 当前事实源（2026-12-23） | F2 装配契约驱动资产修复：三路线量化对照、folding-stand 轴座、spiral/fan 几何修复、负控与语义台账核查 |
| [SOCKBOOT-WEARABLE-SET.md](../SOCKBOOT-WEARABLE-SET.md) | 实验记录（2026-12-23） | D 路可穿戴套装：Anny 人体 + E5-D 过膝袜/靴筒(DQS) + B 短靴 + JK 裙，12 帧真实骨骼行走、9 张截图、逐帧三层精确穿模与踝接口 1171 对未清风险 |
| [ROADMAP-R-EXPERIMENTS.md](../ROADMAP-R-EXPERIMENTS.md) | 实验记录（2026-12-23） | R 系列方向性收敛与外部能力替代：A/B/D 冻结、C 扩验收；双轨验收（技术 JSON + 创作人工评价）、核心验收任务 8 步、停止条件分层与治理上限；screening v2 把 R2 拆为 R2a（CC0 VRM 直接导入，P0 已测）/R2b（VRoid 原生，deferred_env），新增 R4a/R5（P1）；MPFB/VRoid/Anny 互补 |
| [R2A-VRM-IMPORT.md](../R2A-VRM-IMPORT.md) | 实验记录（2026-12-23） | R2a CC0 二次元 VRM 导入 + 真实编辑：JK 少女 19,654 v / 26,794 f、99 骨、56 表情；精确自交 24,560（20 近接触/24,515 跨壳/25 同壳，客观命名）；MToon+EEVEE 5 视角正确二次元外观；原生按材质槽拆 5 对象（11/11 校验，完整人体无 Body Mask）；刘海 −15%、裙 +5 cm、参数化不对称蝴蝶结（bow_asym 重放）、12 帧行走 + 逐帧穿模；R5 对称/不对称领结 172/172、133/133；剩余缺口：袜为皮肤贴图、短靴未并入 R2a 成品；第三轮统一角色 `build/round5/jk-girl-unified.blend`（R2a+V02 短靴/新发束/纹理过膝袜 248,066 texel、Boot 各 1,480 v、VRM 往返 17.45 MB/99 骨/57 形态键、Mesh2Motion CC0 34 帧步行重定向；boot-sole 课程靴直接适配负结果 133 对皮肤交面未采用）; §21 round4 并行分支：V02 短靴 + 课程饰带/扣件，rest + 12 帧新接触全 0、既有对象指纹不变（尚未并入统一文件/M2M 步态）；R6 观感改善 `build/round6/jk-girl-polished.blend`（3 束黑发 MToon 发片 160 v/142 f、V02 鞋面+分层鞋底/饰带 trim、过膝袜白斑三层根因定位→1,876 面超采样重绘 1,004,058 texel+MatCap 清零、地面网格行走 mp4/gif） |
| [GATE-PERF.md](../GATE-PERF.md) | 当前事实源（2026-12-23） | 门禁性能优化：A 并行/ B 内容寻址缓存 / C Blender 启动评估、4-worker 冷门禁 9.13min 与热缓存 6s、未达目标与风险 |
| [R2-VROID-CC0-EDITABILITY.md](../R2-VROID-CC0-EDITABILITY.md) | 实验记录（2026-12-23） | R2 降级子路线实跑：CC0 VRoid AvatarSample E → lochara 0.1 build/check → Blender 5.2.5 VRM Add-on 4.10.5；0 GPU/0 API/0 人工，首个角色 23.1 s、VRM 5/5 局部编辑往返持久、156 骨/41 形态键/31 spring；GLB 纯三角面/45,506 自交/UV 图集复用，非完整 MakerMark |
| [BODY-GT-E6-SOCK-SYSTEM.md](../archive/body-line/BODY-GT-E6-SOCK-SYSTEM.md) | 实验记录（2026-12-23） | E6 全袜（连续局部坐标系 74 站×56 段，含脚跟/脚背/袜尖，16,576 三角）+ 逐环局部间隙反馈 + 权重 k 扫描/DQS/姿态矫正（D2C 4.01 mm、0/0）+ 低面数消融（4.8k 可达但 48 自交，3.2k 不合格）+ 3 体型×75 姿态扫描（flex≥40° 失效）+ Blender Preserve Volume≡DQS 0.0012 mm + JK 裙/袜/靴筒角色渲染 |
| [VRM-TEMPLATE-ECOSYSTEM.md](../VRM-TEMPLATE-ECOSYSTEM.md) | 实验记录（2026-12-23） | VRoid 自动化/VRM 模板编辑生态调查：4 个非官方 MCP（Windows/Wine 2.14.0）、VRM 保留/丢失边界、开源生成/头发/服装项目筛选；CC0 VRM 模板 7 项 Blender Python 编辑 25.8 s、0 API、VRM 回读保留 99 骨与 2 自定义形态键，刘海启发式非生产级 |
| [BODY-GT-X1-NATIVE-WORKFLOW.md](../archive/body-line/BODY-GT-X1-NATIVE-WORKFLOW.md) | 实验记录（2026-12-23，探索） | X1 成熟服装流程对照（30 min）：单层袜+Solidify 与 E6 双层同拓扑（外壁 0.0012 mm）；裙改躯干主导权重+静止 Shrinkwrap 外侧 4 mm，穿出射线 128→49；靴=靴筒+袜壳派生鞋面（包脚，袜尖仍小穿出）；D/E 未跑 |
| [BODY-GT-X2-ARTIST-BOOT.md](../archive/body-line/BODY-GT-X2-ARTIST-BOOT.md) | 实验记录（2026-12-23，探索） | X2 美术师式靴子参数化探针：鞋楦(脚实测+余量)+鞋面(超椭圆放样)+鞋头帽/后跟围条面板+外底/后跟块+沿条+靴筒+靴口滚边+Subsurf，6 参数变体换高筒厚底靴；未绑定未姿态测试 |
| [HAIR-STRAND-STYLING.md](../HAIR-STRAND-STYLING.md) | 实验记录（2026-12-23） | 发束专业造型小实验：Hair001 264 组件/160 环带发卡，Face/EyeIris 相对几何选 28 刘海卡；独立形态键长度 0.8496×（宽1.0/厚0.9935）、宽1.2×（长1.0）、卷10°；亮度改色 0% 硬截断 vs 旧法 4.73%/21.82%；23.25 s、0 API，视觉对照旧缺口/新齐刘海 |
| [BODY-GT-X3-BOOT-LANES.md](../archive/body-line/BODY-GT-X3-BOOT-LANES.md) | 实验记录（2026-12-23，探索） | X3 靴子三路建模竞争（同一 E6 右脚 + D4 姿态）：A 传统挤出 226v 单连通件→11k f、静止袜穿出 160/3696 最大 9.1mm；B 修正参数化（真鞋腔/实测驱动/按面心分区）108k f、113/3696 最大 1.0mm；C VRoid CC0 短靴 476v/724 tris 有 UV 无四边面，外观最成熟但尺度不同未穿戴；附 blend/三视图/线框/剖面/穿戴图 |
| [randoseru README](../../workbench/randoseru/README.md) | 实验记录（2026-12-23，探索） | Randoseru 书包产品研究 01：260×200×340mm、4mm 壁厚可编辑外壳（开口+内胆+隔层+侧袋+L 形翻盖+锁扣+滚边+提手+肩带），三 Scene（闭合/开口/人体代理试背）与原生构建脚本 |
| [ESPRESSO-GROUP-TRANSFER.md](../../workbench/arachne-course/ESPRESSO-GROUP-TRANSFER.md) | 实验记录 | N22 多件装配复制与原配方等价验证 |
| [FAN-RADIAL-TRANSFER.md](../../workbench/arachne-course/FAN-RADIAL-TRANSFER.md) | 实验记录 | N25 三叶/四叶原生旋转阵列迁移 |
| [LAMP-FLUTE-TRANSFER.md](../../workbench/arachne-course/LAMP-FLUTE-TRANSFER.md) | 实验记录 | N23 周期轮廓与独立装饰迁移 |
| [RADIO-ARRAY-TRANSFER.md](../../workbench/arachne-course/RADIO-ARRAY-TRANSFER.md) | 实验记录 | N24 八至十二枚刻度与间距约束 |
| [SKIRT-TRANSFER.md](../../workbench/arachne-course/SKIRT-TRANSFER.md) | 实验记录 | N29 16 褶到 12 褶原生迁移 |
| [CHARACTER-WHITE-MODEL-KNOWLEDGE.md](../CHARACTER-WHITE-MODEL-KNOWLEDGE.md) | 研究资料 | 角色白模教程来源、知识迁移与三组原生实测，分离造型验收与后续阶段 |
| [FACE-SHAPING.md](../FACE-SHAPING.md) | 实验记录（2026-12-23） | 脸型研究：MPFB 实跑 15 个 CC0 face targets（cheek-volume 210v/9.46mm、chin-width 142v/5.11mm、head-diamond 645v/22.42mm）+ 3 套预设；CC0 VRM 用 3 个独立形态键（Oval/SharpV/RoundYouth）只改 Face_00_SKIN，下颌宽 119.95→111.31/100.75/128.82 mm，眼唇眉/57 表情键/材质/拓扑零变动，非皮肤位移 0；3/4 视角检查并修正与侧鬓碰撞，总 42.03 s |
| [MODELING-KNOWLEDGE.md](../MODELING-KNOWLEDGE.md) | 实验记录（2026-12-23） | 基础三维建模知识专项：星形发卡/镂空金属扣等四件可穿戴资产的几何验证、试穿与知识迁移证据 |
| [FACE-SLIDERS.md](../FACE-SLIDERS.md) | 实验记录（2026-12-23） | 7 脸型键 + 4 眼型键；原始 v1 预设数据未验证 Blender 滑块范围；独立 V06 原生复核修正截断，六预设/27 组合/存档重开求值一致，BigRound 与眨眼的交叉项仍为试验。原 R2a GLB/VRM 重新导出待验证 |
| [FACE-CHARACTERS.md](../FACE-CHARACTERS.md) | 实验记录（2026-12-23） | 三角色：13 键（7 脸型+4 眼型+2 眉毛）组合出 SweetOval/CoolSharp/GenkiRound；下颌 100.8/111.3/128.8 mm、眼高 44.5/56.9/55.2 mm、眼距 15.9/14.7/27.7 mm；欧氏 6-20 vs 2-18 相关 0.99/最大差 1.92 mm，Dijkstra 相关 0.81/94 顶点/6.52 mm；转头 18°+眨眼、歪头 12°+微笑可动画；滑块范围显式覆盖负值、原生求值最大误差 0.0003 mm；GLB/VRM 回读 70 键；63.3 s |
| [KITCHEN-ASSEMBLY-K1.md](../KITCHEN-ASSEMBLY-K1.md) | 实验记录 | 水槽地柜，真实龙头回放、原位加宽、接触与门板扫掠采样 |

| [KITCHEN-ASSEMBLY-K2.md](../KITCHEN-ASSEMBLY-K2.md) | 实验记录 | 晨光厨房，L 形装配、局部轴改宽、门轴冲突负控与实际成片 |
| [headless-comparison/README.md](../../workbench/headless-comparison/README.md) | 实验记录 | 同一水槽三路线，原生几何、外部录制、按需多视角及缺陷负控 |
| [R9-CHARACTERS.md](../R9-CHARACTERS.md) | 实验记录（2026-12-23） | R9 三角色独立交付：身份位移烘焙进 Basis + 全部键（70→57 键，rest 误差 0.000179 mm、Joy/Surprised/Blink ≤0.000226 mm），GLB/VRM 回读均 57 键、rest 包围盒偏差 0；发型重组成 bob 6762 v / long 10028 v / side 8679 v（含 Bezier 呆毛），发色粉/藏青/暖栗、虹膜紫/灰蓝/翠绿；改色需亮度重建 + MToon Shade Color（仅改 Base Color 无效）；去色轮廓 IoU 0.924–0.971、躯干重合差异全在发区；24 帧转头 15°+眨眼+微笑 mp4；179.9 s |
| [STUDY-CORNER.md](../STUDY-CORNER.md) | 实验记录（2026-12-23） | S1 书房角：五件课程资产原生 Append 装配；场景门禁 9 项全 pass（删了只量距离的假通过，补 `chair_faces_desk`——椅子此前装反 180°，靠背朝桌）；人体尺规三身高×有垫/无垫：0.48 座高＋0.76 桌面为「高个」组合（1.82 全达标、1.70 大腿 14.9° 需脚踏）；同轮发现腰椎无支撑并给课程加第 11 章腰椎横档 0.29×0.03×0.06 @0.66–0.72 |
| [R10-SWEETOVAL.md](../R10-SWEETOVAL.md) | 实验记录（2026-12-23） | R10 单角色美术返工：粉 bob 由两层连续幕布（各 144×30 环）+ 27 根尖头发束生成（13560 v、发梢 1326.5 mm、Solidify 6 mm、内层壳暗材质给出发间阴影）、珍珠发夹为唯一新增非头发几何；自建 256×512 发色 albedo（发根暗部 + 波浪天使环 + 三频发丝）；虹膜 floor 0.30 保住瞳孔高光；服装走 MToon 因子（floor≤0.30 才不糊）；自然站姿上臂 62° + 2 秒待机 mp4（12 fps、13 帧）；57 键与 VRM 导出保持；156.8 s、6 张对照图；附 4 章 16 步 hair-bob 教程（check + preview geometry OK） |
| [workbench/glasses/README.md](../../workbench/glasses/README.md) | 实验记录（2026-12-23） | 可编辑无框圆眼镜资产研究：镜框/镜片/鼻梁/鼻托/铰链/镜腿/腿套分件，正面宽 122 mm、镜片 52×41 mm、鼻梁 18 mm，含中性头模比例对照（非角色佩戴验收） |
| [R11-COOLSHARP.md](../R11-COOLSHARP.md) | 实验记录（2026-12-23） | R11 生成器复用验证：几何/材质/渲染抽成 `character_hair.py`，R10 改导入后 13560 v / 1326.5 mm / VRM ok 数值不变；仅换 `hairline_fn`（56°→102°）、`drop_fn`（28→150→405 mm）、锁表与配色即得 CoolSharp 长直发——两层壳 + 18 锁、13380 v、发梢 1031.0 mm、藏青 albedo + 钢蓝虹膜 + 红领结；57 键、VRM ok、113.2 s 含 13 帧待机 mp4；记录脸侧锁过宽遮脸、布料颜色由 MToon Lit Color 而非贴图决定、刘海末梢需对齐三个坑 |
| [R12-GENKIROUND.md](../R12-GENKIROUND.md) | 实验记录（2026-12-23） | R12 第三个角色：库新增 `catmull()`+`tube_mesh()`（透镜截面沿任意中心线扫掠），短发底（幕布壳 drop 18→70 mm + 15 锁 + 4 内层）+ 侧马尾（5 根样条发束从 a=86°/φ=104° 垂到 1169 mm）+ torus 发圈 + 呆毛，13336 v；栗棕 albedo + 暖绿虹膜 + 奶油/橄榄/酒红配色；57 键、VRM ok、127.6 s 含 13 帧待机；附三角色 lineup，轮廓一眼可分；记录发圈需真 torus、`luma_tint` 的 sRGB→线性换算、`image=None` 继承贴图、细侧鬓读成乱线四个坑 |
| [STUDY-SCENE-PILOT.md](../STUDY-SCENE-PILOT.md) | 实验记录（2026-12-23） | 场景课样片：把 desk + study-chair 两门课合并成 courses/study-scene（22 章 / 183 步 / 21 物体 / 11 889 帧 ≈ 6 分 36 秒），每个原始体 ADD 后用相对 G 落位、章标题写明参照物；三个真问题：章节契约的 rays/symmetric 按世界坐标判定（资产一平移就废，剔除 5 条）、ADD 只在世界原点创建（新部件在房间中央闪一下再飞过去）、相机仍是「对准活动物体」的单课逻辑（场景里频繁切极近特写） |
| [workbench/student-study-corner/README.md](../../workbench/student-study-corner/README.md) | 实验记录（2026-12-23） | 课后学生书桌角（无角色）：书包挂墙钩、眼镜盒与笔记本摆在桌面小几上，含房间角/窗/桌/椅/灯/书/笔/马克杯与追加的眼鏡、书包集合，用作比例与陈设研究 |
| [GUI 按键保真实验](../../experiments/gui-keys/README.md) | 实验记录 | 一次性真实 Blender 界面按键验证：缩放、F9 字段与面选择的 X 输入和模拟事件对照；不进入 CI 门禁 |
| [从评测到教程](../../workbench/benchmark-to-tutorial/README.md) | 实验记录 | 评测作品转为教程的总览：机械件、温室与画室的题面、资产、判断练习和边界 |
| [秋庭画室原作运行与源码导览](../../workbench/benchmark-to-tutorial/atelier/README.md) | 实验记录 | 原作工程、画室构图、执行阶段与源码导览的实验入口 |
| [观星球 · 从一条母线到四重环](../../workbench/benchmark-to-tutorial/atelier/opus/README.md) | 实验记录 | 以原作母线、转环与室内源码为线索的离线教学页面和变体练习 |
| [秋庭画室执行记录与章节候选](../../workbench/benchmark-to-tutorial/atelier/opus/stages.md) | 实验记录 | 星球的 11 个执行段与室内的 40 个执行段，作为源码教学候选记录 |
| [秋庭画室自动源码导览](../../workbench/benchmark-to-tutorial/atelier/opus/auto-trace/README.md) | 实验记录 | 固定原作源码的自动执行观察、章节生成、几何与渲染边界及复现步骤 |
| [原作实跑与忠实复现](../../workbench/benchmark-to-tutorial/faithful-originals/README.md) | 实验记录 | 按固定上游提交复现原作的总览：保留作者归属、归档授权和逐文件校验 |
| [秋庭画室 6.2 Astra 原作实跑](../../workbench/benchmark-to-tutorial/faithful-originals/astra/复现说明.md) | 实验记录 | Astra 原作固定提交的实际运行、浏览器取回、渲染与复跑记录 |
| [秋庭画室原机位记录](../../workbench/benchmark-to-tutorial/faithful-originals/director/README.md) | 实验记录 | 读取原作者相机路径与机位、不改作品的独立观察实验 |
| [秋庭观星画室原作浏览器复现](../../workbench/benchmark-to-tutorial/faithful-originals/opus/README-repro.md) | 实验记录 | 原作工程的浏览器实跑、低画质开关边界、渲染统计含义和复跑入口 |
| [晴空水上乐园 · Astra 6.2 原作实跑](../../workbench/benchmark-to-tutorial/faithful-originals/waterpark/README.md) | 实验记录 | 水上乐园原作固定提交、第三方授权、上游文件校验和复现说明 |
| [原作构造到教学实验](../../workbench/benchmark-to-tutorial/faithful-teaching/README.md) | 实验记录 | 从固定原作源码构造课程教学片段与运动练习的实验总览 |
| [秋庭画室旋转基座教学实验](../../workbench/benchmark-to-tutorial/faithful-teaching/base/README-lesson.md) | 实验记录 | 按原作语句边界生成可解释的基座教学前缀，并保留渲染环境边界 |
| [秋庭画室基座复跑说明](../../workbench/benchmark-to-tutorial/faithful-teaching/base/README-repro.md) | 实验记录 | 固定原作基座教学构建、浏览器证据和本地复跑入口 |
| [秋庭画室原作构造与运动实练](../../workbench/benchmark-to-tutorial/faithful-teaching/motion/README-motion.md) | 实验记录 | 原作基座构造与动画回调的独立教学实验，含 CPU 与浏览器运动证据 |
| [温室 · 让玻璃边缘显形](../../workbench/benchmark-to-tutorial/greenhouse/README.md) | 实验记录 | 保留指定白模与镜头时的温室材质和照明判断练习 |
| [从评测到教程 · 源码教学试点](../../workbench/benchmark-to-tutorial/knowledge-pilot/README.md) | 实验记录 | 从原作源码自动选择可教步骤的试点入口 |
| [源码教学试点 · Arachne 环转移](../../workbench/benchmark-to-tutorial/knowledge-pilot/arachne-ring-transfer/README.md) | 实验记录 | 环转移源码的设计、几何生成、检查与渲染实验 |
| [源码教学试点 · 跨作者复现](../../workbench/benchmark-to-tutorial/knowledge-pilot/cross-author/README.md) | 实验记录 | 原作源码的教学拆分、页面生成与浏览器检查 |
| [源码教学试点 · 变异测试](../../workbench/benchmark-to-tutorial/knowledge-pilot/mutations/README.md) | 实验记录 | 用受控源码变异检验自动教学步骤选择与浏览器表现 |
| [源码教学试点 · 重复步骤](../../workbench/benchmark-to-tutorial/knowledge-pilot/repeat/README.md) | 实验记录 | 循环与重复执行步骤的教学计划、追踪、页面和验证 |
| [从评测到教程 · 第二轮源码试点](../../workbench/benchmark-to-tutorial/knowledge-pilot-2/README.md) | 实验记录 | 在第一轮源码教学试点基础上扩展的自动选择、跨作者与转移实验入口 |
| [第二轮试点 · 自动步骤选择](../../workbench/benchmark-to-tutorial/knowledge-pilot-2/auto-family/README.md) | 实验记录 | 比较原作执行段并自动生成教学章节的源码选择实验 |
| [第二轮试点 · 跨作者迁移](../../workbench/benchmark-to-tutorial/knowledge-pilot-2/cross-author/README.md) | 实验记录 | 从另一作者原作重建独立教学页面并检查源码与页面 |
| [第二轮试点 · 源码教学转移](../../workbench/benchmark-to-tutorial/knowledge-pilot-2/transfer/README.md) | 实验记录 | 将已学规则转移到不同原作源码构造的实验入口 |
| [第二轮试点 · 旋钮参数控制](../../workbench/benchmark-to-tutorial/knowledge-pilot-2/transfer/dial-control/README.md) | 实验记录 | 旋钮构造、参数扫描与视觉验证的源码教学转移对照 |
| [第二轮试点 · 受引导旋钮构造](../../workbench/benchmark-to-tutorial/knowledge-pilot-2/transfer/dial-guided/README.md) | 实验记录 | 按源码引导构造旋钮，并用独立几何与渲染证据核对 |
| [机械 03 · 从尺寸链到空腔](../../workbench/benchmark-to-tutorial/mechanical/README.md) | 实验记录 | 阀壳尺寸链、空腔连通判断与可编辑工程实验 |
| [晴空水上乐园体素模型](../../workbench/benchmark-to-tutorial/park/README.md) | 实验记录 | 公园原作中家具、泳圈与皮筏、机械件的体素重建实验 |
| [九步法兰原生回放](../../workbench/benchmark-to-tutorial/replay/README.md) | 实验记录 | 法兰原题尺寸链转成原生按键回放的教学实验 |
| [Arachne 动画归档恢复](../../workbench/arachne-course/animation_archive/README.md) | 实验记录 | 官方动画归档的独立恢复、关键帧、相机、原生渲染与解码像素对照 |
| [场景观察与正式课程呈现审计](../../workbench/arachne-course/scene-observation-audit/README.md) | 实验记录 | N19–N21 完整场景的节奏审计、有限观察片段与真实浏览器证据 |
| [导演捕获保持实验](../../workbench/director-capture-hold/README.md) | 实验记录 | 在可追溯真实捕获前提下测试 N19 书籍场景的保持帧与镜头计划 |
| [原生可见性离线救援](../../workbench/native-visibility-rescue/README.md) | 实验记录 | N19 真实宽帧无原生锚点后的独立候选机位诊断：24 个原机位中 13 个已恢复、11 个仍缺失，候选保持离线且不构成首击或实际细节证据；不修改课程计划、可见前缀、几何或材质。11 处后来由固定侧柜机位在真实渲染中补上，见下方验收记录 |
| [N19-BOOKCASE-CAMERA-RESCUE.md](../N19-BOOKCASE-CAMERA-RESCUE.md) | 实验记录（2026-12-27） | 第 421 步切到侧柜机位，补齐 11 处定位。全原生和保持帧两版均命中 175 个代表步骤，逐帧检查侧柜段 906 张画面的原生像素与尺寸栏。附落点表、整段复现和 11 步抽查命令 |
| [KAZE · 低跨城市自行车](../../workbench/city-bike/README.md) | 实验记录 | 城市自行车资产、可编辑工程、骑行与街景的建模实验 |
| [MORI · 指针桌钟](../../workbench/desk-clock/README.md) | 实验记录 | 指针桌钟的几何、材质、动画与书房装配实验 |
| [NAGI · 头戴耳机](../../workbench/headphones/README.md) | 实验记录 | 头戴耳机、原生曲线、可动画伸缩与书房试摆实验 |
| [从实际调用生成按键提示和源码停留页](../../workbench/op-recorder/README.md) | 实验记录 | 录制真实脚本调用并生成按键提示和源码停留页的独立原型 |
| [NAGI · 夕凪文具盒](../../workbench/pencil-case/README.md) | 实验记录 | 分体壳、铰链与逐帧几何检查的文具盒资产实验 |
| [矿坑单件 cmd 课](../../workbench/quarry-detail-cmd/README.md) | 实验记录 | 将矿坑纪录片的三个单件重做成程序化命令行课程的实验 |
| [从侧柜到第二个真实章节](../../workbench/NEXT-N19.md) | 研究资料 | N19 之后的章节迁移任务 |
| [N19 分辨率对照](../../workbench/director-capture-hold/SCALE-PROBE-RESULTS.md) | 实验记录 | 同一执行器下步骤 545–583 的缩放测试 |
| [全幅分时原生近景](../../workbench/director-fullframe-detail/README.md) | 实验记录 | CPU 可行性测试 |
| [N19/N20 离线排查](../../workbench/native-visibility-rescue/N19-N20-OFFLINE.md) | 实验记录 | 两章可见性排查 |
| [N19 侧柜短片复核](../../workbench/shot-review/README.md) | 实验记录 | 侧柜镜头检查 |
