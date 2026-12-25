# 人物资产盘点：仓库里有什么、这台机器上有什么

[项目首页](../README.md) · [文档索引](INDEX.md) · [证据分区索引](index.d/evidence.md) · [E9 膝部](archive/body-line/BODY-GT-E9-KNEE-EASE.md) · [R9 角色](R9-CHARACTERS.md) · [VRM 生态](VRM-TEMPLATE-ECOSYSTEM.md)

> **状态：可复跑的证据快照（2026-12-23）**。起因是「项目里有没有可套用的人物头部资产」在不同设备上得到相反答案。争论没有意义，能复跑才算数：本页和 `docs/media/evidence/character-assets/inventory.json` 是同一份扫描产物的说明与结果，任何设备拉下仓库后跑一条命令即可自行核对。

## 0. 一句话结论

**「仓库里没有角色模型」和「这台机器上有 2178 个模型文件、其中 104 个 VRM」同时成立**，因为模型全部落在被 `.gitignore` 排除的 `build/` 下：Git 只跟踪 7 个 `.blend`，而且全是课程/道具（杯子、水龙头、厨房首版、书包、裙子、书房角），没有一个是角色或头部。所以只看仓库的人说"没有"是对的，只扫机器的人说"有"也是对的——错的是把两者当成同一个命题。

## 1. 扫描结果（本机，2026-12-23）

命令：`python3 tools/character_asset_inventory.py --out docs/media/evidence/character-assets/inventory.json`

| 指标 | 数值 |
| --- | --- |
| 模型文件总数 | **2,178**（9.55 GiB） |
| VRM | 104 |
| GLB | 149 |
| Blender `.blend` | 1,896 |
| 解析失败（容器损坏/非 glTF） | 29（28 × `no_json_chunk`、1 × `not_gltf_magic`） |
| 含 head/face/eye/hair 类节点名 | 178 |
| **带面部形态键（morph target）** | **34** |
| 带骨架（skin/joints） | 197 |
| 按位置分 | 本仓库 12 · 兄弟仓库 187 · 会话临时目录 1,979 |

文件级明细（路径、字节数、sha256、网格数、三角数、骨骼数、形态键来源网格、VRM 元信息）都在 `inventory.json` 的 `files[]` 里，逐条可查。

## 2. R9 三个角色：文件确实在，且与旧记账逐字节一致

| 角色 | 产物 | 记账字节数 | 实测字节数 | 关节 | 面部形态键 |
| --- | --- | ---: | ---: | ---: | --- |
| SweetOval | `.blend/.glb/.vrm` | 18,679,628 / 12,689,628 / 19,800,944 | 同 | 99 | `Face.baked` |
| CoolSharp | `.blend/.glb/.vrm` | 18,419,477 / 12,578,112 / 19,579,508 | 同 | 99 | `Face.baked` |
| GenkiRound | `.blend/.glb/.vrm` | 18,581,122 / 12,704,244 / 19,719,620 | 同 | 99 | `Face.baked` |

位置：`/home/user/motion-studio/build/round7/r9-characters/<角色>/`。`tests/test_character_asset_inventory.py` 把「`r9-characters.json` 里记的字节数」与「`inventory.json` 实测的字节数」做交叉断言——两份独立产物必须对得上，谁改了文件都会立刻红。

同一口径下的其他可复用角色源：`motion-studio/build/round5/template-edit/personalized.glb`（Body + Face + Hair 三网格）、`round6/face-characters/face-characters.glb`、`round6/face-shaping/face-presets.glb`、`motion-studio-sockboots/build/round5/jk-girl-unified.vrm`（99 关节，Face/Hair/Skirt 三类形态键）。

## 3. 为什么"有没有"会吵起来

1. **`build/` 不入库**：`.gitignore` 排除 `build/`，模型只在本机磁盘上。新克隆、CI、另一台机器看到的是空目录。
2. **多份仓库并存**：本机有 26 个 `motion-studio*` 目录，body-gt 只做人体，角色资产在 `motion-studio` 与 `motion-studio-sockboots` 的 `build/` 下。只在一个仓库里找，结论一定是"没有"。
3. **同名不同物**：`*.glb` 里既有项目资产，也有会话临时目录里的第三方素材（1979 个文件位于 `Doubao/chats/*` 下）。`scope` 字段把三者分开，避免把它们算成"项目有角色资产"。

## 4. 复核方式（任意设备）

```bash
git clone <repo> && cd motion-studio-body-gt
python3 tools/character_asset_inventory.py --out /tmp/inv.json      # 扫 ~ 与本仓库
python3 tools/character_asset_inventory.py --root /data --max-depth 8  # 扫指定盘
python3 -m unittest tests.test_character_asset_inventory -v          # 校验已提交快照
```

脚本只用标准库：GLB/VRM 从容器头解析 JSON chunk，不需要 Blender；`.blend` 因 zstd 压缩只记录大小与 sha256，并标 `requires_blender: true`，不假装读懂了内部结构。

## 5. 局限（不要当成全量事实）

- 只扫 `--root` 给的目录（默认 `~` 与本仓库），`/data`、外接盘、其他用户目录不在内。
- `.blend` 未解析对象表，所以"某个 `.blend` 里有没有头"这一层，`inventory.json` 不回答；问它要知道文件名或另开 Blender 核对。
- 29 个解析失败的 GLB 没有内容结论，只记录失败原因。
- 计数会随会话产物增减漂移：快照的数字是 2026-12-23 那一次扫描的事实，不是永久常量；重跑即可刷新。

## 6. 对「人体线缺头」的实际影响

Anny 素体（13,718 顶点 / 104 骨）自带的是无五官的写实头，不能当角色头；可用头在 R 线。两条线的接法已在 [E9](archive/body-line/BODY-GT-E9-KNEE-EASE.md) 之后明确：不搬头（拓扑/骨架/MToon 三重不兼容），而是把 E8 的膝部 corrective 方法搬到 R 线 Body 上——R 线同样是 99 骨 LBS，膝肘存在相同的胶囊折点。