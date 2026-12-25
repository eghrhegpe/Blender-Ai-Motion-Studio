"""Resolve evidence files through the manifest instead of a hard-coded layout.

`docs/media/evidence/body-gt/manifest.json` lists every evidence file with its
size and SHA-256. Tests ask this module for a path, so archiving a screenshot
means editing one `path` field instead of breaking nine hard-coded assertions.

Usage from a test module (same directory, works with `python -m unittest` and
with `python tests/test_x.py`):

    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from evidence_index import body_gt_path
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _extra in (ROOT, ROOT / "scripts"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

import evidence_manifest  # noqa: E402  (path set up above)

BODY_GT = ROOT / "docs" / "media" / "evidence" / "body-gt"


def body_gt_path(rel: str) -> Path:
    """Absolute path of one `body-gt` evidence file, honouring a manifest override."""
    return evidence_manifest.resolve(BODY_GT, rel)


def body_gt_manifest() -> dict:
    """Parsed manifest of `body-gt`."""
    return evidence_manifest.load(BODY_GT)