# R2a：CC0 二次元 VRM 离线导入与 JK 少女组装实验

> 状态：实验记录（2026-12-23）。对应路线 **R2a**（现成 CC0 二次元 VRM 直接导入 Blender，不装 VRoid、不跑 lochara 生成模块），本轮由 Linux CPU 云主机无头完成。
>
> 证据：`workbench/r-experiments/screening.json`（R2a 条）、`build/round4/r2a-cc0-jk-girl.json`（`r-acceptance/v1`，ignored）、`build/round4/r5-bow-transfer.json`（R5 最小验证，ignored）。脚本：`workbench/r-experiments/run_r2a_vrm.py`、`workbench/r-experiments/run_r5_bow_transfer.py`。

## 1. 结论先行

- **技术验收：部分通过（可交付）**。`build/round4/jk-girl-cc0.blend`（18,313,190 B）可打开、可改网格/骨/形态键，重开验证通过（Armature + Body + Face + Hair001，99 骨）；GLB 导出 13,355,712 B；Workbench 多视角渲染 5 张。权重全部 ≤4 影响、归一化、无未加权顶点。
- **创作验收：待人工评价**。渲染里是一个完整的二次元 JK 少女（双马尾 + 猫耳、五官、衬衫 + 背心、橙色领结、百褶裙、过膝袜、乐福鞋）；按第 5 节清单做人工 1–5 档打分，本轮不建自动审美评分。
- **两条硬缺口**：① 鞋是乐福鞋不是短靴；② 袜/鞋/裙/上衣/蝴蝶结都在同一个多材质 `Body` 网格里（不是独立对象），因此三层动态穿模（人体–袜 / 袜–靴 / 靴自交）前提不成立、未测。
- **R5 最小验证已顺手做完**：Motion Studio `bow` 课程产物替换了角色的蝴蝶结（删 214 面、装 1,846 面四边面蝴蝶结、绑 `J_Bip_C_UpperChest`、随胸骨刚性运动），详见第 7 节。
- **耗时/成本**：R2a 全流程 36.4 s、0 人工干预、0 API 成本；R5 8.3 s。

## 2. 环境与版本

| 项 | 值 |
| --- | --- |
| 机器 | Linux x64 云主机，无 GPU（`nvidia-smi` 不存在） |
| Blender | 5.2.5 LTS（build 2026-11-24，`/home/user/bin/blender`） |
| VRM add-on | `vrm` 4.10.7，来自 extensions.blender.org，zip sha256 `7ff779e615dba3d67ca1f095d4011f4c9af3653f2c1ea9224cda25fc835e90ff`，Blender 4.2.0–5.4.0，SPDX MIT + GPL-3.0-or-later |
| 角色底模 | `Base_Female.vrm`（zip sha256 `bf2717cff70b40a278df56e137dbb699c6499551096fa4c005e9aeca1de68eb3`，VRM sha256 `1995f174f6c8f2211f3c56c9e5fe4f9daf27ee5e648f129479582a259238149b`，16,323,872 B） |
| 头发供体 | `HairSample_Female.vrm`（zip sha256 `e00fc6618d37e03c501025a34fe599a0f0c9a3d2260415c26b194197def5bbe4`，VRM sha256 `d9ef39f04e54b3684d31a8db47efe4c2537b80f1bc15dedce3ae3d1d2acebda2`，17,954,972 B） |
| 来源 | OpenGameArt 镜像 `https://opengameart.org/content/vroid-studio-cc0-models`（`base_female.zip`、`hairsample_female.zip`）；pixiv VRoid FAQ `https://vroid.pixiv.help/hc/en-us/articles/4402614652569-Do-VRoid-Studio-s-sample-models-come-with-conditions-of-use` |
| 许可证 | **CC0 1.0**：两文件 VRM meta `licenseName=CC0`、`allowedUserName=Everyone`、可商用/可改/可再分发；VRoid FAQ 的 CC0 列表含 Base models 与 HairSample_Female；OpenGameArt 页面 License 字段 CC0。无账号、无 EULA、无闭源客户端 |
| 本地缓存 | `/home/user/sockboots-data/r-screen/vrm/{base_female,hairsample_female}/`、`/home/user/sockboots-data/r-screen/dl/vrm-4.10.7.zip` |

## 3. 复现命令

```bash
cd /home/user/motion-studio-sockboots

# 0) 一次性：离线安装 VRM add-on（不要在脚本里调用 --factory-startup / read_factory_settings，否则扩展不加载）
/home/user/bin/blender --command extension install-file -r user_default -e \
  /home/user/sockboots-data/r-screen/dl/vrm-4.10.7.zip

# 1) R2a：导入 Base_Female + HairSample_Female → 移植头发 → 体检 → 渲染
/home/user/bin/blender -b -P workbench/r-experiments/run_r2a_vrm.py -- \
  --bf-vrm /home/user/sockboots-data/r-screen/vrm/base_female/Base_Female.vrm \
  --hf-vrm /home/user/sockboots-data/r-screen/vrm/hairsample_female/HairSample_Female.vrm \
  --out build/round4/r2a-cc0-jk-girl.json --workdir build/round4

# 2) R5：构建 bow 课程产物并替换蝴蝶结
python3 studio.py preview bow
/home/user/bin/blender -b -P workbench/r-experiments/run_r5_bow_transfer.py -- \
  --base build/round4/jk-girl-cc0.blend --bow build/bow/preview/output/bow/model.blend \
  --blend-out build/round4/r5-jk-girl-ms-bow.blend \
  --json-out build/round4/r5-bow-transfer.json --render-dir build/round4/renders

# 3) 校验
python3 tools/r_screen.py --screening workbench/r-experiments/screening.json \
  --acceptance workbench/r-experiments/acceptance_template.json \
  --acceptance build/round4/r2a-cc0-jk-girl.json --check-local
```

产出（均在 ignored 的 `build/round4/`）：`jk-girl-cc0.blend`、`jk-girl-cc0.glb`、`renders/jk-girl_{front,right,back,left,face}.png`、`r2a-cc0-jk-girl.json`、`r5-jk-girl-ms-bow.blend`、`r5-bow-transfer.json`、`renders/r5-ms-bow_{front,right,threequarter,bow_closeup}.png`。

## 4. 技术验收表（R2a vs R0 / R4）

| 指标 | R2a（本实验） | R0（自研基线） | R4（MPFB） |
| --- | --- | --- | --- |
| 可编辑网格 | 是：`.blend` 重开 OK（Body/Face/Hair001 + Armature），GLB 13.4 MB | 是（课程 JSON 重放） | 是（`.blend`/`.glb`/`.obj`） |
| 顶点 / 面 | 19,654 / 26,794 | 648 / 603 | 19,158 / 18,486 |
| 四边占比 | **0.0**（全三角） | 0.9818 | **1.0** |
| 非流形 / 退化 | 0 / 36（Hair001） | 0 / 0 | 0 / 0 |
| 自交（BVH 对数） | Body 1307 + Face 1155 + Hair 22111 = 24,573（设计性分层） | 0 | 32（眼球/睫毛区） |
| UV | Body 182 岛 / 重叠 0.952 / 翻面 0.024 / stretch_p95 2.76 / 2K 密度 1995.9；Face 35 岛 / 重叠 0.963；Hair 264 岛 / 重叠 1.0 / stretch_p95 4.10 | 无 UV（仅 smart-project 对照） | 444 岛 / 重叠 0 / 翻面 0 / stretch_p95 11.99 / 2K 1062.7 |
| 骨数 | 99（83 基础 + 16 `HairJoint` 发骨；裙 12 根 `J_Sec_*Skirt` 骨） | 104（Anny） | 137 |
| 未加权顶点 | 0 | —（以 C 路报告为准） | 0 |
| 最大影响 / >4 占比 | 4 / **0.0%** | — | 8 / 20.54% |
| 权重和 | 1.0（Body 平均 2.442、Hair 平均 1.296、Face 1） | — | 0.9998–1.0 |
| 形态键 / 表情 | Face 56 个表情形态键 | 0 | 11（体型） |
| 姿态测试 | 髋 25° max 2.0818 / p99 1.0816；膝 −45° 1.8702 / 1.0039；踝 15° 1.1971 / 1.0032；组合 2.0818 / 1.1263 | 逐姿态见 C 路报告 | 髋 1.754 / 膝 1.505 / 踝 1.224 / 组合 1.754 |
| 三层动态穿模 | **未测**：袜/鞋/裙/上衣/蝴蝶结是 `Body` 材质槽，无独立袜/靴对象 | 有（D 路 worst_table） | 未测（无服饰） |
| 耗时 | 36.4 s（导入 10.9+12.5、导出 1.8、探针 2.4、渲染 7.0、重开 0.9） | B 130.76 s / D 111.5 s | 5.35 s |
| 人工干预 / API 成本 | 0 次 / 0 USD | 0 / 0 | 0 / 0 |
| 生成后可修改性 | 可改网格/材质槽/骨/形态键；无参数化“重生成某部件” | 课程步进可重放 | 可改网格/骨/形态键 |
| 许可证 | CC0 1.0 | 仓库 MIT + Anny Apache/CC0 | 代码 GPLv3 / 资产 CC0 |

组装事实：头骨高差 −0.03432 m（两资产头部形状一致、身高不同），16 根 `HairJoint` 骨随头发迁入，`Body` 中 394 个原 `HairBack` 面被删除以免露出底发；骨 83→99。

`Body` 材质槽分布：Body_SKIN 7,732 面（z 0.016–1.595）、Tops 2,066 面（z 0.890–1.369）、Accessory_Tie 214 面（z 1.244–1.319）、Bottoms 700 面（z 0.722–1.051，含裙与袜）、Shoes 540 面（z −0.0002–0.090）。**没有独立袜/靴对象**是三层穿模的第一缺口。

## 5. 创作验收记录（待人工打分）

多视角 Workbench 渲染（`build/round4/renders/`，720×1080 或 900×900，STUDIO 光 / TEXTURE 色）：

| 视角 | 文件 | 观察 |
| --- | --- | --- |
| front | `jk-girl_front.png` | 双马尾 + 猫耳、白衬衫短袖 + 藏青背心 + 橙色蝴蝶结、藏青百褶裙、黑色过膝袜、黑色乐福鞋；T-pose |
| right | `jk-girl_right.png` | 侧面发片贴合头部，裙摆与袜筒轮廓干净，鞋跟低 |
| back | `jk-girl_back.png` | 后脑发片完整，无底发外露；背心/裙/袜背面连续 |
| left | `jk-girl_left.png` | 与右侧对称 |
| face | `jk-girl_face.png` | 刘海/侧发/猫耳清晰，领结层次正常；**眼睛虹膜/高光在 Workbench 下显示灰白**（Workbench 不支持 MToon 透明/遮罩混合，贴图与几何本身完好） |

人工评价档（1–5，待用户填）：二次元风格 __；辨识度 __；脸型/眼睛/发型还原 __；上衣轮廓 __；百褶裙轮廓 __；长袜 __；短靴（缺，乐福鞋）__；多视角一致性 __。

## 6. 人工干预与成本台账

| 步骤 | 人工操作 | 耗时 |
| --- | --- | --- |
| 找资产并核对许可 | 人工选源（OpenGameArt 镜像 + VRoid FAQ + VRM meta 三处一致） | 一次性，不计入自动流程 |
| 下载 zip / add-on zip | 无（脚本 curl） | 一次性 |
| 导入、移植头发、探针、渲染、保存 | **0 次人工干预** | 36.4 s |
| R5 蝴蝶结拟合 | 1 个手工设定参数（统一缩放 + 平移，由 bbox 算术给出） | 8.3 s（+ ~25 s 构建 bow 预览） |
| API 成本 | 0 USD | — |

## 7. 失败与限制

1. **鞋不是短靴**：当前是乐福鞋；目标任务的短靴需另找资产或自建。
2. **服饰不独立**：袜/鞋/裙/上衣/蝴蝶结都是 `Body` 的材质槽，三层穿模无法直接测；需按材质槽拆成独立对象并重新绑定权重。
3. **全三角网格 + VRoid 镜像/共享 UV**：UV 重叠比 0.95–1.0、翻面 2.4%、stretch_p95 2.76–4.10；对烘焙/重拓扑不友好（卡通渲染本身没问题）。
4. **自交数大是设计性的**：衣服盖在内层身体上、眼睛各层叠在脸上、发片相互重叠；不是破面，但精确穿模口径下会全部计数。
5. **无行走动画**：只有骨骼与姿态测试，没有 12 帧行走；核心验收任务第 7 项未做。
6. **头发物理只有骨与权重**：16 根 `HairJoint` 已迁入并带权重，未配 Blender 弹簧/物理约束。
7. **Workbench 下眼睛灰白**：MToon 混合模式不被 Workbench 支持，需要 EEVEE 或渲染器才能看到正常眼睛；非资产缺陷。
8. **资产为 VRoid 0.14 早期导出**：无 `.vroid` 工程，不可用现代 VRoid 重新参数化编辑。
9. **R5 仅做了蝴蝶结**：袜/靴替换未做（先要拆 Body）；课程产物无纹理、无 UV 展开；绑定是 100% 刚性权重，不适合布料。

## 8. 下一步与停止判断

对照路线图第 7 节：R2a 未触发任何项目级停做条件（许可证 CC0、可交付物真实存在、非重复实现、36 s 成本低），**继续作为 P0**。

下一步（按核心验收任务优先级）：
1. 按材质槽拆分 `Body` → 人体 / 上衣 / 裙 / 袜 / 鞋 五个独立对象并继承权重（解锁三层穿模与第 5、6 项核心验收任务）。
2. 制作/替换短靴（复用 R0 boot 课程或 B 路鞋楦经验），补齐「短靴」。
3. 加 12 帧行走动画（复用 D 路行走角表），跑三层穿模最坏帧 + 多视角渲染。
4. 创作验收：请用户按第 5 节给 1–5 档评分并决定是否保留猫耳、眼睛是否需换 EEVEE 出图。

## 9. 后续：并非所有服装都能按材质拆出独立网格

用 SHA-256 与 §2 一致的原始 `Base_Female.vrm`，在 Blender 4.3.2 的内置 glTF 导入器中独立复验（不改原文件，不依赖 VRM 扩展）。`Body` 的六个材质共 11,646 个面；位置按 1µm 网格分组仅用于诊断 UV 接缝，不实际焊接，也不证明水密。

| 材质 | 面数 | 同材质位置边连通分量 | 结论 |
| --- | ---: | ---: | --- |
| Tops | 2,066 | 1 | 原生上衣分区可作为替换候选 |
| Accessory_Tie | 214 | 4 | 与已有 R5 领结替换路径一致 |
| Bottoms | 700 | 1 | 全部位于 Z=0.72147–1.05098m，仅裙区；不能从这个槽拆出袜筒 |
| Shoes | 540 | 2 | 左右各 270 面且位置边计数闭合，可先评估鞋型 |
| Body_SKIN | 7,732 | 12 | 主体 7,186 面有 26 条位置边界，不能宣称人体水密 |

材质之间无共用原始索引边，也没有 1µm 位置网格下的共边；但不是无穿插证明。0.10–0.40m 的 534 个人体皮肤材质面 UV 中心采样全部取到深色（RGB 各通道 <0.25、alpha >0.95）；0.55–0.72m 的 290 个面全部不满足深色条件，颜色近肤色。结合裙槽高度，这表明现有深色袜外观来自皮肤纹理，不是独立袜网格。皮肤截面在 0.025–1.575m 的全部抽样高度均有三角形横截，但尚不可据此证明遮挡下人体完整。

**创作决策**：不对 Bottoms 执行盲目按材质拆袜。先使用独立鞋/上衣/裙分区做可逆替换；需要真实袜几何时，先处理底模原袜纹理，再外加独立袜网格。原 UV、材质、骨骼保持原始备份。无需另造角色文件格式。

复现（原始 VRM/纹理不入库）：

```bash
blender -b --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_material_layers.py -- \
  --vrm /path/to/Base_Female.vrm --out build/round4/material-layers.json
blender -b --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_material_layers.py -- --self-test
```

[实际测量](media/evidence/r2-vroid/material-layers.json) 仅为原始底模静态材质/拓扑/纹理诊断，不是 R2a 组装后的动态碰撞、纹理重绘或拆分成衣验收。

## 10. V01：真实角色的可逆裙鞋分离、裙长与纹理袜编辑

基于已核对 SHA-256 的原始 Base_Female.vrm（同 §2），Blender 4.3.2 内置 glTF 导入实测；不是带移植发型与课程领结的 R2a 成品。原有 83 骨保留（包含 12 个裙骨节点，其中 6 个末端节点）。原 Body 全量保留在排除渲染的 Original collection，编辑副本使用原生 Separate 操作，三个来源整数属性记录顶点、面、循环身份；不重绑、不焊接。分件对象名使用物理 X 符号避免误标左右。

| 结果 | 读数 |
|---|---|
| 裙、负 X 鞋、正 X 鞋 | 700 / 270 / 270 面 |
| Body 剩余 | 10,406 面；合计 11,646 面、34,938 loops 全部保持 |
| 原顶点坐标、逐顶点骨权重、UV 与面角 | 精确一致；原始自定义角法线误差 0 |
| 站姿、髋25°、膝−45°、组合、裙骨局部动作 | 4 个对象 × 5 姿态最大求值位移误差 0mm；源姿态本身实际变化最大 20.926–410.077mm（非空动作） |
| 存档重开 | 组合/裙骨/站姿 12 组对照误差 0mm；可恢复原版 |
| 裙长 | 独立原生 Shape Key 最大下移 35.000mm，最上方30mm腰带区0mm；人体/两鞋不变，回零恢复 |
| 原袜换色 | 2048² 原图保留，腿部 UV texel 中心遮罩+深色不透明阈值，只修改 662,444 像素；遮罩外像素和 alpha 均不变，独立图像已打包 |
| 同镜头真实 Cycles 480×640 | 原 Body vs 分件默认态 0 像素差异；裙长+换色后 29,689 像素变化 |

![V01 原始与编辑后（真实 Blender Cycles）](media/evidence/r2-vroid/v01-before-after.webp)

复现（源 VRM 或符合相同材质条件的现有 .blend；本轮实际验收原始 VRM）：

```bash
blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_reversible_outfit.py -- \
  --source /path/to/Base_Female.vrm --blend build/Character-V01.blend \
  --report build/v01-report.json --preview-dir build/v01-preview
```

打开生成的 .blend，选择 Skirt > Object Data > Shape Keys > Hem +35mm；选择 Body > Custom Properties > SockTint（0 原色、1 蓝绿色）。两者初始为0，均无需脚本即可编辑。鞋为独立网格但尚未替换鞋型。原始备份和编辑副本不用同时显示；材质仅复制本次编辑的皮肤和新图像，裙鞋原材质仍共享，后续材质编辑应先复制。该遮罩是针对这一个资产的 UV 与颜色证据，不是通用袜分割器；没有移除原袜、重建裸腿肤色、改变袜长，也未验收新裙长在动态动作中的碰撞。保留 E6 独立全袜研究，不将它作为角色创作交付的前置条件。

[真实测量 JSON](media/evidence/r2-vroid/v01-reversible-outfit.json)；原始 VRM、纹理及生成 .blend 不入 Git 仓库。

## 11. V02：完整短靴替换与48帧原生动作验收

直接打开 V01 已交付文件（SHA-256 `c4e673c9d422038284fc29f539415c3cb9f7565cd782d26e578ce52f7993a270`），Blender 4.3.2 实测。原鞋仍在排除的 Collection，可切换回原鞋；新鞋材质独立，身体、现有裙袜、骨架及原始备份保留。没有将源角色换成新的底模。

设计路线：先冻住原鞋 88.39×218.25mm 的脚印；使用已存在的 foot-last 几何原语（水平截面、角向包络、环连接），在原鞋脚印和实际足/踝截面间局部过渡。内外壳、鞋底、内底、袜口边均连接成一个闭合鞋壳；每只 1,480 顶点/1,442 面、所有边恰两邻面、表面 Euler=2，鞋底和鞋帮分材质，仍为原生可编辑网格。不强行使用历史 117 步课程靴：原生重放后两组粗对齐在 +X 侧产生 530/340 对鞋面–皮肤交面，后一方案还有7对鞋底交面，记为负控，不泛化为课程鞋全部不可用。

| 指标 | 左 | 右 |
|---|---:|---:|
| 原鞋脚印 W×L (mm) | 88.39×218.25 | 88.39×218.25 |
| 新靴脚印 W×L (mm) | 88.91×221.69 | 88.91×218.93 |
| 初选后局部额外余量 | 3mm | 0mm |
| 静态腔内人体采样顶点 / 腔外 | 312 / 0 | 312 / 0 |
| 静态水平内环最小边界余量 | 0.263mm | 0.0024mm |
| 原生权重每点最大影响数 | 3 | 3 |
| 动作中160条鞋底边长比范围 | 0.962–1.042 | 0.979–1.042 |

右脚的静态余量非常接近零，这不是生产级安全距离。内腔采样只是固定静姿的局部截面见证；VRoid 皮肤不假定水密，不报告闭体穿入深度。

原生48帧、24fps，非 IK 着地走路，仅站姿→跨步探针→回零。精确三角相交谓词复用 engine.geometry_math，Blender BVH 候选；按真实 depsgraph 三角化表面评估。三套设计状态合计144帧：

| 观测最大相交对/帧 | 原鞋、原裙 | 新靴、原裙 | 新靴、长裙+35mm |
|---|---:|---:|---:|
| 左/右鞋–人体皮肤 | 68 / 68 | 0 / 0 | 0 / 0 |
| 左/右鞋–裙 | 0 / 0 | 0 / 0 | 0 / 0 |
| 左/右新靴非邻接自交 | 未测 | 0 / 0 | 0 / 0 |
| 双鞋互交 | 0 | 0 | 0 |
| 人体–裙 | 72 | 72 | 182 |

注意原裙本身仍有72对交面；加长使交面上升至182，因此正式研究产物默认保留原裙长（编辑键仍可用），不宣称整套清碰。新靴在两组新靴48帧动作范围内没有检测到交面或非邻接自交，且双靴实测运动最大235.08/224.31mm，人体227.34mm；不是只测试静态。真实非默认裙长0.6、袜色0.7、第11帧存档重开、乱序跳帧后4件逐点误差均0mm。原鞋恢复也经过原生坐标对照。暂不扩张通用适配器或独立几何袜。

![V02 原鞋、新短靴及侧面（真实 Blender 渲染）](media/evidence/r2-vroid/v02-boot-comparison.webp)

![V02 第13帧动作（真实 Blender 渲染）](media/evidence/r2-vroid/v02-motion.webp)

复现（先由 §10 生成 V01 原生工程，或用已交付的确切文件）：

```bash
blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_short_boots.py -- \
  --source build/Character-V01.blend --out build/Character-V02.blend \
  --report build/v02-report.json --preview-dir build/v02-preview

python3 engine/native_replay.py courses/boot-sole/boot-sole.json --out build/boot-replay.py
blender -b --factory-startup --python-exit-code 1 -P build/boot-replay.py -- --output build/boot-course
blender -b --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_course_boot_fit.py -- \
  --source build/Character-V01.blend --boot-sole build/boot-course/model.blend \
  --report build/v02-course-fit.json
```

[逐帧与原生保存证据](media/evidence/r2-vroid/v02-short-boots.json) · [旧课靴负控](media/evidence/r2-vroid/v02-course-fit-negative.json)。本轮仍是原始 VRoid 技术底模，不是带移植发型的最终 R2a；鞋材质/鞋面装饰、极端动作、袜边纹理过滤及动态裙装仍有可扩展空间。原始资产与生成 .blend 不入 Git 仓库。

### 12. V03：把现有课程能力组合成真正的角色

以已交付的 V02 原生角色为输入（SHA-256
`63bee10488b9d0eb4ed7e3edcf9699a1cd7ca3b882c501a2f44cde18507e45ad`），
不重建人体、裙、靴壳和动作。复用 R2a CC0 HairSample_Female 的猫耳双马尾，
以及正式 bow 78 步、boot-sole 117 步的 Blender 原生回放成品。
仅移除对应旧发帽 394 面、旧领结 214 面；剩余皮肤和上衣 9,798 面的
顶点坐标、UV、权重签名相同。Face 原生 Basis + 56 个形态键保留。
领结三件保留课程修改器，统一按胸骨绑定；深青色领结、棕靴同色系皮带与金色扣件
使课程本身成为可复用部件。鞋扣、饰带是独立网格，以鞋壳的实际最近三角
插值权重，而不是绑定单根脚骨。

[真实多视角渲染](media/evidence/r2-vroid/v03-character-art.webp) ·
[逐帧原生测量](media/evidence/r2-vroid/v03-character-art.json)

- 原始发型供体发–脸 660 对、发–身体 455 对；移植后静态分别为 660、482，
  局部头骨旋转 15° 后发–身体 509 对。发根、头皮和发片本身存在相交，
  这些读数并非穿入深度，不能声称全部无害。真实渲染没有观察到明显脸部穿出；
  未迁移 VRM spring-bone 物理或 MToon 扩展行为。
- 初次领结摆位虽然正面好看，但结背与衣物最小顶点距离约 24.35 mm。
  将整体下移 18 mm、后移 9 mm 并俯倾 30°，实际结背与衣物接触，翼部
  距离约 1.97 mm；结和飘带与衣物仍有交面，需要视作接触与遮挡证据而非生产级无穿插认证。
  上胸骨局部 X 15° 的真实运行中，领结运动约 25–31 mm，最大边长变化 <0.001 mm，
  无皮肤交面。
- 48 帧原生腿部动作中，饰带/扣件对皮肤与裙的精确表面相交均为零；
  扣件与饰带、鞋壳有意相接，并非独立浮空物。裙的 72 对皮肤交面
  见证位于 Z≈1.026–1.066 m 的腰线部位；保持原长度、不做全局膨胀。
- 实际 Blender 4.3.2 保存重开，原 48 帧 Action 保留；肖像照降肩仅用于展示，
  不改变保存的动作和默认休息姿态。此轮不宣称完整走路、布料碰撞、物理发丝或跨版本验证。
  成品 .blend 独立交付，仓库只保留构建脚本和可检验证据。

复现（需 V02 实际交付文件、上文固定 SHA 的 HairSample_Female.vrm，不需要 VRM 插件）：

```sh
python engine/native_replay.py courses/bow/bow.json --out /tmp/v03-bow.py
python engine/native_replay.py courses/boot-sole/boot-sole.json --out /tmp/v03-boot.py
blender -b --python-exit-code 1 -P /tmp/v03-bow.py -- --output /tmp/v03-bow
blender -b --python-exit-code 1 -P /tmp/v03-boot.py -- --output /tmp/v03-boot
blender -b --python-exit-code 1 -P workbench/r-experiments/probe_vroid_character_art.py -- \
  --base VRoid-Character-V02.blend --hair HairSample_Female.vrm \
  --bow /tmp/v03-bow/model.blend --boot /tmp/v03-boot/model.blend \
  --out VRoid-Character-V03.blend --report v03-character-art.json
blender -b VRoid-Character-V03.blend -t 4 --python-exit-code 1 \
  -P workbench/r-experiments/render_v03_character_art.py -- --out /tmp/v03-renders
```
