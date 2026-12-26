# 从实际调用生成按键提示和源码停留页

下载 [杯子示例](freehand.html) 后用浏览器打开。左右方向键逐句跟练，页码旁是 [原文件](freehand.py) 行号。第 7 页读取实际参数并显示 E Z -0.68，创建把手时保留跨行源码，修改器属性赋值也各自停留。页面不会执行 Python。

从仓库根目录重建（只运行已审核、可信的脚本，runpy 会执行模块顶层和 session 函数）。

```sh
cd workbench/op-recorder
blender -b --factory-startup --python-exit-code 1 -P source_steps.py -- freehand.py freehand.html
```

原型只跟踪顶层无参 session() 的直线语句。按执行行切分 recorder 的调用日志，单次直接调用且参数符合白名单时复用 trace_to_lesson.step_to_cmd。多轴平移、无法保留四位小数精度的变换、非默认附加选项等停在代码页。按键以默认键位和上下文为前提，未验证真实 GUI 点击。函数内部、循环和外部模块不展开。

这是可单独阅读的跟练页。含源码停留时不能删掉这些步骤后将余下按键当成完整课程。全可映射样本见[法兰原生回放](../benchmark-to-tutorial/replay/)，两条路径共用变换解析。没有模型推理、自动讲解或同步视频。
