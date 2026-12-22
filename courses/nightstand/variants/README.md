# 双抽床头柜：同形抽屉，独立开合

这是[原版床头柜](../nightstand.json)的两种真正可执行课程路线对照。当前正式课仍为独立复制（已进入批量生产，保持其输入冻结）；关联路线由同一源动态派生，不为单一课程增加 DSL。两抽盒体、挖腔和一体式拉手同形，上抽却需要独立拉出 14 厘米。建模方法要保留这种设计关系，而不是只追求减少操作数。

| 要保留的关系 | 适合的原生做法 | 本项目实例 |
| --- | --- | --- |
| 形状、位置都可独立改变 | Shift+D 普通复制 | 不同面板或拉手的两只抽屉 |
| 形状同步，位置独立 | Alt+D 关联复制 | 同一网格，两只抽屉独立开合 |
| 形状和摆位都受对称约束 | Mirror 镜像 | [四腿椅](../../chair/variants/README.md)：调整源腿，其余三条同步 |
| 同形、沿轴固定间距，数量可调 | 恒定偏移 Array 阵列 | [三层书架](../../shelf/variants/README.md)：加厚不改层距 |

## 在 Blender 里试一次

1. 正常完成下抽并装回柜体。在物体模式只选下抽，将第六章的普通复制改为 **Alt+D → Z → 0.22 → Enter**；得到上抽。再 **G → Y → -0.14 → Enter** 单独拉出上抽。
2. 选下抽进入编辑模式，使用中点轴心，**A → S → X → 0.95 → Enter**。原宽 36 厘米变成 34.2 厘米；关联复制的上抽也变窄，普通复制的上抽则保持 36 厘米。柜体、顶板不变。物体模式缩放不等于编辑共享网格。
3. 回物体模式，单选上抽，**G → Y → -0.03 → Enter**；上抽相对下抽的拉出量从 14 变 17 厘米，下抽位置保持。Alt+D 共享的是网格数据，不是物体变换。
4. 以后若只想改一只把手，先将该抽屉网格设为单用户，再进入编辑模式修改；原关联不会继续传播。

## 原生 Blender 对照（4.3.2）

| 起始成品完全相同 | Shift+D | Alt+D |
| --- | ---: | ---: |
| 抽屉对象数 | 2 | 2 |
| 抽屉网格数据块数 | 2 | 1 |
| 下抽宽 36 → 34.2 cm 后，上抽宽 | 36 cm | 34.2 cm |
| 保持独立上抽的再移动 | 3 cm | 3 cm |
| 下抽与柜体、顶板的额外位移 | 0 | 0 |

当前对照直接在课程第 35 步使用真实 `D Z 0.22`（`linked: true`），不再仅在完成模型后手工重建关联抽屉。两个 48 步路线分别导出、验证、冻结独立原生回放，比较每一步实际几何与拓扑；关联路线从保存的 .blend 重新打开时网格已共享。随后只在原生模型上修改网格、移动单个对象、反向编辑上抽和解除联动。复制加移动步骤数没有差别，收益在于再次编辑。

## 复现

```sh
python -m pip install --group runtime
python tests/test_nightstand_linked.py --blender blender
# 可独立预览/回放这条真实 48 步替代路线，输出路径必须不存在：
mkdir /tmp/nightstand-linked
python courses/nightstand/variants/linked_route.py /tmp/nightstand-linked/nightstand.json
python engine/native_replay.py /tmp/nightstand-linked/nightstand.json --out /tmp/nightstand-linked/replay.py
blender -b --factory-startup --python-exit-code 1 --python /tmp/nightstand-linked/replay.py -- --output /tmp/nightstand-linked/native
```

也可以传入 `--evidence <新目录>` 保留两组 initial/width/open.blend 和 JSON 实测结果；必须使用未占用的目录。原课及导出的模型不被覆盖。

这不是物理滑轨、碰撞或行程认证。脚本验证原生后台执行与重开，不声称人工 GUI 跟练已验证。当前播放器仍只对活动物体生成编辑过渡。此候选只在抽屉网格完成之后关联复制，随后独立移动上抽并新建顶板，没有对共享网格进行后续编辑；现有导出器会拒绝教程里不受支持的共享网格编辑，原生保存模型则可继续修改。测试不会把原生编辑传播当作播放器共享编辑动画已支持。正式成片与离线包未重做。

更进一步的柜壳复用方式见 [旋转复用抽屉实验](ROTATED-REUSE.md)。
