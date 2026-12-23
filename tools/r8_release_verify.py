#!/usr/bin/env python3
"""R8 release acceptance: verify deployed Pages assets + no-click online playback.

Stages covered (pair with docs/R8-PLAYER-RELIABILITY.md):
  3) Deployment: player fingerprint, lesson.data.js + chunk SHA-256 match the
     local deterministic build, every referenced asset answers HTTP 200.
  4) Online UX: open a fresh browser, play from 0 without touching step buttons
     until step 29, pause, screenshot the 3D canvas and compare it against an
     offline baseline rendered at the same exact frame.

Usage:
  python3 tools/r8_release_verify.py \
      --base https://eghrhegpe.github.io/Blender-Ai-Motion-Studio \
      --site /tmp/r8/site \
      --out docs/media/evidence/r8-release-verify.json \
      --shots docs/media/evidence/r8-release-verify
"""
import argparse
import asyncio
import hashlib
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
from site_browser_common import start_range_server  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

CHROMIUM = "/usr/local/bin/chromium"
COURSES = ["mug", "tshirt-d", "chair"]


def fetch(url, tries=8, timeout=25):
    last = ""
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "r8-release-verify"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except Exception as exc:
            last = f"{type(exc).__name__}: {exc}"
            time.sleep(min(1.0 + k * 0.8, 5.0))
    raise AssertionError(f"fetch failed {url}: {last}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify_assets(base, site):
    fixture = json.loads((site / "r8-fixture.json").read_text(encoding="utf-8"))["courses"]
    report = {"courses": {}, "ok": True}
    for cid in COURSES:
        local = fixture[cid]
        entry = {"expected_fingerprint": local["fingerprint"], "policy_id": local["policy_id"]}
        status, html, _ = fetch(f"{base}/practice/{cid}/index.html")
        text = html.decode("utf-8", "replace")
        fps = re.findall(r"_viewer/([0-9a-f]+)/player\.js", text)
        entry["index_status"] = status
        entry["fingerprint"] = fps[0] if fps else None
        assert entry["fingerprint"] == local["fingerprint"], (
            f"{cid}: deployed player fingerprint {entry['fingerprint']} != {local['fingerprint']}")
        pstatus, _pjs, _ = fetch(f"{base}/_viewer/{local['fingerprint']}/player.js")
        entry["player_status"] = pstatus
        assert pstatus == 200
        dstatus, data, _ = fetch(f"{base}/practice/{cid}/lesson.data.js")
        entry["lesson_data_status"] = dstatus
        local_data = (site / "practice" / cid / "lesson.data.js").read_bytes()
        entry["lesson_data_sha256"] = sha(data)
        entry["lesson_data_match"] = sha(data) == sha(local_data)
        assert entry["lesson_data_match"], f"{cid}: deployed lesson.data.js differs from local build"
        payload = json.loads(data.decode("utf-8").split("=", 1)[1].rstrip().rstrip(";"))
        assert payload["schema"] == 2 and payload["chunk_policy"]["id"] == local["policy_id"], cid
        chunks = payload["chunks"]
        checked = 0
        for c in chunks:
            if c.get("embedded"):
                continue
            rel = c["file"]
            url = f"{base}/practice/{cid}/{rel}"
            st, body, _ = fetch(url)
            local_chunk = (site / "practice" / cid / rel).read_bytes()
            match = sha(body) == sha(local_chunk)
            assert st == 200 and match, f"{cid} chunk {c['index']} status={st} sha_match={match}"
            checked += 1
        entry["chunks_checked"] = checked
        entry["chunks_total"] = len(chunks)
        report["courses"][cid] = entry
    return report


async def capture_canvas(page, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    await page.locator("#model").screenshot(path=str(path))


def image_diff(a, b):
    from PIL import Image, ImageChops, ImageStat
    ia = Image.open(a).convert("RGB")
    ib = Image.open(b).convert("RGB")
    if ia.size != ib.size:
        ib = ib.resize(ia.size)
    diff = ImageChops.difference(ia, ib)
    stat = ImageStat.Stat(diff)
    mean = sum(stat.mean) / 3.0
    changed = sum(1 for px in diff.getdata() if max(px) > 24)
    return {"mean_abs_diff": round(mean, 3), "changed_pixel_ratio": round(changed / (ia.size[0] * ia.size[1]), 5),
            "size": ia.size}


async def run_online(args, site, fixture):
    shots = Path(args.shots) if args.shots else None
    report = {"ok": True}
    httpd, local_base = start_range_server(site)
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(executable_path=CHROMIUM,
                                              args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"])
            ctx = await browser.new_context(viewport={"width": 1570, "height": 826})
            page = await ctx.new_page()
            errors, chunk_resp = [], []

            def on_resp(r):
                if "/chunks/" in r.url:
                    chunk_resp.append({"url": r.url, "status": r.status})

            page.on("pageerror", lambda e: errors.append(str(e)[:300]))
            page.on("response", on_resp)
            url = f"{args.base}/practice/mug/index.html"
            last = None
            for attempt in range(5):
                try:
                    resp = await page.goto(url, wait_until="load", timeout=45000)
                    if resp and resp.status == 200 and await page.locator("#jump").count():
                        last = None
                        break
                    last = f"status={resp.status if resp else None}"
                except Exception as exc:
                    last = str(exc)
                await page.wait_for_timeout(1200)
            if last:
                raise AssertionError(f"online page load failed: {last}")
            await page.wait_for_timeout(500)
            # No clicking any step button/navigation: start playback from 0 and
            # let the playhead continuously reach step 29.
            await page.evaluate("()=>{const v=document.querySelector('video');v.currentTime=0;v.playbackRate=6;v.play().catch(()=>{})}")
            await page.wait_for_function(
                "()=>{const p=document.querySelector('#progress')?.textContent||'';"
                "const l=document.querySelector('#stateLabel')?.textContent||'';"
                "const w=document.querySelector('#chunkWait');"
                "return p==='29 / 55'&&l==='同步 3D'&&!(w&&w.style.display!=='none')}",
                timeout=60000)
            await page.evaluate("()=>document.querySelector('video').pause()")
            await page.wait_for_timeout(250)
            st = await page.evaluate("()=>{const v=document.querySelector('video');const d=window.__MOTION_CHUNK_DIAG__?.();"
                                     "return {t:v.currentTime,paused:v.paused,frame:+document.querySelector('#model').dataset.frame,"
                                     "progress:document.querySelector('#progress').textContent,stateLabel:document.querySelector('#stateLabel').textContent,"
                                     "obj:document.querySelector('#object').textContent,"
                                     "wait:(()=>{const w=document.querySelector('#chunkWait');return !!w&&w.style.display!=='none'})(),"
                                     "diag:d?{loaded:d.loaded,stats:d.stats,policy:d.policy.id}:null}}")
            assert st["progress"] == "29 / 55" and st["stateLabel"] == "同步 3D" and not st["wait"], st
            assert st["obj"].find("操作区域") >= 0 or st["obj"].find("马克杯") >= 0, st
            target_frame = st["frame"]
            online_canvas = shots / "online-mug-step29-canvas.png" if shots else Path("/tmp/r8-online-canvas.png")
            online_full = shots / "online-mug-step29-full.png" if shots else Path("/tmp/r8-online-full.png")
            await capture_canvas(page, online_canvas)
            await page.screenshot(path=str(online_full), full_page=True)
            checked_chunks = len(chunk_resp)
            bad_chunks = [c for c in chunk_resp if c["status"] != 200]
            assert not errors, errors
            assert not bad_chunks, bad_chunks[:3]
            await ctx.close()

            # Offline baseline at the exact same frame.
            octx = await browser.new_context(viewport={"width": 1570, "height": 826})
            opage = await octx.new_page()
            oerrors = []
            opage.on("pageerror", lambda e: oerrors.append(str(e)[:200]))
            await opage.goto(local_base + "practice/mug/index.html", wait_until="load", timeout=30000)
            await opage.wait_for_timeout(400)
            fps = 30
            await opage.evaluate("(t)=>{const v=document.querySelector('video');v.pause();v.currentTime=t}",
                                 (target_frame + 0.2) / fps)
            await opage.wait_for_function(
                "()=>document.querySelector('#model').dataset.frame==%d" % target_frame, timeout=15000)
            await opage.wait_for_timeout(250)
            ost = await opage.evaluate("()=>{const v=document.querySelector('video');return {frame:+document.querySelector('#model').dataset.frame,"
                                       "progress:document.querySelector('#progress').textContent,"
                                       "stateLabel:document.querySelector('#stateLabel').textContent,"
                                       "obj:document.querySelector('#object').textContent}}")
            offline_canvas = shots / "offline-mug-step29-canvas.png" if shots else Path("/tmp/r8-offline-canvas.png")
            offline_full = shots / "offline-mug-step29-full.png" if shots else Path("/tmp/r8-offline-full.png")
            await capture_canvas(opage, offline_canvas)
            await opage.screenshot(path=str(offline_full), full_page=True)
            await octx.close()
            await browser.close()
            assert not oerrors, oerrors
            d = image_diff(online_canvas, offline_canvas)
            assert d["mean_abs_diff"] < 2.5 and d["changed_pixel_ratio"] < 0.02, d
            report.update({
                "online": {"target_frame": target_frame, "state": st,
                           "chunk_requests": checked_chunks, "chunk_http_bad": len(bad_chunks),
                           "page_errors": errors},
                "offline_baseline": {"state": ost, "screenshot": str(offline_canvas)},
                "screenshot_diff": d,
                "screenshots": {"online_canvas": str(online_canvas), "online_full": str(online_full),
                                "offline_canvas": str(offline_canvas), "offline_full": str(offline_full)},
            })
    finally:
        httpd.shutdown()
    return report


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--site", default="/tmp/r8/site")
    ap.add_argument("--out", required=True)
    ap.add_argument("--shots", default="")
    args = ap.parse_args()
    site = Path(args.site).resolve()
    fixture = json.loads((site / "r8-fixture.json").read_text(encoding="utf-8"))["courses"]
    evidence = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "base": args.base,
                "stage3_deploy": verify_assets(args.base, site)}
    print("stage3 deploy OK:", {k: (v["fingerprint"], v["chunks_checked"]) for k, v in evidence["stage3_deploy"]["courses"].items()})
    evidence["stage4_online_ux"] = await run_online(args, site, fixture)
    print("stage4 online UX OK:", evidence["stage4_online_ux"]["screenshot_diff"])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("evidence ->", out)


if __name__ == "__main__":
    asyncio.run(main())