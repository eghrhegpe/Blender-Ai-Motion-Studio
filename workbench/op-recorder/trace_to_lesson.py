"""Turn a recorded trace into a lesson the engine can replay (the missing link in §7).

Pure Python, no `bpy`: it consumes the trace JSON from `recorder.py`, maps every
call onto the 68-token vocabulary through `vocab_map`, and emits a course JSON
that `engine/native_replay.py` accepts.

Unmappable calls are a hard error, never a silent drop: a lesson that quietly
loses a step is worse than a conversion that refuses.

    python3 workbench/op-recorder/trace_to_lesson.py trace.json lesson.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vocab_map


def num(x):
    """Format a float the way the engine's command grammar accepts it."""
    text = f"{round(float(x), 4):.4f}".rstrip("0").rstrip(".")
    if text in ("", "-0"):
        return "0"
    return text


def step_to_cmd(step):
    """One recorded call -> one vocabulary command, or raise with the reason."""
    cmd, note = vocab_map.cmd_for(step)
    if not cmd:
        raise ValueError(f'step {step["id"]} has no vocabulary command ({note})')
    kw = step.get("kwargs", {})
    row = {}

    if cmd == "CYL":
        n = int(kw.get("vertices", 32))
        if n not in range(3, 257):
            raise ValueError(f"cylinder vertices out of range: {n}")
        row["vertices"] = n
    elif cmd == "CIRC":
        n = int(kw.get("vertices", 32))
        row["vertices"] = n
    elif cmd == "BEVEL":
        row["cmd"] = f'BEVEL {num(kw.get("offset", 0.06))} {int(kw.get("segments", 1))}'
    elif cmd == "SUB":
        row["cmd"] = f'SUB {int(kw.get("levels", 1))}' if "levels" in kw else "SUB 1"
    elif cmd == "SOLID":
        raise ValueError("SOLID needs the thickness that was set outside the call; fold it first")
    elif cmd == "BEVMOD":
        raise ValueError("BEVMOD needs modifier values that were set outside the call; fold them first")
    elif cmd == "I":
        row["cmd"] = f'I {num(kw.get("thickness", 0.01))}'
    elif cmd in ("E", "G", "S"):
        params = kw.get("TRANSFORM_OT_translate", {}) if cmd == "E" else kw
        neutral = 1 if cmd == "S" else 0
        value = params.get("value", ())
        if len(value) != 3 or any(float(num(v)) != v for v in value):
            raise ValueError(f"{cmd}: missing vector or lossy numeric conversion")
        axes = [(axis, v) for axis, v in zip("XYZ", value) if v != neutral]
        if cmd == "S" and len(set(value)) == 1:
            row["cmd"] = f"S {num(value[0])}"
        elif len(axes) == 1:
            axis, v = axes[0]
            row["cmd"] = f"{cmd} {axis} {num(v)}"
        else:
            raise ValueError(f"{cmd}: cannot represent vector {value} in one command")
    elif cmd in ("TOR", "ADD", "PLANE", "SMOOTH", "APPLY", "MODAPPLY", "TAB", "EXIT", "ALL", "DESEL"):
        pass  # parameterless in the vocabulary
    else:
        raise ValueError(f"cmd {cmd} has no trace->lesson rule yet")
    row["cmd"] = row.get("cmd", cmd)
    return row


PREP = ("object.select_all", "object.delete", "mesh.select_all")


def strip_prep(steps):
    """Drop the leading clear-scene calls: a lesson already starts from an empty scene."""
    i = 0
    while i < len(steps) and steps[i]["id"] in ("object.select_all", "object.delete"):
        i += 1
        if steps[i - 1]["id"] == "object.delete":
            break
    return steps[i:], i


def drop_redundant_modes(body):
    """The engine rejects EXIT outside edit mode: a trace's no-op mode calls must go.

    Tracking the mode is state a trace does not annotate, so the converter has to
    rebuild it -- the same reason a raw log is not a lesson.
    """
    kept, mode, dropped = [], "OBJECT", 0
    for step in body:
        row = step_to_cmd(step)
        if row["cmd"] == "TAB":
            if mode == "EDIT":
                dropped += 1
                continue
            mode = "EDIT"
        elif row["cmd"] == "EXIT":
            if mode == "OBJECT":
                dropped += 1
                continue
            mode = "OBJECT"
        kept.append((step, row))
    return kept, dropped


def lesson_from_trace(payload, title="Recorded session"):
    steps = []
    body, dropped = strip_prep(payload["steps"])
    body, redundant = drop_redundant_modes(body)
    for i, (step, row) in enumerate(body):
        # A trace carries no intent, so the title is a placeholder -- exactly the half
        # of a lesson that cannot be recorded (see docs/OP-RECORDER-SPIKE.md section 6).
        row["title"] = f'第 {i + 1} 步：{row["cmd"]}'
        steps.append(row)
    return {
        "title": title,
        "color": [0.85, 0.58, 0.35],
        "view": [30, 22],
        "chapters": [{"title": "录制会话", "prep": "空场景", "result": f"由 {len(steps)} 步录制得到",
                      "steps": steps}],
    }


def main():
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    payload = json.loads(src.read_text(encoding="utf-8"))
    lesson = lesson_from_trace(payload, title=src.stem)
    _, dropped = strip_prep(payload["steps"])
    _, redundant = drop_redundant_modes(strip_prep(payload["steps"])[0])
    dst.write_text(json.dumps(lesson, indent=1, ensure_ascii=False), encoding="utf-8")
    cmds = [s["cmd"] for s in lesson["chapters"][0]["steps"]]
    print("LESSON", len(cmds), "steps ->", dst, "prep_dropped", dropped,
          "redundant_modes", redundant)
    print("CMDS", cmds)


if __name__ == "__main__":
    main()