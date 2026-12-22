# 命令分组 · 材质编辑

[项目首页](../../README.md) · [命令入口](../COMMAND-QUICKREF.md) · [写课入口](../FIRST-PASS.md)

> 当前事实源 · 从 `engine/command_catalog.py` 生成，勿手改。适用：新建材质、设基础色与粗糙度/金属度、指定材质槽。
> 需要完整契约与示例可运行 `python3 scripts/command_quickref.py --show <命令>`；共 5 个命令。

| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |
| --- | --- | --- | --- | --- | --- |
| `MATNEW` | 两用 | `MATNEW <槽号\|材质名>`；槽号或 materials[].name 必填 | 材质属性→新建→命名 materials[槽号].name；两用；配 MATCOLOR/MATPROP 设色、MAT 指定 | — | boot-sole, skirt |
| `MATCOLOR` | 两用 | `MATCOLOR <槽号\|材质名>`；槽号或 materials[].name 必填 | 点「基础色」→Hex `#RRGGBB`（materials[槽号].color 换算）→确认；两用；导出写 Principled 基础色 | — | boot-sole, skirt |
| `MATPROP` | 两用 | `MATPROP <槽号\|材质名>`；槽号或材质名必填；对应材质需含 roughness、metallic（0..1） | 点粗糙度/金属度数值框并输入→确认；两用；导出写 Principled 对应参数 | — | boot-sole, skirt |
| `MAT` | 两用 | `MAT <槽号\|材质名>`；槽号从 0 起或写稳定材质名（最多 8） | 给选中对象/面指定材质槽 | — | boot-sole, skirt |
| `LINKMAT` | 物体 | `LINKMAT [槽号\|材质名]`；默认槽 1 | Ctrl+L：先选目标再 Shift 加选源（活动物体槽复制给目标）；引擎把当前物体全部面指定到槽 k | — | skirt |
