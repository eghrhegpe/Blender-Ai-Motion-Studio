"""Build local, content-addressed source lessons from reviewed GitHub inputs."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import base64
from html import escape
import json
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "scripts/course_sources"
ATELIER = ROOT / "workbench/benchmark-to-tutorial/atelier/opus"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def fetch(source, cache, offline):
    repo, rev = source["repository"], source["revision"]
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not re.fullmatch("[a-f0-9]{40}", rev):
        raise ValueError("Expected GitHub owner/repository and full commit")
    prefix = source["path"]
    if any(s in ("", ".", "..") for s in (repo + "/" + prefix).split("/")):
        raise ValueError("Unsafe GitHub path")

    def install(pair):
        name, spec = pair
        expected, blob = spec["sha256"], spec["blob"]
        if not re.fullmatch("[0-9a-f]{40}", blob):
            raise ValueError("Invalid blob")
        if not re.fullmatch(r"(?:src/\w+|gen(?:/lib)?|shared)/\w+\.m?js", name) or not re.fullmatch("[0-9a-f]{64}", expected):
            raise ValueError(f"Invalid source entry: {name}")
        file = cache / name
        if file.is_file() and digest(file) == expected:
            return 0
        if offline:
            raise ValueError(f"Unverified offline input: {name}")
        url = f"https://raw.githubusercontent.com/{repo}/{rev}/{quote(prefix)}/{name}"
        try:
            with urlopen(url, timeout=40) as response:
                data = response.read(2_000_000)
        except OSError:
            with urlopen(f"https://api.github.com/repos/{repo}/git/blobs/{blob}", timeout=40) as response:
                data = base64.b64decode(json.loads(response.read(3_000_000))["content"])
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch: {name}")
        file.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=file.parent, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(file)
        return 1

    with ThreadPoolExecutor(max_workers=5) as pool:
        total = sum(pool.map(install, source["files"].items()))
    print(f"Verified {len(source['files'])} files ({total} downloaded)", flush=True)


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def scan_patterns(work, src, modules):
    scan = subprocess.run(["node", SOURCES / "scan.mjs", work, src],
                          input=json.dumps(modules), encoding="utf-8", stdout=subprocess.PIPE,
                          timeout=30, check=True)
    return json.loads(scan.stdout)


def import_course(cid, offline=False):
    if not re.fullmatch("[a-z0-9][a-z0-9_-]*", cid):
        raise ValueError("Invalid course ID")
    from .course_sources import practice, source_preview
    manifest = SOURCES / f"{cid}.json"
    if not manifest.is_file():
        raise ValueError(f"No reviewed manifest: {cid}")
    source = json.loads(manifest.read_text(encoding="utf-8"))
    adapters = {
        "opus-atelier": ("秋庭观星画室", ATELIER),
        "opus-park": ("晴空水上乐园", ATELIER.parents[1] / "park"),
    }
    if cid not in adapters or source["adapter"] != cid or source["license"] != "MIT":
        raise ValueError("Unsupported adapter or license")
    topic, adapter = adapters[cid]
    if (source["repository"], source["revision"], source["path"]) != (
        "Wendystar0628/AI-All-Round-Bench", "c083134787cb132a1cf887357833838cd430ae6f",
        f"archives/aesthetics/Claude/Opus5.6/{topic}/submission",
    ):
        raise ValueError("Submission does not match the reviewed adapter")
    cache = ROOT / "build" / cid / "source" / source["revision"]
    fetch(source, cache, offline)
    store = ROOT / "releases" / "source-lessons" / cid
    store.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=store) as temp:
        work = Path(temp)
        src, out = work / "input", work / "output"
        out.mkdir()
        for name, spec in source["files"].items():
            file = src / name
            file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(cache / name, file)
            if digest(file) != spec["sha256"]:
                raise ValueError(f"Source changed during staging: {name}")
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(SOURCES / name, work / name)
        npm = shutil.which("npm")
        if not npm:
            raise FileNotFoundError("Course import requires npm on PATH")
        subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund",
                        *(["--offline"] if offline else [])], cwd=work, check=True)
        subprocess.run([sys.executable, adapter / "build.py", src, work / "node_modules/three/build",
                        "--verify", "--output", out], check=True, timeout=180)
        shutil.copyfile(ATELIER.parents[1] / "LICENSE.upstream", out / "LICENSE.upstream")
        shutil.copyfile(manifest, out / "source.json")
        course = json.loads((out / "course.json").read_text(encoding="utf-8"))
        practice.attach(course, source, src)
        modules = sorted(name for name in source["files"] if name.endswith((".js", ".mjs")))
        course["patterns"] = scan_patterns(work, src, modules)
        for match in course["patterns"]:
            match["sha256"] = source["files"][match["file"]]["sha256"]
        examples = practice.examples(course["patterns"], source)
        source_preview.build(cid, out, course)
        write_json(out / "course.json", course)
        title = escape(source["title"])
        links = []
        for page in course["pages"]:
            file = page["file"]
            if not re.fullmatch(r"[a-z0-9_-]+\.html", file) or not (out / file).is_file():
                raise ValueError(f"Invalid lesson page: {file}")
            links.append(practice.card(page, source))
        (out / "index.html").write_text(
            f'<!doctype html><meta charset="utf-8"><title>{title}</title>'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<style>{practice.STYLE}</style>'
            f'<h1>{title}</h1><p>Opus 5.6 作品跟练 · 先预测，再展开答案。练习由 BAMS 推导，不计入原评测。</p>' + ''.join(links) + examples +
            f'<p>{escape(source["repository"])} · <a href="source.json">来源</a> · '
            '<a href="LICENSE.upstream">MIT</a></p>', encoding="utf-8")
        files = {f.name: digest(f) for f in sorted(out.iterdir())}
        write_json(out / "checksums.json", files)
        dest = store / digest(out / "checksums.json")
        if dest.exists():
            for path in out.iterdir():
                if digest(dest / path.name) != digest(path):
                    raise ValueError(f"Existing package damaged: {dest}")
        else:
            out.rename(dest)
        print(dest / "index.html")
