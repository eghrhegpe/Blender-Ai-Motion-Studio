# 安全策略 / Security

发现安全问题？先谢谢你，也请先别公开。

## 怎么报

用仓库的 **Security → Report a vulnerability**（私密漏洞报告）最方便；如果找不到这个入口，就在 GitHub 上联系维护者 [@eghrhegpe](https://github.com/eghrhegpe)。别开公开 Issue 或在社交平台发细节。

顺手带上这些会很有帮助：

- 受影响的提交号/版本、系统和运行环境；
- 怎么复现：步骤、最小课程 JSON / 命令或 PoC；
- 会造成什么影响（任意代码执行、路径穿越、覆盖文件、拒绝服务、信息泄露……）；
- 如果你有缓解或修复思路，也欢迎。

这是个人维护的小项目：我会尽量快点回，但没有固定响应时限，也没有漏洞赏金。修复发布前，我们商量好再公开细节。

## 哪些算

项目在本地跑 Python 并调用 Blender、FFmpeg，生成的跟练页是本地静态页面。这些方向的问题都欢迎：

- 课程 JSON、引擎输入或打包/解压导致的路径穿越、任意文件读写或覆盖；
- `engine/`、`studio.py`、`scripts/course_library.py` 和生成脚本里的命令注入、代码注入、不安全反序列化；
- 离线包、跟练页或查看器的内容安全（多余的外部请求、XSS 等）；
- `pack` / `preview` / `build` 发布与恢复过程中的权限、临时文件或竞态问题。

这些一般不算：

- 需要对方已经能改你的课程 JSON、引擎源码或本机 Blender/FFmpeg 的问题——这些文件本来就会被当代码执行，只跑可信来源的课程和脚本就好；
- Blender、FFmpeg、浏览器或操作系统自身的漏洞，麻烦报给对应上游；
- 课程内容、建模结果或画面不对，当普通 Issue 提就行。

## 日常使用提醒

- 只跑来源可信的课程和生成的 `replay.py`，它们会以你的用户权限驱动 Blender；
- 别把私人路径、Token 或未公开素材写进课程、构建产物或提交记录；
- 对外分发尽量用 `python studio.py pack <id> --version ...` 生成离线包，并保留完整性回执。

---

## English

Found a security issue? Thanks for checking — please don't post it publicly yet.

**How to report.** Use the repository's **Security → Report a vulnerability** (private advisory). If that isn't available, contact [@eghrhegpe](https://github.com/eghrhegpe) privately on GitHub. Please avoid public issues or social media for details.

Helpful details: affected commit/version and OS, steps or a minimal course JSON/command/PoC to reproduce, impact (RCE, path traversal, file overwrite, DoS, info leak…), and any mitigation ideas.

This is a one-person project: I'll reply as soon as I reasonably can, but there's no fixed SLA and no bug bounty. We'll agree on disclosure timing before publishing.

**In scope:** path traversal or arbitrary file read/write through course JSON, engine inputs or packing/unpacking; command/code injection or unsafe deserialization in `engine/`, `studio.py`, `scripts/course_library.py` or generated scripts; content security of the offline viewer (unwanted external requests, XSS); permission, temp-file or race issues in `pack`/`preview`/`build` publishing and recovery.

**Usually out of scope:** issues that require an attacker to already edit course JSON, engine source or your local Blender/FFmpeg (those files are executable by nature — only run trusted courses and scripts); upstream bugs in Blender, FFmpeg, browsers or the OS; course accuracy or visual bugs (normal issues are fine).

**Everyday tips:** only run trusted courses and generated `replay.py`; keep private paths, tokens and unreleased assets out of courses and artifacts; prefer `python studio.py pack <id> --version ...` for distribution and keep the receipt.