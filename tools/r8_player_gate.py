#!/usr/bin/env python3
"""R8 player reliability gate: real Chromium playback + network fault injection.

Scenarios cover the R8 reliability contract (see docs/R8-PLAYER-RELIABILITY.md):
normal playback, random latency, 503->200 auto recovery, persistent offline
with explicit error + retry button, sustained offline degrading to "3D 未同步"
while the video keeps playing, permanently hanging request timeout,
out-of-order rapid navigation, rapid timeline scrubbing, paused prefetch
completion refresh, old cached player rejection of schema=2 data, corrupt
manifest rejection, corrupt/mismatched chunk rejection + retry, long continuous
playback memory budget, and a mobile viewport.

Usage:
  python3 tools/r8_player_gate.py --site /tmp/r8site \
      --out docs/media/evidence/r8-player-gate.json \
      --shots docs/media/evidence/r8-player-gate

The site can be built with tools/r8_site_fixture.py. Exit code is non-zero if
any scenario fails.
"""
import argparse
import asyncio
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
from site_browser_common import start_range_server  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

CHROMIUM = "/usr/local/bin/chromium"
CHUNK_RE = re.compile(r"-chunk-(\d+)\.js(?:\?|$)")


def chunk_index(url):
    m = CHUNK_RE.search(url)
    return int(m.group(1)) if m else None


async def _state(page):
    return await page.evaluate(
        """()=>{
        const v=document.querySelector('video');
        const q=s=>document.querySelector(s)?.textContent||'';
        const wait=document.querySelector('#chunkWait');
        const diag=window.__MOTION_CHUNK_DIAG__?window.__MOTION_CHUNK_DIAG__():null;
        const err=document.querySelector('#viewerError');
        return {
          t: v?+v.currentTime.toFixed(3):-1, paused:v?v.paused:true,
          frame:+((document.querySelector('#model')||{}).dataset||{}).frame,
          progress:q('#progress'), stateLabel:q('#stateLabel'), obj:q('#object'),
          help:q('#help'),
          waitVisible:!!wait&&wait.style.display!=='none',
          waitKind:wait&&wait.dataset?wait.dataset.kind||'':'',
          waitText:wait?wait.textContent.slice(0,90):'',
          errorVisible:!!err&&!err.hidden, errorText:err?err.textContent.slice(0,120):'',
          overflowX: document.documentElement.scrollWidth-document.documentElement.clientWidth,
          diag:diag?{loaded:diag.loaded,pending:diag.pending,waiting:diag.waiting,
            desiredStep:diag.desiredStep,stats:diag.stats,residentPieces:diag.residentPieces,
            residentFrames:diag.residentFrames,residentTrack:diag.residentTrack,
            policy:{strategy:diag.policy.strategy,id:diag.policy.id,timeout_ms:diag.policy.timeout_ms}}:null
        }}"""
    )


async def _wait(page, js, timeout=10000, label="", **kw):
    try:
        return await page.wait_for_function(js, timeout=timeout, **kw)
    except Exception as exc:
        raise AssertionError(f"timeout waiting for {label or js}: {exc}")


async def _load(page, url, label="", require_jump=True):
    last = ""
    for attempt in range(4):
        try:
            resp = await page.goto(url, wait_until="load", timeout=30000)
            if resp and resp.status == 200:
                if require_jump:
                    await page.wait_for_selector("#jump", state="attached", timeout=15000)
                await page.wait_for_timeout(350)
                return
            last = f"status {resp.status if resp else None}"
        except Exception as exc:  # transient local/Pages races
            last = str(exc)
        await page.wait_for_timeout(400)
    raise AssertionError(f"load {label or url} failed: {last}")


async def _install_monitor(page):
    await page.evaluate(
        """()=>{
        window.__r8violations=[];
        if(!window.__r8rvfcPatched&&HTMLVideoElement.prototype.requestVideoFrameCallback){
          const orig=HTMLVideoElement.prototype.requestVideoFrameCallback;
          HTMLVideoElement.prototype.requestVideoFrameCallback=function(cb){
            return orig.call(this,(now,meta)=>{
              const d=window.MOTION_LESSON_DATA;
              if(d){window.__r8vFrame=Math.floor(meta.mediaTime*d.geometry[2].fps+1e-5);}
              return cb(now,meta);
            });
          };
          window.__r8rvfcPatched=true;
        }
        window.__r8skipUntil=performance.now()+900;
        if(window.__r8monitor)clearInterval(window.__r8monitor);
        window.__r8monitor=setInterval(()=>{
          try{
            const v=document.querySelector('video');if(!v)return;
            const wait=document.querySelector('#chunkWait');
            const ws=!!wait&&wait.style.display!=='none';
            const lab=document.querySelector('#stateLabel')?.textContent||'';
            if(ws){window.__r8lastT=v.currentTime;window.__r8skipUntil=performance.now()+150;return;}
            if(lab==='等待几何'||lab==='几何加载失败')
              window.__r8violations.push({kind:'bad-label-without-overlay',label:lab});
            if(v.paused||v.seeking)return;
            if(typeof window.__r8lastT==='number'&&Math.abs(v.currentTime-window.__r8lastT)>0.45){
              window.__r8skipUntil=performance.now()+500;
            }
            window.__r8lastT=v.currentTime;
            if(performance.now()<(window.__r8skipUntil||0))return;
            const d=window.MOTION_LESSON_DATA;if(!d)return;
            const f=window.__r8vFrame;
            if(!Number.isFinite(f))return;
            const cf=+document.querySelector('#model').dataset.frame;
            if(!Number.isFinite(cf))return;
            // Compare the committed 3D frame against the video frame actually
            // presented by rVFC (not playback clock currentTime which may decode ahead).
            if(Math.abs(cf-f)>2)
              window.__r8violations.push({kind:'frame-mismatch',video:f,shown:cf,label:lab});
          }catch(e){}
        },35);
        }"""
    )


async def _violations(page):
    return await page.evaluate("()=>window.__r8violations||[]")


async def _new_page(browser, base, cid, viewport=None, mobile=False):
    kwargs = {"viewport": viewport or {"width": 1570, "height": 826}}
    if mobile:
        kwargs.update({"is_mobile": True, "has_touch": True, "device_scale_factor": 2,
                       "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"})
    ctx = await browser.new_context(**kwargs)
    page = await ctx.new_page()
    logs = {"chunk_requests": [], "chunk_responses": [], "pageerrors": [], "console_errors": []}
    page.on("request", lambda r: logs["chunk_requests"].append(r.url) if "/chunks/" in r.url else None)
    page.on("response", lambda r: logs["chunk_responses"].append({"url": r.url, "status": r.status})
            if "/chunks/" in r.url else None)
    page.on("pageerror", lambda e: logs["pageerrors"].append(str(e)[:300]))
    page.on("console", lambda m: logs["console_errors"].append(m.text[:200]) if m.type == "error" else None)
    return ctx, page, logs


async def _open(browser, base, cid, viewport=None, mobile=False, route=None):
    ctx, page, logs = await _new_page(browser, base, cid, viewport, mobile)
    if route:
        await page.route("**/chunks/*", route)
    await _load(page, f"{base}practice/{cid}/index.html", cid)
    await _install_monitor(page)
    return ctx, page, logs


def _record(results, name, fn):
    started = time.perf_counter()
    try:
        details = fn()
        results.append({"name": name, "passed": True, "ms": round((time.perf_counter() - started) * 1000, 1),
                        "details": details})
        print(f"PASS {name}")
    except Exception as exc:
        results.append({"name": name, "passed": False, "ms": round((time.perf_counter() - started) * 1000, 1),
                        "error": f"{type(exc).__name__}: {exc}"})
        print(f"FAIL {name}: {type(exc).__name__}: {exc}")


def _old_player_js():
    """Build player.js from commit c96703b (schema=1-only cached player) for the version test."""
    cached = Path("/tmp/r8/old_player_c96703b.js")
    if cached.is_file() and cached.stat().st_size > 10000:
        return cached.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="r8-old-player-") as tmp:
        tar = Path(tmp) / "engine.tar"
        with open(tar, "wb") as fh:
            proc = subprocess.run(["git", "archive", "c96703b", "engine"], cwd=ROOT, stdout=fh,
                                  stderr=subprocess.PIPE)
        if proc.returncode != 0:
            raise RuntimeError("git archive c96703b failed: " + proc.stderr.decode("utf-8", "ignore")[:200])
        subprocess.run(["tar", "-xf", str(tar), "-C", tmp], check=True)
        code = ("import sys,json; sys.path.insert(0,r'%s'); import viewer_split;"
                "print(viewer_split.player_assets()['js'])" % (Path(tmp) / "engine"))
        proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            raise RuntimeError("old player build failed: " + proc.stderr[-300:])
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_text(proc.stdout, encoding="utf-8")
        return proc.stdout


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--shots", default="")
    ap.add_argument("--only", default="", help="comma separated scenario filter")
    ap.add_argument("--skip-old-player", action="store_true")
    args = ap.parse_args()
    site = Path(args.site).resolve()
    fixture = json.loads((site / "r8-fixture.json").read_text(encoding="utf-8"))["courses"]
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    httpd, base = start_range_server(site)
    evidence = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "site": str(site), "fixture": {k: {kk: v[kk] for kk in
                ("strategy", "policy_id", "fingerprint", "steps", "chunks", "single", "base_bytes",
                 "chunk_bytes", "max_chunk_bytes")} for k, v in fixture.items()},
                "scenarios": [], "screenshots": []}
    results = evidence["scenarios"]
    want = {x.strip() for x in args.only.split(",") if x.strip()}

    def selected(name):
        return not want or name in want

    async def shot(page, name):
        if shots:
            path = shots / name
            await page.screenshot(path=str(path))
            evidence["screenshots"].append(str(path))

    def scenario(name):
        def deco(fn):
            async def run(browser):
                if not selected(name):
                    return
                t0 = time.perf_counter()
                try:
                    details = await fn(browser)
                    results.append({"name": name, "passed": True,
                                    "ms": round((time.perf_counter() - t0) * 1000, 1), "details": details})
                    print(f"PASS {name}")
                except Exception as exc:
                    results.append({"name": name, "passed": False,
                                    "ms": round((time.perf_counter() - t0) * 1000, 1),
                                    "error": f"{type(exc).__name__}: {exc}"})
                    print(f"FAIL {name}: {type(exc).__name__}: {exc}")
            run.__name__ = name
            return run
        return deco

    @scenario("normal_continuous")
    async def normal_continuous(browser):
        out = {}
        # mug: straight play from step 28 into step 29 (chunk 4)
        ctx, page, logs = await _open(browser, base, "mug")
        try:
            await page.evaluate("()=>{const v=document.querySelector('video');v.currentTime=81.4;v.play()}")
            await _wait(page, "()=>document.querySelector('video').currentTime>=84.4", 20000, "mug play to 84.4")
            await page.evaluate("()=>document.querySelector('video').pause()")
            await page.wait_for_timeout(250)
            st = await _state(page)
            vio = await _violations(page)
            assert not vio, f"frame mismatches: {vio[:3]}"
            assert st["progress"] == "29 / 55" and "操作区域" in st["obj"], st
            assert st["stateLabel"] == "同步 3D" and not st["waitVisible"], st
            assert 4 in st["diag"]["loaded"], st["diag"]["loaded"]
            assert logs["pageerrors"] == [], logs["pageerrors"]
            await shot(page, "01-normal-mug-step29.png")
            out["mug"] = {"state": {k: st[k] for k in ("t", "progress", "obj", "stateLabel")},
                          "loaded": st["diag"]["loaded"], "waits": st["diag"]["stats"]["waits"],
                          "wait_ms": st["diag"]["stats"]["wait_ms"]}
        finally:
            await ctx.close()
        # tshirt-d: straight play from step 8 start into loop-cut confirmation
        ctx, page, logs = await _open(browser, base, "tshirt-d")
        try:
            await page.evaluate("()=>{const v=document.querySelector('video');v.currentTime=21.5;v.play()}")
            await _wait(page, "()=>document.querySelector('video').currentTime>=26.2", 20000, "tshirt play to 26.2")
            await page.evaluate("()=>document.querySelector('video').pause()")
            await page.wait_for_timeout(250)
            st = await _state(page)
            vio = await _violations(page)
            assert not vio, f"frame mismatches: {vio[:3]}"
            assert st["progress"] == "08 / 49" and "操作区域" in st["obj"], st
            assert st["stateLabel"] == "同步 3D" and not st["waitVisible"], st
            assert logs["pageerrors"] == [], logs["pageerrors"]
            await shot(page, "02-normal-tshirt-step8.png")
            out["tshirt-d"] = {"state": {k: st[k] for k in ("t", "progress", "obj", "stateLabel")},
                               "loaded": st["diag"]["loaded"], "waits": st["diag"]["stats"]["waits"]}
        finally:
            await ctx.close()
        return out

    @scenario("random_latency_100_3000ms")
    async def random_latency(browser):
        rng = random.Random(8128)
        delays = {}
        async def route(r):
            i = chunk_index(r.request.url)
            if i is None:
                await r.continue_(); return
            if i not in delays:
                delays[i] = rng.randint(100, 3000)
            await asyncio.sleep(delays[i] / 1000.0)
            await r.continue_()
        ctx, page, logs = await _open(browser, base, "mug", route=route)
        try:
            await page.evaluate("()=>{const v=document.querySelector('video');v.currentTime=17.9;v.play()}")
            await _wait(page, "()=>document.querySelector('video').currentTime>=28.5", 45000, "delayed play")
            await page.evaluate("()=>document.querySelector('video').pause()")
            await page.wait_for_timeout(300)
            st = await _state(page)
            vio = await _violations(page)
            assert not vio, f"frame mismatches: {vio[:3]}"
            assert st["stateLabel"] == "同步 3D" and not st["waitVisible"], st
            assert st["diag"]["stats"]["errors"] == 0, st["diag"]["stats"]
            assert st["diag"]["stats"]["waits"] >= 1, st["diag"]["stats"]
            assert logs["pageerrors"] == [], logs["pageerrors"]
            await shot(page, "03-random-latency.png")
            return {"delays_ms": delays, "waits": st["diag"]["stats"]["waits"],
                    "wait_ms": st["diag"]["stats"]["wait_ms"],
                    "final": {k: st[k] for k in ("t", "progress", "obj", "stateLabel")}}
        finally:
            await ctx.close()

    @scenario("transient_503_then_200")
    async def transient_503(browser):
        seen = {"n": 0}
        async def route(r):
            i = chunk_index(r.request.url)
            if i == 4 and seen["n"] < 2:
                seen["n"] += 1
                await asyncio.sleep(0.15)
                await r.fulfill(status=503, content_type="text/plain", body="Service Unavailable")
                return
            await r.continue_()
        ctx, page, logs = await _open(browser, base, "mug", route=route)
        try:
            await page.evaluate("()=>{const v=document.querySelector('video');v.pause();v.currentTime=83.6}")
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return !!w&&w.style.display!=='none'&&w.dataset.kind==='error'}", 6000, "503 error overlay")
            st_err = await _state(page)
            assert "加载失败" in st_err["waitText"], st_err
            assert st_err["stateLabel"] == "几何加载失败", st_err["stateLabel"]
            assert st_err["paused"], "video must stay paused while geometry missing"
            assert st_err["diag"]["pending"] == [], st_err["diag"]["pending"]
            assert st_err["frame"] < 1000, f"3D frame advanced before geometry: {st_err['frame']}"
            await shot(page, "04-503-error-overlay.png")
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return (!w||w.style.display==='none')&&document.querySelector('#progress').textContent==='29 / 55'}", 12000, "503 recovery")
            st = await _state(page)
            assert st["stateLabel"] == "同步 3D" and "操作区域" in st["obj"], st
            assert 4 in st["diag"]["loaded"], st["diag"]["loaded"]
            assert st["diag"]["stats"]["errors"] >= 2 and st["diag"]["stats"]["retries"] >= 2, st["diag"]["stats"]
            assert len([q for q in logs["chunk_requests"] if chunk_index(q) == 4]) >= 3, logs["chunk_requests"]
            await shot(page, "05-503-recovered.png")
            return {"errors": st["diag"]["stats"]["errors"], "retries": st["diag"]["stats"]["retries"],
                    "final": {k: st[k] for k in ("t", "progress", "obj", "stateLabel")}}
        finally:
            await ctx.close()

    @scenario("persistent_offline_then_manual_retry")
    async def persistent_offline(browser):
        release = {"ok": False}
        async def route(r):
            if chunk_index(r.request.url) == 4 and not release["ok"]:
                await r.abort("failed")
                return
            await r.continue_()
        ctx, page, logs = await _open(browser, base, "mug", route=route)
        try:
            await page.evaluate("()=>{const v=document.querySelector('video');v.pause();v.currentTime=83.6}")
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return !!w&&w.style.display!=='none'&&w.dataset.kind==='error'&&/自动重试/.test(w.textContent)}", 8000, "offline error+retry info")
            await page.wait_for_timeout(500)
            st = await _state(page)
            assert st["stateLabel"] == "几何加载失败", st["stateLabel"]
            assert st["paused"] and st["frame"] < 1000, st
            assert st["diag"]["pending"] == [], st["diag"]["pending"]
            assert st["diag"]["stats"]["errors"] >= 1, st["diag"]["stats"]
            await shot(page, "06-offline-error-retry.png")
            release["ok"] = True
            await page.click("#chunkRetry")
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return (!w||w.style.display==='none')&&document.querySelector('#progress').textContent==='29 / 55'}", 6000, "manual retry recovery")
            st2 = await _state(page)
            assert st2["stateLabel"] == "同步 3D" and "操作区域" in st2["obj"], st2
            await shot(page, "07-offline-recovered.png")
            return {"errors_before": st["diag"]["stats"]["errors"], "errors_after": st2["diag"]["stats"]["errors"],
                    "final": {k: st2[k] for k in ("t", "progress", "obj", "stateLabel")}}
        finally:
            await ctx.close()

    @scenario("persistent_offline_keeps_video_running")
    async def offline_degrade(browser):
        release = {"ok": False}
        async def route(r):
            if chunk_index(r.request.url) == 4 and not release["ok"]:
                await r.abort("failed")
                return
            await r.continue_()
        ctx, page, logs = await _open(browser, base, "mug", route=route)
        try:
            # Watch from inside chunk 3 into chunk 4 with chunk 4 permanently
            # unavailable: after four failures playback continues on the last
            # verified frame instead of freezing the whole lesson.
            await page.evaluate("()=>{const v=document.querySelector('video');v.pause();v.currentTime=66.0}")
            await _wait(page, "()=>document.querySelector('#progress').textContent==='23 / 55'", 15000, "chunk 3 committed")
            frozen = "24 / 55"
            await page.evaluate("()=>document.querySelector('video').play()")
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return !!w&&w.style.display!=='none'&&w.dataset.kind==='degraded'}", 20000, "degraded overlay")
            await _wait(page, "()=>{const v=document.querySelector('video');return !v.paused&&v.currentTime>72.5}", 12000, "video past the chunk boundary while degraded")
            st = await _state(page)
            assert st["stateLabel"] == "3D 未同步", st["stateLabel"]
            assert st["progress"] == frozen, (st["progress"], frozen)
            assert st["frame"] < int(72.5 * 30), f"3D frame ran ahead while degraded: {st['frame']}"
            await shot(page, "06b-offline-degraded-video-running.png")
            release["ok"] = True
            await page.click("#chunkRetry")
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return (!w||w.style.display==='none')&&document.querySelector('#stateLabel').textContent==='同步 3D'}", 9000, "degraded recovery")
            st2 = await _state(page)
            assert st2["progress"] != frozen and st2["stateLabel"] == "同步 3D" and not st2["waitVisible"], st2
            await shot(page, "06c-offline-degraded-recovered.png")
            return {"frozen_progress": frozen, "video_s_while_degraded": st["t"],
                    "shown_frame_while_degraded": st["frame"],
                    "final": {k: st2[k] for k in ("t", "progress", "obj", "stateLabel")}}
        finally:
            await ctx.close()

    @scenario("hanging_request_timeout")
    async def hanging_timeout(browser):
        hang = {"first": True, "requests": 0}
        async def route(r):
            if chunk_index(r.request.url) == 4:
                hang["requests"] += 1
                if hang["first"]:
                    hang["first"] = False
                    await asyncio.sleep(3600)  # never resolves during the test
                await r.continue_()
                return
            await r.continue_()
        ctx, page, logs = await _open(browser, base, "mug", route=route)
        try:
            await page.evaluate("()=>{const v=document.querySelector('video');v.pause();v.currentTime=83.6}")
            await _wait(page, "()=>{const d=window.__MOTION_CHUNK_DIAG__;return !!d&&d().stats.timeouts>=1}", 13000, "timeout fired")
            st_to = await _state(page)
            assert st_to["diag"]["pending"] == [], f"pending not released: {st_to['diag']['pending']}"
            assert "超时" in st_to["waitText"], st_to["waitText"]
            assert st_to["stateLabel"] == "几何加载失败" and st_to["paused"], st_to
            await shot(page, "08-timeout-error.png")
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return (!w||w.style.display==='none')&&document.querySelector('#progress').textContent==='29 / 55'}", 12000, "timeout retry recovery")
            st = await _state(page)
            assert st["stateLabel"] == "同步 3D" and "操作区域" in st["obj"], st
            assert st["diag"]["stats"]["retries"] >= 1 and hang["requests"] >= 2, (st["diag"]["stats"], hang)
            return {"timeouts": st["diag"]["stats"]["timeouts"], "requests": hang["requests"],
                    "retries": st["diag"]["stats"]["retries"]}
        finally:
            await ctx.close()

    @scenario("out_of_order_rapid_navigation")
    async def out_of_order_nav(browser):
        gate3 = asyncio.Event()
        async def route(r):
            if chunk_index(r.request.url) == 3:
                await gate3.wait()
            await r.continue_()
        ctx, page, logs = await _open(browser, base, "mug", route=route)
        try:
            # click step 19 (chunk 3, slow) then immediately step 7 (chunk 1, fast)
            await page.select_option("#jump", "18")
            # Wait until the slow chunk 3 request is actually in flight, then
            # immediately navigate away to fast step 7 (chunk 1).
            await _wait(page, "()=>{const d=window.__MOTION_CHUNK_DIAG__;return !!d&&d().pending.includes(3)}", 5000, "slow chunk 3 request in flight")
            await page.select_option("#jump", "6")
            await _wait(page, "()=>document.querySelector('#progress').textContent==='07 / 55'", 4000, "fast step 7 commit")
            await page.evaluate("()=>document.querySelector('video').pause()")
            await page.wait_for_timeout(200)
            st_fast = await _state(page)
            assert st_fast["paused"] and not st_fast["waitVisible"] and st_fast["stateLabel"] == "同步 3D", st_fast
            t_fast = st_fast["t"]
            gate3.set()
            await _wait(page, "()=>window.__MOTION_CHUNK_DIAG__().loaded.includes(3)", 6000, "slow chunk 3 arrives")
            await page.wait_for_timeout(500)
            st = await _state(page)
            assert st["progress"] == "07 / 55", f"stale request overrode navigation: {st}"
            assert abs(st["t"] - t_fast) < 2.0, (t_fast, st["t"])
            assert st["frame"] == st_fast["frame"], (st_fast["frame"], st["frame"])
            assert not st["waitVisible"] and st["stateLabel"] == "同步 3D", st
            assert (await _violations(page)) == []
            await shot(page, "09-rapid-nav-stable.png")
            return {"progress": st["progress"], "t_fast": t_fast, "t_after_slow": st["t"]}
        finally:
            await ctx.close()

    @scenario("rapid_scrub_last_operation_wins")
    async def rapid_scrub(browser):
        ctx, page, logs = await _open(browser, base, "mug")
        try:
            times = await page.evaluate(
                "()=>[18,82,36,50,83.6,20,99,45,28].map((sec,j)=>({sec,j}))"
            )
            steps = await page.evaluate(
                "()=>window.MOTION_LESSON_DATA.steps.map(s=>({at:s.at,d:s.d}))"
            )
            # Rapid native seeks with tiny gaps, last target = step 34 (index 33 -> chunk 5)
            targets = [steps[i]["at"] + 0.1 for i in (6, 27, 12, 18, 28, 6, 30, 20, 33)]
            await page.evaluate("()=>document.querySelector('video').pause()")
            for at in targets:
                await page.evaluate("(t)=>{document.querySelector('video').currentTime=t}", at)
                await page.wait_for_timeout(45)
            final_at = targets[-1]
            await _wait(page, "()=>document.querySelector('#progress').textContent==='34 / 55'", 8000, "final scrub commit")
            await page.wait_for_timeout(500)
            st = await _state(page)
            expected_frame = int(final_at * 30 + 0.00001)
            assert st["progress"] == "34 / 55", st
            assert abs(st["frame"] - expected_frame) <= 3, (st["frame"], expected_frame)
            assert abs(st["t"] - final_at) < 0.6, (st["t"], final_at)
            assert not st["waitVisible"] and st["stateLabel"] == "同步 3D", st
            assert st["diag"]["waiting"] is None, st["diag"]
            await shot(page, "10-rapid-scrub-last-wins.png")
            return {"target_step": 34, "frame": st["frame"], "expected_frame": expected_frame,
                    "t": st["t"], "target_at": final_at}
        finally:
            await ctx.close()

    @scenario("paused_prefetch_completion_refresh")
    async def paused_prefetch(browser):
        gate2 = asyncio.Event()
        async def route(r):
            if chunk_index(r.request.url) == 2:
                await gate2.wait()
            await r.continue_()
        ctx, page, logs = await _open(browser, base, "mug", route=route)
        try:
            # load chunk 1 via step 7 => prefetch of chunk 2 starts and blocks on gate
            await page.select_option("#jump", "6")
            await _wait(page, "()=>{const d=window.__MOTION_CHUNK_DIAG__;return !!d&&d().pending.includes(2)}", 5000, "chunk2 prefetch pending")
            await page.evaluate("()=>{const v=document.querySelector('video');v.pause()}")
            steps = await page.evaluate("()=>window.MOTION_LESSON_DATA.steps.map(s=>s.at+0.1)")
            frame_before = (await _state(page))["frame"]
            # native seek while paused into chunk 2 (step 13 index 12)
            await page.evaluate("(t)=>{document.querySelector('video').currentTime=t}", steps[12])
            await page.wait_for_timeout(300)
            st_wait = await _state(page)
            assert st_wait["waitVisible"] and st_wait["waitKind"] == "loading", st_wait
            assert st_wait["stateLabel"] == "等待几何", st_wait
            assert st_wait["diag"]["pending"] == [2] or 2 in st_wait["diag"]["pending"], st_wait["diag"]
            assert st_wait["frame"] <= frame_before + 1, "3D frame advanced before chunk arrived"
            await shot(page, "11-paused-prefetch-waiting.png")
            gate2.set()
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return (!w||w.style.display==='none')&&document.querySelector('#progress').textContent==='13 / 55'}", 6000, "paused refresh after prefetch")
            await page.wait_for_timeout(250)
            st = await _state(page)
            assert st["paused"], "paused state must be preserved"
            assert st["stateLabel"] == "同步 3D" and not st["waitVisible"], st
            assert "操作区域" in st["obj"] or "衣身" in st["obj"] or "马克杯" in st["obj"], st
            assert st["frame"] > frame_before, (frame_before, st["frame"])
            await shot(page, "12-paused-prefetch-committed.png")
            return {"frame_before": frame_before, "frame_after": st["frame"], "paused": st["paused"],
                    "progress": st["progress"], "obj": st["obj"]}
        finally:
            await ctx.close()

    @scenario("old_cached_player_rejects_schema2")
    async def old_player(browser):
        if args.skip_old_player:
            return {"skipped": True}
        old_js = _old_player_js()
        ctx, page, logs = await _open(browser, base, "mug")
        try:
            await page.route("**/_viewer/*/player.js", lambda r: r.fulfill(
                status=200, content_type="application/javascript", body=old_js))
            # Force reload of the page with the intercepted old player
            await _load(page, f"{base}practice/mug/index.html", "old player page", require_jump=False)
            await page.wait_for_timeout(500)
            vis = await page.evaluate("()=>{const e=document.querySelector('#viewerError');return {hidden:e?e.hidden:null,text:e?e.textContent:''}}")
            st = await _state(page)
            assert vis["hidden"] is False, f"old player did not reject schema=2 payload: {vis}"
            assert "schema=1" in vis["text"] or "不兼容" in vis["text"], vis
            assert logs["chunk_requests"] == [], f"old player must not fetch chunks: {logs['chunk_requests']}"
            assert st["progress"] == "", f"old player started playback: {st}"
            await shot(page, "13-old-player-rejected.png")
            return {"error_text": vis["text"][:100], "chunk_requests": len(logs["chunk_requests"])}
        finally:
            await ctx.close()

    @scenario("corrupt_manifest_rejected")
    async def corrupt_manifest(browser):
        ctx, page, logs = await _new_page(browser, base, "mug")
        try:
            async def route(r):
                if r.request.url.endswith("/lesson.data.js"):
                    body = (site / "practice/mug/lesson.data.js").read_text(encoding="utf-8")
                    marker = "window.MOTION_LESSON_DATA="
                    data = json.loads(body[len(marker):].rstrip().rstrip(";"))
                    data["chunks"][2]["steps"] = [0, 999]
                    await r.fulfill(status=200, content_type="application/javascript",
                                    body=marker + json.dumps(data, ensure_ascii=False) + ";\n")
                    return
                await r.continue_()
            await page.route("**/lesson.data.js", route)
            await _load(page, f"{base}practice/mug/index.html", "corrupt manifest", require_jump=False)
            await page.wait_for_timeout(400)
            vis = await page.evaluate("()=>{const e=document.querySelector('#viewerError');return {hidden:e?e.hidden:null,text:e?e.textContent:''}}")
            st = await _state(page)
            assert vis["hidden"] is False, vis
            assert "分块" in vis["text"], vis["text"]
            assert logs["chunk_requests"] == [], logs["chunk_requests"]
            assert st["progress"] == "", st
            await shot(page, "14-corrupt-manifest-rejected.png")
            return {"error_text": vis["text"][:100]}
        finally:
            await ctx.close()

    @scenario("corrupt_chunk_rejected_and_retry")
    async def corrupt_chunk(browser):
        bad = {"on": True, "body": None}
        async def route(r):
            i = chunk_index(r.request.url)
            if i == 1 and bad["on"]:
                if bad["body"] is None:
                    body = (site / "practice/mug/lesson.data.js").read_text(encoding="utf-8")
                    # mismatched policy id + corrupt payload wrapper
                    await r.fulfill(status=200, content_type="application/javascript",
                                    body='window.MOTION_LESSON_CHUNKS=window.MOTION_LESSON_CHUNKS||{};\n'
                                         'window.MOTION_LESSON_CHUNKS[1]={"id":"otherbuild","payload":[null,null,null]};\n')
                    return
                await r.fulfill(status=200, content_type="application/javascript", body=bad["body"])
                return
            await r.continue_()
        ctx, page, logs = await _open(browser, base, "mug", route=route)
        try:
            before = await _state(page)
            target_t = await page.evaluate("()=>window.MOTION_LESSON_DATA.steps[6].at+0.1")
            await page.evaluate("(t)=>{const v=document.querySelector('video');v.pause();v.currentTime=t}", target_t)
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return !!w&&w.style.display!=='none'&&w.dataset.kind==='error'}", 6000, "version mismatch error")
            st = await _state(page)
            assert "版本不匹配" in st["waitText"] or "几何损坏" in st["waitText"], st["waitText"]
            assert st["stateLabel"] == "几何加载失败" and st["paused"], st
            assert 1 not in st["diag"]["loaded"], st["diag"]["loaded"]
            assert st["frame"] == before["frame"], f"3D advanced on bad chunk: {before['frame']} -> {st['frame']}"
            await shot(page, "15-version-mismatch-rejected.png")
            bad["on"] = False
            await page.click("#chunkRetry")
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return (!w||w.style.display==='none')&&document.querySelector('#progress').textContent==='07 / 55'}", 6000, "good chunk recovery")
            st2 = await _state(page)
            assert st2["stateLabel"] == "同步 3D" and 1 in st2["diag"]["loaded"], st2
            return {"error": st["waitText"][:80], "recovered": st2["diag"]["loaded"]}
        finally:
            await ctx.close()

    @scenario("long_playback_memory_budget")
    async def memory_budget(browser):
        ctx, page, logs = await _open(browser, base, "mug")
        try:
            cdp = await ctx.new_cdp_session(page)
            await cdp.send("Performance.enable")
            await page.evaluate("()=>{window.__heaps=[];window.__heapTimer=setInterval(()=>{if(performance.memory)window.__heaps.push(performance.memory.usedJSHeapSize)},80)}")
            await page.evaluate("()=>{const v=document.querySelector('video');v.currentTime=0;v.playbackRate=12;v.play()}")
            deadline = time.perf_counter() + 40
            peak_external = 0
            while time.perf_counter() < deadline:
                await page.wait_for_timeout(250)
                st = await _state(page)
                if st["diag"]:
                    embedded = sum(1 for c in fixture["mug"]["base_chunks"] if c.get("embedded"))
                    peak_external = max(peak_external, len(st["diag"]["loaded"]) - embedded)
                ended = await page.evaluate("()=>document.querySelector('video').ended")
                if ended:
                    break
            await page.wait_for_timeout(300)
            st = await _state(page)
            heaps = await page.evaluate("()=>{clearInterval(window.__heapTimer);return window.__heaps}")
            metrics = await cdp.send("Performance.getMetrics")
            heap_metric = {m["name"]: m["value"] for m in metrics["metrics"] if m["name"] == "JSHeapUsedSize"}
            vio = await _violations(page)
            stats = st["diag"]["stats"]
            assert not vio, f"frame mismatches: {vio[:3]}"
            assert st["progress"] == "55 / 55", st["progress"]
            assert stats["errors"] == 0 and stats["timeouts"] == 0, stats
            assert stats["evictions"] >= 1, f"expected real chunk evictions during full play: {stats}"
            assert peak_external <= 8, f"resident external chunks too high: {peak_external}"
            assert st["diag"]["residentFrames"] < fixture["mug"]["steps"], st["diag"]["residentFrames"]
            peak_heap = max(heaps + [heap_metric.get("JSHeapUsedSize", 0)])
            assert peak_heap < 160 * 1024 * 1024, f"JS heap peak too high: {peak_heap/1e6:.1f} MB"
            await shot(page, "16-long-playback-end.png")
            return {"stats": stats, "peak_external_chunks": peak_external,
                    "resident_frames_end": st["diag"]["residentFrames"],
                    "resident_pieces_end": st["diag"]["residentPieces"],
                    "peak_js_heap_mb": round(peak_heap / 1e6, 1),
                    "final_progress": st["progress"], "final_obj": st["obj"]}
        finally:
            await ctx.close()

    @scenario("mobile_viewport")
    async def mobile(browser):
        gate = asyncio.Event()
        async def route(r):
            if chunk_index(r.request.url) == 4:
                await gate.wait()
            await r.continue_()
        ctx, page, logs = await _open(browser, base, "mug", viewport={"width": 390, "height": 844}, mobile=True, route=route)
        try:
            st0 = await _state(page)
            assert st0["overflowX"] <= 1, f"horizontal overflow on mobile: {st0['overflowX']}"
            await page.evaluate("()=>{const v=document.querySelector('video');v.pause();v.currentTime=83.6}")
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return !!w&&w.style.display!=='none'}", 4000, "mobile waiting overlay")
            box = await page.evaluate("()=>{const w=document.querySelector('#chunkWait'),s=document.querySelector('.stage');const a=w.getBoundingClientRect(),b=s.getBoundingClientRect();return {w:a.width,h:a.height,sw:b.width,sh:b.height,text:w.textContent.slice(0,40)}}")
            assert box["w"] > 100 and box["h"] > 80 and box["w"] <= box["sw"] + 1 and box["h"] <= box["sh"] + 1, box
            await shot(page, "17-mobile-waiting.png")
            gate.set()
            await _wait(page, "()=>{const w=document.querySelector('#chunkWait');return (!w||w.style.display==='none')&&document.querySelector('#progress').textContent==='29 / 55'}", 6000, "mobile commit")
            await page.wait_for_timeout(300)
            st = await _state(page)
            assert st["stateLabel"] == "同步 3D" and "操作区域" in st["obj"], st
            assert st["overflowX"] <= 1, st["overflowX"]
            await shot(page, "18-mobile-step29.png")
            return {"viewport": "390x844", "overflowX": st["overflowX"],
                    "wait_text": box["text"], "final": {k: st[k] for k in ("progress", "obj", "stateLabel")}}
        finally:
            await ctx.close()

    scenarios = [normal_continuous, random_latency, transient_503, persistent_offline,
                 offline_degrade, hanging_timeout, out_of_order_nav, rapid_scrub, paused_prefetch,
                 old_player, corrupt_manifest, corrupt_chunk, memory_budget, mobile]
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(executable_path=CHROMIUM, headless=True,
                                               args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required",
                                                     "--enable-precise-memory-info"])
            try:
                for fn in scenarios:
                    await fn(browser)
            finally:
                await browser.close()
    finally:
        httpd.shutdown()
    evidence["passed"] = all(s["passed"] for s in results)
    evidence["summary"] = {"total": len(results), "passed": sum(1 for s in results if s["passed"])}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(evidence["summary"], ensure_ascii=False))
    print(f"evidence -> {out}")
    if not evidence["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
