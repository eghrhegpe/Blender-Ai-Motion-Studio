#!/usr/bin/env python3
"""Audit the derived static site for duplicate page metadata, redirects and near-duplicate bodies.

Reads a built site directory (or builds in memory via site_build.py), reports duplicate
title / h1 / meta description groups, retired-page redirect shells, sitemap consistency and
the closest main-text pairs. Pure standard library, no browser needed.
"""
import argparse
import html as htmlmod
import itertools
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

NEAR_CONTAINMENT = 0.65
NEAR_JACCARD = 0.35
MIN_TOKENS = 40


def _text(fragment):
    fragment = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.S | re.I)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", htmlmod.unescape(fragment)).strip()


def _grab(pattern, source):
    match = re.search(pattern, source, flags=re.S | re.I)
    return match.group(1).strip() if match else ""


def _tokens(text):
    cjk = set(re.findall(r"[\u4e00-\u9fff]{2}", text))
    latin = {word.lower() for word in re.findall(r"[A-Za-z][A-Za-z0-9_.-]{2,}", text)}
    return cjk | latin


def inspect_page(rel, source):
    main = _grab(r"<main[^>]*>(.*?)</main>", source)
    body = _text(main or source)
    redirect = bool(re.search(r'http-equiv=["\']refresh["\']', source, re.I))
    robots = _grab(r'<meta name="robots" content="([^"]*)"', source)
    canonical = _grab(r'<link rel="canonical" href="([^"]*)"', source)
    return {
        "path": rel,
        "title": _text(_grab(r"<title>(.*?)</title>", source)),
        "h1": _text(_grab(r"<h1[^>]*>(.*?)</h1>", source)),
        "description": htmlmod.unescape(_grab(r'<meta name="description" content="([^"]*)"', source)),
        "canonical": htmlmod.unescape(canonical),
        "robots": robots,
        "redirect": redirect,
        "noindex": "noindex" in robots.lower(),
        "main_text": body,
        "tokens": _tokens(body),
    }


def analyze(files):
    pages = []
    for rel in sorted(files):
        if not rel.endswith(".html"):
            continue
        raw = files[rel]
        source = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw
        pages.append(inspect_page(rel, source))
    by_path = {page["path"]: page for page in pages}
    indexable = [page for page in pages if not page["redirect"] and not page["noindex"]]

    duplicate_groups = {}
    for field in ("title", "h1", "description"):
        groups = defaultdict(list)
        for page in indexable:
            groups[page[field]].append(page["path"])
        duplicate_groups[field] = {
            value or "(empty)": paths for value, paths in sorted(groups.items()) if len(paths) > 1
        }

    sitemap_xml = files.get("sitemap.xml", b"")
    sitemap_text = sitemap_xml.decode("utf-8") if isinstance(sitemap_xml, (bytes, bytearray)) else sitemap_xml
    sitemap_locs = set(re.findall(r"<loc>([^<]+)</loc>", sitemap_text))
    base = ""
    for page in indexable:
        suffix = "/" + page["path"]
        if page["canonical"].endswith(suffix):
            base = page["canonical"][:-len(suffix)]
            break
    sitemap_paths = set()
    for loc in sitemap_locs:
        if base and loc.startswith(base + "/"):
            sitemap_paths.add(loc[len(base) + 1:])
            continue
        match = re.match(r"https?://[^/]+/(.*)$", loc)
        if match:
            sitemap_paths.add(match.group(1))

    redirect_rows = []
    for page in pages:
        if not page["redirect"]:
            continue
        match = re.search(r'http-equiv="refresh"[^>]*url=([^"\s]+)', files[page["path"]].decode("utf-8"), re.I)
        if not match:
            match = re.search(r'http-equiv="refresh"[^>]*content="0;\s*url=([^"]+)"', files[page["path"]].decode("utf-8"), re.I)
        href = htmlmod.unescape(match.group(1)) if match else ""
        depth = page["path"].count("/")
        prefix = "../" * depth
        target_rel = href[len(prefix):] if prefix and href.startswith(prefix) else href
        exists = target_rel in by_path
        in_sitemap = page["path"] in sitemap_paths
        expected_canonical = f"{base}/{target_rel}" if base and target_rel else ""
        canonical_exact = bool(expected_canonical and page["canonical"] == expected_canonical)
        redirect_rows.append({
            "from": page["path"], "to": target_rel, "href": href,
            "canonical": page["canonical"], "expected_canonical": expected_canonical,
            "canonical_target": canonical_exact, "noindex": page["noindex"],
            "target_exists": exists, "in_sitemap": in_sitemap,
            "ok": bool(exists and page["noindex"] and not in_sitemap and canonical_exact),
        })

    required_sitemap = {page["path"] for page in indexable if page["path"] != "404.html"}
    sitemap_problems = []
    if sitemap_text:
        for missing in sorted(required_sitemap - sitemap_paths):
            sitemap_problems.append(f"missing from sitemap: {missing}")
        for extra in sorted(sitemap_paths - set(by_path)):
            sitemap_problems.append(f"sitemap points to missing page: {extra}")
        for page in pages:
            if (page["redirect"] or page["noindex"] or page["path"] == "404.html") and page["path"] in sitemap_paths:
                sitemap_problems.append(f"non-canonical page in sitemap: {page['path']}")

    near = []
    eligible = [page for page in indexable if len(page["tokens"]) >= MIN_TOKENS]
    for left, right in itertools.combinations(eligible, 2):
        a, b = left["tokens"], right["tokens"]
        inter = len(a & b)
        containment = inter / min(len(a), len(b))
        jaccard = inter / len(a | b)
        if containment >= NEAR_CONTAINMENT and jaccard >= NEAR_JACCARD:
            near.append({
                "a": left["path"], "b": right["path"],
                "containment": round(containment, 3), "jaccard": round(jaccard, 3),
                "tokens_a": len(a), "tokens_b": len(b),
            })
    near.sort(key=lambda row: (-row["jaccard"], row["a"], row["b"]))

    duplicate_counts = {field: len(groups) for field, groups in duplicate_groups.items()}
    summary = {
        "pages": len(pages),
        "indexable_pages": len(indexable),
        "redirect_pages": sum(1 for page in pages if page["redirect"]),
        "noindex_pages": sum(1 for page in pages if page["noindex"] and not page["redirect"]),
        "duplicate_titles": duplicate_counts["title"],
        "duplicate_h1s": duplicate_counts["h1"],
        "duplicate_descriptions": duplicate_counts["description"],
        "near_duplicate_pairs": len(near),
        "redirects_ok": all(row["ok"] for row in redirect_rows),
        "sitemap_ok": not sitemap_problems,
        "ok": not any(duplicate_counts.values()) and all(row["ok"] for row in redirect_rows)
              and not sitemap_problems,
    }
    return {
        "schema": 1,
        "tool": "tools/audit_site_dedup.py",
        "thresholds": {"near_containment": NEAR_CONTAINMENT, "near_jaccard": NEAR_JACCARD,
                       "min_tokens": MIN_TOKENS},
        "summary": summary,
        "duplicates": duplicate_groups,
        "redirects": redirect_rows,
        "sitemap_problems": sitemap_problems,
        "near_duplicates": near,
        "pages": [{key: page[key] for key in ("path", "title", "h1", "description", "canonical", "redirect", "noindex")}
                  for page in pages],
    }


def load_site_dir(path):
    root = Path(path)
    return {rel: (root / rel).read_bytes() for rel in
            (p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())}


def build_site(root):
    import site_build
    return site_build.build(Path(root), use_releases=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-dir", type=Path, help="existing built site directory (default: build in memory)")
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root when building in memory")
    parser.add_argument("--json-out", type=Path, help="write the full JSON report")
    parser.add_argument("--fail-on-duplicates", action="store_true",
                        help="exit 1 when metadata duplicates, broken redirects or sitemap drift exist")
    args = parser.parse_args(argv)
    files = load_site_dir(args.site_dir) if args.site_dir else build_site(args.root)
    report = analyze(files)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    s = report["summary"]
    print(f"pages={s['pages']} indexable={s['indexable_pages']} redirects={s['redirect_pages']} "
          f"dup_title={s['duplicate_titles']} dup_h1={s['duplicate_h1s']} "
          f"dup_desc={s['duplicate_descriptions']} near_pairs={s['near_duplicate_pairs']} "
          f"redirects_ok={s['redirects_ok']} sitemap_ok={s['sitemap_ok']}")
    for field, groups in report["duplicates"].items():
        for value, paths in groups.items():
            print(f"  duplicate {field}: {paths} <- {value[:70]}")
    for row in report["redirects"]:
        print(f"  redirect {row['from']} -> {row['to']} ok={row['ok']} canonical={row['canonical']}")
    for row in report["near_duplicates"][:10]:
        print(f"  near-duplicate {row['a']} ~ {row['b']} "
              f"(cont={row['containment']}, jac={row['jaccard']})")
    for problem in report["sitemap_problems"]:
        print(f"  sitemap: {problem}")
    print("PASS site dedup audit" if s["ok"] else "FAIL site dedup audit")
    return 0 if (s["ok"] or not args.fail_on_duplicates) else 1


if __name__ == "__main__":
    sys.exit(main())
