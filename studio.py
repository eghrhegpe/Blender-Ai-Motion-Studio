from pathlib import Path
import argparse, contextlib, hashlib, json, os, shutil, subprocess, sys, tempfile, time, zipfile

root = Path(__file__).resolve().parent
cli = argparse.ArgumentParser()
cli.add_argument("action", choices=["preview","build","pack"])
cli.add_argument("course", choices=sorted(p.stem for p in (root/"courses").glob("*/*.json") if p.parent.name==p.stem))
cli.add_argument("--version")
cli.add_argument("--dest", type=Path, default=root/"releases")
cli.add_argument("--blender",default=shutil.which("blender") or "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")
args = cli.parse_args()
source=root/"courses"/args.course/(args.course+".json")
base=root/"build"/args.course
published=base/"output"/args.course
work=base if args.action=="pack" else base/("preview" if args.action=="preview" else Path("runs")/f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}")

@contextlib.contextmanager
def course_lock(path):
    """One preview/build/pack per course at a time. The OS releases the lock if the process dies."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(path, "a+b")
    held = False
    try:
        fh.seek(0)
        try:
            if os.name == "nt":
                import msvcrt; msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl; fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            held = True
        except OSError:
            fh.seek(1); who = fh.read().decode("utf8","replace").strip()
            cli.error(f"Another studio run is using {args.course} right now ({who or 'lock held'}); wait for it to finish")
        fh.seek(0); fh.truncate(1)
        fh.write(f"pid {os.getpid()} {args.action} started {time.strftime('%H:%M:%S')}".encode()); fh.flush()
        yield
    finally:
        if held:
            try:
                fh.seek(0)
                if os.name == "nt":
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(fh, fcntl.LOCK_UN)
            finally:
                fh.close()
        else:
            fh.close()

def call(work, script, *extra):
    subprocess.run([sys.executable, root/"engine"/(script+".py"), args.course+".json", *extra], cwd=work, check=True)

def build(action):
    work.mkdir(parents=True,exist_ok=True)
    shutil.copy2(source,work/source.name)
    subprocess.run([args.blender,"-b","--factory-startup","--python-exit-code","1","-P",root/"engine/export.py","--",work/source.name],cwd=work,check=True)
    call(work,"check")
    if action=="preview":
        call(work,"cut","samples")
        return
    call(work,"render")
    call(work,"page")
    fresh=work/"output"/args.course
    (fresh/"built.sha256").write_text(hashlib.sha256((work/source.name).read_bytes()).hexdigest())
    if not (work/"silent.mp4").exists():
        raise RuntimeError("render produced no silent.mp4")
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
            marker.write_text("files")
            swap_in_place(work)
        # Commit point. Same-volume replacement consumes the staged video.
        (work/"silent.mp4").replace(base/"silent.mp4")
    except Exception:
        recover(marker)
        raise
    recover(marker)

def swap_in_place(work):
    """Replace published files one by one. Originals move to work/previous so recover() can undo it."""
    fresh = work/"output"/args.course
    backup = work/"previous"
    backup.mkdir()
    names = sorted(p.name for p in fresh.iterdir() if p.is_file())
    (backup/"installed.json").write_text(json.dumps(names))
    published.mkdir(parents=True, exist_ok=True)
    for name in names:
        if name == "built.sha256":
            continue
        target = published/name
        if target.exists():
            target.replace(backup/name)
        (fresh/name).replace(target)
    if (fresh/"built.sha256").exists():
        (fresh/"built.sha256").replace(published/"built.sha256")
    for p in list(published.iterdir()):
        if p.is_file() and p.name not in names:
            p.replace(backup/("extra-"+p.name))

def recover(marker):
    """Under the course lock. Each rename can be retried after interruption."""
    run = marker.parent
    mode = marker.read_text() if marker.exists() else ""
    if (run/"silent.mp4").exists():
        if mode == "files":
            restore_in_place(run)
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
    for name in installed:
        saved = backup/name
        if saved.exists():
            saved.replace(published/name)
        elif (published/name).exists():
            (published/name).unlink()
    for saved in list(backup.iterdir()):
        if saved.name.startswith("extra-") and saved.is_file():
            saved.replace(published/saved.name[len("extra-"):])

def pack():
    import re
    if not re.fullmatch(r"V[0-9]+(?:[.][0-9]+)*", args.version or ""):
        cli.error("Use --version V11 or V11.1")
    target = args.dest/(args.course+"-"+args.version)
    if target.exists():
        cli.error("Release already exists, choose a new version")
    if not (published/"built.sha256").exists() or (published/"built.sha256").read_text()!=hashlib.sha256(source.read_bytes()).hexdigest() or not (base/"silent.mp4").exists():
        cli.error("Build this version of the course before packing")
    target.parent.mkdir(parents=True, exist_ok=True)
    names = ["index.html","lesson.mp4","cover.jpg","model.blend"]
    for f in (published/"lesson.mp4", base/"silent.mp4"):
        subprocess.run(["ffmpeg","-v","error","-xerror","-i",f,"-f","null","-"],check=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        stage = Path(temp)/"stage"
        stage.mkdir()
        for name in names:
            shutil.copy2(published/name,stage/name)
        shutil.copy2(base/"silent.mp4",stage)
        bundle = stage/(target.name+"-offline.zip")
        with zipfile.ZipFile(bundle,"w",zipfile.ZIP_DEFLATED) as z:
            for name in names:
                z.write(stage/name,name)
            z.writestr("使用说明.txt","完整解压后打开 index.html 跟练。空格继续。model.blend 是成品白模，材质为演示效果。".encode("utf-8-sig"))
        with zipfile.ZipFile(bundle) as z:
            if z.testzip() is not None:
                raise RuntimeError("Archive verification failed")
        sums=[]
        for f in sorted(stage.iterdir()):
            with f.open("rb") as fp:
                sums.append(hashlib.file_digest(fp,"sha256").hexdigest()+"  "+f.name)
        (stage/"SHA256SUMS.txt").write_text("\n".join(sums)+"\n",encoding="utf8")
        try:
            stage.rename(target)
        except OSError:
            cli.error("Release already exists, choose a new version")
    print(target)

with course_lock(base/".lock"):
    for pending in (base/"runs").glob("*/.publishing"):
        recover(pending)
    if args.action=="pack":
        pack()
    else:
        build(args.action)