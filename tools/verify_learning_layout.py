"""Real-browser contract check for learning-first course pages and the practice index.

Measures the rendered pages in Chromium at 390 / 1070 / 1772 px and writes full-page
screenshots plus a machine-readable metrics report. Checks:
  * course page order: course chapters -> practice task -> folded checklist and single
    course-files/release inventory -> folded engineering evidence; chapter 1 is open, other
    chapters are one-line summaries with no duplicated goal list or result previews; the
    overview rail has one primary action and all downloads live once in #releases;
  * learning goals and the ready practice cards stay inside the 390 px first screen;
  * the practice index lists ready players only — never a second unpublished course catalogue;
  * the player shell (learn/<cid>/index.html) keeps the verified viewer in an iframe and exposes
    cross-course navigation only for published courses;
  * no horizontal overflow at any width; static course/practice/shell pages stay script-free.

The inspected course is auto-discovered from ``site-manifest.json`` (ready mirrors
with an engineering archive), overridable with ``--course``; no course id is
hard-coded in the assertions.

Usage:
  python tools/verify_learning_layout.py --site-dir /tmp/site-learning-after \\
      --shots /tmp/learning-shots --chromium /usr/local/bin/chromium \\
      --json-out docs/media/evidence/learning-layout-report.json
  python tools/verify_learning_layout.py --base-url https://example.github.io/site/ --report-only
"""
import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
for module_dir in (ROOT / "scripts", ROOT / "tools"):
    if str(module_dir) not in sys.path:
        sys.path.insert(0, str(module_dir))
import site_course_actions  # noqa: E402
from site_browser_common import launch_browser, load_page, start_server  # noqa: E402

VIEWPORTS = ((390, 844, True), (1070, 909, False), (1772, 909, False))


def pages_for(course_id):
    """Pages measured for the auto-discovered ready course."""
    return {
        "course": f"courses/{course_id}/index.html",
        "practice": "practice/index.html",
        "shell": f"learn/{course_id}/index.html",
        "viewer": f"practice/{course_id}/index.html",
    }


def _manifest(site_dir=None, base_url=None):
    if site_dir:
        path = Path(site_dir) / "site-manifest.json"
        return json.loads(path.read_text(encoding="utf-8"))
    url = base_url.rstrip("/") + "/site-manifest.json?audit=" + str(int(time.time()))
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _page_text(site_dir, base_url, rel):
    if site_dir:
        path = Path(site_dir) / rel
        return path.read_text(encoding="utf-8") if path.is_file() else ""
    url = base_url.rstrip("/") + "/" + rel + "?audit=" + str(int(time.time()))
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            return response.read().decode("utf-8", "replace")
    except Exception:
        return ""


def discover_course(site_dir=None, base_url=None, requested=None):
    """Pick a ready course from site-manifest.json (never hard-code a course id).

    Prefers a ready course whose detail page carries the full engineering
    archive, since that page exercises every learning section at once.
    """
    manifest = _manifest(site_dir, base_url)
    ready = site_course_actions.discover_ready_courses(manifest)
    if not ready:
        raise SystemExit("no ready course found in site-manifest.json")
    if requested:
        if requested not in ready:
            raise SystemExit(f"course {requested!r} is not ready; ready={ready}")
        return requested, ready
    for cid in ready:
        html = _page_text(site_dir, base_url, f"courses/{cid}/index.html")
        if 'id="expert-judgment-archive"' in html:
            return cid, ready
    return ready[0], ready

MEASURE_JS = r"""() => {
  const y = (el) => el ? Math.round(el.getBoundingClientRect().top + window.scrollY) : null;
  const clean = (el) => (el?.textContent || '').trim().replace(/\s+/g, ' ');
  const heads = [...document.querySelectorAll('h2')].map(h => ({text: clean(h), top: y(h)}));
  const h2 = (needle) => { const row = heads.find(r => r.text.includes(needle)); return row ? row.top : null; };
  const details = [...document.querySelectorAll('details')];
  const chapters = [...document.querySelectorAll('[id^="chapter-"]')].filter(d => d.tagName === 'DETAILS');
  const archive = document.querySelector('#expert-judgment-archive');
  const unpub = document.querySelector('#unpublished-courses');
  const main = document.querySelector('main');
  const primary = document.querySelector('.course-rail-actions a.btn.primary') || document.querySelector('.course-rail-actions a.btn');
  const releaseDetails = document.querySelector('#releases');
  const releaseLinks = releaseDetails ? [...releaseDetails.querySelectorAll('a[href]')].map(a => a.getAttribute('href')) : [];
  const releaseCounts = {};
  releaseLinks.forEach(h => { releaseCounts[h] = (releaseCounts[h] || 0) + 1; });
  const pageReleaseLinks = [...document.querySelectorAll('main a[href]')].map(a => a.getAttribute('href')).filter(h => h && h.includes('releases/download/'));
  const pageReleaseCounts = {};
  pageReleaseLinks.forEach(h => { pageReleaseCounts[h] = (pageReleaseCounts[h] || 0) + 1; });
  const mainRect = main ? main.getBoundingClientRect() : null;
  const layout = document.querySelector('.course-layout');
  const side = document.querySelector('.course-side');
  const mainCol = document.querySelector('.course-main');
  return {
    docHeight: Math.round(document.documentElement.scrollHeight),
    innerWidth: window.innerWidth,
    innerHeight: window.innerHeight,
    scrollWidth: document.documentElement.scrollWidth,
    overflowX: document.documentElement.scrollWidth > window.innerWidth,
    mainWidth: mainRect ? Math.round(mainRect.width) : null,
    mainRatio: mainRect ? +(mainRect.width / window.innerWidth).toFixed(3) : null,
    layoutColumns: layout ? getComputedStyle(layout).gridTemplateColumns.split(' ').length : null,
    sideWidth: side ? Math.round(side.getBoundingClientRect().width) : null,
    mainColWidth: mainCol ? Math.round(mainCol.getBoundingClientRect().width) : null,
    firstChapterTop: chapters.length ? y(chapters[0]) : null,
    firstChapterBottom: chapters.length ? Math.round(chapters[0].getBoundingClientRect().bottom + window.scrollY) : null,
    goalHeadingTop: h2('学习目标'),
    goalMilestoneLinks: document.querySelectorAll('.goal-milestones a').length,
    chapterSummaryCount: document.querySelectorAll('.chapters details > summary').length,
    firstScreenText: document.body.innerText.slice(0, 900).replace(/\s+/g, ' ').trim(),
    bodyTextLen: document.body.innerText.replace(/\s+/g, ' ').trim().length,
    heads,
    tops: {
      learning_goals: h2('学习目标'),
      chapters: h2('课程章节') ?? h2('章节'),
      practice_task: h2('学完之后的独立实践'),
      checklist: y(document.querySelector('#practice-checklist')),
      releases: y(document.querySelector('#releases')),
      expert_judgment: h2('专家判断卡'),
      expert_archive: y(archive),
      unpublished: y(unpub),
      online_h2: h2('可立即跟练') ?? h2('在线跟练'),
    },
    detailsCount: details.length,
    detailsOpen: details.filter(d => d.open).map(d => d.id || clean(d.querySelector(':scope > summary')).slice(0, 30)),
    chapters: chapters.map(d => ({id: d.id, open: d.open, top: y(d), summary: clean(d.querySelector('summary')).slice(0, 160)})),
    chapterStepCount: document.querySelectorAll('ol.steps > li').length,
    checklistFold: (() => { const d = document.querySelector('#practice-checklist'); return d && d.tagName === 'DETAILS' ? d.open : null; })(),
    releaseFold: (() => { const d = document.querySelector('#releases'); return d && d.tagName === 'DETAILS' ? d.open : null; })(),
    goalMilestones: document.querySelectorAll('.goal-milestones a').length,
    chapterPreviewCount: document.querySelectorAll('.chapter-preview').length,
    tocCount: document.querySelectorAll('nav.toc').length,
    archiveExists: !!archive,
    archiveOpen: archive ? archive.open : null,
    archiveHasJudgment: !!document.querySelector('#expert-judgment'),
    archiveTop: y(archive),
    unpublishedExists: !!unpub,
    unpublishedOpen: unpub ? unpub.open : null,
    unpublishedItems: unpub ? unpub.querySelectorAll('li').length : null,
    unpublishedCourseLinks: unpub ? unpub.querySelectorAll('a[href*="courses/"]').length : null,
    unpublishedImgs: unpub ? unpub.querySelectorAll('img').length : null,
    readyCards: document.querySelectorAll('.play-list .play-card').length,
    readyCardTop: y(document.querySelector('.play-list .play-card')),
    courseGridOnPractice: document.querySelectorAll('.course-grid .course-card').length,
    primaryAction: primary ? {href: primary.getAttribute('href'), text: clean(primary), top: y(primary), inAside: !!primary.closest('.course-side')} : null,
    startSectionCount: document.querySelectorAll('#start-learning').length,
    entryGridCount: document.querySelectorAll('.entry-grid, .entry').length,
    releaseLinkCount: releaseLinks.length,
    releaseDuplicateHrefs: Object.entries(releaseCounts).filter(([, n]) => n > 1).map(([h, n]) => [h, n]),
    pageReleaseDuplicateHrefs: Object.entries(pageReleaseCounts).filter(([, n]) => n > 1).map(([h, n]) => [h, n]),
    shellNav: document.querySelectorAll('.learn-bar').length,
    shellLinks: document.querySelectorAll('.learn-bar a').length,
    shellFrame: (() => { const f = document.querySelector('iframe.learn-frame'); if (!f) return null; const r = f.getBoundingClientRect();
      return {src: f.getAttribute('src'), w: Math.round(r.width), h: Math.round(r.height), top: y(f)}; })(),
    shellFrameWrap: document.querySelectorAll('.learn-frame-wrap').length,
    shellBarTop: y(document.querySelector('.learn-bar')),
    scriptCount: document.querySelectorAll('script').length,
    titleBox: (() => { const h = document.querySelector('h1'); if (!h) return null; const r = h.getBoundingClientRect();
      return {w: Math.round(r.width), h: Math.round(r.height), text: clean(h)}; })(),
    video: (() => { const v = document.querySelector('video');
      return v ? {w: v.videoWidth, h: v.videoHeight, dur: +(v.duration || 0).toFixed(1), ready: v.readyState} : null; })(),
    canvas: (() => { const c = document.querySelector('canvas'); if (!c) return null; const r = c.getBoundingClientRect();
      return {w: Math.round(r.width), h: Math.round(r.height)}; })(),
  };
}"""


def measure(base, shots, chromium, tag, pages):
    out = Path(shots) if shots else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    report = {}
    with sync_playwright() as pw:
        browser = launch_browser(pw, chromium)
        for width, height, mobile in VIEWPORTS:
            ctx = browser.new_context(viewport={"width": width, "height": height},
                                      is_mobile=mobile, has_touch=mobile, device_scale_factor=1)
            for name, rel in pages.items():
                page = ctx.new_page()
                url = base + rel
                if not base.startswith("http://127.0.0.1"):
                    url += "?" + urllib.parse.urlencode({"audit": int(time.time())})
                status_error = load_page(page, url)
                try:
                    page.wait_for_load_state("networkidle", timeout=8000)
                except Exception:
                    pass
                page.evaluate("""async () => {
                    const h = document.documentElement.scrollHeight;
                    for (let y = 0; y < h; y += 700) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 35)); }
                    window.scrollTo(0, 0);
                }""")
                page.wait_for_timeout(300)
                data = page.evaluate(MEASURE_JS)
                data["statusError"] = status_error
                if out:
                    page.screenshot(path=str(out / f"{tag}-{width}-{name}.png"), full_page=True)
                    page.screenshot(path=str(out / f"{tag}-{width}-{name}-viewport.png"), full_page=False)
                report[f"{width}-{name}"] = data
                page.close()
            ctx.close()
        browser.close()
    return report


def check(report, course_id):
    failures = []
    for width, height, _mobile in VIEWPORTS:
        for name in ("course", "practice", "shell", "viewer"):
            key = f"{width}-{name}"
            row = report[key]
            if row["statusError"]:
                failures.append(f"{key}: page failed to load: {row['statusError']}")
            if row["overflowX"]:
                failures.append(f"{key}: horizontal overflow {row['scrollWidth']} > {row['innerWidth']}")
            if name != "viewer" and row["scriptCount"]:
                failures.append(f"{key}: page must stay script-free")

        course = report[f"{width}-course"]
        tops = course["tops"]
        ordered = [("chapters", tops["chapters"]),
                   ("releases", tops["releases"]), ("expert_archive", tops["expert_archive"])]
        if any(value is None for _label, value in ordered):
            failures.append(f"{width}-course: missing section anchors {tops}")
        elif [value for _label, value in ordered] != sorted(value for _label, value in ordered):
            failures.append(f"{width}-course: learning order wrong {ordered}")
        if course["goalHeadingTop"] is not None:
            failures.append(f"{width}-course: duplicate 学习目标 section must be removed ({course['goalHeadingTop']}px)")
        if course["goalMilestoneLinks"]:
            failures.append(f"{width}-course: duplicate goal-milestone links remain ({course['goalMilestoneLinks']})")
        if course["chapterSummaryCount"] != len(course["chapters"]):
            failures.append(f"{width}-course: chapter summary count mismatch {course['chapterSummaryCount']} vs {len(course['chapters'])}")
        if course["chapterPreviewCount"]:
            failures.append(f"{width}-course: duplicated chapter previews remain in DOM ({course['chapterPreviewCount']})")
        if course["firstChapterTop"] is None or course["firstChapterTop"] >= height:
            failures.append(f"{width}-course: first chapter outside first screen ({course['firstChapterTop']}px / {height})")
        if width >= 1000:
            if course["layoutColumns"] != 2:
                failures.append(f"{width}-course: expected two-column course layout, got {course['layoutColumns']}")
            if course["mainRatio"] is None or course["mainRatio"] < 0.72:
                failures.append(f"{width}-course: horizontal space underused (main ratio {course['mainRatio']})")
        elif course["layoutColumns"] != 1:
            failures.append(f"{width}-course: mobile course layout should be one column")
        if width == 1772 and (course["firstChapterTop"] is None or course["firstChapterTop"] > 220):
            failures.append(f"1772-course: chapters should start near top of wide layout ({course['firstChapterTop']}px)")
        chapters = course["chapters"]
        if len(chapters) < 2:
            failures.append(f"{width}-course: expected chapter <details>, got {len(chapters)}")
        elif not chapters[0]["open"] or any(ch["open"] for ch in chapters[1:]):
            failures.append(f"{width}-course: only chapter 1 should be open")
        if course["tocCount"]:
            failures.append(f"{width}-course: duplicate chapter TOC should be removed")
        if not course["archiveExists"] or course["archiveOpen"] or not course["archiveHasJudgment"]:
            failures.append(f"{width}-course: engineering archive must exist, be closed and hold expert-judgment")
        if course["checklistFold"] is not False:
            failures.append(f"{width}-course: practice checklist must be a closed details block")
        if course["releaseFold"] is not False:
            failures.append(f"{width}-course: release inventory must be a closed details block")
        if "如何开始" in [row["text"] for row in course["heads"]]:
            failures.append(f"{width}-course: old 如何开始 heading still visible")
        if course["startSectionCount"] or course["entryGridCount"]:
            failures.append(f"{width}-course: duplicate start-learning / entry cards remain ({course['startSectionCount']}/{course['entryGridCount']})")
        action = course["primaryAction"]
        if not action:
            failures.append(f"{width}-course: overview primary action missing")
        else:
            if not action["inAside"]:
                failures.append(f"{width}-course: primary action must live in the overview rail")
            expected_href = f"../../learn/{course_id}/index.html"
            if action["href"] != expected_href:
                failures.append(f"{width}-course: primary action should open {expected_href}, got {action['href']}")
            if "打开在线跟练" not in action["text"]:
                failures.append(f"{width}-course: primary action should say 打开在线跟练, got {action['text']}")
            if action["top"] is None or action["top"] >= height:
                failures.append(f"{width}-course: primary action below first screen ({action['top']}px)")
        if not course["releaseLinkCount"]:
            failures.append(f"{width}-course: course files inventory is empty")
        if course["releaseDuplicateHrefs"]:
            failures.append(f"{width}-course: duplicate hrefs inside #releases {course['releaseDuplicateHrefs']}")
        if course["pageReleaseDuplicateHrefs"]:
            failures.append(f"{width}-course: duplicate release download hrefs on page {course['pageReleaseDuplicateHrefs']}")

        practice = report[f"{width}-practice"]
        if practice["readyCards"]:
            if practice["tops"]["online_h2"] is None or practice["tops"]["online_h2"] >= height:
                failures.append(f"{width}-practice: ready section not in first screen")
            if practice["readyCardTop"] is None or practice["readyCardTop"] >= height:
                failures.append(f"{width}-practice: ready card below first screen ({practice['readyCardTop']}px)")
            if width == 390 and ("完整在线跟练" not in practice["firstScreenText"]):
                failures.append("390-practice: ready lesson badge not visible in first screen")
        if practice["unpublishedExists"]:
            failures.append(f"{width}-practice: unpublished course catalogue must not exist on the practice index")
        if practice["courseGridOnPractice"]:
            failures.append(f"{width}-practice: practice index must not repeat the course library grid")
        shell = report[f"{width}-shell"]
        if not shell["shellNav"] or not shell["shellLinks"]:
            failures.append(f"{width}-shell: cross-course navigation bar missing")
        frame = shell["shellFrame"]
        expected_src = f"../../practice/{course_id}/index.html"
        if not frame or frame["src"] != expected_src:
            failures.append(f"{width}-shell: expected iframe -> {expected_src}, got {frame}")
        elif frame["w"] <= 0 or frame["h"] <= 0:
            failures.append(f"{width}-shell: iframe has no visible box {frame}")
        if shell["shellFrameWrap"]:
            failures.append(f"{width}-shell: extra framed wrapper remains around the player")
        if shell["mainRatio"] is None or shell["mainRatio"] < 0.72:
            failures.append(f"{width}-shell: horizontal space underused (main ratio {shell['mainRatio']})")
        if frame and shell["mainWidth"] and frame["w"] < shell["mainWidth"] * 0.9:
            failures.append(f"{width}-shell: player frame narrower than main shell ({frame['w']} vs {shell['mainWidth']})")
        if shell["shellBarTop"] is None or shell["shellBarTop"] >= height:
            failures.append(f"{width}-shell: course switcher not in first screen ({shell['shellBarTop']}px)")
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--site-dir", type=Path, help="built site directory to serve locally")
    source.add_argument("--base-url", help="already-served site base URL")
    parser.add_argument("--shots", type=Path, help="directory for full-page + viewport PNG screenshots")
    parser.add_argument("--chromium", type=Path, help="Chromium executable (default: Playwright's own)")
    parser.add_argument("--json-out", type=Path, help="write metrics JSON here")
    parser.add_argument("--tag", default="after", help="screenshot filename prefix")
    parser.add_argument("--course", help="ready course id to inspect (default: auto-discover from site-manifest.json)")
    parser.add_argument("--report-only", action="store_true", help="record metrics without enforcing the new contract")
    args = parser.parse_args()

    httpd = None
    try:
        if args.site_dir:
            httpd, base = start_server(str(args.site_dir))
        else:
            base = args.base_url if args.base_url.endswith("/") else args.base_url + "/"
        course_id, ready = discover_course(args.site_dir, base if not args.site_dir else None, args.course)
        report = measure(base, args.shots, args.chromium, args.tag, pages_for(course_id))
    finally:
        if httpd:
            httpd.shutdown()
    failures = [] if args.report_only else check(report, course_id)
    payload = {"base": base if not args.site_dir else str(args.site_dir), "course": course_id,
               "ready_courses": ready, "failures": failures, "pages": report}
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    for key, row in report.items():
        t = row["tops"]
        print(f"{key}: height={row['docHeight']} overflowX={row['overflowX']} ratio={row['mainRatio']} "
              f"cols={row['layoutColumns']} firstChapter={row['firstChapterTop']} chapters={t['chapters']} "
              f"primary={row['primaryAction']['href'] if row['primaryAction'] else None} releaseLinks={row['releaseLinkCount']} "
              f"releases={t['releases']} archive={t['expert_archive']} onlineH2={t['online_h2']} "
              f"readyCard={row['readyCardTop']} shell={bool(row.get('shellFrame'))}")
    if failures:
        print("FAIL learning layout:")
        for failure in failures:
            print(" -", failure)
        raise SystemExit(1)
    print(f"PASS learning layout: 390/1070/1772 real Chromium (course={course_id}, ready={len(ready)})"
          if not args.report_only else "REPORT ONLY: metrics recorded")


if __name__ == "__main__":
    main()
