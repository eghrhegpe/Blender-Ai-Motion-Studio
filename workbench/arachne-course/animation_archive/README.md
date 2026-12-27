# 海风眼镜 · 归档独立恢复 / Native animation archive recovery

## 输入边界
本轮几何/关键帧/相机/语义唯一输入是已保存官方动画 ARCD（input/original-animation.arcd）。
参考旧成片 input/reference-original.mp4 **仅用于解码像素对照**，不用于生成动作、镜头或时间轴。
未读取作者建模脚本、作者pose manifest、旧生成动画脚本，未重建模型、未修改原档。
使用官方 Linux CI fefa56c33d593cef0d112ed7af4baac38e156b97（version0.4.0, sourceDirty=false）的同源 CLI/Node/renderer，build-info附上。

## 真正归档恢复证据
- 官方CLI 新独立data-dir `project open` → `animation inspect` → 完整动画读回与96逐帧采样，恢复4个对象+1相机共386真实关键帧；14个不同原始关键帧的 `animation inspect --kind ... --target ... --frame ...` 单独抽查，原始keys逐项一致。
- 官方mesh history恢复28步（含2次原点设置），再存档中的注册GLB与原档逐字节相同，原画面和动画轨道保存一致。
- 世界轴心由归档注册GLB原点、实际setOrigin历史与官方renderer `sampleObjectMatrices` 恢复，轨道对象按共同世界原点自动分组。每组两对象全程同一Y-up轴旋转、枢轴不漂移，对应Z-up建模轴Z。
- 96个真正的原生renderer矩阵样本独立作用于真实三角网格；3004宽相候选三角SAT精检0交叉。不是连续碰撞/佩戴/物理模拟保证。
- 官方CLI重新渲染96帧，960×540 H264 24fps 4s，实际draw96/reuse0；与旧MP4二进制不同，逐帧解码对照3帧完全相同，第一次所有帧最大 RGB MAE 0.111793，便携源码新目录重跑最大0.044225（均<6门槛），不根据视觉猜测。原档输入SHA保持不变。
- 另有 `right-gui-independent-collision.json`，是对另一代理独立实际 GUI 最终折叠有效GLB的附加核验；不属于本轮归档恢复/语义推导输入。

## 可消费教学信息（不增加 DSL）
源自96个真实恢复矩阵中角度变化，按连续活动分组，自动生成：
1–8 展开状态停留；9–34 左镜腿组件折叠 0→90°；35–56 右镜腿组件折叠 0→82°；57–64 折叠状态停留；65–79 右镜腿组件展开 82→0°；80–96 左镜腿组件展开 90→0°。
复用现有 BAMS `arachne_timing_projection.projection`（逐字保留源码于consumer/scripts，附commit与SHA）输出24fps零基半开区间 `timing-projection.json`。complete=False是明确的只读动画观察投影，不声称为正式发布完整建模课程。
现有Arachne逐件播放器以每状态1秒为契约，不能把这96帧动画伪造为96个建模步骤；本轮使用标准 HTML5 WebVTT `chapters.vtt` / `captions.vtt` 直接供已有video标签携带。仅展示已核对的对象运动和角度，不显示由动画猜测的GUI键鼠。
官方沙箱浏览器真实 HTMLVideoElement 在6段各自中点 seek+activeCues 验证全部正常，2轨各6个cue、0页面错误；原生字幕位置初版遮住镜片，已改标准 cue setting至左上安全区（旧图留证）。HTML为验收夹具，不是新增播放引擎。

## 复现
官方CI DEB 提取到独立目录，不分发其二进制。显式提供 ARACHNE_RESOURCES、输入归档及全新空输出目录；脚本拒绝非空输出，不覆盖老数据。所有源码无临时路径依赖。
在下方归档目录运行。以下 `input/` 表示放入该目录的本轮输入，`new-recovered/` 为新输出目录；若输入在别处，请传入实际路径。也可以在同一目录用 `recover-and-verify.sh INPUT_ARCD REFERENCE_MP4 BAMS_ROOT NEW_OUTPUT_DIRECTORY` 执行完整序列。
```sh
cd workbench/arachne-course/animation_archive
export ARACHNE_RESOURCES=/path/to/official/resources
NODE="$ARACHNE_RESOURCES/runtime/node/bin/node"
"$NODE" recover.mjs input/original-animation.arcd ./new-recovered
python extract-archive.py input/original-animation.arcd ./new-recovered
"$NODE" matrix-recovery.mjs ./new-recovered
python prove-and-project.py input/original-animation.arcd input/reference-original.mp4 /path/to/BAMS ./new-recovered
"$NODE" native-video-track-test.mjs ./new-recovered
python negative-evidence.py input/original-animation.arcd input/reference-original.mp4 /path/to/BAMS ./new-recovered
```
归档复开、native矩阵和新片仅需原ARCD与官方runtime；REFERENCE_MP4只供独立全帧回归对照，不是恢复或渲染必要输入。此完整序列已在全新 `portable-recovered/` 目录真实执行（原生实际渲染、恢复矩阵、全帧像素及碰撞检查、真实浏览器消费）。提供现有BAMS投影的逐字镜像仅方便离线复现；在BAMS项目内直接传入仓库根目录代替consumer，无需复制该模块。两个实际篡改负控验证关键帧篡改和轴心漂移都拒绝并不输出任何误导cue。
独立几何检查器仅支持本眼镜验证的root级rigid对象、紧密打包、非sparse/非normalized位置/索引访问器；不支持或越界GLB输入显式拒绝，不是通用GLB解析器。
所有核心证据在 portable-recovered/archive-recovery-proof.json、native-webvtt-browser-proof.json、negative-evidence-proof.json、native-rerender.json。实际运行的原始CLI回执会保留当时执行路径，只用于证据，并非源码依赖。
