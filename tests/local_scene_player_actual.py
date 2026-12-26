"""Exercise actual archived films in the generated online scene UI (optional Playwright).

Build with site_build.py --no-releases; for --full-site also stage verified
public Releases via arachne_release_index.py first. No network in the browser.
"""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

p = argparse.ArgumentParser()
p.add_argument("--chrome", required=True)
p.add_argument("--short-site", type=Path, required=True)
p.add_argument("--full-site", type=Path, required=True)
p.add_argument("--out", type=Path, required=True)
a = p.parse_args()
a.out.mkdir(parents=True, exist_ok=True)
proof = []


def common(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
    assert page.locator("#video").evaluate("(v)=>getComputedStyle(v).objectFit==='contain'")
    primary = json.loads((Path(__file__).resolve().parents[1] / "engine/themes/studio.json").read_text())["colors"]["primary"]
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--primary').trim()") == primary


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=a.chrome, args=["--no-sandbox"])
    for scene, target, route in (("n19", 642, True), ("n20", 1, True), ("n21", 1, False)):
        for width in (390, 1280):
            page = browser.new_page(viewport={"width": width, "height": 900})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto((a.short_site / f"docs/media/arachne/{scene}/view.html").resolve().as_uri())
            page.wait_for_function('!document.querySelector("#sceneChapter").disabled')
            page.wait_for_function('document.querySelector("video").readyState>=1')
            video = page.locator("#video")
            assert video.evaluate("(v)=>v.videoHeight>v.videoWidth")
            page.locator("#sceneChapter").select_option("1")
            page.wait_for_function('document.querySelector("#stageName").textContent.startsWith("2/")')
            assert page.locator("#semanticContent").inner_text().strip()
            assert page.locator("#detailPanel").evaluate("(e)=>e.open")
            page.locator("#l").click()
            page.wait_for_function('document.querySelector("video").videoWidth>document.querySelector("video").videoHeight')
            page.wait_for_function('!document.querySelector("#l").disabled')
            assert page.locator("#sceneChapter").input_value() == "1"
            common(page)
            assert not errors, errors
            if scene == "n19":
                page.screenshot(path=str(a.out / f"n19-short-{width}.png"), full_page=True)
            proof.append({"scene": scene, "width": width, "kind": "short", "chapter": 2,
                          "formatSwitch": True, "parametersVisible": True, "errors": errors[:]})
            page.goto((a.full_site / f"arachne/full/{scene}.html").resolve().as_uri())
            page.wait_for_function('!document.querySelector("#go").disabled', timeout=15000)
            page.locator("#stepInput").fill(str(target))
            page.locator("#go").click()
            page.wait_for_function(f'document.querySelector("#counter").textContent.startsWith("{target}/")')
            page.wait_for_function('!document.querySelector("video").seeking && document.querySelector("video").readyState>=2')
            assert abs(video.evaluate("(v)=>v.currentTime") - (target - .5)) < .04
            assert page.locator(".semantic-dimension").count() == 1
            assert page.locator(".semantic-route").count() == int(route)
            if route:
                assert "未实测" in page.locator(".semantic-route").inner_text()
                assert page.locator(".semantic-route kbd").inner_text() == "Shift+A"
            assert "GUI 未核验" in page.locator("#evidence").inner_text()
            common(page)
            assert not errors, errors
            if scene == "n19":
                page.screenshot(path=str(a.out / f"n19-full-{width}.png"), full_page=True)
            proof.append({"scene": scene, "width": width, "kind": "full", "step": target,
                          "scopedRoute": route, "duration": video.evaluate("(v)=>v.duration"),
                          "dimension": page.locator(".semantic-dimension").inner_text(),
                          "notGuiVerified": True, "errors": errors[:]})
            page.close()
    browser.close()
(a.out / "receipt.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n")
print(f"{len(proof)} scene/viewport/media checks passed")
