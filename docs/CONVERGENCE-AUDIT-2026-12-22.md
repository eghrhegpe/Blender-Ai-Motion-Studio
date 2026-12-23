# 收敛审计交接：引擎分层门禁 + 工作树盘点（2026-12-22）

[项目首页](../README.md) · [架构边界](ARCHITECTURE.md) · [文档索引](INDEX.md) · [贡献指南](../.github/CONTRIBUTING.md)

> **变更交接快照（2026-12-22）**：记录“项目良性度评估”之后落地的两个只读审计工具、对应门禁测试与架构文档行数校正。当前稳定边界仍以 [ARCHITECTURE.md](ARCHITECTURE.md) 为准。

## 为什么有这一轮

2026-12-22 晚间对主仓做了一次只读体检，结论是：代码与测试安全网健康（`run_tests.py --fast` 891 tests OK / 约 143s），但三处开始进入决策临界点——`engine/` 混放研究原型、worktree/分支数量失控、`ARCHITECTURE.md` 行数表过期。本轮只做**可自动复现的门禁与盘点**，不做任何破坏性清理。

## 改动清单

| 文件 | 作用 |
| --- | --- |
| `tools/engine_layers_audit.py` | 从 `studio.py` + 子进程阶段脚本（`export.py`、`layout_preflight.py`、`call(...)` 字面量）计算 `engine/` 静态导入闭包，分 runtime / tooling / test_only，并单列 `zero_rule_*` 研究原型。`--check` 时门禁不通过返回 1，`--json-out` 可落盘 |
| `tests/test_engine_layering.py` | 6 条单测：runtime 不得导入 `zero_rule_*`；`studio.py` 引用的每个阶段脚本必须存在且在 runtime 闭包内；`from engine import x` 写法能解析（`scripts/`/`tools/` 都用这种写法）；合成仓库能检出越界与缺失阶段；CLI `--check` 在仓库上通过 |
| `tools/worktree_audit.py` | 只读盘点 git worktree 与本地分支：按 `git cherry <base>` 分成 active / merged / absorbed，`git status` 查脏工作树；只打印清理建议（`--print-commands`）与 JSON（`--json-out`），**从不执行删除**。作用域查询并发执行（主仓 207s → 55s） |
| `tests/test_worktree_audit.py` | 3 条单测：在临时 git 仓库构造 active / merged / absorbed 三种分支 + 一个干净 worktree + 一个脏 worktree，校验分类与安全规则（不删主工作树、不删脏工作树、不删 active 分支、不删 base） |
| `docs/ARCHITECTURE.md` | 几何内核行数表按 2026-12-22 实测校正（合计 3,450 → 4,080 行）；新增“引擎分层审计”治理条目与门禁说明 |

## 实测读数（提交前主仓，base=origin/master）

`engine/` 共 67 模块 / 18,658 行：

| 层 | 模块 | 行数 | 占比 | 说明 |
| --- | ---: | ---: | ---: | --- |
| runtime | 41 | 9,517 | 51.0% | `studio.py build/preview/pack` 可达 |
| tooling | 21 | 7,967 | 42.7% | 仅被 `scripts/`、`tools/` 引用（含几何内核、`viewer_split`） |
| test_only | 5 | 1,174 | 6.3% | `contract_ledger`、`geometry_clearance`、`teaching_numbers`、`vessel_evidence_core`、`vessel_probe` |
| research（`zero_rule_*`，已含在 tooling） | 13 | 4,217 | 22.6% | 21 轮影子实验，未接入正式判定；runtime 导入数为 0 |

> 口径更正：上一轮口头评估把“不在 runtime 闭包”的 49% 都算作“非生产代码”，偏严格。真实情况是其中 21 个模块（几何内核等）由质量门禁/静态站脚本消费，只有 `zero_rule_*` 的 13 个模块是研究原型。分层审计以本表为准。

工作树/分支盘点（同一快照，`python3 tools/worktree_audit.py`）：

- worktree 56 个（55 个在主仓外，4 个有未提交改动）。
- 本地分支 77 个：active 12、merged 58、absorbed 7（4 个在工作树里被签出而同时属于上面类别）。
- 可安全清理建议：立即移除 41 个干净且已合入/已被吸收的 worktree，立即删 19 个分支；另有 41 个分支在对应 worktree 移除后可删；跳过 7 项（3 个脏 worktree + 其分支、1 个当前分支）。
- 12 条 active（含未进 base 的提交，删前须逐条裁决）：`backup/goblet-closure`(+1)、`backup/ia-before-rebase`(+2)、`backup/site-actions-pre-rebase`(+1)、`backup/split-plan-f7f6f03`(+1)、`ci-artifacts`(+1)、`course-lamp`(+2)、`course-lamp-del`(+5)、`course-tshirt`(+1)、`engine-primitives-hardening`(+1)、`goblet-hardening-a`(+1)、`goblet-hardening-b`(+2)、`goblet-hardening-c`(+3)。

## 怎么复现（明天从零上手）

```sh
cd /home/user/motion-studio

# 1) 引擎分层：看读数；门禁失败时退出码非 0
python3 tools/engine_layers_audit.py
python3 tools/engine_layers_audit.py --check --json-out /tmp/engine-layers.json

# 2) 工作树与分支盘点（只读；--print-commands 只打印，不执行）
python3 tools/worktree_audit.py
python3 tools/worktree_audit.py --print-commands --json-out /tmp/worktree-audit.json

# 3) 本轮新增测试
python3 -m unittest tests.test_engine_layering tests.test_worktree_audit -v

# 4) 全量快测（约 2.5 分钟）
python3 run_tests.py --fast
```

清理建议命令的用法：先人工确认，再在“没有其他会话正在用该 worktree”时执行 `git worktree remove '<path>'`，然后 `git branch -D <branch>`。本工具不提供 `--apply`，避免误删其他会话的在飞工作。

## 未解决风险（本轮没做的）

- **未执行任何清理**：盘点时多个 worktree 有未提交修改，且主仓同时被其他会话推送（本轮检查期间 `origin/master` 从 `44c5778` 走到 `87da2b9`）。清理前需确认无并发会话。
- **`zero_rule_*` 仍留在 `engine/`**：本轮只立了“runtime 不得导入研究原型”的隔离门禁，没有搬家。是否迁到独立子包/归档，仍需路线决策。
- **两条研究线（zero-rule 21 轮、semantic inset 6 轮）没有 go/no-go 结论**：工具只量化，不替决策。
- **老 5 门正式课（bow/cup/goblet/skirt/nightstand）拓扑契约仍为 0**：本轮未回填课程 JSON。
- **`docs/media` 19MB 证据仍在 git**：未迁 LFS / Release 附件。
- 分层口径依赖 `studio.py` 里的阶段入口字面量：新增阶段若既不是 `call(..., "name")` 也不在 `SUBPROCESS_STAGES`，门禁不会感知；新增子进程阶段时请同步 `tools/engine_layers_audit.py` 顶部常量（有测试兜底 `export`/`layout_preflight` 两个字面量必须仍在 `studio.py`）。

## 清理结果（2026-12-23 收口）

> 只清理 **2026-12-22 18:00 前**收尾的老一批；12-22 晚间的 R7/R8 实验线（`exp/r7-*`、`exp/r8-converge`）与 12-23 的 body / sock / 角色分支、主工作树一律未动。

**裁决结论（上节 12 条 active）**：全部已被主分支的后续实现取代或本就是 rebase 前备份，先存档再删除——分支头打 `archive/2026-12-22/<分支名>` 标签并推送到 origin，审计时可用 `git branch <name> archive/2026-12-22/<name>` 完整找回。

| 分支 | 裁决依据 |
| --- | --- |
| `backup/goblet-closure`、`backup/ia-before-rebase`、`backup/site-actions-pre-rebase`、`backup/split-plan-f7f6f03` | rebase 前备份，后继已合入 master |
| `ci-artifacts` | 孤儿提交，提交信息自标 “not merged to master” 的 CI 传输引导 |
| `course-lamp`（+2） | `courses/lamp/` 已在 master 重写并转为 formal |
| `course-lamp-del`（+5） | 隔离验证，报告自述“不是正式课程分支”；主分支无 `courses/lamp-del/` |
| `course-tshirt`（+1） | 计划 A 草稿，已由 `tshirt-b/b2/c/d`（d 为 formal）取代 |
| `engine-primitives-hardening`（+1） | 压测已迁入 `tests/test_primitives_stress.py` 并随主分支演进 |
| `goblet-hardening-a/b/c`（+1/+2/+3） | 已由主分支 `vessel_evidence.py` / `test_goblet_mutations.py` 等后续收敛取代 |

**实测变更**

- 移除 37 个老工作树（`/home/user/motion-studio-*` 中 12-22 18:00 前提交且干净者）+ `git worktree prune` 清掉 8 个 /tmp 失效注册：worktree 71 → 25。
- 删除 59 条老本地分支（上述 12 条 + 47 条已合并/已吸收）；本地分支 100 → 40。
- 删除 4 条旧远端分支（`ci-artifacts`、`course-lamp`、`course-lamp-del`、`course-tshirt`）；远端非 master 分支剩 6 条（`exp/r7-codec`、4 条 12-22 白天的 `experiment/*`、12-22 深夜的 `feat/body-gt-probe`）。
- 2 条 stash 先导出补丁（`cleanup-archive/stash-*.patch`，在发起会话的工作区）并打 `archive/2026-12-22/stash-01-course-design-polish`、`archive/2026-12-22/stash-02-split-plan` 标签，再 drop。
- 归档标签共 61 个：`git tag -l 'archive/2026-12-22/*'`。

**未动（留给对应会话）**：`exp/r7-*`、`exp/r8-converge`（另一会话的 worktree）、12-22 晚间与 12-23 的 body / sock / 角色 / 密度等分支与工作树、主工作树 `/home/user/motion-studio`。上节“未执行任何清理”的表述为 12-22 当晚快照，以本节为准。