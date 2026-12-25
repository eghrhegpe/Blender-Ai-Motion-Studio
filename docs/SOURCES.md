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

## 一节课有四个来源维度，分别如实记录

课程成片涉及的"谁做的"不是一件事，是四件。四维可以不同，不能互相顶替：

| 维度 | Blender 课 | Arachne 课 |
| --- | --- | --- |
| 几何生产者 | Blender 真实执行：`engine/export.py` 在 Blender 进程内跑，导出 `mesh.json` / `topology.json` | Arachne 原生事务：arac 指令生成几何，本仓库只翻译不改几何 |
| 内容验证 | Blender 进程内的几何检查（`studio.py` 的 geometry-check，`call(..., "check")`） | Arachne 事务证据加顶点对账（`workbench/arachne-course/analyze_vertex_patch.py` 等） |
| 视频生产 | `engine/film.py` 用 PIL 按快照重绘，**不调用 Blender 渲染** | 打包的 Arachne 原生 viewport：`scripts/arachne_native_render.mjs` 驱动 ARCD/V8，不复制 GPL 视觉代码、不自造按键事件 |
| 项目出品方 | Motion Studio | Motion Studio |

成片顶栏那个名字只承担第一维（几何生产者）。字段是课程 JSON 的 `brand`，`engine/film.py` 默认取 `Blender`：

```python
brand=L.get('brand','Blender')
```

所以 Blender 执行几何的课写 Blender，Arachne 生成几何的课写 Arachne，两者都不需要靠删掉对方的名字来腾位置：把 Blender 换成别的名字，会让学习者以为要装另一个建模软件，同时掩盖了课程几何的真实出处。顶栏名字也不代表对方官方出品——画面是按快照重绘的仿真界面，不打包、不再分发对方本体。

四个维度里只有第一维随 `brand` 变；验证、出片、出品三栏与 `brand` 无关，改 `brand` 不会改变任何一栏的实际实现。

Blender、FFmpeg 及 [Python 依赖](../pyproject.toml)按各自项目的许可使用。Manim 在独立参考目录中只读查看，本仓库未因此引入其代码、素材或依赖。

角色创建、捏脸与服装适配参考的公开实现和许可边界，统一见 [可编辑角色研究](archive/body-line/BODY-CHARACTER-EDIT-EXPERIMENT.md)。外部项目只做对照；不把其代码或模型自动纳入本仓的 MIT 许可。
