from pathlib import Path
import argparse, hashlib, json, shutil, subprocess, sys, tempfile, zipfile

root = Path(__file__).resolve().parent
cli = argparse.ArgumentParser()
cli.add_argument("action", choices=["preview","build","pack"])
cli.add_argument("course", choices=["cup"])
cli.add_argument("--version")
cli.add_argument("--dest", type=Path, default=root.parent.parent/"3D动画"/"发布")
args = cli.parse_args()
work = root/"courses"/args.course
out = work/"output"/args.course

def run(script, *extra):
    subprocess.run([sys.executable, root/"engine"/(script+".py"), args.course+".json", *extra], cwd=work, check=True)

if args.action == "preview":
    run("cut", "4.3", "34", "45", "58.6")
elif args.action == "build":
    run("render")
    run("page")
else:
    import re
    if not re.fullmatch(r"V[0-9]+(?:[.][0-9]+)*", args.version or ""):
        cli.error("Use --version V11 or V11.1")
    target = args.dest/(args.course+"-"+args.version)
    if target.exists():
        cli.error("Release already exists, choose a new version")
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
            z.writestr("使用说明.txt","完整解压后打开 index.html 跟练。空格继续。model.blend 是成品白模，釉色为演示效果。".encode("utf-8-sig"))
        with zipfile.ZipFile(bundle) as z:
            if z.testzip() is not None:
                raise RuntimeError("Archive verification failed")
        sums = [hashlib.file_digest(f.open("rb"),"sha256").hexdigest()+"  "+f.name for f in sorted(stage.iterdir())]
        (stage/"SHA256SUMS.txt").write_text("\n".join(sums)+"\n",encoding="utf8")
        stage.rename(target)
    print(target)
