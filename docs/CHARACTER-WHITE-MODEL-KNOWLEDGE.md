# 角色白模：从视频教程到可复用造型知识（结论页）

> 状态：研究资料（2026-12-29 起记录，2027-01-01 收敛为结论页）。只研究白模与有限动作阶段；不声称完成角色 UV、绑定交付、表情、布料或正式动画。原文一页 1,693 行，封存在 [docs/archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md)：本页只留结论总表与轮次入口，完整测量表、失败记录和复跑命令看原文对应小节。

这条线真正收敛成三件事：**公开视频/开源项目只当方法来源，不把观看当复现**（每一步验收都用真实导出、独立重开与独立 BVH 对账）；**以两套 CC0 VRM 的真实源几何为底，用官方 Arachne 0.4.0 原生构造功能环线、头面、衣装与原骨架蒙皮**；**接着用足底接触和真实换脚把角色从 T 姿带到能停步、转身、落座、出片的有限动作**。全部为研究记录，未接入正式课程发布，原始角色、原生工程与影片均为私有备份。

## 各阶段结论

| 阶段 | 原文 | 结论 |
| --- | --- | --- |
| 来源与证据等级、首轮白模 | [§1–4](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#1-来源与证据等级) | 视频与开源项目只提炼方法；与已有脸型/发束/模板生态知识对接。首轮原生建模：脸/颈控制笼 1,832 四边面（终态 8,864 四边面），发型 18 发片 6,284 四边面；环线成立但仍像人偶。非流形/绕序/零面积三角为 0 不证明可绑定。 |
| 参考优先 vs 直接参数构造 | [§5](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#5-第二轮对照参考形体优先-vs-直接参数构造) | 同一尺度、同机位、无贴图比较：以 CC0 VRoid 参考形体为底先于直接参数构造。 |
| 体素/深度/法线可靠性 | [§6–8](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#7-第四轮实际参考图rgb-分割与单目深度可靠性) | 体素法（YILING0013）轮廓加深度能把截面从矩形推到椭圆；但真实 Depth Anything V2 预测直接硬切会削掉鼻唇下颌，学习法线不一定更准（同形状换光差异中位 13.84°），轮廓 IoU 不代表造型成功；配准存在光轴歧义要拒。深度只能当带置信度的软约束。 |
| 眼口功能环线原生原型 | [§9–11](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#9-第六轮眼周和唇口功能环线的原生局部原型) | 眼 24→14、唇 32→16 补片：奇偶先行、改边界要纳入真实邻接三角、保留共享顶点 ID；**原生导出的三角剖分与绕序本身就是验收对象**；合接成一张 821 逻辑点可编辑面皮并保留真实三角化。 |
| 头面扩展与第二份素体 | [§12–15](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#12-第九轮真实后脑和颈部同源脸型变体另一份素体) | 从原 VRM 接回真实后脑与颈部，不猜隐藏几何；男版同源重建（1,002 点 / 1,944 三角）；**眼睛不是一个球**（源虹膜是透明贴图承载面）；同套筛选保住跨模板可见性；自设计连续发型、低领圈+搭扣 → 男女各 8 个独立可编辑部件。 |
| 双素体完整短袖与九部件 | [§16](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#16-双素体完整短袖源身体拼合四开口拓扑自动贴合对照2026-12-29) | 语义四边面路线（1,884 点 / 1,780 四边面外层 + 内壁，1.5 mm 目标厚度）为主验收；自动表面偏移/体素正则为对照；九部件原生装配（4/4 检查点字节一致）。等比缩放男版负控：不相交但最近间隙仅 0.738 mm，按整衣中心对齐反出 282 对相交。 |
| 长裤、短靴与 14 对象 | [§17](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#17-实测穿着的完整双素体静态白模分叉长裤与独立短靴2026-12-29) | 连续分叉高腰长裤（每套 6,558 逻辑点 / 6,400 四边面）+ 每只脚真实鞋身与独立鞋底（鞋身 1,250 点 / 1,248 四边面、鞋底 194 点 / 192 四边面）；男女各 14 个可编辑对象，20/20 检查点独立重放字节一致。静态 0 相交不等于绑定或动作成功。 |
| 原 VRM 骨骼到 Arachne 蒙皮 | [§18](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#18-原-vrm-骨骼到-arachne-可编辑蒙皮完整衣装的有限动作试验2026-12-29) | 原 VRM 女 83 / 男 67 骨原样导入官方 Arachne 0.4.0；官方 WASM `applySkinPose` 与独立 NumPy LBS 最大点误差约 0.00012 mm。直接最近邻鞋身权重在踝 12° 就分离 4.4 mm，衣料权重需要沿真实邻接延拓。 |
| 脚底接触与跟步基础 | [§19–22](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#19-第16轮真实脚底约束与服装运动包络2026-12-29) | 普通插值足底漂移最大 0.87 mm → 按鞋底实际平面重做接触曲面（单脚接地逻辑点 23→49，单脚凸包 44.8→175.3 cm²）；单脚支撑、两脚交替支撑与 60 mm 跟步——膝侧向跟随系数 0.5 是必需项（固定 0.5 以外会短裤自交）。 |
| 步态进阶 | [§23–27](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#23-第20轮60mm跟步25mm抬脚及分阶段膝位2026-12-29) | 25 mm 抬脚、超越错步末态、真实双循环时间轴、宽步距提速（L135/R120→L255/R225 循环）、连续脚尖支点与脚跟初接触的三路原生影片对照（A 平足 / B 3° 脚尖滚 / C 加 −3° 脚跟初接触）。 |
| 步态组合与亚帧反例 | [§28–30](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#28-第25轮连续骨盆推进真实着地缓冲与对侧摆臂2026-12-29) | 连续骨盆推进把 Z 速度从 0–74.4 平滑到 4.2–21.2 mm/s；R26 完整组合（独立源与官方原生几何各 290/290）；R27 快步足掌迁移与裤裆权重修复（8/6558 个逻辑裤顶点一次 10% 邻域平滑消除 4 对新增自交），并暴露播放器亚帧反例。 |
| 关键帧之间的接触保真 | [第28–30轮](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#第-28-轮让鞋底在两个正确关键帧之间也保持接触) | 不补关键帧：用刚性鞋底真实接触点插值、交给 Arachne 自己的双段 IK（踝目标残差 < 10⁻¹² m）；跨周期 Hermite 接缝在 1/16 帧把单边速度差降到 0.05–0.08 mm/s；重做 412 mm / 2 s 慢行周期（0.206 m/s）。 |
| 手部、形面与合档 | [第32–37轮](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#第32轮手部局部变形与完整长步整合) | 食指/无名指局部权重修复；纠正第 32 轮「男食指做了两秒屈伸」不成立（稀疏键误读，第 33 轮更正）；指端 312 对自交是十个独立封闭指端薄片而非指缝互穿；六路并行把零自交形面变成可连续行走的角色；梭形裆片让裤装承受 560 mm 周期；R37 三项能力合进同一原生工程。 |
| 从数值实验转向可见作品 | [第38–44轮](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#第38轮从角色数值实验转向可见作品) | 四秒「潮线」原生行走 → 走停、45° 换脚转向、接近座位 → 走停转合档 → 落脚后再移重、深屈到原凳面 → 座前两步贴座 → 自然收臂/直接去凳 → R44 步行+直接去凳+落座+收势合一（120 fps，1,795 状态，14.95 s），入座末尾再加 0.467 s 手部短动作。 |
| 原速长镜头与表演 | [R45–R48](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#r45--海岸长凳完整原速长镜头与可复现机位) | R45 完整原速长镜头与可复现机位：先投影全时段真实蒙皮边界再移光轴，180/180 达 5% 边距；R46 原速侧瞥/前臂回收/节拍，暴露坐姿形态错域：落座眼环分离 14.42/14.78 mm → R47 修形到 0 并出中速原生实拍；R48 肩腋与双层袖口修形在两档各 117/117 复验。 |
| 换脚、时钟与出片 | [R49–R53](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#r52--首次交接先让右脚接住)、[R54–R55](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#r54--原档恢复真实出片另测材质请求瘦身) | R49 只抬髋 6 mm 不足以替代换脚；R50 改为先接脚再横移并保住完整 4.775 s 转身；R51 五次换脚统一时序；R52 首窗皮肤投影距支撑多边形 −0.477 mm → 换回 edge 候选修复；R53 非均匀时钟经带 revision 的 animation/receipt 接口存回原生工程（4.91667 s / 1,679 帧）；R54 原档恢复真实出片；R55 删除送材质 worker 的 `input.paint.animation`，通过动态材质与 UV 回归。 |

## 失败与纠正记录

- 真实 Depth Anything V2 深度直接硬切会削掉鼻唇下颌；学习法线不一定更准 — 深度只当软约束（[§7–8](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#7-第四轮实际参考图rgb-分割与单目深度可靠性)）。
- 女版等比缩放到男版（1.0959×）最近间隙仅 0.738 mm，按整衣中心对齐反而出 282 对相交 — 不能以「缩放必穿模」或「缩放可用」代替实测（[§16.2](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#162-语义四边面路线验收)）。
- 第 32 轮「男食指动态屈伸」不成立：动态版三关节各只有一个零欧拉键 — 第 33 轮更正，只有实际重开的原档与独立采样能作证（[第33轮](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#第33轮无名指局部修复与真实指尖轨迹纠正第32轮食指动态结论)）。
- R49 只抬髋 6 mm 对真实换脚无效；R50 起改为先接脚再横移（[R49](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#r49--双脚站定时膝盖能否只松一下)）。
- R52 非均匀时钟被官方 50 MiB 请求上限和客户端超时卡住，R53 改用带 revision 的原生服务接口才存回（[R52 附录](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#r52-附录真实非均匀时钟研究未完成官方工程保存)）。
- 作品判断（R45）：转向约 5.88 s 的小碎步仍像排练、停步 0.75 s 完全静止、落座前肩手较僵 — 后续应探索观察座位、头肩预转、错开节拍，而不是无止境提高同一数值门槛（[作品判断](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#作品判断)）。

## 仍未完成 / 未接入

- 全部是研究与实验记录：**未接入正式课程发布**，原始角色、原生工程、影片与证据均为私有备份，不在仓库内。
- 未解决：步态自然度（碎步、肩手僵硬）只有候选方向；眼白/虹膜「每眼 196 三角无共享 UV 边」提示需要头部局部坐标的几何或连贯着色调查（[R45 男角美术支线](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#男角美术支线灰棕发色仅作候选)）；肩腋/双层袖口修形仍是候选、未入主片（[R47 附节](archive/character-white-model/CHARACTER-WHITE-MODEL-KNOWLEDGE.md#独立肩腋与双层袖口修形候选未入主片)）。
- 跨模板可见性、深度估计与自动贴合只在本文固定 CC0 模板与固定样本上成立，未证明通用。
