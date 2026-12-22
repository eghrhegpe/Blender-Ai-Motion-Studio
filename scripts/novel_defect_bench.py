#!/usr/bin/env python3
"""Novel structural-defect baseline (real Blender, existing acceptance layers).

Existing mutation suites (scripts/intent_mutations.py, scripts/judgment_gate.py,
scripts/auto_intent_mutations.py) cover *registered* defect families: removed
structural steps, thin/removed modifiers, moved/shrunk placements and the
per-defect rows written in judgment cards.  This bench asks a different
question: when a defect family has **no pre-written rule or card row**, do the
existing acceptance layers still catch it?

Every defect below is applied as a lesson-command edit (never a bespoke probe)
and then pushed through every existing layer that applies to its course:

* ``contract``  engine/check.py  (chapter/step expect + rays + topology)
* ``structure`` scripts/course_structure_probe.py + engine/geometry_intent.py
                against scripts/course_structure_contracts.json
* ``judgment``  scripts/loop_probe.py against all probes in courses/*/judgment.json
* ``vessel``    courses/<id>/vessel_probe.py + vessel_evidence.py (goblet)

Unmodified controls run through the same layers and must be accepted.

Usage:
  python3 scripts/novel_defect_bench.py --write         # refresh docs/novel-defects.json + NOVEL-DEFECT-BENCH.md
  python3 scripts/novel_defect_bench.py --defect goblet-subdiv-level
"""
import argparse
import copy
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT))

import judgment_gate as jg  # noqa: E402
import auto_intent_mutations as aim  # noqa: E402
from loop_probe import evaluate_probe  # noqa: E402
from toolchain import find_blender  # noqa: E402

REPORT_JSON = "docs/novel-defects.json"
REPORT_MD = "docs/NOVEL-DEFECT-BENCH.md"
CONTRACTS = ROOT / "scripts/course_structure_contracts.json"

# Each edit is (1-based chapter index, exact current cmd, replacement cmd).
# Families are generic defect ideas, not lesson-specific card rows.
DEFECTS = (
    {
        "id": "goblet-stem-ring-kink",
        "course": "goblet",
        "family": "profile-kink",
        "description": "杯梗上段非语义环半径收紧约 18%，下一章首环等比补偿：杯口/最大腹径/高度/语义环位置保持不变",
        "edits": [(2, "S XY 1.217", "S XY 1.0"), (3, "S XY 2.857", "S XY 3.476969")],
    },
    {
        "id": "goblet-subdiv-level",
        "course": "goblet",
        "family": "modifier-param",
        "description": "细化级别漂移：SUB 1 → SUB 2（修改器栈类型不变）",
        "edits": [(5, "SUB 1", "SUB 2")],
    },
    {
        "id": "goblet-solidify-offset-flip",
        "course": "goblet",
        "family": "shell-offset",
        "description": "实体化偏移反向：SOLID 0.02 -1 → SOLID 0.02 1（壁厚不变，壁向外长）",
        "edits": [(5, "SOLID 0.02 -1", "SOLID 0.02 1")],
    },
    {
        "id": "lamp-base-bevel-width",
        "course": "lamp",
        "family": "modifier-param",
        "description": "底座倒角参数漂移：ROUND 0.035 3 → ROUND 0.006 1（倒角宽度与段数同时变）",
        "edits": [(1, "ROUND 0.035 3", "ROUND 0.006 1")],
    },
    {
        "id": "lamp-shade-bevel-width",
        "course": "lamp",
        "family": "modifier-param",
        "description": "灯罩倒角宽度漂移：BEVMOD 0.012 2 30 → BEVMOD 0.04 2 30",
        "edits": [(3, "BEVMOD 0.012 2 30", "BEVMOD 0.04 2 30")],
    },
    {
        "id": "lamp-shade-subdiv-level",
        "course": "lamp",
        "family": "modifier-param",
        "description": "灯罩细分级别漂移：SUB 1 → SUB 2",
        "edits": [(3, "SUB 1", "SUB 2")],
    },
    {
        "id": "tshirt-subdiv-level",
        "course": "tshirt-d",
        "family": "modifier-param",
        "description": "衣身细分级别漂移：SUB 2 → SUB 1",
        "edits": [(5, "SUB 2", "SUB 1")],
    },
    {
        "id": "tshirt-sleeve-droop-drift",
        "course": "tshirt-d",
        "family": "step-param-drift",
        "description": "袖身垂坠位移漂移：G Z -0.045 → G Z -0.030（15 mm，接近章节容差）",
        "edits": [(4, "G Z -0.045", "G Z -0.030")],
    },
    {
        "id": "tshirt-thickness-drift",
        "course": "tshirt-d",
        "family": "shell-param-drift",
        "description": "布料壁厚漂移：SOLIDIFY 0.003 → SOLIDIFY 0.0028（−0.2 mm）",
        "edits": [(6, "SOLIDIFY 0.003", "SOLIDIFY 0.0028")],
    },
    {
        "id": "chair-seat-thickness",
        "course": "chair",
        "family": "dimension-unconstrained",
        "description": "无任何章节 expect 的课程：坐面厚度 S Z 0.1 → S Z 0.04",
        "edits": [(1, "S Z 0.1", "S Z 0.04")],
    },
)

COURSES = {
    "goblet": ROOT / "courses/goblet/goblet.json",
    "lamp": ROOT / "courses/lamp/lamp.json",
    "tshirt-d": ROOT / "courses/tshirt-d/tshirt-d.json",
    "chair": ROOT / "courses/chair/chair.json",
}
LAYER_ORDER = ("contract", "structure", "judgment", "vessel")


def apply_edits(lesson, edits):
    """Return a mutated copy; every edit must match exactly one step command."""
    out = copy.deepcopy(lesson)
    for chapter_idx, old, new in edits:
        steps = out["chapters"][chapter_idx - 1]["steps"]
        hits = [s for s in steps if s.get("cmd") == old]
        if len(hits) != 1:
            raise ValueError(f"edit {old!r} in chapter {chapter_idx}: expected 1 hit, got {len(hits)}")
        hits[0]["cmd"] = new
    return out


def _run(cmd, timeout=240):
    t0 = time.perf_counter()
    r = subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return r, time.perf_counter() - t0


def _load_probes(course):
    path = ROOT / "courses" / course / "judgment.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("probes") or {}


def evaluate_layers(blender, course, lesson, folder, contracts):
    """Run every applicable acceptance layer on one lesson; return layers + export info."""
    result, accepted, folder = jg._run_case(blender, course, lesson, folder)
    export_failed = result["export_rc"] != 0
    layers = {}
    info = {"export_ok": not export_failed, "export_s": round(result.get("export_s", 0.0), 2),
            "check_s": round(result.get("check_s", 0.0), 2), "accepted": False}
    if export_failed:
        info["export_error"] = jg.contract_reason(result.get("export_output", ""))
        return {"layers": layers, "info": info, "export_failed": True}
    model = folder / "output" / course / "model.blend"
    check_output = result.get("check_output", "")
    check_ok = result.get("check_rc", 0) == 0 and "geometry OK" in check_output
    layers["contract"] = {
        "ran": True, "caught": not check_ok,
        "detail": "" if check_ok else (
            (jg.contract_reason(check_output) or "contract failed")),
        "kind": "" if check_ok else _contract_kind(check_output),
        "seconds": round(result.get("check_s", 0.0), 2),
    }

    contract = contracts.get(course)
    if contract:
        t0 = time.perf_counter()
        probe, _dt, err = aim.probe_model(blender, model, folder / "structure_probe.json")
        problems = [f"probe failed: {err}"] if probe is None else aim.structure_problems(probe, contract)
        layers["structure"] = {
            "ran": True, "caught": bool(problems),
            "detail": problems[0][:300] if problems else "",
            "seconds": round(time.perf_counter() - t0, 2),
        }

    probes = _load_probes(course)
    if probes:
        t0 = time.perf_counter()
        details = []
        try:
            wire, snaps = jg._load_export(folder, course)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            details.append({"id": "(export)", "ok": False, "message": f"snapshot unreadable: {exc}"})
        else:
            for pid, spec in probes.items():
                out = evaluate_probe(wire, snaps, lesson, spec)
                details.append({"id": pid, "ok": out["ok"], "message": out["message"]})
        failed = [d for d in details if not d["ok"]]
        layers["judgment"] = {
            "ran": True, "caught": bool(failed),
            "detail": "; ".join(f"{d['id']}: {d['message']}" for d in failed)[:300],
            "probes": details,
            "seconds": round(time.perf_counter() - t0, 2),
        }

    vessel_evidence = ROOT / "courses" / course / "vessel_evidence.py"
    if vessel_evidence.exists() and model.exists():
        t0 = time.perf_counter()
        probe_path = folder / "vessel_probe.json"
        r1, _ = _run([blender, "-b", model, "--python-exit-code", "1",
                      "--python", ROOT / "courses" / course / "vessel_probe.py", "--", probe_path])
        if r1.returncode != 0 or not probe_path.exists():
            layers["vessel"] = {"ran": True, "caught": True,
                                "detail": "vessel probe failed: " + (r1.stderr or r1.stdout)[-200:],
                                "seconds": round(time.perf_counter() - t0, 2)}
        else:
            r2, _ = _run([sys.executable, vessel_evidence, probe_path])
            caught = r2.returncode != 0
            detail = ""
            if caught:
                detail = (r2.stderr or r2.stdout).strip().splitlines()[-1][:300]
            layers["vessel"] = {"ran": True, "caught": caught, "detail": detail,
                                "seconds": round(time.perf_counter() - t0, 2)}
    info["accepted"] = not any(layer["caught"] for layer in layers.values())
    return {"layers": layers, "info": info, "export_failed": False}


def _contract_kind(output):
    for line in reversed(output.splitlines()):
        if not line.startswith("ValueError:"):
            continue
        padded = " " + line + " "
        for key in ("size", "center", "modifiers", "topology", "symmetry", "ray",
                    "waist", "notch", "edges", "verts", "faces"):
            if f" {key} " in padded:
                return key
        return "other"
    return "unknown"


def evaluate(blender, defect, contracts, work_root):
    course = defect["course"]
    lesson = json.loads(COURSES[course].read_text(encoding="utf-8"))
    mutated = apply_edits(lesson, defect["edits"])
    folder = work_root / defect["id"]
    res = evaluate_layers(blender, course, mutated, folder, contracts)
    layers = res["layers"]
    valid = not res["export_failed"]
    caught_by = [name for name in LAYER_ORDER if layers.get(name, {}).get("caught")]
    return {
        "id": defect["id"], "course": course, "family": defect["family"],
        "description": defect["description"], "edits": [
            {"chapter": c, "from": old, "to": new} for c, old, new in defect["edits"]],
        "valid": valid,
        "export_ok": res["info"]["export_ok"],
        "layers": layers,
        "caught_by": caught_by,
        "survived": bool(valid and not caught_by),
        "elapsed_s": round(res["info"]["export_s"] + res["info"]["check_s"], 2),
        **({"export_error": res["info"].get("export_error", "")} if not valid else {}),
    }


def evaluate_control(blender, course, contracts, work_root):
    lesson = json.loads(COURSES[course].read_text(encoding="utf-8"))
    folder = work_root / (course + "-control")
    res = evaluate_layers(blender, course, lesson, folder, contracts)
    return {"accepted": res["info"]["accepted"], "export_ok": res["info"]["export_ok"],
            "layers": {name: {"ran": l.get("ran"), "caught": l.get("caught"), "detail": l.get("detail", "")}
                       for name, l in res["layers"].items()}}


def build_report(defects_results, controls):
    valid = [d for d in defects_results if d["valid"]]
    caught = [d for d in valid if d["caught_by"]]
    survived = [d for d in valid if d["survived"]]
    families = {}
    for d in valid:
        fam = families.setdefault(d["family"], {"total": 0, "caught": 0, "survived": []})
        fam["total"] += 1
        if d["caught_by"]:
            fam["caught"] += 1
        else:
            fam["survived"].append(d["id"])
    by_layer = {}
    for layer in LAYER_ORDER:
        ran = [d for d in valid if d["layers"].get(layer, {}).get("ran")]
        hit = [d for d in ran if d["layers"][layer].get("caught")]
        by_layer[layer] = {"ran": len(ran), "caught": len(hit),
                           "ids": [d["id"] for d in hit]}
    return {
        "schema": 1,
        "generated_by": "scripts/novel_defect_bench.py",
        "layers": list(LAYER_ORDER),
        "defects": defects_results,
        "controls": controls,
        "summary": {
            "total": len(defects_results), "valid": len(valid),
            "invalid": len(defects_results) - len(valid),
            "caught": len(caught), "survived": [d["id"] for d in survived],
            "caught_by": {d["id"]: d["caught_by"] for d in valid},
            "families": families, "by_layer": by_layer,
            "control_accepted": {c: v["accepted"] for c, v in controls.items()},
        },
    }


def render_markdown(report):
    defects = report["defects"]
    s = report["summary"]
    lines = [
        "# 未见过结构缺陷基线",
        "",
        "[项目首页](../README.md) · [文档索引](INDEX.md) · [语义台账](SEMANTICS-LEDGER.md)",
        "",
        "> **当前事实源（基准快照）**：由 `python3 scripts/novel_defect_bench.py --write` 在真实",
        "> Blender 5.2.5 上跑出；`tests/test_novel_defect_bench.py` 校验本文件与 JSON 一致、且汇总数字与明细一致。",
        "> 每项缺陷都是对课程 JSON 的步骤命令编辑，并依次通过现有全部验收层：`contract`（`engine/check.py`）、",
        "> `structure`（`geometry_intent` + 结构契约）、`judgment`（判断卡全部探针）、`vessel`（器皿证据契约）。",
        "",
        "## 读取方式",
        "",
        "- `拦截` 表示至少一层拒绝；`存活` 表示在全部适用层都通过（未登记缺陷的真盲区或容差内漂移）。",
        "- `contract.kind` 是 `engine/check.py` 第一个拒绝关键字（size/center/rays/symmetry/topology/...）。",
        "- 每门课的未修改控制组都通过同一套层且必须 `accepted=true`。",
        "",
        "## 边界说明",
        "",
        "- 这是 10 项手工挑选的缺陷探针快照，不是随机抽样：比例用于对照各层能力，不代表线上缺陷分布。",
        "- 所有缺陷只改课程步骤命令，不改导出器、引擎或验收代码；无效导出单列，不计入拦截率。",
        "- `存活` 不等于必须立刻修：容差内漂移（如 0.2 mm 壁厚、15 mm 内位移、倒角外观参数）可能是",
        "  有意的宽容；但无规则课程（chair 等）或非语义控制环的形变属于真盲区，应优先补语义约束。",
        "",
        "## 缺陷 × 验收层矩阵",
        "",
        "| 缺陷 | 课程 | 族 | 导出 | contract | structure | judgment | vessel | 结论 | 说明 |",
        "| --- | --- | --- | :-: | :-: | :-: | :-: | :-: | --- | --- |",
    ]
    def cell(d, layer):
        l = d["layers"].get(layer)
        if not l or not l.get("ran"):
            return "—"
        if l.get("caught"):
            extra = f" ({l['kind']})" if l.get("kind") else ""
            return "拦截" + extra
        return "通过"

    for d in defects:
        if not d["valid"]:
            verdict = "无效导出"
        elif d["survived"]:
            verdict = "存活"
        else:
            verdict = "拦截 via " + "+".join(d["caught_by"])
        lines.append(
            f"| `{d['id']}` | {d['course']} | {d['family']} | {'✓' if d['export_ok'] else '✗'} | "
            f"{cell(d, 'contract')} | {cell(d, 'structure')} | {cell(d, 'judgment')} | {cell(d, 'vessel')} | "
            f"{verdict} | {d['description']} |")
    lines += [
        "",
        "## 汇总",
        "",
        f"共 {s['total']} 项缺陷，{s['valid']} 项有效导出（{s['invalid']} 项无效），"
        f"被至少一层拦截 **{s['caught']}/{s['valid']}**，存活 **{len(s['survived'])}** 项。",
        "",
        "| 验收层 | 运行数 | 拦截数 | 拦截的缺陷 |",
        "| --- | ---: | ---: | --- |",
    ]
    for layer in report["layers"]:
        row = s["by_layer"][layer]
        lines.append(f"| `{layer}` | {row['ran']} | {row['caught']} | " +
                     ("、".join(f"`{i}`" for i in row["ids"]) or "—") + " |")
    lines += [
        "",
        "| 缺陷族 | 总数 | 拦截 | 存活 |",
        "| --- | ---: | ---: | --- |",
    ]
    for fam, row in s["families"].items():
        lines.append(f"| `{fam}` | {row['total']} | {row['caught']} | " +
                     ("、".join(f"`{i}`" for i in row["survived"]) or "—") + " |")
    lines += [
        "",
        "## 盲区记录（存活项）",
        "",
    ]
    if not s["survived"]:
        lines.append("本轮没有存活缺陷。")
    for d in defects:
        if d["valid"] and d["survived"]:
            ran = [name for name in report["layers"] if d["layers"].get(name, {}).get("ran")]
            lines.append(f"- `{d['id']}`（{d['course']} / {d['family']}）：通过了 {'、'.join(ran)} 全部层。")
    lines += [
        "",
        "## 控制组",
        "",
        "| 课程 | 导出 | 全部层通过 |",
        "| --- | :-: | :-: |",
    ]
    for course, ctrl in report["controls"].items():
        lines.append(f"| {course} | {'✓' if ctrl['export_ok'] else '✗'} | "
                     f"{'是' if ctrl['accepted'] else '否'} |")
    lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--defect", action="append", help="run only these defect ids (controls still run for their courses)")
    ap.add_argument("--json", default=REPORT_JSON)
    ap.add_argument("--markdown", default=REPORT_MD)
    ap.add_argument("--write", action="store_true", help=f"write {REPORT_JSON} and {REPORT_MD}")
    args = ap.parse_args()
    blender = find_blender()
    contracts = json.loads(CONTRACTS.read_text(encoding="utf-8"))
    selected = list(DEFECTS)
    if args.defect:
        wanted = set(args.defect)
        selected = [d for d in DEFECTS if d["id"] in wanted]
        missing = wanted - {d["id"] for d in selected}
        if missing:
            raise SystemExit(f"unknown defect ids: {sorted(missing)}")
    results = []
    controls = {}
    with tempfile.TemporaryDirectory(prefix="novel-defect-") as td:
        root = Path(td)
        for course in sorted({d["course"] for d in selected}):
            t0 = time.perf_counter()
            controls[course] = evaluate_control(blender, course, contracts, root)
            print(f"[control] {course} accepted={controls[course]['accepted']} "
                  f"({time.perf_counter() - t0:.1f}s)", flush=True)
        for defect in selected:
            t0 = time.perf_counter()
            row = evaluate(blender, defect, contracts, root)
            results.append(row)
            verdict = "INVALID" if not row["valid"] else ("SURVIVED" if row["survived"] else "CAUGHT " + "+".join(row["caught_by"]))
            details = "; ".join(
                f"{name}:{l.get('detail') or l.get('kind') or ''}" for name, l in row["layers"].items() if l.get("caught"))
            print(f"[{row['id']}] {verdict} ({time.perf_counter() - t0:.1f}s) {details[:220]}", flush=True)
    report = build_report(results, controls)
    if args.write:
        (ROOT / REPORT_JSON).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (ROOT / REPORT_MD).write_text(render_markdown(report), encoding="utf-8")
        print("wrote", REPORT_JSON, REPORT_MD)
    if args.json and args.json != REPORT_JSON:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.markdown and args.markdown != REPORT_MD:
        Path(args.markdown).write_text(render_markdown(report), encoding="utf-8")
    s = report["summary"]
    print(json.dumps({"valid": s["valid"], "caught": s["caught"], "survived": s["survived"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()