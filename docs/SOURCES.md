# 素材出处与待核对的授权范围

[项目首页](../README.md) · [架构边界](ARCHITECTURE.md) · [课程节奏](COURSE-PACING.md) · [性能显微镜](PERFORMANCE.md) · [拓扑原语交接](TOPOLOGY_OPS_HANDOFF.md) · [云主机交接](CLOUD_DEV.md) · [素材出处](SOURCES.md) · [课程工作流](../.agents/skills/motion-studio-course/SKILL.md)

这里记录仓库现有资料的可核对出处。**出处说明不是许可证，也不授予再分发权利。** 项目 MIT 仅覆盖[列明的自有源码](LICENSE-SCOPE.md)。 未核实的权利和归属明确留空，不凭文件名推断。

| 项目 | 可核对出处 | 纳入通用授权前 |
| --- | --- | --- |
| 首页蝴蝶结动图 | [动图生成说明](media/README.md)、[78 步课件源](../courses/bow/bow.json)。由课程的 Blender 快照重绘，并非原生界面录屏。 | 动图不在本次源码 MIT 授权范围内。 |
| 历史杯子成品 | [杯子课目录](../courses/cup/)中保存的模型和快照；当前构建不直接用这份历史输出。 | 核对历史导出物的来源版本与再分发范围。 |
| 百褶裙试验成品 | [早期 10 步试验说明](../workbench/skirt-spike/README.txt)记载截图、网格和模型的生成流程，也提到外部课程内容的输入。 | 原教程的名称、链接、出处与是否允许再分发尚待确认；不要将早期试验与当前正式裙课混作一份资产。 |
| 中文字体 | [构建说明](../README.md#构建与打包课程)记录运行时选用的系统字体或用户指定字体；未发现字体文件随当前仓库追踪。 | 如需随离线包附带字体文件，另查该字体的许可证和附带声明，不能因能本地渲染就默认可以分发字体文件。 |
| 项目灵感 | [AI All-Round Bench](https://github.com/Wendystar0628/AI-All-Round-Bench)和 [README 原始演示链接](../README.md#灵感来源)。 | 灵感引用不等于复制或授权；以后若纳入外部代码、题面或素材，逐项记入。 |


## 成片顶栏标的是来源，不是出品方

课程成片的顶栏显示哪个名字，由这一课的几何实际来自哪里决定，字段是课程 JSON 的 `brand`，`engine/film.py` 里默认取 `Blender`：

| 顶栏 | 含义 | 依据 |
| --- | --- | --- |
| `Blender` | 每一步操作在 Blender 里执行，几何与快照由 Blender 真实运行后导出，视频按快照重绘 | `engine/export.py` 写 `topology.json` / `mesh.json`，`engine/film.py` 重绘 |
| `Arachne` | 几何由 Arachne 的事务指令生成，再翻译成按键序列 | 课程 JSON 声明 `"brand": "Arachne"`，翻译记录在该课 README |

顶栏那个名字只说明操作与几何来自哪个软件，**不代表 Blender 或 Arachne 官方出品**，画面是按快照重绘的仿真界面，不打包也不分发对方本体。谁渲染就写谁：把 Blender 换成别的名字会让学习者以为要装另一个建模软件，也掩盖了课程几何的真实出处。

Blender、FFmpeg 及 [Python 依赖](../pyproject.toml)按各自项目的许可使用。Manim 在独立参考目录中只读查看，本仓库未因此引入其代码、素材或依赖。

角色创建、捏脸与服装适配参考的公开实现和许可边界，统一见 [可编辑角色研究](archive/body-line/BODY-CHARACTER-EDIT-EXPERIMENT.md)。外部项目只做对照；不把其代码或模型自动纳入本仓的 MIT 许可。
