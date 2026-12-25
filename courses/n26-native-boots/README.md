# N26 COCOA LACE · 可可系带短靴

这是一件 Arachne 0.4.0 原生独立服饰作品。51 次实际事务、50 个可编辑网格部件；视频是最终 ARCD 的原生前缀重放，逐步与作者保存的状态比对，不是原始键鼠录屏，也不是 Blender 快捷键跟练。两只鞋用同一个中性鞋楦平移，未经角色穿戴验证。

- `n26-native-boots_build.py`：与成片绑定的源码原始字节。
- `create_boots.py`：同一源码（SHA-256 完全一致），保留真实执行时的文件名以便作者脚本记录调用栈。
- `native_studio.py`、`native_rows.mjs`：原生 CLI 和逻辑顶点行辅助。
- `events.json`、`timeline.json`、`n26-native-boots.json`：真实事务、采样帧和课程绑定。

复现需要官方 Arachne 0.4.0 Linux resources（`workspace/workbench/console/arachne`、`runtime/node/bin/node`、`runtime/browser/chrome-headless-shell`）。在仓库根目录运行，输出目录必须不存在：

```bash
python courses/n26-native-boots/create_boots.py --runtime /path/to/arachne/resources --out /path/to/new-output
```

原始源码 SHA-256：`804cd40139f313e14929a5f1a2d31a420a541a7f93f271cc0b4bf95ae5c64e62`。影片 SHA-256：`44a2f7e07aea46dea5f8f100d41aedbc1e59523d28e07de259134412ed7ddf45`。运行结果将生成新项目；历史影片及已保存的原始事件不应由新运行覆盖。

## 同一时间轴的原生操作教学版（V8）

`lesson-geometry.mp4` 是同一份原生透明图片和经验证的几何状态的教学呈现，不是新建模或新的 GUI 录屏。复用 [Arachne 固定 V8 源](https://github.com/eghrhegpe/arachne/blob/853a9a6f6cd2e38b01aee0f79e3d8037efdcc359/workbench/console/scripts/lesson/lesson-visuals.mjs)（Git blob `590ad52aaef95db5e66cc5150ce9d190803174a6`）。原始影片保留，可在播放器切回。51 个事务、765 帧、24fps、31.875 秒均与原始时间轴同一对应；102 个实际解码的首/中帧样本最大平均 RGB8 误差 2.2765（门限 8），不是事后按时间猜配。实际几何深度与原生 alpha 像素确认 51 个操作对象、8 个复制源锚点。首两帧是明确标出的同源像素取景 ×2.4，未增加几何细节；成品图独立于时间轴。未核验 GUI 的步骤不显示键帽。

复现需要原始 N26 已交付的 `Replay-Evidence.zip`（原生 RGBA 与报告）、`Source.zip`（authoring 请求/回执）、`Checkpoints.zip`（GLB）和原始 `.arcd`。它们不是由当前网页凭空推导；新渲染也不能冒充这些历史证据。依赖 Python NumPy/Pillow、Node sharp、FFmpeg/FFprobe，输出目录须全新：

```bash
python scripts/arachne_transaction_visual.py --course courses/n26-native-boots/n26-native-boots.json \
  --replay /path/to/replay-evidence --author /path/to/source/run/authoring \
  --checkpoints /path/to/checkpoints/run/checkpoints --archive /path/to/original.arcd \
  --out /new/output/plan.json
node scripts/arachne_transaction_visual.mjs --plan /new/output/plan.json \
  --v8-file /path/to/pinned/lesson-visuals.mjs --out /new/presentation
```

[实际呈现验收报告](../../docs/media/evidence/n26-transaction-v8-presentation.json)；教学版 SHA-256 `d7a589153e16e0e3217ac72bf24c8f6a14b6f2eb6380cc9738e3912bd7b52df6`，506008 字节。最后批量复制的两条标注较近，有待优化；该版不声称已经验证 GUI 手工复现。
