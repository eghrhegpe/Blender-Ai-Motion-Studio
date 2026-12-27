from pathlib import Path
import argparse, contextlib, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time, zipfile, zlib

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root/"engine"))
from toolchain import blender_command
from course_lock import LockHeld, course_lock
from errors import (EXIT_RUNTIME, EXIT_USAGE, StudioError, classify_failure,
                    extract_cause, extract_warnings, tool_hint)
cli = argparse.ArgumentParser()
cli.add_argument("action", choices=["preview","frames","build","pack","new","check","import-source",
                                   "compare-sources"])
cli.add_argument("course", metavar="COURSE", nargs="?")
cli.add_argument("--version", help="pack only: release version such as V11 or V11.1")
cli.add_argument("--frame", nargs="+", type=int, help="frames only: zero-based movie frame numbers")
cli.add_argument("--dest", type=Path, help="pack only: release directory (default: <repo>/releases)")
cli.add_argument("--blender")
cli.add_argument("--share", nargs="?", const="all", choices=["all","gif","vertical","square"],
                 help="build only: also render share derivatives (GIF/WebP strips, 1080x1920 vertical clips, 1080x1080 square clips)")
cli.add_argument("--theme", help="preview/frames/build: presentation theme preset (studio, classroom, minimal) or theme JSON path")
cli.add_argument("--encode", choices=["final","fast"],
                 help="build only: x264 profile for lesson.mp4 — final = veryfast/crf15, fast = ultrafast/crf18 (bigger file, shorter wall time)")
cli.add_argument("--presentation", choices=["legacy","shared"], help="build only: explicit shared presentation, default legacy")
cli.add_argument("--v8-visuals", type=Path, help="shared build only: exact pinned V8 lesson visuals source")
cli.add_argument("--offline", action="store_true",
                 help="import-source or compare-sources only: require cached source and npm packages")
cli.add_argument("--check-blender", action="store_true",
                 help="compare-sources only: test both embedded scripts before replacing the page")
args = cli.parse_args()
if args.course is None and args.action != "compare-sources":
    cli.error("the following arguments are required: COURSE")


def usage_error(message, hint=None):
    text = f"[E_USAGE] {message}"
    if hint:
        text += f"\n  HINT: {hint}"
    cli.error(text)


def studio_error(code, message, *, stage=None, hint=None, log=None, exit_code=EXIT_RUNTIME):
    return StudioError(code, message, action=args.action, course=args.course,
                       stage=stage, hint=hint, log=log, exit_code=exit_code)


def abort(error):
    print(error.format(), file=sys.stderr, flush=True)
    raise SystemExit(error.exit_code)


if args.check_blender and args.action != "compare-sources":
    usage_error("--check-blender only applies to compare-sources")


def require_source_options(action):
    allowed = {"action", "course", "offline", "check_blender"}
    if args.check_blender:
        allowed.add("blender")
    for key, value in vars(args).items():
        if value is not None and key not in allowed:
            usage_error(f"{action} does not accept --{key.replace('_', '-')}")


if args.action == "compare-sources":
    if args.course is not None:
        cli.error(f"argument course: compare-sources does not accept a course (got {args.course!r})")
    if args.blender is not None and not args.check_blender:
        usage_error("--blender requires --check-blender for compare-sources")
    require_source_options("compare-sources")
    from scripts.course_sources.compare import compare_sources

    def verify_page(page):
        from scripts.course_sources.verify import run_blender_checks
        try:
            run_blender_checks(page, args.blender or blender_command())
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            abort(studio_error("E_STATE", f"Blender verification failed: {exc}",
                               hint="Check --blender and the background test output."))

    try:
        print(compare_sources(args.offline, verify=verify_page if args.check_blender else None))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        abort(studio_error("E_STATE", str(exc), hint="Check the course source manifests and cached files."))
    raise SystemExit(0)

if args.course in (".", "..") or Path(args.course).name != args.course:
    usage_error(f"argument course: invalid choice: {args.course!r}",
                hint="Use a folder name from courses/<id>/<id>.json.")

if args.offline and args.action != "import-source":
    usage_error("--offline only applies to import-source or compare-sources")
if args.action == "import-source":
    from scripts.import_source import import_course
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", args.course):
        usage_error("Invalid source course ID")
    require_source_options("import-source")
    try:
        with course_lock(root/"build"/args.course/".lock", args.course, args.action):
            import_course(args.course, args.offline)
    except (LockHeld, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        abort(studio_error("E_STATE", str(exc)))
    raise SystemExit(0)

if args.presentation is not None and args.action!="build":
    usage_error("--presentation only applies to build")
SHARED=args.presentation=="shared"
# All build subprocesses (check/export, compiler, frame capture, cue and page)
# inherit one explicit mode. Ambient variables cannot opt a legacy build in.
if SHARED:
    os.environ["MOTION_STUDIO_SHARED_PRESENTATION"]="1"
else:
    os.environ.pop("MOTION_STUDIO_SHARED_PRESENTATION",None)
if SHARED != bool(args.v8_visuals):
    usage_error("--presentation shared requires --v8-visuals (and vice versa)")
if SHARED and (args.share or args.theme):
    usage_error("shared formal pilot does not yet support --share or --theme; use default theme")
if SHARED and os.environ.get("MOTION_STUDIO_FILM_SEGMENTS")=="1":
    usage_error("shared formal pilot is whole-course only; unset MOTION_STUDIO_FILM_SEGMENTS")
COURSE_ID = re.compile(r"[a-z0-9][a-z0-9_-]*")


def new_course(cid):
    """Scaffold courses/<id>/<id>.json + catalog-entry.json; never overwrite."""
    if not COURSE_ID.fullmatch(cid):
        usage_error(f"argument course: invalid new course id: {cid!r}",
                    hint="Use lowercase letters, digits and hyphens (for example: bookshelf).")
    folder = root/"courses"/cid
    if folder.exists():
        usage_error(f"course already exists: courses/{cid}/",
                    hint="Pick a new id; new never overwrites existing files.")
    skeleton = {
        "title": cid,
        "view": [24, 20],
        "hero": [-32, 22, 18],
        "color": [0.86, 0.7, 0.5],
        "material": "satin",
        "materials": [
            {"name": "未指定", "color": [0.12, 0.17, 0.28]},
            {"name": "M_Body", "color": [0.45, 0.3, 0.16], "roughness": 0.7, "metallic": 0},
        ],
        "chapters": [{
            "title": "起形",
            "prep": "空场景，3D 游标在原点，使用米。立方体默认边长 2 米。",
            "result": "2×2×1 米的方块落地，中心在 (0, 0, 0.5)。",
            "expect": {"主体": {"size": [2, 2, 1], "center": [0, 0, 0.5]}},
            "steps": [
                {"cmd": "ADD", "title": "添加方块坯", "object": "主体"},
                {"cmd": "S Z 0.5", "title": "压薄到 1 米高"},
                {"cmd": "G Z 0.5", "title": "让底面落地"},
                {"cmd": "MATNEW M_Body", "title": "新建材质并命名"},
                {"cmd": "MATCOLOR M_Body", "title": "设置基础色 Hex"},
                {"cmd": "MATPROP M_Body", "title": "设置粗糙度与金属度"},
                {"cmd": "MAT M_Body", "title": "把材质指定给主体"},
            ],
        }],
    }
    source = folder/(cid+".json")
    entry = folder/"catalog-entry.json"
    try:
        folder.mkdir(parents=True, exist_ok=False)
        source.write_text(json.dumps(skeleton, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        entry.write_text(json.dumps({"category": "furniture", "status": "experiment", "hidden": True},
                                    ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    except OSError as exc:
        usage_error(f"cannot create courses/{cid}/: {exc}",
                    hint="Check permissions and remove any half-created folder before retrying.")
    print(f"created {source.relative_to(root).as_posix()}")
    print(f"created {entry.relative_to(root).as_posix()}")
    print("next: edit the JSON (title, chapters, steps); category/status/hidden live in catalog-entry.json "
          "(default furniture / experiment / hidden)")
    print(f"  python studio.py preview {cid}   # frames -> build/{cid}/preview/, open one per chapter")
    print("  docs: docs/FIRST-PASS.md + docs/COMMAND-QUICKREF.md; query: "
          "python3 scripts/command_quickref.py --group materials / --show MATPROP")


if args.action == "new":
    for flag, value in (("--version", args.version), ("--frame", args.frame), ("--dest", args.dest),
                        ("--blender", args.blender), ("--share", args.share), ("--theme", args.theme)):
        if value is not None:
            usage_error(f"{flag} does not apply to new",
                        hint="Run: python studio.py new <id> (no other options).")
    new_course(args.course)
    raise SystemExit(0)

source=root/"courses"/args.course/(args.course+".json")
if not source.is_file():
    choices=sorted(p.stem for p in (root/"courses").glob("*/*.json") if p.parent.name==p.stem)
    usage_error("argument course: invalid choice: %r (choose from %s)" %
                (args.course, ", ".join(map(repr, choices))),
                hint="Create courses/<id>/<id>.json first, or pick an existing course.")
if args.action == "check":
    for flag, value in (("--version", args.version), ("--frame", args.frame), ("--dest", args.dest),
                        ("--blender", args.blender), ("--share", args.share), ("--theme", args.theme)):
        if value is not None:
            usage_error(f"{flag} does not apply to check",
                        hint="Run: python studio.py check <id> (no other options).")
    from course_check import check_course
    report = check_course(source)
    if not report["ok"]:
        abort(studio_error("E_COURSE", report["message"], stage="static-check",
                           hint=report["hint"], exit_code=EXIT_RUNTIME))
    for item in report["warnings"]:
        print(f"[studio] check warning: {item['message']}")
        print(f"  HINT: {item['hint']}")
    print(f"[studio] check OK: {args.course} | {report['summary']}")
    print(f"  static check only (no Blender): geometry values and frames still need "
          f"python studio.py preview {args.course}")
    raise SystemExit(0)
if args.share and args.action!="build":
    usage_error("--share only applies to build",
                hint="Move --share to the build command; preview and pack never render share derivatives.")
if args.theme and args.action=="pack":
    usage_error("--theme only applies to preview, frames or build",
                hint="Pack reuses the theme recorded by the latest build.")
if args.dest is not None and args.action!="pack":
    usage_error("--dest only applies to pack",
                hint="preview/frames/build write under build/<course>/; only pack accepts a release directory.")
if args.version is not None and args.action!="pack":
    usage_error("--version only applies to pack",
                hint="Run: python studio.py build <course>, then python studio.py pack <course> --version V11.")
if args.blender is not None and args.action=="pack":
    usage_error("--blender only applies to preview, frames or build",
                hint="Pack does not start Blender; remove --blender.")
ENCODE=args.encode
if ENCODE and args.action!="build":
    usage_error("--encode only applies to build",
                hint="Run: python studio.py build <course> --encode fast.")
THEME_SPEC=None
if args.theme:
    try:
        import theme as presentation_theme
        THEME_SPEC=presentation_theme.canonical_spec(args.theme)
    except presentation_theme.ThemeError as exc:
        usage_error(f"argument --theme: {exc}",
                    hint="Use studio, classroom, minimal or a path to a JSON theme file.")
if args.action == "frames":
    if not args.frame or min(args.frame) < 0 or len(set(args.frame)) != len(args.frame):
        usage_error("frames requires unique nonnegative --frame indices",
                    hint="Example: python studio.py frames <course> --frame 0 30 (zero-based, 30 fps).")
elif args.frame is not None:
    usage_error("--frame only applies to frames",
                hint="Use --frame with the frames action.")
if args.action != "pack":
    import importlib.util
    missing = [package for module, package in (("numpy", "numpy"), ("PIL", "Pillow"), ("moderngl", "moderngl"))
               if importlib.util.find_spec(module) is None]
    if missing:
        abort(StudioError("E_DEPENDENCY", "missing Python runtime dependency: %s" % ", ".join(missing),
                          action=args.action, course=args.course,
                          hint="Install with: python -m pip install --group runtime "
                               "(or python -m pip install Pillow moderngl numpy).",
                          exit_code=EXIT_USAGE))
base=root/"build"/args.course
published=base/"output"/args.course
work=base if args.action=="pack" else base/("preview" if args.action=="preview" else Path("runs")/f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}")



RELEASE_FILES = ("index.html", "lesson.mp4", "cover.jpg", "model.blend",
                 "replay.py", "replay.json")
RECEIPT = "build-inputs.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def engine_hashes(folder, *, excluded=()):
    result = {}
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if name not in excluded and "__pycache__" not in path.parts and path.suffix != ".pyc" and path.is_file():
            result[name] = digest(path)
    return result


SHARED_FILES=("tools/formal_shared_render.py","tools/compose_blender_shared.py","tools/capture_blender_raw.py",
              "tools/capture_bookends.py","tools/assemble_blender_shared.py","tools/verify_blender_detail_visibility.py",
              "scripts/blender_dsl_floating_hud.mjs","scripts/arachne_floating_hud.mjs",
              "scripts/arachne_hud.mjs","scripts/arachne_native_route.js","scripts/arachne_hud_backdrop.mjs",
              "scripts/arachne_target_callout.mjs","scripts/arachne_gui_evidence.mjs","scripts/arachne_ui_recording_evidence.mjs","scripts/bams_compiled_evidence.mjs",
              "scripts/hex_cup_gui_bridge.mjs","scripts/bams_open_boundary_extrude.mjs",
              "scripts/blender_shared_player.css")
SHARED_PIN="590ad52aaef95db5e66cc5150ce9d190803174a6"
SHARED_PROOF="shared-render-proof.json"
SHARED_COVER_SOURCE="cover-source.png"
def shared_hashes(folder):
    return {rel:digest(folder/rel) for rel in SHARED_FILES}
def archive_files(folder):
    share = folder/"share"
    extras=[SHARED_PROOF,SHARED_COVER_SOURCE] if (folder/SHARED_PROOF).exists() else []
    return [*RELEASE_FILES,*extras, *(p.relative_to(folder).as_posix()
            for p in sorted(share.rglob("*")) if p.is_file())]


@contextlib.contextmanager
def timed(stage):
    start = time.perf_counter()
    print(f"[studio] {stage}: start", file=sys.stderr, flush=True)
    status = "failed"
    try:
        yield
        status = "done"
    finally:
        print(f"[studio] {stage}: {status} in {time.perf_counter()-start:.2f}s",
              file=sys.stderr, flush=True)


def display_path(path):
    try:
        return Path(path).relative_to(root).as_posix()
    except ValueError:
        return str(path)


def save_stage_log(log_dir, stage, command, output):
    if log_dir is None:
        log_dir = root/"build"/args.course
    path = Path(log_dir)/"studio-error.log"
    body = ("stage: %s\ncommand: %s\n\n%s" %
            (stage, " ".join(map(str, command)), output))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    except OSError:
        return None
    return display_path(path)


def run_stage(stage, command, *, log_dir, cwd=None, env=None, tool=None):
    """Run one child stage, keep its full output in a log, and surface one concise error."""
    command = [str(part) for part in command]
    run_env = (os.environ.copy() if env is None else env.copy())
    run_env.setdefault("PYTHONUTF8", "1")
    run_env.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        proc = subprocess.run(command, cwd=cwd, env=run_env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                              errors="replace")
    except FileNotFoundError as exc:
        name = tool or (Path(command[0]).name if command else "command")
        raise studio_error("E_TOOL", f"{name} could not be started: {exc}",
                           stage=stage, hint=tool_hint(name)) from exc
    except subprocess.CalledProcessError as exc:
        proc = exc
    except OSError as exc:
        name = tool or (command[0] if command else "command")
        raise studio_error("E_TOOL", f"{name} could not be started: {exc}",
                           stage=stage, hint=tool_hint(name)) from exc
    if proc is None:  # mocked runners in unit tests
        return
    code = getattr(proc, "returncode", 0)
    output = getattr(proc, "stdout", None)
    if output is None:
        output = getattr(proc, "output", None)
    if isinstance(output, bytes):
        output = output.decode("utf-8", "replace")
    output = output or ""
    if code:
        cause = extract_cause(output) or f"stage exited with code {code} without a diagnostic line"
        err_code, hint = classify_failure(stage, cause, output)
        log = save_stage_log(log_dir, stage, command, output)
        raise studio_error(err_code, cause, stage=stage, hint=hint, log=log)
    # Blender banners and progress stay quiet; keep only warning excerpts. Other
    # short engine reports remain visible in full.
    if stage in ("blender-export", "draft-blender-export"):
        warnings = extract_warnings(output)
        if warnings:
            print("\n".join(warnings))
    elif output.strip():
        print(output, end="" if output.endswith("\n") else "\n")


def call(work, script, *extra, engine=None, camera_track=None, stage=None, log_dir=None,
         extra_env=None):
    engine = engine or root/"engine"
    env = os.environ.copy()
    env.pop("MOTION_STUDIO_RUN_TRACK", None)
    env.pop("MOTION_STUDIO_SHARED_PROOF", None)
    env.pop("MOTION_STUDIO_SHARED_INTRO_HINT", None)
    if camera_track is not None:
        env["MOTION_STUDIO_RUN_TRACK"] = camera_track
    if THEME_SPEC:
        env["MOTION_STUDIO_THEME"] = THEME_SPEC
    else:
        env.pop("MOTION_STUDIO_THEME", None)
    if ENCODE:
        env["MOTION_STUDIO_ENCODE"] = ENCODE
    else:
        env.pop("MOTION_STUDIO_ENCODE", None)
    env.update(extra_env or {})
    run_stage(stage or script, [sys.executable, engine/(script+".py"), args.course+".json", *extra],
              cwd=work, env=env, log_dir=log_dir or work)


# The draft Blender export, geometry check and frame renderer do not read
# these browser resources. New engine files remain included by default.
_DRAFT_PAGE_ASSETS = {"assist.js", "camera.js", "playback.js", "transfer.html", "viewer.css", "viewer.js"}


def draft_engine_hashes(folder):
    return engine_hashes(folder, excluded=_DRAFT_PAGE_ASSETS)


def draft_frames():
    raw = source.read_bytes()
    try:
        lesson = json.loads(raw)
        if not isinstance(lesson, dict) or not isinstance(lesson.get("chapters"), list):
            raise TypeError('course JSON needs a "chapters" list')
        # Only these presentation fields can change without a new checked snapshot.
        for name in ("title", "subtitle", "closing", "summary"):
            lesson.pop(name, None)
        has_steps = False
        for chapter in lesson["chapters"]:
            chapter.pop("title", None)
            if not isinstance(chapter["steps"], list):
                raise TypeError('chapter "steps" must be a list')
            has_steps |= bool(chapter["steps"])
            for step in chapter["steps"]:
                step.pop("title", None)
                step.pop("narration", None)
        if not has_steps:
            raise TypeError("course contains no steps")
    except json.JSONDecodeError as exc:
        raise studio_error("E_COURSE",
                           f"Invalid JSON in {source.name} at line {exc.lineno}, column {exc.colno}: {exc.msg}",
                           stage="draft-blender-export",
                           hint="Fix the JSON syntax in the course file, then rerun frames (see docs/COMMANDS.md).") from exc
    except UnicodeDecodeError as exc:
        raise studio_error("E_COURSE", f"Cannot decode {source.name}: {exc}",
                           stage="draft-blender-export",
                           hint="Save the course JSON as UTF-8, then rerun frames.") from exc
    except (KeyError, TypeError, AttributeError) as exc:
        raise studio_error("E_COURSE", f"Invalid course structure in {source.name}: {exc}",
                           stage="draft-blender-export",
                           hint='Each chapter needs a "steps" list; see docs/COMMANDS.md for the course JSON schema.') from exc
    engine = root / "engine"
    ignore_bytecode = shutil.ignore_patterns("__pycache__", "*.pyc")

    def ignore_draft_files(folder, names):
        ignored = set(ignore_bytecode(folder, names))
        if Path(folder) == engine:
            ignored.update(_DRAFT_PAGE_ASSETS.intersection(names))
        return ignored

    engine_id = draft_engine_hashes(engine)
    identity = json.dumps([2, lesson, engine_id], ensure_ascii=False)
    key = hashlib.sha256(identity.encode()).hexdigest()
    cache = base / "draft-cache" / key
    files = [f"output/{args.course}/{name}.json" for name in ("mesh", "wire", "topology", "stacks")]
    files.append(".camera-track.npy")
    manifest = "draft-inputs.json"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache.parent) as temp:
            stage = Path(temp) / "snapshot"
            stage.mkdir()
            (stage / source.name).write_bytes(raw)
            frozen = stage / "engine"
            # No browser assets are present to satisfy an accidental draft import.
            shutil.copytree(engine, frozen, ignore=ignore_draft_files)
            if engine_hashes(frozen) != engine_id:
                raise studio_error("E_STATE", "Engine changed while starting draft; retry",
                                   stage="draft-blender-export",
                                   hint="Another process modified engine/; wait for it to finish and rerun frames.")
            blender = args.blender if args.blender is not None else blender_command()
            with timed("draft-blender-export"):
                run_stage("draft-blender-export",
                          [blender, "-b", "--factory-startup", "--python-exit-code", "1",
                           "--python", frozen/"export.py", "--", stage/source.name],
                          cwd=stage, log_dir=base, tool="Blender")
            with timed("draft-geometry-check"):
                call(stage, "check", engine=frozen, camera_track="write",
                     stage="draft-geometry-check", log_dir=base)
            hashes = {name: digest(stage/name) for name in files}
            (stage/manifest).write_text(json.dumps(dict(key=key, hashes=hashes)), encoding="utf-8")
            stage.rename(cache)
    try:
        expected = json.loads((cache/manifest).read_text(encoding="utf-8"))
        hashes = {name: digest(cache/name) for name in files}
        if engine_hashes(cache/"engine") != engine_id or expected != dict(key=key, hashes=hashes):
            raise ValueError("content mismatch")
    except (ValueError, OSError) as exc:
        raise studio_error("E_STATE",
                           f"Invalid draft snapshot at {display_path(cache)}; move it aside and retry ({exc})",
                           stage="draft-geometry-check",
                           hint="Delete or move aside that draft-cache directory, then rerun frames.") from exc
    # Reuse only the verified geometry and camera, never any previous frame.
    (cache/source.name).write_bytes(raw)
    previews = base / "draft-frames"
    previews.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=previews) as temp:
        stage = Path(temp) / "frames"
        stage.mkdir()
        with timed("draft-frames"):
            call(cache, "cut", "--movie-frames", str(stage), *map(str, args.frame),
                 engine=cache/"engine", camera_track="read",
                 stage="draft-frames", log_dir=base)
        target = previews / ("frames-" + Path(temp).name)
        stage.rename(target)
    print(target)


def build(action):
    work.mkdir(parents=True, exist_ok=True)
    course = work/source.name
    shutil.copy2(source, course)
    blender = args.blender if args.blender is not None else blender_command()
    native = [blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python"]
    if action == "preview":
        with timed("blender-export"):
            run_stage("blender-export",
                      [*native, root/"engine/export.py", "--", course],
                      cwd=work, log_dir=work, tool="Blender")
        with timed("geometry-check"):
            call(work, "check", camera_track="write", stage="geometry-check")
        with timed("preview-frames"):
            call(work, "cut", "samples", camera_track="read", stage="preview-frames")
        return

    if args.share:
        preflight_env = os.environ.copy()
        preflight_env.pop("MOTION_STUDIO_RUN_TRACK", None)
        if THEME_SPEC:
            preflight_env["MOTION_STUDIO_THEME"] = THEME_SPEC
        else:
            preflight_env.pop("MOTION_STUDIO_THEME", None)
        with timed("layout-preflight"):
            run_stage("layout-preflight",
                      [sys.executable, root/"engine/layout_preflight.py", course.name, "--only", args.share],
                      cwd=work, env=preflight_env, log_dir=work)
    engine = work/"engine"
    shutil.copytree(root/"engine", engine, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    source_digest = digest(course)
    receipt = dict(schema=1, course_sha256=source_digest, engine=engine_hashes(engine),
                   pipeline_sha256=digest(root/"studio.py"))
    fresh = work/"output"/args.course
    fresh.parent.mkdir()
    replay = work/"replay.py"
    with timed("freeze-replay"):
        call(work, "native_replay", "--out", str(replay), engine=engine, stage="freeze-replay")
    with timed("blender-export"):
        run_stage("blender-export", [*native, replay, "--", "--output", fresh],
                  cwd=work, log_dir=work, tool="Blender")
    with timed("geometry-check"):
        call(work, "check", engine=engine, camera_track="write", stage="geometry-check")
    if SHARED:
        with timed("shared-render"):
            # Freeze only the dependencies used by this explicit presentation;
            # the default build does not read or fingerprint the shared path.
            deps=shared_hashes(root)
            for rel in SHARED_FILES:
                target=work/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(root/rel,target)
            if shared_hashes(work)!=deps:
                raise studio_error("E_STATE","Shared renderer inputs changed while freezing",stage="shared-render")
            visual=work/"lesson-visuals.mjs"
            shutil.copy2(args.v8_visuals.resolve(),visual)
            raw=visual.read_bytes()
            if hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()!=SHARED_PIN:
                raise studio_error("E_STATE","Shared V8 source does not match exact pinned blob",stage="shared-render")
            env=os.environ.copy()
            env.update(MOTION_STUDIO_RUN_TRACK="read",
                       PYTHONPATH=str(engine)+(os.pathsep+env["PYTHONPATH"] if env.get("PYTHONPATH") else ""))
            env.pop("MOTION_STUDIO_THEME",None)
            if ENCODE:env["MOTION_STUDIO_ENCODE"]=ENCODE
            else:env.pop("MOTION_STUDIO_ENCODE",None)
            source_commit=subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
            run_stage("shared-render",[sys.executable,work/"tools/formal_shared_render.py",course,
                      "--v8-visuals",visual,"--source-commit",source_commit],
                      cwd=work,env=env,log_dir=work)
            if shared_hashes(root)!=deps or shared_hashes(work)!=deps:
                raise studio_error("E_STATE","Shared renderer source changed during build",stage="shared-render")
            receipt["presentation"]={"renderer":"shared","dependencies":deps,"v8_git_blob":SHARED_PIN,"v8_sha256":digest(visual)}
    elif os.environ.get("MOTION_STUDIO_FILM_SEGMENTS") == "1":
        # Chapter-segment render: reuses every unchanged chapter from build/<course>/film-segments.
        with timed("render"):
            call(work, "film_segments", engine=engine, camera_track="read", stage="render",
                 extra_env={"MOTION_STUDIO_SEGMENT_CACHE": str(base/"film-segments")})
    else:
        with timed("render"):
            call(work, "render", engine=engine, camera_track="read", stage="render")
    with timed("page"):
        call(work, "page", engine=engine, camera_track="read", stage="page",
             extra_env={"MOTION_STUDIO_SHARED_PROOF": str(work/"shared-render"/SHARED_PROOF)} if SHARED else {})
    if SHARED:
        # Keep the existing viewer/step runtime. Only the film aspect and
        # exact poster derivative differ in the explicit shared build.
        stage=work/"shared-render"
        page=fresh/"index.html"
        html=page.read_text(encoding="utf8")
        if "<header>" not in html or html.count('poster="cover.jpg"')!=1:
            raise studio_error("E_ARTIFACT","Shared player document has no unique original poster or viewer chrome",stage="page")
        # Shared viewer: make the mobile step controls reachable without hiding key hints.
        css=(work/"scripts/blender_shared_player.css").read_text(encoding="utf8").rstrip("\n")
        override='<style id="shared-film-fit">'+css+'</style>'
        if shared_hashes(root)!=deps or shared_hashes(work)!=deps:
            raise studio_error("E_STATE","Shared renderer source changed before page assembly",stage="page")
        page.write_text(html.replace('poster="cover.jpg"', 'poster="cover-source.png"',1).replace("<header>",override+"<header>",1),encoding="utf8")
        for name in ("cover.jpg",SHARED_COVER_SOURCE,SHARED_PROOF):
            shutil.copy2(stage/name,fresh/name)
        receipt["shared_proof_sha256"]=digest(fresh/SHARED_PROOF)
    if args.share:
        with timed("share"):
            call(work, "share", *(["--only", args.share] if args.share != "all" else []),
                 engine=engine, stage="share", log_dir=work)
    shutil.copy2(replay, fresh/"replay.py")
    receipt["artifacts"] = {rel: digest(fresh/rel) for rel in archive_files(fresh)}
    receipt["silent_sha256"] = digest(work/"silent.mp4")
    meta_path = fresh/"lesson.meta.json"
    if meta_path.is_file():
        lesson_meta = json.loads(meta_path.read_text(encoding="utf8"))
        if "theme" in lesson_meta:
            import theme as presentation_theme
            receipt["theme"] = lesson_meta["theme"]["id"]
            receipt["theme_sha256"] = presentation_theme.fingerprint(lesson_meta["theme"])
    (fresh/RECEIPT).write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n", encoding="utf-8")
    (fresh/"built.sha256").write_text(source_digest)
    marker = work/".publishing"
    marker.touch(exist_ok=False)
    try:
        try:
            if published.parent.exists():
                published.parent.rename(work/"previous")
            (work/"output").rename(published.parent)
        except PermissionError:
            # A viewer holding the published folder open (e.g. a browser tab on index.html) blocks
            # directory renames on Windows; swap the files inside the folder instead.
            if (work/"previous").exists():
                raise
            swap_in_place(work)
        # Commit point. Same-volume replacement consumes the staged video.
        (work/"silent.mp4").replace(base/"silent.mp4")
    except Exception:
        recover(marker)
        raise
    recover(marker)

def move_entry(src, dst):
    """Rename a file or directory over an existing entry (files and non-empty folders alike)."""
    if dst.is_dir() and not dst.is_symlink():
        shutil.rmtree(dst)
    elif dst.exists():
        dst.unlink()
    src.replace(dst)

FILE_JOURNAL = ".files-journal.json"


def swap_in_place(work):
    """Install by atomic entry moves when the published directory is in use."""
    fresh = work/"output"/args.course
    backup = work/"file-backup"
    had_output = published.is_dir()
    old = {p.name for p in published.iterdir()} if had_output else set()
    names = sorted((p.name for p in fresh.iterdir()), key=lambda n: (n == "built.sha256", n))
    backup.mkdir()
    # Put the complete rollback plan in place before touching any live entry.
    # The journal's existence, not the scratch directory, selects recovery mode.
    tmp = work/".files-journal.tmp"
    tmp.write_text(json.dumps(dict(old=sorted(old), new=names, had_output=had_output)), encoding="utf-8")
    tmp.replace(work/FILE_JOURNAL)
    published.mkdir(parents=True, exist_ok=True)
    for name in names:
        target = published/name
        if name in old:
            target.replace(backup/name)
        (fresh/name).replace(target)
    for name in sorted(old - set(names)):
        (published/name).replace(backup/name)


def entry_exists(path):
    return path.exists() or path.is_symlink()


def rollback_files(run):
    plan = json.loads((run/FILE_JOURNAL).read_text(encoding="utf-8"))
    fresh = run/"output"/args.course
    backup = run/"file-backup"
    # A staged entry only goes missing on installation. Move the new entry
    # back first, so a second recovery never mistakes a restored original for it.
    for name in plan["new"]:
        if not entry_exists(fresh/name):
            (published/name).replace(fresh/name)
    for name in plan["old"]:
        if entry_exists(backup/name):
            (backup/name).replace(published/name)
    if not plan["had_output"] and published.exists():
        published.rmdir()


def recover(marker):
    """Under the course lock. Each rename can be retried after interruption."""
    run = marker.parent
    mode = marker.read_text() if marker.exists() else ""
    if (run/"silent.mp4").exists():
        if (run/FILE_JOURNAL).exists():
            rollback_files(run)
        elif mode == "files":
            restore_in_place(run)  # Pending transaction from an older version.
        else:
            # Not committed. Undo installation before restoring the old directory.
            if not (run/"output").exists():
                published.parent.rename(run/"output")
            if (run/"previous").exists():
                (run/"previous").rename(published.parent)
        marker.unlink()
    else:
        # Both files are live. Remove the marker before deleting the backup.
        marker.unlink()
        shutil.rmtree(run, ignore_errors=True)

def restore_in_place(run):
    backup = run/"previous"
    installed = json.loads((backup/"installed.json").read_text())
    placed = set(json.loads((backup/"placed.json").read_text()))
    for name in installed:
        saved = backup/name
        if saved.exists():
            move_entry(saved, published/name)
        elif name in placed and (published/name).exists():
            # Newly added by this run (no old copy): undo it.
            if (published/name).is_dir():
                shutil.rmtree(published/name)
            else:
                (published/name).unlink()
    for saved in list(backup.iterdir()):
        if saved.name.startswith("extra-"):
            move_entry(saved, published/saved.name[len("extra-"):])

def pack():
    import re
    if not re.fullmatch(r"V[0-9]+(?:[.][0-9]+)*", args.version or ""):
        usage_error("Use --version V11 or V11.1",
                    hint="Version must start with V followed by dot-separated integers.")
    target = (args.dest or root/"releases")/(args.course+"-"+args.version)
    if target.exists():
        raise studio_error("E_STATE", "Release already exists, choose a new version",
                           stage="pack",
                           hint=f"Choose a new --version; existing release: {display_path(target)}.")
    try:
        receipt = json.loads((published/RECEIPT).read_text(encoding="utf-8"))
        current_course = digest(source)
        if (receipt["schema"] != 1 or receipt["course_sha256"] != current_course
                or (published/"built.sha256").read_text() != current_course
                or receipt["engine"] != engine_hashes(root/"engine")
                or receipt["pipeline_sha256"] != digest(root/"studio.py")
                or not isinstance(receipt["artifacts"], dict)
                or not isinstance(receipt["silent_sha256"], str)):
            raise ValueError("course or engine changed")
        mode=receipt.get("presentation")
        if mode is not None:
            if (not isinstance(mode, dict) or mode.get("renderer")!="shared"
                    or mode.get("dependencies")!=shared_hashes(root)
                    or mode.get("v8_git_blob")!=SHARED_PIN
                    or receipt.get("shared_proof_sha256")!=digest(published/SHARED_PROOF)):
                raise ValueError("shared presentation input changed")
            proof=json.loads((published/SHARED_PROOF).read_text(encoding="utf8"))
            if (not isinstance(proof, dict) or proof.get("schema")!="bams.formal.shared.v1"
                    or proof.get("verifiedGui") is not False
                    or not isinstance(proof.get("timeline"), dict)
                    or proof["timeline"].get("fps")!=30
                    or proof["timeline"].get("introEnd")!=90
                    or proof.get("v8Sha256")!=mode.get("v8_sha256")
                    or proof.get("lessonSha256")!=digest(published/"lesson.mp4")
                    or proof.get("silentSha256")!=digest(base/"silent.mp4")
                    or proof["cover"]["sourcePngSha256"]!=digest(published/SHARED_COVER_SOURCE)
                    or proof["cover"]["jpegSha256"]!=digest(published/"cover.jpg")):
                raise ValueError("shared proof does not match staged media")
        elif (published/SHARED_PROOF).exists():
            raise ValueError("undeclared shared presentation")
    except (OSError, ValueError, KeyError, TypeError):
        raise studio_error(
            "E_STATE", "Build this version of the course before packing (missing or stale build receipt)",
            stage="pack",
            hint="Run: python studio.py build <course>, then pack again with a new version.")

    names = archive_files(published)
    if set(receipt["artifacts"]) != set(names):
        raise studio_error("E_ARTIFACT", "Build artifacts do not match the receipt; rebuild before packing",
                           stage="pack", hint="Run build again; do not add or remove files under build/.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        stage = Path(temp)/"stage"
        stage.mkdir()
        try:
            for name in names:
                (stage/name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(published/name, stage/name)
            shutil.copy2(base/"silent.mp4", stage)
            if (any(digest(stage/name) != receipt["artifacts"][name] for name in names)
                    or digest(stage/"silent.mp4") != receipt["silent_sha256"]):
                raise ValueError("build artifact changed")
        except (OSError, ValueError, KeyError, TypeError):
            raise studio_error("E_ARTIFACT", "Build artifacts do not match the receipt; rebuild before packing",
                               stage="pack", hint="Run build again; do not edit files under build/.")
        (stage/RECEIPT).write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n", encoding="utf-8")
        for f in (stage/"lesson.mp4", stage/"silent.mp4"):
            stage_name = f"decode-{f.name}"
            with timed(stage_name):
                run_stage(stage_name,
                          ["ffmpeg", "-v", "error", "-xerror", "-i", f, "-f", "null", "-"],
                          cwd=None, log_dir=base, tool="ffmpeg")
        bundle = stage/(target.name+"-offline.zip")
        with timed("zip-compress"), zipfile.ZipFile(bundle,"w",zipfile.ZIP_DEFLATED) as z:
            for name in [*names, RECEIPT]:
                z.write(stage/name,name)
            z.writestr("使用说明.txt", (
                "完整解压后打开 index.html 跟练。model.blend 是可编辑白模。\n"
                "独立重放（只需 Blender，指定尚不存在的输出目录）：\n"
                "blender -b --factory-startup --python-exit-code 1 --python replay.py -- --output replay-out\n"
                "replay.py 与成品来自同一次构建；replay.json 记录该次 Blender 版本。\n"
                "share/ 内有每步及整课合并版 GIF/WebP、竖屏短片与方形短片（如有）。"
            ).encode("utf-8-sig"))
        with timed("zip-verify"):
            try:
                with zipfile.ZipFile(bundle) as z:
                    bad_member = z.testzip()
                    if bad_member is not None:
                        raise zipfile.BadZipFile(f"testzip() failed at archive member: {bad_member}")
            except Exception as exc:
                if isinstance(exc, zlib.error):
                    detail = f"zlib.error: {exc}"
                else:
                    detail = f"{type(exc).__name__}: {exc}"
                log = save_stage_log(base, "zip-verify", [str(bundle)], detail)
                raise studio_error(
                    "E_ARTIFACT", f"Archive verification failed: {detail}", stage="zip-verify",
                    hint="Rebuild and pack again; do not edit build/; the generated ZIP failed verification.",
                    log=log) from exc
        sums=[]
        for f in sorted(p for p in stage.rglob("*") if p.is_file()):
            with f.open("rb") as fp:
                sums.append(hashlib.file_digest(fp,"sha256").hexdigest()+"  "+f.relative_to(stage).as_posix())
        (stage/"SHA256SUMS.txt").write_text("\n".join(sums)+"\n",encoding="utf8")
        try:
            stage.rename(target)
        except FileExistsError as exc:
            raise studio_error("E_STATE", "Release already exists, choose a new version",
                               stage="pack",
                               hint="Another pack created that release; choose a new --version.") from exc
    print(target)

def error_log_path():
    return base/"studio-error.log" if args.action in ("frames", "pack") else work/"studio-error.log"


def main():
    try:
        error_log_path().unlink()
    except OSError:
        pass
    with course_lock(base/".lock", args.course, args.action):
        for pending in (base/"runs").glob("*/.publishing"):
            recover(pending)
        if args.action=="pack":
            try:
                pack()
            except OSError as exc:
                raise studio_error("E_STATE", f"Cannot create release: {exc}", stage="pack",
                                   hint="Check the release directory, permissions and free space.") from exc
        elif args.action=="frames":
            draft_frames()
        else:
            build(args.action)


try:
    main()
except StudioError as exc:
    print(exc.format(), file=sys.stderr, flush=True)
    raise SystemExit(exc.exit_code)
except LockHeld as exc:
    err = StudioError("E_STATE", str(exc), action=args.action, course=args.course,
                      hint="Wait for the other studio run on this course to finish, or use a separate worktree.")
    print(err.format(), file=sys.stderr, flush=True)
    raise SystemExit(err.exit_code)
