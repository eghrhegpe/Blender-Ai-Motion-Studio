#!/usr/bin/env python3
"""Audit code-level duplication of a built page, including what its references pull in.

A built page's literal text is only part of its code.  ``learn/<id>/index.html`` is a
player shell: the stylesheet is inlined, while the lesson body arrives through an
``<iframe src="../../practice/<id>/index.html">`` and that document loads a shared
``_viewer/<fingerprint>/`` (CSS + JS) plus ``lesson.data.js`` and media.  None of those
bytes appear in the shell's character count, and the practice page's static move list
duplicates the lesson data without sharing a long literal run, so a pure text / n-gram
scan reports zero overlap exactly where the redundancy lives.

This tool quantifies four layers for one target page inside a built site directory:

1. inventory and self repetition (section shares, duplicate lines, K-gram self coverage,
   longest repeated substring);
2. cross-page literal duplication inside the same site (K-gram coverage by other pages,
   unique runs, identical inline style blocks, site-wide inline CSS cost and the gzip
   saving of externalising one cached copy);
3. reference closure (iframe / stylesheet / script / media followed recursively), the
   share of code that only arrives by reference, and shared assets reused by many pages
   through one physical copy;
4. semantic duplication between a practice page's static move list and the step fields
   in its referenced ``lesson.data.js``.

No network, no browser, pure standard library.

Example:
    python tools/audit_code_dup.py --site build/site-preview --page learn/chair/index.html \
        --json-out docs/media/evidence/page-code-dup-report.json
"""
import argparse
import gzip
import hashlib
import html as htmlmod
import json
import posixpath
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_KS = (16, 24, 32, 48, 64, 96, 128)
BASE_K = 24
CODE_SUFFIXES = {".html", ".htm", ".css", ".js", ".mjs", ".json"}
TEXT_SUFFIXES = CODE_SUFFIXES | {".svg", ".txt", ".md"}

_ATTR_RE = r"""\b{name}\s*=\s*(?:"([^"]*)"|'([^']*)')"""
_IFRAME_RE = re.compile(r"""<iframe\b[^>]*\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I | re.S)
_SCRIPT_RE = re.compile(r"""<script\b[^>]*\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I | re.S)
_LINK_RE = re.compile(r"""<link\b[^>]*>""", re.I | re.S)
_VIDEO_RE = re.compile(r"""<(?:video|audio|source)\b[^>]*\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I | re.S)
_IMG_RE = re.compile(r"""<img\b[^>]*\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I | re.S)
_POSTER_RE = re.compile(r"""<video\b[^>]*\bposter\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I | re.S)
_CSS_URL_RE = re.compile(r"""url\(\s*(?:"([^"]+)"|'([^']+)'|([^)\s]+))\s*\)""", re.I)
_CSS_IMPORT_RE = re.compile(r"""@import\s+(?:url\(\s*)?(?:"([^"]+)"|'([^']+)')""", re.I)


def _attr(tag, name):
    match = re.search(_ATTR_RE.format(name=name), tag, re.I | re.S)
    if not match:
        return ""
    return match.group(1) if match.group(1) is not None else (match.group(2) or "")


def _first(match):
    return next((group for group in match.groups() if group), "")


def _all(pattern, text):
    return [_first(match) for match in pattern.finditer(text)]


def _resolve(base_rel, ref):
    """Resolve a local reference against the referencing file; None when external/outside."""
    ref = htmlmod.unescape(ref or "").strip()
    if not ref or ref.startswith(("#", "data:", "mailto:", "javascript:", "tel:", "//")):
        return None
    ref = ref.split("#", 1)[0].split("?", 1)[0]
    if not ref or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", ref):
        return None
    target = posixpath.normpath(posixpath.join(posixpath.dirname(base_rel), ref))
    if target.startswith("..") or target.startswith("/"):
        return None
    return target


def _references(rel, text):
    """Return ``[(kind, target_rel), ...]`` for local references found in ``rel``."""
    refs = []
    suffix = posixpath.splitext(rel)[1].lower()
    if suffix in {".html", ".htm"}:
        refs += [("document", _resolve(rel, ref)) for ref in _all(_IFRAME_RE, text)]
        refs += [("script", _resolve(rel, ref)) for ref in _all(_SCRIPT_RE, text)]
        for tag in _LINK_RE.findall(text):
            rels = _attr(tag, "rel").lower().split()
            if "stylesheet" in rels:
                refs.append(("stylesheet", _resolve(rel, _attr(tag, "href"))))
        refs += [("media", _resolve(rel, ref)) for ref in _all(_VIDEO_RE, text)]
        refs += [("media", _resolve(rel, ref)) for ref in _all(_POSTER_RE, text)]
        refs += [("image", _resolve(rel, ref)) for ref in _all(_IMG_RE, text)]
    elif suffix == ".css":
        refs += [("stylesheet", _resolve(rel, ref)) for ref in _all(_CSS_IMPORT_RE, text)]
        for match in _CSS_URL_RE.finditer(text):
            ref = match.group(1) or match.group(2) or match.group(3) or ""
            refs.append(("asset", _resolve(rel, ref)))
    return [(kind, target) for kind, target in refs if target]


class Site:
    """Read-only view of a built site directory with cached sizes and cache-busted text."""

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.files = {}
        for path in sorted(self.root.rglob("*")):
            if path.is_file():
                rel = path.relative_to(self.root).as_posix()
                self.files[rel] = path.stat().st_size
        self._text = {}
        self._refs = {}

    def exists(self, rel):
        return rel in self.files

    def size(self, rel):
        return self.files.get(rel, 0)

    def text(self, rel):
        if rel not in self._text:
            suffix = posixpath.splitext(rel)[1].lower()
            if suffix in TEXT_SUFFIXES and rel in self.files:
                self._text[rel] = (self.root / rel).read_text(encoding="utf-8", errors="replace")
            else:
                self._text[rel] = None
        return self._text[rel]

    def refs(self, rel):
        if rel not in self._refs:
            text = self.text(rel)
            self._refs[rel] = _references(rel, text) if text is not None else []
        return self._refs[rel]

    def html_pages(self):
        return [rel for rel in self.files if rel.lower().endswith((".html", ".htm"))]

    def raw_bytes(self, rel):
        return (self.root / rel).read_bytes()


def _gzip_len(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return len(gzip.compress(data, 9))


def _sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sections(source):
    """Split a built HTML page into comparable blocks; style is the inner CSS text."""
    style_match = re.search(r"<style>(.*?)</style>", source, re.S | re.I)
    style = style_match.group(1) if style_match else ""
    head_match = re.search(r"<head[^>]*>(.*?)</head>", source, re.S | re.I)
    head = head_match.group(1) if head_match else ""
    if style_match:
        head = head.replace(style_match.group(0), "")
    sections = {"head_nostyle": head, "style": style}
    for name in ("header", "main", "footer"):
        match = re.search(rf"<{name}\b[^>]*>.*?</{name}>", source, re.S | re.I)
        sections[name] = match.group(0) if match else ""
    return sections


def _line_duplication(source):
    lines = [line.strip() for line in source.splitlines() if line.strip()]
    counts = Counter(lines)
    duplicated = {line: count for line, count in counts.items() if count > 1}
    return {
        "nonempty_lines": len(lines),
        "distinct_lines": len(counts),
        "lines_with_extra_copies": len(duplicated),
        "extra_line_copies": sum(count - 1 for count in duplicated.values()),
        "extra_line_share": (sum(count - 1 for count in duplicated.values()) / len(lines)
                             if lines else 0.0),
        "examples": sorted(duplicated.items(), key=lambda item: (-item[1], item[0]))[:5],
    }


def _self_coverage(text, k):
    if len(text) < k:
        return 0.0
    counts = Counter(text[i:i + k] for i in range(len(text) - k + 1))
    covered = bytearray(len(text))
    for i in range(len(text) - k + 1):
        if counts[text[i:i + k]] > 1:
            covered[i:i + k] = b"\1" * k
    return sum(covered) / len(text)


def _longest_repeated_substring(text):
    """Longest substring occurring at least twice (binary search + exact slice sets)."""
    def repeated(length):
        seen = set()
        for i in range(len(text) - length + 1):
            piece = text[i:i + length]
            if piece in seen:
                return piece
            seen.add(piece)
        return None

    best, best_len = "", 0
    low, high = 1, len(text)
    while low <= high:
        mid = (low + high) // 2
        piece = repeated(mid)
        if piece is not None:
            best, best_len = piece, mid
            low = mid + 1
        else:
            high = mid - 1
    return {"chars": best_len, "sample": best[:160]}


def _covered_positions(text, grams, k):
    covered = bytearray(len(text))
    for i in range(len(text) - k + 1):
        if text[i:i + k] in grams:
            covered[i:i + k] = b"\1" * k
    return covered


def _runs(text, covered, limit=20):
    runs, i = [], 0
    while i < len(text):
        if not covered[i]:
            j = i
            while j < len(text) and not covered[j]:
                j += 1
            runs.append({"offset": i, "chars": j - i, "text": text[i:j]})
            i = j
        else:
            i += 1
    total = sum(run["chars"] for run in runs)
    return total, runs[:limit]


def _gram_set(text, k):
    if len(text) < k:
        return set()
    return {text[i:i + k] for i in range(len(text) - k + 1)}


def _cross_page(site, target_rel, target_text, other_pages):
    """Literal coverage of the target by the rest of the site at several K values."""
    other_sets = {rel: _gram_set(site.text(rel) or "", BASE_K) for rel in other_pages}
    union_base = _union(other_sets)
    coverage, unique_runs, covered_base = {}, [], None
    for k in (16, 24, 32, 48):
        if k == BASE_K:
            union = union_base
        else:
            union = _union({rel: _gram_set(site.text(rel) or "", k) for rel in other_pages})
        covered = _covered_positions(target_text, union, k)
        coverage[str(k)] = sum(covered) / len(target_text) if target_text else 0.0
        if k == BASE_K:
            unique_runs = covered
            covered_base = covered
    total_unique, runs = _runs(target_text, covered_base)
    sections = _sections(target_text)
    section_coverage = {}
    for name, block in sections.items():
        if not block:
            section_coverage[name] = 1.0
            continue
        cov = _covered_positions(block, union_base, BASE_K)
        section_coverage[name] = sum(cov) / len(block)
    matches = []
    for rel in other_pages:
        grams = other_sets[rel]
        if not grams or not target_text:
            continue
        hits = sum(1 for i in range(len(target_text) - BASE_K + 1)
                   if target_text[i:i + BASE_K] in grams)
        matches.append({"page": rel, "coverage": hits / max(1, len(target_text) - BASE_K + 1)})
    matches.sort(key=lambda row: (-row["coverage"], row["page"]))
    return {
        "k": BASE_K,
        "coverage": coverage,
        "unique_chars": total_unique,
        "unique_share": total_unique / len(target_text) if target_text else 0.0,
        "unique_runs": runs,
        "section_coverage": section_coverage,
        "top_matches": matches[:6],
    }


def _union(gram_sets):
    union = set()
    for grams in gram_sets.values():
        union |= grams
    return union


def _inline_style_stats(site, pages):
    styles = {}
    total_html_bytes = 0
    for rel in pages:
        source = site.text(rel) or ""
        total_html_bytes += len(source.encode("utf-8"))
        match = re.search(r"<style>(.*?)</style>", source, re.S | re.I)
        if match:
            styles.setdefault(match.group(1), []).append(rel)
    inline_bytes = sum(len(style.encode("utf-8")) * len(rels) for style, rels in styles.items())
    baseline_gzip = sum(_gzip_len(site.text(rel) or "") for rel in pages)
    optimized_gzip = sum(_gzip_len(re.sub(r"<style>.*?</style>", "", site.text(rel) or "",
                                          flags=re.S | re.I)) for rel in pages)
    optimized_gzip += sum(_gzip_len(style) for style in styles)
    biggest = max(styles.items(), key=lambda item: len(item[0])) if styles else ("", [])
    return {
        "pages": len(pages),
        "pages_with_inline_style": sum(len(rels) for rels in styles.values()),
        "distinct_inline_styles": len(styles),
        "largest_style_chars": len(biggest[0]),
        "largest_style_pages": len(biggest[1]),
        "largest_style_gzip_bytes": _gzip_len(biggest[0]) if biggest[0] else 0,
        "html_bytes": total_html_bytes,
        "inline_style_bytes": inline_bytes,
        "inline_style_share": inline_bytes / total_html_bytes if total_html_bytes else 0.0,
        "html_gzip_bytes": baseline_gzip,
        "externalized_gzip_bytes": optimized_gzip,
        "externalized_gzip_saving_bytes": baseline_gzip - optimized_gzip,
        "externalized_gzip_saving_share": ((baseline_gzip - optimized_gzip) / baseline_gzip
                                           if baseline_gzip else 0.0),
    }


def _site_wide_coverage(site, pages):
    """Share of all HTML characters whose BASE_K-gram also occurs in another page."""
    per_page = {}
    counts = Counter()
    for rel in pages:
        grams = _gram_set(site.text(rel) or "", BASE_K)
        per_page[rel] = grams
        counts.update(grams)
    total_chars = 0
    unique_chars = 0
    for rel in pages:
        text = site.text(rel) or ""
        total_chars += len(text)
        for i in range(len(text) - BASE_K + 1):
            if counts[text[i:i + BASE_K]] == 1:
                unique_chars += 1
    duplicated = total_chars - unique_chars
    return {
        "pages": len(pages),
        "html_chars": total_chars,
        "cross_page_duplicated_chars": duplicated,
        "cross_page_duplicated_share": duplicated / total_chars if total_chars else 0.0,
    }


def _closure(site, page_rel, pages):
    """Recursive local reference closure and shared-asset reuse counts."""
    edges = []
    seen = {page_rel}
    missing = []
    queue = [(None, "document", page_rel)]
    while queue:
        parent, kind, rel = queue.pop(0)
        if parent is not None:
            edges.append({"from": parent, "to": rel, "kind": kind})
        if not site.exists(rel):
            missing.append(rel)
            continue
        for child_kind, child in site.refs(rel):
            if child not in seen:
                seen.add(child)
                queue.append((rel, child_kind, child))

    # Direct HTML reference counts across the whole site (for shared assets).
    direct = Counter()
    for rel in pages:
        for _kind, target in site.refs(rel):
            direct[target] += 1

    files = []
    for rel in sorted(seen):
        suffix = posixpath.splitext(rel)[1].lower()
        if rel == page_rel:
            role = "target"
        elif suffix in CODE_SUFFIXES:
            role = "code"
        else:
            role = "media_or_other"
        files.append({
            "path": rel, "bytes": site.size(rel), "role": role,
            "direct_ref_pages": direct.get(rel, 0),
        })
    target_bytes = site.size(page_rel)
    code_bytes = sum(item["bytes"] for item in files if item["role"] in {"target", "code"})
    media_bytes = sum(item["bytes"] for item in files if item["role"] == "media_or_other")
    referenced_code = code_bytes - target_bytes
    shared = []
    for item in files:
        if item["role"] != "code" or item["direct_ref_pages"] < 2:
            continue
        pages_n, size = item["direct_ref_pages"], item["bytes"]
        shared.append({
            "path": item["path"], "bytes": size, "direct_ref_pages": pages_n,
            "logical_bytes": size * pages_n, "saved_bytes": size * (pages_n - 1),
            "saved_share": 1 - 1 / pages_n,
        })
    return {
        "files": files,
        "edges": edges,
        "missing": missing,
        "target_bytes": target_bytes,
        "code_bytes": code_bytes,
        "referenced_code_bytes": referenced_code,
        "referenced_code_share": referenced_code / code_bytes if code_bytes else 0.0,
        "closure_to_target_ratio": code_bytes / target_bytes if target_bytes else 0.0,
        "media_bytes": media_bytes,
        "shared_assets": shared,
    }


def _strip_tags(fragment):
    return htmlmod.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def _arrow_norm(text):
    return re.sub(r"\s*→\s*", "→", _strip_tags(text))


def _semantic_duplication(site, closure, page_rel):
    """Practice HTML static step markup vs referenced ``*.data.js`` step fields."""
    data_rels = [item["path"] for item in closure["files"]
                 if item["role"] == "code" and item["path"].endswith(".data.js")]
    for data_rel in data_rels:
        data_text = site.text(data_rel) or ""
        match = re.search(r"window\.MOTION_LESSON_DATA\s*=\s*(\{.*\})\s*;?\s*$", data_text, re.S)
        if not match:
            continue
        try:
            payload = json.loads(match.group(1))
        except ValueError:
            continue
        steps = payload.get("steps") or []
        if not steps:
            continue
        html_rel = next((edge["from"] for edge in closure["edges"]
                         if edge["to"] == data_rel and edge["from"].endswith((".html", ".htm"))),
                        page_rel)
        html_text = site.text(html_rel) or ""
        if 'class="move-row"' not in html_text:
            continue

        def variant(step, field):
            value = step.get(field)
            if isinstance(value, list):
                return " → ".join(str(item) for item in value)
            return value if isinstance(value, str) else ""

        steps = [step for step in steps if isinstance(step, dict)]
        values = {field: [variant(step, field) for step in steps]
                  for field in ("title", "hints", "keys")}
        field_stats = {}
        for field, items in values.items():
            items = [item for item in items if item]
            field_stats[field] = {
                "steps": len(items),
                "literal_in_html": sum(1 for item in items if item in html_text),
                "chars": sum(len(item) for item in items),
            }

        rows = {}
        for index, body in re.findall(
                r'<button\b[^>]*class="move-row"[^>]*data-step="(\d+)"[^>]*>(.*?)</button>',
                html_text, re.S):
            title = re.search(r"<strong>(.*?)</strong>", body, re.S)
            # New markup pairs keycaps with per-op labels (<em>); keep legacy
            # .move-hints fallback so older built pages still audit consistently.
            ems = re.findall(r"<em\b[^>]*>(.*?)</em>", body, re.S)
            hints = re.search(r'class="move-hints"[^>]*>(.*?)</span>', body, re.S)
            hints_text = (" → ".join(_strip_tags(item) for item in ems)
                          if ems else (_strip_tags(hints.group(1)) if hints else ""))
            tokens = re.findall(r"<kbd\b[^>]*>(.*?)</kbd>", body, re.S)
            rows[int(index)] = (
                _strip_tags(title.group(1)) if title else "",
                hints_text,
                _arrow_norm(" → ".join(_strip_tags(token) for token in tokens)) if tokens else "",
            )
        aside = {}
        position = 0
        for attrs, body in re.findall(r'<button\b([^>]*)>(.*?)</button>', html_text, re.S):
            if "data-at=" not in attrs or "data-d=" not in attrs:
                continue
            at = re.search(r'data-at="([^"]+)"', attrs)
            d = re.search(r'data-d="([^"]+)"', attrs)
            title = re.search(r"<span\b[^>]*>(.*?)</span>", body, re.S)
            keys = (re.search(r'data-keys="([^"]*)"', attrs)
                    or re.search(r"<small\b[^>]*>(.*?)</small>", body, re.S))
            if not (at and d and title):
                continue
            aside[position] = (float(at.group(1)), float(d.group(1)), _strip_tags(title.group(1)),
                               _arrow_norm(htmlmod.unescape(keys.group(1))) if keys else "")
            position += 1

        dialog_matches = {"rows": len(rows), "title": 0, "hints": 0, "keys": 0}
        aside_matches = {"buttons": len(aside), "title": 0, "keys": 0, "at": 0, "d": 0}
        copies_chars = 0  # chars stored across data file + dialog rows + aside buttons
        payload_chars = 0
        for position, step in enumerate(steps):
            title, hints, keys = (values["title"][position], values["hints"][position],
                                  values["keys"][position])
            title, hints, keys = title.strip(), hints.strip(), keys.strip()
            row = rows.get(position)
            item = aside.get(position)
            payload_chars += len(title) + len(hints) + len(keys)
            copies_chars += len(title) + len(hints) + len(keys)  # lesson.data.js copy
            if row is not None:
                if title and row[0] == title:
                    dialog_matches["title"] += 1
                    copies_chars += len(title)
                if hints and row[1] == hints:
                    dialog_matches["hints"] += 1
                    copies_chars += len(hints)
                if keys and row[2] == _arrow_norm(keys):
                    dialog_matches["keys"] += 1
                    copies_chars += len(keys)
            if item is not None:
                if title and item[2] == title:
                    aside_matches["title"] += 1
                    copies_chars += len(title)
                if keys and item[3] == _arrow_norm(keys):
                    aside_matches["keys"] += 1
                    copies_chars += len(keys)
                try:
                    at_match = abs(float(step.get("at", "")) - item[0]) < 1e-9
                    d_match = abs(float(step.get("d", "")) - item[1]) < 1e-9
                except (TypeError, ValueError):
                    at_match = d_match = False
                aside_matches["at"] += int(at_match)
                aside_matches["d"] += int(d_match)
        return {
            "source": data_rel,
            "html": html_rel,
            "data_chapters": len(payload.get("chapters") or []),
            "steps": len(steps),
            "fields": field_stats,
            "dialog": dialog_matches,
            "aside": aside_matches,
            "payload_chars": payload_chars,
            "total_chars_across_stores": copies_chars,
            "redundant_chars": copies_chars - payload_chars,
            "redundancy_ratio": (copies_chars / payload_chars - 1) if payload_chars else 0.0,
        }
    return None


def analyze(site_dir, page_rel, site_wide=True):
    """Return the four-layer code-duplication report for ``page_rel`` inside ``site_dir``."""
    site = Site(site_dir)
    page_rel = page_rel.replace("\\", "/").lstrip("/")
    if not site.exists(page_rel):
        raise FileNotFoundError(f"{page_rel} not found under {site.root}")
    source = site.text(page_rel) or ""
    pages = site.html_pages()
    other_pages = [rel for rel in pages if rel != page_rel]

    sections = _sections(source)
    section_rows = {name: {"chars": len(block),
                           "share": len(block) / len(source) if source else 0.0}
                    for name, block in sections.items()}
    style = sections["style"]

    self_cov = {str(k): _self_coverage(source, k) for k in DEFAULT_KS}
    section_self_cov = {name: _self_coverage(block, BASE_K)
                        for name, block in sections.items() if block}

    cross = _cross_page(site, page_rel, source, other_pages)
    inline = _inline_style_stats(site, pages)
    closure = _closure(site, page_rel, pages)
    semantic = _semantic_duplication(site, closure, page_rel)

    report = {
        "page": page_rel,
        "target": {
            "path": page_rel,
            "bytes": site.size(page_rel),
            "chars": len(source),
            "lines": len(source.splitlines()),
            "nonempty_lines": sum(1 for line in source.splitlines() if line.strip()),
            "sha256": _sha256_text(source),
            "style_sha256": _sha256_text(style) if style else "",
            "sections": section_rows,
            "section_self_coverage_K24": section_self_cov,
        },
        "self": {
            "line_duplication": _line_duplication(source),
            "ngram_self_coverage": self_cov,
            "longest_repeated_substring": _longest_repeated_substring(source),
        },
        "cross_page": cross,
        "inline_style": inline,
        "closure": closure,
        "semantic": semantic,
    }
    if site_wide:
        report["site_wide"] = _site_wide_coverage(site, pages)
    return report


def _print_summary(report):
    target = report["target"]
    print(f"target: {target['path']}  {target['bytes']} B / {target['chars']} chars / {target['lines']} lines")
    for name, row in target["sections"].items():
        print(f"  section {name:12s} {row['chars']:6d} chars  {row['share'] * 100:5.1f}%")
    self_stats = report["self"]
    lines = self_stats["line_duplication"]
    print(f"self: duplicate lines {lines['lines_with_extra_copies']} / {lines['nonempty_lines']} "
          f"({lines['extra_line_share'] * 100:.1f}% extra copies)")
    print("  self n-gram coverage: " + ", ".join(
        f"K{k}={v * 100:.1f}%" for k, v in self_stats["ngram_self_coverage"].items()))
    longest = self_stats["longest_repeated_substring"]
    print(f"  longest repeated substring: {longest['chars']} chars")
    cross = report["cross_page"]
    print("cross-page coverage: " + ", ".join(
        f"K{k}={v * 100:.2f}%" for k, v in cross["coverage"].items())
          + f"  unique chars {cross['unique_chars']} ({cross['unique_share'] * 100:.2f}%)")
    inline = report["inline_style"]
    print(f"site inline style: {inline['inline_style_bytes']} / {inline['html_bytes']} B HTML bytes "
          f"({inline['inline_style_share'] * 100:.1f}%); {inline['pages_with_inline_style']} pages, "
          f"{inline['distinct_inline_styles']} distinct style(s)")
    print(f"  externalised gzip saving: {inline['externalized_gzip_saving_bytes']} B "
          f"({inline['externalized_gzip_saving_share'] * 100:.1f}% of {inline['html_gzip_bytes']} B)")
    closure = report["closure"]
    print(f"closure: code {closure['code_bytes']} B = {closure['closure_to_target_ratio']:.2f}x target; "
          f"referenced code {closure['referenced_code_bytes']} B "
          f"({closure['referenced_code_share'] * 100:.1f}%); media {closure['media_bytes']} B")
    for item in closure["shared_assets"]:
        print(f"  shared {item['path']} {item['bytes']} B x {item['direct_ref_pages']} pages "
              f"(-{item['saved_share'] * 100:.1f}% vs per-page copies)")
    semantic = report.get("semantic")
    if semantic:
        print(f"semantic: {semantic['steps']} steps, payload {semantic['payload_chars']} chars, "
              f"{semantic['total_chars_across_stores']} chars across stores "
              f"(+{semantic['redundancy_ratio'] * 100:.0f}% redundant)")
        dialog, aside = semantic["dialog"], semantic["aside"]
        print(f"  dialog rows {dialog['rows']}: title {dialog['title']}, hints {dialog['hints']}, "
              f"keys {dialog['keys']}")
        print(f"  aside buttons {aside['buttons']}: title {aside['title']}, keys {aside['keys']}, "
              f"at {aside['at']}, d {aside['d']}")
    site_wide = report.get("site_wide")
    if site_wide:
        print(f"site-wide cross-page coverage K{BASE_K}: "
              f"{site_wide['cross_page_duplicated_share'] * 100:.2f}% "
              f"({site_wide['cross_page_duplicated_chars']}/{site_wide['html_chars']} chars, "
              f"{site_wide['pages']} pages)")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--site", required=True, help="built site directory (contains index.html)")
    parser.add_argument("--page", default="learn/chair/index.html", help="target page relative to --site")
    parser.add_argument("--json-out", help="write the full JSON report here")
    parser.add_argument("--no-site-wide", action="store_true", help="skip the O(site) scan")
    args = parser.parse_args(argv)
    report = analyze(args.site, args.page, site_wide=not args.no_site_wide)
    _print_summary(report)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"json: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())