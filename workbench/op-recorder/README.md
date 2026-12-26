# 从实际调用生成按键提示和源码停留页

下载 [杯子示例](freehand.html) 后用浏览器打开。左右方向键逐句跟练，页码旁是 [原文件](freehand.py) 行号。第 6、7 页保留原始调用并提示全选风险，创建把手时保留跨行源码，修改器属性赋值也各自停留。页面不会执行 Python。

从仓库根目录重建（只运行已审核、可信的脚本，runpy 会执行模块顶层和 session 函数）。

```sh
cd workbench/op-recorder
blender -b --factory-startup --python-exit-code 1 -P source_steps.py -- freehand.py freehand.html
```

原型只跟踪顶层无参 session() 的直线语句。按执行行切分 recorder 的调用日志，单次直接调用且参数符合白名单时复用 trace_to_lesson.step_to_cmd。多轴平移、无法保留四位小数精度的变换、非默认附加选项等停在代码页。按键以默认键位和上下文为前提，未验证真实 GUI 点击。函数内部、循环和外部模块不展开。

这是可单独阅读的跟练页。含源码停留时不能删掉这些步骤后将余下按键当成完整课程。全可映射样本见[法兰原生回放](../benchmark-to-tutorial/replay/)，两条路径共用变换解析。没有模型推理、自动讲解或同步视频。

## 选区对照 · 为什么顶点数相同，杯口却没打开

先看[原始录制](freehand.html)，再看[只选顶面的杯身](cup_top.html)。原始 session 未改。原版全选封闭圆柱做内插，Blender 4.3.2 返回 FINISHED，编辑网格却保持 64 顶点、96 边、34 面。之后挤出全部面，点数增加也无法证明产生了杯腔。

跟练时进入面选择，取消全选，从上方只选顶盖，再按 I 0.04、E Z -0.68。两版均在挤出后、把手与修改器之前从上方沿 −Z 射线测量。

| 选区 | 挤出后顶点 / 边 / 面 | 中心首中 Z | X=0.48 m 首中 Z |
|---|---|---|---|
| 全部面 | 128 / 192 / 68 | 0.4 m | 0.4 m |
| 顶盖 | 128 / 224 / 98 | −0.28 m | 0.4 m |

在本目录用新进程复查。检查脚本会重置场景，并另测空选区倒角、非空倒角和不改变拓扑的平移。

```sh
blender -b --factory-startup --python-exit-code 1 -P check_edit.py
blender -b --factory-startup --python-exit-code 1 -P source_steps.py -- cup_top.py cup_top.html
```

source_steps 显式启用 edit_audit。它比较编辑态 BMesh 中按迭代顺序读取的坐标、边和面，未检查材质、UV、修改器求值或自交。元素重排也可能被视为变化。仅当实际调用没有几何变化或全选无边界网格做区域挤出时，额外撤下对应的按键建议。普通 recorder.install() 不启用这项开销。

### 跟练后检查成品

在本目录用独立 Blender 后台进程运行。第一行演示三份正确作品和五个故意改错的版本，后两行检查单个文件。把路径换成自己的练习副本即可。脚本不会保存改动。单文件检查未通过时退出码为 1，None 表示射线没有命中。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P check_outcomes.py
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P check_outcomes.py -- valve ../benchmark-to-tutorial/mechanical/valve.blend
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P check_outcomes.py -- case ../pencil-case/Nagi.blend
```

- 用 `-- cup /path/to/cup.blend` 检查 [顶面内插练习](cup_top.html)。物体模式保存，激活杯身。局部坐标按米计，杯沿、腔底、外底高度分别为 0.4、−0.28、−0.4。另在三层各取八个方向测内壁边心距约 0.45759 m，容差 0.001。试着全选后内插，比较中心首交高度。
- 阀体保留 JX-03 和原局部毫米坐标，关闭剖切。四个安装孔从下往上检查中心及半径 3.3 mm 处是否畅通，半径 4 mm 处应仍有法兰。另查盲孔底高 62 mm，高度容差 0.01 mm。试着关闭 Mount 的视口显示。
- 铅笔盒保留原对象名。在盒体坐标中逐帧检查两个活动轴套包围盒中心，在第 1、25、41、51、91 帧另查拉片中心，位置容差 0.05 mm。试着静音盒盖旋转曲线并归零，观察哪些帧仍能通过。

这些是指定练习的有限采样。局部坐标检查不判断物体缩放，轴套中心不能证明轴向正确，也不覆盖帧间碰撞。反馈给出复查建议，无法唯一推断操作历史。

#### 验收条件从哪里来

- 阀体从本项目的 `../benchmark-to-tutorial/mechanical/build.py` 静态读取 probe 断言，展开循环得到十条射线。直接复用首交距离、无命中要求及严格小于 0.01 mm 的容差。关闭 Transfer 后第 131 行的距离由 80 变为 24 mm。安装孔周边的额外采样仍由教学脚本指定。
- 杯子从 `cup_top.py` 读取圆柱、顶面单选、内插和向下挤出，输出对应源码行。腔底高度和内壁边心距由教学脚本推导，分别为 depth/2 − drop 和 radius × cos(π/vertices) − inset。原点、默认圆柱朝向和米制坐标须保留。允许修改五个数值字面量，操作结构改变会拒绝推导。可另存参考脚本，改为七边、半径 0.36、挤出量 0.51，再用下列命令验收跟练文件。
- 铅笔盒仍使用手工指定的关键帧和轴套目标。这些检查均为本项目练习，不能作为上游参赛作品的评分规则。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P check_outcomes.py -- cup student.blend --cup-source seven.py
```

提取器只解析指定写法的 Python AST，不执行参考源码，也不追踪任意函数、别名或运行时改写。
