# 门禁性能优化专项（A/B/C + 全上实测）

日期：2026-12-23  
最终实现提交：`2e2c56c29773cf7a6c7e0bd53ef04b2aff079774`（`Add content-addressed gate cache and parallel suite execution`）  
冷门禁/148 模块实验测量提交：`36a177c`（变基前基线 `fde6c15`）；变基到上游 `d0f8d63` 后已复测增量门禁与 fast gate。  
机器：4 CPU / 8 GB RAM Linux 云主机；Python 3.12.11；Blender 5.2.5 LTS；psutil 7.2.2。  
计时口径：`resource.getrusage(RUSAGE_CHILDREN)` 统计 wall/CPU，psutil 0.1 s 采样进程树统计峰值 RSS 与 Blender 启动次数。

## 一、结论先行

| 目标 | 目标值 | 实测（最终提交） | 结果 |
|---|---|---|---|
| Fast gate 冷跑（4 worker，无缓存） | 30 s | 最终树(150 模块) **45.13 s**；变基前(148 模块) 38.43 s | 未达到 30 s，但已大幅下降 |
| Fast gate 热缓存 | — | **3.52 s**（最终树 150/150 模块命中） | 远超目标 |
| 单测单文件改动（热缓存） | 10–60 s | **4.53 s**（147/148 命中，仅 1 模块重跑 0.7 s） | 达到 |
| 完整冷启动门禁（4 worker，冷缓存） | 4 min | **547.73 s = 9.13 min**（历史 15–16 min，约 1.6–1.8×；变基前测量） | 未达到 4 min |
| 完整门禁热缓存 | — | **5.99 s**（40/40 套件、unit 148/148 模块全命中；变基前） | 远超目标 |
| 测试覆盖 | 不减少 | 40 套件 / 150 unit 模块（变基后），全部 PASS；`clean_commit_evidence=true` | 达标 |
| 错误缓存命中 | 0 | 缓存契约测试覆盖源码/课程/文档/环境/Blender 版本失效、损坏/错配拒绝、失败不缓存 | 达标 |
| 并行状态污染 | 0 | 4/8 worker 重复子集、完整门禁全部结果一致；无临时目录冲突 | 达标 |
| 新增治理工具 | 尽量为 0 | 0 个新 CLI/门禁平台；仅新增 `tests/runner/cache.py` 与 `tests/test_gate_perf.py`，入口仍是 `run_tests.py` | 达标 |

**核心判断：A+B 已经把热缓存日常反馈压到 3–6 秒、把冷 fast gate 压到 38 秒；冷完整门禁只从 15–16 分钟降到 9.1 分钟，瓶颈不是测试调度，而是 269 次独立 Blender 启动（中位 2.98 s/次）。C 的通用进程复用/中间产物复用风险高，本轮只量化评估，不写入引擎。**

## 二、改动清单

1. `run_tests.py`
   - 新增 `--jobs N|auto`：默认 `auto = min(4, CPU 数)`；`--no-cache` 关闭内容寻址缓存。
   - 独立顶层套件并行：仅在 `--keep-going` 且无 browser smoke 时启用，避免改变默认 fail-fast 顺序语义；并行子进程输出捕获后按套件完整打印，避免日志交错。
   - unit suite 模块分片并行：真实 `run()` 内把一个 `unittest` 命令按模块 round-robin 分成最多 `jobs` 个子进程；顶层套件并行时自动把 unit 内部降为 1 个分片，避免 4 个顶层 worker × 4 个 unit chunk 的嵌套超订。
   - unit 套件按**模块**做内容寻址缓存：命中模块不启动子进程，miss 模块才进入分片并行；单个测试文件改动只重跑该模块。
   - 其他套件（Blender/audit/site）按**整套件**做内容寻址缓存。
   - 缓存写入延迟到整轮结束并确认源码未变化（`inputs_stable` / `source_matches`）后原子落盘；失败或 advisory 不写缓存。
   - 证据 JSON 增加顶层 `cache` 统计与逐套件/逐 unit 模块的 `cache` 字段：`status/key/stored_at/stored_source_identity/dependencies_count` 等。
2. `tests/runner/cache.py`（新模块）
   - 内容寻址键：`schema + label + command + 依赖文件 SHA256 + 环境签名`。
   - 依赖闭包：测试文件及递归本地 import 闭包、全部 `engine/`/`scripts/`/`tests/runner/`、`studio.py`/`run_tests.py`；引用的课程目录（支持 `courses/<id>`、裸课程 id、通用 `courses/manifest.json`/`course_catalog` 回退全课程）；测试源码/闭包中出现 `docs/`/`tools/`/`workbench/`/`perf/` 时纳入对应目录；`site.json`、根 `AGENTS.md`/`README.md` 等按引用纳入；`test_docs`/`docs_index` 纳入全部 `.md` 与 `docs/`。
   - 环境签名只纳入结果相关配置：Python 版本/实现/platform、`PATH`/`PYTHONPATH`/`PYTHONHASHSEED`/`LANG`/`TZ` 等白名单、`MOTION_STUDIO_*`/`BLENDER*`/`BROWSER*`/`PLAYWRIGHT*`/`PUPPETEER*` 前缀；排除会话 token、回调 trace、shell 簿记与缓存目录本身，避免每次运行 0 命中。
   - Blender 版本/可执行文件只在 Blender 套件键中绑定；纯 Python 套件固定 `blender=None, version=not-probed`，因此 `--fast` 与完整门禁的 unit 键一致。
   - 字典查询严格校验 `schema/key/label/command/status=pass`；损坏 JSON、错配、失败状态一律 miss；文件不可读返回 `key=None` 保守重跑。
   - 原子写（temp + `os.replace`）；缓存默认根目录 `$XDG_CACHE_HOME` 或 `~/.cache/motion-studio/test-gate`，可用 `MOTION_STUDIO_TEST_CACHE_DIR` 覆盖，`MOTION_STUDIO_TEST_CACHE=0` 可整体关闭。
3. `tests/test_gate_perf.py`（新 unit 测试）
   - 内容键绑定源码/引擎/引用课程/文档/环境/Blender 版本；无关秘密与无关文件不污染键。
   - lookup 精确校验、损坏/错配拒绝。
   - 命中不执行子进程、失败不缓存、源码改动失效。
   - 并行分片平衡与 `_parse_jobs` 参数校验。

未改动：课程 JSON、引擎、viewer、装配契约、任何测试断言/负控；未新增独立治理平台。

## 三、A：并行执行实验

### Fast gate（148 unit 模块，`MOTION_STUDIO_TEST_CACHE=0`）

| workers | wall | CPU% | peak RSS | 结果 |
|---:|---:|---:|---:|---|
| 1 | 133.76 s | 91.8% | 512.5 MB | PASS 148/148 |
| 2 | 71.22 s | 168.6% | 569.5 MB | PASS 148/148 |
| 4 | **38.43 s** | 318.4% | 689.9 MB | PASS 148/148 |
| 8 | 40.58 s | 311.1% | 633.5 MB | PASS 148/148 |

结论：4 核机器上 4 worker 最优（3.48×）。8 worker 因 4 核已饱和（CPU 318%→311%）反而回退 2.15 s；不盲目开满核心。

### Blender 子集（真实 Blender 5.2.5）

4 套件 `test_cable_tray/test_paired_support/test_desk_layout/test_lamp_assembly`：

| workers | wall | CPU% | peak RSS |
|---:|---:|---:|---:|
| 1 | 141.32 s | 45.8% | 378.8 MB |
| 2 | 70.70 s | 91.4% | 641.1 MB |
| 4 | **37.56 s** | 166.8% | 1242.8 MB |

8 套件（再加入 folding_stand/dual_axis_lamp/cup_attachment/tshirt_d）：

| workers | wall | CPU% | peak RSS |
|---:|---:|---:|---:|
| 4 | 55.22 s | 158.8% | 1208.8 MB |
| 8 | 44.01 s | 194.9% | 2228.4 MB |

结论：Blender 套件 4 worker 近线性（141.3→70.7→37.6 s）；8 worker 还能快 20%，但峰值内存从 1.2 GB 升到 2.23 GB，且仅覆盖轻/中套件；因此默认 `auto` 取 4，重任务机器可通过 `--jobs 8` 显式试探。全程 0 临时目录冲突、0 结果差异。

## 四、B：内容寻址证据缓存实验

### Fast gate（148 模块）

| 场景 | wall | 结果 |
|---|---:|---|
| 冷缓存（空 cache dir） | 42.66 s | 0/148 hit，全部执行后写入 148 模块缓存 |
| 热缓存（无改动） | **3.52 s** | 148/148 hit |
| 单测源文件追加一行注释（临时，随后恢复） | **4.53 s** | 147/148 hit，1 miss 子进程 0.7 s |

### 完整门禁（40 套件 / 148 unit 模块，`--changed origin/master --keep-going --jobs 4`，clean commit）

| 场景 | wall | 结果 |
|---|---:|---|
| 冷门禁（空 cache dir） | 547.73 s | 40/40 套件 PASS，`clean_commit_evidence=true`，`inputs_stable=true`，cache 0/40 hit |
| 同一提交再次运行（热缓存） | **5.99 s** | 40/40 套件 hit，unit 148/148 模块 hit，`clean_commit_evidence=true` |

空缓存时 148 个模块的预检（manifest + 依赖哈希 + 145~148 个模块 key）约 3 秒；Blender 热门禁运行只做 1 次 `blender --version`（0.4 s）和键查询，不再启动测试 Blender 进程。证据见 `docs/evidence/gate-perf/full-gate-cold-evidence.json` 与 `full-gate-warm-evidence.json`。

### 缓存正确性边界

- 改动 test 文件、engine、runner、被引用课程、被引用文档、环境白名单变量、Blender 版本都会换键；未引用文件/秘密环境变量不会换键。
- 损坏缓存文件、schema/key/label/command 不匹配、`status != pass` 均 miss。
- 缓存只在整轮结束且源码稳定（含 dirty 文件哈希一致）时写入；失败/警告不写入。
- 源码/环境若依赖未声明的读取（例如测试动态拼路径读文件）仍可能超出保守闭包；这是内容寻址缓存固有假设，当前以“超集依赖 + 失败重跑”控制，未发现误命中；详见风险节。

## 五、C：Blender 中间产物与进程复用评估

完整冷门禁采样到 **270 次 Blender 启动（269 次后台 Blender + 1 次 `--version`，最大并发 4）**。空闲本机启动耗时中位：

- `blender --version`：0.399 s
- `blender --background --factory-startup --python-expr pass`：**2.982 s**
- `blender --background --python-expr pass`（默认用户配置）：11.635 s（测试不应依赖默认用户配置）

269 次后台启动 × 2.98 s ≈ **802 s 进程时间**，这是冷门禁 547.7 s 壁钟的主要组成（4 路并发下启动本身约 200 s 壁钟下限）。但本轮**未实现**通用复用：

1. **常驻 Blender worker**：测试普遍假设独立进程/独立临时目录（且很多负控故意重建场景）；要复用需重写大量测试调用、协议和超时/污染隔离验证，不能只改 runner，不符合“零状态污染 + 不新增治理平台”的约束。
2. **不可变中间产物复用**：课程/控制/变异测试故意分别重建模型以验证差异；runner 层没有可安全共享的通用产物边界。若未来课程暴露显式只读导出 fixture，可优先在测试层复用，而不是做通用 Blender 进程农场。

结论：C 当前收益空间最大（理论上启动项可占冷门禁约 40%+ 壁钟），但工程风险/改动面最大；本轮明确记录数据并暂缓，推荐作为下一步独立实验，而不是塞进本轮 runner。

### 变基后增量验证（最终树）

变基到 `origin/master = d0f8d63`（上游新增 2 个 unit 模块、tools/tests/docs）后，带旧缓存运行 `--changed origin/master --keep-going --jobs 4`：

- 40/40 套件 PASS，`clean_commit_evidence=true`，`inputs_stable=true`
- 33/40 套件缓存命中，7 个按预期 miss：`test_docs.py`、`test_site_build.py`、`test_perf_contract.py`、`test_perf_verdict`、`unit tests`（65/150 模块重跑）、`test_tshirt_d.py`、`test_assembly_runtime.py`
- 壁钟 122.93 s（比冷门禁 547.73 s 快 4.46×），证明缓存按依赖精确失效而不是全量失效
- 最终树 fast gate 冷跑（无缓存，150 模块）= **45.13 s**；热缓存 = **3.52 s**（150/150 命中）

## 六、验收约束核对

| 约束 | 结果 |
|---|---|
| 测试覆盖不减少 | 40 套件全 PASS；unit 148 模块（含新增 `test_gate_perf`）全 PASS；`clean_commit_evidence=true` |
| 负控拦截率不下降 | F2 及全部既有断言/负控未改动，在完整门禁中 PASS |
| 错误缓存命中 0 | `test_gate_perf` 覆盖键失效/损坏/错配/失败不缓存；实际冷/热/单文件改动命中数一致 |
| 并行状态污染 0 | 4/8 worker 重复子集、完整门禁结果一致；无临时目录冲突记录 |
| 证据复用可追溯 | 套件/模块级 `cache.{status,key,stored_at,stored_source_identity,dependencies_count}` 写入证据 JSON |
| 新增治理工具尽量 0 | 0 个新 CLI/平台；只新增缓存模块与单测，入口仍是 `run_tests.py` |
| 用户操作不变 | `python run_tests.py ...`；原参数/门禁语义保留；`--no-cache` 可退路 |

## 七、复现命令

```bash
# 1) 进入隔离 worktree（本专项工作树）
cd /tmp/motion-gate-opt

# 2) Fast gate 冷跑（无缓存，4 worker）
MOTION_STUDIO_TEST_CACHE=0 python3 run_tests.py --fast --jobs 4

# 3) Fast gate 热缓存（默认缓存开启）
rm -rf /tmp/gate-cache-fast
MOTION_STUDIO_TEST_CACHE_DIR=/tmp/gate-cache-fast python3 run_tests.py --fast --jobs 4   # 冷写缓存
MOTION_STUDIO_TEST_CACHE_DIR=/tmp/gate-cache-fast python3 run_tests.py --fast --jobs 4   # 应 148/148 hit，约 3–4 s

# 4) 完整变更域门禁（冷缓存，4 worker）
rm -rf /tmp/gate-cache-full
MOTION_STUDIO_TEST_CACHE_DIR=/tmp/gate-cache-full \
  python3 run_tests.py --changed origin/master --keep-going --jobs 4 \
  --evidence /tmp/gate-perf-cold-evidence.json

# 5) 完整门禁热缓存（同一 cache dir）
MOTION_STUDIO_TEST_CACHE_DIR=/tmp/gate-cache-full \
  python3 run_tests.py --changed origin/master --keep-going --jobs 4 \
  --evidence /tmp/gate-perf-warm-evidence.json
# 预期 40/40 套件命中，约 6 s，clean_commit_evidence=true

# 6) 关闭缓存 / 清理
MOTION_STUDIO_TEST_CACHE=0 python3 run_tests.py --fast --jobs 4
rm -rf "$HOME/.cache/motion-studio/test-gate"   # 或自定义 cache dir
```

缓存默认目录：Linux `$XDG_CACHE_HOME/motion-studio/test-gate`（未设则 `~/.cache/motion-studio/test-gate`），Windows `%LOCALAPPDATA%/motion-studio/test-gate`；可用 `MOTION_STUDIO_TEST_CACHE_DIR` 指定。`MOTION_STUDIO_TEST_CACHE=0` 或 `--no-cache` 完全禁用。

## 八、未解决风险与边界

1. **冷目标未全达**：4 核机器 fast gate 冷跑 38.4 s（距 30 s 差 8.4 s，CPU 已 318%）；完整冷门禁 9.13 min（距 4 min 差 5.1 min）。前者受核数上限，后者受 269 次 Blender 启动限制；需要 8+ 核或 C 路线进一步突破。
2. **缓存依赖是保守超集**：改 `engine/`、`scripts/`、`tests/runner/` 或 runner 引用的文档会使大量/全部模块失效；改课程 JSON 会使引用该课程的模块/套件失效，引用通用课程清单的测试会依赖全部课程。安全但命中率会下降。
3. **依赖闭包假设**：若测试通过运行时拼接路径读取未在源码中出现的资产，键可能未覆盖；已通过负控确认该残余风险（见第九节）。当前测试已按源码引用补齐 `courses/docs/tools/workbench/perf/site.json` 并覆盖显式导入；这是非沙箱缓存的固有限制。第三方 Python 包签名基于 `sys.path` 下 `.dist-info`/`.egg-info` 目录名（版本）；原地修改包源码但不改版本号、或没有元数据目录的临时模块不会换键，需清缓存或 `--no-cache`。发布级或生成物参与验收时使用 `--no-cache`。
4. **缓存无自动清理**：按内容寻址持续累积 JSON，当前无 LRU/容量上限；需手动删目录或后续加简单保留策略（避免新增治理 CLI，可在 runner 内做上限清理，但本轮未做）。
5. **跨机器/跨路径复用有限**：键绑定 Python 版本/平台/解释器路径、结果相关环境白名单、Blender 路径/版本；不同安装路径或版本会 miss（安全）。
6. **clean evidence 与缓存命中**：clean commit 上若全部命中缓存，`clean_commit_evidence=true`，但逐项 `stored_source_identity` 会指出原始通过证据的来源（可能来自 dirty 但内容哈希一致的运行）；v2 证据另含 `evidence_origin`、`executed_this_run`、`tests_executed_this_run` 区分复用与本次执行。若规范要求“必须本次执行”需加 `--no-cache`。
7. **顶层并行语义**：`--keep-going` 才启用顶层套件并行；默认 fail-fast 仍按顺序停止（unit 内部仍可分片并行）。browser smoke 暂不参与并行，避免浏览器/临时构建互相干扰。
8. **C 未实现**：常驻 Blender worker 的状态污染和测试改造风险未验证；仅完成量化评估。后续若做，需独立隔离验证与负控，不并入本轮。
9. **平台覆盖**：仅在 Linux 4 核/8 GB 实测；Windows/macOS 仅代码路径使用跨平台 API（`os.replace`、`Path`），未实机跑全量。

## 九、轻量缓存正确性复核（2026-12-23，基线 `c77c0c5`）

复核只做一次故障注入验证，不重跑完整实验，不扩大门禁体系。结果提交见本次复核提交。

### 发现与最小修复

| 风险 | 复核结果 | 最小修复 |
|---|---|---|
| unittest 因环境不足 skip 后被当作成功缓存 | 确认：临时夹具首次 `skipped=1` 写入 PASS，条件满足后不再执行；项目内 `tests/test_r_screen.py` 当前也因缺 `build/round3` 输出 skip | 缓存 schema 升为 `v2`；unit 分片通过 `unittest.TextTestResult.addSkip` 结构化探测（不解析混合日志），整套件解析末尾 `skipped=N`；有 skip 不写缓存，并在证据中标记 `cacheable=false`、`skip_reason`；旧 v1 缓存自然失效 |
| 第三方 Python 包升级但解释器版本不变 | 确认：临时 `probe_dep` 1.0→2.0 后旧键仍命中 | 缓存键环境签名新增 `python_packages`（`sys.path` 内 `.dist-info`/`.egg-info` 元数据摘要）；升级立即换键 |
| 缓存证据与实际执行证据混淆 | 原 `clean_commit_evidence=true` 全命中缓存时无法直接看出是否本次执行 | 每项缓存事件新增 `evidence`（`reused_cache`/`executed`）与 `executed_this_run`；顶层新增 `evidence_origin`（`reused_cache`/`mixed`/`executed`）、`tests_executed_this_run`、`cache.{reused,executed,module_hits,module_misses,uncacheable}` |
| 运行时动态拼接路径读取未入静态闭包 | 确认残余：临时夹具 `data/value.txt` 运行时拼接路径变更后仍命中旧 PASS | 本轮不引入文件读取追踪框架；作为已知边界记录，发布级/生成物参与验收时使用 `--no-cache` |

### 三项真实负控（隔离临时夹具，真实子进程执行）

| 场景 | 修复前 | 修复后 |
|---|---|---|
| skip 条件解除后本应失败的测试 | 缓存命中，测试未执行 | 重新执行并失败，未写缓存；首次跳过时 `pending=0` |
| 第三方包 1.0→2.0 后本应失败的测试 | 缓存命中，测试未执行 | 键变化，重新执行并失败 |
| 运行时拼接路径对应的文件内容变化 | 缓存命中，测试未执行 | 仍缓存命中（见残余风险；未为单场景写特判） |

证据文件：`docs/evidence/gate-perf/cache-correctness-review.json`。

### 回归验证

```bash
MOTION_STUDIO_TEST_CACHE=0 python3 -m unittest tests.test_gate_perf tests.test_run_tests
```

结果为 `44 tests OK`（新增 4 个测试方法：skip 不缓存并可重跑、整套 unittest skip 不缓存、包元数据升级换键、缓存/执行证据区分）。

真实 Fast gate（`--fast --jobs 4`）验证：冷跑 152 模块全 PASS（56.0 s）；热跑 151/152 模块命中、`tests.test_r_screen` 因 skip 每次重跑（3.3 s），证据 `evidence_origin=mixed`、`tests_executed_this_run=true`、`cache.module_hits=151`、`cache.module_misses=1`、`cache.uncacheable=1`。

**复核结论**：已确认并修复两项会导致错误缓存命中的实际缺陷（skip 命中、第三方包升级漏键），并补齐证据语义区分；动态读取路径仍是非沙箱缓存的固有边界。日常增量可继续使用默认缓存；重要发布或生成物参与验收时使用 `--no-cache`。本轮不继续扩展性能优化或常驻 Blender worker。
