# 观星球 · 从一条母线到四重环

下载 [lesson.html](lesson.html) 后离线打开。方向键切换，按住对照按钮看上一步。第 1 页从 lathe 的半径与高度读轮廓，第 5 页观察四个转环如何从同一循环中生长，第 9、10 页比较两次合璧。

**为什么选择这里**　[Opus 5.6 作答](https://github.com/Wendystar0628/AI-All-Round-Bench/tree/c083134787cb132a1cf887357833838cd430ae6f/archives/aesthetics/Claude/Opus5.6/秋庭观星画室/submission) 的静态物体按区域合批。只读成品对象树，会把基座、浮雕、托臂和固定环看成一件东西。逐个三角形讲又会把一段旋转成型拆散。本例沿用原函数注释划分阶段，记录 Batch 索引增量和场景中独立网格的身份，重复调用留在同一个阶段。第 5 页执行一次循环新增 4 件、23152 个三角面。源代码页保留实际参数，不推测 Blender 按键。

**变体**　把第 5 页的转速系数 3 在纸上替换成 3.5。第 10 页对应的时间差为 48 秒，转角为系数乘 π。原来转了三个半圈，法向反转但平面相同。替换后平面会与原平面垂直。五颗卫星的周期绝对值为 9、13、21、29、37 秒，都不能整除 48。观察哪些位置改变了。

## 复现

使用本地可信的上述 submission 目录。Python 需安装 playwright，浏览器为 /usr/bin/chromium。只读取原目录，Three.js 由本地提供。

```sh
npm install --prefix /tmp/opus-deps three@0.180.0
python build.py /path/to/submission /tmp/opus-deps/node_modules/three/build
```

脚本校验 starglobe.js 指纹后，在内存中插入观察点。前八页均在第 9 秒采样，最后两页取默认偏移 21 秒和 69 秒。每页检查渲染三角数与索引数，并检查两次合璧的四个环在父坐标系的法向。镜头取 views.js 的 globe，距离增加 33%，下移 0.24 场景单位。教学预览重算法线，用顶点色和简化灯光，关闭环境遮光与光效，不能代表原作最终渲染。

这是针对固定版本的独立源码停留页。章节范围、仪器函数展开、时刻与提问模板由人工选定，名称取自原注释，画面和计数由实际执行生成。没有还原作者操作历史，未接入正式视频播放器。

上游 AI-All-Round-Bench © 2026 Wendystar，[MIT 声明](../../LICENSE.upstream) 随页保留。页面含原作源码节选和几何演示，不打包 Three.js 或其他参赛工程。
