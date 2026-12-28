"""Extract frame PNGs named by a failed L3 preview log.

Preview messages ("output frame 12", "at frame 12") report the 0-based output
frame, while rendered files are 1-based: frames/000013.png.
"""
from itertools import islice
from pathlib import Path
import re
import shutil

MAX_FRAMES = 5
DEFAULT_LIMIT = 3
_LOG_TAIL_BYTES = 256 * 1024
_PATTERN = re.compile(r"\b(?:output frame |at frame |outputFrame[\"']?\s*[:=]\s*)(\d{1,9})\b")


def _indices(text):
    found = set()
    for match in _PATTERN.finditer(text or ""):
        index = int(match.group(1))
        if index not in found:
            found.add(index)
            yield index


def frame_indices(text, limit=DEFAULT_LIMIT):
    """Unique 0-based output frame indices reported in a preview log, in order."""
    return list(islice(_indices(text), max(0, min(int(limit), MAX_FRAMES))))


def frame_png(render_dir, output_frame):
    """Path of the rendered PNG for a 0-based output frame, or None if unsafe/absent."""
    if type(output_frame) is not int or not 0 <= output_frame < 1_000_000:
        return None
    frames = (Path(render_dir) / "frames").resolve()
    if frames.parent != Path(render_dir).resolve():
        return None
    png = (frames / f"{output_frame + 1:06d}.png").resolve()
    if png.name != f"{output_frame + 1:06d}.png" or png.parent != frames or not png.is_file():
        return None
    return png


def collect_failed_frames(log_path, render_dir, dest_dir, limit=DEFAULT_LIMIT):
    """Copy up to `limit` PNGs for frames named in a failed log into dest_dir.

    Returns the copied file names ("000013.png"); missing logs/frames are skipped.
    """
    log_path, dest = Path(log_path), Path(dest_dir)
    try:
        with log_path.open("rb") as stream:
            stream.seek(max(0, log_path.stat().st_size - _LOG_TAIL_BYTES))
            text = stream.read().decode("utf-8", "replace")
    except OSError:
        return []
    copied = []
    cap = max(0, min(int(limit), MAX_FRAMES))
    for index in _indices(text):
        if len(copied) >= cap:
            break
        png = frame_png(render_dir, index)
        if png is None:
            continue
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / png.name
        if target.is_symlink():
            continue
        shutil.copyfile(png, target)
        copied.append(target.name)
    return copied
