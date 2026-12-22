# test-suite: audit strict_docs script order=1
"""Docs area checks: links, anchors, index coverage, status markers, site manifest, script paths and command coverage.

Pure standard library and no Blender/GL/browser, so `run_tests.py` can run it first in ~0.5 s.
`run_tests.py` treats failures as an advisory audit unless `--strict-docs` or `--strict` is passed.
Duplicate content and oversized documents are reported on stderr only; they never fail the gate.
"""
import functools
import hashlib
import json
import os
import re
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from course_docs import discover as discover_course_docs, discover_media_reports


@functools.lru_cache(maxsize=1)
def local_index():
    return discover_course_docs(ROOT)
SKIP_DIRS = {".git", "build", "releases", "archive", "_site", "__pycache__", ".pytest_cache", "node_modules", ".venv"}
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\n]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
SCRIPT = re.compile(r"(?:^|[\s`])python3?\s+([A-Za-z0-9_<][A-Za-z0-9_./<>-]*\.py)")
INDEX_ROW = re.compile(r"^\|\s*\[[^\]]*\]\(([^)]+)\)\s*\|\s*([^|]+?)\s*\|")
HISTORY_WORDS = ("历史", "快照", "基线")
STATUS_WORDS = ("当前", "历史", "快照", "基线", "研究资料", "实验记录", "原始证据")
ORPHAN_ALLOW = frozenset()  # repo-relative paths explicitly allowed to have no inbound link
DOCS = ("ARCHITECTURE.md", "CLOUD_DEV.md", "COMMANDS.md", "COURSE-PACING.md", "ERRORS.md", "INDEX.md",
        "LEARN.md", "LEARNING-SITE.md", "PERFORMANCE.md", "RENDER-PLAN.md", "RELEASE-CI.md", "SOURCES.md", "SITE.md")
ENTRIES = (".github/CONTRIBUTING.md", ".github/CODE_OF_CONDUCT.md", ".github/SECURITY.md",
           ".github/ACCESSIBILITY.md", "docs/MODELING.md", "docs/START.txt",
           "LICENSE", "docs/LICENSE-SCOPE.md", ".agents/skills/motion-studio-course/SKILL.md")


def tracked_text_files(suffix):
    """Walk the checkout while pruning build/releases/_site so reports stay fast."""
    found = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(name for name in dirnames if name not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith(suffix):
                found.append(Path(dirpath) / name)
    return found


@functools.lru_cache(maxsize=None)
def markdown_files():
    return tuple(tracked_text_files(".md"))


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


INDEX_PATH = ROOT / "docs" / "INDEX.md"
INDEX_DIR = ROOT / "docs" / "index"


def discover_index_pages(directory=None):
    """Auto-discover domain index pages under ``docs/index/*.md`` (or a test directory)."""
    directory = Path(directory) if directory is not None else INDEX_DIR
    return tuple(sorted(directory.glob("*.md"))) if directory.is_dir() else ()


def index_files():
    return (INDEX_PATH, *discover_index_pages())


@functools.lru_cache(maxsize=None)
def _index_rows_for(path):
    rows = []
    for line in Path(path).read_text(encoding="utf8").splitlines():
        match = INDEX_ROW.match(line)
        if not match:
            continue
        target = match.group(1).strip()
        if not target or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
            continue
        rows.append(((Path(path).parent / target.split("#")[0]).resolve(),
                     match.group(2).strip(), where(Path(path))))
    return tuple(rows)


@functools.lru_cache(maxsize=None)
def local_index_rows():
    """Auto-discovered rows owned by course DOCS.md or media evidence reports."""
    return tuple((target, status, "courses/*/DOCS.md")
                 for target, status, *_ in local_index()[1]) + tuple(
                     (target, status, "docs/media/evidence/report-*.md")
                     for target, status, *_ in discover_media_reports(ROOT))


@functools.lru_cache(maxsize=None)
def index_rows():
    """(resolved target path, status text) for central and auto-discovered index rows."""
    return tuple((target, status) for page in index_files()
                 for target, status, _source in _index_rows_for(page)) + tuple(
                     (target, status) for target, status, _source in local_index_rows())


def status_of(doc):
    for target, status in index_rows():
        if target == doc.resolve():
            return status
    return ""


def is_history(doc):
    return any(word in status_of(doc) for word in HISTORY_WORDS)


@functools.lru_cache(maxsize=None)
def missing_scripts():
    """(current_doc_missing, historical_doc_missing) repository script paths cited as `python ...py`."""
    current, historical = [], []
    for doc in markdown_files():
        bucket = historical if is_history(doc) else current
        for match in SCRIPT.finditer(doc.read_text(encoding="utf8")):
            # Include fenced commands: stale paths inside code blocks are still copied by readers.
            name = match.group(1)
            if ("<" in name or name.endswith("replay.py") or name == "replay.py"
                    or name.startswith(("build/", "releases/", "tmp/", "/", "path/"))):
                continue  # placeholders, temp paths and generated replay scripts are not repository files
            if not (ROOT / name).exists():
                bucket.append(f"{where(doc)} -> {name}")
    return tuple(current), tuple(historical)


@functools.lru_cache(maxsize=None)
def course_commands():
    """Top-level command tokens used by every course source (the reference must cover them)."""
    ops = set()
    for path in sorted((ROOT / "courses").glob("*/*.json")):
        if path.parent.name != path.stem:
            continue
        try:
            lesson = json.loads(path.read_text(encoding="utf8"))
        except (OSError, UnicodeError, ValueError):
            continue
        chapters = lesson.get("chapters") if isinstance(lesson, dict) else None
        if not isinstance(chapters, list):
            continue
        for chapter in chapters:
            steps = chapter.get("steps") if isinstance(chapter, dict) else None
            for step in steps if isinstance(steps, list) else []:
                cmd = step.get("cmd") if isinstance(step, dict) else None
                if isinstance(cmd, str) and cmd.split():
                    ops.add(cmd.split()[0])
    return frozenset(ops)


def report_files():
    return tracked_text_files(".md") + tracked_text_files(".txt")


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
        missing, _historical = missing_scripts()
        self.assertEqual(list(missing), [])

    def test_docs_index_covers_all_documents(self):
        linked = set()
        for index in index_files():
            for path, _ in links(index.read_text(encoding="utf8")):
                if path:
                    linked.add((index.parent / path).resolve())
        manifests, entries = local_index()
        if manifests:
            self.assertIn((ROOT / "courses/README.md").resolve(), linked)
        local_docs = {path for path, *_ in entries}
        self.assertEqual(sorted(where(path) for path in linked & local_docs), [],
                         "use only one index owner per course document")
        linked.update(manifests)
        linked.update(local_docs)
        media = {row[0] for row in discover_media_reports(ROOT)}
        if media:
            landing = ROOT / "docs/media/README.md"
            self.assertIn(landing.resolve(), linked)
            self.assertIn((landing.parent / "evidence").resolve(),
                          {(landing.parent / path).resolve() for path, _ in links(landing.read_text(encoding="utf8"))})
        self.assertEqual(sorted(where(path) for path in media & linked), [],
                         "each independent evidence report belongs to the media index")
        linked.update(media)
        missing = []
        for doc in markdown_files():
            if doc.resolve() in index_files():
                continue
            if doc.resolve() not in linked:
                missing.append(where(doc))
        for extra in (ROOT / "docs" / "START.txt", ROOT / "workbench" / "skirt-spike" / "README.txt"):
            if extra.resolve() not in linked:
                missing.append(where(extra))
        self.assertEqual(sorted(missing), [], "docs/INDEX.md + docs/index/*.md should link every tracked document")

    def test_index_pages_are_auto_discovered_and_have_no_duplicate_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "b.md").write_text("# B\n", encoding="utf8")
            (root / "a.md").write_text("# A\n", encoding="utf8")
            self.assertEqual([p.name for p in discover_index_pages(root)], ["a.md", "b.md"])
        pages = discover_index_pages()
        self.assertGreaterEqual(len(pages), 2, "domain index pages should live in docs/index/*.md")
        duplicates, seen = [], {}
        rows = [row for page in index_files() for row in _index_rows_for(page)] + list(local_index_rows())
        for target, _status, source in rows:
            if target in seen:
                duplicates.append(f"{where(target)}: {seen[target]} and {source}")
            seen[target] = source
        self.assertEqual(duplicates, [], "a document must be registered in exactly one index row")

    def test_course_index_discovery_rejects_bad_manifest_rows(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "courses/example"
            folder.mkdir(parents=True)
            (folder / "report.md").write_text("# 例子", encoding="utf8")
            manifest = folder / "DOCS.md"
            heading = "# 例子\n| 文档 | 状态 | 职责 |\n| --- | --- | --- |\n"
            good = "| [说明](report.md) | 实验记录 | 可复现实验 |\n"
            manifest.write_text(heading + good, encoding="utf8")
            self.assertEqual(discover_course_docs(root)[1][0][1], "实验记录")
            for bad in ("not a row", good + good, good.replace("report.md", "../report.md"),
                        good.replace("report.md", "missing.md"), good.replace("实验记录", "未知状态")):
                with self.subTest(row=bad):
                    manifest.write_text(heading + bad, encoding="utf8")
                    with self.assertRaises(ValueError):
                        discover_course_docs(root)

    def test_media_discovery_requires_explicit_evidence_and_ignores_raw_assets(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "docs/media/evidence"
            folder.mkdir(parents=True)
            (folder / "image.webp").write_bytes(b"raw")
            (folder / "unregistered.md").write_text("# ordinary note", encoding="utf8")
            report = folder / "report-example.md"
            report.write_text("# Example\n\n> 实验记录 · proof\n\nResult.\n", encoding="utf8")
            self.assertEqual([r[0].name for r in discover_media_reports(root)], [report.name])
            for bad in ("# Example\nResult", "# Example\n> 当前事实源\nResult", "# Example\n> 实验记录"):
                report.write_text(bad, encoding="utf8")
                with self.assertRaises(ValueError):
                    discover_media_reports(root)
            report.unlink()
            self.assertEqual(discover_media_reports(root), ())

    def test_index_rows_declare_known_status(self):
        bad = [f"{where(target)}: {status}" for target, status in index_rows()
               if not any(word in status for word in STATUS_WORDS)]
        self.assertEqual(bad, [], "docs/INDEX.md status cells must use a known lifecycle label")

    def test_history_documents_declare_status_near_top(self):
        bad = []
        for target, status in index_rows():
            if not any(word in status for word in HISTORY_WORDS):
                continue
            if not target.is_file() or target.suffix.lower() not in (".md", ".txt"):
                continue
            head = "\n".join(target.read_text(encoding="utf8").splitlines()[:15])
            quotes = [line for line in head.splitlines() if line.lstrip().startswith(">")]
            if not any(word in "\n".join(quotes) for word in HISTORY_WORDS):
                bad.append(f"{where(target)} ({status}) needs a history/snapshot status blockquote near the top")
        self.assertEqual(bad, [])

    def test_site_manifest_documents_exist_and_are_indexed(self):
        manifest_path = ROOT / "site.json"
        if not manifest_path.exists():
            self.skipTest("no site.json in this checkout")
        manifest = json.loads(manifest_path.read_text(encoding="utf8"))
        linked = {((index.parent / path).resolve()) for index in index_files()
                  for path, _ in links(index.read_text(encoding="utf8")) if path}
        index_set = {index.resolve() for index in index_files()}
        missing, unindexed = [], []
        for entry in manifest.get("docs", []):
            source = entry.get("source") if isinstance(entry, dict) else None
            if not isinstance(source, str) or not source.strip():
                missing.append(f"invalid site.json docs entry: {entry!r}")
                continue
            target = (ROOT / source).resolve()
            if not target.exists():
                missing.append(source)
            elif (target.suffix.lower() == ".md" and target not in index_set
                  and target not in linked):
                unindexed.append(source)
        self.assertEqual(missing, [], "site.json references missing public documents")
        self.assertEqual(unindexed, [], "public documents must be linked from docs/INDEX.md")

    def test_every_document_has_inbound_link(self):
        docs = list(markdown_files())
        inbound = {doc.resolve(): set() for doc in docs}
        for doc in docs:
            for path, _ in links(doc.read_text(encoding="utf8")):
                if not path:
                    continue
                target = (doc.parent / path).resolve()
                if target in inbound and target != doc.resolve():
                    inbound[target].add(doc)
        # The linked course landing exposes all discovered manifests by directory.
        if (ROOT / "courses/README.md").resolve() in inbound:
            manifests, _ = local_index()
            for manifest in manifests:
                inbound[manifest].add(ROOT / "courses/README.md")
        media_landing = ROOT / "docs/media/README.md"
        if media_landing.resolve() in inbound:
            for report, *_ in discover_media_reports(ROOT):
                inbound[report].add(media_landing)
        orphans = sorted(where(doc) for doc, sources in inbound.items()
                         if not sources and where(doc) not in ORPHAN_ALLOW)
        self.assertEqual(orphans, [], "documents with no inbound link; add an entry in docs/INDEX.md or ORPHAN_ALLOW")

    def test_commands_reference_covers_course_commands(self):
        reference = (ROOT / "docs" / "COMMANDS.md").read_text(encoding="utf8")
        missing = []
        for op in sorted(course_commands()):
            pattern = r"(?<![A-Za-z0-9_])" + re.escape(op) + r"(?![A-Za-z0-9_])"
            if not re.search(pattern, reference):
                missing.append(op)
        self.assertEqual(missing, [], "docs/COMMANDS.md must mention every command used by a course source")

    def test_report_duplicate_content_and_oversized_docs(self):
        """Report-only signals (never fail): duplicate text files and large documents."""
        groups = defaultdict(list)
        for path in report_files():
            groups[hashlib.sha256(path.read_bytes()).hexdigest()].append(path)
        duplicates = sorted(" == ".join(where(p) for p in sorted(paths)) for paths in groups.values() if len(paths) > 1)
        oversized = sorted(f"{where(p)} ({len(p.read_text(encoding='utf8').splitlines())} 行)"
                           for p in markdown_files()
                           if len(p.read_text(encoding="utf8").splitlines()) > 250)
        _current, historical = missing_scripts()
        lines = ["", "[docs-report] 重复内容组: " + ("; ".join(duplicates) or "无"),
                 "[docs-report] 超过 250 行的文档: " + (", ".join(oversized) or "无"),
                 f"[docs-report] 历史文档里未命中的脚本路径: {len(historical)} 处" +
                 ("（仅提示，不作为门禁）" if historical else "")]
        sys.stderr.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    unittest.main()