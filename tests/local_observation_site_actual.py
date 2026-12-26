"""Real source-bound scene summary mode, mobile/desktop and original step seek."""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

p=argparse.ArgumentParser()
p.add_argument("--site",required=True,type=Path);p.add_argument("--chrome",required=True);p.add_argument("--out",required=True,type=Path)
a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
proof=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=a.chrome,args=["--no-sandbox"])
    for scene in ("n19","n20","n21"):
        for width in (390,1280):
            page=browser.new_page(viewport={"width":width,"height":900})
            errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto((a.site/f"arachne/full/{scene}.html").resolve().as_uri()+"#layout-observation")
            page.wait_for_function('document.querySelector("#layout-observation")&&!document.querySelector("#layout-observation").hidden')
            page.wait_for_function('document.querySelector("#observationVideo").readyState>=1&&!document.querySelector("#observationJump").disabled',timeout=20000)
            data=page.evaluate("ARACHNE_FULL.observation")
            video=page.locator("#observationVideo")
            assert abs(video.evaluate("(v)=>v.duration")-data["durationSeconds"])<.043
            assert page.locator("#fullWorkspace").is_hidden()
            sample=next(q for q in data["samples"] if q["kind"]=="growth-checkpoint")
            t=(sample["startFrame"]+0.5)/24
            video.evaluate("(v,t)=>{v.currentTime=t}",t)
            page.wait_for_function(f'document.querySelector("#observationState").textContent.includes("第 {sample["step"]} 步")')
            page.wait_for_function('!document.querySelector("#observationVideo").seeking')
            assert page.locator("#observationCoverage").inner_text()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            if scene=="n20":page.screenshot(path=str(a.out/f"observation-{width}.png"),full_page=True)
            page.locator("#observationJump").click()
            page.wait_for_function(f'document.querySelector("#counter").textContent.startsWith("{sample["step"]}/")')
            page.wait_for_function('!document.querySelector("#video").seeking')
            assert abs(page.locator("#video").evaluate("(v)=>v.currentTime")-(sample["step"]-.5))<.04
            assert page.locator("#layout-observation").is_hidden()
            assert page.locator("#fullWorkspace").is_visible()
            assert not errors,errors
            proof.append(dict(scene=scene,width=width,duration=data["durationSeconds"],sampledStep=sample["step"],sourceSeek=True,errors=errors))
            page.close()
    browser.close()
(a.out/"receipt.json").write_text(json.dumps(proof,ensure_ascii=False,indent=2)+"\n")
print(f"{len(proof)} actual browser checks passed")
