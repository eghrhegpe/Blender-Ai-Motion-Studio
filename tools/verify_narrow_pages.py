"""Narrow-screen layout check for developer/reference docs, hubs and course library.

Builds the static site from repository sources, serves it locally, and checks the
real rendered pages in Playwright Chromium at 390 px / 420 px (and a 1280 px
sanity pass).  Asserts:
  * no document-level horizontal overflow and no visible <main> element escapes
    the viewport (except the intentionally scrollable primary nav);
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

WIDTHS = (390, 420, 1280)
PHONE_MAX = 640

PAGES = (
    "index.html",
    "courses/index.html",
    "dev/index.html",
    "docs/ARCHITECTURE.html",
    "docs/SITE.html",
    "docs/RELEASE-CI.html",
    "CONTRIBUTING.html",
    "docs/INDEX.html",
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
    "docs/INDEX.html",
)

PROBE = r"""
() => {
  const cw = document.documentElement.clientWidth;
  const isHidden = (el) => {
    let node = el;
    while (node && node.nodeType === 1) {
      const cs = getComputedStyle(node);
      if (cs.display === 'none' || cs.visibility === 'hidden') return true;
      node = node.parentElement;
    }
    return false;
  };
  const overflowEls = [...document.querySelectorAll('main *')].filter(el => {
    if (el.closest('.nav-primary, pre, .table-scroll') || isHidden(el)) return false;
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
  return {
    title: document.title,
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
                                    "docs/RELEASE-CI.html", "docs/ARCHITECTURE.html", "docs/INDEX.html", "docs/SITE.html"):
                                failures.append(f"{prefix}: expected responsive tables not found")
                        dropdowns = []
                        if path == "dev/index.html" and width <= PHONE_MAX:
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
                browser.close()
        finally:
            server.shutdown()

    report = {"ok": not failures, "widths": list(WIDTHS), "pages": list(PAGES),
              "checks": {
                  "doc_overflow": False, "table_phone_stack": True, "code_phone_wrap": True,
                  "nav_menu_in_viewport": True, "hub_design": True, "script_free": True,
              },
              "failures": failures, "results": results}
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
    if failures:
        print("\nFAILURES:")
        for item in failures:
            print(" -", item)
        return 1
    print("PASS narrow pages: 390/420/1280")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
