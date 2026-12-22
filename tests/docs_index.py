"""Auto-discovered docs index registry shared by docs gates.

`docs/INDEX.md` is a small stable hub; actual index rows live in
`docs/index.d/*.md` topic pages.  This helper discovers every page (no central
filename list) and parses the same ``| [doc](target) | status | role |`` rows
regardless of which page they live on.  Link targets resolve relative to the
page that contains them.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX_DIR = ROOT / "docs" / "index.d"
INDEX_ROW = re.compile(r"^\|\s*\[[^\]]*\]\(([^)]+)\)\s*\|\s*([^|]+?)\s*\|")


def index_pages(root=ROOT):
    """Return docs/INDEX.md plus all auto-discovered topic pages (sorted)."""
    root = Path(root)
    pages = [root / "docs" / "INDEX.md"]
    fragment_dir = root / "docs" / "index.d"
    if fragment_dir.is_dir():
        pages.extend(sorted(fragment_dir.glob("*.md")))
    return tuple(page for page in pages if page.is_file())


def rows(root=ROOT):
    """Yield ``(resolved_target_path, status_text)`` across all index pages."""
    for page in index_pages(root):
        for line in page.read_text(encoding="utf-8").splitlines():
            match = INDEX_ROW.match(line)
            if not match:
                continue
            target = match.group(1).strip()
            if not target or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
                continue
            yield ((page.parent / target.split("#")[0]).resolve(), match.group(2).strip())


def duplicate_rows(root=ROOT):
    """Return ``(target, first_page, duplicate_page)`` for rows registered twice.

    Splitting the index into auto-discovered fragments makes parallel edits
    cheap, but it also makes it easy to paste the same document into two topic
    pages.  Callers treat any duplicate as a gate failure instead of silently
    letting one page shadow the other's status text.
    """
    seen, duplicates = {}, []
    for page in index_pages(root):
        for line in page.read_text(encoding="utf-8").splitlines():
            match = INDEX_ROW.match(line)
            if not match:
                continue
            target = match.group(1).strip()
            if not target or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
                continue
            resolved = (page.parent / target.split("#")[0]).resolve()
            if resolved in seen:
                duplicates.append((resolved, seen[resolved], page))
            else:
                seen[resolved] = page
    return tuple(duplicates)