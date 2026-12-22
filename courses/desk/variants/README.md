# 办公桌：抽屉与桌腿各自联动

正式 [64 步课程](../desk.json) 保持不变。此实验比较普通复制与原生 Alt+D 关联复制，不增加引擎命令或改变初始成品。三只同形抽屉为一组，两条左腿为另一组，共享关系互不串扰。

## 跟练与后续调整

在原课中完成源抽屉与左前腿的网格后，将相应的三处 Shift+D 换为 Alt+D，保留原位移与命名。抽屉仍能独立开合；桌腿仍可单独移动。编辑模式缩放源抽屉 X 轴 0.95，三只抽屉同步变窄；编辑左后腿 X 轴 0.95，两条腿同步变窄。对象模式移动只影响所选对象。若需要独立外形，先将对应网格设为单用户。

## Blender 4.3.2 后台实测

| 验证项 | 普通复制 | 关联复制 |
| --- | --- | --- |
| 课程步骤、暂停点 | 64 / 327 | 64 / 327 |
| 抽屉网格数据块 | 3 | 1 |
| 左侧桌腿网格数据块 | 2 | 1 |
| 下抽宽缩小 5% 后（三抽，米） | 0.342 / 0.36 / 0.36 | 0.342 / 0.342 / 0.342 |
| 左后腿宽缩小 5% 后（前/后，米） | 0.06 / 0.057 | 0.057 / 0.057 |

两路线每步几何、拓扑签名一致，并通过原课结构校验。关联路线独立冻结回放的签名一致，保存模型重新打开仍保留两组共享网格。各自额外沿 Y 轴移动 3 厘米，只改变所选对象；非目标物件保持原状。

## 复现

```sh
python tests/test_desk_linked.py --blender blender --evidence /tmp/desk-linked-proof
mkdir /tmp/desk-linked-course
python courses/desk/variants/linked_route.py /tmp/desk-linked-course/desk.json
python engine/native_replay.py /tmp/desk-linked-course/desk.json --out /tmp/desk-linked-course/replay.py
blender -b --factory-startup --python-exit-code 1 --python /tmp/desk-linked-course/replay.py -- --output /tmp/desk-linked-course/native
```

证据目录必须不存在；路径按实际系统替换。这里只证明几何及原生 Blender 编辑关系，不证明手动 GUI 跟练速度、碰撞或结构承重，也不证明播放器支持共享网格的编辑动画。正式课程目前处于批量制作阶段，保留原合同与成片，不覆盖正式产物。
