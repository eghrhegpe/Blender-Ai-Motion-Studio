#!/usr/bin/env python3
"""Resolve (or install) the external, pinned Arachne 0.4.0 runtime.

Arachne is not bundled with BAMS and this script never modifies an Arachne
installation.  On Windows x64, --install downloads the upstream portable
release and checks the pinned official SHA-256 manifest and archive before
extracting into a fresh directory outside BAMS.  Linux has no permanent
official v0.4.0 release binary; supply an independently installed resources
directory (e.g. a locally built native release) instead.  No expiring Actions
artifact URL is used.  Stdout is the JSON descriptor for callers.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request
import urllib.error
import urllib.parse
import zipfile
from pathlib import Path

VERSION = "0.4.0"
NODE_VERSION = "24.22.3"
WINDOWS_SOURCE_COMMIT = "9b5084f59ce06e45e129710192a976996c4f2f61"
RELEASE_URL = "https://github.com/AvroraCL/arachne/releases/download/v0.4.0"
WINDOWS_ASSET = "Arachne-0.4.0-windows-x64.zip"
WINDOWS_SHA256 = "a9ff0df6effb02dc69975e332644b166ce869364c379c1bd087f1a75eff395a2"
MANIFEST = "SHA256SUMS.txt"
MANIFEST_SHA256 = "dec295dd2e670ed8a66b25d4c3c794be03949f6a932b4ab809494a0d75c03106"
# These hashes are also published in the fixed release's expanded assets:
# https://github.com/AvroraCL/arachne/releases/expanded_assets/v0.4.0
OFFICIAL_DOWNLOAD_HOSTS = {
    "github.com",
    "release-assets.githubusercontent.com",
    "objects.githubusercontent.com",
}

class RuntimeError_(RuntimeError):
    """An unmet runtime precondition; never silently fall back to another version."""


def _runtime_root(path: Path) -> Path:
    """Locate exactly one official resources directory, reject ambiguous layouts."""
    path = path.resolve()
    if not path.is_dir():
        raise RuntimeError_(f"Arachne directory does not exist: {path}")
    console_suffix = Path("workspace") / "workbench" / "console" / "server.mjs"
    # The usual cases are package-root/resources and resources itself.  Allow
    # a containing portable-package folder or Linux install prefix without
    # guessing a runtime from an unrelated matching basename.
    candidates: set[Path] = set()
    for p in [path, path / "resources"]:
        if (p / console_suffix).is_file():
            candidates.add(p.resolve())
    if not candidates:
        for f in path.rglob("server.mjs"):
            if f.parts[-4:] == console_suffix.parts:
                candidates.add(f.parents[3].resolve())
    # A symlink escaping the requested root is not a matching runtime.
    candidates = {p for p in candidates if p.is_relative_to(path)}
    if len(candidates) != 1:
        raise RuntimeError_(f"Expected one Arachne resources directory under {path}; "
                            f"found {len(candidates)}")
    return next(iter(candidates))


def _inside(p: Path, base: Path) -> bool:
    return p.resolve().is_relative_to(base) and p.is_file() and p.stat().st_size > 0


def _binary(base: Path, options: list[str]) -> Path:
    """Find an explicitly allowed bundled executable, never one found on PATH."""
    result = [base / p for p in options if _inside(base / p, base)]
    if len(result) != 1:
        raise RuntimeError_(f"Expected one bundled executable under {base} "
                            f"({', '.join(options)}); found {len(result)}")
    return result[0].resolve()


def _browser(base: Path, system: str) -> Path:
    names = ("chrome-headless-shell.exe",) if system == "Windows" else ("chrome-headless-shell",)
    # Packaging may contain the unpacked platform-specific subdirectory.
    candidates = {f.resolve() for n in names for f in base.rglob(n) if _inside(f, base)}
    if len(candidates) != 1:
        raise RuntimeError_(f"Expected one bundled Chromium Headless Shell under {base}; "
                            f"found {len(candidates)}")
    return next(iter(candidates))


def _node_path(resources: Path, system: str, explicit: Path | str | None) -> tuple[Path, str]:
    if explicit is not None:
        node = Path(explicit).expanduser().resolve()
        if not node.is_file() or node.stat().st_size <= 0:
            raise RuntimeError_(f"Explicit Node executable does not exist: {node}")
        return node, "external"
    if system == "Windows":
        # The real official Win portable ZIP does not bundle node.exe. CI uses
        # a pinned setup-node action; validate its version before any work.
        located = shutil.which("node")
        if not located:
            raise RuntimeError_(f"Windows needs explicit --node or Node {NODE_VERSION} on PATH")
        return Path(located).resolve(), "external"
    return _binary(resources / "runtime" / "node", ["node", "bin/node"]), "bundled"


def _resolve_layout(path: Path, system: str, explicit_node: Path | str | None = None) -> dict[str, str]:
    resources = _runtime_root(path)
    console = resources / "workspace" / "workbench" / "console"
    runtime = resources / "runtime"
    if system not in {"Windows", "Linux"}:
        raise RuntimeError_(f"Unsupported host platform: {system}")
    name = "arachne.exe" if system == "Windows" else "arachne"
    cli = _binary(console, [name])
    node, node_source = _node_path(resources, system, explicit_node)
    browser = _browser(runtime / "browser", system)
    # The official headless renderer uses modules/services from this exact
    # console directory, not the Electron launcher.
    for rel in ["server.mjs", "render-browser.mjs", "public/paint.html", "public/viewport3d.mjs"]:
        if not _inside(console / rel, console):
            raise RuntimeError_(f"Missing official console module: {rel}")
    metadata_path = resources / "build-info.json"
    if not _inside(metadata_path, resources):
        raise RuntimeError_("Missing official resources/build-info.json")
    build = json.loads(metadata_path.read_text(encoding="utf-8"))
    if build.get("version") != VERSION or build.get("packageVersion") != VERSION:
        raise RuntimeError_(f"Arachne package version must be {VERSION}; found "
                            f"{build.get('version')!r}/{build.get('packageVersion')!r}")
    expected_platform = "windows-x64" if system == "Windows" else "linux-x64"
    # Official package format uses win32-x64 or windows-x64; exact platform
    # matching is independently confirmed by the executable invocation.
    allow_platform = {expected_platform, "win32-x64"} if system == "Windows" else {expected_platform}
    if build.get("platform") not in allow_platform:
        raise RuntimeError_(f"Wrong bundled platform: {build.get('platform')!r}")
    source_commit = build.get("sourceCommit")
    if not isinstance(source_commit, str) or not re.fullmatch(r"[a-f0-9]{40}", source_commit) or build.get("sourceDirty") is not False:
        raise RuntimeError_("Official build-info must identify a clean source commit")
    if system == "Windows" and source_commit != WINDOWS_SOURCE_COMMIT:
        raise RuntimeError_(f"Unexpected Windows release source commit: {source_commit}")
    return {
        "version": VERSION,
        "platform": expected_platform,
        "sourceCommit": source_commit,
        "resources": str(resources),
        "console": str(console),
        "node": str(node),
        "nodeSource": node_source,
        "nodeVersion": NODE_VERSION,
        "cli": str(cli),
        "browser": str(browser),
    }


def _probe_node(node: Path | str) -> None:
    try:
        r = subprocess.run([str(node), "--version"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=20, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError_(f"Cannot execute selected Node: {exc}") from exc
    if r.stdout.strip() != f"v{NODE_VERSION}":
        raise RuntimeError_(f"Expected pinned Node v{NODE_VERSION}; found {r.stdout.strip()!r}")


def _probe(desc: dict[str, str]) -> None:
    """Invoke only the explicit, caller-provided or hash-verified binaries."""
    _probe_node(desc["node"])
    try:
        r = subprocess.run([desc["cli"], "--version"], cwd=desc["console"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=20, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError_(f"Cannot execute bundled Arachne CLI: {exc}") from exc
    version = r.stdout.strip()
    if not re.fullmatch(r"arachne\s+" + re.escape(VERSION), version, re.I):
        raise RuntimeError_(f"Expected 'arachne {VERSION}' from CLI; found {version!r}")


def resolve_runtime(runtime_dir: Path | str, node: Path | str | None = None) -> dict[str, str]:
    """Resolve an existing external runtime for this host, with native version probe."""
    desc = _resolve_layout(Path(runtime_dir), platform.system(), node)
    _probe(desc)
    return desc


def _official_https(url: str) -> bool:
    p = urllib.parse.urlsplit(url)
    return p.scheme == "https" and p.hostname in OFFICIAL_DOWNLOAD_HOSTS and p.port in (None, 443) and p.username is None


class _OfficialRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _official_https(newurl):
            raise RuntimeError_("Official release attempted redirect outside approved GitHub HTTPS hosts")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(url: str, target: Path, expected_sha256: str, max_bytes: int) -> None:
    if not _official_https(url):
        raise RuntimeError_("Runtime download must use the official public GitHub release")
    opener = urllib.request.build_opener(_OfficialRedirects())
    req = urllib.request.Request(url, headers={"User-Agent": "BAMS-external-runtime/0.4.0"})
    sha = hashlib.sha256()
    size = 0
    with opener.open(req, timeout=120) as resp, target.open("xb") as out:
        if not _official_https(resp.geturl()):
            raise RuntimeError_("Official runtime download resolved to unexpected host")
        while data := resp.read(2**20):
            size += len(data)
            if size > max_bytes:
                raise RuntimeError_("Official runtime download exceeds expected size bound")
            sha.update(data)
            out.write(data)
    if sha.hexdigest() != expected_sha256:
        raise RuntimeError_(f"SHA-256 mismatch for official asset {target.name}")


def _manifest_hash(file: Path) -> str:
    hashes = []
    for line in file.read_text(encoding="ascii").splitlines():
        m = re.fullmatch(r"([a-fA-F0-9]{64})\s+\*?" + re.escape(WINDOWS_ASSET), line.strip())
        if m:
            hashes.append(m.group(1).lower())
    if hashes != [WINDOWS_SHA256]:
        raise RuntimeError_("Official manifest does not contain the unique expected Windows archive SHA")
    return hashes[0]


def _safe_extract(archive: Path, dest: Path) -> None:
    """Extract only ordinary files/directories; reject path traversal, ADS and zip aliases."""
    with zipfile.ZipFile(archive) as zf:
        seen: set[str] = set()
        if sum(x.file_size for x in zf.infolist()) > 3 * (2**30):
            raise RuntimeError_("Official runtime ZIP exceeds resource size bound")
        for entry in zf.infolist():
            raw = entry.filename
            if "\\" in raw or raw.startswith("/") or "\x00" in raw:
                raise RuntimeError_("Unsafe path in runtime ZIP")
            parts = raw.rstrip("/").split("/")
            if any(not p or p in (".", "..") or ":" in p or p.endswith((".", " "))
                   for p in parts):
                raise RuntimeError_("Unsafe path in runtime ZIP")
            mode = (entry.external_attr >> 16) & 0xFFFF
            typ = stat.S_IFMT(mode)
            if typ not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise RuntimeError_("Non-regular file in runtime ZIP")
            # Windows paths are case-insensitive. Duplicate names may alias.
            key = "/".join(parts).casefold()
            if key in seen:
                raise RuntimeError_("Duplicate path in runtime ZIP")
            seen.add(key)
            out = dest.joinpath(*parts)
            if not out.resolve().is_relative_to(dest.resolve()):
                raise RuntimeError_("Runtime ZIP entry escapes destination")
            if entry.is_dir():
                out.mkdir(parents=True, exist_ok=True)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            # ZipExtFile checks member CRC while reading; never reuse stale files.
            with zf.open(entry) as src, out.open("xb") as dst:
                shutil.copyfileobj(src, dst, 2**20)


def install_windows(runtime_dir: Path | str, node: Path | str | None = None) -> dict[str, str]:
    """Install the upstream Windows x64 release into a fresh external path."""
    if platform.system() != "Windows" or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise RuntimeError_("Automatic install is only available for Windows x64. "
                            "Linux needs an explicitly installed external resources path.")
    # Official portable Windows release omits Node; verify the external
    # pinned Node before spending bandwidth. CI setup-node supplies it.
    external_node, _ = _node_path(Path("."), "Windows", node)
    _probe_node(external_node)
    dest = Path(runtime_dir).expanduser().resolve()
    repo = Path(__file__).resolve().parents[1]
    if dest.is_relative_to(repo):
        raise RuntimeError_("Arachne runtime must be installed outside the BAMS repository")
    if dest.exists():
        if not dest.is_dir() or any(dest.iterdir()):
            raise RuntimeError_(f"Installation path is not empty: {dest}; use a fresh directory "
                                "or resolve the existing installation without --install")
    dest.parent.mkdir(parents=True, exist_ok=True)
    # All extraction happens in an isolated sibling. No persistent, unverified
    # binary cache or third-party file is copied into the MIT-licensed repo.
    with tempfile.TemporaryDirectory(prefix=".arachne-v0.4.0-", dir=dest.parent) as work:
        tmp = Path(work)
        manifest = tmp / MANIFEST
        archive = tmp / WINDOWS_ASSET
        print(f"Downloading pinned upstream Arachne {VERSION} manifest", file=sys.stderr)
        _download(f"{RELEASE_URL}/{MANIFEST}", manifest, MANIFEST_SHA256, 64 * 1024)
        asset_sha = _manifest_hash(manifest)
        print(f"Downloading pinned Windows x64 portable release ({WINDOWS_ASSET})", file=sys.stderr)
        _download(f"{RELEASE_URL}/{WINDOWS_ASSET}", archive, asset_sha, 900 * (2**20))
        payload = tmp / "payload"
        payload.mkdir()
        _safe_extract(archive, payload)
        desc = _resolve_layout(payload, "Windows", external_node)
        _probe(desc)
        if dest.exists():
            # Empty directory only; never delete an existing install.
            dest.rmdir()
        payload.rename(dest)
    desc = resolve_runtime(dest, external_node)
    desc["archiveSha256"] = WINDOWS_SHA256
    desc["manifestSha256"] = MANIFEST_SHA256
    return desc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-dir", required=True, help="External Arachne package root or resources path")
    parser.add_argument("--node", help=f"Explicit Node v{NODE_VERSION} executable; required on Windows unless pinned Node is on PATH")
    parser.add_argument("--install", action="store_true", help="Install the pinned official Windows x64 portable package into a new external directory")
    args = parser.parse_args()
    try:
        descriptor = install_windows(args.runtime_dir, args.node) if args.install else resolve_runtime(args.runtime_dir, args.node)
        print(json.dumps(descriptor, ensure_ascii=True, indent=2))
        return 0
    except (RuntimeError_, OSError, ValueError, zipfile.BadZipFile, urllib.error.URLError) as exc:
        print(f"Arachne runtime error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
