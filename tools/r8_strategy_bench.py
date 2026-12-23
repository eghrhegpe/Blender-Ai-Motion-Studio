#!/usr/bin/env python3
"""Measure real browser cost of R8 loading strategies A (single), B (chapter) and C (chunked).

Builds three local sites with tools/r8_site_fixture.py and measures, per course
and strategy: first sync-ready time/bytes, jump latency for representative steps,
total bytes and JS heap after the jump sequence. Used to justify the ``auto``
policy thresholds in engine/lesson_chunks.py.

Usage:
  python3 tools/r8_strategy_bench.py --work /tmp/r8-strategy \
      --out docs/media/evidence/r8-strategy-ab.json
"""
import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "tools", ROOT / "engine", ROOT / "scripts"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from playwright.async_api import async_playwright  # noqa: E402
from r8_site_fixture import build_fixture  # noqa: E402
from site_browser_common import start_range_server  # noqa: E402

CHROMIUM = "/usr/local/bin/chromium"
CHUNK_RE = re.compile(r"-chunk-(\d+)\.js")
COURSES = [
    ("mug", "V1", Path("/tmp/mugrel/offline"), [6, 18, 28, 40, 53]),
    ("tshirt-d", "V3", Path("/tmp/tshirtrel"), [7, 20, 32, 45]),
    ("chair", "V2", ROOT / "release-assets/course-chair-V2", [9, 20, 37]),
]
STRATEGIES = ["A", "B", "C"]


async def _measure(browser, base, cid, info, targets):
    ctx = await browser.new_context(viewport={"width": 1570, "height": 826})
    page = await ctx.new_page()
    requested = set()
    errors = []
    page.on("request", lambda r: requested.add(int(m.group(1))) if (m := CHUNK_RE.search(r.url)) else None)
    page.on("pageerror", lambda e: errors.append(str(e)[:200]))
    cdp = await ctx.new_cdp_session(page)
    await cdp.send("Performance.enable")
    total = info["steps"]
    chunks = info["base_chunks"]

    def loaded_bytes():
        data = info["data_bytes"]
        extra = sum(chunks[i]["bytes"] for i in requested
                    if i < len(chunks) and not chunks[i].get("embedded"))
        return data + extra

    async def wait_ready(step_idx, timeout):
        expr = ("(n)=>{const p=document.querySelector('#progress')?.textContent||'';"
                "const l=document.querySelector('#stateLabel')?.textContent||'';"
                "const w=document.querySelector('#chunkWait');"
                "const wait=!!w&&w.style.display!=='none';"
                "return p===String(n).padStart(2,'0')+' / '+%d&&l==='同步 3D'&&!wait}" % total)
        await page.wait_for_function(expr, arg=step_idx + 1, timeout=timeout)

    t0 = time.perf_counter()
    await page.goto(base + f"practice/{cid}/index.html", wait_until="load", timeout=60000)
    # The course boots paused on the poster/overview frame; start playback the
    # way a learner does, then measure until the first frame is genuinely synced.
    await page.evaluate("()=>{const v=document.querySelector('video');v.currentTime=0.03;v.play().catch(()=>{})}")
    await wait_ready(0, 30000)
    load_ms = (time.perf_counter() - t0) * 1000
    ready_bytes = loaded_bytes()
    jumps = []
    for idx in targets:
        tj = time.perf_counter()
        await page.select_option("#jump", str(idx))
        await wait_ready(idx, 30000)
        jumps.append({"step": idx + 1, "ms": round((time.perf_counter() - tj) * 1000, 1),
                      "bytes_so_far": loaded_bytes()})
        await page.evaluate("()=>{const v=document.querySelector('video');if(v&&!v.paused)v.pause()}")
        await page.wait_for_timeout(80)
    await page.wait_for_timeout(250)
    metrics = await cdp.send("Performance.getMetrics")
    heap = next((m["value"] for m in metrics["metrics"] if m["name"] == "JSHeapUsedSize"), 0)
    stats = await page.evaluate("()=>{const f=window.__MOTION_CHUNK_DIAG__;const d=f?f():null;"
                                "return d?d.stats:null}")
    res = {
        "strategy": info["strategy"], "steps": total, "chunks": info["chunks"],
        "data_bytes": info["data_bytes"], "external_chunk_bytes_total": info["chunk_bytes"],
        "max_chunk_bytes": info["max_chunk_bytes"],
        "load_ready_ms": round(load_ms, 1), "ready_bytes": ready_bytes,
        "jumps": jumps, "jump_total_ms": round(sum(j["ms"] for j in jumps), 1),
        "max_jump_ms": max((j["ms"] for j in jumps), default=0),
        "bytes_after_journey": loaded_bytes(),
        "chunks_loaded": sorted(requested), "heap_mb": round(heap / 1e6, 2),
        "player_stats": stats, "pageerrors": errors,
    }
    await ctx.close()
    return res


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/r8-strategy")
    ap.add_argument("--out", required=True)
    ap.add_argument("--only-course", default="")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    only = {x.strip() for x in args.only_course.split(",") if x.strip()}
    courses = [c for c in COURSES if not only or c[0] in only]
    evidence = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "results": {}}
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=CHROMIUM,
                                          args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"])
        for cid, version, assets, targets in courses:
            evidence["results"][cid] = {}
            for strat in STRATEGIES:
                site = work / f"{cid}-{strat}"
                specs = [(cid, version, assets)]
                report = build_fixture(site, specs, strategy=strat)
                info = report["courses"][cid]
                httpd, base = start_range_server(site)
                try:
                    r = await _measure(browser, base, cid, info, targets)
                finally:
                    httpd.shutdown()
                evidence["results"][cid][strat] = r
                print(f"{cid:9s} {strat} chunks={r['chunks']:2d} load={r['load_ready_ms']:7.1f}ms "
                      f"ready={r['ready_bytes']/1e6:5.2f}MB journey={r['bytes_after_journey']/1e6:5.2f}MB "
                      f"jump_avg={r['jump_total_ms']/max(1,len(r['jumps'])):6.1f}ms heap={r['heap_mb']:5.1f}MB "
                      f"err={len(r['pageerrors'])}")
        await browser.close()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("evidence ->", out)


if __name__ == "__main__":
    asyncio.run(main())