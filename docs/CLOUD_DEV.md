# 云端开发环境（Linux 云主机）交接

[项目首页](../README.md) · [架构边界](ARCHITECTURE.md) · [课程节奏](COURSE-PACING.md) · [性能显微镜](PERFORMANCE.md) · [拓扑原语交接](TOPOLOGY_OPS_HANDOFF.md) · [云主机交接](CLOUD_DEV.md) · [素材出处](SOURCES.md) · [课程工作流](../.agents/skills/motion-studio-course/SKILL.md)

> 这是某台特定 Linux 云主机的交接快照（固定路径、密钥指纹与已装版本会随环境变化）。换机或环境变动时，依赖与复现要求以 [README](../README.md) 和 [贡献指南](../.github/CONTRIBUTING.md) 为准。

这份文档写给明天什么都不记得的人：照做就能把仓库拉起来、跑构建、跑测试并推回 GitHub。

## 1. 仓库固定位置

| 项 | 值 |
| --- | --- |
| 工作目录 | `/home/user/motion-studio`（全机唯一正式副本；不要再放在 `~/Doubao/chats/<会话>/` 里） |
| 远程 | `origin = git@github-motion-studio:eghrhegpe/Blender-Ai-Motion-Studio.git` |
| 主分支 | `master`（所有改动合入后推到 `origin/master`） |
| 本地提交身份 | `doubao-agent <agent@local>`（repo 级 `git config`，不动全局） |

### SSH 部署密钥

云主机专用密钥已生成，不与其他仓库共用：

- 私钥：`~/.ssh/id_ed25519_motion-studio`（公钥同目录 `.pub`，指纹 `SHA256:TAXlQuNlUQwMTdGffTlMGjBmWGjA4J2vboJCbfKWbxs`）
- `~/.ssh/config` 别名：

  ```
  Host github-motion-studio
    HostName github.com
    User git
    IdentityFile ~/.ssh/id_ed25519_motion-studio
    IdentitiesOnly yes
  ```

- GitHub 上对应 *Deploy keys*：Title `远端开发`，已勾选 **Allow write access**（不勾只能拉不能推）。
- 自检：

  ```sh
  ssh -T git@github-motion-studio
  # Hi eghrhegpe/Blender-Ai-Motion-Studio! You've successfully authenticated, ...
  git -C /home/user/motion-studio push --dry-run origin HEAD:master
  ```

### 换机 / 重装时复现

```sh
# 1) 生成密钥并把 .pub 贴到 GitHub → Settings → Deploy keys → Add new（勾 Allow write access）
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_motion-studio -N "" -C "motion-studio-cloud-vm"
cat >> ~/.ssh/config <<'EOF'

Host github-motion-studio
  HostName github.com
  User git
  IdentityFile ~/.ssh/id_ed25519_motion-studio
  IdentitiesOnly yes
EOF
chmod 600 ~/.ssh/config

# 2) 克隆到固定位置
git clone git@github-motion-studio:eghrhegpe/Blender-Ai-Motion-Studio.git /home/user/motion-studio
cd /home/user/motion-studio
git config user.name doubao-agent && git config user.email agent@local

# 3) 安装 Python 依赖（pip >= 25.1 才支持 --group；本机 pip 26.3.1）
python3 -m pip install --user --group runtime --group dev
# 或：python3 -m pip install --user Pillow==13.0.0 moderngl==5.13.0 numpy==2.5.4 playwright==1.66.1

# 4) Blender：解压到 ~/blender-5.2.5-linux-x64 并建软链 ~/bin/blender（toolchain 会自动发现）
```

## 2. 这台云主机已装好的工具

| 工具 | 位置 / 版本 | 备注 |
| --- | --- | --- |
| Python | `/opt/python3.12/bin/python3`（3.12.11） | 依赖装在 `~/.local/lib/python3.12/site-packages`；`pyproject` 已放宽为 `>=3.12` |
| Blender | `~/bin/blender` → `~/blender-5.2.5-linux-x64/blender`（5.2.5 LTS） | 不在 PATH 里，靠 `engine/toolchain.py` 的 `~/bin/blender` 候选自动发现 |
| ffmpeg / ffprobe | `/usr/bin/ffmpeg` 4.4.2 | 能编码 GIF / libwebp_anim / libx264+aac；**不能解码动画 WebP**（见风险） |
| Chromium | `/usr/local/bin/chromium`（146.0.7680.31） | Playwright 用 `executable_path` 启动系统浏览器，无需 `playwright install` |
| 中文字体 | `/usr/share/fonts/opentype/noto/NotoSansCJK-{Regular,Bold}.ttc` | 自动选 `Noto Sans CJK SC`（faces 索引 2） |
| 图形栈 | Xvfb `DISPLAY=:99`，Mesa llvmpipe（OpenGL 4.5） | 纯 CPU 软件渲染；`MOTION_STUDIO_GL_BACKEND=egl` 也可用 |

## 3. 最常用的命令

```sh
cd /home/user/motion-studio

# 看一节课的封面/关键帧（不渲染成片，最快）
python3 studio.py preview cup

# 完整构建 + 打包离线包（以两步合成课为例见 run_tests.py；正式课见 courses/，如 cup/chair/bow）
python3 studio.py build cup
python3 studio.py pack cup --version V1

# 跨平台测试入口（默认档约数分钟，随套件增长变化，以本机日志为准；加 --browser 追加两步合成课构建与浏览器冒烟）
python3 run_tests.py
python3 run_tests.py --browser   # 追加：两步合成课构建 + 真实浏览器键盘/回放冒烟
python3 run_tests.py --full      # 追加：tests/test_lessons.py 完整构建 cup/chair/desk/bow（软件渲染很慢）

# 单独跑某个测试
python3 tests/test_edits.py
python3 tests/test_native_replay.py
python3 tests/test_bow_intent.py
python3 tests/test_course.py
python3 tests/test_share.py
python3 -m unittest tests.test_publish tests.test_publish_crash tests.test_course_library tests.test_toolchain
```

## 4. 环境变量（都可选）

| 变量 | 作用 | 未设置时 |
| --- | --- | --- |
| `MOTION_STUDIO_BLENDER` | 指定 Blender 可执行文件/命令 | 依次查 PATH、`~/bin/blender`、`~/opt/blender-*/blender`、`~/blender-*/blender`、`/usr/local/bin/blender`、`/snap/bin/blender`（Windows/macOS 各有对应默认） |
| `MOTION_STUDIO_BROWSER` | Playwright 用的浏览器：channel 名（`msedge`/`chrome`/`chromium`）、可执行文件路径或命令 | Windows→Edge channel；Linux/macOS→系统 chromium/chrome/edge；都没有→Playwright 自带浏览器 |
| `MOTION_STUDIO_FONT` / `MOTION_STUDIO_FONT_BOLD` | 指定常规/粗体中文字体文件 | Windows→微软雅黑；Linux→Noto Sans CJK SC；macOS→苹方/冬青黑体 |
| `MOTION_STUDIO_FONT_INDEX` | `.ttc` 合集里的字面索引（对所有模式生效） | 自动挑简体中文（SC）字面 |
| `MOTION_STUDIO_GL_BACKEND` | 强制 moderngl 后端（如 `egl`） | 默认后端；POSIX 上失败会自动尝试 `egl` |

## 5. 本次跨平台改造改了什么

- `engine/toolchain.py`（新）：Blender / 浏览器跨平台发现，Windows/macOS/Linux 统一入口。
- `engine/typeface.py`：按平台自动找中文字体、`.ttc` 自动选 SC 字面；找不到时给出可操作的报错（列出环境变量）。
- `engine/gpu.py`：默认 GL 后端失败时在 POSIX 上回退 EGL，双失败给出明确提示。
- `studio.py` 与 `test_course/test_edits/test_lessons/test_native_replay/test_bow_intent/test_bow_transfer.py`：删掉硬编码的 `C:/Program Files/.../blender.exe` 与 `shutil.which("blender")` 单一路径。
- `test_focus/test_practice/test_transfer/test_viewer_keyboard/test_lessons.py`：统一走 `launch_browser()`，不再硬编码 `channel="msedge"`；`tests/test_lessons.py` 新增 `--browser`（`--edge` 保留为别名）。
- `tests/test_lessons.py`：点 `#backFrame` 后先 `blur()` 再按 `ArrowRight`，修掉按钮保持焦点导致全局逐帧快捷键不响应的测试缺陷。
- `tests/test_share.py`：动画 WebP 改用 Pillow 解码校验（并允许 libwebp_anim 合并相同帧），兼容 ffmpeg 4.x。
- `run_tests.py`（新）：跨平台测试入口（默认 / `--browser` / `--full` 三档）。
- 上游 `2e49858` 引入、随后由上游 `8b16ee5` 修复的两处回归（云主机回归测试发现并回报）：`engine/check.py` 步骤级校验入口漏了 `VERT`/`EDGE`（verts/edges expect 永不触发）；`tests/test_edits.py` 对 `EXIT` 带 expect 的报错文案断言过期。本轮同步把 `tests/test_native_replay.py` 中 skirt 的期望步数更新为重建后的 76 步。
- `pyproject.toml` / `README.md`：Python 版本与跨平台说明更新。

## 6. 在云主机实测通过的用例（Linux Chromium 146 + Blender 5.2.5 + llvmpipe）

| 测试 | 覆盖 | 云主机耗时 |
| --- | --- | --- |
| `unittest tests.test_publish tests.test_publish_crash tests.test_course_library tests.test_toolchain` | 发布回滚/崩溃恢复、课程库索引、工具链发现 | 约 8.5 s（22 个用例） |
| `tests/test_edits.py` | 预览全链路（Blender 导出 + 几何检查 + 字体渲染） | 约 37–72 s（上游新增断言后实测 72 s） |
| `tests/test_native_replay.py` | cup 21 步 / skirt 76 步独立重放与原导出一致 | 约 47 s |
| `tests/test_bow_intent.py` | 蝴蝶结 10 步正/负例 + 选点证据 | 约 22 s |
| `tests/test_bow_transfer.py` | 蝴蝶结迁移基准 20 组 / 60 次试验评分 | 约 7 s |
| `tests/test_course.py` | 两步合成课 build/preview/pack、锁、失败保留、独立解包回放 | 约 54 s |
| `tests/test_share.py` | 单步/合并 GIF/WebP/1080×1920 竖屏、pack、`--only` | 约 145–150 s |
| 浏览器冒烟（`run_tests.py --browser`） | 合成课 build（33 s）+ `tests/test_viewer_keyboard.py`（2 s）+ `test_lessons.playback`（17 s） | 约 52 s |

## 7. 尚未在云主机验证 / 已知风险

- **Windows 侧未回归**：本次只改了发现逻辑的跨平台分支，Windows 仍走 `msedge` channel、微软雅黑与 `C:/Program Files/...` 兜底；回到 Windows 请跑一遍 `python run_tests.py --browser`。
- **成片文字不会跨平台逐像素一致**：Linux 用 Noto Sans CJK SC，Windows 用微软雅黑，字宽/字形略异。需要一致成片时，把同一份字体文件通过 `MOTION_STUDIO_FONT` / `MOTION_STUDIO_FONT_BOLD` 指给两边。构建回执只校验课程与引擎哈希，不校验字体文件。
- **动画 WebP 校验**：云主机 ffmpeg 4.4 不能解码动画 WebP，`tests/test_share.py` 已改用 Pillow；如果后续需要 ffmpeg 侧回读，需要升级 ffmpeg ≥ 5。
- **依赖 desk 成品的浏览器测试**：`tests/test_focus.py`、`tests/test_transfer.py` 写死了 `build/desk/output/desk/index.html` 的特定帧（如 23/24/60/61/63/10374/10386…）；`tests/test_practice.py` 只检查连续播放默认值、三种节奏与偏好持久化；`tests/test_sync.py` 需要 `build/desk/desk.json`。云主机用 llvmpipe 构建 desk（64 步）耗时较长，本次未跑；可在 Windows 本地跑，或在云主机后台先 `python3 studio.py build desk` 再跑。
- **已修复：`tests/test_native_replay.py` 的 skirt 偶发漂移**：根因是 Blender 5.2 的 `bmesh.ops.subdivide_edges(use_grid_fill=True)` 在进程间（内存布局不同）让第 12 步 CUT 的 7/96 个新顶点差 1 ULP（约 1.5e-8），经 SUBSURF(level 2)+SOLIDIFY 求值后传到快照 58，其中 y 恰好落在 5 位小数的 `-0.068755` 平局线上，旧签名 `round(x, 5)` 的精确比较于是偶发翻成 `-0.06875`/`-0.06876` 而报 `('skirt same-version', 59)`。已将签名改为保留原始坐标、每轴 5e-6 m 容差的多重集匹配（`tests/test_native_replay.py`，补 `tests/test_native_signature.py` 单测），选区与材质计数仍精确比较；导出与 native replay 本身无需修改。
- **`tests/test_lessons.py --full`**：四门正式课全量构建（cup/chair/desk/bow）在软件渲染下很慢；本次记录见最终交付说明，若未跑完不要当作已验证。
