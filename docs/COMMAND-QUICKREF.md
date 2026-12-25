# 命令速查 · 按需入口

[项目首页](../README.md) · [写课入口](FIRST-PASS.md) · [详细手册](COMMANDS.md) · [文档索引](INDEX.md)

> 由统一契约 `python3 scripts/doc_contract.py --write` 从 `engine/command_catalog.py` 生成，勿手改。
> 引擎共 71 个命令，按 6 个主题按需查询：**写课只读 [FIRST-PASS.md](FIRST-PASS.md)**；需要某类能力再读对应分组页；精确契约用 `python3 scripts/command_quickref.py --show <命令>`。

## 查询方式

- `python3 scripts/command_quickref.py --list`：列 6 个主题与命令名。
- `python3 scripts/command_quickref.py --group materials`：打印一个主题分组（或直接打开下表文档）。
- `python3 scripts/command_quickref.py --show MATPROP`：只打印单个命令的精确契约与课程示例。

## 通用口径

- 每步必需 `cmd`、`title`；可选 `object`、`hints`、`narration`、`view`、`near`、`expect`。
- `near` 是局部包围盒归一化 `[-1,1]`；`VERT`/`EDGE`/`FACE` 可写数组做 Shift 加选。
- 编辑命令夹在 `TAB`/`EXIT` 间；模式列写明物体/编辑/两用。
- 顶层可选：`cursor`、`materials`（≤8×`{name,color,roughness?,metallic?}`）、`colors`、`view`、`hero`、`color`、`material`、`number`、`subtitle`/`closing`/`summary`。

## 主题分组

| 主题 | 命令数 | 什么时候读 | 文档 |
| --- | --- | --- | --- |
| 几何建模 | 21 | 从空场景起形、挤出/倒角/环切/桥接等几何编辑 | [geometry.md](commands/geometry.md) |
| 材质编辑 | 5 | 新建材质、设基础色与粗糙度/金属度、指定材质槽 | [materials.md](commands/materials.md) |
| 选择与变换 | 29 | 选择顶点/边/面，移动旋转缩放与模式切换 | [selection.md](commands/selection.md) |
| 修改器 | 12 | 细分、镜像、阵列、实体化、倒角修改器与应用变换 | [modifiers.md](commands/modifiers.md) |
| 物体管理 | 1 | 切换活动物体与多物体流程 | [objects.md](commands/objects.md) |
| 检查验收 | 3 | 线框检查、顶视/正视轮廓与验收画面 | [inspection.md](commands/inspection.md) |
