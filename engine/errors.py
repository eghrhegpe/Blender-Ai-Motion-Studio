"""User-facing error contract for the studio CLI.

Engine scripts keep raising normal Python exceptions so library tests can assert them.
The CLI boundary converts a failed stage into one StudioError with a stable code, the
failing stage, the most useful diagnostic line and a pointer to the full captured log.
"""
from __future__ import annotations

import re

EXIT_RUNTIME = 1
EXIT_USAGE = 2

_EXCEPTION_NAME = re.compile(r"^(?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*$")
_EXCEPTION_SUFFIXES = ("Error", "Exception", "Exit", "Failure", "Fault", "Abort", "Interrupt")
_TRACEBACK_HEADER = "Traceback (most recent call last):"
_CHAIN_MARKERS = (
    "During handling of the above exception",
    "The above exception was the direct cause",
)
_WARNING_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:Warning:|WARNING\b|(?:Deprecation|User|Runtime|Future|Syntax|Import|Resource)Warning:)"
)
_PYTHON_WARNING_PREFIX = re.compile(r"^\S.*?:\d+: $")
_MAX_WARNING_LINE = 300
_NOISE_PREFIXES = (
    "Traceback (most recent call last):",
    "During handling of the above exception",
    "The above exception was the direct cause",
    'File "',
    "Blender quit",
    "Blender 5.",
    "Error: script failed, file:",
    "Read prefs",
    "Writing:",
)
_NOISE_EXACT = {"Blender quit", "Blender 5.2.5 LTS"}
_MAX_CAUSE = 900


class StudioError(Exception):
    """One actionable failure at the CLI boundary."""

    def __init__(self, code, message, *, action=None, course=None, stage=None,
                 hint=None, log=None, exit_code=EXIT_RUNTIME):
        super().__init__(message)
        self.code = code
        self.message = message
        self.action = action
        self.course = course
        self.stage = stage
        self.hint = hint
        self.log = log
        self.exit_code = exit_code

    def format(self):
        context = " / ".join(part for part in (self.action, self.course) if part)
        if self.stage:
            context = f"{context} / stage={self.stage}" if context else f"stage={self.stage}"
        header = f"[studio] ERROR [{self.code}]"
        if context:
            header += f" ({context})"
        lines = [header]
        for line in str(self.message).splitlines() or [""]:
            lines.append(f"  {line}" if line else "")
        if self.hint:
            lines.append(f"  HINT: {self.hint}")
        if self.log:
            lines.append(f"  LOG: {self.log}")
        return "\n".join(lines)


def _clip(text, limit=_MAX_CAUSE):
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit - 1].rstrip() + "…"


def _is_noise(line):
    stripped = line.strip()
    if not stripped:
        return True
    if stripped in _NOISE_EXACT:
        return True
    return any(stripped.startswith(prefix) for prefix in _NOISE_PREFIXES)


def _has_exception_suffix(name):
    final = name.rsplit(".", 1)[-1]
    return final.endswith(_EXCEPTION_SUFFIXES)


def _exception_candidate(text, *, in_traceback):
    """Return (header_text, first_message_line, name) when text is an exception header."""
    if _is_noise(text):
        return None
    name, sep, message = text.partition(":")
    name = name.strip()
    if not _EXCEPTION_NAME.match(name):
        return None
    if not in_traceback and not _has_exception_suffix(name):
        return None
    return text, (message.strip() if sep else ""), name


def extract_cause(output, limit=_MAX_CAUSE):
    """Return the final, most useful exception message from Blender/Python output.

    Parses Python traceback blocks instead of only matching lines that end in
    ``Error``/``Exception``: chained exceptions win by order (including a trailing
    ``SystemExit``), indented frame/source/caret lines are skipped, and a third-party
    exception class without a conventional suffix is accepted right after a traceback.
    Blender's own ``Error: script failed`` footer, banners and ``Blender quit`` stay noise.
    When no structured exception line exists, the last non-noise line is used (for
    bare ``SystemExit(message)`` output).
    """
    lines = (output or "").splitlines()
    headers = []
    in_traceback = False
    for index, raw in enumerate(lines):
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped == _TRACEBACK_HEADER:
            in_traceback = True
            continue
        if any(stripped.startswith(marker) for marker in _CHAIN_MARKERS):
            in_traceback = False
            continue
        if in_traceback:
            if raw[:1].isspace() or stripped.startswith('File "'):
                continue
            candidate = _exception_candidate(stripped, in_traceback=True)
            if candidate:
                headers.append((index, *candidate))
                in_traceback = False
                continue
            in_traceback = False
        candidate = _exception_candidate(stripped, in_traceback=False)
        if candidate:
            headers.append((index, *candidate))
    if headers:
        index, header, first, _name = headers[-1]
        rest = []
        for raw in lines[index + 1:]:
            stripped = raw.strip()
            if not stripped:
                continue
            if stripped == _TRACEBACK_HEADER or any(stripped.startswith(m) for m in _CHAIN_MARKERS):
                break
            if _exception_candidate(stripped, in_traceback=False):
                break
            if _is_noise(stripped):
                if stripped.startswith(("Blender quit", "Error: script failed, file:")):
                    break
                continue
            rest.append(stripped)
        message = first.strip()
        if rest:
            message = "\n".join(part for part in (message, *rest) if part)
        if not message:
            message = header
        return _clip(message, limit)

    fallback = [line.strip() for line in lines if not _is_noise(line)
                and not line.strip().startswith(("usage:", "usage "))]
    return _clip(fallback[-1], limit) if fallback else None


def _format_warning_line(line, match=None):
    text = line.rstrip()
    if match is not None:
        start = match.start()
        if start > 0:
            prefix = text[:start]
            # Keep a short Python ``file:line:`` location; trim long/ordinary progress
            # prefixes so a mixed line cannot dump the whole export log to the terminal.
            keep_location = bool(_PYTHON_WARNING_PREFIX.match(prefix)) and start <= 160
            if not keep_location:
                text = text[start:]
    text = text.strip()
    if len(text) > _MAX_WARNING_LINE:
        text = text[:_MAX_WARNING_LINE - 1].rstrip() + "…"
    return text


def extract_warnings(output, context=2):
    """Return warning lines (plus nearby context) from successful child output.

    Used to keep successful Blender export stages quiet without dropping diagnostics
    such as ``Warning: Modifier has unapplied scale`` or Python ``DeprecationWarning``.
    Only explicit warning markers match (``Warning:``, ``WARNING``, Python
    ``DeprecationWarning:`` family), not ordinary prose like ``Info: no warning detected``. Mixed progress lines are trimmed
    from the warning marker onward, each emitted line is bounded to 300 characters, and
    Blender banners, preference chatter and quit footers are filtered out.
    """
    lines = (output or "").splitlines()
    hits = [i for i, line in enumerate(lines) if line.strip() and _WARNING_RE.search(line)]
    if not hits:
        return []
    keep = set()
    for hit in hits:
        keep.update(range(max(0, hit - context), min(len(lines), hit + context + 1)))
    picked = []
    hit_set = set(hits)
    for index in sorted(keep):
        line = lines[index].rstrip()
        if not line.strip():
            continue
        if index in hit_set:
            formatted = _format_warning_line(line, _WARNING_RE.search(line))
            if formatted:
                picked.append(formatted)
        elif not _is_noise(line):
            picked.append(_format_warning_line(line))
    return picked


def tool_hint(tool):
    name = (tool or "").lower()
    if "blender" in name:
        return ("Install Blender 5.2, pass --blender <exe>, or set "
                "MOTION_STUDIO_BLENDER=<path>.")
    if "ffmpeg" in name:
        return ("Install ffmpeg and ensure it is on PATH (used to encode lesson.mp4 "
                "and decode during pack).")
    if "node" in name:
        return ("Install Node.js and ensure it is on PATH (page.py runs node --check "
                "on the generated viewer script).")
    return "Install the missing tool or pass its executable path, then retry."


def _looks_like(text, *needles):
    return any(needle in text for needle in needles)


def classify_failure(stage, cause, output=""):
    """Map one failed stage to (error_code, hint) without hiding the reported cause."""
    cause_text = (cause or "").lower()
    text = f"{cause_text}\n{(output or '').lower()}"
    if _looks_like(text, "no module named 'numpy'", "no module named 'pil'",
                   "no module named 'moderngl'", "missing python runtime dependency"):
        return "E_DEPENDENCY", (
            "Run: python -m pip install --group runtime (pip >= 25.1), then retry. "
            "Pack only needs stdlib + ffmpeg."
        )
    if _looks_like(text, "segmentation fault", "cannot open display",
                   "unable to open display", "glx", "egl", "opengl", "moderngl") and \
            stage not in ("geometry-check", "draft-geometry-check"):
        return "E_STAGE", (
            "Blender/OpenGL could not render in this environment; check the GPU/display "
            "or run on a machine with a working OpenGL 3.3 context. See LOG."
        )
    if _looks_like(text, "ffmpeg") and _looks_like(
            text, "filenotfounderror", "no such file or directory", "not found", "could not be started"):
        return "E_TOOL", tool_hint("ffmpeg")
    if _looks_like(text, "node") and _looks_like(
            text, "filenotfounderror", "no such file or directory", "not found", "could not be started"):
        return "E_TOOL", tool_hint("node")
    if _looks_like(text, "blender") and _looks_like(
            text, "filenotfounderror", "no such file or directory", "not found", "could not be started"):
        return "E_TOOL", tool_hint("blender")
    if stage == "layout-preflight" or "layouterror" in cause_text:
        return "E_LAYOUT", (
            "Course text, key caps or hints cannot fit the target share layout. Run "
            "python engine/layout_preflight.py courses/<id>/<id>.json --only all to list the "
            "first failing step, then shorten the title/hint or adjust theme typography."
        )
    if stage in ("geometry-check", "draft-geometry-check"):
        return "E_COURSE", (
            "Fix the reported step/chapter or geometry contract in the course JSON, "
            "then rerun preview (see docs/COMMANDS.md and docs/FIRST-PASS.md)."
        )
    if stage in ("blender-export", "draft-blender-export", "freeze-replay", "native-replay"):
        return "E_COURSE", (
            "Fix the reported step/chapter in the course JSON "
            "(see docs/COMMANDS.md and docs/FIRST-PASS.md), then rerun preview."
        )
    if stage in ("preview-frames", "draft-frames", "render", "page", "share", "cut"):
        return "E_STAGE", (
            "Engine stage failed; inspect LOG for the full traceback. "
            "If the course JSON changed, rerun preview before building."
        )
    if stage.startswith("decode-") or stage in ("pack-decode", "pack", "zip-verify"):
        return "E_ARTIFACT", (
            "Rebuild the course with 'python studio.py build <id>' and pack again; "
            "do not edit build/ manually."
        )
    return "E_STAGE", "Inspect LOG for the full traceback and fix the reported stage."