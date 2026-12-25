#!/usr/bin/env python3
"""Report which learner-facing terms the built site uses for which capability.

The site has four different things a learner can open, and several of them have
historically shared the word 跟练.  This tool does not rename anything; it reads
an already built site and answers one question per term: how many capabilities
does this string stand for, and on which pages.

Standard library only, read-only, no network.  Exit status is 0 for a report and
1 only with ``--strict`` when one string still spans two capabilities.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path

# One entry per thing a learner can actually open.  The strings are the ones the
# generator emits today; keep them in sync with scripts/site_*.py, not with the
# names we would like to have.
CAPABILITIES = {
    "learn": {
        "about": "浏览器内按招式还原 + 步骤回放，不评分、不读本机 Blender",
        "terms": ["可在线跟练", "打开在线跟练", "在线跟练"],
    },
    "practice": {
        "about": "跟练中心列表页，只列已就绪课程",
        "terms": ["跟练中心", "可立即跟练", "直接在线跟练"],
    },
    "offline": {
        "about": "离线 ZIP，解压后本地打开同一套回放",
        "terms": ["离线包", "离线 ZIP", "离线跟练包", "离线复现"],
    },
    "model": {
        "about": "可编辑的 .blend 与回放脚本，真的自己在 Blender 里做",
        "terms": ["可编辑模型", "下载 Blender 模型", "Blender 模型"],
    },
}

# Words that name a capability by themselves; see the stem section in ``audit``.
STEMS = ("跟练",)

# Where a page sits in the site decides what the reader is being promised.
def page_kind(rel: str) -> str:
    if rel == "index.html":
        return "home"
    if rel == "courses/index.html":
        return "course-index"
    if rel == "practice/index.html":
        return "practice-center"
    if rel.startswith("learn/") and rel.endswith("index.html"):
        return "learn-shell"
    if rel.startswith("courses/") and rel.count("/") == 2:
        return "course-detail"
    if rel.startswith("docs/") or rel.startswith("presentation/"):
        return "docs"
    return "other"


class _Text(HTMLParser):
    """Collect visible text only; markup itself is not what the learner reads."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.chunks, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.chunks.append(data)


def visible_text(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    return re.sub(r"\s+", " ", " ".join(parser.chunks))


def audit(site: Path) -> dict:
    hits: dict[str, dict[str, int]] = {name: defaultdict(int) for name in CAPABILITIES}
    pages: dict[str, dict[str, int]] = {name: defaultdict(int) for name in CAPABILITIES}
    for path in sorted(site.rglob("*.html")):
        rel = path.relative_to(site).as_posix()
        if rel.startswith(("assets/", "media/")):
            continue
        text = visible_text(path.read_text(encoding="utf-8", errors="replace"))
        kind = page_kind(rel)
        for name, spec in CAPABILITIES.items():
            # Longest phrase first, then blank it out: 可在线跟练 must not also
            # count as 在线跟练, or one sentence inflates two numbers.
            rest = text
            for term in sorted(spec["terms"], key=len, reverse=True):
                count = rest.count(term)
                if count:
                    hits[name][term] += count
                    pages[name][kind] += count
                    rest = rest.replace(term, "\0")
    spans: dict[str, list[str]] = defaultdict(list)
    for name, spec in CAPABILITIES.items():
        for term in spec["terms"]:
            if hits[name][term]:
                spans[term].append(name)
    overlap = {term: owners for term, owners in spans.items() if len(owners) > 1}
    # A shared stem is the cheaper trap: 跟练 alone appears inside the online
    # player, the center list and the offline pack, so a learner can read any of
    # them as "the same thing".  Count the stem per capability, not the phrase.
    stems = {}
    for stem in STEMS:
        owned = {name: sum(n for term, n in hits[name].items() if stem in term)
                 for name in CAPABILITIES}
        owned = {name: n for name, n in owned.items() if n}
        if len(owned) > 1:
            stems[stem] = owned
    return {
        "capabilities": {
            name: {
                "about": CAPABILITIES[name]["about"],
                "terms": {t: hits[name][t] for t in CAPABILITIES[name]["terms"] if hits[name][t]},
                "pages": dict(sorted(pages[name].items())),
            }
            for name in CAPABILITIES
        },
        "ambiguous": overlap,
        "stems": stems,
        "status": "ambiguous" if (overlap or stems) else "clear",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("site", type=Path, nargs="?", default=Path("_site"),
                        help="built site root (default _site)")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    parser.add_argument("--strict", action="store_true",
                        help="exit 1 when one string still stands for two capabilities")
    args = parser.parse_args(argv)
    if not args.site.is_dir():
        parser.error(f"built site not found: {args.site}")
    report = audit(args.site)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"site: {args.site}")
        for name, row in report["capabilities"].items():
            terms = ", ".join(f"{t}×{n}" for t, n in row["terms"].items()) or "（站点未使用）"
            pages = ", ".join(f"{k}:{v}" for k, v in row["pages"].items()) or "-"
            print(f"  {name:<9} {terms}")
            print(f"  {'':<9} 页面 {pages}")
        print(f"ambiguous terms: {len(report['ambiguous'])} · shared stems: {len(report['stems'])}")
        for stem, owners in report["stems"].items():
            print(f"  「{stem}」跨 {' / '.join(owners)}")
        for term, owners in report["ambiguous"].items():
            print(f"  「{term}」同时指 {' / '.join(owners)}")
    return 1 if (args.strict and (report["ambiguous"] or report["stems"])) else 0


if __name__ == "__main__":
    raise SystemExit(main())