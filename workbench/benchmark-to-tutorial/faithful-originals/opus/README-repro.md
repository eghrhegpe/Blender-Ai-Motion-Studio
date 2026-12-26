# 《秋庭观星画室》原作浏览器复现

- 原作：十项全能评测归档的 Claude Opus 5.6《秋庭观星画室》；归档仓库为 [Wendystar0628/AI-All-Round-Bench](https://github.com/Wendystar0628/AI-All-Round-Bench/tree/c083134787cb132a1cf887357833838cd430ae6f)，提交 `c083134787cb132a1cf887357833838cd430ae6f`。保留归档 MIT 声明与 Three.js MIT 声明；不扩大到其他作品、素材或未归档内容。
- 35 份原 HTML/CSS/JS 均按 Git blob 字节验证，未改建模、材质、照明、机位、动画或原始输出管线。归档未包含作者所引用的 `vendor/`；只补 npm 锁定的 Three.js **0.180.0** 两文件，不声称是作者原 vendor 字节。没有音频，测试浏览器阻止网络外部资源及音频初始化。
- 原作全项目启动 15 个构建阶段，与渐进教学实验的简化场景不是一回事。软件 GPU 是 Chromium 145 / SwiftShader，不保证与评测机器逐像素一致。原作者低画质开关是 `?lite`，仅调阴影贴图与 MSAA；`original-quality` 中实拍未开启该开关。`receipt.json` 中运行时 `meshes` 是场景根节点孩子数，不是总网格数；`tris` 是该视图最后一次渲染统计，不是唯一模型面数。
- 截图用作者 `__dev.shot` 直接取得浏览器 WebGL 画像，不是截图二次绘制。每一帧都有尺寸、参数、图像 SHA-256、原机位和实际读回计时。静态视点与自动游览的分镜是不同的作者数据。短片仅是原 tour 的取样开头，不是整段巡游、教程动画或改造版。

## 自己打开

有本地 Python 时，在解包目录运行：

```sh
python3 materialize.py > current-source-manifest.json
python3 -m http.server 8000 --bind 127.0.0.1 --directory submission
```

浏览器打开 `http://127.0.0.1:8000/`。这是作者的原交互项目，加载时会编译着色器。机器较慢时用 `http://127.0.0.1:8000/?lite`。服务器仅绑定本地地址。归档源不要重新剪贴复制，防止引入文本换行或编码变化。

## 重跑原始渲染

安装 Python 的 `playwright`、`Pillow`；准备可执行的 Chromium 或 Chrome Headless Shell。捕获路径必须尚未存在：

```sh
python3 capture.py --chrome /path/to/chrome --out local-lite \
  --lite --view 0 --view 13 --view 14 --size 640x360 --time 21 --samples 1
python3 capture.py --chrome /path/to/chrome --out local-original \
  --view 14 --view 0 --size 960x540 --time 21 --samples 2
python3 capture.py --chrome /path/to/chrome --out local-tour \
  --lite --tour-count 12 --fps 8 --size 480x270
ffmpeg -framerate 8 -i local-tour/tour-%03d.png -an -c:v libx264 \
  -pix_fmt yuv420p -movflags +faststart local-tour.mp4
```

简单浏览不需要 Playwright 或 FFmpeg；这些只用于复跑证据。如果只获得了工具和清单，可以 `npm ci --prefix deps`，再通过 `python3 materialize.py --fetch` 填补精确匹配的源文件。浏览器捕获时所有 JS/CSS/HTML 从本地提交文件读取，不调用网络。

软 GPU 上若四样本 `videoExport` 未及时跑完，下面从同一个原始导演函数 `__dev.stage()` + `__dev.tourFrame(t,1)` 取真实低采样帧，不重编镜头，不插值：

```sh
python3 capture.py --chrome /path/to/chrome --out local-tour-low \
  --lite --tour-dev --tour-count 10 --fps 8 --size 320x180
ffmpeg -framerate 8 -i local-tour-low/tour-%03d.png -an -c:v libx264 \
  -pix_fmt yuv420p -movflags +faststart local-tour-low.mp4
```

固定原观星球机位动态原作取样（不是巡游）：

    python3 capture.py --chrome /path/to/chrome --out local-globe --lite --animate-view 14 --tour-count 12 --tour-start 20 --fps 8 --size 480x270 --samples 1
    ffmpeg -framerate 8 -i local-globe/tour-%03d.jpg -an -c:v libx264 -pix_fmt yuv420p -movflags +faststart local-globe.mp4

本次真实 12 帧验证在 star-motion/receipt.json 和 motion-summary.json。官方巡游四样本首帧及 reduced-sample 两帧只作为实际启动/未完成证据；不称已完成整段。
