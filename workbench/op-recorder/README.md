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
