# 基础三维建模知识专项 — 四件可穿戴资产、几何验证与知识迁移

> 范围：只做 Blender 实验资产与证据，不改引擎、不加 DSL/编辑器/治理框架，暂缓完整人体和复杂鞋靴。
> 固定试穿底座：`/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend`（统一 JK 二次元角色，99 骨，`Walk_M2M_Female_CC0` 1–34 帧 @24fps，面向 −Y，左腿/左臂在 +X）。
> 几何数据均为 Blender 5.2.5 LTS 实测；数值单位除特别注明外为 mm / cm³。

## 1. 结论速览

| 资产 | 等级 | 关键结构证据 | 人体/部件干涉 | 渲染与穿戴 |
|---|---|---|---|---|
| 星形发卡 `StarHairClip` | L1 | 7 个闭合实体；主星 Euler=2；解析体积 0.8803 vs 网格 0.8626 cm³（−2.01%） | 与 Body 0；静息距 Hair ≥1.38 mm；Walk 10 帧 0 | 3 视角 + 线框；左颞部佩戴，Verlet 无 |
| 镂空金属扣框 `HollowBuckle` | L2 | 闭合流形、Euler=0、亏格=1；孔内 4 射线 0 命中，边框 4 射线各 2 命中 | 独立件 | 3 视角 + 线框；人类路线与程序路线同为 Euler=0/亏格 1 |
| 皮革腿环 `LeatherGarter` | L3 | 闭合实体、Euler=0、亏格=1；最小真实间隙 2.09 mm（标称 2.0）；体积与等效圆环公式差 +0.90% | 静息与 Body exact=0；Walk 10 帧 0 | 3 视角 + 线框 + 截面剖面；已穿在左大腿 z=0.660 m |
| 带扣腿环 `BuckledGarter` | L4 | 带体/缝线/扣框/扣眼/扣针/带尾 6 部件；带尾 Euler=−4、亏格=3（三个真通孔）；孔中心射线 0、实体对照 2 | 所有部件 vs Body exact=0（最小带体间隙 2.12 mm）；除故意半嵌入 `frame↔hinge` 外跨部件全 0 | 4 视角 + 线框；Walk 10 帧 0 |
| 迁移：手环/项圈/腰带 | 迁移 | 同一 `SectionContour + build_leather_band` 内核，仅改 targets/平面/宽厚/间隙/组合 | 全部 exact=0（见 §7） | 角色静息参考面渲染 |

**验证方法本身也被负控检验**：实心假扣框、盲孔、零厚度带、向内偏移腿环都被正确判为不合格（§6）。完整 Walk 10 帧验证（1/5/9/13/17/21/25/29/33/34）中所有穿戴件与 Body、Hair 以及 7 组跨部件 exact 相交均为 0。

## 2. 一键复现（小白版）

环境：Linux 云主机，Blender 5.2.5 LTS 在 `/home/user/bin/blender`，系统 `python3` 带 matplotlib/PIL；产物目录 `build/modeling-knowledge`（相对仓库父目录 `/home/user/motion-studio-sockboots`）。

```bash
# 0) 进入隔离 worktree（分支 exp/modeling-knowledge）
cd /tmp/motion-modeling-knowledge
B=/home/user/motion-studio-sockboots/build/modeling-knowledge
S=workbench/modeling-knowledge

# 1) 四件资产 + 人类路线 + 负控（~4 s）
/home/user/bin/blender -b -P $S/build_assets.py
# 产物：$B/modeling-knowledge-assets.blend, assets_metrics.json, garter_section.json

# 2) 知识迁移：手环/项圈/腰带（~5 s）
/home/user/bin/blender -b -P $S/transfer_knowledge.py
# 产物：$B/modeling-knowledge-transfer.blend, transfer_metrics.json（rig 以 REST 保存）

# 3) 穿戴到统一 JK + 权重 + Walk 10 帧（~6 s）
/home/user/bin/blender -b -P $S/wear_assets.py
# 产物：$B/modeling-knowledge-worn.blend, wear_metrics.json

# 4) 资产多视角/线框/对比/负控渲染（21 张，EEVEE，约 3.5–4 min）
/home/user/bin/blender -b -P $S/render_assets.py
# 5) 穿戴与迁移渲染（10 张，EEVEE，约 3–5 min）
/home/user/bin/blender -b -P $S/render_worn_transfer.py -- --build-dir $B
# 6) 真实截面提取 + 剖面图
/home/user/bin/blender -b -P $S/plot_garter_section.py -- --stage extract
python3 $S/plot_garter_section.py --stage plot
# 7) 静态证据回归（不需要 Blender）
python3 -m unittest tests.test_modeling_knowledge -v
```

> 若要只重跑某一产物：渲染脚本可单独运行，不会改指标；`build_assets.py` 是上游，改动后请顺序重跑 1→3→4/5→6。  
> `.blend` 文件约 17–18 MB，按仓库既有惯例不入 git；它们保存在 `$B/`，可用上面命令完整重建。证据 JSON/WebP 入 `docs/media/evidence/modeling-knowledge/`。

## 3. 从视觉目标到三维结构：四件资产推导

### 3.1 L1 星形发卡

- **结构推导**：五角星轮廓 + 平面壁厚 + 内嵌珐琅层 + 中心珠 + 上/下夹片 + 铰链 + 安装垫，共 7 个真实闭合部件。五角星不是贴图，而是解析星形轮廓（外峰半径 r_out、谷半径 r_in、相位 π/2）挤出 2.6 mm 后 Bevel 0.55 mm。
- **数学描述**：轮廓为 10 点极坐标折线；解析体积 `V = A_star·t`，其中 `A_star = 5·r_out·r_in·sin(36°)`（等价于 10 个三角形）。斜面/倒角体积不解析，必须网格测量，故允许 −2.01% 偏差。
- **程序路线**：`mk.star_profile → mk.prism_from_profile → Bevel`；珐琅层同轮廓内缩 0.55 mm、厚 0.18 mm Bevel。
- **人类路线**：教程中的可复现操作链为 `Add > Mesh > Circle (10 verts, NGON) → 隔点选谷 → S（3D Cursor 为轴）缩谷 → E 挤出 2.6 mm → Ctrl+B Bevel 0.55 mm / 3 段`，珐琅层同法；Blender 实际执行得到同样闭合体。
- **验证**：7 部件全部 `closed_manifold=true, boundary_edges=0, Euler=2`；主星体积误差 −2.01%；无贯通孔（预期 0）。
- **美术反馈**：初版珠体和星体高度太接近，34° 视角层次弱；调整中心珠与珐琅层 Z 后轮廓/高光分离清楚（`01_star_hairclip_*.png`）。

### 3.2 L2 镂空金属扣框

- **结构推导**：矩形扣框 = 外圆角矩形 − 内圆角矩形，再沿法向挤出 2.9 mm；必须有**真贯通孔**，不能是四个立方体拼框或用凹槽假装孔。
- **数学描述**：外轮廓 24×31 mm、圆角 5 mm；内轮廓 16×23 mm、圆角 2 mm；厚度 2.9 mm，倒角 0.55 mm。闭合可定向实体表面 `χ = 2 − 2g`，单孔框 `g=1 → χ=0`，这是必要拓扑证据；单靠 χ 不能证明无自交/无退化面，还需射线与自交检查。
- **程序路线**：`rounded_rect_profile` 生成同点数内外环 → `ring_prism_from_profiles` 桥接成闭合框 → Bevel 0.55 mm。
- **人类路线**：`Add > Mesh > Plane → Sx/Sy=24/31 mm → Apply Scale → Tab 选面 I 内插 4 mm → X 删除中心面（留下真实镂空边界）→ E 挤出 2.9 mm → Ctrl+B 0.45 mm`。重点是**删除面后留下单一面域边界再挤出**，与拼四块立方体在拓扑和倒角连续性上不等价。
- **验证**：Euler=0、亏格=1、闭合、自交 0；孔内 4 条射线（中心、±3 mm x、+5 mm y）全部 0 命中，边框 4 条射线各 2 命中（进入+离开）。
- **美术反馈**：纯直角内孔高光生硬，内圆角 2 mm + Bevel 0.55 mm 后金属边缘过渡自然；侧视厚度可读（`02_hollow_buckle_*.png`）。

### 3.3 L3 皮革腿环（真实截面适配，不是圆柱缩放）

- **实测截面**：左大腿 z=0.660 m 处原始 Body 横截面为低模折线（24 个平面交点）：`r_min=50.73, r_max=63.18, r_mean=57.05 mm`，周长 **361.32 mm**，径向变化 21.83%，沿 20 mm 宽度平均锥度 2.79 mm。理想圆筒对照（`r=75 mm`）周长 483.8 mm、体积 17.62 cm³ 与角色不符，仅作公式示例，**不能直接当角色尺寸**。
- **形式化模型**：`B(s,u,v)=C(s)+(g+v)n(s)+u·e_z`，`u∈[−w/2,w/2]`，`v∈[0,t]`；`C(s)` 为实测截面外轮廓，`n(s)` 为平面外法线，`g=2.0 mm` 设计间隙，`t=1.8 mm`，`w=20 mm`。因大腿截面随高度变化（锥度 2.79 mm），`C` 取 9 行高度（−10…+10 mm）分别测量并在行间插值，不能假设圆柱。
- **低模截面 → 可穿皮革**：原始大腿只有 ~10–12 个大折面。首版直接径向偏移忠实复制了多边形折面（渲染 `03_leather_garter_34.png` 肉眼可见 10 边形折角）。修正为**角向 20 bin 高斯平滑（15°）+ 10 bin 膨胀**：紧身皮革应搭在折面凸角上、跨过凹平面，而不是克隆折面。平滑/桥接会吃掉局部间隙，故将构造间隙由 3.0 mm 补偿到 **4.2 mm**（+2.2 mm 安全量），最终**稠密表面真实最小间隙 2.09 mm**，满足 2.0 mm 标称。
- **程序路线**：`SectionContour`（480 角向样本，9 高度行）→ 真法线偏移 `offset_uv` → `band_inner_surface_from_contour` 生成四边面开带 → Blender **Solidify** 1.8 mm → **Bevel** 0.38 mm；缝线用 192 段短圆柱沿偏移轮廓布置（`add_topstitch_rows`，带 `base_lift=0.22 mm`）。
- **人类路线**：`Add > Mesh > Circle (64 verts, no fill) → Sx/Sy 拟合实测包围椭圆（半轴 64.4/72.3 mm）→ E 沿 Z 挤出 20 mm → Solidify inward 1.8 mm → Bevel 0.38 mm / 3 段`。它是真实闭合环，但间隙波动比程序路线大（`gap_variation_ratio=4.96`，程序路线 `3.35`）；这证明“能做出环”≠“贴合非圆截面”。
- **验证**：闭合、Euler=0、亏格=1、自交 0、vs Body exact 0；间隙样本 min/p05/mean/p95/max = 2.093/3.617/5.327/6.618/7.019 mm；体积 14.289 cm³ 与等效内周长（r_eq=61.71 mm）公式差 +0.90%。剖面图 `17_garter_section_profile.png` 直接叠画了真实 Body 截面、带体内外层与 r=75 mm 参考圆。
- **为什么平滑后平均间隙 5.33 mm 仍合理**：紧带真正接触在折面角点，平面处自然悬空；这比“处处 2 mm 但每个折角都复制低模面”更接近真实皮革，也更顺滑。

### 3.4 L4 带扣腿环（多部件连接关系）

- **结构推导**：带体是带 16 mm 开口的 C 形环（不是完整环）；金属扣框 24×31×2.9 mm，杆宽 4 mm，真镂空；铰链筒半嵌入左框杆（**唯一故意相交**）；扣针在孔内斜跨；带尾 38×20×1.8 mm，绕过扣框后贴合带体，开 3 个贯通孔（搭接扣孔 s=0/6.5/13 mm，直径 2.7 mm）。扣框安装不是“法向直放”：在 θ=−60° 处按切向+竖向切平面构造 3D 矩阵，安装背面留 5.2 mm。
- **带尾网格的坑（已修）**：旧版用大 n-gon 映射平面带尾，三角化后沿大腿凸曲面弦切下陷约 1 mm，导致 `tail↔band`、`tail↔stitch` 精确相交。重写为真正 `(s,v,w)` 结构化实体网格：长度/宽度双向细分、圆角矩形轮廓、w=0/1.8 mm 两层；先 join 三个圆柱 cutter 再**一次 Exact Boolean Difference**切三孔，最后 Bevel 0.22 mm。修复后带尾仍 Euler=−4、亏格=3、闭合。
- **程序路线**：`build_leather_band(open_gap=16 mm) → 独立扣框（L2 同内核）+ 铰链/扣针 + 结构化带尾 Boolean`。
- **人类路线（复合）**：L3 椭圆带体 + L2 内插/删面/挤出扣框 + 手工缠绕带尾（平面细分条带贴到椭圆面 + 三孔 Boolean）→ 输出 `HumanRoute_BuckledTail`；与椭圆带体 exact=0、Euler=−4、三孔中心 0/实体对照 2。**说明**：手工路线是三个操作段的组合证据，未做一次手工 GUI 装配；非圆大腿上的手工椭圆与扣框变换会漂移，这正是程序化 `SectionContour` 的价值。
- **验证**：带体静息 min 间隙 2.12 mm；六部件 vs Body exact 全 0；跨部件 exact 仅 `frame__VS__hinge` 为 20（已标记 intentional_joint）；带尾三孔射线：中心 0 命中、实体控制 2 命中；带尾体积 1.270 cm³。
- **美术反馈**：首版腿环 10 边形折面；平滑后轮廓自然。扣框/扣针/带尾在不同视角可读（`04_buckled_garter_*.png`、`07_wire_buckled_34.png`）。提高构造间隙后带尾曲率变平、与扣框顶杆擦碰，`frame_back` 从 4.4 mm 调到 5.2 mm 后归零。

## 4. 八类可迁移的几何知识（不是 8 个 DSL）

| 操作 | 数学/几何含义 | 适用 | 失败条件/本案注意 | 本案用例 |
|---|---|---|---|---|
| Extrusion 挤出 | 截面沿向量扫出柱体 | 鞋底、扣框厚度、发卡壁厚 | 自交、法线反向、零厚度 | 星体、扣框、带尾 |
| Loft 放样 | 对应截面间插值成面 | 靴筒、袖、护腿 | 截面对应错位/扭转、点数不一致 | 腿环 9 行高度插值 |
| Sweep 扫掠 | 截面沿曲线移动并转朝向 | 鞋带、包边、发卡、金属丝 | 急弯自交、截面突然翻转 | 缝线短段、包边 |
| Offset 偏移 | 沿法线生成等距曲面 | 贴体袜壳、内衬、腿环 | 曲率半径 < 偏移量时自交；低模折面会被放大 | L3/L4 带体（真实法线偏移） |
| Inset 内插 | 面域内部构造新边界 | 扣框、鞋面分区、镶嵌槽 | 内插量大于半宽；中心面未删除 → 假孔 | L2 人类路线扣框 |
| Bevel 倒角 | 有限宽度过渡替换锐边 | 金属件、皮革边缘、鞋底 | 过宽吃到相邻边；分段过少显硬 | 四件资产全部 |
| Boolean 布尔 | 集合交/差/并 | 带孔、鞋眼、镂空饰品 | 共面/重复面→噪声命中（见盲孔负控）；需 Exact | 带尾三孔 |
| Subdivision 细分 | 控制网格→平滑极限曲面 | 鞋头、皮革、蝴蝶结 | 无支撑环处收缩；本案未用细分而用平滑截面 | 后续 L6/L7 |

## 5. 人类建模路线：来源与执行边界

外部真实教程/社区参考（检索所得，用于核对操作顺序与术语，而不是编造快捷键）：

- [Blender 2.93 建模练习 04：饰品（choker）](https://yukke4198blog.com/entry/2021/12/25/%E3%80%90Blender2_93%E3%83%A1%E3%82%A4%E3%82%AD%E3%83%B3%E3%82%B0%E3%80%91%E3%83%A2%E3%83%87%E3%83%AA%E3%83%B3%E3%82%B0%E7%B7%B4%E7%BF%92_04%E3%80%90%E9%A1%8C%E6%9D%90:%E3%82%A2%E3%82%AF%E3%82%BB%E3%82%B5%E3%83%AA%E3%83%BC(%E3%83%81%E3%83%A7%E3%83%BC%E3%82%AB%E3%83%BC)%E3%80%91)：从身体/截面复制环带、加厚、做扣具。
- [Strap / Belt Lace Generator](https://superhivemarket.com/products/strap-belt-lace-generator)：带状件贴合与扣具组合的成熟工作流参考。
- [Blender 角色身体建模（chara-body2）](https://dankde.net/blender-chara-body2/)：人体比例与服饰贴合上下文。
- [Hard-surface advanced modeling techniques](https://geturna.com/tutoriel/techniques-modelling-hard-surface-avancees)：硬表面 Inset/Extrude/Bevel 思路。
- [Blender Artists: How to create this shape](https://blenderartists.org/t/how-to-create-this-shape/1115901/3)、[简单部件建模建议](https://blenderartists.org/t/recommendations-on-how-to-make-a-simple-part/1230282)：环/半环、挤出与倒角组合讨论。
- [STYLY 建模入门（挤出等）](https://styly.cc/ja/tips/blender-modeling-start2)、[Brandon 3D 硬表面 Bevel 基础](https://brandon3d.com/blender-3d-hard-surface-modeling-basics/)、[Artistic Render 建模工具/快捷键](https://artisticrender.com/blender-beginner-3d-modeling-tools-and-shortcuts-tutorial/)、[UCSC 编辑网格 Extrude 指南](https://guides.library.ucsc.edu/c.php?g=1066096&p=10435369)。

**执行边界（如实说明）**：本专项的人类路线均在 Blender 5.2.5 中实际执行并产出网格与指标，但实现方式是 `bpy`/`bmesh` 原语等价调用（Circle/Plane→Scale→Extrude→Solidify/Bevel；Inset→删面→Extrude→Bevel），不是录屏式 GUI 逐步按键复现；因此快捷键名属于这些成熟操作的常规映射，若用于正式教程仍需一次人工 GUI 走查确认键位与版本差异。

## 6. 结构验证与反例（坏结构必须能被抓出）

| 负控 | 构造 | 期望指标 | 实测 | 能否区分 |
|---|---|---|---|---|
| `fake_buckle_solid` | 实心板冒充扣框 | Euler=2，中心射线被实体挡住 | Euler=2，中心射线 **2 命中** | 能（真框 Euler=0，中心 0） |
| `blind_pocket` | 盲槽/未贯通孔 | Euler=2，中心射线有命中 | Euler=2，中心射线 **3 命中**（疑似 coincident/重复面，尚未专门消噪） | 能区分真孔，但读数多 1 次；已记为已知噪声 |
| `zero_thickness_sheet` | 无 Solidify 的单层环面 | 有开放边界 | `boundary_edges=128` | 能（真带闭合 0） |
| `inward_offset_garter` | 偏移方向反了（向内） | 与 Body 相交、间隙为负 | **20 对 exact 相交**（截断），min 距离≈0.00015 mm；注意该负控的指标在移动前检测，不能把 0 当合格 | 能 |

**证明边界**：Euler/亏格/射线只能证明必要结构条件；不能证明“好看”，也不能替代自交、最小间隙、实际网格检查。公式只在前提成立时有效（圆环公式不含扣框、开口、倒角与人体变形），有限采样不冒充数学证明。

## 7. 知识迁移结果（同一几何内核，只改参数/组合）

脚本 `transfer_knowledge.py` 只改目标对象/平面/宽厚/间隙/组合关系，不复制底层算法：

| 迁移件 | 复用知识 | 参数（宽×厚，设计/构造间隙） | 结果 |
|---|---|---|---|
| 手环 | 环形截面 + 法线偏移 + 窄带 + 星形吊饰 | 14×1.4 mm，1.5/2.3 mm；左前臂骨 62% 处 | 带体闭流形 Euler=0 亏格 1；距 Body 最小 1.93 mm；vs Body/charm exact 全 0 |
| 项圈 | 环形截面 + 细带 + 独立星吊坠（戴于衣领外圈） | 8×1.4 mm，1.5/4.0 mm；z=1.347 m；截面目标 Body+Tops 联合 | 带体 Euler=0 亏格 1；距 Body 3.21 / Face 13.70 / Tops 1.90 mm；vs Body/Face/Tops/Hair 与吊坠 exact 全 0 |
| 腰带 | 躯干截面 + 闭合宽带 + 缩放扣框/扣针（L2 同内核） | 28×2.2 mm，2.0/4.0 mm；z=1.005 m；闭合无开口；扣框 1.15×、3D 切平面、back 3.0 mm | 带体 Euler=0 亏格 1；距 Body 12.97 / Tops 2.57 / Skirt 6.39 mm；带-框/框-衣/带-衣 exact 全 0 |

**迁移踩坑记录**：① 项圈最初只按 Body 拟合：z=1.340 包住衣领成为巨大浮环，上移 z=1.374 后又整圈藏进 Face 下颌网格内（正面渲染不可见）；实测 z=1.37 时 Face 下颌前伸到 y≈−85 mm 而 Body 只覆盖后颈，z=1.376 绕下颌又像“下巴绑带”。最终落到 **z=1.347、Body+Tops 联合截面**（下颌以下、衣领外圈），宽 8 mm、构造间隙 4.0 mm，既真实环绕可见表面又避开 Face/Hair；② 腰带旧版开 30 mm 缺口导致松针织衫处自由端外翻 → 改闭合带体；③ 躯干锥面斜率大，径向偏移缝线/平面扣框会相交 → 移除腰带缝线、按 θ 切向+纵向切向构造真实 3D 扣框矩阵；④ 迁移 blend 必须以 `REST` 保存/渲染，否则静态配件会留在静息位置而角色被 Walk 姿势带走，画面“悬浮”。

**迁移结论**：同一 `SectionContour + build_leather_band + hollow frame` 组合通过改参数生成三类不同尺度物件，并附带结构验证；但项圈/手环/腰带是**参考面静息装配**，没有做全天动作驱动绑定（与穿戴专项的 L3/L4 不同）。

## 8. 角色穿戴与 Walk 动态验证

- **绑定**：5 个柔性皮件（L3/L4 带体、缝线、带尾）从 `Body` 最近三角插值权重（同骨架 4 组归一）；Frame/Hinge/Prong 用扣框中心 `Body` 主权重刚性绑定（`J_Bip_L_UpperLeg≈0.99`）；星形 7 件刚性 `J_Bip_C_Head=1.0`。先 `transform_apply` 再父子设 `Armature`，保留 `matrix_parent_inverse`。
- **星形定位**：左前颞 Hair 表面 `(80.28,−66.22,1534.17) mm`，外法 `(0.4707,−0.8785,0.0817)`；夹片最低点局部 z=−2.266 mm，外移 clearance **3.2 mm**（最初 1.2 mm 时星盘边缘 30 mm 跨度上碰到弯曲刘海，每帧 10 对相交；3.2 mm 后静息星体距 Hair 1.38 mm、Walk 全 0）。
- **腿环高度**：从 z=0.620 m 上移到 **z=0.660 m**。原因：Walk 第 25 帧双腿内收，左大腿带体内侧到 x≈−2 mm 会碰右大腿（Body x≈−3.4 mm，非配合失败而是腿-腿接近）；上移 4 cm 后腿围更收、腿间距增大，同时仍在裙摆 z=0.721 m 下 61 mm，全部 10 帧归零。
- **静息最小距离（mm）**：L3 带体 2.12/缝线 4.13；L4 带体 2.16/缝线 4.12/扣框 8.33/铰链 12.97/扣针 12.05/带尾 6.84；星形件对 Hair：Body 1.38 / 珐琅 5.57 / 中心珠 6.89 / 上夹 3.69 / 下夹 2.48 / 铰链 2.99 / 垫 3.99。
- **Walk 10 帧**：`garter_vs_body_exact`（8 项）、`star_vs_hair_exact`（7 项）、`star_vs_body_exact`（7 项）、`cross_part_exact`（7 项）全部为 0；保留 Action/骨骼/场景范围不变。

## 9. 证据与渲染索引

渲染目录：`build/modeling-knowledge/renders/`；入仓 WebP 在 `docs/media/evidence/modeling-knowledge/`。

- `01_star_hairclip_{top,34,side}.png`：星形发卡 3 视角
- `02_hollow_buckle_{top,34,side}.png`：真镂空扣框 3 视角
- `03_leather_garter_{front,34,side}.png`：平滑后腿环 3 视角
- `04_buckled_garter_{front,buckle,side,back}.png`：带扣腿环 4 视角（含扣具近景）
- `05_compare_proc_vs_human_front.png`：程序腿环 vs 椭圆人类路线对比
- `05b_compare_buckle_proc_vs_human.png` / `05c_compare_star_proc_vs_human.png`：扣框、星形发卡的程序 vs 人类路线并排对比
- `06_negative_controls.png`：四类负控
- `07_wire_{buckle,garter_34,buckled_34,star_top}.png`：线框拓扑
- `08_transfer_bracelet.png` / `08b_transfer_bracelet_close.png`：手环（前臂参考面）
- `09_transfer_choker.png`：项圈（衣领外圈，星形吊坠在前中）
- `10_transfer_belt.png` / `11_transfer_belt_34.png`：闭合腰带与 3D 扣框
- `12_worn_character_front.png`：统一 JK 穿戴全身（静息）
- `13_worn_thigh_garters_rest.png`：两条腿环在角色上的近景
- `14_worn_hairclip_rest.png`：星形发卡在左颞头发上的近景
- `15_worn_walk25_front.png` / `16_worn_walk25_thigh.png`：Walk 第 25 帧（曾发生腿-腿接触的极限帧）
- `17_garter_section_profile.png`：真实 Body 截面 + 腿环内外层 + r=75 mm 参考圆 + 周向近似间隙曲线

指标 JSON：`assets_metrics.json`（四资产/人类路线/负控）、`garter_section.json`（截面测量）、`garter_section_profile.json`（剖面采样）、`transfer_metrics.json`、`wear_metrics.json`、`render_report.json`、`render_worn_transfer_report.json`。

## 10. L1–L8 进度与未解决风险

| 等级 | 内容 | 状态 |
|---|---|---|
| L1 | 星形发卡 | 交付 |
| L2 | 镂空金属扣框 | 交付（含假扣框/盲孔负控） |
| L3 | 皮革腿环 | 交付（真实截面 + 穿戴 + 截面图） |
| L4 | 带扣腿环 | 交付（多部件 + 三孔带尾 + 人类路线组合） |
| L5–L8 | 护膝/腿甲、褶皱腿套、玛丽珍/乐福、长靴 | **未进入**；按用户要求简单件未完全达到合理美术质量前不跳级 |

**未解决风险/边界**：
1. `blind_pocket` 负控中心射线 3 hits（疑似 coincident/重复面），未单独做消噪；不影响真孔 0 命中的区分，但说明射线读数需与拓扑/多射线并看。
2. 人类路线快捷键是成熟操作常规映射，经 bpy 实际执行验证，不是 GUI 逐键录屏；正式课程前建议一次人工 Blender GUI 走查。
3. L4 人类路线由三段手工操作复合（椭圆带 + 扣框 + 带尾），未做自动装配/手工一次成型；非圆腿上的手工变换漂移已记录。
4. 穿戴动态验证为 Walk 10 个采样帧（含第 25 极限帧），不是全部 34 帧逐帧穷举；布料/裙摆无碰撞对象（只测 Body/Hair 与配件跨件）。
5. 柔性件权重从 Body 最近三角转移，极端形变下仍可能局部变形不守恒；目前 10 帧 exact=0，未做布料物理。
6. 手环/项圈/腰带为静息参考面迁移，未绑定动画；项圈戴在衣领外圈（Body+Tops 联合截面，距 Tops 1.90 mm、距 Body 3.21 mm，exact=0），不是裸颈贴皮方案。
7. 材质为程序化 PBR/涂层近似，目标是结构可读与美术检查，不是最终贴图 2K/4K 生产资产；`.blend` 未入 git（按仓库惯例放 build 目录）。
8. 本专项不修改引擎、课程引擎、缓存/门禁；门禁性能专项的已知边界不由本专项改变。
