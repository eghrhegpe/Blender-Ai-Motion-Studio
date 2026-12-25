# N28 · 原生水手领上衣

Arachne 0.4.0 原生独立服饰作品。39 次真实事务、16 个可编辑网格部件、3744 三角面；视频由最终 ARCD 的原生前缀恢复，并逐状态与作者保存的 GLB 字节比对，不是原始键鼠录屏，也不是 Blender GUI 快捷键跟练。此次仅独立静态服装资产，不宣称角色穿戴、布料模拟或绑定通过。

- `n28-native-sailor_build.py`：与成片绑定的源码原始字节。
- `create_sailor.py`：同一源码，保留实际执行时文件名以记录真实调用栈。
- `native_studio.py`、`native_rows.mjs`、`face_rows.mjs`：原生 CLI 与顶点/面行辅助。
- `events.json`、`timeline.json`、`n28-native-sailor.json`：真实事务、拍摄点与课程绑定。

复现需要官方 Arachne 0.4.0 Linux resources，在仓库根目录运行，输出目录必须不存在：

```bash
python courses/n28-native-sailor/create_sailor.py --runtime /path/to/arachne/resources --out /path/to/new-output
```

原始源码 SHA-256：`83a5583df0f19180813a0ff017c40fea3f18a4839648545fef75d5fee1cbb107`，原生 ARCD SHA-256：`8fd154e3b8a7f7ff20b600c42b8382a4f3cb84fcf2e7bf769f992f4d77f26b5e`，影片 SHA-256：`e5b0f0829a66a6c2037d7b123d548da9d4491baeafc74a74dce600912737b179`。运行会生成新项目；历史影片与原始事件不应由新运行覆盖。
