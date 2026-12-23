#!/usr/bin/env python3
"""跨平台一键环境安装 / 体检脚本（Windows、macOS、Linux 共用）。

用法（在仓库根目录）::

    python scripts/install_env.py          # 装 Python 依赖 + 体检 Blender/FFmpeg/字体
    python scripts/install_env.py --check-only   # 只体检，不安装
    python scripts/install_env.py --dev     # 额外安装 dev 依赖（playwright）
    python scripts/install_env.py --json    # 机器可读输出

覆盖范围：
- Python 版本（需要 >= 3.12）
- Python 依赖（pyproject 的 runtime / dev 组；pip 不支持 --group 时回退到固定版本包）
- Blender（复用 engine/toolchain.py 的查找规则；缺失时打印官方下载页与环境变量用法）
- FFmpeg / ffprobe（按平台给出安装命令）
- 中文字体（复用 engine/typeface.py 的平台候选；缺失时给出安装命令）
- Node.js（可选，缺失只提示不判失败）

脚本不会修改系统级工具，也不下载 Blender；Blender/FFmpeg/字体由用户按提示手动安装。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform as _platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

MIN_PYTHON = (3, 12)
BLENDER_DOWNLOAD_URL = "https://www.blender.org/download/lts/"

IMPORT_NAMES = {
    "Pillow": "PIL",
    "moderngl": "moderngl",
    "numpy": "numpy",
    "playwright": "playwright",
}
FALLBACK_RUNTIME = ["Pillow==13.0.0", "moderngl==5.13.0", "numpy==2.5.4"]
FALLBACK_DEV = ["playwright==1.66.1"]


# --------------------------------------------------------------------------- #
# 基础判断
# --------------------------------------------------------------------------- #

def python_supported(version_info):
    """True when the running interpreter satisfies pyproject's requires-python."""
    return tuple(version_info[:2]) >= MIN_PYTHON


def current_platform():
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "darwin"
    return "linux"


def _hint_ffmpeg(plat):
    if plat == "windows":
        return "安装 FFmpeg：在 PowerShell 运行 winget install Gyan.FFmpeg，然后重开终端"
    if plat == "darwin":
        return "安装 FFmpeg：brew install ffmpeg"
    return "安装 FFmpeg：sudo apt-get install -y ffmpeg（或系统对应的包管理器）"


def _hint_font(plat):
    if plat == "windows":
        return "Windows 默认自带微软雅黑（msyh.ttc）；缺失时可设置 MOTION_STUDIO_FONT 指向任意中文字体文件"
    if plat == "darwin":
        return "macOS 默认自带苹方/冬青黑体；缺失时可设置 MOTION_STUDIO_FONT 指向任意中文字体文件"
    return "安装中文字体：sudo apt-get install -y fonts-noto-cjk（或设置 MOTION_STUDIO_FONT）"


def _hint_blender(path_hint=None):
    lines = [
        "未找到 Blender。从官方 LTS 页下载并安装：" + BLENDER_DOWNLOAD_URL,
        "安装后任选其一让仓库发现它：",
        "  1) 加入 PATH；2) 设置环境变量 MOTION_STUDIO_BLENDER=<blender 可执行文件路径>；"
        "3) Linux/macOS 软链到 ~/bin/blender",
        "Windows 默认安装位置（Blender Foundation\\Blender *）会自动发现。",
    ]
    if path_hint:
        lines.append("当前检测到的候选：" + path_hint)
    return "\n".join(lines)


def _hint_node(plat):
    if plat == "windows":
        return "（可选）Node.js：winget install OpenJS.NodeJS.LTS"
    if plat == "darwin":
        return "（可选）Node.js：brew install node"
    return "（可选）Node.js：sudo apt-get install -y nodejs"


# --------------------------------------------------------------------------- #
# 探测实现
# --------------------------------------------------------------------------- #

def _default_find_blender():
    try:
        from toolchain import find_blender
        return find_blender()
    except Exception:
        return shutil.which("blender")


def _default_blender_version(path):
    if not path:
        return None
    try:
        proc = subprocess.run(
            [str(path), "--version"], capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    for line in (proc.stdout or "").splitlines():
        if line.strip().lower().startswith("blender"):
            return line.strip()
    return None


def _default_font_path():
    try:
        from typeface import candidates
        for candidate in list(candidates(False)) + list(candidates(True)):
            if Path(candidate).is_file():
                return candidate
    except Exception:
        pass
    return None


def _default_missing_deps(dev=False):
    names = ["Pillow", "moderngl", "numpy"] + (["playwright"] if dev else [])
    return [name for name in names
            if importlib.util.find_spec(IMPORT_NAMES.get(name, name)) is None]


def _pinned_dependencies(dev=False):
    """Read pinned versions from pyproject dependency groups; fall back to constants."""
    runtime, dev_only = FALLBACK_RUNTIME, FALLBACK_DEV
    try:
        import tomllib
        data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        groups = data.get("dependency-groups", {})
        runtime = [item for item in groups.get("runtime", []) if isinstance(item, str)] or runtime
        dev_list = [item for item in groups.get("dev", []) if isinstance(item, str)]
        dev_only = dev_list or dev_only
    except Exception:
        pass
    return list(runtime) + (list(dev_only) if dev else [])


def install_dependencies(dev=False, python=None, runner=None):
    """Install pyproject dependency groups with pip --group, falling back to pinned pins."""
    python = python or sys.executable
    runner = runner or subprocess.run
    group_cmd = [python, "-m", "pip", "install"]
    if dev:
        group_cmd += ["--group", "runtime", "--group", "dev"]
    else:
        group_cmd += ["--group", "runtime"]
    result = {"ok": False, "fallback": False, "command": " ".join(group_cmd), "output": ""}
    try:
        first = runner(group_cmd, capture_output=True, text=True)
    except (OSError, subprocess.SubprocessError) as exc:
        result["output"] = str(exc)
        return result
    output = ((getattr(first, "stdout", "") or "") + (getattr(first, "stderr", "") or "")).strip()
    if getattr(first, "returncode", 1) == 0:
        result.update(ok=True, output=output)
        return result

    pinned = _pinned_dependencies(dev=dev)
    fallback_cmd = [python, "-m", "pip", "install", *pinned]
    result.update(fallback=True, command=" ".join(fallback_cmd))
    try:
        second = runner(fallback_cmd, capture_output=True, text=True)
    except (OSError, subprocess.SubprocessError) as exc:
        result["output"] = (output + "\n" + str(exc)).strip()
        return result
    out2 = ((getattr(second, "stdout", "") or "") + (getattr(second, "stderr", "") or "")).strip()
    result["output"] = (output + "\n" + out2).strip()
    result["ok"] = getattr(second, "returncode", 1) == 0
    return result


def collect_report(*, python_version=None, platform=None, which=None, find_blender=None,
                   blender_version=None, font_path=None, missing_deps=None,
                   install_deps=None, run_install=True, dev=False):
    """Collect the full readiness report. All probes are injectable for tests."""
    python_version = python_version or sys.version_info
    plat = platform or current_platform()
    which = which or shutil.which
    find_blender = find_blender or _default_find_blender
    blender_version = blender_version or _default_blender_version
    font_path = font_path or _default_font_path
    missing_deps = missing_deps or _default_missing_deps
    install_deps = install_deps or install_dependencies

    version_text = ".".join(str(part) for part in tuple(python_version)[:3])
    py_ok = python_supported(python_version)
    report = {
        "platform": plat,
        "python": {
            "ok": py_ok,
            "version": version_text,
            "required": ">=%d.%d" % MIN_PYTHON,
            "hint": ("" if py_ok else
                     "需要 Python %d.%d 及以上，当前为 %s；请安装更新版本的 Python 后重试"
                     % (MIN_PYTHON[0], MIN_PYTHON[1], version_text)),
        },
    }

    missing = list(missing_deps(dev=dev))
    install_result = None
    if missing and run_install:
        install_result = install_deps(dev=dev)
        if isinstance(install_result, dict) and install_result.get("ok"):
            missing = list(missing_deps(dev=dev))
    report["dependencies"] = {
        "ok": not missing,
        "missing": missing,
        "install": install_result,
        "hint": ("" if not missing else
                 "缺少 Python 依赖：" + ", ".join(missing)
                 + "；运行 python scripts/install_env.py 自动安装，或 python -m pip install --group runtime"),
    }

    blender = find_blender()
    if blender:
        report["blender"] = {
            "ok": True, "path": blender, "version": blender_version(blender), "hint": "",
        }
    else:
        report["blender"] = {
            "ok": False, "path": None, "version": None, "hint": _hint_blender(),
        }

    ffmpeg = which("ffmpeg")
    ffprobe = which("ffprobe")
    report["ffmpeg"] = {
        "ok": bool(ffmpeg and ffprobe),
        "path": ffmpeg,
        "ffprobe": ffprobe,
        "hint": "" if (ffmpeg and ffprobe) else _hint_ffmpeg(plat),
    }

    font = font_path()
    report["fonts"] = {
        "ok": bool(font),
        "path": font,
        "hint": "" if font else _hint_font(plat),
    }

    node = which("node")
    report["node"] = {
        "ok": bool(node),
        "required": False,
        "path": node,
        "hint": "" if node else _hint_node(plat),
    }

    report["ok"] = all(report[key]["ok"] for key in
                       ("python", "dependencies", "blender", "ffmpeg", "fonts"))
    return report


# --------------------------------------------------------------------------- #
# 输出
# --------------------------------------------------------------------------- #

def _status_line(label, item, detail=""):
    mark = "OK" if item["ok"] else "缺失"
    text = f"[{mark}] {label}"
    if item.get("version"):
        text += f"  {item['version']}"
    elif item.get("path"):
        text += f"  {item['path']}"
    if detail:
        text += f"  {detail}"
    return text


def render_report(report):
    lines = ["Motion Studio 环境体检（平台：%s）" % report.get("platform", current_platform())]
    py = report["python"]
    lines.append(_status_line("Python", py, f"要求 {py['required']}"))
    if py.get("hint"):
        lines.append("  -> " + py["hint"])

    deps = report["dependencies"]
    lines.append(_status_line("Python 依赖", deps,
                              "" if deps["ok"] else "缺少 " + ", ".join(deps["missing"])))
    if deps.get("install"):
        inst = deps["install"]
        lines.append("  已执行安装：" + str(inst.get("command", ""))
                     + ("（回退到固定版本包）" if inst.get("fallback") else "")
                     + ("  -> " + ("成功" if inst.get("ok") else "失败")))
        if not inst.get("ok") and inst.get("output"):
            lines.append("  " + inst["output"].splitlines()[-1][:200])
    if deps.get("hint"):
        lines.append("  -> " + deps["hint"])

    blender = report["blender"]
    lines.append(_status_line("Blender", blender))
    for index, hint_line in enumerate(blender.get("hint", "").splitlines()):
        lines.append(("  -> " if index == 0 else "     ") + hint_line)

    for key, label in (("ffmpeg", "FFmpeg/ffprobe"), ("fonts", "中文字体")):
        item = report[key]
        lines.append(_status_line(label, item))
        if item.get("hint"):
            lines.append("  -> " + item["hint"])

    node = report["node"]
    lines.append(_status_line("Node.js（可选）", node))
    if node.get("hint"):
        lines.append("  -> " + node["hint"])

    lines.append("结论：" + ("环境就绪，可以运行 python studio.py build <课程>" if report["ok"]
                             else "环境未就绪，请先补齐上面标为缺失的项目"))
    return "\n".join(lines)


def main(argv=None, probe=None, stdout=None, stderr=None):
    parser = argparse.ArgumentParser(description="Motion Studio 跨平台一键环境安装/体检")
    parser.add_argument("--check-only", action="store_true", help="只体检，不安装 Python 依赖")
    parser.add_argument("--dev", action="store_true", help="额外安装 dev 依赖（playwright）")
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    args = parser.parse_args(argv)
    out = stdout or sys.stdout
    err = stderr or sys.stderr

    probe = probe or collect_report
    report = probe(dev=args.dev, run_install=not args.check_only)

    if args.json:
        out.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        return 0 if report["ok"] else 1

    out.write(render_report(report) + "\n")
    if not report["ok"]:
        missing = [label for key, label in (
            ("python", "Python"), ("dependencies", "Python 依赖"), ("blender", "Blender"),
            ("ffmpeg", "FFmpeg/ffprobe"), ("fonts", "中文字体"),
        ) if not report[key]["ok"]]
        err.write("环境未就绪，缺少：" + "、".join(missing) + "\n")
        if not report["python"]["ok"]:
            err.write("需要 Python 3.12 及以上\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
