# Motion Studio · V13

在 Windows 项目根目录运行。需要 Python 3.14、Blender 5.2、微软雅黑、OpenGL 3.3、FFmpeg、Node.js。默认从 PATH 或标准安装目录寻找 Blender，支持用 --blender 指定 exe。

    python -m pip install -r requirements.txt
    python studio.py preview chair
    python studio.py build chair
    python studio.py pack chair --version V13.1

把 chair 换成 cup 即可构建杯子。preview 重新导出并在 build/<id>/preview/ 生成封面、每步结束帧和片尾。build 从空场景调用 Blender，检查网格和暂停点，再生成 MP4、静音版、跟练页、封面和可编辑白模。结果在 build/<id>/output/<id>/，静音版在 build/<id>/silent.mp4。pack 检查脚本摘要、解码视频并打包到 releases/<id>-<version>/，同名版本拒绝覆盖。改过引擎后也要重新 build。历史 courses/cup/output/ 文件不参与构建。

## 写一节课

建立 courses/block/block.json，目录名和文件名相同，使用英文字母、数字和短横线。保存为 UTF-8。下面是可直接运行的完整脚本。

~~~json
{
  "title": "方块",
  "chapters": [{
    "title": "形状",
    "steps": [
      {"cmd":"ADD","title":"添加方块"},
      {"cmd":"S Z 0.3","title":"压薄方块"}
    ]
  }]
}
~~~

运行 python studio.py build block。课程自动发现，无需登记。python test_course.py 在临时目录用这两步测试完整链路和错误处理。

## 命令和显示

- 首步 ADD、CYL、TOR 分别添加立方体、圆柱、圆环。object 可命名新物体。始终操作最后添加或复制的对象。
- G X 1 移动，S 0.5 等比缩放，S Z 2 单轴缩放，R X -15 旋转，D Y -1.6 复制后移动。轴用全局 X、Y、Z，距离用米，角度用度。数值使用普通十进制，缩放为正。
- 每步用 cmd 与 title。按键、提示、数值前缀、暂停点自动生成。hints 可逐行覆盖提示，长度与操作行数一致。view 如 [71,14] 指定方位角与仰角，从本步延续到下次变更。
- 顶层 number 为字符串，subtitle、closing、summary 控制片头片尾。hero 为起始方位、结束方位、俯角。color 为三个 0–1 色值，material 可选 satin 或用于圆柱的 glaze。材质仅作视频预览。
- 杯子示范了圆柱编辑预设。请保留 cup.json 的圆柱到退出编辑模式整段命令和对应提示。当前固定为 32 边圆柱、内插 0.1、挤出 -1.8、居中环切、倒角 0.06 米三段。RAD 紧跟 TOR，次半径为 0.2。任意拓扑、任意选区和新操作仍需扩展引擎。
- 视口与菜单是教学模拟。暂停由播放时间触发，不读取用户的 Blender 操作。成品带提示音，无旁白。

## 开发与备份

engine/scene.py 编译脚本，export.py 在 Blender 导出，timeline.py 和 pointer.py 编排输入，film.py、gpu.py、overlay.py、cut.py 绘制，render.py 与 page.py 输出。engine/check.py 对照 Blender 快照验证操作结果。build/ 可重建。releases/ 和 archive/ 不在 Git 中，需要另行备份。
