# 百褶裙（按角色尺度）

`pleated_skirt_art.py` 用一条参数化裙身加一条独立腰头，拼出叠在
`collar-knowledge-assets.blend` 这套角色上的百褶裙。它替换的是原来 700 三角的
`Skirt`，不是覆盖——原对象在渲染里被隐藏，资产文件本身不动。

## 为什么不是把 n29 的裙子缩放上去

先试过那条路。n29 的百褶裙是 Arachne 按自己的坐标建的（裙口半径 0.25 m、裙长 0.30 m），
缩放到角色腰围 0.19 之后裙长只剩 0.26 m，比原裙短 12 cm，露出大腿。程序化资产
和角色之间没有共同的尺度基准，缩放只是把误差搬了位置。

所以这里反过来：先把身体的数字量出来，再生成。

| 量 | 值 | 来源 |
| --- | --- | --- |
| 腰线 | z = 0.888 | `Tops` 包围盒下缘，裙子必须压在这条线上 |
| 裙长 | 0.888 → 0.636 | 膝上，跟 `Body` 大腿比例 |
| 腰口椭圆 | 0.178 × 0.128 | 腰围处身体截面，略放 2 mm |
| 摆口椭圆 | 0.292 × 0.230 | 膝上 A 字，摆围约为腰围 1.6 倍 |
| 褶数 | 20 | 每褶周长约 6 cm，与二次元水手服的常见密度相当 |
| 褶深 | 腰部 2.2 mm → 下摆 26 mm | 腰处褶被压平，往下逐渐展开 |
| 下摆起伏 | 5 mm | 让摆缘不是一条硬直线 |
| 布厚 | 裙身 2.5 mm、腰头 5 mm | Solidify，非破坏 |

## 迭代里踩到的两个比例错误

**第 3 版把裙口放在 1.055。** 那是原 `Skirt` 的顶部，但原裙在衣服里面，新裙在
衣服外面——同一高度就从"被衣服盖住"变成"把衣服下半截包进去"，渲染出来裙子像从
胸下开始。腰线必须是上衣下摆 0.888。

**第 2 版廓形用 `t^1.35` 外扩。** 顶部扩太快，腰口已经鼓出 3 cm，整条裙像套了个
围裙。改成 `t^1.9` 之后腰部贴合，褶只在下半段散开。

## 四版对照

![四版穿戴对照](../../docs/media/evidence/skirt-art/pleated-wear-compare.webp)

- A 现有资产裙 700 三角：贴身但褶均匀、摆缘平，像硬纸裙
- B n29 百褶裙：缩放到腰围后过短
- C 第 3 版：廓形对了，腰线错，包住上衣
- D 第 4 版：腰线正确，A 字，褶有深浅层次

## 已知缺陷

- 腰头右侧有一段缺口，裙子在腰口处没完全闭合成环，侧面能看到缝。
- 下摆的起伏是正弦加三角波，摆缘仍有 20 个尖角，比真实布料的折痕硬。
- 没有材质与布料质感，只有几何；`form_shots.py` 出的是 clay 视图。

## 复现

```bash
blender -b --factory-startup -P build/pleated-skirt-art/pleated_skirt_art.py -- \
    --model /home/user/motion-studio-sockboots/build/collar-knowledge/collar-knowledge-assets.blend \
    --out /tmp/wear.blend
blender -b --factory-startup -P scripts/form_shots.py -- /tmp/shots /tmp/wear.blend
```

脚本打印 `SKIRT 1200 verts 1120 faces` / `WAIST 256 verts 192 faces` 即为当前参数下的结果。