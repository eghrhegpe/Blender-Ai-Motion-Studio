# NAGI · 头戴耳机

打开 [headphones.blend](headphones.blend)，按空格播放。24 fps，第 1 帧收回，第 49 帧双侧伸长 25 mm，第 97 帧复位。佩戴时脸朝 −Y，左侧为 +X。编辑 Slide.L / Slide.R 的局部 Z 关键帧可分别调节两侧。头梁和耳垫保留原生曲线，截面在隐藏子集合 NAGI Sections 内。耳垫外径 87 mm、内径 41 mm，未模拟受压形变或真人贴合。

可单独关联 NAGI Headphones，或同时关联 Oak stand 并将两个实例原点置于桌面上方 55 mm。支架托杆顶部由射线命中的头垫下沿定位。书房脚本只在内存中试摆，不覆盖书房。

在本目录用 Blender 4.3.2 运行

```sh
blender -b --factory-startup --python-exit-code 1 -P build.py
blender -b headphones.blend --python-exit-code 1 -P check.py
blender -b --factory-startup --python-exit-code 1 -P in_room.py
```

[产品图](headphones.png) · [书桌试摆](in-room.png)

## 索引试用记录

子代理从阅读[索引](../MODELING.md)到首次验证约 78 秒，另查 curve_lib、mk_lib 和 materials。头梁、滚边、耳垫和支架叉使用原生曲线扫掠。圆角实体、倒角、金属件和织物沿用现有助手。专门补充的几何处理有两处，分别为闭环圆弧的 Bézier 切线和更圆润的超椭圆截面（沿用 ribbon 公式，指数从 0.42 调至 0.79）。

初版导向套为实心。集成时改用 ring_prism_from_profiles 形成 4.8 × 15.8 mm 贯通孔，滑舌为 4 × 15 mm。97 个整数帧检查滑轨镜像、回程及滑舌与导向套、套箍的表面相交；仅在第 1、49、97 帧额外检测滑轨子件与支架。未覆盖帧间碰撞和所有零件组合。78 秒不含这次修改、支架、渲染和集成验收，也没有无索引对照组。
