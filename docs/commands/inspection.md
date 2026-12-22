# 命令分组 · 检查验收

[项目首页](../../README.md) · [命令入口](../COMMAND-QUICKREF.md) · [写课入口](../FIRST-PASS.md)

> 当前事实源 · 从 `engine/command_catalog.py` 生成，勿手改。适用：线框检查、顶视/正视轮廓与验收画面。
> 需要完整契约与示例可运行 `python3 scripts/command_quickref.py --show <命令>`；共 3 个命令。

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `WIRE` | 物体 | `WIRE`；— | Shift+Alt+Z 叠加线框检查 | — | cable-tray, paired-support |
| `TOP` | 两用 | `TOP`；— | 小键盘 . + 7：聚焦并切顶视图；不写 view 时默认 view:[0,90]（俯视） | — | boot-sole, paired-support |
| `FRONT` | 两用 | `FRONT`；— | 小键盘 1：切正视图检查轮廓；不写 view 时默认 view:[0,0]（正视） | — | cable-tray, paired-support |
