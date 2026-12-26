# MORI · 指针桌钟

打开 [desk-clock.blend](desk-clock.blend) 播放第 1–241 帧，24 fps 下经过 10 秒。面向 −Y，宽 140、深 52、高 148 mm，脚垫底面 Z=0。只需关联 `MORI` 集合即可复用，摄影棚单独存放。可独立编辑表盘文字、刻度、指针和倒角。走时为线性演示，未模拟内部机芯。

在本目录用 Blender 4.3.2 重建，第二条命令只在内存里将集合摆到书房笔记本后面，输出第 41 帧，保留原书房文件。

```sh
blender -b --factory-startup --python-exit-code 1 -P build.py
blender -b --factory-startup --python-exit-code 1 -P in_room.py
```

## 首次使用索引的记录

建模子代理读 [索引](../MODELING.md) 一次，另查 mk_lib 签名一次。从读索引到验证定稿约 77 秒，含两轮侧壁和背板配合调整，另修正过两次验证命令的作用域。此时间不含主代理的布景、渲染和验收。单次定稿构造及视图更新约 0.34 秒，另有并行渲染负载。没有无索引对照组，不能推算节省比例。

[model.py](model.py) 调用了七个公共函数。集合和材质用 ensure_collection、make_material，轮廓和实体用 rounded_rect_profile、prism_from_profile、ring_prism_from_profiles、cylinder_between，倒角用 add_bevel。局部代码将毫米换算到米并定位前表面，按角度分布刻度和数字，把镶条挂到指针上，按 43200、3600、60 秒三个周期分别计算角度。没有新增网格连接、法线或扫掠算法。

[产品图](desk-clock.png) · [书房装配](in-room.png)
