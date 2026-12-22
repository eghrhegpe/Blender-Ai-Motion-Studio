# 命令分组 · 修改器

[项目首页](../../README.md) · [命令入口](../COMMAND-QUICKREF.md) · [写课入口](../FIRST-PASS.md)

> 当前事实源 · 从 `engine/command_catalog.py` 生成，勿手改。适用：细分、镜像、阵列、实体化、倒角修改器与应用变换。
> 需要完整契约与示例可运行 `python3 scripts/command_quickref.py --show <命令>`；共 12 个命令。

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `SUB` | 物体 | `SUB [1\|2\|3]`；2 | 细分曲面修改器（Ctrl+1/2/3）；物体模式 | — | bow, boot-sole |
| `SMOOTH` | 物体 | `SMOOTH`；— | 右键 → 平滑着色（全部面）；物体模式 | — | lamp, umbrella |
| `MIRROR` | 物体 | `MIRROR [X\|Y\|Z\|XY\|XZ\|YZ\|XYZ] [合并阈值]`；默认只开 X、不合并 | 原生默认合并 0.001 m，不带阈值须取消合并；MIRROR 0.001 开 X 合并；轴集用局部轴+正阈值 | — | boot-sole, bow |
| `ARRAY` | 物体 | `ARRAY [RADIAL\|SPIRAL] <X\|Y\|Z> <数量 2..128> <偏移\|每级角> [升高]`；无（必填） | 线性=恒定偏移；RADIAL/SPIRAL=物体偏移(Object Offset)+空物体轴心；APPLY 后才等世界距离 | — | louver-array |
| `ROUND` | 物体 | `ROUND <宽米> <段数>`；0.08 米 / 4 段 | 倒角修改器，30° 限角；段 1..8 | — | lamp, bow |
| `SOLIDIFY` | 物体 | `SOLIDIFY [厚度米]`；0.025 | 实体化：厚度>0、偏移 0、封边；原生偏移默认 -1，须改 0 | — | bow, tshirt-b |
| `SOLID` | 物体 | `SOLID <厚度米> [偏移]`；偏移默认 -1（与 Blender 原生相同） | 实体化（旧写法）；厚度>0；偏移 -1 逆法线、0 居中、+1 顺法线 | — | skirt, boot-sole |
| `BEVMOD` | 物体 | `BEVMOD <宽米> <段数> <角度>`；无（必填） | 倒角：段 1..12、角度 (0,90]；添加后改为参数值（原生 0.1 / 1 段 / 30°） | — | lamp, skirt |
| `SUBLEVEL` | 物体 | `SUBLEVEL <1\|2\|3>`；无（必填） | 改已有细分曲面修改器的视图层级；物体模式 | — | skirt |
| `MODUP` | 物体 | `MODUP`；— | 把最后一个修改器上移一位（例如细分挪到实体化之前） | — | bow, lamp |
| `MODAPPLY` | 物体 | `MODAPPLY`；— | 应用当前物体的全部修改器；没有修改器直接报错 | — | tshirt-c, tshirt-d |
| `APPLY` | 物体 | `APPLY`；— | Ctrl+A → 缩放：应用缩放；倒角等修改器前常需要 | — | lamp, nightstand |
