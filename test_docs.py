"""Docs area guards: relative links, anchors, shared navigation and documented script entry points.

Pure standard library and no Blender/GL/browser, so `run_tests.py` can run it first in ~0.5 s.
"""
import functools
import re
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {".git", "build", "releases", "archive", "__pycache__", ".pytest_cache", "node_modules", ".venv"}
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\n]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
SCRIPT = re.compile(r"`python3?\s+([A-Za-z0-9_<][A-Za-z0-9_./<>-]*\.py)")
NAV = ("[项目首页](../README.md) · [架构边界](ARCHITECTURE.md) · [性能哨兵](PERFORMANCE.md) · "
       "[课程节奏](COURSE-PACING.md) · [云主机交接](CLOUD_DEV.md) · [素材出处](SOURCES.md) · "
       "[课程工作流](../.agents/skills/motion-studio-course/SKILL.md)")
DOCS = ("ARCHITECTURE.md", "CLOUD_DEV.md", "COURSE-PACING.md", "PERFORMANCE.md", "SOURCES.md")
ENTRIES = ("CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "SECURITY.md", "ACCESSIBILITY.md", "MODELING.md",
           "START.txt", "LICENSE", "LICENSE-SCOPE.md", ".agents/skills/motion-studio-course/SKILL.md")


@functools.lru_cache(maxsize=None)
def markdown_files():
    files = []
    for path in sorted(ROOT.rglob("*.md")):
        if SKIP_DIRS & set(path.relative_to(ROOT).parts):
            continue
        files.append(path)
    return tuple(files)


def strip_fences(text):
    kept, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            kept.append(line)
    return "\n".join(kept)


def slug(text):
    text = re.sub(r"[^\w\s-]", "", text.strip().lower())
    return re.sub(r"\s", "-", text)


def headings(text):
    return [m.group(1) for m in map(HEADING.match, strip_fences(text).splitlines()) if m]


@functools.lru_cache(maxsize=None)
def anchors(path):
    path = Path(path)
    return frozenset(slug(h) for h in headings(path.read_text(encoding="utf8")))


def links(text):
    """Yield (path, anchor) for relative Markdown links and images; external URLs are skipped."""
    for match in LINK.finditer(strip_fences(text)):
        target = match.group(1).strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1].strip()
        if not target or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
            continue
        path, _, anchor = target.partition("#")
        yield unquote(path), (unquote(anchor) if anchor else None)


def where(path):
    return path.relative_to(ROOT).as_posix()


class DocsAreaTest(unittest.TestCase):
    def test_slug_matches_github_anchors(self):
        self.assertEqual(slug("V21 分享素材体积"), "v21-分享素材体积")
        self.assertEqual(slug("明确五条禁区："), "明确五条禁区")
        self.assertEqual(slug("命令和显示"), "命令和显示")

    def test_relative_links_and_images_exist(self):
        broken = []
        for doc in markdown_files():
            for path, _ in links(doc.read_text(encoding="utf8")):
                if path and not (doc.parent / path).exists():
                    broken.append(f"{where(doc)} -> {path}")
        self.assertEqual(broken, [])

    def test_anchor_links_resolve(self):
        broken, cache = [], {}
        for doc in markdown_files():
            for path, anchor in links(doc.read_text(encoding="utf8")):
                if not anchor:
                    continue
                target = (doc.parent / path).resolve() if path else doc
                if not target.is_file() or target.suffix.lower() != ".md":
                    continue
                if target not in cache:
                    cache[target] = anchors(target)
                if anchor.lower() not in cache[target]:
                    broken.append(f"{where(doc)} -> {path}#{anchor}")
        self.assertEqual(broken, [])

    def test_docs_share_one_top_nav(self):
        for name in DOCS:
            lines = (ROOT / "docs" / name).read_text(encoding="utf8").splitlines()[:6]
            self.assertIn(NAV, lines, f"docs/{name} missing shared top navigation")

    def test_readme_points_to_every_docs_page_and_entry(self):
        readme = (ROOT / "README.md").read_text(encoding="utf8")
        self.assertIn("按角色找文档", readme)
        for rel in [*(f"docs/{name}" for name in DOCS), *ENTRIES]:
            self.assertIn(f"]({rel})", readme, f"README.md does not link to {rel}")

    def test_documented_scripts_exist(self):
        missing = []
        for doc in markdown_files():
            for match in SCRIPT.finditer(strip_fences(doc.read_text(encoding="utf8"))):
                name = match.group(1)
                if "<" in name or name.endswith("-replay.py") or name == "replay.py":
                    continue  # placeholders and generated replay scripts are not repository files
                if not (ROOT / name).exists():
                    missing.append(f"{where(doc)} -> {name}")
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()