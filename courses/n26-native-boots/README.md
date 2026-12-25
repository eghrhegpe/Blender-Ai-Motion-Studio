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
