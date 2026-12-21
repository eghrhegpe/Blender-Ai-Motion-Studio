"""Find external programs (Blender, browser) the same way on Windows, macOS and Linux.

Resolution order: explicit argument -> environment variable -> PATH -> standard install locations.
Every lookup returns a command/path string or None; callers decide whether a missing tool is fatal.
"""
from pathlib import Path
import glob
import os
import shutil
import sys

BLENDER_ENV = "MOTION_STUDIO_BLENDER"
BROWSER_ENV = "MOTION_STUDIO_BROWSER"

# Last-resort Windows location kept from earlier releases so error messages stay familiar.
_LEGACY_WINDOWS_BLENDER = "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe"
_PLAYWRIGHT_CHANNELS = ("msedge", "chrome", "chromium")


def _is_program(path):
    path = Path(path)
    if not path.is_file():
        return False
    return os.name == "nt" or os.access(path, os.X_OK)


def _blender_candidates():
    """Yield install locations in priority order.

    Keep the fixed paths lazy: on a typical install the first existing path
    wins before any directory glob touches HOME (slow on network filesystems).
    """
    home = Path.home()
    if os.name == "nt":
        for variable in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(variable, "C:/Program Files")
            yield from sorted((Path(p) for p in glob.glob(str(Path(base) / "Blender Foundation" / "Blender */blender.exe"))), reverse=True)
        yield Path(_LEGACY_WINDOWS_BLENDER)
        return
    if sys.platform == "darwin":
        yield Path("/Applications/Blender.app/Contents/MacOS/Blender")
        yield home / "Applications/Blender.app/Contents/MacOS/Blender"
        return
    yield home / "bin/blender"
    yield home / "opt/blender/blender"
    yield from sorted((Path(p) for p in glob.glob(str(home / "opt/blender-*/blender"))), reverse=True)
    yield from sorted((Path(p) for p in glob.glob(str(home / "blender-*/blender"))), reverse=True)
    yield Path("/usr/local/bin/blender")
    yield Path("/snap/bin/blender")


def find_blender():
    """Return the Blender command or absolute path, or None when nothing was found."""
    explicit = os.environ.get(BLENDER_ENV)
    if explicit:
        return explicit
    on_path = shutil.which("blender")
    if on_path:
        return on_path
    for candidate in _blender_candidates():
        if _is_program(candidate):
            return str(candidate)
    return None


def blender_command():
    """Blender command for CLI defaults; never None so argparse defaults stay simple."""
    found = find_blender()
    if found:
        return found
    return _LEGACY_WINDOWS_BLENDER if os.name == "nt" else "blender"


def browser_launch_options(explicit=None):
    """Keyword arguments for playwright's ``chromium.launch()`` on this machine.

    ``MOTION_STUDIO_BROWSER`` (or ``explicit``) accepts a channel name such as ``msedge`` / ``chrome``,
    a path to a Chromium-based executable, or a command name on PATH. Without it: Edge channel on
    Windows, a system Chrome/Chromium/Edge on macOS and Linux, else Playwright's own browser.
    """
    choice = explicit or os.environ.get(BROWSER_ENV)
    if choice:
        token = str(choice).strip()
        if token in _PLAYWRIGHT_CHANNELS:
            return {"channel": token}
        path = Path(token).expanduser()
        if path.is_file():
            return {"executable_path": str(path)}
        on_path = shutil.which(token)
        if on_path:
            return {"executable_path": on_path}
        raise FileNotFoundError(f"Browser not found: {token!r} (set {BROWSER_ENV} to a browser executable or channel name)")
    if os.name == "nt":
        return {"channel": "msedge"}
    if sys.platform == "darwin":
        for candidate in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                          "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                          "/Applications/Chromium.app/Contents/MacOS/Chromium"):
            if _is_program(candidate):
                return {"executable_path": candidate}
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable",
                 "microsoft-edge", "microsoft-edge-stable", "chrome"):
        on_path = shutil.which(name)
        if on_path:
            return {"executable_path": on_path}
    # Empty kwargs let Playwright use its bundled browser if one was installed.
    return {}


def launch_browser(playwright, explicit=None):
    """Launch Chromium (system browser or Playwright bundle) with platform defaults."""
    return playwright.chromium.launch(**browser_launch_options(explicit))