from pathlib import Path
import argparse, hashlib, json, shutil, subprocess, sys, tempfile, zipfile

root = Path(__file__).resolve().parent
cli = argparse.ArgumentParser()
cli.add_argument("action", choices=["preview","build","pack"])
cli.add_argument("course", choices=sorted(p.stem for p in (root/"courses").glob("*/*.json") if p.parent.name==p.stem))
cli.add_argument("--version")
cli.add_argument("--dest", type=Path, default=root/"releases")
cli.add_argument("--blender",default=shutil.which("blender") or "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")
args = cli.parse_args()
source=root/"courses"/args.course/(args.course+".json")
work=root/"build"/args.course
if args.action=="preview":work=work/"preview"
out = work/"output"/args.course

def run(script, *extra):
    subprocess.run([sys.executable, root/"engine"/(script+".py"), args.course+".json", *extra], cwd=work, check=True)

if args.action in ("preview","build"):
    work.mkdir(parents=True,exist_ok=True)
    if args.action=="build" and out.exists():
        (out/"built.sha256").write_text("building")
    shutil.copy2(source,work/source.name)
    subprocess.run([args.blender,"-b","--factory-startup","--python-exit-code","1","-P",root/"engine/export.py","--",work/source.name],cwd=work,check=True)
    run("check")
    if args.action=="preview":
        run("cut","samples")
    else:
        run("render")
        run("page")
        (out/"built.sha256").write_text(hashlib.sha256((work/source.name).read_bytes()).hexdigest())
else:
    import re
    if not re.fullmatch(r"V[0-9]+(?:[.][0-9]+)*", args.version or ""):
        cli.error("Use --version V11 or V11.1")
    target = args.dest/(args.course+"-"+args.version)
    if target.exists():
        cli.error("Release already exists, choose a new version")
    if not (out/"built.sha256").exists() or (out/"built.sha256").read_text()!=hashlib.sha256(source.read_bytes()).hexdigest():
        cli.error("Build this version of the course before packing")
    target.parent.mkdir(parents=True, exist_ok=True)
    names = ["index.html","lesson.mp4","cover.jpg","model.blend"]
    for f in (out/"lesson.mp4", work/"silent.mp4"):
        subprocess.run(["ffmpeg","-v","error","-xerror","-i",f,"-f","null","-"],check=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        stage = Path(temp)/"stage"
        stage.mkdir()
        for name in names:
            shutil.copy2(out/name,stage/name)
        shutil.copy2(work/"silent.mp4",stage)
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
        stage.rename(target)
    print(target)
