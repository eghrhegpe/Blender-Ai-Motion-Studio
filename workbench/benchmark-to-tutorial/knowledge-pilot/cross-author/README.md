# 从截面到实体 · 三种挤出 · 跨作者实验

隔离实验，有意不注册成正式课。复用 BAMS 历史提交 `2879ae3` 的 `workbench/benchmark-to-tutorial/atelier/opus/template.html` 布局，不复用 Opus 的 Batch/Ctx，也不新增 DSL。它是源码导览，不是 Blender 或 Arachne 界面操作跟练。

## 原作和许可

Three.js 官方 `examples/webgl_geometry_extrude_shapes.html`，**three.js authors**，r180 固定提交 `0af9729d0c143a86a1d725d6e2c3ad83301f3f34`，[原始文件](https://github.com/mrdoob/three.js/blob/0af9729d0c143a86a1d725d6e2c3ad83301f3f34/examples/webgl_geometry_extrude_shapes.html)。官方 MIT 许可随 `source/LICENSE` 及衍生 HTML 附带。固定源与 npm 运行时哈希见 `source.json`；无外部照片、音轨、纹理或模型。此样本不是另一参赛模型的结果。

## 操作

先用 `npm ci --ignore-scripts` 安装锁定依赖，准备 Python 3.12+、Playwright、Pillow 和可用 WebGL 2 的 Chromium。然后：

```sh
node instrument.mjs
CHROME=/path/to/chrome-headless-shell python capture.py
python make_lesson.py
CHROME=/path/to/chrome-headless-shell python test_lesson.py
```

首先运行逐字节原始 HTML，锁住 `MathUtils.randFloat` 的随机输入以比较开放曲线路径；Three.js 仍实际执行全部源码。对原始的 HTML 不插装任何建模代码。基准版本只追加只读取证句。教学版本根据 AST 记录标准 `THREE.Shape`、`CatmullRomCurve3`、`ExtrudeGeometry`、循环 `Array.push`、加入场景的 `Mesh`。级别仅覆盖同步示例，不包括这些 API 的所有语法别名/自定义封装，深度练习使用 AST 找到唯一数值型 depth 字段。Fitting 单件特写用实际几何的包围盒和独立机位，快照生成后恢复原镜头和场景可见性。没有把最后一帧裁成伪历史。

## 验收

- 三章在循环执行的真实截面点、曲线控制点、挤出选项后产生，顺序是闭合路径扫掠、开放路径扫掠、直线挤出及倒角；共 3 网格、4,694 面。三个循环共 23 个采样，第三章复用上一章的星形截面，不另当作 10 次循环；技术证据留真，教学不逐样本讲解。
- 原始源脚本只有五处作为分隔符的注释。删除后仍能得到相同的章节、参数、完整几何状态、每章实际整体图/特写图。它验证**无语义注释也能处理这一类官方例程**，不是证明任意项目去注释都没影响。
- 原始页面的视觉结果与两种插桩版本像素逐一相等（原页面的 24 像素高 DOM 页标题区域除外）；原始最小读出基准与插桩两版完整 Canvas 像素相等，位置、法线、UV、材质摘要、面组和世界矩阵完全相等。各插桩中间状态的已新增网格与原始基准的对应网格逐项核对；此结论只针对该项目的追加式状态。
- 深度迁移练习重新执行原程序：`depth=20→32`，包围盒 Z 的实测范围 24→36（两端倒角各 2），三角面仍为 76，前两章状态完全未变。属于原作的单参数改编验证，不混进原作快照。
- 独立 Chromium 在 1280、390、320 px 宽测试了真实离线 HTML、章节、轮廓图、原始代码切换、特写和深度比较，无页面横向溢出和外部网络请求。
- 这个样本没有实例化或自定义着色器，固定机位取样，没有验证 GPU 动画、实例参与可见性和 shader 内部几何变化。

打开 `three-extrusion-cross-author.html` 直接学习。证据见 `capture/proof.json`、`capture/ui-results.json` 和样本数据。
