# F1 跨物体装配契约（2026-12-23）

[项目首页](../README.md) · [证据索引](index.d/evidence.md) · [完整 JSON 证据](evidence/assembly-contract/f1-evidence.json)

状态：已实现，待并发上游合流后作为 `origin/master` 的当前事实源。  
范围：只给章节增加 `relations`（表面最小距离），不改 Collection Instance、零位移 `D`、lathe DSL、全对全扫描或 viewer。

## 1. 契约与边界

课程章节 JSON 新增可选 `relations`，与原有逐对象 `expect` 并列：

```json
{
  "relations": [
    {"objects": ["Hinge", "Base"], "type": "contact", "tol": 0.001}
  ]
}
```

- `contact`：`d <= tol`（`tol > 0`）。
- `gap`：`min <= d <= max`（`min >= 0`，`min < max`）。
- `clearance`：`d >= min` 且 `min > 0`。
- `d` 是章末世界坐标 evaluated mesh 的最小**表面**距离（米）；实现使用无 `upper_bound` 的 `TriangleBVH.query()`，阈值比较加 `1e-12` 等号容差。
- 不承诺实体无穿插、承重或机械运动空间；两个闭合体嵌套时仍只报告表面距离。
- `check_chapter()` 在 `expect` 的 early return 之前处理 `relations`，因此 relations-only 章节会真正执行。
- 浏览器只显示 `support: "build"` 的委派结果，不增加 JavaScript 三角面算法。

## 2. 代码改动

| 文件 | 作用 |
| --- | --- |
| `engine/assembly_contract.py`（新增） | schema 校验、BVH 单章缓存、表面距离测量、错误上下文；不输出 witness point |
| `engine/scene.py` | 编译期校验 `relations`（按需导入，避免新课程骨架缺依赖） |
| `engine/check.py` | 章末先处理 `relations`，再保留原 `expect` 流程；章号改为 1-based |
| `engine/course_check.py` | 识别 `Invalid chapter N relations`、解释提示与缺失对象静态预检 |
| `engine/expect_contract.py` | 导出 relations-only 章节；每条关系标记 `support: "build"` |
| `engine/practice.js` | `wbCheckContract` 委派 relations；`wbVerifyCurrent` 接受 relations-only 章节 |
| `engine/contract_ledger.py` | 契约台账纳入 `relation.*` 行，保留距离、阈值、候选数、三角面与 BVH 节点数 |
| `tools/semantics_ledger.py` | 新增 `assembly` 语义；重生成 `docs/semantics-ledger.json` / `docs/SEMANTICS-LEDGER.md` |
| `tools/assembly_evidence.py`（新增） | 读取真实 Blender 导出产物，生成距离、BVH 成本、检查耗时与负控 JSON |

## 3. 正式课程关系（真实 Blender 导出后测量）

| 课程 | 关系数 | 实测（最小表面距离） | 结果 |
| --- | ---: | --- | --- |
| `nightstand` | 3 | 第 6 章抽屉间 10 mm；第 7 章柜体-顶板 0 mm、抽屉间 10 mm | 通过 |
| `chair` | 3 | 第 10 章（relations-only）坐面-前排腿/后排腿/靠背均 0 mm | 通过 |
| `desk` | 5 | 第 6 章柜体-抽屉 5/10/5 mm；抽屉间 10/10 mm | 通过 |
| `lamp` | 4 | 第 5 章底座-立柱-扩散片-内支撑-灯罩间接链均 0 mm | 通过 |
| `umbrella-structural` | 6 | 第 3/4/5 章伞杆-握把/伞尖/伞面等均 0 mm | 通过 |
| `folding-stand` | 0 | 未登记关系；组件存在真实 16 mm 悬空 | 保留失败证据 |

`nightstand` 七章补了对象 `expect`（尺寸、中心、闭合拓扑），原课程从“无章节契约”变为有完整七章对象契约；其中第 6/7 章带装配关系。

## 4. 负控与正控

- 单元测试：`tests/test_assembly_contract.py` 10 项，含面/边/点接触、`tol` 等号边界、16 mm 悬空失败、gap/clearance 区间、嵌套闭合体仅作表面距离、空/缺失/NaN 网格、BVH 对象与对象对缓存、复合网格。
- 真实 Blender 集成：`tests/test_assembly_runtime.py` 5 项：
  - relations-only 章节不因没有 `expect` 被跳过，16 mm 失败；
  - 旋转 + 非均匀缩放的世界坐标结果正确；
  - ARRAY 评估后的旋转副本参与测量；
  - 正式 `folding-stand` 补上 `Hinge`-`Base` contact 后报 **16.00 mm**（`Chapter 5 relations`）；
  - 正式 `chair` 把前排椅腿下移 16 mm 后报 **16.00 mm**（`Chapter 10 relations`），证明旧门禁放过的缺陷能被拦截。
- 静态预检：`tests/test_course_check.py` 增加 relations schema 非法与缺失对象用例。

证据 JSON 中的负控结果：

- `folding_stand_hinge_base`：距离 15.99996 mm，`ok=false`，容差 1 mm；
- `chair_leg_shifted_16mm`：坐面-椅腿前排 16 mm 失败，其余两条仍 0 mm 通过。

## 5. 性能与成本

来自 `docs/evidence/assembly-contract/f1-evidence.json`（单个真实导出，`engine/check.py` 进程墙钟；基线为 `origin/master` 同 JSON 但忽略 relations 的旧检查）：

| 课程 | 关系数 | 测量耗时 | BVH 候选面总数 | 新 check | 旧 check | 增量 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| nightstand | 3 | 0.070 s | 1,803 | 1.244 s | 1.092 s | +0.152 s |
| chair | 3 | 0.018 s | 454 | 1.086 s | 1.051 s | +0.035 s |
| desk | 5 | 0.198 s | 5,049 | 1.380 s | 1.170 s | +0.210 s |
| lamp | 4 | 0.626 s | 15,225 | 3.276 s | 2.684 s | +0.592 s |
| umbrella-structural | 6 | 1.158 s | 28,326 | 7.686 s | 6.396 s | +1.290 s |

只对声明的关系对象建 BVH、只查询声明对象对，不扫描全对象对；`measure_relations` 单次调用内复用 BVH 与对象对结果。伞面三角面数量最大（13,056），是当前最重的单个关系，但仍为秒级。

## 6. 截图与复现

截图由项目自带 `studio.py preview` 生成，位于 `docs/evidence/assembly-contract/shots/`：

- `nightstand-final.png`、`chair-final.png`、`desk-final.png`、`lamp-final.png`、`umbrella-structural-final.png`、`folding-stand-final.png`。

复现命令（在仓库根目录，Blender `/home/user/bin/blender`）：

```bash
# 1) 纯 Python 装配单测
python3 -m unittest tests.test_assembly_contract -v

# 2) 真实 Blender 导出 + 章节检查（逐课程）
python3 studio.py preview nightstand --blender /home/user/bin/blender
python3 studio.py preview chair --blender /home/user/bin/blender
python3 studio.py preview desk --blender /home/user/bin/blender
python3 studio.py preview lamp --blender /home/user/bin/blender
python3 studio.py preview umbrella-structural --blender /home/user/bin/blender
python3 studio.py preview folding-stand --blender /home/user/bin/blender

# 3) 重新生成证据 JSON（可选 --baseline-root 指向 origin/master 工作树）
python3 tools/assembly_evidence.py \
  --out docs/evidence/assembly-contract/f1-evidence.json \
  --baseline-root /tmp/motion-base

# 4) 真实 Blender 集成负控/正控
python3 tests/test_assembly_runtime.py

# 5) 语义台账再生与静态全量检查
python3 tools/semantics_ledger.py --write
python3 run_tests.py --fast
```

## 7. 未解决风险与后续

1. **`folding-stand` 的 16 mm 悬空仍未修资产**：本轮按指令保留原始失败证据，没有把 16 mm 登记成 `gap`。下一步需要补轴座/调整游标高度或明确教学简化，不能靠放宽容差变绿。
2. **`spiral-stair` 40 mm、`fan-radial-array` 80 mm 未登记关系**：需要先确认设计意图（是否另有轴套/连接件）再决定是修资产还是加正确间隙契约。
3. **只验证表面距离**：嵌套、穿透深度、承载强度不在首版能力内；后续如需要，应新增独立语义而不是改写 `contact`。
4. **性能**：伞面与灯罩的关系已有秒级成本；若未来关系数量上升，需要按对象/章共享 BVH 的持久缓存，但当前未引入以避免跨章节状态污染。
5. **并发上游**：开发期间 `origin/master` 前进到 `278d6cc`（skirt 实验与 body-gt 修复）；本分支已基于最新上游 rebase 后推送，若远端继续前进需再次跑 fast gate。