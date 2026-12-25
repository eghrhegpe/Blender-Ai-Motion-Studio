# 一轮通过的写课要点

[项目首页](../README.md) · [命令速查 · 分组入口](COMMAND-QUICKREF.md) · [写课详表](COURSE-AUTHORING.md) · [详细手册](COMMANDS.md) · [文档索引](INDEX.md) · [课程工作流](../.agents/skills/motion-studio-course/SKILL.md)

> 当前手册 · 第一层「写课入口」：只放最小结构、基本规则与能力查询方式（约 1.2k tokens）。具体命令按主题查第二层，精确契约查第三层。

## 最小课程结构

新课先跑 `python studio.py new <id>`：生成 `courses/<id>/<id>.json` + `catalog-entry.json`（默认 furniture / experiment / hidden），不覆盖已有目录。课程源骨架：

```json
{
  "title": "斜背椅",
  "view": [24, 20],
  "color": [0.86, 0.7, 0.5],
  "material": "satin",
  "materials": [
    {"name": "未指定", "color": [0.12, 0.17, 0.28]},
    {"name": "M_Wood", "color": [0.45, 0.3, 0.16], "roughness": 0.7, "metallic": 0}
  ],
  "chapters": [{
    "title": "起形",
    "prep": "空场景，3D 游标在原点，使用米。",
    "result": "2×2×1 米的方块落地。",
    "expect": {"主体": {"size": [2, 2, 1], "center": [0, 0, 0.5]}},
    "steps": [
      {"cmd": "ADD", "title": "添加方块坯", "object": "主体"},
      {"cmd": "S Z 0.5", "title": "压薄到 1 米高"},
      {"cmd": "G Z 0.5", "title": "让底面落地"},
      {"cmd": "MATNEW M_Wood", "title": "新建木色材质"},
      {"cmd": "MATCOLOR M_Wood", "title": "设置基础色 Hex"},
      {"cmd": "MATPROP M_Wood", "title": "设粗糙度 0.7、金属度 0"},
      {"cmd": "MAT M_Wood", "title": "把木色材质指定给主体"}
    ]
  }]
}
```

- 每步必填 `cmd`、`title`；可选 `object`、`hints`、`narration`、`view`、`near`、`expect`、`linked`。
- 只有首步可用 `ADD/CYL/TOR/CIRC`；编辑命令夹在 `TAB` 与 `EXIT` 之间，课程结束不能在编辑模式。
- `near` 是局部包围盒归一化 `[-1,1]`（最小/居中/最大 = -1/0/1）；`VERT/EDGE/FACE` 可写数组做 Shift 加选。
- 物体模式 `G/S/R` 以物体原点为轴心；原语默认 `ADD` 边长 2 m、`CYL` 半径 1 深 2、`TOR` 主 1 次 0.25、`CIRC` 半径 1。
- 材质：顶层 `materials` 最多 8 个（`name`、`color[r,g,b]`，可选 0–1 `roughness`、`metallic`）；教学顺序 `MATNEW → MATCOLOR → MATPROP → MAT`，命令参数可写稳定材质名或调色板槽号。
- 章节 `expect` 按物体名校验 `size/center/tol/frame/symmetric/waist/notch/modifiers/rays/topology/form`；字段细节见 [COMMANDS.md](COMMANDS.md)。
- 前几章写了 `expect`、末章没写时 `check` 会警告：契约只覆盖到中途，改尺寸或加步骤后末态没人守。数值取 `preview` 后校验器报出的实测值，不要用渲染里带修改器的包围盒。
- 同一命令在不同目标上要给得出不同的话：`FACE` 的提示会按 `normal` 写成「朝上的顶面（+Z）」「朝下的底面（-Z）」，没写 `normal` 时只能靠 `near` 坐标描述。
- 取景由选区决定，作者不用手写 `view`：`FACE`/`I`/`E` 作用在一块局部面上时，引擎按这块面的世界法线与遮挡情况把镜头放到能看见它的那一侧，转角大于默认 0.38 s 时自动放慢；`ALL`、`EXIT`、或选区覆盖过半面时回到课程视角。要让某一步固定用别的机位，才写 `view`（手写优先），也可写 `view_dur` 覆盖过渡秒数。

## 能力查询（按需三层）

1. **本页**：最小结构、基本规则、查询方式。
2. **主题分组**：`python3 scripts/command_quickref.py --list` 列 6 个主题；`--group materials` 打印该组全部命令（或打开 [COMMAND-QUICKREF.md](COMMAND-QUICKREF.md) 的分组链接）。
3. **精确契约**：`python3 scripts/command_quickref.py --show MATPROP` 打印单个命令的写法、模式、默认、要点、`expect` 与课程 JSON 示例。

主题：几何建模 · 材质编辑 · 选择与变换 · 修改器 · 物体管理 · 检查验收。没查过的命令不要凭名字猜参数。

## 最短验证流程

```sh
python studio.py check <id>       # 0.2 秒静态预检（不启动 Blender）
python studio.py preview <id>     # build/<id>/preview/frame-00..N+1.png（N 步共 N+2 帧）
python3 tests/test_native_replay.py   # 改引擎/内置夹具时跑原生重放
python run_tests.py --changed origin/master --plan
```

- 每章至少打开一张 `preview/frame-NN.png` 查遮挡与取景；`geometry OK` 不等于画面合格。
- 原生重放：`python engine/native_replay.py courses/<id>/<id>.json --out build/<id>-replay.py`，再用 Blender 跑 `--python build/<id>-replay.py -- --output build/<id>-native`（输出目录须不存在）。
- 报错按 [ERRORS.md](ERRORS.md) 查错误码；并行写课、`course-gate.json`、测试门禁与详细画面陷阱见 [COURSE-AUTHORING.md](COURSE-AUTHORING.md)。
- 新增动词：改 `engine/scene.py` 校验与执行 → 在 `engine/command_catalog.py` 登记 → 运行 `python3 scripts/doc_contract.py --write` 刷新分组文档与台账 → 写课程 JSON 与测试。