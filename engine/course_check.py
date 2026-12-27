"""Blender-free static preflight for a course source (`studio.py check <id>`).

The course compiler ``engine/scene.py`` stays the single authority for command
syntax, defaults, mode transitions and chapter-expect schema.  This module runs
that compiler on a private temporary copy of the course (nothing is written
under ``courses/<id>/output/``) and turns its failure into a step-level message
with the legal syntax from ``engine/command_catalog.py``.

On top of the compiler it verifies object references that otherwise only fail
inside Blender when the scene is evaluated: ``PICK`` targets, chapter ``expect``
object names, duplicate ``object`` names and ``colors`` keys.  Geometry values
and frames are NOT evaluated here: run ``studio.py preview <id>`` for that.
"""
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import command_catalog
from errors import extract_cause
from procedural_contract import in_repo, load_bound

COMPILER = Path(__file__).with_name("scene.py")

PRIMITIVE_OBJECTS = {"ADD": "Cube", "CYL": "Cylinder", "TOR": "Torus",
                     "CIRC": "Circle", "PLANE": "Plane"}
NAME_TAKERS = set(PRIMITIVE_OBJECTS) | {"D", "SEP", "SPLIT"}
STEP_ERROR = re.compile(r"^Invalid step (\d+) \(chapter (\d+)\): (.*)$")
CHAPTER_ERROR = re.compile(r"^Invalid chapter (\d+)(?: (expect|relations))?: (.*)$")
MODE_EDIT = re.compile(r"^Check edit mode before ([A-Z][A-Z0-9_]*) \(step (\d+): (.*)\)$")
MODE_OBJECT = re.compile(r"^([A-Z][A-Z0-9_]*) needs Object Mode \(step (\d+): (.*)\)$")
FINISH_EXIT = re.compile(r"^Finish with EXIT \(step (\d+): (.*) is still in edit mode\)$")

DOC_POINTER = "docs/COMMAND-QUICKREF.md（全部动词一页表）；字段全表见 docs/COMMANDS.md"


def _read_course(source):
    """Return (data, error_message) for the course JSON file."""
    try:
        raw = Path(source).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        return None, f"cannot read course {Path(source).name}: {exc}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return None, f"Invalid JSON in {Path(source).name} at line {exc.lineno}, column {exc.colno}: {exc.msg}"
    return data, None


def compile_error(source):
    """Run engine/scene.py on a temporary copy; return its cause line or None."""
    raw = Path(source).read_text(encoding="utf-8-sig")
    with tempfile.TemporaryDirectory(prefix="course-check-") as tmp:
        copy = Path(tmp) / Path(source).name
        copy.write_text(raw, encoding="utf-8")
        try:
            proc = subprocess.run([sys.executable, "-X", "utf8", str(COMPILER), str(copy)],
                                  capture_output=True, encoding="utf-8", timeout=120)
        except subprocess.TimeoutExpired:
            return "compiler did not finish within 120 s"
    if proc.returncode == 0:
        return None
    output = (proc.stderr or "") + "\n" + (proc.stdout or "")
    cause = extract_cause(output)
    if cause:
        return cause.strip().splitlines()[-1]
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    return lines[-1] if lines else f"compiler exited with status {proc.returncode}"


def _steps_by_number(chapters):
    """Yield (1-based global step number, 1-based chapter number, 1-based step-in-chapter, step)."""
    number = 0
    for ci, chapter in enumerate(chapters, 1):
        steps = chapter.get("steps") if isinstance(chapter, dict) else None
        for si, step in enumerate(steps if isinstance(steps, list) else [], 1):
            number += 1
            yield number, ci, si, step


def _step_context(number, data):
    chapters = data.get("chapters") if isinstance(data, dict) else None
    if not isinstance(chapters, list):
        return None
    for n, ci, si, step in _steps_by_number(chapters):
        if n == number:
            return {"number": n, "chapter": ci, "local": si,
                    "step": step if isinstance(step, dict) else {}}
    return None


def _step_block(ctx, reason, op=None):
    lines = []
    step = ctx["step"] if ctx else {}
    cmd = str(step.get("cmd", "")).strip() if isinstance(step, dict) else ""
    title = str(step.get("title", "")).strip() if isinstance(step, dict) else ""
    op = op or (cmd.split()[0] if cmd.split() else "")
    if ctx:
        lines.append(f"第 {ctx['number']} 步（章 {ctx['chapter']} 第 {ctx['local']} 步）「{title}」 cmd: {cmd}")
    lines.append(f"原因：{reason}")
    row = command_catalog.BY_NAME.get(op)
    if row:
        lines.append(f"合法写法：`{row['syntax']}`；{row['defaults']}")
        lines.append(f"要点：{row['note']}" + (f"；步骤 expect：{row['expect']}" if row["expect"] else ""))
        lines.append(f"模式：{row['mode']}")
    elif op:
        lines.append(f"未知命令 {op}：不在引擎命令表里；合法命令见 {DOC_POINTER}")
    return "\n".join(lines)


def _reason_hints(reason):
    lowered = reason.lower()
    hints = []
    if "check hints" in lowered:
        hints.append("hints 条数必须等于按键行数：省略 hints 让引擎给默认值，或按示例课程补齐同样多的条目")
    if "check edit mode" in lowered or "still in edit mode" in lowered:
        hints.append("编辑模式命令必须夹在 TAB 与 EXIT 之间（速查表“模式”列：物体 / 编辑 / 两用）")
    if "needs object mode" in lowered:
        hints.append("这条命令只能在物体模式执行：先 EXIT 回到物体模式再做它（速查表“模式”列）")
    if "near" in lowered:
        hints.append("near 是局部包围盒归一化坐标 [-1,1]（最小/居中/最大 = -1/0/1）；只有 VERT/EDGE/FACE 支持多目标数组")
    return hints


def explain_compile_error(message, data):
    """Turn one raw compiler cause into (message, hint) with legal-writing guidance."""
    retry = "改完重跑 python studio.py check <id>；" + DOC_POINTER
    match = STEP_ERROR.match(message)
    if match:
        ctx = _step_context(int(match.group(1)), data)
        reason = match.group(3)
        text = _step_block(ctx, reason) if ctx else f"第 {match.group(1)} 步（章 {match.group(2)}）\n原因：{reason}"
        hints = _reason_hints(message) + [retry]
        return text, "；".join(hints[:2])
    for pattern, reason_prefix, extra_hint in (
            (MODE_EDIT, "只能在编辑模式执行", "在这条命令前加 TAB，结束处补 EXIT"),
            (MODE_OBJECT, "只能在物体模式执行", "先 EXIT 回到物体模式再做它")):
        mode = pattern.match(message)
        if mode:
            op, number = mode.group(1), int(mode.group(2))
            ctx = _step_context(number, data)
            text = _step_block(ctx, f"{reason_prefix}（{message}）", op=op)
            hints = _reason_hints(message) + [extra_hint, retry]
            return text, "；".join(hints[:2])
    finish = FINISH_EXIT.match(message)
    if finish:
        ctx = _step_context(int(finish.group(1)), data)
        text = _step_block(ctx, f"课程结束时仍停留在编辑模式（{message}）", op="EXIT")
        hints = _reason_hints(message) + ["在课程最后补一条 EXIT", retry]
        return text, "；".join(hints[:2])
    chapter = CHAPTER_ERROR.match(message)
    if chapter:
        kind, detail = chapter.group(2), chapter.group(3)
        if kind == "relations":
            return (f"第 {chapter.group(1)} 章写法错误：{detail}",
                    "章节 relations 是同章对象间的表面距离契约：contact 需要 tol，gap 需要 min/max，"
                    "clearance 需要 min；对象名必须在章末存在；" + DOC_POINTER)
        return (f"第 {chapter.group(1)} 章写法错误：{detail}",
                "章节 expect 以物体名为键，字段只支持 size/center/tol/frame/symmetric/waist/notch/modifiers/rays/topology/form；"
                + DOC_POINTER)
    return message, "按报错修正课程 JSON 后重跑 python studio.py check <id>；" + DOC_POINTER


PROCEDURAL = "procedural"


def procedural_issues(data, source):
    """Checks for a course whose steps come from a build script, not from `cmd`.

    The lesson is still the teaching contract: every chapter must point at a real
    line of a real script, and the chapter times must stay inside the film. What it
    cannot check here is whether the geometry matches - that needs the builder, and
    the builder is what produced the film in the first place.
    """
    issues = []
    source = Path(source).resolve()
    repo = source.parents[2]

    def error(message, hint):
        issues.append({"level": "error", "message": message, "hint": hint})

    def warning(message, hint):
        issues.append({"level": "warning", "message": message, "hint": hint})

    hint = "使用原始构建事件、拍摄时间轴、构建脚本和影片重新运行 tools/import_build_film.py"
    if "evidence" in data or any((source.parent / name).exists() for name in ("events.json", "timeline.json")):
        try:
            report = load_bound(source)
            if not report["media_verified"]:
                warning("程序化记录与源码已核验，但本地无影片，尚未校验影片 SHA-256", hint)
            elif not report["media_metrics_verified"]:
                warning("影片 SHA-256 已核验，但 ffprobe 不可用，未核验实际帧数/帧率/时长", hint)
        except (OSError, ValueError, SyntaxError, KeyError, TypeError, OverflowError) as exc:
            error(f"程序化证据校验失败：{exc}", hint)
        return issues

    # Historical summary-only courses remain readable/checkable. A successful
    # legacy preflight is not a verified event-to-frame binding.
    warning("旧程序化课程只有概要：缺少原始事件/时间轴/影片摘要，未验证同步或完整覆盖", hint)

    block = data.get("source") if isinstance(data, dict) else None
    script, entry = None, None
    if not isinstance(block, dict):
        error("kind=procedural 的课程缺 source（构建脚本）",
              "加 source: {\"script\": \"courses/<id>/<id>_build.py\", \"entry\": \"build\"}")
    else:
        script = block.get("script")
        entry = block.get("entry")
        if not isinstance(script, str) or not script:
            error("source.script 必须是相对仓库根的脚本路径",
                  "例如 courses/quarry-procedural/quarry-procedural_build.py")
        else:
            try:
                script = in_repo(repo, script)
                if not script.is_file():
                    raise ValueError(f"source.script 不存在：{script}")
            except ValueError as exc:
                error(str(exc), "使用仓库内真实构建脚本")
                script = None
        if not isinstance(entry, str) or not entry:
            error("source.entry 必须是脚本里的入口函数名", "例如 build")

    film = data.get("film") if isinstance(data, dict) else None
    seconds = 0.0
    if not isinstance(film, dict):
        error("kind=procedural 的课程缺 film（成片元信息）",
              "加 film: {\"file\": \"lesson.mp4\", \"seconds\": …, \"frames\": …, \"fps\": …}")
    else:
        seconds = film.get("seconds") if type(film.get("seconds")) in (int, float) and math.isfinite(film["seconds"]) else 0
        if seconds <= 0:
            error("film.seconds 必须大于 0", "填成片的秒数，例如 26.0")
        if type(film.get("frames")) is not int or film.get("frames", 0) <= 0:
            error("film.frames 必须是正整数", "填成片总帧数，例如 780")
        if type(film.get("fps")) is not int or film.get("fps", 0) <= 0:
            error("film.fps 必须是正整数", "一般是 30")

    chapters = data.get("chapters") if isinstance(data, dict) else None
    if not isinstance(chapters, list) or not chapters:
        error("kind=procedural 的课程至少要有 1 个章节", "章节由构建事件分组生成，至少一章")
        return issues

    last = -1.0
    for index, chapter in enumerate(chapters, 1):
        where = f"章 {index}"
        if not isinstance(chapter, dict):
            error(f"{where} 不是对象", "章节必须是 dict")
            continue
        title = chapter.get("title")
        if not isinstance(title, str) or not title.strip():
            error(f"{where} 缺 title", "章节标题会显示在时间轴上，例如「岩石 401–800」")
        at = chapter.get("at")
        if type(at) not in (int, float) or not math.isfinite(at) or at < 0:
            error(f"{where} 缺 at（该章首帧在成片中的秒数）", "用 tools/import_build_film.py 生成，不要手填")
        elif seconds and at > seconds:
            error(f"{where} 的 at={at}s 超出成片长度 {seconds}s", "重新导入，别手改")
        elif isinstance(at, (int, float)) and at < last:
            error(f"{where} 的 at={at}s 小于上一章（时间轴必须递增）", "重新导入，别手改")
        elif isinstance(at, (int, float)):
            last = at
        for key in ("count", "partsTo", "trianglesTo"):
            if type(chapter.get(key)) is not int or chapter.get(key, -1) < 0:
                error(f"{where} 的 {key} 必须是非负整数",
                      "count 是该章新增零件数，partsTo/trianglesTo 是章末累计")
        line = chapter.get("sourceLine")
        if type(line) is not int or line <= 0:
            error(f"{where} 的 sourceLine 必须是脚本里的行号", "重新导入，别手改")
        elif isinstance(script, Path) and script.is_file():
            total = len(script.read_text(encoding="utf8").splitlines())
            if line > total:
                error(f"{where} 的 sourceLine={line} 超出脚本行数 {total}", "重新导入，别手改")
    return issues


def reference_issues(data):
    """Object-reference checks the compiler does not perform. Returns list of dicts."""
    issues = []
    chapters = data.get("chapters") if isinstance(data, dict) else None
    if not isinstance(chapters, list):
        return issues

    def fresh(base, names):
        candidate, suffix = base, 1
        while candidate in names:
            candidate = f"{base}.{suffix:03d}"
            suffix += 1
        return candidate

    names = set()
    current = None
    for ci, chapter in enumerate(chapters, 1):
        steps = chapter.get("steps") if isinstance(chapter, dict) else None
        for si, step in enumerate(steps if isinstance(steps, list) else [], 1):
            if not isinstance(step, dict) or not isinstance(step.get("cmd"), str):
                continue
            parts = step["cmd"].split()
            if not parts:
                continue
            op, obj = parts[0], step.get("object")
            where = f"章 {ci} 第 {si} 步"
            if isinstance(obj, str) and obj and op not in NAME_TAKERS:
                issues.append({"level": "warning",
                               "message": f"{where} {op} 上的 object 字段不生效",
                               "hint": "object 只对会新建/改名物体的步骤有效：ADD/CYL/TOR/CIRC/PLANE/D/SEP/SPLIT"})
            if op in PRIMITIVE_OBJECTS:
                base = obj if isinstance(obj, str) and obj else PRIMITIVE_OBJECTS[op]
                if isinstance(obj, str) and obj in names:
                    issues.append({"level": "warning",
                                   "message": f"{where} 对象名 {obj!r} 重复：Blender 会把后一个自动改名",
                                   "hint": "换一个 object 名；或确认 chapter expect / PICK 引用的是哪一个（可用名字见下方对象清单）"})
                current = fresh(base, names)
                names.add(current)
            elif op == "D":
                base = obj if isinstance(obj, str) and obj else (current or "Cube")
                current = fresh(base, names)
                names.add(current)
            elif op in ("SEP", "SPLIT"):
                base = obj if isinstance(obj, str) and obj else ("裙腰" if op == "SEP" else "裙头")
                names.add(fresh(base, names))
            elif op == "PICK":
                target = parts[1] if len(parts) > 1 else ""
                if target and target not in names:
                    issues.append({"level": "error",
                                   "message": f"{where} PICK {target} 找不到对象（当前对象：{_names(names)}）",
                                   "hint": "PICK 的参数必须是已有对象名：原语/SEP/D/SPLIT 的 object 字段决定名字（未写时 ADD=Cube、CYL=Cylinder、TOR=Torus、CIRC=Circle、PLANE=Plane）"})
                elif target:
                    current = target
        expect = chapter.get("expect") if isinstance(chapter, dict) else None
        if isinstance(expect, dict):
            for key in expect:
                if isinstance(key, str) and key not in names:
                    issues.append({"level": "error",
                                   "message": f"章 {ci} 的 expect 引用了不存在的对象 {key!r}（本章结束时的对象：{_names(names)}）",
                                   "hint": "expect 的键是章末对象名；名字来自 ADD/CYL/TOR/CIRC/PLANE/D/SEP/SPLIT 的 object 字段"})
        relations = chapter.get("relations") if isinstance(chapter, dict) else None
        if isinstance(relations, list):
            for relation in relations:
                objects = relation.get("objects") if isinstance(relation, dict) else None
                for key in objects if isinstance(objects, list) else []:
                    if isinstance(key, str) and key not in names:
                        issues.append({"level": "error",
                                       "message": f"章 {ci} 的 relations 引用了不存在的对象 {key!r}（本章结束时的对象：{_names(names)}）",
                                       "hint": "relations 的 objects 必须是章末已有对象名；名字来自 ADD/CYL/TOR/CIRC/PLANE/D/SEP/SPLIT 的 object 字段"})
    colors = data.get("colors") if isinstance(data, dict) else None
    if isinstance(colors, dict):
        for key in colors:
            if isinstance(key, str) and key not in names:
                issues.append({"level": "warning",
                               "message": f"colors 里的 {key!r} 不会匹配任何对象（最终对象：{_names(names)}）",
                               "hint": "colors 的键使用章末对象名；删除该项或改成已有对象名"})
    return issues


def _names(names, limit=8):
    ordered = sorted(names)
    shown = ", ".join(ordered[:limit]) or "（尚无对象）"
    return shown + (" …" if len(ordered) > limit else "")


def check_course(source):
    """Return a report dict: ok, message, hint, warnings, summary lines."""
    source = Path(source)
    data, read_error = _read_course(source)
    if read_error:
        message, hint = explain_compile_error(read_error, None)
        return {"ok": False, "message": message, "hint": hint, "warnings": [], "summary": ""}
    # A procedural course has no `cmd` list by design: its steps are the events the
    # build script reported, so running the DSL compiler on it would only produce
    # "each step must be an object".
    procedural = isinstance(data, dict) and data.get("kind") == PROCEDURAL
    cause = None if procedural else compile_error(source)
    if cause:
        message, hint = explain_compile_error(cause, data)
        return {"ok": False, "message": message, "hint": hint, "warnings": [], "summary": ""}
    issues = procedural_issues(data, source) if procedural else reference_issues(data)
    errors = [item for item in issues if item["level"] == "error"]
    warnings = [item for item in issues if item["level"] == "warning"]
    if not procedural:
        # 几何契约挂在章末。若前面几章都写了 expect、末章却没有，说明这门的契约
        # 只覆盖到中途：改尺寸或加步骤时，末态没有任何东西能回答"还对不对"。
        # 整门课都没契约属于历史遗留，是另一件事，不在这里重复报警。
        chapters = data.get("chapters") or [] if isinstance(data, dict) else []
        last = chapters[-1] if chapters and isinstance(chapters[-1], dict) else None
        earlier = [ch for ch in chapters[:-1] if isinstance(ch, dict) and ch.get("expect")]
        if last and earlier and not last.get("expect"):
            warnings.append({
                "level": "warning",
                "message": (f"末章「{last.get('title', '')}」没有 expect：几何正确性只在前面几章被约束，"
                            "改尺寸或加步骤时末态没有门禁"),
                "hint": ("在末章写 expect: {物体: {size, center, tol}}，数值取 preview 后的实测值；"
                         + DOC_POINTER),
            })
    if errors:
        message = "\n".join(f"{index}. {item['message']}" for index, item in enumerate(errors, 1))
        hint = errors[0]["hint"] + "；改完重跑 python studio.py check <id>"
        return {"ok": False, "message": message, "hint": hint, "warnings": warnings, "summary": ""}
    chapters = data.get("chapters", []) if isinstance(data, dict) else []
    if procedural:
        parts = (data.get("source") or {}).get("parts", 0)
        steps = (data.get("source") or {}).get("steps", 0)
        film = data.get("film") or {}
        summary = (f"{len(chapters)} chapters | {steps} steps, {parts} parts | "
                   f"film {film.get('seconds', 0)}s / {film.get('frames', 0)} frames "
                   f"(procedural: {'bound records / ' + str(film.get('shots', 0)) + ' sampled shots' if data.get('evidence') else 'legacy summary, UNVERIFIED'})")
        return {"ok": True, "message": "", "hint": "", "warnings": warnings, "summary": summary}
    step_count = sum(len(ch.get("steps", [])) for ch in chapters if isinstance(ch, dict))
    ops = sorted({str(step.get("cmd", "")).split()[0] for _, _, _, step in _steps_by_number(chapters)
                  if isinstance(step, dict) and str(step.get("cmd", "")).split()})
    summary = (f"{len(chapters)} chapters, {step_count} steps, {len(ops)} commands | "
               f"commands: {', '.join(ops)}")
    return {"ok": True, "message": "", "hint": "", "warnings": warnings, "summary": summary}
