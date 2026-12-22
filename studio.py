from pathlib import Path
import argparse, contextlib, hashlib, json, os, shutil, subprocess, sys, tempfile, time, zipfile

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root/"engine"))
from toolchain import blender_command
from course_lock import LockHeld, course_lock
cli = argparse.ArgumentParser()
cli.add_argument("action", choices=["preview","frames","build","pack"])
cli.add_argument("course", metavar="COURSE")
cli.add_argument("--version", help="pack only: release version such as V11 or V11.1")
cli.add_argument("--frame", nargs="+", type=int, help="frames only: zero-based movie frame numbers")
cli.add_argument("--dest", type=Path, help="pack only: release directory (default: <repo>/releases)")
cli.add_argument("--blender")
cli.add_argument("--share", nargs="?", const="all", choices=["all","gif","vertical"],
                 help="build only: also render share derivatives (per-step and merged full-lesson GIF/WebP strips, per-step and merged 1080x1920 vertical clips)")
cli.add_argument("--theme", help="preview/frames/build: presentation theme preset (studio, classroom, minimal) or theme JSON path")
args = cli.parse_args()
if args.course in (".", "..") or Path(args.course).name != args.course:
    cli.error(f"argument course: invalid choice: {args.course!r}")
source=root/"courses"/args.course/(args.course+".json")
if not source.is_file():
    choices=sorted(p.stem for p in (root/"courses").glob("*/*.json") if p.parent.name==p.stem)
    cli.error("argument course: invalid choice: %r (choose from %s)" %
              (args.course, ", ".join(map(repr, choices))))
if args.share and args.action!="build":
    cli.error("--share only applies to build")
if args.theme and args.action=="pack":
    cli.error("--theme only applies to preview, frames or build")
if args.dest is not None and args.action!="pack":
    cli.error("--dest only applies to pack")
if args.version is not None and args.action!="pack":
    cli.error("--version only applies to pack")
if args.blender is not None and args.action=="pack":
    cli.error("--blender only applies to preview, frames or build")
THEME_SPEC=None
if args.theme:
    try:
        import theme as presentation_theme
        THEME_SPEC=presentation_theme.canonical_spec(args.theme)
    except presentation_theme.ThemeError as exc:
        cli.error(f"argument --theme: {exc}")
if args.action == "frames":
    if not args.frame or min(args.frame) < 0 or len(set(args.frame)) != len(args.frame):
        cli.error("frames requires unique nonnegative --frame indices")
elif args.frame is not None:
    cli.error("--frame only applies to frames")
if args.action != "pack":
    import importlib.util
    missing = [package for module, package in (("numpy", "numpy"), ("PIL", "Pillow"), ("moderngl", "moderngl"))
               if importlib.util.find_spec(module) is None]
    if missing:
        cli.error("missing Python runtime dependency: %s. Install with: python -m pip install --group runtime "
                  "(or python -m pip install Pillow moderngl numpy)" % ", ".join(missing))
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


def archive_files(folder):
    share = folder/"share"
    return [*RELEASE_FILES, *(p.relative_to(folder).as_posix()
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


def call(work, script, *extra, engine=None, camera_track=None):
    engine = engine or root/"engine"
    env = os.environ.copy()
    env.pop("MOTION_STUDIO_RUN_TRACK", None)
    if camera_track is not None:
        env["MOTION_STUDIO_RUN_TRACK"] = camera_track
    if THEME_SPEC:
        env["MOTION_STUDIO_THEME"] = THEME_SPEC
    else:
        env.pop("MOTION_STUDIO_THEME", None)
    subprocess.run([sys.executable, engine/(script+".py"), args.course+".json", *extra],
                   cwd=work, env=env, check=True)


# The draft Blender export, geometry check and frame renderer do not read
# these browser resources. New engine files remain included by default.
_DRAFT_PAGE_ASSETS = {"assist.js", "camera.js", "playback.js", "transfer.html", "viewer.css", "viewer.js"}


def draft_engine_hashes(folder):
    return engine_hashes(folder, excluded=_DRAFT_PAGE_ASSETS)


def draft_frames():
    blender = args.blender if args.blender is not None else blender_command()
    raw = source.read_bytes()
    lesson = json.loads(raw)
    # Only these presentation fields can change without a new checked snapshot.
    for name in ("title", "subtitle", "closing", "summary"):
        lesson.pop(name, None)
    for chapter in lesson["chapters"]:
        chapter.pop("title", None)
        for step in chapter["steps"]:
            step.pop("title", None)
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
                cli.error("Engine changed while starting draft; retry")
            with timed("draft-blender-export"):
                subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1",
                                "--python", frozen/"export.py", "--", stage/source.name],
                               cwd=stage, check=True)
            with timed("draft-geometry-check"):
                call(stage, "check", engine=frozen, camera_track="write")
            hashes = {name: digest(stage/name) for name in files}
            (stage/manifest).write_text(json.dumps(dict(key=key, hashes=hashes)), encoding="utf-8")
            stage.rename(cache)
    try:
        expected = json.loads((cache/manifest).read_text(encoding="utf-8"))
        hashes = {name: digest(cache/name) for name in files}
        if engine_hashes(cache/"engine") != engine_id or expected != dict(key=key, hashes=hashes):
            raise ValueError("content mismatch")
    except (ValueError, OSError) as exc:
        cli.error(f"Invalid draft snapshot at {cache}; move it aside and retry ({exc})")
    # Reuse only the verified geometry and camera, never any previous frame.
    (cache/source.name).write_bytes(raw)
    previews = base / "draft-frames"
    previews.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=previews) as temp:
        stage = Path(temp) / "frames"
        stage.mkdir()
        with timed("draft-frames"):
            call(cache, "cut", "--movie-frames", str(stage), *map(str, args.frame),
                 engine=cache/"engine", camera_track="read")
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
            subprocess.run([*native, root/"engine/export.py", "--", course], cwd=work, check=True)
        with timed("geometry-check"):
            call(work, "check", camera_track="write")
        with timed("preview-frames"):
            call(work, "cut", "samples", camera_track="read")
        return

    engine = work/"engine"
    shutil.copytree(root/"engine", engine, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    source_digest = digest(course)
    receipt = dict(schema=1, course_sha256=source_digest, engine=engine_hashes(engine),
                   pipeline_sha256=digest(root/"studio.py"))
    fresh = work/"output"/args.course
    fresh.parent.mkdir()
    replay = work/"replay.py"
    with timed("freeze-replay"):
        call(work, "native_replay", "--out", str(replay), engine=engine)
    with timed("blender-export"):
        subprocess.run([*native, replay, "--", "--output", fresh], cwd=work, check=True)
    with timed("geometry-check"):
        call(work, "check", engine=engine, camera_track="write")
    with timed("render"):
        call(work, "render", engine=engine, camera_track="read")
    with timed("page"):
        call(work, "page", engine=engine, camera_track="read")
    if args.share:
        with timed("share"):
            call(work, "share", *(["--only", args.share] if args.share != "all" else []), engine=engine)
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
        cli.error("Use --version V11 or V11.1")
    target = (args.dest or root/"releases")/(args.course+"-"+args.version)
    if target.exists():
        cli.error("Release already exists, choose a new version")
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
    except (OSError, ValueError, KeyError, TypeError):
        cli.error("Build this version of the course before packing (missing or stale build receipt)")

    names = archive_files(published)
    if set(receipt["artifacts"]) != set(names):
        cli.error("Build artifacts do not match the receipt; rebuild before packing")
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
            cli.error("Build artifacts do not match the receipt; rebuild before packing")
        (stage/RECEIPT).write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n", encoding="utf-8")
        for f in (stage/"lesson.mp4", stage/"silent.mp4"):
            with timed(f"decode-{f.name}"):
                subprocess.run(["ffmpeg","-v","error","-xerror","-i",f,"-f","null","-"], check=True)
        bundle = stage/(target.name+"-offline.zip")
        with timed("zip-compress"), zipfile.ZipFile(bundle,"w",zipfile.ZIP_DEFLATED) as z:
            for name in [*names, RECEIPT]:
                z.write(stage/name,name)
            z.writestr("使用说明.txt", (
                "完整解压后打开 index.html 跟练。model.blend 是可编辑白模。\n"
                "独立重放（只需 Blender，指定尚不存在的输出目录）：\n"
                "blender -b --factory-startup --python-exit-code 1 --python replay.py -- --output replay-out\n"
                "replay.py 与成品来自同一次构建；replay.json 记录该次 Blender 版本。\n"
                "share/ 内有每步及整课合并版 GIF/WebP 与竖屏短片（如有）。"
            ).encode("utf-8-sig"))
        with timed("zip-verify"), zipfile.ZipFile(bundle) as z:
            if z.testzip() is not None:
                raise RuntimeError("Archive verification failed")
        sums=[]
        for f in sorted(p for p in stage.rglob("*") if p.is_file()):
            with f.open("rb") as fp:
                sums.append(hashlib.file_digest(fp,"sha256").hexdigest()+"  "+f.relative_to(stage).as_posix())
        (stage/"SHA256SUMS.txt").write_text("\n".join(sums)+"\n",encoding="utf8")
        try:
            stage.rename(target)
        except OSError:
            cli.error("Release already exists, choose a new version")
    print(target)

def main():
    with course_lock(base/".lock", args.course, args.action):
        for pending in (base/"runs").glob("*/.publishing"):
            recover(pending)
        if args.action=="pack":
            pack()
        elif args.action=="frames":
            draft_frames()
        else:
            build(args.action)


try:
    main()
except LockHeld as exc:
    cli.error(str(exc))