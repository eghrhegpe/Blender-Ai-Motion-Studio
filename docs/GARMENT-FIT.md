# 基础服装贴合体检：把「335 处穿模」拆成三类

> 一句话结论：JK 的 `Tops` 与 `Body` 在静止姿势下有 335 对三角相交，但其中 **233 对是四肢从领口/袖口/裙摆正常穿出，96 对是内衬本来就活在身体体积里，只有 6 对是可见外表面真的切进身体**。所以"335 处穿模"是个错误读数；配件验收不能用全身体相交做门禁。

## 1. 为什么会有这份文档

做 L7 翻领 / 袖口时，不管怎么绑定（刚性骨挂、蒙皮副本、偏移壳、`Shrinkwrap`），袖口对 `Body` 的相交始终存在。当时量了个基线：`Tops` × `Body` = 335 对，就判断"基础服装自己先穿了"。

这个判断方向对、数字错。三角相交计数本身不能区分"缺陷"和"衣服开口"，直接拿它当缺陷是过度推断。这份文档把三类分开量。

## 2. 三类判定规则（纯几何，不猜设计意图）

对每一对相交三角形（取身体三角形的重心）计算两个量：

| 量 | 含义 |
| --- | --- |
| 到衣服最近**边界边**的距离 | 边界边 = 只被一个三角形使用的边，也就是领口、袖口、裙摆这些真实开口 |
| 衣服三角形法向 · 身体三角形法向 | 负值说明这层布的法向朝身体内部，是内衬/里布 |

分类：

- `opening_crossing`：到边界 ≤ 12 mm —— 四肢从开口出去，正常；
- `interior_inner_layer`：离边界远，且法向与身体相反 —— 里布在身体体积内，正常；
- `interior_outer_surface`：离边界远，且法向与身体同向 —— **可见外表面切进身体，这才是缺陷**。

## 3. 实测（REST 姿势，不截断）

| 衣服 | 总相交 | 开口穿越 | 内衬层 | 外表面穿透 |
| --- | --- | --- | --- | --- |
| `Tops` | 335 | 233 | 96 | **6** |
| `Skirt` | 72 | 50 | 8 | **14** |
| 合计 | 407 | 283 | 104 | **20** |

`Tops` 的 6 处外表面穿透集中在两侧袖子（世界坐标约 x ±0.21、z 1.29）；`Skirt` 的 14 处集中在胯部一圈（z 1.02–1.08）。

到边界距离的第 5 百分位：`Tops` 1.76 mm、`Skirt` 3.03 mm——说明相当一部分接触就贴着开口，本来就该算"开口穿越"。

## 4. 对配件验收的直接影响

1. **袖口为什么永远在 `Body` 上穿**：它的位置正好是 `Tops` 那 6 处外表面穿透所在（袖子 x ±0.21）。袖口贴在袖子外 2 mm，手臂从袖子里戳出来 2 mm 以上，就必然顶到袖口。这不是绑定的错，也不是袖口造型的错。
2. **配件门禁不该用全身体相交，要按归因判**。已落地：`collar_lib.body_contact_attribution()` 把配件×身体的接触分成
   - `inherited`：该身体三角形同时也切着宿主（`Tops`）——基础穿模带来的，不怪配件；
   - `attributed`：该身体三角形不碰宿主——配件自己的问题。

   `collar_gates` 的 `Body` 分支现在只看 `attributed`；`wear_assets.py` 逐帧重建继承集合（REST 集合在姿态下会过期，实测会让 162 对全部误判成"继承"）。实测：两件领子归因全 0，袖口归因 0–278——袖口仍然不合格，但这次是它真的切穿了躯干侧壁（圆环内缘 x ≈ 0.142），属于造型问题。
3. **三种脚本修法全部实测失败，不要重复尝试**：

| 方案 | Tops 外表面穿透 | 自交 | Skirt |
| --- | --- | --- | --- |
| 基线 | 6 | 0 | 14 |
| 全身 `Shrinkwrap(offset=3 mm)`（修全部内部顶点） | 102 → 131（连内衬一起推） | — | 22 → 12 |
| 只推外表面三角形，沿**身体法向** | 6 → 17 | 0 → 40 | 14 → 14 |
| 只推外表面三角形，沿**布面自身法向** | 6 → 20 | 0 → 44 | 14 → 14 |

三种都变差或不动。原因是这些接触是**切向擦过**：袖子与手臂几乎平行相贴，往任何方向推都会把布推到旁边再擦回来，还会把双层布推得互相穿插（自交 40/44 对就是这个）。要真正消掉这 20 处，只能从建模侧解决（加厚袖筒、收窄手臂、重排胯部裙片），不是脚本能补的。

## 5. 一键复现（小白版）

```bash
# 1. 分类：需要 Blender（本项目 5.2.5 LTS 在 /home/user/bin/blender）
/home/user/bin/blender -b -P workbench/garment-fit/classify_base_fit.py -- \
    --blend /home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend \
    --out   /home/user/motion-studio-sockboots/build/garment-fit/base_fit_classified.json

# 2. 只看数字（不需要 Blender）
python3 -c "
import json;d=json.load(open('/home/user/motion-studio-sockboots/build/garment-fit/base_fit_classified.json'))
for k,v in d['garments'].items(): print(k, v['pairs_total'], v['opening_crossing'], v['interior_inner_layer'], v['interior_outer_surface'])"

# 3. 跑回归测试
cd /home/user/worktrees/base-fit && python3 -m pytest tests/test_garment_fit.py -q
```

`--opening-mm` 可以调整开口阈值，默认 12 mm（约等于该项目服装网格的一圈面片宽度）。

## 6. 已知未解决

1. **20 处外表面穿透没有修**：两次推顶点方案都让读数变差，需要从建模侧解决（加厚袖筒 / 收窄手臂 / 重排胯部裙片），不是脚本能补的。
2. **`Tops` 是 22 个连通块、740 条边界边的多片服装**：里面到底哪几层是"可见外层"，目前只能靠法向判断，没有材质/命名依据。若要更严格，应先按材质槽分层再做分类。
3. **只测了 REST**：Walk 姿态下开口会移动，分类阈值（12 mm）在动态下是否仍然合适没有验证。

## 7. 证据索引

| 文件 | 内容 |
| --- | --- |
| `workbench/garment-fit/classify_base_fit.py` | 三类判定 + 聚类输出 |
| `docs/media/evidence/garment-fit/base_fit_classified.json` | 上述全部读数 |
| `workbench/collar-knowledge/probe_base_fit.py` | 原始基线（只有总数，无分类） |
| `tests/test_garment_fit.py` | 静态回归：锁定三类计数与判定规则 |