# 三层开放书架：独立复制与恒定间距阵列

由现有 [shelf.json](../shelf.json) 动态派生，仅替换两次层板复制为 `ARRAY Z 3 0.49`。原 V1、侧板、背板及源层板倒角工序不变，不新增正式课程。31 → 30 个 DSL 步骤，159 → 151 个预览暂停点，不是 GUI 手工耗时。

## 为什么用恒定偏移

本实验用 Blender 原生 ARRAY（传统修改器）：固定数量 3（含源板），仅局部 Z 恒定偏移 0.49 m，关闭相对偏移、物体偏移和合并。[Blender 手册](https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/array_legacy.html)区分相对与恒定偏移；先应用缩放，才能让本课局部偏移等于世界距离。原始板高/厚度为 0.02 m，不能用相对偏移倍数绑定间距。

真实 Blender 4.3.2 对照，三层带倒角的世界坐标顶点集完全相同（5 位小数口径）；侧板和背板也一致。实际中心高 0.11 / 0.60 / 1.09 m。 现正式路线背板按两侧板内缘净宽 0.76 m 制作（曾用外宽 0.80 m 导致左右各贯穿 20 mm）；侧板外轮廓和层板间距不变，真实世界坐标接触回归证明贴合且无体积重叠。

| 实际编辑任务 | 传统独立复制 | 原生恒定阵列 |
| --- | --- | --- |
| 层板对象/网格数据块 | 3 / 3 | 1 / 1 |
| 源板厚度 20→24 mm | 1/3 | 3/3，中心不动 |
| 间距 49→44 cm | 分别移动中层、顶层 | 调一个偏移，中心 0.11/.55/.99 m |
| 2 层，保持 44 cm 间距 | 删除目标层 | 调数量，中心 0.11/.55 m |
| 4 层，并保持 44 cm 间距 | 需要重新布局 | 多一层超出侧板，需要重设间距 |
| 4 层，改为 32 cm 间距 | 分别调整 | 中心 0.11/.43/.75/1.07 m，仍在 1.2 m 框架内 |

错误相对偏移实测：初始同样 49 cm 节距，板厚增至 24 mm 后中心变为 0.11/.698/1.286 m，最上层超出柜体；并非所有阵列设置都合适。错轴、错数量、错间距由已有章节尺寸或拓扑契约拒绝；逐层位置另外用真实网格独立核验。有限小数经 Blender 属性静默舍入为零或截断的两种录入反例在导出时拒绝，而不是生成重叠阵列。若层高需可独立调节，则原复制或关联复制更合适。这里的计数变化是编辑能力对照，不宣称自动满足框架尺寸。

## 播放与回放

初始阵列到最后恒定偏移设置时才切换到求值结果，不提前显示未设置的 X 相对阵列。原播放编辑缩放时对上层错误近点映射，实际 Blender 25/50/75%部分变换对照峰值误差约 3.0 mm。现仅对单个恒定阵列、前后相同平移且无旋转缩放、所有源点选中、各层投影互不重叠时，反算各角点复制索引并与真实前后求值角点核对，再从真实两端插值；实测误差约 0.000075 mm，26 个序列化网页轨道采样通过。其他情况保留旧近似路径，不承诺任意修改器精确播放。实际预览还发现六条设置提示的最后一条原本被裁切；主视频面板改为仅在多于五行时压缩间距，保留旧课五行以内布局，最后一条可读。六行之外的布局未验证。尚未验证高密度认证性能、其他 Blender 版本、真实 GUI 手动跟练或完整成片。

## 复现

```sh
python -m pip install --group runtime
python tests/test_shelf_array.py --blender blender
mkdir /tmp/shelf-array
python courses/shelf/variants/array_route.py /tmp/shelf-array/shelf-array.json
blender -b --factory-startup --python-exit-code 1 --python engine/export.py -- /tmp/shelf-array/shelf-array.json
python engine/check.py /tmp/shelf-array/shelf-array.json
python engine/native_replay.py /tmp/shelf-array/shelf-array.json --out /tmp/shelf-array/replay.py
blender -b --factory-startup --python-exit-code 1 --python /tmp/shelf-array/replay.py -- --output /tmp/shelf-array/native
```

新 JSON、回放脚本、native 输出路径必须不存在。可用 `array_route.py --demo <新路径>` 附加源板厚度编辑演示。独立回放核对真实签名、源 SHA 和重开结构；未覆盖旧发布产物。
