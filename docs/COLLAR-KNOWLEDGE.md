# 折叠领与翻边建模知识专项 — L7 衬衫翻领 / 水手领 / 袖口

本文件记录 L7 的一轮完整实验：**把「折叠截面沿闭合或开放参考线扫掠」当作一个可迁移的建模知识**，用三件资产 + 四个负控 + 一条真实人类操作路线 + 统一 JK 穿戴验证来证明它。

L1–L4 解决「二维轮廓 → 三维实体」（星形发卡、镂空扣框、皮革腿环、带扣腿环），L5–L6 解决「空间曲线 → 自由曲面」（飘带、发束、弯曲装饰角）。L7 要解决的是第三件事：

> 一条薄片要**沿着一个参考曲面折起来**，并在折线处同时具备立起、翻折、垂落、厚度四种结构。

## 1. 结论速览

| 结论 | 证据 |
| --- | --- |
| 一次非破坏扫掠即可生出真实翻领（立领 + 翻折 + 翻领面 + 厚度），无需手写顶点 | `Collar_Shirt`：闭合流形、Euler 2、亏格 0、自交 0、体积 17.35 cm³ |
| 领线不是坐标常量，而是从服装几何里测出来的 | 领线半径实测 56.0–75.4 mm，来自 72 条射线 × 高度带 × 角度窗口 |
| 同一折叠截面换参考帧就能变成袖口 | `Cuff_Sleeve`：同一 `fold_path`，参考帧从竖直颈线换成手臂轴，tilt 90° |
| 端部收窄是必须的，否则领尖变成刀片 | 三件资产都用 per-point radius key（0.50–1.28）控制宽度 |
| 真实翻领必然在根部压在衣服上，不能用「全程 ≥1 mm 间隙」当门禁 | 改为**根部承载区**语义：根部允许接触，根外必须 0 |
| 圆形近似的人工路线会把脖子切进去 | 人工路线 Body 精确相交 8 对、最深 0.428 mm；程序路线 Body 0 对、间隙 4.34 mm |
| Curve 对象无法承载顶点组，所以形变肢体上的刚性附件必穿 | Blender 报错 `VertexGroups.new() is not supported for 'Curve' objects`；袖口 Walk 每帧 8 对穿袖 + 8 对穿手臂 |

## 2. 一键复现（小白版）

```bash
R=/home/user/motion-studio          # 仓库根（本分支 exp/collar-knowledge）
B=/home/user/motion-studio-sockboots/build/collar-knowledge
mkdir -p "$B"

cd "$R"
# 0) 三件资产 + 4 负控 + 1 条真实人类路线（约 60 s，含领线测量）
/home/user/bin/blender -b -P workbench/collar-knowledge/build_assets.py -- --out-dir "$B"
#   产物：$B/collar-knowledge-assets.blend、collar_metrics.json

# 1) 统一 JK 穿戴：REST + Walk 10 帧（约 60 s）
/home/user/bin/blender -b -P workbench/collar-knowledge/wear_assets.py -- --out-dir "$B"
#   产物：$B/collar-knowledge-worn.blend、wear_metrics.json

# 2) 资产静帧 11 张（含线框、负控对照表；约 7 min）
/home/user/bin/blender -b -P workbench/collar-knowledge/render_assets.py \
    -- --blend "$B/collar-knowledge-assets.blend" --out-dir "$B/renders"

# 3) JK 穿戴 6 张（全身 3 张 + Walk 3 张；约 2.5 min）
/home/user/bin/blender -b -P workbench/collar-knowledge/render_worn.py \
    -- --blend "$B/collar-knowledge-worn.blend" --out-dir "$B/renders/worn"

# 4) 静态证据回归（不需要 Blender；约 0.2 s）
python3 -m pytest tests/test_collar_knowledge.py -q
#   或：python3 -m unittest tests.test_collar_knowledge -v
```

依赖：Blender 5.2.5（`/home/user/bin/blender`）、统一角色 `/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend`、仓库内 `workbench/modeling-knowledge/mk_lib.py` 与 `workbench/curve-knowledge/curve_lib.py`。

## 3. 数学模型：折叠截面沿参考线扫掠

中心线（领线或袖口环）：

$$
C(s),\quad s\in[0,1]
$$

在每个位置建立旋转最小化标架 $\{T,N,B\}$，截面本身不再是一个圆，而是一条**折叠路径** $(x(u),y(u))$：沿法向 $N$（向外）扩展、沿副法向近似 $B$（向上）扩展：

$$
P(s,\theta)=C(s)+a(s)\cos\theta\,N(s)+b(s)\sin\theta\,B(s)
$$

折叠路径分三段：

| 段 | 几何含义 | 参数 |
| --- | --- | --- |
| 立领 stand | 从领口向上（带外倾 `lean_deg`） | `stand_mm`, `lean_deg` |
| 翻折 roll | 过顶的四分之一弧 | `fold_mm`（翻折半径） |
| 翻领面 fall | 向外并向下垂落 | `fall_mm`, `drop_mm` |

再把这条折线按厚度 $t$ 沿法线双侧偏移成闭合薄环，作为隐藏的 `2D POLY` 截面对象（`MK_Collar_Profiles`，`hide_render`）。因此：

- **一次扫掠**就得到「立起 + 翻折 + 翻领面 + 厚度」四件事；
- 截面在对象上，美术师改折线即可改领型，不用重新跑生成器；
- 中心线可以是**闭合环**（袖口）也可以是**开放折线**（衬衫领、水手领）。

### 3.1 数学概念 ↔ 人类操作 ↔ Blender 程序化表达

| 数学概念 | 人类建模操作 | Blender 程序化表达 | 本专项用法 |
| --- | --- | --- | --- |
| 参考线 | 沿领口放一条曲线 | `Curve`（Bezier） | 领线 14 点 / 袖口 16 点 |
| 截面 | 画一条折线截面并设为 Bevel Object | `bevel_object` | 隐藏折线截面 |
| 截面方向 | `Ctrl+T` 倾斜 | `bezier_point.tilt` | 袖口 90° 转帧 |
| 截面宽度 | `Alt+S` 半径 | `bezier_point.radius` | 端部收窄 0.50 |
| 闭合环 | 曲线首尾相连 | `use_cyclic_u` | 袖口 |
| 厚度 | Solidify 或闭合截面 | 闭合薄环截面 | 1.2–1.4 mm |
| 翻折 | 手动环切 + 旋转 + 缩放 | 折线路径参数 | `fold_mm` |

## 4. 领线是被测出来的，不是写死的

`collar_lib.ring_loop` 的做法（三轮实测后定稿）：

1. 固定高度 `z0 = 1.326 m`（在下巴以下 28 mm，避开头部遮挡），
2. 每个角度打 8 条水平射线，采样高度带 `z0-2 mm … z0+13 mm`（覆盖立领到翻折顶），
3. 只取 `Tops`（衬衫 + 马甲合并对象）的最外层命中，半径钳制 50–78 mm，
4. **角度窗口取最大值**（72 采样 → 24 控制点，每点取 ±半窗最大），
5. 前中加 `front_dip 5 mm` 的凹口 + 6 mm 外放间隙。

第 4 步是决定性的：单条射线看起来没问题，但建出来的领子会正好撞进两条射线之间的马甲鼓包。窗口取最大值把「看起来没穿」变成「证明没穿」。

实测领线：`r_min 56.0 mm`、`r_max 75.4 mm`（肩缝处最宽）。

> 为什么不直接找服装的领口边界环？`Tops` 最大的开放边界环有 160 个顶点，把下摆、领口、袖窿连成一条 z 0.89–1.335 的连续边界，不是干净领线。

## 5. 逐件拆解

### 5.1 `Collar_Shirt`（core，开放前襟）

| 参数 | 值 | 实测 |
| --- | --- | --- |
| stand / fold / fall / drop | 12 / 7 / 26 / 18 mm | 每楔形竖向跨度 14.71 mm（min）/ 17.90 mm（mean） |
| 厚度 | 1.4 mm | 体积 17.35 cm³ |
| 外倾 | 12° | 折叠角 131.3° |
| 前襟开口 | 72°（约在蝴蝶结下方收口） | 端部半径 key 0.55 → 0.88 → 1.0 |
| 拓扑 | 闭合流形、Euler 2、亏格 0、自交 0 | 7106 verts / 7136 faces |
| 配合 | `Tops` 根部 8 对接触（设计意图）、根外 0；`Body` 0 对，间隙 4.34 mm | 门禁 9/9 通过 |

> 12 mm 的 stand 是被马甲领口遮住一半的：视觉上领子从马甲 V 领里冒出来，这正确。

### 5.2 `Collar_Sailor`（transfer，宽幅水手领）

同一折线截面，只改三件事：

- `fall 34 mm` / `drop 12 mm`（更宽更平），
- `stand 9 mm`（更矮，因为水手领主要靠翻面），
- per-point radius key 中部 1.28（背部最宽）、端部 0.50。

实测：竖向跨度 9.61 mm（min）/ 14.13 mm（mean），翻出量 26.42 mm（min）/ 39.50 mm（mean），体积 24.86 cm³，自交 0，根外 0。

**这一件证明的是「宽度场」而不是「新算法」**：同一 `fold_path`、同一扫掠、同一审计，只改了每点半径与三个长度参数。

### 5.3 `Cuff_Sleeve`（novel transfer，换参考帧）

这件不改截面、只改**参考帧**：

- 参考线从「竖直颈线」换成「绕上臂轴（+X）的圆环」：圆心 `(0.205, 0, 1.257)`、半径 63 mm、16 点闭合；
- `tilt = 90°` 让截面的「上」方向对齐手臂轴，所以立领变成袖口立边、翻领面变成向外翻的袖边；
- `stand 10 / fold 5 / fall 14 / drop 7 mm`。

实测：闭合流形、Euler 0、亏格 1（环面拓扑，与 L5/L6 的管状 Euler 2 明确区分）、自交 0、体积 12.33 cm³；REST 下与 `Tops` 间隙 2.95 mm、与 `Body` 25.0 mm。

> 参考帧是被测出来的：手臂 X=0.17–0.23 m 区间 `Tops` 外径 59–62 mm、中心 z≈1.257。最初把袖口放在 x=0.246（袖子末端）会吊在空中，是经过两轮渲染才定位到这个区间的。

## 6. 真实人类 Blender 操作路线 vs 程序路线

人工路线完全用真实算子，不写顶点：

```
mesh.primitive_circle_add(vertices=24, fill_type='NOTHING')
顶点吸附到实测平均颈半径 65.46 mm / 高度 1.326
mesh.delete(ONLY_FACE)                        # 开放边界，无盖
mesh.extrude_edges_move(+stand 12 mm)         # 拉出立领
transform.resize(1.05)                        # 外扩一点
mesh.extrude_edges_move(-(stand+0.55*fall))   # 下压出翻领面
SOLIDIFY(1.4 mm, apply=False)                 # 不 Apply
```

| 指标 | 程序路线 | 人工路线 |
| --- | --- | --- |
| 领圈形状 | 逐角实测领线 | 正圆（平均半径） |
| 与实测领线最大偏差 | 0 mm（就是领线） | **9.97 mm** |
| 开放前襟 | 有（72° 开口，收在结下） | **没有**（整圈闭合，环面 Euler 0） |
| `Tops` 相交 | 8 对（根部） | 8 对（根部） |
| `Body` 相交 | **0 对**，间隙 4.34 mm | **8 对**，最深 **0.428 mm**（切进脖子） |
| 可编辑性 | Curve + 隐藏截面，全部参数在 | 网格 + 未 Apply 的 SOLIDIFY |
| 场景三角面 | 7136 | 48（片）+ 修饰器求值后 144 |

结论很直白：**手搓圆环能做出「像领子」的东西，但会切进脖子，也做不出前襟开口**。这不是 AI 更强，而是「先测量目标曲面」这一步的差别——人类美术师同样需要这一步（用 Shrinkwrap / 吸附 / 微调），只是通常凭手感做完不记录。

## 7. 负控：验证器能拒绝「看起来差不多」

4 个负控，每个都必须在指定门禁上失败（`collar_gates` 9 项布尔门禁）：

| 负控 | 构造 | 实际失败门禁 | 关键读数 |
| --- | --- | --- | --- |
| `NC_FlatStand` | `stand 1.5 mm`（几乎没有立领） | `stand_ok`、`fit_ok`、`self_intersections` | 竖向跨度 5.4 mm；根部外 8 对相交 |
| `NC_SunkCollar` | 领线内缩 −9 mm（陷进衣服） | `fit_ok` | 根部外 8 对相交（根内只剩 0 对） |
| `NC_Overfold` | `drop −12 mm`（翻领面往回卷） | `self_intersections`、`fold_angle_ok` | 自交 8 对；折叠角越界 |
| `NC_OpenSheet` | 截面用**不闭合**折线 | `closed_manifold`、`boundary_edges` | 边界边 > 0，无闭合体积 |

`NC_OpenSheet` 是最有价值的一个：它外观和真领子几乎一样，但**没有体内外之分**，因此无法参与布尔、无法算体积、无法做穿透判定。这条负控把「薄片」和「有厚度的折体」在数据上分开了。

## 8. 统一 JK 穿戴与 Walk 动态验证

绑定策略（保持非破坏）：

- 两件领子：`BONE` 父级到 `J_Bip_C_Chest`（刚性跟胸，领子本来就不该跟着手臂动）；
- 袖口：`BONE` 父级到 `J_Bip_L_UpperArm`。

Walk（`Walk_M2M_Female_CC0`，24 fps，帧 1–34，采样 10 帧）实测：

| 资产 | REST 根外相交 | Walk 10 帧根外相交（Tops / Body / Face / Hair / Skirt） | 自交 |
| --- | --- | --- | --- |
| `Collar_Shirt` | 0 / 0 / 0 / 0（根部区内的 8 对接触为设计意图） | 0 / 0 / 0 / 0（10 帧全 0） | 0 |
| `Collar_Sailor` | 0 / 0 / 0 / 0（同上） | 0 / 0 / 0 / 0（10 帧全 0） | 0 |
| `Cuff_Sleeve` | 0 / 0 / 0 / 0，REST 间隙 2.95 mm | **Tops 12–85 / Body 0–66（逐帧，`limit=200`）** | 0 |

绑定语义在 v3 之后有一处重要修改：**`Body` 不再按"是否相交"判，而是按"归因"判**。宿主 `Tops` 本身就有 6 处外表面穿透（见 `docs/GARMENT-FIT.md`），凡是"这具身体三角形同时也切着 `Tops`"的接触算**继承**，不怪配件；只有身体三角形并不切 `Tops` 的接触才是配件自己的问题。逐帧归因（`limit=200`）：

| 帧 | 1 | 5 | 9 | 13 | 17 | 21 | 25 | 29 | 33 | 34 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 领子（两件）归因 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 袖口归因 | 162 | 149 | 150 | 165 | 0 | 278 | 149 | 172 | 158 | 162 |

袖口**依然不合格**，而且这次是"确实怪它"：圆环内缘（x ≈ 0.205 − 0.063 = 0.142）直接切穿躯干侧壁，而躯干那些三角形根本不和马甲相碰，所以不算继承。这反过来验证了归因逻辑是对的——它没有把真问题洗掉。

领子在帧 13 上 Tops 最小距离 0.005 mm——这是折顶与马甲领口贴在一起，属设计意图；根外仍为 0。

**袖口这一条是失败记录，必须写清楚**：袖口 REST 干净（2.95 mm 间隙），但一走动就在袖筒和手臂上持续相交（根外 Tops 12–85 对 / Body 0–66 对）。原因是结构性的，`Curve` 对象不支持顶点组（实测报错 `VertexGroups.new() is not supported for 'Curve' objects`），只能刚性挂一根骨。

### 8.1 L7.5 实验：曲线母版 → 蒙皮副本（能跟随，但修不好贴合）

按 §8 的结论，本轮把这条链路真的补上了：`skin_copy.py` 把可编辑的曲线母版烘焙成网格副本，权重从宿主袖筒（`Tops`）按 k=4 反距离² 转移 + 2 次拉普拉斯平滑，再挂 `Armature`；母版移入 `MK_Collar_Masters`（隐藏），副本进 `MK_Collar_Skinned`，两者靠 `mk_master_curve` / `mk_skinned_copy_of` 互相指认。

管线本身是好的：

| 指标 | 实测 |
| --- | --- |
| 副本顶点 | 6528（与母版一致，焊接后无重复） |
| 用到的骨 | 3 根（`J_Bip_L_UpperArm` 0.964 / `J_Bip_C_UpperChest` / `J_Bip_L_Shoulder`） |
| 平均骨/顶点 | 2.37，未赋权顶点 0 |
| 是否真的跟着手臂动 | 是：Walk 中 bbox x 0.096–0.244 → 0.019–0.166（刚性挂载不会这样） |
| 权重是否正确 | 与最近宿主顶点相比 L1 差 0.013（均值）/ 0.049（最大） |

**但穿模没有变好。**同为三帧、同样 `limit=200` 的精确三角-三角相交：

| 帧 | 刚性挂载（Tops / Body） | 蒙皮副本（Tops / Body） | 到 Tops 最小距离 |
| --- | --- | --- | --- |
| 1 | 154 / 162 | 154 / 159 | 0.0056 → 0.0126 mm |
| 13 | 154 / 174 | 162 / 164 | 0.0048 → 0.0040 mm |
| 25 | 164 / 160 | 160 / 160 | 0.0320 → 0.0099 mm |

两组数字差别不到 10%，也就是说：**这不是绑定问题，是贴合问题**。几何上的原因很直白——袖口外径 84 mm（63 mm 参考半径 + 14 mm 翻出），而摆臂后手臂轴线离躯干只有 ~40 mm、该高度带上的袖筒/躯干半径只有 50 mm 左右，一个 84 mm 的刚性圆环放在那里，无论怎么蒙皮都必然压进袖子与躯干。蒙皮只解决「跟着动」，不解决「尺寸对不对」。

由此得到一条比「一定要蒙皮」更准确的结论：

> 对于贴合形变肢体的环状配件，**蒙皮是必要不充分条件**；真正要改的是造型方式——把袖口做成袖筒表面的偏移壳（shell，半径 = 袖子局部半径 + 2 mm，共享宿主权重），而不是一个独立圆环。这对 L8 靴筒同样成立：靴筒不是套在腿上的环，而是腿表面的偏移壳。

本轮也确认了两个测量口径的坑，避免以后重复踩：用「最近点 + 法线符号」算有符号间隙，在单面壳（`Tops`）上会得到 −29 mm 这种假值；`exact_outside_root` 用默认 `limit=8` 会把真实对数截断成 8，必须显式 `limit=200`。

### 8.2 为什么「袖口永远在 Body 上穿」：基础服装的 335 对里只有 6 对是缺陷

在试过刚性挂载、蒙皮副本、偏移壳、`Shrinkwrap` 四种做法之后，袖口对 `Body` 的相交始终存在（0–22 对）。停下来量基线（`probe_base_fit.py`，REST，`limit=5000`）：`Tops` × `Body` = **335 对**，最小距离 0.009 mm；`Skirt` × `Body` = 72 对。

但这 335 对不能直接当缺陷。按"到最近开口的距离 + 法线朝向"分类（`workbench/garment-fit/classify_base_fit.py`，详见 `docs/GARMENT-FIT.md`）：

| 衣服 | 总相交 | 开口穿越（正常） | 内衬层（正常） | 外表面穿透（缺陷） |
| --- | --- | --- | --- | --- |
| `Tops` | 335 | 233 | 96 | **6** |
| `Skirt` | 72 | 50 | 8 | **14** |

结论有三条：

1. **袖口被顶到，是 `Tops` 那 6 处外表面穿透造成的**——它们正好位于两侧袖子（x ±0.21、z 1.29），也就是袖口所在位置。这不是绑定的错，也不是袖口造型的错。
2. **配件门禁不能用全身体相交**，要按归因判：与宿主同位置的接触算继承。这条规则已经落地到代码（`collar_lib.body_contact_attribution` + `collar_gates` 的 `Body` 分支，`wear_assets.py` 逐帧重建继承集合）。实测结果：两件领子归因全 0（合格），袖口归因 0–278（不合格，且是真不合格）。
3. **不要试图把整件衣服推出去**：`Shrinkwrap(offset=3 mm)` 修全部内部顶点让 `Tops` 的穿透 102 → 131；只修外表面并沿身体法向推，`Tops` 6 → 17 且新增 40 对自交，`Skirt` 14 → 14 不动。这些接触是切向擦过，局部推顶点只会把布推到别处再穿回来。

因此 L8 的前置不是"修 335 处"，而是：先把配件门禁改成宿主表面口径（6 处仍然存在，需从建模侧加厚袖筒解决），再谈靴筒。靴筒同理——`Skirt` 的 14 处外表面穿透在胯部，靴筒贴着腿时会被裙摆的穿透噪声干扰。

### 8.3 试过但失败的第五种做法：把圆周参考线换成「实测贴合环」

归因说明袖口确实切在躯干侧壁上（§8 表），那最直接的想法就是把 63 mm 圆周换成沿袖子逐角度实测的环线（`collar_lib.limb_ring_loop`：绕手臂轴 72 个方向各投一条射线量袖子半径，取邻域最大，再加 4 mm 间隙）。

实测（REST，`limit=200`）：

| 参考线 | 对外表面 `Tops` | 对 `Body` | 最近距离 |
| --- | --- | --- | --- |
| 圆周 r=63 mm（已发布） | **0** | **0** | 2.95 mm |
| 实测贴合环 + 4 mm 间隙 | **200（截断）** | **200（截断）** | 0.003 mm |
| 实测贴合环 + 8 mm 间隙 | 200（截断） | 200（截断） | 0.003 mm |

加间隙没用，说明问题不在半径大小。原因是**扫掠坐标架**：这条环线的半径逐角度在 40–62 mm 之间变化，曲线扫掠的平行移动标架随之旋转，再叠加 90° tilt，折叠截面的 fall 侧在某些角度会朝内侧翻，于是整圈扎进袖子里。圆形参考线之所以能过，恰恰因为它规整、标架不扭。

结论：**"逐角度实测半径"这条在领子上成立的经验，不能直接搬到带 tilt 的肢体环上**；要搬得先换成显式构造标架（每个控制点给定切线/法线/副法线），而不是依赖曲线扫掠的自动标架。这条已记进未解决项。

## 9. 知识迁移结论

这一轮真正沉淀下来的可迁移知识只有四条：

1. **折叠 = 一条截面折线**（stand → roll → fall），换长度参数就是衬衫领/水手领，换参考帧就是袖口；
2. **参考线必须测量**（高度带 + 角度窗口取最大值），否则「看起来没穿」和「证明没穿」是两件事；
3. **根部承载区**是服装类资产唯一合理的穿透语义：衣服上的饰品在根部是缝/压在衣服上的，全程零接触是伪需求；
4. **形变肢体上的贴合件必须蒙皮，而且蒙皮只是必要条件**：蒙皮让配件跟着动（§8.1 已验证 bbox 随姿态移动），但不会修正尺寸；环状配件还要改成宿主表面的偏移壳。

下一步（L8 分体式短靴）应复用第 2、3、4 条：鞋楦截面测量、鞋面与腿的根部关系、鞋筒必须做成腿表面的偏移壳并蒙皮。**不建议**为靴子新写一套生成器；`skin_copy.py` 已经是这条链路的可用零件，只差把「独立环」换成「偏移壳」。

## 10. 证据索引

| 文件 | 内容 |
| --- | --- |
| `docs/media/evidence/collar-knowledge/collar_metrics.json` | 领线测量、三件资产全量审计、4 负控、人工路线 |
| `docs/media/evidence/collar-knowledge/wear_metrics.json` | 绑定方式、REST 与 Walk 10 帧、袖口局限记录 |
| `docs/media/evidence/collar-knowledge/render_report.json` | 11 张资产渲染（含 2 张线框、1 张负控对照表） |
| `docs/media/evidence/collar-knowledge/render_worn_report.json` | 6 张穿戴渲染（含 Walk 第 13 / 25 帧） |
| `docs/media/evidence/collar-knowledge/*.webp` | 上述渲染的 WebP 版本（质量 82） |
| `workbench/collar-knowledge/collar_lib.py` | 折叠截面、领线测量、根部区穿透、门禁 |
| `workbench/collar-knowledge/build_assets.py` | 三件资产 + 4 负控 + 人工路线 |
| `workbench/collar-knowledge/wear_assets.py` | 骨绑定 + Walk 复核 + 刚性/蒙皮 A/B + 局限记录 |
| `workbench/collar-knowledge/skin_copy.py` | 曲线母版 → 蒙皮副本（权重转移 + 平滑 + Armature） |
| `workbench/collar-knowledge/probe_base_fit.py` | 基础服装自穿基线（REST，`limit=5000`） |
| `workbench/garment-fit/classify_base_fit.py` | 三类判定（开口 / 内衬 / 外表面），见 `docs/GARMENT-FIT.md` |
| `docs/media/evidence/collar-knowledge/base_fit.json` | 上述基线读数 |
| `workbench/collar-knowledge/render_assets.py` / `render_worn.py` | 渲染套件 |
| `tests/test_collar_knowledge.py` | 静态证据回归（不需要 Blender） |

### 已知未解决问题

1. **袖口动态穿透**（见 §8.1 / §8.2）：蒙皮副本能跟随、权重正确，但穿模未改善；四种做法（刚性 / 蒙皮 / 偏移壳 / Shrinkwrap）都挤在同一处，而那一处的根因是 `Tops` 袖子上 6 对外表面穿透（全量 335 对里其余 329 对是开口穿越与内衬，正常）。**下一步：把配件门禁改成宿主表面口径，并加厚袖筒消掉那 6 对；不要继续改袖口的绑定方式。**
2. **前襟开口只有几何开口，没有叠门**：真实衬衫领左右领尖会在结下交叠 3–5 mm，本轮是断开 72°，靠蝴蝶结遮住。
3. **翻领面偏「圆管感」**：roll 半径 7 mm 仍偏厚，若要更接近布料，应把 fall 端部压薄成 0.6 mm 的收口，而不是整件 1.4 mm 等厚。
4. **水手领背部是连续曲面**，真实水手领背部是方角矩形翻片，需要沿角点插入尖角控制点（可复用 radius key，但本轮的圆弧过渡抹掉了方角）。