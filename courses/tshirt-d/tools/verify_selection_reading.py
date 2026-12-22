"""Reading-quality check for the method-selection block at phone and desktop widths.

Builds the static site in memory, opens it in a real browser (Playwright Chromium)
at 390 px, 420 px and 1280 px, and asserts:
  * no page-level horizontal overflow;
  * the module table does not scroll sideways inside its own box;
  * at <=640 px every method row is laid out as a stacked card (display:block)
    whose content stays inside the viewport;
  * the courses index card carries the method-selection entry link;
  * the course page has the top callout anchor pointing at #method-selection.

Usage:
  python courses/tshirt-d/tools/verify_selection_reading.py [--shots DIR] [--chromium PATH]
"""
import argparse
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import site_build  # noqa: E402

WIDTHS = (390, 420, 1280)
PHONE_MAX = 640

PROBE = """
() => {
  const table = document.querySelector('.method-selection table');
  const section = document.querySelector('#method-selection');
  const rows = table ? [...table.querySelectorAll('tbody tr')] : [];
  const card = document.querySelector('article.card .method-entry a');
  const callout = document.querySelector('.method-callout a');
  const r = section ? section.getBoundingClientRect() : null;
  return {
    innerWidth: window.innerWidth,
    overflow: document.documentElement.scrollWidth - window.innerWidth,
    tableOverflow: table ? table.scrollWidth - table.clientWidth : 0,
    rowMode: rows.length ? getComputedStyle(rows[0]).display : null,
    rows: rows.length,
    rowModeCount: rows.filter(x => getComputedStyle(x).display === 'block').length,
    maxRowRight: rows.reduce((m, x) => Math.max(m, x.getBoundingClientRect().right), 0),
    sectionRight: r ? r.right : 0,
    hasCard: !!card,
    cardHref: card ? card.getAttribute('href') : null,
    calloutHref: callout ? callout.getAttribute('href') : null,
    anchorTarget: !!document.querySelector('#method-selection')
  };
}
"""


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--shots", type=Path, help="directory for PNG screenshots")
    cli.add_argument("--chromium", type=Path, help="Chromium executable (default: Playwright's own)")
    args = cli.parse_args()

    files = site_build.build(root=ROOT, use_releases=False)
    failures = []
    with tempfile.TemporaryDirectory(prefix="selection-reading-") as tmp:
        site = Path(tmp)
        for rel, data in files.items():
            path = site / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        with sync_playwright() as pw:
            browser = (pw.chromium.launch(executable_path=str(args.chromium), args=["--no-sandbox"])
                       if args.chromium else pw.chromium.launch(args=["--no-sandbox"]))
            for width in WIDTHS:
                page = browser.new_page(viewport={"width": width, "height": 844}, device_scale_factor=1)
                # --- course page ---
                page.goto((site / "courses/tshirt-d/index.html").as_uri())
                r = page.evaluate(PROBE)
                ok = (r["overflow"] <= 1 and r["tableOverflow"] <= 1 and r["rows"] == 4
                      and r["maxRowRight"] <= width + 1 and r["calloutHref"] == "#method-selection"
                      and r["anchorTarget"])
                if width <= PHONE_MAX:
                    ok = ok and r["rowMode"] == "block" and r["rowModeCount"] == r["rows"]
                else:
                    ok = ok and r["rowMode"] == "table-row"
                print(f"{width:4d} tshirt-d  {'PASS' if ok else 'FAIL'} overflow={r['overflow']} "
                      f"tableOverflow={r['tableOverflow']} row={r['rowMode']} "
                      f"maxRowRight={r['maxRowRight']:.0f} callout={r['calloutHref']}")
                if not ok:
                    failures.append(f"tshirt-d@{width}")
                if args.shots:
                    args.shots.mkdir(parents=True, exist_ok=True)
                    page.locator("#method-selection").screenshot(path=str(args.shots / f"selection-{width}.png"))
                # --- courses index ---
                page.goto((site / "courses/index.html").as_uri())
                r = page.evaluate(PROBE)
                ok = (r["overflow"] <= 1 and r["hasCard"]
                      and r["cardHref"] == "tshirt-d/index.html#method-selection")
                print(f"{width:4d} index     {'PASS' if ok else 'FAIL'} overflow={r['overflow']} "
                      f"cardHref={r['cardHref']}")
                if not ok:
                    failures.append(f"index@{width}")
                if args.shots:
                    page.locator('article.card:has(.method-entry)').screenshot(
                        path=str(args.shots / f"courses-index-card-{width}.png"))
                page.close()
            browser.close()
    if failures:
        print("FAILED:", ", ".join(failures))
        return 1
    print("selection reading OK: 390/420 stacked cards, 1280 table, index card entry, callout anchor")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())