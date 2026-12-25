# X2：传统美术师如何做靴子 —— 从「袜面刷漆」转向「结构分区」的参数化靴子探针

> 状态：实验记录（2026-12-23，探索性，小规模单轮）。触发：用户审查 X1 后指出「几何包裹正确 ≠ 物件结构语义正确」，要求本会话不再接手 R2a、不再优化袜面派生靴子，转向研究传统角色美术师的鞋靴建模方法（鞋楦、鞋头、鞋底、鞋面、踝部过渡、结构分区），并评估能否转化为 AI 可理解、可复用的建模操作。
>
> 脚本：`workbench/body-gt/x2_artist_boot.py`（单文件，只依赖 Blender + NumPy；尺寸全部来自 E6 右脚实测地标 + 美术余量）
> 证据：`docs/media/evidence/body-gt/e6/x2/x2_boot_report.json` + 5 张 Cycles 渲染 webp
> 测试：`tests/test_x2_evidence.py`

## 0. 结论先行

- **美术师做鞋不是「从脚长出一个壳」，而是按鞋的结构分区逐个部件建，再交给细分/倒角融合。** 本轮把这条路线编码成 1 个函数 `build_boot(params)`：6 个分区（鞋面 last 壳 / 鞋头帽与后跟围条面板 / 外底+后跟块 / 沿条 welt / 靴筒 / 靴口滚边）+ 2 个原生修改器（Subsurf、Bevel/Solidify）。
- 基线造型在 Cycles 渲染里已经是一只**有鞋头、鞋面分区、沿条、鞋底、后跟抬升、靴筒和软靴口**的短靴（见 §3），与 X1 的「刷了棕色漆的袜子」是两类东西。**它目前仍是造型探针：没有绑定、没有姿态测试、没有接入 Motion Studio 动词。**
- **参数化可复用**：只改参数字典 6 个值（靴筒顶 −0.47→−0.36 m、截面指数 p_top 2.7→3.3 更方鞋头、外底 15→22 mm、后跟抬升 8→14 mm、靴口半径 6.5→8 mm）就得到一只更高的圆头厚底靴（§3 变体图），无需改代码。
- **对 Motion Studio 的启示（假设，未实施）**：值得沉淀的不是「鞋楦偏移量」，而是一组**按结构语义命名的小操作**：`last_from_landmarks(landmarks, allowances)` → `loft_section(superellipse p_top/p_bot)` → `panel_by_param(t0,t1)` → `slab_follow(profile, thick, spring)` → `sweep_rim(loop, r)` → `torus_collar(loop, r)` → `subsurf(n)`。这些操作是美术师「框图→挤出→环切→加厚→细分」的直接翻译。

## 1. 调研：美术师/制鞋的真实工序（本轮检索）

| 来源 | 关键做法 |
| --- | --- |
| 制鞋解剖（3dfootwearacademy「Parts of a Shoe」、Arthur Sleep 术语表） | 鞋面 = **vamp**（前掌）+ **quarter**（后侧）+ **toe cap**（鞋头帽）+ **heel counter**（后跟围条）+ **collar/topline**（靴口）+ facing/tongue；底部 = **last（鞋楦）**、insole、outsole、welt（沿条）、heel。**楦不是脚：是脚 + 趾部与跟部余量 + 鞋头弹簧（toe spring）** |
| 日系角色建模笔记（vtuber-hudan「美少女モデル作成 ⑭ 靴」、hono「靴 キャラクターモデリング」） | 在脚底放一个 **Plane → 环切成脚形鞋底轮廓（略大于脚）→ inset + 向上挤出（EZ）** 得到前掌/后跟外壳 → 环切提顶点做出脚背弧 → **鞋底再向下挤出成厚底**；全部从鞋底轮廓一路挤出，不是从脚复制 |
| 次世代工装靴流程（次世代模型库「Blender 工装靴制作」） | **按现实结构分件建模**（鞋头、鞋面、鞋眼、鞋带、鞋底分开），基础型开 Subdiv + Bevel 调整；Screw 做鞋眼、曲线做鞋带再转网格；Solidify 给厚度 |
| 风格化角色课程（Udemy「Stylized character creation」Blocking 3、Blender Secrets「Anime Character Modeling」Lesson 01） | 靴子是角色上最先练的框图：**Cube/Plane 起始、挤出与环切、按参考线贴合腿**，用细分平滑 |

共同点（转成对 AI 的要求）：① **先有鞋楦/轮廓，再挤出体量**，不是从人体表面拟合；② **部件按语义分开**（鞋面/鞋底/沿条/靴筒/靴口），各自有不同厚度和材质；③ **动态的是脚，形态语言来自楦**；④ 细节（鞋带/鞋眼/缝线）用曲线与重复小件，不分主拓扑。

## 2. X2 实现：从 E6 右脚实测地标到 6 个分区

从 E6 `e6_character.npz` 的右袜外壁（rest，z<−0.70）量得地标（写入报告 `landmarks_E6_right_foot`）：脚长 258.4 mm、前掌宽 112.3 mm、后跟宽 69.9 mm、踝关节 (−0.1766, −0.0039, −0.7833)、地面 −0.8662、小腿截面中心/半径（3 个高度）。

美术余量：楦长 = 脚长 + 15 mm（趾 8 + 跟 7），宽 = 实测 + 3 mm；**toe spring 11 mm**（前掌翘起）。

| 分区 | 美术师做法 | X2 参数化实现（`x2_artist_boot.py`） | 网格量（基线） |
| --- | --- | --- | --- |
| 鞋面（last 壳） | Plane 轮廓 → 挤出 → 提脚背弧 | 44 站沿 y 放样；每站超椭圆截面 `p_top=2.7`（圆中带方）/`p_bot=5.5`（平底）；半宽 `half_width_mm`(11 控制点)、顶高 `top_z_mm`(11 控制点，含**鞋头独立轮廓**：前掌顶 = 脚背 + ~13 mm)、中心线 `cx_mm`；首尾极点封口 | 1,010 v / 1,032 f（Subsurf 2 级后渲染平滑） |
| 鞋头帽 / 后跟围条 | toe cap / heel counter 分片 | 按站参数 `toe_cap_t=0.80`、`heel_counter_t=0.12` 给面指定深色皮材质槽（两片缝线视觉分区） | 鞋头帽 168 f，后跟围条 120 f |
| 外底 + 后跟块 | 鞋底轮廓向下挤出厚底、后跟加高 | `slab()`：沿同一轮廓 +3.5 mm 外扩、跟楦底走（含 toe spring）、厚 15 mm、p=8 方边 + Bevel 2.5 mm；后跟块 = 后 27% 再向下 8 mm | 674 f（含后跟块） |
| 沿条 welt | 鞋面/鞋底之间的缝边 | 一圈比鞋面外扩 4.5 mm、高 8.5 mm 的方边薄带（8 边形截面，p=8） | 506 f |
| 靴筒 | 按腿环切上推 | 6 个高度环（z −0.775…−0.47 m），用 E6 小腿实测中心/半径 + 6 mm 松量，p=2.3 圆中带椭圆；底部环**下沉进鞋面踝口并略宽于鞋面开口**消除接缝悬空；Solidify 3 mm + 内衬材质 | 144 v（Subsurf 2） |
| 靴口滚边 | collar/topline 软边 | 沿靴筒顶椭圆的圆管 sweep（管半径 6.5 mm，44×10 段） | 440 f |

材质 5 个：LeatherChestnut、LeatherDark（鞋头帽/后跟围条/靴口）、Welt（浅棕）、Rubber（外底/后跟）、Lining（靴筒内衬）。

**变体（参数复用实证）**：`P2` 只改 6 个参数（见 §0），同一函数生成靴筒到 −0.36 m、鞋头更方更饱满、外底 22 mm + 后跟 14 mm、靴口 8 mm 的高筒厚底靴。

## 3. 渲染（Cycles CPU 20 samples，700×700，AgX）

- 基线 3/4：`docs/media/evidence/body-gt/e6/x2/x2_boot_34.webp`
- 基线侧面（可见 toe spring、沿条、后跟块、靴筒—鞋面叠合缝）：`docs/media/evidence/body-gt/e6/x2/x2_boot_side.webp`
- 基线低机位正面：`docs/media/evidence/body-gt/e6/x2/x2_boot_front_low.webp`
- 变体 3/4：`docs/media/evidence/body-gt/e6/x2/x2_variant_34.webp`
- 变体侧面：`docs/media/evidence/body-gt/e6/x2/x2_variant_side.webp`

## 4. 与 X1 袜面派生靴的对照

| | X1 袜面派生 | X2 美术师结构 |
| --- | --- | --- |
| 起点 | 袜子外壁平滑+外推 | 鞋楦（脚实测 + 余量）+ 鞋头/鞋底/沿条等分区 |
| 鞋头 | 抹平脚趾，仍是脚的形状 | 独立的鞋头盒（顶高 + 方度 + toe spring 参数） |
| 鞋底 | 抄底部面压平，边缘锯齿 | 跟随楦底的独立厚底 + 后跟块 + Bevel |
| 结构语义 | 无（一张壳+一截筒） | 鞋面/鞋头帽/后跟围条/沿条/外底/靴筒/靴口 7 个可单独换材质换厚度换尺寸的部件 |
| 变体能力 | 调参数只能调膨胀/平滑量 | 改 6 个参数换一只风格完全不同的靴 |

## 5. 未解决 / 局限（必须与渲染一起引用）

- **未绑定、未姿态测试、未接入 Motion Studio**；靴子是按 E6 右脚 rest 位置建的，还未验证足部弯曲时的跟随。
- **踝部是叠合而非缝合**：靴筒底环沉入鞋面；没有验证重叠区在姿态下是否穿出；侧面看靴筒—鞋面交线是一条清晰接缝，但非真实缝合线造型。
- 鞋头帽/后跟围条是**面级材质分区**，Subsurf 后边界会轻微走形，不是独立壳或缝线几何。
- 没有鞋带/鞋眼/鞋舌/拉链/缝线等细节（美术师用曲线与 Screw 做，本轮未做）。
- 鞋底平面/厚底是阶梯式后跟块，不是成型鞋跟；鞋面是超椭圆截面，较难做「尖头/方头/芭蕾脚背」等差异极大的楦型（需要更自由的截面控制点）。
- 尚无几何验收（与脚的间隙/穿入未测，只按实测宽度 + 3 mm、小腿 + 6 mm 松量构建）。

## 6. 下一步建议（小规模）

1. **绑定跟随**：给 X2 靴子做 2 骨蒙皮（foot + lowerleg）或 Shrinkwrap 到 E6 脚，放入 E6 角色姿态里看踝部弯折是否可接受——这是判断能否进正式课程/动词的第一道门槛。
2. **把 §0 的 6 个操作写成设计说明**（不是现在写引擎）：每个操作给 1 个参数表 + 1 张示意，再决定是否值得成为 Motion Studio 正式动词。
3. 若要「真正二次元靴子」的视觉质量：在 R2a VRM 角色上把乐福鞋替换为 X2 风格靴（或直接找 CC0 靴子资产），比继续调程序化细节更快。

## 7. 复现

```bash
cd /home/user/motion-studio-body-review
/home/user/blender-5.2.5-linux-x64/blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P workbench/body-gt/x2_artist_boot.py -- --out workbench/body-gt/out/e6/x2 --render --samples 20 --res 700 --variant
# 约 50 s（5 张 700×700 Cycles CPU）；去掉 --render 只写参数/面数报告（< 1 s）
python3 -m pytest tests/test_x2_evidence.py -q
```

`out/e6/x2/` 产物：`x2_boot_report.json`、`x2_boot_{34,side,front_low}.png`、`x2_variant_{34,side}.png`。