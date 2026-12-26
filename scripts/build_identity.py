"""Build identity for course releases: source, engine, toolchain, fonts, theme and config.

BuildID = sha256(canonical JSON of all inputs that can change the produced course assets).
It is recorded in the packed `build-inputs.json`, so a retried release can prove whether an
existing Release is the same product or a different build that must use a new version.

Commands (stdlib + engine theme modules; no Blender required):

    python scripts/build_identity.py compute goblet --source-commit <40-hex> --out build/identity.json
    python scripts/build_identity.py stamp goblet --identity build/identity.json
    python scripts/build_identity.py verify goblet --version V3 --identity build/identity.json
    python scripts/build_identity.py reuse goblet --version V3 --identity build/identity.json --check pack
    python scripts/build_identity.py compare --identity build/identity.json --receipt existing.json
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "engine"))
import releases_index  # noqa: E402
import presentation_identity  # noqa: E402
import theme as presentation_theme  # noqa: E402
import typeface  # noqa: E402

HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
RECEIPT = "build-inputs.json"


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def engine_hashes(folder):
    """Mirror of studio.py:engine_hashes (skip __pycache__ and *.pyc)."""
    result = {}
    folder = Path(folder)
    if not folder.is_dir():
        return result
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if "__pycache__" not in path.parts and path.suffix != ".pyc" and path.is_file():
            result[name] = digest(path)
    return result


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _first_line(text):
    for line in text.splitlines():
        line = line.strip()
        if line:
            return line
    return ""


def blender_version(command=None):
    command = command or os.environ.get("MOTION_STUDIO_BLENDER") or shutil.which("blender")
    if not command:
        for candidate in (Path.home() / "bin/blender", Path("/usr/local/bin/blender"), Path("/snap/bin/blender")):
            if candidate.is_file():
                command = str(candidate)
                break
    if not command:
        raise ValueError("cannot find Blender; pass --blender-version or set MOTION_STUDIO_BLENDER")
    proc = subprocess.run([str(command), "--version"], capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise ValueError(f"Blender version check failed: {proc.stderr.strip() or proc.returncode}")
    line = _first_line(proc.stdout)
    if line.lower().startswith("blender "):
        line = line[len("Blender "):].strip()
    if not line:
        raise ValueError("Blender --version printed nothing")
    return line


def ffmpeg_version(command=None):
    command = command or shutil.which("ffmpeg")
    if not command:
        raise ValueError("cannot find ffmpeg; pass --ffmpeg-version")
    proc = subprocess.run([str(command), "-version"], capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise ValueError(f"ffmpeg version check failed: {proc.stderr.strip() or proc.returncode}")
    line = _first_line(proc.stdout)
    match = re.search(r"\bffmpeg version\s+(\S+)", line)
    if match:
        return match.group(1)
    tokens = line.split()
    if len(tokens) >= 3 and tokens[0] == "ffmpeg":
        return tokens[2]
    raise ValueError(f"cannot parse ffmpeg version from {line!r}")


def _font_entry(path, bold):
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise ValueError(f"font file not found: {resolved}")
    index_env = os.environ.get("MOTION_STUDIO_FONT_INDEX")
    if index_env not in (None, ""):
        index = int(index_env)
    elif os.environ.get("MOTION_STUDIO_FONT_BOLD" if bold else "MOTION_STUDIO_FONT"):
        index = 0
    else:
        try:
            index = typeface._auto_index(str(resolved))
        except Exception:
            index = 0
    return {"sha256": digest(resolved), "index": index}


def _find_font(bold, explicit=None):
    if explicit:
        return Path(explicit)
    env_name = "MOTION_STUDIO_FONT_BOLD" if bold else "MOTION_STUDIO_FONT"
    env_value = os.environ.get(env_name)
    if env_value:
        return Path(env_value)
    for candidate in typeface.candidates(bool(bold)):
        if Path(candidate).is_file():
            return Path(candidate)
    raise ValueError(
        f"no {'bold' if bold else 'regular'} CJK font found; pass --font-{'bold' if bold else 'regular'}"
    )


def resolve_theme(course_doc, explicit=None, env=None):
    env = os.environ if env is None else env
    chosen = explicit or env.get(presentation_theme.ENV_VAR) or course_doc.get("theme") or presentation_theme.DEFAULT_THEME
    doc = presentation_theme.load(chosen)
    return {"id": doc["id"], "sha256": presentation_theme.fingerprint(doc)}


def compute_identity(root, course, source_commit=None, blender=None, ffmpeg=None,
                     theme=None, share="none", font_regular=None, font_bold=None,
                     presentation="legacy", v8_visuals=None):
    """Return the complete build identity document including its derived build_id."""
    root = Path(root).resolve()
    source = root / "courses" / course / f"{course}.json"
    if not source.is_file():
        raise ValueError(f"course source not found: {source}")
    if source_commit is None:
        proc = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            raise ValueError("cannot determine source commit; pass --source-commit")
        source_commit = proc.stdout.strip()
    if not isinstance(source_commit, str) or not HEX40.fullmatch(source_commit):
        raise ValueError(f"source commit must be 40 lowercase hex characters: {source_commit!r}")
    blender = blender or blender_version()
    ffmpeg = ffmpeg or ffmpeg_version()
    try:
        course_doc = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"cannot read course source {source}: {error}") from error
    if not isinstance(course_doc, dict):
        raise ValueError(f"course source {source} must be a JSON object")
    theme_info = resolve_theme(course_doc, explicit=theme)
    regular = _find_font(False, font_regular)
    bold = _find_font(True, font_bold)
    engine = engine_hashes(root / "engine")
    studio = root / "studio.py"
    if not engine:
        raise ValueError(f"engine directory is empty or missing: {root / 'engine'}")
    if not studio.is_file():
        raise ValueError(f"studio.py not found: {studio}")
    payload = {
        "schema": 1,
        "course": course,
        "source_commit": source_commit,
        "course_sha256": digest(source),
        "engine": engine,
        "engine_sha256": hashlib.sha256(canonical(engine)).hexdigest(),
        "pipeline_sha256": digest(studio),
        "blender_version": str(blender).strip(),
        "ffmpeg_version": str(ffmpeg).strip(),
        "fonts": {
            "regular": _font_entry(regular, False),
            "bold": _font_entry(bold, True),
        },
        "theme": theme_info,
        "config": {"share": share or "none"},
    }
    mode = presentation_identity.compute(root, presentation, v8_visuals)
    selected = presentation_identity.selected_inputs(root, course)
    if selected is not None and mode != selected:
        raise ValueError("build differs from selected course presentation identity")
    if mode is not None:
        payload["presentation"] = mode
    return {**payload, "build_id": hashlib.sha256(canonical(payload)).hexdigest()}


def _identity_from(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"cannot read identity {path}: {error}") from error
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError(f"{path}: identity schema must be 1")
    if not isinstance(data.get("build_id"), str) or not HEX64.fullmatch(data["build_id"]):
        raise ValueError(f"{path}: identity build_id must be 64 lowercase hex characters")
    if data.get("presentation") is not None:
        presentation_identity.validate(data["presentation"])
        payload={k:v for k,v in data.items() if k!="build_id"}
        if hashlib.sha256(canonical(payload)).hexdigest()!=data["build_id"]:
            raise ValueError("shared BuildID differs from its input identity")
    return data


def _require_matching_identity(receipt, identity, where):
    if not isinstance(receipt, dict) or receipt.get("schema") != 1:
        raise ValueError(f"{where}: receipt schema must be 1")
    if receipt.get("course_sha256") != identity.get("course_sha256"):
        raise ValueError(f"{where}: course hash does not match build identity")
    if receipt.get("engine") != identity.get("engine"):
        raise ValueError(f"{where}: engine hashes do not match build identity")
    if receipt.get("pipeline_sha256") != identity.get("pipeline_sha256"):
        raise ValueError(f"{where}: studio.py hash does not match build identity")
    presentation_identity.matching(receipt, identity)
    recorded = receipt.get("build_identity")
    if not isinstance(recorded, dict):
        raise ValueError(f"{where}: missing build_identity")
    if recorded.get("build_id") != identity.get("build_id"):
        raise ValueError(
            f"{where}: BuildID mismatch (recorded {recorded.get('build_id')!r}, "
            f"current {identity.get('build_id')!r})"
        )
    if recorded.get("source_commit") != identity.get("source_commit"):
        raise ValueError(f"{where}: source_commit does not match build identity")
    if recorded.get("presentation") != identity.get("presentation"):
        raise ValueError(f"{where}: recorded presentation differs from build identity")


def stamp_receipt(root, course, identity, receipt=None):
    """Attach the build identity to the build output's build-inputs.json before packing."""
    root = Path(root)
    receipt_path = Path(receipt) if receipt else root / "build" / course / "output" / course / RECEIPT
    try:
        data = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"cannot read build receipt {receipt_path}: {error}") from error
    if data.get("schema") != 1:
        raise ValueError(f"{receipt_path}: receipt schema must be 1")
    for key in ("course_sha256", "engine", "pipeline_sha256"):
        if data.get(key) != identity.get(key):
            raise ValueError(f"{receipt_path}: receipt {key} does not match build identity")
    presentation_identity.matching(data, identity)
    data["build_identity"] = identity
    text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=receipt_path.parent,
                                         prefix=receipt_path.name + ".", suffix=".tmp", delete=False)
    try:
        with handle:
            handle.write(text)
        os.replace(handle.name, receipt_path)
    except BaseException:
        Path(handle.name).unlink(missing_ok=True)
        raise
    return receipt_path


def _read_sums(path):
    sums = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match:
            raise ValueError(f"{path}: malformed SHA256SUMS line {line!r}")
        digest_hex, name = match.groups()
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError(f"{path}: unsafe path {name!r}")
        sums[rel.as_posix()] = digest_hex
    return sums


def verify_release(root, course, version, identity):
    """Verify a packed release folder and its SHA256SUMS against the build identity."""
    root = Path(root)
    folder = root / "releases" / f"{course}-{version}"
    if not folder.is_dir():
        raise ValueError(f"packed release folder not found: {folder}")
    required = ["index.html", "lesson.mp4", f"{course}-{version}-offline.zip", RECEIPT, "SHA256SUMS.txt"]
    missing = [name for name in required if not (folder / name).is_file()]
    if missing:
        raise ValueError(f"{folder}: incomplete release, missing {', '.join(missing)}")
    try:
        receipt = json.loads((folder / RECEIPT).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"{folder}: unreadable {RECEIPT}: {error}") from error
    _require_matching_identity(receipt, identity, str(folder / RECEIPT))
    sums = _read_sums(folder / "SHA256SUMS.txt")
    actual = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS.txt":
            actual[path.relative_to(folder).as_posix()] = digest(path)
    if set(sums) != set(actual):
        extra = sorted(set(sums) - set(actual))
        absent = sorted(set(actual) - set(sums))
        raise ValueError(f"{folder}: SHA256SUMS file set differs (missing entries: {extra}, unlisted: {absent})")
    bad = sorted(name for name, value in sums.items() if actual[name] != value)
    if bad:
        raise ValueError(f"{folder}: SHA256SUMS mismatch: {', '.join(bad[:6])}")
    return {"ok": True, "folder": str(folder), "build_id": identity["build_id"], "files": len(actual)}


def build_ready(root, course, identity):
    """True when the published build output (and silent video) matches the identity."""
    root = Path(root)
    output = root / "build" / course / "output" / course
    receipt_path = output / RECEIPT
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        _require_matching_identity(receipt, identity, str(receipt_path))
        artifacts = receipt.get("artifacts")
        silent_sha = receipt.get("silent_sha256")
        if not isinstance(artifacts, dict) or not artifacts or not isinstance(silent_sha, str):
            return False
        for name, expected in artifacts.items():
            path = output / name
            if not path.is_file() or digest(path) != expected:
                return False
        silent = root / "build" / course / "silent.mp4"
        return silent.is_file() and digest(silent) == silent_sha
    except (OSError, UnicodeError, ValueError, TypeError):
        return False


def reuse_status(root, course, version, identity):
    """Report whether an interrupted build/pack can be resumed without re-running Blender."""
    pack_ready = False
    try:
        verify_release(root, course, version, identity)
        pack_ready = True
    except ValueError:
        pack_ready = False
    return {"build_ready": build_ready(root, course, identity), "pack_ready": pack_ready}


def compare_receipt(identity, receipt_path):
    receipt = json.loads(Path(receipt_path).read_text(encoding="utf-8"))
    recorded = receipt.get("build_identity") if isinstance(receipt, dict) else None
    if not isinstance(recorded, dict):
        return False, "existing release receipt has no build_identity"
    if receipt.get("presentation") is not None or identity.get("presentation") is not None:
        try:
            presentation_identity.matching(receipt, identity)
        except ValueError as exc:
            return False, str(exc)
        if recorded.get("presentation") != identity.get("presentation"):
            return False, "recorded presentation differs"
    if recorded.get("build_id") != identity.get("build_id"):
        return False, f"BuildID differs ({recorded.get('build_id')!r} != {identity.get('build_id')!r})"
    if recorded.get("source_commit") != identity.get("source_commit"):
        return False, f"source_commit differs ({recorded.get('source_commit')!r} != {identity.get('source_commit')!r})"
    return True, "BuildID and source_commit match"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compute and verify course BuildID / release identity")
    commands = parser.add_subparsers(dest="command", required=True)

    compute = commands.add_parser("compute")
    compute.add_argument("course")
    compute.add_argument("--root", type=Path, default=ROOT)
    compute.add_argument("--source-commit")
    compute.add_argument("--blender-version")
    compute.add_argument("--ffmpeg-version")
    compute.add_argument("--theme")
    compute.add_argument("--share", default="none")
    compute.add_argument("--font-regular")
    compute.add_argument("--font-bold")
    compute.add_argument("--presentation", choices=("legacy", "shared"), default="legacy")
    compute.add_argument("--v8-visuals", type=Path)
    compute.add_argument("--out", type=Path)

    stamp = commands.add_parser("stamp")
    stamp.add_argument("course")
    stamp.add_argument("--root", type=Path, default=ROOT)
    stamp.add_argument("--identity", type=Path, required=True)
    stamp.add_argument("--receipt", type=Path)

    verify = commands.add_parser("verify")
    verify.add_argument("course")
    verify.add_argument("--version", required=True)
    verify.add_argument("--root", type=Path, default=ROOT)
    verify.add_argument("--identity", type=Path, required=True)

    reuse = commands.add_parser("reuse")
    reuse.add_argument("course")
    reuse.add_argument("--version", required=True)
    reuse.add_argument("--root", type=Path, default=ROOT)
    reuse.add_argument("--identity", type=Path, required=True)
    reuse.add_argument("--check", choices=("build", "pack", "all"), default="all")

    compare = commands.add_parser("compare")
    compare.add_argument("--identity", type=Path, required=True)
    compare.add_argument("--receipt", type=Path, required=True)

    args = parser.parse_args(argv)
    if args.command == "compare":
        try:
            identity = _identity_from(args.identity)
            ok, message = compare_receipt(identity, args.receipt)
        except (OSError, UnicodeError, ValueError) as error:
            print(json.dumps({"ok": False, "message": str(error)}, ensure_ascii=False))
            return 1
        print(json.dumps({"ok": ok, "message": message}, ensure_ascii=False))
        return 0 if ok else 1
    try:
        if args.command == "compute":
            identity = compute_identity(
                args.root, args.course, source_commit=args.source_commit,
                blender=args.blender_version, ffmpeg=args.ffmpeg_version, theme=args.theme,
                share=args.share, font_regular=args.font_regular, font_bold=args.font_bold,
                presentation=args.presentation, v8_visuals=args.v8_visuals,
            )
            text = json.dumps(identity, ensure_ascii=False, indent=2) + "\n"
            if args.out:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(text, encoding="utf-8")
            print(text, end="")
            return 0
        identity = _identity_from(args.identity)
        if args.command == "stamp":
            path = stamp_receipt(args.root, args.course, identity, receipt=args.receipt)
            print(json.dumps({"ok": True, "receipt": str(path), "build_id": identity["build_id"]}, ensure_ascii=False))
            return 0
        if args.command == "verify":
            result = verify_release(args.root, args.course, args.version, identity)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        if args.command == "reuse":
            status = reuse_status(args.root, args.course, args.version, identity)
            print(json.dumps({"ok": True, **status}, ensure_ascii=False))
            wanted = {"build": "build_ready", "pack": "pack_ready", "all": "pack_ready"}[args.check]
            return 0 if status[wanted] else 1
    except (OSError, UnicodeError, ValueError, TypeError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())