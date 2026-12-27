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
import unittest
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import docs_index  # shared auto-discovered index pages/rows parser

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


@functools.lru_cache(maxsize=None)
def index_rows():
    """(resolved target path, status text) auto-discovered from docs index pages, course DOCS.md and media reports."""
    rows = list(docs_index.rows(ROOT))
    rows += [(path, status) for path, status, *_ in (*local_index()[1], *discover_media_reports(ROOT))]
    return tuple(rows)


@functools.lru_cache(maxsize=1)
def index_statuses():
    statuses = {}
    for target, status in index_rows():
        statuses.setdefault(target, status)
    return statuses


def status_of(doc):
    return index_statuses().get(doc.resolve(), "")


def is_history(doc):
    return any(word in status_of(doc) for word in HISTORY_WORDS)


def script_exists(root, doc, name):
    # Workbench reproductions also run from the directory containing the guide.
    if (root / name).is_file():
        return True
    return (doc.is_relative_to(root / "workbench")
            and ".." not in Path(name).parts
            and (doc.parent / name).is_file())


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
            if not script_exists(ROOT, doc, name):
                bucket.append(f"{where(doc)} -> {name}")
    return tuple(current), tuple(historical)


@functools.lru_cache(maxsize=None)
def course_commands():
    """Top-level command tokens used by every course source (the reference must cover them)."""
    ops = set()
    sys.path.insert(0, str(ROOT / "scripts"))
    import course_catalog
    for path in course_catalog.source_paths(ROOT / "courses"):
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
        pages = [ROOT / "docs" / name for name in DOCS] + list(docs_index.index_pages(ROOT))
        for path in pages:
            head = "\n".join(path.read_text(encoding="utf8").splitlines()[:8])
            self.assertRegex(head, r"\]\(\.\./(?:\.\./)?README\.md\)",
                             f"{where(path)} should link back to README near the top")

    def test_readme_points_to_every_docs_page_and_entry(self):
        readme = (ROOT / "README.md").read_text(encoding="utf8")
        self.assertIn("按角色找文档", readme)
        for rel in [*(f"docs/{name}" for name in DOCS), *ENTRIES]:
            self.assertIn(f"]({rel})", readme, f"README.md does not link to {rel}")

    def test_workbench_script_paths(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            guide = root / "workbench/demo/README.md"
            local = guide.parent / "motion/run.py"
            local.parent.mkdir(parents=True)
            local.touch()
            (root / "main.py").touch()
            self.assertTrue(script_exists(root, guide, "main.py"))
            self.assertTrue(script_exists(root, guide, "motion/run.py"))
            self.assertFalse(script_exists(root, guide, "missing.py"))
            self.assertFalse(script_exists(root, guide, "motion"))
            self.assertFalse(script_exists(root, guide, "../demo/motion/run.py"))
            (root / "docs").mkdir()
            (root / "docs/run.py").touch()
            self.assertFalse(script_exists(root, root / "docs/guide.md", "run.py"))

    def test_documented_scripts_exist(self):
        missing, _historical = missing_scripts()
        self.assertEqual(list(missing), [])

    def test_docs_index_covers_all_documents(self):
        pages = docs_index.index_pages(ROOT)
        page_set = {page.resolve() for page in pages}
        linked = set()
        for page in pages:
            for path, _ in links(page.read_text(encoding="utf8")):
                if path:
                    linked.add((page.parent / path).resolve())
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
            if doc.resolve() in page_set:
                continue
            if doc.resolve() not in linked:
                missing.append(where(doc))
        for extra in (ROOT / "docs" / "START.txt", ROOT / "workbench" / "skirt-spike" / "README.txt"):
            if extra.resolve() not in linked:
                missing.append(where(extra))
        self.assertEqual(sorted(missing), [],
                         "docs/INDEX.md + docs/index.d/*.md + course DOCS.md + media reports should link every tracked document")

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
        index_pages = docs_index.index_pages(ROOT)
        linked = {((page.parent / path).resolve())
                  for page in index_pages
                  for path, _ in links(page.read_text(encoding="utf8")) if path}
        missing, unindexed = [], []
        for entry in manifest.get("docs", []):
            source = entry.get("source") if isinstance(entry, dict) else None
            if not isinstance(source, str) or not source.strip():
                missing.append(f"invalid site.json docs entry: {entry!r}")
                continue
            target = (ROOT / source).resolve()
            if not target.exists():
                missing.append(source)
            elif (target.suffix.lower() == ".md" and target not in {p.resolve() for p in index_pages}
                  and target not in linked):
                unindexed.append(source)
        self.assertEqual(missing, [], "site.json references missing public documents")
        self.assertEqual(unindexed, [], "public documents must be linked from docs/INDEX.md or docs/index.d/*.md")

    def test_index_pages_auto_discover_fragments(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs" / "index.d").mkdir(parents=True)
            (root / "docs" / "target.md").write_text("# Target\n", encoding="utf8")
            (root / "docs" / "INDEX.md").write_text("# Index\n", encoding="utf8")
            (root / "docs" / "index.d" / "10_new.md").write_text(
                "| 文档 | 状态 | 职责 |\n| --- | --- | --- |\n"
                "| [target](../target.md) | 当前手册 | fixture |\n", encoding="utf8")
            pages = docs_index.index_pages(root)
            self.assertEqual([p.name for p in pages], ["INDEX.md", "10_new.md"])
            found = tuple(docs_index.rows(root))
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0], ((root / "docs" / "target.md").resolve(), "当前手册"))

    def test_auto_discovered_index_fragments_reject_duplicate_rows(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "docs" / "index.d"
            folder.mkdir(parents=True)
            (root / "docs" / "target.md").write_text("# Target\n", encoding="utf8")
            (root / "docs" / "INDEX.md").write_text("# Index\n", encoding="utf8")
            row = ("| 文档 | 状态 | 职责 |\n| --- | --- | --- |\n"
                   "| [target](../target.md) | 当前手册 | fixture |\n")
            (folder / "10_first.md").write_text(row, encoding="utf8")
            (folder / "20_second.md").write_text(row, encoding="utf8")
            duplicates = docs_index.duplicate_rows(root)
            self.assertEqual(len(duplicates), 1)
            target, first, duplicate = duplicates[0]
            self.assertEqual(target, (root / "docs" / "target.md").resolve())
            self.assertEqual([first.name, duplicate.name], ["10_first.md", "20_second.md"])
        self.assertEqual(docs_index.duplicate_rows(ROOT), (),
                         "auto-discovered docs index fragments must not register a document twice")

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
        self.assertEqual(orphans, [], "documents with no inbound link; add an entry in docs/index.d/*.md, course DOCS.md, or ORPHAN_ALLOW")

    def test_commands_reference_covers_course_commands(self):
        # COMMANDS.md is the long manual; COMMAND-QUICKREF.md is generated from
        # engine/command_catalog.py, so promoting a new verb only needs the catalog
        # entry + `python scripts/command_quickref.py --write` (no manual doc edit).
        references = [(ROOT / "docs" / name).read_text(encoding="utf8")
                      for name in ("COMMANDS.md", "COMMAND-QUICKREF.md")]
        missing = []
        for op in sorted(course_commands()):
            pattern = r"(?<![A-Za-z0-9_])" + re.escape(op) + r"(?![A-Za-z0-9_])"
            if not any(re.search(pattern, reference) for reference in references):
                missing.append(op)
        self.assertEqual(missing, [],
                         "docs/COMMANDS.md or docs/COMMAND-QUICKREF.md must mention every command used by a course source")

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
