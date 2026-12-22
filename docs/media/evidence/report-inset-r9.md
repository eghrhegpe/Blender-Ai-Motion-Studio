# 第九轮 opt-in add_inset 可播放预览包证据（验证证据）

> 实验记录 · 当轮原始验收说明，不代表当前版本。

`docs/media/evidence/inset-course-preview-goblet-square-published.json` 记录第九轮 `tools/inset_course_preview.py --out-dir` 生成的 Goblet 全课程 opt-in 方形预览包验证结果：35 条分步 MP4 + `full.mp4` + `manifest.json` + `使用说明.txt`，manifest 标记 4 个 `add_inset` 触发步骤；面板外 323/323 帧一致、31/31 未触发步骤字节一致、同轮墙钟 +1.224%、零额外 GPU 场景渲染。预览包位于本地 `build/goblet/inset-preview-r9/`（不随仓库跟踪、不被站点或 release 引用）；默认生产路径未改。详见 [INSET-PREVIEW-PACKAGE-R9.md](../../INSET-PREVIEW-PACKAGE-R9.md)。
