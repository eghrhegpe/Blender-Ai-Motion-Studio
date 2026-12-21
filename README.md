# Motion Studio · Blender 教学动画

项目根目录为 D:\GameDev\projects\motion-studio。releases/ 存放发布包，archive/ 保存历史工程。两者都不纳入 Git，备份请复制整个项目目录。

## 运行
使用 Windows、微软雅黑、Python 3.14、OpenGL 3.3、FFmpeg 和 Node.js。在本目录运行

    python -m pip install -r requirements.txt
    python studio.py preview cup
    python studio.py build cup
    python engine/check.py courses/cup/cup.json
    python studio.py pack cup --version V12.1

预览在 courses/cup 下生成四帧。build 重新渲染有声和无声 MP4 及跟练页。pack 只打包现有文件，改过源码后先 build 并检查视频，再用新版本号发布。默认写入 项目根目录下的 releases/，可传 --dest 指定目录。已发布的同名目录拒绝覆盖。

## 修改入口
- courses/cup/cup.json 是操作序列。output/cup 里的 model.blend、mesh.json、topology.json 是对应的模型和渲染输入，随 Git 保存。
- engine/timeline.py 统一按帧控制逐键输入、音效和停顿。pointer.py 将网格坐标投影为鼠标落点，cut.py 控制提示和画面。film.py、overlay.py、gpu.py 负责镜头、选区和渲染。page.py 生成跟练页。
- 更改模型操作后用 Blender 5.2 重新导出，再预览和构建。

    blender -b --factory-startup -P engine/export.py -- courses/cup/cup.json

当前只支持这套 21 步杯子课程。更改步骤需同步检查 cut.py 的 labels、timeline.py 的事件、pointer.py 的鼠标目标、镜头和选区。V12 采用模拟界面，杯把与杯身独立。视频和发布包在 Git 之外，另行备份。
