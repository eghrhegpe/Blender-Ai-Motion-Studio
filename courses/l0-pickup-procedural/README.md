# L0 · 皮卡：程序化播放器实证

实验课程，不在公开课程 manifest 中。原作者构建脚本来自仓库提交
`d6c89015b1a4cf777218f8cc67ae36264eff5cb0` 的 `workbench/l0-code-film/truck_build.py`。
本次独立执行该版本 Blender Workbench 构建器（Linux Blender 4.3.2），
实际构建 28 个零件（848 三角面，15 个原始操作组）、渲染 336 帧。
每帧记录原始代码行、事件和当场计数。这里保留原始 `l0-stats.json`，
以及由 `tools/adapt_l0_stats.py` 从实际记录派生的完整事件 / 首帧拍摄点。
视频是原始视口帧编码而非重新生成或静态截图拼接；网页代码面板不烧进 MP4。
本次全量渲染实际耗时 375.7s（软件渲染环境，非可比性能基准）。
L0 源码以实际创建对象的事件顺序和可见性回放展示，不是 GUI 操作录像。

## 本地复现

1. 按 `workbench/l0-code-film/README.md` 执行原始构建器，从真实帧及 stats 生成视频/记录。
2. `python tools/adapt_l0_stats.py --stats workbench/l0-code-film/stats.json --out build/l0-import`
3. 将实际模型视口帧编码为无声 MP4：
   `ffmpeg -framerate 30 -i workbench/l0-code-film/frames_raw/%04d.png -an -c:v libx264 -pix_fmt yuv420p -crf 20 -movflags +faststart build/l0-model.mp4`
4. 用 `tools/import_build_film.py` 将对应的 `film.json`、`timeline.json`、MP4、原始 `truck_build.py`
   导入课程目录（新录制的证据与版本不同，不应假冒本次影片；默认不覆盖）。
5. 已有精确匹配的原始影片可放到
   `build/l0-pickup-procedural/output/l0-pickup-procedural/lesson.mp4`。
   `python tools/build_procedural_player.py --course courses/l0-pickup-procedural/l0-pickup-procedural.json --out build/l0-player`
   生成独立可离线播放的网页。或 `python -m scripts.site_build --extra-course l0-pickup-procedural`
   生成本地整站并打开 `courses/l0-pickup-procedural/index.html`。
   CI 的 `--no-releases` 不会把未登记的本地构建视频发到公开站；匹配发布资产须经原有镜像校验。

原始 stats SHA-256: `4cbee5d2c7d8ad14fc39fd9ef332a7f7d4b89d54f0818ffbaece83d3a23d9426`；
原始源码 SHA-256: `d59ee8b96578a28330e0583da84fa5c84de5d72c0a5e59b6dfb2aeb39c799d47`；
实际影片 SHA-256: `d186ad9f5f651a0f3debc4c1111071af91bf7ae4a00c77cbe2924d2e5db42c35`。
