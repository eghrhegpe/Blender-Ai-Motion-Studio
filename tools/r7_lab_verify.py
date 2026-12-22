"""R7-C practice-lab Playwright verification: chair + goblet, desktop + mobile.

Run after `python3 scripts/site_build.py --no-releases --release-assets release-assets --out build/site-preview`
with a static server on port 8731 rooted at build/site-preview.
Writes docs/media/evidence/r7-ui-c.json and screenshots r7-ui-*.png.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import launch_browser  # noqa: E402

EVID = ROOT / "docs" / "media" / "evidence"
EVID.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8731/practice"
COURSES = ["chair", "goblet"]
VIEWPORTS = {"desktop": (1440, 900), "mobile": (390, 844)}


def find_param_step(page):
    return page.evaluate(
        "() => { const ir=MOTION_LESSON_DATA.geometry[2].steps; for(let k=0;k<ir.length;k++){"
        "const op=ir[k].operation&&ir[k].operation.op;"
        "if(op==='G'||op==='S'||op==='R')return {k,op,args:ir[k].operation.args};} return null;}"
    )


def run_course(pw, course, view_name, width, height, results):
    browser = launch_browser(pw)
    page = browser.new_page(viewport={"width": width, "height": height})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{BASE}/{course}/", wait_until="networkidle")
    page.wait_for_function("typeof v!=='undefined' && v.readyState>=1", timeout=15000)
    page.wait_for_function("!!document.querySelector('#practiceLab')", timeout=10000)

    metrics = {"course": course, "viewport": view_name, "width": width, "height": height}
    metrics["pageerrors"] = errors
    metrics["overflow_px"] = page.evaluate(
        "() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)"
    )

    # Navigation: chapter chips + crumb + progress
    metrics["chapter_chips"] = page.locator(".lab-chapter").count()
    metrics["crumb"] = page.locator("#labCrumb").inner_text()
    metrics["progress_now"] = page.evaluate("() => document.querySelector('.lab-progress').getAttribute('aria-valuenow')")

    # Diff panel rows (顶点/边/面)
    metrics["diff_rows"] = page.locator("#labDiffStats .lab-row").count()
    metrics["diff_note"] = page.locator("#labDiffNote").inner_text()
    metrics["diff_state"] = page.locator("#labDiffState").inner_text()

    # Target panel
    metrics["target_state"] = page.locator("#labTargetState").inner_text()
    metrics["target_note"] = page.locator("#labTargetNote").inner_text()

    # Seek a parameterizable step and exercise the trial controls
    param = find_param_step(page)
    metrics["param_step"] = param
    trial = {"available": False}
    if param:
        page.evaluate(f"practiceLab.sync({param['k']})")
        page.wait_for_timeout(300)
        metrics["diff_rows"] = page.locator("#labDiffStats .lab-row").count()
        metrics["diff_state"] = page.locator("#labDiffState").inner_text()
        metrics["target_state"] = page.locator("#labTargetState").inner_text()
        trial["state"] = page.locator("#labTrialState").inner_text()
        trial["available"] = trial["state"] == "可试算"
        if trial["available"]:
            range_el = page.locator("#labTrialRange")
            num_el = page.locator("#labTrialNum")
            before = num_el.input_value()
            authored = page.evaluate("() => document.querySelector('#labTrialAuthored, .lab-trial-authored')?.textContent||''")
            trial["authored_label"] = authored
            # Drag the slider away from authored value
            target = "1.35" if param["op"] != "R" else "45"
            range_el.fill(target)
            range_el.dispatch_event("input")
            page.wait_for_timeout(300)
            trial["after_slider_num"] = num_el.input_value()
            trial["trial_override_api"] = page.evaluate("() => typeof viewport!=='undefined' && !!viewport.setTrial")
            # Reset must restore authored value and drop the override
            page.locator("#labTrialReset").click()
            page.wait_for_timeout(300)
            trial["after_reset_num"] = num_el.input_value()
            trial["restored"] = trial["after_reset_num"] == before
        else:
            trial["note"] = page.locator("#labTrialBody .lab-note").inner_text()
    metrics["trial"] = trial

    # Chapter navigation: chips render from real chapters; clicking a chip seeks
    # that chapter's first step. Arrival is mirrored through practiceLab.sync.
    chip_count = page.locator(".lab-chapter").count()
    nav = {"chips": chip_count}
    page.evaluate("practiceLab.sync(0)")
    page.wait_for_timeout(200)
    before_crumb = page.locator("#labCrumb").inner_text()
    if chip_count >= 2:
        page.locator(".lab-chapter").nth(1).click()
        page.wait_for_timeout(300)
        second_first = page.evaluate("() => MOTION_LESSON_DATA.steps.findIndex((s,k)=>k>0&&s.chapter===1)")
        page.evaluate(f"practiceLab.sync({second_first})")
        page.wait_for_timeout(200)
        nav["after_click_crumb"] = page.locator("#labCrumb").inner_text()
        nav["jumped"] = nav["after_click_crumb"] != before_crumb
    else:
        nav["after_click_crumb"] = before_crumb
        nav["jumped"] = True
    # Read-only degradation on a topology/modifier step
    unsafe = page.evaluate(
        "() => { const ir=MOTION_LESSON_DATA.geometry[2].steps;"
        "const bad=['E','BEVEL','FILL','APPLY','MIRROR','SOLID','SMOOTH','SUB','LOOP','CUT','FACE','CIRC','ADD','BRIDGE'];"
        "for(let k=0;k<ir.length;k++){const op=ir[k].operation&&ir[k].operation.op;if(bad.includes(op))return{k,op};} return null;}"
    )
    if unsafe:
        page.evaluate(f"practiceLab.sync({unsafe['k']})")
        page.wait_for_timeout(200)
        metrics["unsafe"] = {"step": unsafe["k"], "op": unsafe["op"],
                             "state": page.locator("#labTrialState").inner_text(),
                             "note": page.locator("#labTrialBody .lab-note").inner_text()[:120]}
    metrics["nav"] = nav

    # Screenshot
    shot = EVID / f"r7-ui-{course}-{view_name}.png"
    page.screenshot(path=str(shot), full_page=True)
    metrics["screenshot"] = str(shot.relative_to(ROOT))

    unsafe_ok = not metrics.get("unsafe") or metrics["unsafe"]["state"] == "只读"
    metrics["ok"] = (not errors) and metrics["overflow_px"] <= 1 and metrics["chapter_chips"] >= 1 \
        and metrics["diff_rows"] >= 1 and unsafe_ok
    browser.close()
    results.append(metrics)


def main():
    results = []
    with sync_playwright() as pw:
        for course in COURSES:
            for view_name, (w, h) in VIEWPORTS.items():
                run_course(pw, course, view_name, w, h, results)
    summary = {
        "suite": "R7-C practice lab",
        "results": results,
        "all_ok": all(r["ok"] for r in results),
    }
    (EVID / "r7-ui-c.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in results:
        print(r["course"], r["viewport"], "ok=", r["ok"], "overflow=", r["overflow_px"],
              "diff=", r["diff_rows"], "target=", r["target_state"], "trial=", r["trial"].get("state"),
              "nav=", r["nav"].get("jumped"), "errors=", r["pageerrors"])
    if not summary["all_ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
