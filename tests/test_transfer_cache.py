# test-suite: manual
"""Exercise same-key geometry replacement in the real embedded transfer UI."""
from html import escape
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import launch_browser

engine = ROOT / "engine"
def source(name):
    return (engine / name).read_text(encoding="utf-8")


def test_transfer_cache(browser, folder):
    square = [[[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]],
              [[0,1],[1,2],[2,3],[3,0]], [[0,1,2,0],[0,2,3,0]]]
    larger = [[[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0],[0,2,0]],
              [[0,1],[1,2],[2,4],[4,3],[3,0]], [[0,1,2,0],[0,2,3,0],[2,4,3,1]]]
    bank = [dict(mesh=larger, model="第二个模型", title="五边形", elevation=[25,25], edges=[1,2,3,4]),
            dict(mesh=square, model="第一个模型", title="方形", elevation=[25,25], edges=[0,1,2,3])]
    body = (source("transfer.html").replace("@CSS@", source("viewer.css"))
            .replace("@BANK@", json.dumps(bank))
            .replace("@VIEWER@", source("assist.js")+"\n"+source("viewer.js")))
    path = folder/"迁移 缓存.html"
    path.write_text(f'<meta charset="utf-8"><iframe title="迁移" srcdoc="{escape(body)}"'
                    ' style="width:1100px;height:740px"></iframe>', encoding="utf-8")
    page = browser.new_page(viewport={"width":1200,"height":800})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.add_init_script("Math.random=()=>.75")
    page.goto(path.as_uri())
    frame=page.frame_locator("iframe").locator("#challenge")
    assert frame.inner_text()=="方形"
    child=page.frames[-1]
    assert child.evaluate("viewport.stats.builds")>0
    child.evaluate("exercise.edges.forEach((_,j)=>answerEdge(j))")
    child.wait_for_function("exercise.q.title==='五边形'")
    assert not errors, errors
    assert child.evaluate("viewport.stats.uploads")>=2
    child.evaluate("exercise.edges.forEach((_,j)=>answerEdge(j))")
    child.wait_for_function("results.length===2")
    child.evaluate("Math.random=()=>.65")
    child.click("#again")
    assert child.evaluate("results.length===0 && exercise.yaw===.65*360")
    assert child.evaluate("viewport.stats.uploads")>=3
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with TemporaryDirectory(prefix="motion-transfer-") as tmp, sync_playwright() as p:
        browser = launch_browser(p)
        test_transfer_cache(browser, Path(tmp))
        browser.close()
    print("Transfer viewer reloads model and orientation without stale buffers")
