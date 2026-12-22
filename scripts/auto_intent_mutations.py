#!/usr/bin/env python3
"""Cross-course structural intent gate + automatic mutant generator.

For each formal course (lamp V3, short-sleeve T-shirt D, formal FILL goblet):
  1. build the unmodified course (control) and require it to be accepted
     (false-rejection check);
  2. auto-generate course-appropriate wrong lessons from the lesson commands
     themselves (remove structural steps, thin shell modifiers, perturb the
     first placement/scale), export them with the production exporter;
  3. a valid mutant (export succeeds) is rejected when either engine/check.py
     fails or the generic structure contract (scripts/course_structure_contracts.json)
     rejects the probed object structure.

Reports valid-mutant rejection rate, correct-model false-rejection rate, stage
timings, and any survived mutants (contract gaps).  No course probe is copied:
structure recognition lives in engine.geometry_intent and is invoked through
scripts/course_structure_probe.py for every course.

Usage:
  python3 scripts/auto_intent_mutations.py --json build/topology-report/auto-intent.json
"""
import argparse
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT))
from toolchain import find_blender  # noqa: E402
from engine import geometry_intent as gi  # noqa: E402

COURSES = {
    "lamp": ROOT / "courses/lamp/lamp.json",
    "tshirt-d": ROOT / "courses/tshirt-d/tshirt-d.json",
    "goblet": ROOT / "courses/goblet/goblet.json",
}
CONTRACTS = ROOT / "scripts/course_structure_contracts.json"

# Generic structural command priority (not course-specific).
REMOVE_PRIORITY = ("FILL", "DELETE_FACE", "DEL", "MIRROR", "MODUP", "MODAPPLY",
                   "SOLID", "SOLIDIFY", "SUB", "BEND", "BEVMOD", "ROUND")
MAX_MUTANTS_PER_COURSE = 6


def run_cmd(cmd, timeout=240):
    t0 = time.perf_counter()
    r = subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return r, time.perf_counter() - t0


def export_lesson(blender, lesson_path):
    r, dt = run_cmd([blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                     "--python", ROOT / "engine/export.py", "--", lesson_path])
    model = lesson_path.parent / "output" / lesson_path.stem / "model.blend"
    return r, dt, model if (r.returncode == 0 and model.exists()) else None


def check_lesson(lesson_path):
    r, dt = run_cmd([sys.executable, ROOT / "engine/check.py", lesson_path])
    return r, dt


def probe_model(blender, model, out_json):
    r, dt = run_cmd([blender, "-b", model, "--python-exit-code", "1",
                     "--python", ROOT / "scripts/course_structure_probe.py", "--", out_json])
    if r.returncode != 0 or not out_json.exists():
        return None, dt, (r.stdout + r.stderr)[-800:]
    return json.loads(out_json.read_text(encoding="utf-8")), dt, None


def structure_problems(probe, contract):
    problems = []
    for name, c in contract["objects"].items():
        entry = probe["objects"].get(name)
        if entry is None:
            problems.append(f"{name}: object missing (found {list(probe['objects'])})")
            continue
        problems += gi.check_object_entry(entry, c, name)
    return problems


def first_reason(check_r, problems):
    if check_r.returncode != 0:
        text = (check_r.stdout + check_r.stderr).strip().splitlines()
        for line in reversed(text):
            if line.startswith("ValueError:") or "Traceback" not in line and line.strip():
                return "check: " + line.strip()[:160]
        return "check: failed"
    if problems:
        return "structure: " + problems[0][:160]
    return None


def _chapter(lesson, index):
    return lesson["chapters"][index]


def _replace_cmd(chapter, old, new):
    hits = [s for s in chapter["steps"] if s.get("cmd") == old]
    if not hits:
        raise ValueError(f"step {old!r} not found")
    hits[0]["cmd"] = new


def gen_remove_steps(lesson):
    """Remove one occurrence of each structural command, by generic priority."""
    found = {}
    for ci, ch in enumerate(lesson["chapters"]):
        for si, st in enumerate(ch["steps"]):
            tok = st["cmd"].split()[0]
            found.setdefault(tok, (ci, si, st["cmd"]))
    out = []
    for tok in REMOVE_PRIORITY:
        if tok not in found:
            continue
        ci, si, cmd = found[tok]

        def make(ci=ci, si=si):
            les = copy.deepcopy(lesson)
            del les["chapters"][ci]["steps"][si]
            return les
        out.append((f"remove-{tok.lower()}", f"remove structural step {cmd!r}", make))
    return out


def gen_thin_modifier(lesson):
    for ci, ch in enumerate(lesson["chapters"]):
        for si, st in enumerate(ch["steps"]):
            toks = st["cmd"].split()
            if toks[0] in ("SOLID", "SOLIDIFY") and len(toks) >= 2:
                try:
                    val = float(toks[1])
                except ValueError:
                    continue
                new_val = max(0.0002, val * 0.1)

                def make(ci=ci, si=si, new_val=new_val):
                    les = copy.deepcopy(lesson)
                    toks2 = les["chapters"][ci]["steps"][si]["cmd"].split()
                    toks2[1] = f"{new_val:g}"
                    les["chapters"][ci]["steps"][si]["cmd"] = " ".join(toks2)
                    return les
                return [(f"thin-{toks[0].lower()}", f"{st['cmd']} -> thickness x0.1 ({new_val:g})", make)]
    return []


def gen_perturb_first(lesson, word, factor, tag):
    for ci, ch in enumerate(lesson["chapters"]):
        for si, st in enumerate(ch["steps"]):
            toks = st["cmd"].split()
            if toks[0] != word or len(toks) < 2:
                continue
            try:
                val = float(toks[1])
            except ValueError:
                continue
            if abs(val) < 1e-9:
                continue
            new_val = val * factor

            def make(ci=ci, si=si, new_val=new_val):
                les = copy.deepcopy(lesson)
                toks2 = les["chapters"][ci]["steps"][si]["cmd"].split()
                toks2[1] = f"{new_val:.4g}"
                les["chapters"][ci]["steps"][si]["cmd"] = " ".join(toks2)
                return les
            return [(f"{tag}-{word.lower()}", f"{st['cmd']} -> {word} {new_val:.4g}", make)]
    return []


def gen_shift_z(lesson):
    for ci, ch in enumerate(lesson["chapters"]):
        for si, st in enumerate(ch["steps"]):
            toks = st["cmd"].split()
            if toks[:2] == ["G", "Z"] and len(toks) >= 3:
                try:
                    val = float(toks[2])
                except ValueError:
                    continue
                new_val = val + 0.10

                def make(ci=ci, si=si, new_val=new_val):
                    les = copy.deepcopy(lesson)
                    toks2 = les["chapters"][ci]["steps"][si]["cmd"].split()
                    toks2[2] = f"{new_val:g}"
                    les["chapters"][ci]["steps"][si]["cmd"] = " ".join(toks2)
                    return les
                return [(f"shift-z-{ci + 1}", f"{st['cmd']} -> G Z {new_val:g} (+0.10 m)", make)]
    return []


def generate_mutants(lesson):
    cands = gen_remove_steps(lesson)
    cands += gen_thin_modifier(lesson)
    cands += gen_shift_z(lesson)
    cands += gen_perturb_first(lesson, "S", 0.7, "shrink")
    seen = set()
    out = []
    for mid, desc, fn in cands:
        if mid in seen:
            continue
        seen.add(mid)
        out.append((mid, desc, fn))
    return out


def evaluate_course(blender, course, lesson_path, contract, root):
    case = root / course
    src = json.loads(Path(lesson_path).read_text(encoding="utf-8"))
    src_path = case / "control" / f"{course}.json"
    src_path.parent.mkdir(parents=True, exist_ok=True)
    src_path.write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")

    exp, t_exp, model = export_lesson(blender, src_path)
    if model is None:
        return {"course": course, "control_export_ok": False,
                "error": (exp.stdout + exp.stderr)[-800:]}
    chk, t_chk = check_lesson(src_path)
    probe, t_probe, perr = probe_model(blender, model, case / "control" / "probe.json")
    control_problems = [] if probe is None else structure_problems(probe, contract)
    if probe is None:
        control_problems = [f"probe failed: {perr}"]
    if chk.returncode != 0:
        control_problems.insert(0, "check failed: " + (chk.stdout + chk.stderr)[-300:])
    control = {
        "export_s": round(t_exp, 2), "check_s": round(t_chk, 2), "probe_s": round(t_probe, 2),
        "export_ok": True, "check_ok": chk.returncode == 0,
        "structure_ok": not control_problems,
        "false_rejected": bool(control_problems),
        "problems": control_problems,
    }

    gens = generate_mutants(src)
    rows = []
    valid_count = 0
    for mid, desc, fn in gens:
        if valid_count >= MAX_MUTANTS_PER_COURSE:
            break
        lesson = fn()
        mpath = case / "mutants" / mid / f"{course}.json"
        mpath.parent.mkdir(parents=True, exist_ok=True)
        mpath.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
        exp, t_exp, model = export_lesson(blender, mpath)
        if model is None:
            rows.append({"id": mid, "description": desc, "valid": False,
                         "export_s": round(t_exp, 2),
                         "export_output": (exp.stdout + exp.stderr)[-400:]})
            continue
        chk, t_chk = check_lesson(mpath)
        probe, t_probe, perr = probe_model(blender, model, mpath.parent / "probe.json")
        problems = [f"probe failed: {perr}"] if probe is None else structure_problems(probe, contract)
        check_ok = chk.returncode == 0
        rejected = (not check_ok) or bool(problems)
        valid_count += 1
        rows.append({
            "id": mid, "description": desc, "valid": True,
            "export_s": round(t_exp, 2), "check_s": round(t_chk, 2), "probe_s": round(t_probe, 2),
            "check_ok": check_ok, "structure_ok": not problems,
            "rejected": rejected, "reason": first_reason(chk, problems),
        })
    valid = [r for r in rows if r["valid"]]
    rejected = [r for r in valid if r["rejected"]]
    return {
        "course": course, "control": control, "mutants": rows,
        "summary": {
            "generated": len(rows), "valid": len(valid), "invalid_export": len(rows) - len(valid),
            "rejected": len(rejected),
            "valid_rejection_rate": round(len(rejected) / len(valid), 4) if valid else None,
            "survived": [r["id"] for r in valid if not r["rejected"]],
        },
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", default=str(ROOT / "build/topology-report/auto-intent.json"))
    ap.add_argument("--course", choices=sorted(COURSES), action="append")
    args = ap.parse_args()
    blender = find_blender()
    contracts = json.loads(CONTRACTS.read_text(encoding="utf-8"))
    results = []
    with tempfile.TemporaryDirectory(prefix="auto-intent-") as td:
        root = Path(td)
        for course in (args.course or list(COURSES)):
            t0 = time.perf_counter()
            res = evaluate_course(blender, course, COURSES[course], contracts[course], root)
            res["total_s"] = round(time.perf_counter() - t0, 2)
            results.append(res)
            print(f"[{course}] control accepted={res['control'].get('structure_ok') and res['control'].get('check_ok')} "
                  f"mutants={res['summary']['rejected']}/{res['summary']['valid']} valid rejected "
                  f"(invalid_export={res['summary']['invalid_export']}, {res['total_s']}s)", flush=True)
            for r in res["mutants"]:
                if r["valid"]:
                    print(f"   {'REJ' if r['rejected'] else 'SURVIVED'} {r['id']}: {r['reason']}", flush=True)
                else:
                    print(f"   INVALID {r['id']}", flush=True)
    report = {"schema": 1, "engine": "engine.geometry_intent + scripts/course_structure_probe.py",
              "contracts": str(CONTRACTS.relative_to(ROOT)), "courses": results}
    out = Path(args.json)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
