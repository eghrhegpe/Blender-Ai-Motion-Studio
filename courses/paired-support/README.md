# 镜像双耳同轴支座（隐藏实验）

本例不新增 DSL、不发布正式成片。一侧开口薄壳圆筒沿 X 镜像；物体原点留在中心，编辑源网格的 YZ 尺寸，求值的两侧孔同时改变。两耳没有连接底座，不代表完整机械装配。

## 验收与边界

与[理线槽](../cable-tray/README.md)共用 `engine/geometry_clearance.py`。输入实际求值后的世界坐标三角面和指定轴的两个外部端点，输出最小表面径向距离、物体名与三角面索引。将所有三角面投影到法平面能给出外部端平面之间的固定直线圆截面留量；对于投影成线或点的面仍测距离。不把中心射线当成具有半径的圆。严格要求端平面位于所有选定顶点之外；部分行程、非流形/开口模型的体积占据、其他方向、路径规划、接触公差和实际装配不在证明范围内。结果等于探针半径意味着接触，并非严格自由通过。暂不增加章节 DSL 或通用阻断规则。

指定轴 X，端点为 ±40 mm，探针半径 7.5 mm。真实 Blender 4.3.2：

| 实验 | 最小半径 mm | 原有章节门禁 |
| --- | ---: | --- |
| 镜像后源网格放大 10% | 8.85714 | PASS |
| 源网格缩小到 85% | 6.61798 | FAIL |
| 缺失镜像另一耳 | 8.85714 | FAIL |
| 两独立同轴耳对照 | 7.96148 | PASS |
| 第二耳横移 3.5 mm | 4.47833 | PASS |
| 两耳之间偏轴障碍 | 6.00001 | PASS |
| 同障碍移到孔外 | 8.85714 | PASS |

真正的双耳同步：镜像完成、源网格放大前两孔实测 7.96148 mm，编辑原件放大后两孔同时为 8.85714 mm。缺耳也可能有空间，所以部件存在性、拓扑与净空是不同契约。偏轴障碍和错轴虽然通过原有门禁，仍不能严格容纳指定探针。镜像与独立对照不是同一个建模方法，不宣称它们相互动态关联。

## 复现

```sh
python -m pip install --group runtime
python -m unittest tests.test_geometry_clearance
python tests/test_cable_tray.py --blender blender
python tests/test_paired_support.py --blender blender
python studio.py preview paired-support --blender blender
python engine/native_replay.py courses/paired-support/paired-support.json --out /tmp/support-replay.py
blender -b --factory-startup --python-exit-code 1 --python /tmp/support-replay.py -- --output /tmp/support-native
```

回放输出路径须全新且未被占用。

实测 Linux Blender 4.3.2：18 步 / 55 暂停点预览通过；独立脚本回放、逐步几何/拓扑签名、重新打开 .blend 与课程源 SHA-256 一致。未运行完整成片、GUI 手动跟练或其他 Blender 版本。

### 编辑播放的独立反例

真实求值端点正确，但旧影片在编辑缩放后把向外位移加回终态点，孔会先放大后缩小。6 个中间采样最大角点误差约 1.613 mm。现仅在单位物体变换、前后求值行数和反推坐标与真实起态逐行吻合时，由真实端点插值；同一套位置轨道供影片与跟练页消费。修复后 6 个采样最大误差约 0.000203 mm，轨道与缺失对应关系的回退负控纳入专项测试。其他未建立对应关系的修改器编辑仍沿用旧近似路线；不宣称中间帧是逐帧原生求值。

旧蝴蝶结真实快照上 35 个编辑缩放采样的渲染行逐字节不变；本轮没有重写所有修改器插值。
