# 水槽建模教程：圆角盆腔到圆形排水孔

这是一份 Blender 原生操作教程，用于厨房场景第一阶段。尺寸是概念模型的设计值，暂不代表特定品牌的产品图纸：外沿 560 × 450 mm，台面高 900 mm，盆腔深约 190 mm，排水孔直径约 90 mm，钢板厚度按 1.2 mm 建模。

> **正式 BAMS 课程已就绪（2026-12-23）**：参见 [courses/sink/sink.json](../../courses/sink/sink.json)。运行 `python studio.py build sink`，生成完整教学 MP4、在线跟练源页和可编辑 Blender 模型；`python studio.py preview sink` 可快速做逐步验证。正式版本并非机械翻译下方第一阶段草案：顶点倒角 3 段（16 点）后，选 4 条长直边各原生细分 9 刀（补 36 点），再内插14mm、仅删中心面保留翻边。直接用12段角点倒角产生52点的旧实验，即便最后所有点圆半径一致，仍有约100.69°的最大相邻角间隙，出水孔视觉接近方形；改良分布后 13.59°，真实 Ø90.04mm，38步/236暂停点，薄壁求值零开放边与零非流形边。这个首版仅制作单独水槽，不重建整间厨房。下方原始手动方案保留为历史建模思路。
>
> ![正式课程实际片尾](../../docs/media/evidence/sink-course/cover.webp)

## 为什么从等点数边环开始

盆口的圆角矩形轮廓和圆形排水孔不能直接用不同数量的顶点桥接。这个例子从同一条 52 点轮廓开始，逐段挤出盆壁，再用 To Sphere 把盆底轮廓逐步圆化。每一段都保留相同的点数与顶点顺序，便于得到连续四边面，也方便在线框和剖面里检查变形。

## 第一章：建立圆角矩形盆口

1. 场景单位设为 Metric，长度用米。新增一个 Plane，放在 `(0, 0, 0.900)`。Plane 默认边长 2 m；对象模式缩放 X 到 `0.280`、Y 到 `0.225`，应用比例。它现在代表 560 × 450 mm 的盆口外轮廓。
2. 进入编辑模式，选中 Plane 的四个顶点。按 `Ctrl+Shift+B` 执行顶点倒角，宽度输入 `0.025 m`，在 F9 面板把 Segments 设为 12。
3. Blender 4.3.2 实测结果是一个圆角矩形面，边界环有 52 个顶点。进入面选择模式，选中唯一的面，使用 `X → Only Faces` 删除面，保留闭合边界环。
4. 如果边界计数不是 52，先检查顶点倒角的段数和轮廓。后续每圈都必须保留相同数量与顺序。

## 第二章：挤出盆壁

在边选择模式选中整个 52 点边界环。每次挤出后，只缩放当前新生成的环，枢轴保持 Median Point。下表里的缩放作用于 X、Y 平面：

| 操作 | 盆口/盆底深度累计 | 目的 |
|---|---:|---|
| `E Z -0.045`，`S Shift+Z 0.929` | 45 mm | 从外沿收进盆腔约 20 mm，得到约 520 × 418 mm 的内壁入口 |
| `E Z -0.075`，`S Shift+Z 0.85` | 120 mm | 形成盆壁主要斜面 |
| `E Z -0.045`，`S Shift+Z 0.82` | 165 mm | 收拢到盆底外围 |
| `E Z -0.012`，`S Shift+Z 0.80` | 177 mm | 减缓盆底过渡 |
| `E Z -0.003`，`S Shift+Z 0.80` | 180 mm | 到达圆形过渡段起点 `z=0.720 m` |

此时不要封住底面。末端环仍然是开放边界，继续用于排水孔过渡。

## 第三章：将盆底渐变为排水孔

在每一圈挤出后先等比缩放 X、Y，再运行 To Sphere（`Shift+Alt+S`）。数值表示向圆形过渡的比例。参考顺序：

1. 当前盆底环：To Sphere `0.20`。
2. `E Z -0.002`，`S Shift+Z 0.90`，To Sphere `0.35`。
3. `E Z -0.002`，`S Shift+Z 0.90`，To Sphere `0.55`。
4. `E Z -0.002`，`S Shift+Z 0.85`，To Sphere `0.80`。
5. `E Z -0.004`，`S Shift+Z 0.645`，To Sphere `1.00`。

最终环约为 Ø90 mm，中心位于 `z=0.710 m`。将这一圈保持为开放孔，不要按 F 把中心封住。检查侧视轮廓和线框：中间环应逐步变圆，四边面不能翻转或重叠。

## 第四章：添加薄壁并检查水槽

1. 返回物体模式，添加 Solidify 修改器：Thickness `0.0012 m`、Offset `-1`、Fill Rim 开启。外沿和排水孔各自形成封边，但孔中心保持贯通。
2. 需要更柔和的反光时，再添加宽度 `0.0015 m`、3 段的 Bevel 修改器；放在 Solidify 之后。启用平滑着色与加权法线。
3. 用剖切或编辑模式检查 1.2 mm 侧壁。用选择非流形检查确认没有意外裂口；从盆口观察时，应能看到排水孔下方的暗部而不是一片封口面。
4. 排水圈作为独立物体加入。不要把不锈钢圈或黑色孔底并入盆体，便于调整尺寸和材质。

## 第五章：台面开孔与水龙头装配

台面顶面设为 `z=0.900 m`。本场景用外轮廓 560 × 450 mm 的水槽，台面开孔概念尺寸 532 × 422 mm，给外沿留出约 14 mm 覆盖宽度。用一个带 18 mm 竖角倒圆的切割体做 Boolean Difference；水槽盆体从台面上方装入，检查沿四边的覆盖量。

把已完成的 [水龙头课程资产](../../courses/tap/tap.json) 作为六个独立对象装到水槽后缘。场景里水龙头转向盆腔，出水端位于盆底投影范围内。不要用台面遮住薄壁或排水孔的检查视角。

## 适用范围与资料

- 房间尺寸与设备位置是概念场景参数，不能代替日本当地法规、人体工学审查或特定水槽厂商的安装图。
- [Blender Manual：Vertex Bevel](https://docs.blender.org/manual/en/latest/modeling/meshes/editing/vertex/vertex_bevel.html)
- [Blender Manual：Inset Faces](https://docs.blender.org/manual/en/latest/modeling/meshes/editing/face/inset_faces.html)
- [Blender Manual：To Sphere](https://docs.blender.org/manual/en/latest/modeling/meshes/editing/mesh/transform/to_sphere.html)
- [Blender Manual：Solidify Modifier](https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/solidify.html)

这条教程只用 Blender 原生命令；BAMS 现有的 `E`、`TS`、`SOLID` 已能表达盆壁挤出、逐圈圆化和薄壁修改器。起始 52 点圆角矩形由 Blender 原生 Vertex Bevel 建立，当前 DSL 的 `BEVEL` 只做边倒角，因此这里保留为手动起形步骤，没有增加新的专用 DSL。
