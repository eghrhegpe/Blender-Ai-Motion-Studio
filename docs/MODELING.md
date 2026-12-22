# 通用建模提示词

先读[一轮通过的写课要点](FIRST-PASS.md)：原语默认尺寸、`near` 归一化口径、preview 产物与验证入口。

在 Motion Studio 根目录打开 Codex 或豆包终端，替换第一行的目标，复制下面这段。

```text
请用 Motion Studio 制作【双抽床头柜，上抽屉拉开 14 厘米】，供 Blender 新手跟练。
参考 README、engine/scene.py 和最接近的 courses 示例，自行设计结构、尺寸和建模顺序。用几句话说明关键取舍和可测的验收条件。
新建 courses/<英文名>/<英文名>.json，每步写清操作对象和目的。优先复用已有指令，保留原课。
先确认已执行 python -m pip install --group runtime；运行 python studio.py preview <英文名>（产物在 build/<英文名>/preview/，帧为 frame-NN.png）。逐章打开预览图检查画面遮挡、尺寸、穿插和活动件行程：新 ADD 的 2 米立方体会盖住已有模型，必要时先 G 移到旁边加工，最后再移回；再用 Blender 复查保存的模型。发现问题就改课程再验证。
通过后运行 python studio.py build <英文名>，打开跟练页抽查关键步骤。交付文件路径、实测结果和未验证项。若不能执行命令，提供课程和复跑方法，注明未实测。
```
