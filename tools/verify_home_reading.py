"""Reading + click-path check for the five-screen homepage at phone and desktop widths.

Builds the static site in memory from the repository sources, opens the generated
homepage in a real browser (Playwright Chromium) at 390 px, 420 px and 1280 px, and asserts:
  * no page-level horizontal overflow;
  * the compact mobile header stays within a reasonable height;
  * all five screens exist in reading order (hero -> courses -> difference -> practice -> projects);
  * every <img> actually decodes (no broken showcase / cover / practice screenshot);
  * the hero's primary CTA leads to the practice centre in one click (click-path <= 2 from home
    to a course practice page when a ready mirror link exists on the practice page);
  * the page stays script-free and its total image payload stays small.

Usage:
  python tools/verify_home_reading.py [--shots DIR] [--chromium PATH]
"""
import argparse
import re
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import site_build  # noqa: E402

WIDTHS = (390, 420, 1280)
PHONE_MAX = 640

PROBE = """
() => {
  const ids = [...document.querySelectorAll('.home-page section')].map(s => s.id || s.className.split(' ')[0]);
  const heroImg = document.querySelector('.hero-art img');
  const strip = [...document.querySelectorAll('.compare-strip img')];
  const sheet = document.querySelector('.compare-sheet img');
  const shot = document.querySelector('.practice-shot img');
  const primary = document.querySelector('.hero .cta-row a.btn.primary');
  const css = (el) => el ? getComputedStyle(el) : null;
  const primaryCss = css(primary);
  return {
    innerWidth: window.innerWidth,
    overflow: document.documentElement.scrollWidth - window.innerWidth,
    header: Math.round(document.querySelector('header.top').getBoundingClientRect().height),
    sections: ids,
    imgs: document.images.length,
    broken: [...document.images].filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src')),
    heroImgW: heroImg ? Math.round(heroImg.getBoundingClientRect().width) : 0,
    stripImgs: strip.length,
    stripBroken: strip.filter(i => !i.complete || i.naturalWidth === 0).length,
    sheetOk: !!(sheet && sheet.complete && sheet.naturalWidth > 0),
    shotOk: !!(shot && shot.complete && shot.naturalWidth > 0),
    projects: document.querySelectorAll('.project-card').length,
    primaryHref: primary ? primary.getAttribute('href') : null,
    primaryBg: primaryCss ? primaryCss.backgroundColor : null,
    primaryFg: primaryCss ? primaryCss.color : null,
    scripts: document.querySelectorAll('script').length,
  };
}
"""

EXPECTED = ("hero", "courses-showcase", "teaching-difference", "practice", "projects-showcase")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--shots", type=Path, help="directory for full-page PNG screenshots")
    cli.add_argument("--chromium", type=Path, help="Chromium executable (default: Playwright's own)")
    args = cli.parse_args()

    files = site_build.build(root=ROOT, use_releases=False)
    index_html = files["index.html"].decode("utf-8")
    if "<script" in index_html:
        print("FAIL index.html contains a script tag")
        return 1
    home_imgs = sorted(set(re.findall(r'<img[^>]+src="([^"]+)"', index_html)))
    asset_bytes = sum(len(files[src]) for src in home_imgs if src in files)
    failures = []
    with tempfile.TemporaryDirectory(prefix="home-reading-") as tmp:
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
                page.goto((site / "index.html").as_uri())
                # force lazy images to decode by walking the page like a reader
                page.evaluate("""async () => {
                  const step = window.innerHeight * 0.8;
                  for (let y = 0; y <= document.documentElement.scrollHeight; y += step) {
                    window.scrollTo(0, y);
                    await new Promise(r => setTimeout(r, 40));
                  }
                  window.scrollTo(0, 0);
                  await Promise.all([...document.images].map(i => (i.complete && i.naturalWidth) ? 1
                    : new Promise(r => { i.onload = r; i.onerror = r; })));
                }""")
                page.wait_for_timeout(150)
                r = page.evaluate(PROBE)
                order_ok = [s for s in r["sections"] if s in EXPECTED] == list(EXPECTED)
                header_ok = r["header"] <= (175 if width <= PHONE_MAX else 115)
                hero_ok = r["heroImgW"] >= (220 if width <= PHONE_MAX else 360)
                ok = (r["overflow"] <= 1 and header_ok and order_ok and r["broken"] == []
                      and r["stripImgs"] == 3 and r["stripBroken"] == 0 and r["sheetOk"] and r["shotOk"]
                      and r["projects"] >= 1 and r["primaryHref"] == "practice/index.html"
                      and r["scripts"] == 0 and hero_ok)
                print(f"{width:4d} home      {'PASS' if ok else 'FAIL'} overflow={r['overflow']} header={r['header']} "
                      f"heroImg={r['heroImgW']} sections={'>'.join(r['sections'])} imgs={r['imgs']} "
                      f"primary={r['primaryHref']} projects={r['projects']}")
                if not ok:
                    failures.append(f"home@{width}")
                    print("     detail:", {k: r[k] for k in ("broken", "stripBroken", "sheetOk", "shotOk", "scripts")})
                if args.shots:
                    args.shots.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(args.shots / f"home-{width}.png"), full_page=True)

                # click-path: hero primary button -> practice centre; ready mirror links are one more click
                page.goto((site / "index.html").as_uri())
                href = page.locator(".hero .cta-row a.btn.primary").get_attribute("href")
                page.goto((site / href).as_uri())
                practice_title = page.locator("h1").inner_text()
                ready_links = page.locator('a[href^="practice/"]').count()
                ok = practice_title.strip() == "跟练中心"
                print(f"{width:4d} clicks    {'PASS' if ok else 'FAIL'} home -> {href} ({practice_title.strip()}) "
                      f"readyLinks={ready_links} (local build has no release-assets; production Pages passes --release-assets)")
                if not ok:
                    failures.append(f"clicks@{width}")
                page.close()
            browser.close()
    print(f"homepage image payload: {asset_bytes/1024:.0f} KB across {len(home_imgs)} images")
    if asset_bytes > 350 * 1024:
        failures.append("media-payload")
    if failures:
        print("FAILED:", ", ".join(failures))
        return 1
    print("home reading OK (local static build): 390/420/1280 five screens, all images decoded, one-click practice entry; "
          "live viewer acceptance is tools/verify_goblet_online.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
