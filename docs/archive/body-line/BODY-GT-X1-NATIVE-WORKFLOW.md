# X1：30 分钟成熟服装流程竞争性对照（E6 自研 vs Blender 原生工作流）

> 状态：实验记录（2026-12-23，探索性，初始预算 30 min，单轮）。触发：E6 审查（`66e142f`）判定「技术进展真实但投入产出比下降」——渲染里裙子穿模、靴子只有靴筒、袜子变形一般；要求暂停 E7 式自研扫描，以 E6 为基线 A，做 B/C/D/E 路线的最小真实对照，先看渲染再看指标。
>
> 脚本：`workbench/body-gt/x_blender_native_probe.py`（单文件、只读 E6 既有 `out/e6/char/e6_character.npz`，不重新生成任何几何）
> 证据：`docs/media/evidence/body-gt/e6/x1/x1_native_report.json` + 4 张并排对照 webp
> 测试：`tests/test_x1_evidence.py`

## 0. 结论先行

- **B（单层网格 + Blender Solidify）：可以替代 E6 的显式双层袜壳的「建壳与封口」逻辑（审查后收紧：仅证明拓扑与外壁位置等价）。** 只保留外壁四边面 + 袜尖外扇（4,145 v / 4,144 f），挂 `Solidify(2 mm, offset=-1, rim)`，求值后网格与 E6 双层袜**同拓扑**（8,290 v / 8,344 f），外壁顶点与 E6 外壁逐点误差 **0.0012 mm**。内壁、袜口封边环、内帽扇与「成对推挤」的配对逻辑可以不再自研；厚度变成修改器滑块。**未证明等价的部分**：Solidify 生成的内壁顶点位置/法线、自动 UV、内壁与身体的动态间隙是否与 E6 一致——本轮均未检查，因此只支持「简化方向」，不等于全面替代 E6。
- **C（裙子）：组合方案（渐变权重 + 静止外侧 4 mm 贴合 + Solidify 1.5 mm）使可见穿模消失；但三因素同时改变，不能单独归因于「原权重是主因」（审查后收紧）。** 换成传统做法——躯干主导渐变权重（腰 0→下摆 0.45，左右腿按 `tanh(x/0.05)` 交叉淡化）+ Solidify 1.5 mm + 静止身体上的 Shrinkwrap-outside 等距（4 mm，仅推 98 个褶谷顶点，最大 12.19 mm）——背视腰臀破口在渲染中消失。射线穿出计数（见 §2 口径）：**E6 128 → X1 49**（同一姿态 D4）。权重规则本身仍值得替换（传统做法不逐顶点继承双腿权重），但需单因子消融才能定量归功。
- **C2（靴子，定位仅概念验证，不再优化）：袜面派生鞋面能包住脚，但「几何包裹正确 ≠ 物件结构语义正确」——袜子是跟随脚趾的贴体柔性面，鞋靴是鞋楦/鞋头/鞋底/后跟/鞋面分区的刚性结构；平滑+外推只能得到「刷了棕色漆的袜子 + 靴筒」。** 取靴筒下缘以下（z < −0.7233）的袜子外壁 2,969 v / 2,968 f → 10 轮拉普拉斯平滑（抹平脚趾）→ 沿袜面法线外推 4 mm（Shrinkwrap-outside 语义）→ Solidify 2 mm 向外 → 深色平底鞋底（12 mm）→ 与既有靴筒拼成一只**包脚**的靴子。渲染里已是完整短靴，但仍是原型：脚尖处袜尖仍偶有穿出、鞋底边缘有锯齿、轮廓偏「雨靴」。
- **E6 保留为基线 A**（几何、UV、原生蒙皮一致性、负结果都在 master）。本轮**没有**动 E6 代码，也**没有**跑 D（布料模拟）与 E（外部服装生成器）——见 §1 的并行覆盖说明。
- **欧拉数口径**：用户按 V=8,290、E=16,632、F=8,344 算出 χ=2，正确；并行会话已在 `BODY-GT-E6-SOCK-SYSTEM.md` 把「欧拉数 1」改成「闭合表面的欧拉示性数 2（不是实体欧拉数）」，本轮复核 V−E+F=2 无误（trimesh 早先读出 1 是口径错误，不应再引用）。

## 1. 前 10 分钟：成熟做法调研 + 已有覆盖

传统角色美术师/游戏美术管线的共识（本轮检索）：

- 贴体服装（袜、紧身衣）：**Shrinkwrap 把衣服「裹」到身体上** → **Data Transfer 修改器把身体的顶点组按 Nearest Face Interpolated 拷给衣服**（映射到最近面并插值权重，再在折线处 Smooth）→ 厚度交给 **Solidify**（来源：VRCMods「How to Make Clothing for a VRChat Avatar in Blender」；CGbox 权重转移教程）。这就是路线 B 与 C 的合体。
- 宽松/跨腿服装（裙子）：**不要逐顶点继承双腿权重**；手工/渐变权重 + **Corrective Smooth / Shrinkwrap** 修穿插，布料模拟作为最后手段（aVersion of Reality「Stretchy Skirt Rigging」：建模→骨盆/大腿权重+Corrective Smooth→Shrinkwrap 修交叠，无布料模拟）。
- 用模拟做贴合后再固化：cvELD ShellFit（Blender Cloth relax → 存为 Shape Key），属 D 路线。

并行会话在 `origin/master` 已覆盖「成熟资产」一侧，本轮不重复：

| 已有（origin/master） | 与本轮 X1 的关系 |
| --- | --- |
| R2a CC0 VRM 离线导入 → JK 少女（`docs/R2A-VRM-IMPORT.md`）：双马尾+五官+衬衫+橙领结+百褶裙+过膝袜+乐福鞋，36.4 s | 路线 E/C 的「现成资产」证明：**外观上限远高于 E6 自研**；硬缺口是乐福鞋非短靴、服装在同一 `Body` 多材质网格里不可独立编辑 |
| VRoid 服装可逆拆分 / 材质分层（`0145574`、`d079711`） | 解决「同一网格里把服装拆出来」的可编辑性问题 |
| V02 短靴拟合 + 48 帧原生运动（`c77c0c5`） | 路线 C 的靴子一侧已有可动结果 |

因此 X1 只回答剩下的、别人没答的问题：**E6 自研的 748 行袜系统 + 手写权重里，哪些可以当场删掉交给 Blender 原生修改器，且同样一份 E6 身体上渲染是否真的更好看。**

## 2. 实验与实测（同一 E6 身体、同一 D4 姿态：右髋 30°/膝 40°/踝 20°，其余骨零姿态）

单次 Blender 5.2.5 LTS headless 运行，Cycles CPU 24 samples，720×900。全部在 `x_blender_native_probe.py` 内完成：

| 路线 | 做法 | 实测 | 判断 |
| --- | --- | --- | --- |
| **B 袜** | `sockR/sockL` 只取外壁偶索引四边面 4,088 + 外帽扇 56 → 压紧顶点 4,145；`Solidify(thickness 0.002, offset -1, rim, mat_offset 2)` + `Armature(DQS)` | 单层基网格 4,145 v / 4,144 f；修改器求值后 8,290 v / 8,344 f = E6 双层袜；外壁 vs E6 `sockR_S` 最大误差 **0.0012 mm**（左 0.0003 mm） | **替代成功**，可删内壁生成逻辑 |
| **C 裙** | 权重 = `(1−leg)·W_torso + leg·(fl·W_legL + (1−fl)·W_legR)`；`leg = 0.45·smoothstep((t−0.25)/0.65)`（t=0 腰→1 下摆）；`fl = ½(1+tanh(x/0.05))`，左腿 = +x；`lowerleg/foot/toe ×0.40`；top-8 压缩。+ `Solidify 1.5 mm` + 静止身体外侧 4 mm 间隙（Shrinkwrap-outside 等价，沿着轴线射线 98 个顶点被推，最大 12.19 mm） | 射线计数：裙带内 534 个身体顶点，**E6 穿出 128 → X1 49**；背视/近景渲染无可见破口 | **替代成功**（同一姿态）；权重规则仅 25 行 |
| **C2 靴** | 靴筒沿用 E6（z −0.7683…−0.3949）；鞋面 = 单层袜在 z<−0.7233 的外壁 2,969 v / 2,968 f → 10 轮拉普拉斯（边界固定）→ 对袜壳 `BVHTree.find_nearest` 若有符号距离 <4 mm 则沿袜法线推到 4 mm（全部 2,969 点被推）→ Solidify 2 mm 向外；鞋底 = 鞋面 z<zmin+30 mm 的 1,095 面压平到 zmin+2 mm + Solidify 12 mm | 渲染：包脚完整靴子；**残留**：袜尖最前端仍穿出一小块蓝、鞋底边缘锯齿、轮廓偏厚重 | **部分成功**：证明「靴面不必新写鞋楦」，但离成品靴还有距离 |

**口径与局限（必须与数字一起引用）**：

- 「穿出计数」= 裙带高度内（裙 z 范围 ± 边距，且 r<0.17 m）的 posed 身体顶点沿水平向外射线打 posed 裙面，`BVHTree.ray_cast` 无命中即计 1。它**不区分**裙摆下方自然空隙与真实穿模，只用于同姿态 A/B 对比，不是几何穿模证明；X1 剩余 49 个未逐一归因。
- 只验证了 **1 个姿态 × 1 个体型**，没有做扫描、没有做精确三角相交、没有验证 UV（Solidify 自动生成的 UV 与 E6 手写 UV 是否一致未检查）。
- 靴面平滑与推挤在 NumPy 里做（约 30 行），Shrinkwrap 修改器本身没有直接挂在 Blender 里（因为要先平滑去掉脚趾再外推），语义等价但**不是** Blender 原生 Shrinkwrap 节点。

## 3. 渲染对照（左 = E6 基线，右 = X1 原生方案）

- 背面近景（裙子穿模由 4 处大破口缩为 0 可见、靴子包脚）：`docs/media/evidence/body-gt/e6/x1/x1_back_e6_vs_native.webp`
- 正面近景：`docs/media/evidence/body-gt/e6/x1/x1_front_e6_vs_native.webp`
- 裙摆近景：`docs/media/evidence/body-gt/e6/x1/x1_hem_e6_vs_native.webp`
- 靴子低机位近景（左：只有靴筒、袜脚裸露；右：包脚靴 + 鞋底，袜尖小穿出可见）：`docs/media/evidence/body-gt/e6/x1/x1_boots_e6_vs_native.webp`

## 4. 决策与可简化项

1. **袜：E7 不需要再自研双层壳。** 若保留 E6 袜路线，构袜改为单层外壁 + Solidify；`e6_sock_system.py` 里的内壁顶点/内帽扇/袜口封边环/「内外壁成对」姿态矫正配对可以删除，姿态矫正只需处理单层外壁（推挤后 Solidify 自动生成内壁）。**未在本轮改 E6 代码**，待用户确认。
2. **裙：权重不应逐顶点继承人体。** 已证实躯干主导渐变 + 左右腿交叉淡化即可消除可见穿模；若继续用程序化裙，应把该规则写进构图脚本，并加静止 Shrinkwrap-outside 间隙。
3. **靴：走「袜壳派生鞋面」或直接用成熟资产里的完整靴。** 前者 40 行左右可复现且已有包脚雏形；后者在并行会话 V02 短靴已可动。要真正好看，建议下一步在 R2a VRM 角色上做（乐福鞋 → 短靴的替换），而不是继续修 E6 的程序化靴筒。
4. **路线 D（布料模拟）/ E（外部服装生成器）本轮未跑**：预算内先验证了「零新代码的原生修改器/权重」已能解决用户点名的三处可见问题；D/E 已有并行 R 系列的评估与筛选记录（`docs/ROADMAP-R-EXPERIMENTS.md`、`docs/R2A-VRM-IMPORT.md`），不在 X1 重复。

## 5. 未解决 / 下一步建议（X1 收口）

> 用户 2026-12-23 审查结论：认可 X1 的探索节奏；保留单层袜 + Solidify、裙渐变权重与静态贴合的实验经验；**暂不全面重构 E6**；**不继续优化袜面派生靴子原型**（演示装配能力即可）；后续转 X2：研究传统美术师如何制作真正的鞋靴（鞋楦/鞋头/鞋底/鞋面/踝部过渡/结构分区）并转化为 Motion Studio 可复用能力。


- 靴尖袜穿出：把鞋面外推余量按脚趾区域加密（或鞋面边界从 z 切改为沿踝线切）即可，本轮未继续调。
- 姿态/体型泛化：X1 只测 D4 单姿态；若走 E6 程序化裙/袜，需要最少 3 姿态（直腿、屈膝 40、屈膝 90）×2 体型复验权重规则（裙子屈膝 90° 时的贴身程度尚未看）。
- 优先方向：用户核心目标是「真正穿着 JK 裙、长袜和靴子的二次元角色」。本轮与并行结果表明该目标的最短路径是 **R2a VRM 角色（成熟资产）+ 可用 Blender 原生手艺修它的服装（拆分、换靴、鞋面替换）**，E6 保留为可编辑的程序化基线/教学资产。

## 6. 复现

```bash
cd /home/user/motion-studio-body-review
# 需先有 E6 运行产物（ignored）：workbench/body-gt/out/e6/char/e6_character.npz
/home/user/blender-5.2.5-linux-x64/blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P workbench/body-gt/x_blender_native_probe.py -- \
  --npz workbench/body-gt/out/e6/char/e6_character.npz --out workbench/body-gt/out/e6/x1 --render
# 仅重算指标不渲染（约 8 s）：去掉 --render
# 仅看 native 视图（约 50 s）：加 --only-native
python3 -m pytest tests/test_x1_evidence.py -q
```

`out/e6/x1/` 产物：`x_native_report.json`、`x1_{back,front,boots,hem}_{e6,native}.png`（e6 视图来自第一轮，同场景同基线）。