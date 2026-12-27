# N19 侧柜机位救援验收：11 处代表帧全部命中

[项目首页](../README.md) · [文档索引](INDEX.md) · [索引分区：实验与证据](index.d/evidence.md)

> 2026-12-27 · 实验记录 · 第 255–544 步 · 1280 × 720

N19《雨夜书店》的左侧双格书柜有 11 步在原高机位下看得到尺寸数字，却找不到可靠的定位点。第 421 步切到侧柜机位后，**175 个代表步骤全部命中**。原来缺失的 9 处纸页和 2 处左封皮均已定位，前 1,344 帧保持原样。

## 一、怎样确认落点可靠

原机位上，这 11 步的 `screenAnchor` 为空。把新机位的 11 个屏幕坐标原样放回高机位，射线都会先碰到其他零件。第 485 步尤其难看清，6 mm 厚的左封皮被相邻书脊和层板遮挡。

1. `scripts/arachne_director_plan.py` 为这个模型的 255–544 步登记了 `n19-side-bookcase-v1`。第 421 步硬切到 `eye=[1.55, 2.5, 1.75]`、`target=[-2.5, 1.36, 0.2]`，镜头固定到第 544 步。柜顶和底座都留在画内，右上角留给尺寸栏。
2. `scripts/arachne_native_render.mjs` 在侧柜段按屏幕像素中心选点。每种原生 RGBA 图像按摘要留一份，复用已验证的保持帧原图时沿用 `native-hold/`，其余保存在 `native-chapter/`。
3. `scripts/arachne_director_verify.py` 根据实际机位和当步已装几何重算射线。只有第一个交点属于目标零件且原生像素 alpha ≥ 250/255 才通过。相同机位、几何前缀和落点可复用射线结果。每一张合成画面仍单独检查尺寸栏的内容和字形，包括保持帧。

## 二、两种采集方式的复验

两版都覆盖 290 个源状态、2,348 帧画面。视频以 24 fps 编码，共 4,696 帧，时长 195.667 秒。两版的 `missingRepresentativeSteps` 均为空，缩略图最大平均 RGB 误差均为 2.887，低于阈值 6。

| 项目 | 全原生版 | 保持帧预览 |
| --- | ---: | ---: |
| 原生捕获 / 保持帧 | 2,348 / 0 | 1,943 / 405 |
| 全段有定位点的原生捕获 | 2,118 | 1,828 |
| 侧柜段有定位点的原生捕获 | 906 | 736 |
| 侧柜段独立射线 / 不同原生图 | 75 / 75 | 75 / 75 |
| 侧柜段通过不透明度与尺寸检查的画面 | 906 / 906 | 906 / 906 |
| 视频字节数 | 10,547,575 | 9,986,434 |

第 421–544 步共 1,004 帧，两版的原生图和合成图逐帧摘要相同。切镜前有 186 张保持帧沿用了上一机位，和连续采集的画面不同。用原高机位再跑两种采集方式，差异出现在完全相同的 186 帧。保持帧版只用于实验预览。

- 全原生版 SHA-256 为 `e783662b11cb3776407ae7d5e62a6cdff060e34e941407fa2b1606723e276b5c`。
- 保持帧版 SHA-256 为 `97f79fb426a87eabdd18cafcfa07ae7d9509dcfc2dfd6a0b2253c590e917e61c`。
- 首次全原生验收留档为 223.97 秒、10,417,505 字节，SHA-256 为 `448e9459470bc87435eb3ddd8ccfdc38cc99eb9297e06c0420629bee22351e86`。不同环境的字体和编码可能影响成片字节，复验时以各自的 `preview-proof.json` 和 `SHA256SUMS` 为准。

## 三、11 处落点

表中取每步探针选中的代表帧。文件名从 `000001.png` 开始，清单中的 `outputFrame` 从 0 开始。坐标以画面左上角为原点，向右、向下为正，单位为像素。

| 步 | 帧文件 | x | y | 模型中的目标零件 |
| --- | --- | ---: | ---: | --- |
| 422 | `001363.png` | 792.5 | 505.5 | 格1 层1 册1 · 纸页 |
| 425 | `001389.png` | 785.5 | 459.5 | 格1 层1 册2 · 左封皮 |
| 438 | `001495.png` | 794.5 | 405.5 | 格1 层2 册1 · 纸页 |
| 458 | `001635.png` | 756.5 | 307.5 | 格1 层3 册3 · 纸页 |
| 466 | `001721.png` | 809.5 | 177.5 | 格1 层4 册1 · 纸页 |
| 475 | `001779.png` | 721.5 | 196.5 | 格1 层4 册5 · 纸页 |
| 485 | `001839.png` | 600.5 | 520.5 | 格2 层1 册2 · 左封皮 |
| 493 | `001885.png` | 510.5 | 548.5 | 格2 层1 册5 · 纸页 |
| 539 | `002277.png` | 605.5 | 196.5 | 格2 层4 册1 · 纸页 |
| 541 | `002301.png` | 581.5 | 183.5 | 格2 层4 册2 · 纸页 |
| 543 | `002325.png` | 558.5 | 194.5 | 格2 层4 册3 · 纸页 |

定位圈标出当步零件，右上栏单独显示尺寸。以下为首次全原生验收的三张画面。

![第 485 步，格 2 层 1 册 2 的左封皮](media/arachne/n19/side-bookcase/step-485-left-cover.webp)

![第 539 步，格 2 层 4 册 1 的纸页](media/arachne/n19/side-bookcase/step-539-left-cover.webp)

![第 541 步，格 2 层 4 册 2 的纸页](media/arachne/n19/side-bookcase/step-541-left-cover.webp)

## 四、复现

`INPUT` 指向有已验证 `steps.json`、`model.glb`、`proof.json` 的工作副本。`RUNTIME` 指向 Arachne 0.4.0（`9b5084f5`）的 `resources` 子目录，`DESCRIPTOR` 为对应的运行时描述文件。`V8` 指向固定提交 `853a9a6` 的 `lesson-visuals.mjs` 所在目录。确保 Node 能加载 `sharp`，并为 `RENDER` 和 `VERIFY` 分别指定新目录。

```sh
python scripts/arachne_director_plan.py "$INPUT/steps.json" "$INPUT/camera-plan.json" \
  --semantic-span --span-start 255 --span-end 544

node scripts/arachne_native_render.mjs --mode directed-proof --input "$INPUT" \
  --archive docs/media/arachne/n19/scene.arcd --runtime "$RUNTIME" \
  --runtime-descriptor "$DESCRIPTOR" --v8-dir "$V8" --out "$RENDER" \
  --start 255 --end 544 --width 1280 --height 720 \
  --camera-plan "$INPUT/camera-plan.json" --detail-steps auto

python scripts/arachne_director_verify.py --input "$INPUT" --render "$RENDER" \
  --out "$VERIFY" --v8-dir "$V8" --require-transition --require-hud-backdrop
```

- **保持帧预览**。渲染时添加 `--capture-hold 1`，校验时添加 `--allow-capture-hold`。使用独立的输出目录。
- **仅抽查 11 步**。使用上面生成的完整计划，另设空目录 `PROBE`。探针按同一时间轴采样，每批最多 32 个代表步骤。

```sh
STEPS=422,425,438,458,466,475,485,493,539,541,543
node scripts/arachne_native_render.mjs --mode directed-proof --input "$INPUT" \
  --archive docs/media/arachne/n19/scene.arcd --runtime "$RUNTIME" \
  --runtime-descriptor "$DESCRIPTOR" --v8-dir "$V8" --out "$PROBE" \
  --start 255 --end 544 --width 1280 --height 720 \
  --camera-plan "$INPUT/camera-plan.json" --detail-steps auto --anchor-probe "$STEPS"
python scripts/arachne_anchor_probe.py --input "$INPUT" --render "$PROBE" --steps "$STEPS"
```

## 五、适用范围

- 已声明 `chapterView` 的旧渲染目录若缺少原生图，需要重新渲染才能通过新的逐帧校验。未声明该字段的原计划沿用原校验流程，可留作对照。
- [离线机位搜索与独立复核](../workbench/native-visibility-rescue/README.md)可以检查备选视角和遮挡。离线候选不算原生采集结果。
- 本文只覆盖第 255–544 步。两版的 `publicReleaseEligible` 均为 `false`，没有改动公开课程。
