"""Docs area checks: relative links, anchors, README back-links, index coverage and documented script entry points.

Pure standard library and no Blender/GL/browser, so `run_tests.py` can run it first in ~0.5 s.
`run_tests.py` treats failures as an advisory audit unless `--strict-docs` or `--strict` is passed.
"""
import functools
import re
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "build", "releases", "archive", "_site", "__pycache__", ".pytest_cache", "node_modules", ".venv"}
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\n]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
SCRIPT = re.compile(r"(?:^|[\s`])python3?\s+([A-Za-z0-9_<][A-Za-z0-9_./<>-]*\.py)")
DOCS = ("ARCHITECTURE.md", "CLOUD_DEV.md", "COMMANDS.md", "COURSE-PACING.md", "INDEX.md",
        "PERFORMANCE.md", "RELEASE-CI.md", "SOURCES.md", "SITE.md")
ENTRIES = (".github/CONTRIBUTING.md", ".github/CODE_OF_CONDUCT.md", ".github/SECURITY.md",
           ".github/ACCESSIBILITY.md", "docs/MODELING.md", "docs/START.txt",
           "LICENSE", "docs/LICENSE-SCOPE.md", ".agents/skills/motion-studio-course/SKILL.md")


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

    def test_docs_link_back_to_readme(self):
        for name in DOCS:
            head = "\n".join((ROOT / "docs" / name).read_text(encoding="utf8").splitlines()[:8])
            self.assertIn("](../README.md)", head, f"docs/{name} should link back to README near the top")

    def test_readme_points_to_every_docs_page_and_entry(self):
        readme = (ROOT / "README.md").read_text(encoding="utf8")
        self.assertIn("按角色找文档", readme)
        for rel in [*(f"docs/{name}" for name in DOCS), *ENTRIES]:
            self.assertIn(f"]({rel})", readme, f"README.md does not link to {rel}")

    def test_documented_scripts_exist(self):
        missing = []
        for doc in markdown_files():
            # Include fenced commands: stale paths inside code blocks are still copied by readers.
            for match in SCRIPT.finditer(doc.read_text(encoding="utf8")):
                name = match.group(1)
                if ("<" in name or name.endswith("replay.py") or name == "replay.py"
                        or name.startswith(("build/", "releases/", "tmp/", "/", "path/"))):
                    continue  # placeholders, temp paths and generated replay scripts are not repository files
                if not (ROOT / name).exists():
                    missing.append(f"{where(doc)} -> {name}")
        self.assertEqual(missing, [])

    def test_docs_index_covers_all_documents(self):
        index = ROOT / "docs" / "INDEX.md"
        text = index.read_text(encoding="utf8")
        linked = set()
        for path, _ in links(text):
            if path:
                linked.add((index.parent / path).resolve())
        missing = []
        for doc in markdown_files():
            if doc.resolve() == index.resolve():
                continue
            if doc.resolve() not in linked:
                missing.append(where(doc))
        for extra in (ROOT / "docs" / "START.txt", ROOT / "workbench" / "skirt-spike" / "README.txt"):
            if extra.resolve() not in linked:
                missing.append(where(extra))
        self.assertEqual(sorted(missing), [], "docs/INDEX.md should link every tracked document")


if __name__ == "__main__":
    unittest.main()