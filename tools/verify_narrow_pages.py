"""Narrow-screen layout check for developer/reference docs, hubs and course library.

Builds the static site from repository sources, serves it locally, and checks the
real rendered pages in Playwright Chromium at 390 px / 420 px (and a 1280 px
sanity pass).  Asserts:
  * no document-level horizontal overflow and no visible <main> element outside
    intentional horizontal card scrollers escapes the viewport (the primary nav
    remains exempt too);
  * Markdown tables never force sideways page scrolling: on phones they stack
    into key/value cards carrying each cell's column label;
  * code blocks wrap on phones instead of being silently clipped;
  * the "开发者"/"参考" header menus open fully inside the viewport;
  * developer hub, reference hubs and course library share the hub-card system
    (grouped doc cards, learning-outcome lines, compact fallback covers);
  * all pages remain script-free and every image decodes.

Usage:
  python tools/verify_narrow_pages.py --shots /tmp/narrow-shots \\
      --chromium /usr/local/bin/chromium --json-out /tmp/narrow-report.json
"""
import argparse
import functools
import http.server
import json
import shutil
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import site_build  # noqa: E402

WIDTHS = (390, 420, 768, 1024, 1280)
HEADER_WIDTHS = (320, 390, 600, 768, 900, 1070, 1440)
HEADER_PAGE = "courses/goblet/index.html"
HEADER_SHOT_WIDTHS = (390, 768, 1070)
PHONE_MAX = 640

PAGES = (
    "index.html",
    "courses/index.html",
    "dev/index.html",
    "docs/ARCHITECTURE.html",
    "docs/SITE.html",
    "docs/RELEASE-CI.html",
    "CONTRIBUTING.html",
    "docs/COMMANDS.html",
    "docs/SOURCES.html",
    "ACCESSIBILITY.html",
    "learn/index.html",
    "projects/index.html",
    "practice/index.html",
)
SHOT_PAGES = (
    "dev/index.html",
    "courses/index.html",
    "docs/RELEASE-CI.html",
    "docs/ARCHITECTURE.html",
    "CONTRIBUTING.html",
)

PROBE = r"""
() => {
  const cw = document.documentElement.clientWidth;
  const isHidden = (el) => {
    if (!el.closest('summary') && el.closest('details:not([open])')) return true;
    let node = el;
    while (node && node.nodeType === 1) {
      const cs = getComputedStyle(node);
      if (cs.display === 'none' || cs.visibility === 'hidden') return true;
      node = node.parentElement;
    }
    return false;
  };
  const inCardScroller = (el) => {
    let node = el.parentElement;
    while (node && node !== document.body) {
      const cs = getComputedStyle(node);
      if ((cs.overflowX === 'auto' || cs.overflowX === 'scroll') && node.scrollWidth > node.clientWidth + 1) return true;
      node = node.parentElement;
    }
    return false;
  };
  const overflowEls = [...document.querySelectorAll('main *')].filter(el => {
    if (el.closest('.nav-primary, pre, .table-scroll') || inCardScroller(el) || isHidden(el)) return false;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return false;
    return r.right > cw + 1 || r.left < -1;
  }).slice(0, 8).map(el => ({
    tag: el.tagName,
    cls: (el.className || '').toString().slice(0, 40),
    text: (el.textContent || '').trim().slice(0, 32),
    right: Math.round(el.getBoundingClientRect().right),
  }));
  const tables = [...document.querySelectorAll('table')].map(t => ({
    sw: t.scrollWidth, cw: t.clientWidth,
    bodyDisplay: t.tBodies[0] ? getComputedStyle(t.tBodies[0]).display : '',
  }));
  const tableScroll = [...document.querySelectorAll('.table-scroll')].map(w => ({
    sw: w.scrollWidth, cw: w.clientWidth,
  }));
  const tdMissing = [...document.querySelectorAll('.table-scroll td')]
    .filter(td => !td.hasAttribute('data-label')).length;
  const preOver = [...document.querySelectorAll('pre')]
    .filter(p => p.scrollWidth > p.clientWidth + 1).length;
  const imgs = [...document.images];
  const rectOf = (el) => {
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return {l: Math.round(r.left), t: Math.round(r.top), r: Math.round(r.right), b: Math.round(r.bottom)};
  };
  const brandR = rectOf(document.querySelector('header.top .brand'));
  const docsR = rectOf(document.querySelector('.nav-docs'));
  const primaryR = rectOf(document.querySelector('.nav-primary'));
  const headerR = rectOf(document.querySelector('header.top'));
  const menuRects = [...document.querySelectorAll('details.nav-more summary')].map(rectOf);
  const overlaps = (a, b) => !!(a && b) && !(a.r <= b.l || b.r <= a.l || a.b <= b.t || b.b <= a.t);
  const centerY = (r) => r ? (r.t + r.b) / 2 : null;
  const header = {
    rect: headerR,
    height: headerR ? headerR.b - headerR.t : 0,
    brand: brandR,
    docs: docsR,
    primary: primaryR,
    menus: menuRects,
    brandDocsOverlap: overlaps(brandR, docsR),
    brandPrimaryOverlap: overlaps(brandR, primaryR),
    centerDelta: (brandR && docsR) ? Math.abs(centerY(brandR) - centerY(docsR)) : null,
  };
  return {
    title: document.title,
    header,
    cw,
    sw: document.documentElement.scrollWidth,
    overflow: document.documentElement.scrollWidth - cw,
    headerH: Math.round((document.querySelector('header.top')?.getBoundingClientRect().height) || 0),
    overflowEls,
    tables, tableScroll, tdMissing, preOver,
    tableWraps: document.querySelectorAll('.table-scroll').length,
    scripts: document.querySelectorAll('script').length,
    imgs: imgs.length,
    broken: imgs.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src')),
    h1: [...document.querySelectorAll('h1')].map(h => (h.textContent || '').trim()),
    hubHead: !!document.querySelector('.hub-head'),
    docCrumb: (document.querySelector('.doc-crumb')?.textContent || '').replace(/\s+/g, ' ').trim(),
    docCards: document.querySelectorAll('.doc-card').length,
    docGroups: [...document.querySelectorAll('.doc-group h2')].map(h => (h.textContent || '').trim()),
    learnDocLink: !!document.querySelector('main a[href*="learn/index.html"]'),
    courseCards: document.querySelectorAll('.course-card').length,
    outcomeCards: document.querySelectorAll('.course-card .card-outcome').length,
    fallbackHeights: [...document.querySelectorAll('.course-card .card-cover.fallback')]
      .map(e => Math.round(e.getBoundingClientRect().height)),
  };
}
"""


def start_server(directory):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    class Quiet(handler.func):
        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(directory)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


def check_dropdowns(page):
    rows = []
    menu_count = page.locator("details.nav-more").count()
    for idx in range(menu_count):
        details = page.locator("details.nav-more").nth(idx)
        label = details.locator("summary").inner_text().strip()
        details.locator("summary").click()
        page.wait_for_timeout(60)
        row = page.evaluate(
            """() => {
              const el = document.querySelector('details.nav-more[open] .nav-more-body');
              if (!el) return null;
              const r = el.getBoundingClientRect();
              return {left: Math.round(r.left), right: Math.round(r.right),
                      width: Math.round(r.width), cw: document.documentElement.clientWidth};
            }"""
        )
        rows.append({"label": label, "rect": row})
        details.locator("summary").click()
        page.wait_for_timeout(40)
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--shots", type=Path, help="directory for full-page PNG screenshots")
    cli.add_argument("--chromium", type=Path, help="Chromium executable (default: Playwright's own)")
    cli.add_argument("--json-out", type=Path, help="write the machine-readable report here")
    args = cli.parse_args()

    files = site_build.build(root=ROOT, use_releases=False)
    failures = []
    redirect_html = files.get("docs/INDEX.html", b"").decode("utf-8")
    sitemap_xml = files.get("sitemap.xml", b"").decode("utf-8")
    if ('http-equiv="refresh"' not in redirect_html or 'rel="canonical"' not in redirect_html
            or 'noindex' not in redirect_html or "dev/index.html" not in redirect_html):
        failures.append("docs/INDEX.html: expected retired-page redirect shell to dev/index.html")
    if "docs/INDEX.html" in sitemap_xml:
        failures.append("sitemap.xml: retired page docs/INDEX.html must stay out of sitemap")
    with tempfile.TemporaryDirectory(prefix="narrow-pages-") as tmp:
        site = Path(tmp) / "site"
        for rel, data in files.items():
            dest = site / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        server, base = start_server(site)
        results = []
        try:
            with sync_playwright() as p:
                launch = {"args": ["--no-sandbox"]}
                if args.chromium:
                    launch["executable_path"] = str(args.chromium)
                browser = p.chromium.launch(**launch)
                for width in WIDTHS:
                    ctx = browser.new_context(viewport={"width": width, "height": 844},
                                              is_mobile=width <= PHONE_MAX, has_touch=width <= PHONE_MAX)
                    page = ctx.new_page()
                    for path in PAGES:
                        page.goto(base + path, wait_until="load", timeout=60000)
                        page.evaluate(
                            """() => {
                              document.querySelectorAll('img[loading]').forEach(i => { i.loading = 'eager'; });
                              window.scrollTo(0, document.body.scrollHeight);
                            }"""
                        )
                        page.wait_for_timeout(180)
                        page.evaluate("() => window.scrollTo(0, 0)")
                        page.wait_for_timeout(80)
                        m = page.evaluate(PROBE)
                        prefix = f"{width}px {path}"
                        if m["scripts"]:
                            failures.append(f"{prefix}: contains {m['scripts']} <script> tag(s)")
                        if m["overflow"] > 1:
                            failures.append(f"{prefix}: document overflow {m['overflow']}px (scrollWidth {m['sw']} vs {m['cw']})")
                        if m["overflowEls"]:
                            failures.append(f"{prefix}: elements escape viewport: {m['overflowEls']}")
                        if m["broken"]:
                            failures.append(f"{prefix}: broken images {m['broken']}")
                        hdr = m["header"]
                        if hdr["height"] > 110:
                            failures.append(f"{prefix}: header too tall ({hdr['height']}px)")
                        if not hdr["docs"]:
                            failures.append(f"{prefix}: developer/reference menu group missing")
                        else:
                            if hdr["brandDocsOverlap"]:
                                failures.append(f"{prefix}: brand overlaps developer/reference menus")
                            if hdr["centerDelta"] is not None and hdr["centerDelta"] > 9:
                                failures.append(f"{prefix}: brand/menu row misaligned by {hdr['centerDelta']}px")
                            if hdr["docs"]["l"] < -1 or hdr["docs"]["r"] > m["cw"] + 1:
                                failures.append(f"{prefix}: menu group outside viewport {hdr['docs']}")
                        if hdr["brandPrimaryOverlap"]:
                            failures.append(f"{prefix}: brand overlaps primary nav")
                        for mr in hdr["menus"]:
                            if mr["l"] < -1 or mr["r"] > m["cw"] + 1:
                                failures.append(f"{prefix}: menu trigger outside viewport {mr}")
                        if width <= PHONE_MAX:
                            if m["preOver"]:
                                failures.append(f"{prefix}: {m['preOver']} code block(s) need sideways scrolling")
                            bad_tables = [t for t in m["tables"] if t["sw"] > t["cw"] + 1]
                            if bad_tables:
                                failures.append(f"{prefix}: {len(bad_tables)} table(s) overflow on phone")
                            if m["tdMissing"]:
                                failures.append(f"{prefix}: {m['tdMissing']} stacked table cell(s) missing data-label")
                        if path == "dev/index.html":
                            if not m["hubHead"] or m["docCards"] < 3:
                                failures.append(f"{prefix}: developer hub missing hub-head/doc cards")
                            joined = " ".join(m["docGroups"])
                            if "参考文档" not in joined and len(m["docGroups"]) > 1:
                                failures.append(f"{prefix}: developer hub misses reference group")
                            if m["learnDocLink"]:
                                failures.append(f"{prefix}: learner hub leaked into developer docs")
                        if path == "courses/index.html":
                            if not m["hubHead"] or m["courseCards"] == 0:
                                failures.append(f"{prefix}: course library missing hub-head/course cards")
                            if m["outcomeCards"] != m["courseCards"]:
                                failures.append(f"{prefix}: {m['courseCards'] - m['outcomeCards']} course card(s) lack learning outcome")
                            if width <= PHONE_MAX and any(h > 120 for h in m["fallbackHeights"]):
                                failures.append(f"{prefix}: fallback cover too tall on phone: {m['fallbackHeights']}")
                        if path.startswith("docs/") or path == "CONTRIBUTING.html":
                            if not m["docCrumb"]:
                                failures.append(f"{prefix}: developer/reference doc missing breadcrumb")
                            if not m["h1"]:
                                failures.append(f"{prefix}: doc page missing h1")
                            if width <= PHONE_MAX and m["tableWraps"] == 0 and path in (
                                    "docs/RELEASE-CI.html", "docs/ARCHITECTURE.html", "docs/SITE.html"):
                                failures.append(f"{prefix}: expected responsive tables not found")
                        dropdowns = []
                        if path == "dev/index.html":
                            dropdowns = check_dropdowns(page)
                            for row in dropdowns:
                                rect = row["rect"]
                                if not rect or rect["left"] < -1 or rect["right"] > rect["cw"] + 1:
                                    failures.append(f"{prefix}: '{row['label']}' menu escapes viewport: {rect}")
                        entry = {"width": width, "path": path, **m}
                        if dropdowns:
                            entry["dropdowns"] = dropdowns
                        results.append(entry)
                        if args.shots and path in SHOT_PAGES:
                            args.shots.mkdir(parents=True, exist_ok=True)
                            name = path.replace("/", "-").replace(".html", "")
                            page.screenshot(path=str(args.shots / f"{width}-{name}.png"), full_page=True)
                    ctx.close()

                # Header-only sweep: widths between phone and desktop are where the
                # two docs dropdowns used to wrap into orphaned pill rows.
                header_results = []
                for width in HEADER_WIDTHS:
                    ctx = browser.new_context(viewport={"width": width, "height": 844},
                                              is_mobile=width <= PHONE_MAX, has_touch=width <= PHONE_MAX)
                    page = ctx.new_page()
                    page.goto(base + HEADER_PAGE, wait_until="load", timeout=60000)
                    page.wait_for_timeout(120)
                    m = page.evaluate(PROBE)
                    hdr = m["header"]
                    prefix = f"{width}px header"
                    if m["overflow"] > 1:
                        failures.append(f"{prefix}: document overflow {m['overflow']}px")
                    if hdr["height"] > 110:
                        failures.append(f"{prefix}: header too tall ({hdr['height']}px)")
                    if not hdr["docs"]:
                        failures.append(f"{prefix}: menu group missing")
                    else:
                        if hdr["brandDocsOverlap"]:
                            failures.append(f"{prefix}: brand overlaps menus {hdr}")
                        if hdr["centerDelta"] is not None and hdr["centerDelta"] > 9:
                            failures.append(f"{prefix}: brand/menu misaligned by {hdr['centerDelta']}px")
                        if hdr["docs"]["l"] < -1 or hdr["docs"]["r"] > m["cw"] + 1:
                            failures.append(f"{prefix}: menu group outside viewport {hdr['docs']}")
                    if hdr["brandPrimaryOverlap"]:
                        failures.append(f"{prefix}: brand overlaps primary nav")
                    for mr in hdr["menus"]:
                        if mr["l"] < -1 or mr["r"] > m["cw"] + 1:
                            failures.append(f"{prefix}: menu trigger outside viewport {mr}")
                    dropdowns = check_dropdowns(page)
                    for row in dropdowns:
                        rect = row["rect"]
                        if not rect or rect["left"] < -1 or rect["right"] > rect["cw"] + 1:
                            failures.append(f"{prefix}: '{row['label']}' menu escapes viewport: {rect}")
                    header_results.append({"width": width, "path": HEADER_PAGE, "overflow": m["overflow"],
                                           "header": hdr, "dropdowns": dropdowns})
                    if args.shots and width in HEADER_SHOT_WIDTHS:
                        args.shots.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(args.shots / f"header-{width}.png"))
                    ctx.close()
                browser.close()
        finally:
            server.shutdown()

    report = {"ok": not failures, "widths": list(WIDTHS), "header_widths": list(HEADER_WIDTHS),
              "pages": list(PAGES), "header_page": HEADER_PAGE,
              "checks": {
                  "doc_overflow": False, "table_phone_stack": True, "code_phone_wrap": True,
                  "nav_menu_in_viewport": True, "header_inline_aligned": True,
                  "hub_design": True, "script_free": True,
              },
              "failures": failures, "results": results, "header_results": header_results}
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    for width in WIDTHS:
        rows = [r for r in results if r["width"] == width]
        max_over = max((r["overflow"] for r in rows), default=0)
        phone = width <= PHONE_MAX
        tables_ok = all(all(t["sw"] <= t["cw"] + 1 for t in r["tables"]) for r in rows) if phone else "n/a"
        pres_ok = all(r["preOver"] == 0 for r in rows) if phone else "n/a"
        print(f"{width}px: pages={len(rows)} max_doc_overflow={max_over} tables_ok={tables_ok} "
              f"code_wrap_ok={pres_ok} failures={sum(1 for f in failures if f.startswith(str(width) + 'px'))}")
    hrows = report["header_results"]
    print(f"headers: widths={','.join(str(w) for w in HEADER_WIDTHS)} max_height={max((r['header']['height'] for r in hrows), default=0)}px")
    if failures:
        print("\nFAILURES:")
        for item in failures:
            print(" -", item)
        return 1
    print(f"PASS narrow pages: {'/'.join(str(w) for w in WIDTHS)}; header sweep {'/'.join(str(w) for w in HEADER_WIDTHS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
