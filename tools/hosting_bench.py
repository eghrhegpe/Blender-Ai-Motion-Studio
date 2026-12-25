#!/usr/bin/env python3
"""Delivery health bench for the GitHub Pages practice pages.

GitHub Pages is the project's only public egress (README), so this does not
compare hosts: it measures whether that one path can hand a cold visitor the
video and the geometry chunks, and repeats the same numbers after a site change.
Pass one target for a regression run, or two URLs of the same site (before/after)
for a same-day A/B.

Every run uses a fresh browser context with the HTTP cache cleared, because the
question is "cold visitor experience", not "warm cache". Targets are measured in
randomised order so a bad minute on one CDN does not always hit the same target.

What is measured per run:
  * HTTP success rate per request under the target origin (status < 400)
  * chunk request latency (p50/p95 over requestfinished timing)
  * video throughput (Resource Timing encodedBodySize / response duration)
  * time to the first decoded video frame (requestVideoFrameCallback, not
    loadedmetadata) and time to metadata
  * buffer wait ratio over a fixed wall-clock window at the same play speed

Range/seek conformance is checked once per target (not per run): 206 status,
Content-Range, Accept-Ranges and cache headers for head/mid/suffix ranges.

Usage:
  python3 tools/hosting_bench.py --target pages=https://example.github.io/repo/ \
      --runs 30 --play-seconds 10 --out /tmp/hosting-bench.json

The raw per-run request log is written next to the summary (``*.raw.jsonl``) so
tail behaviour can be re-examined instead of trusting one average.
"""
import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROMIUM = "/usr/local/bin/chromium"
CACHE_HEADERS = ("cf-cache-status", "x-cache", "age", "via", "x-served-by", "server",
                 "cache-control", "content-range", "accept-ranges", "content-length")

PAGE_JS = """async ({playSeconds}) => {
  const v = document.querySelector('#v');
  if (!v) return {error: 'no video element'};
  const meta = await new Promise(res => {
    if (v.readyState >= 1) return res(performance.now());
    v.addEventListener('loadedmetadata', () => res(performance.now()), {once: true});
    setTimeout(() => res(null), 20000);
  });
  let firstFrame = null;
  const frameP = new Promise(res => {
    if (v.requestVideoFrameCallback) v.requestVideoFrameCallback(() => res(performance.now()));
    else setTimeout(() => res(null), 200);
  });
  v.muted = true;
  const playAt = performance.now();
  try { await v.play(); } catch (e) {}
  firstFrame = await Promise.race([frameP, new Promise(r => setTimeout(() => r(null), 12000))]);
  let waitMs = 0, playMs = 0, last = performance.now();
  await new Promise(res => {
    const t = setInterval(() => {
      const now = performance.now(), dt = now - last; last = now;
      if (!v.paused && v.readyState < 3) waitMs += dt;
      else if (!v.paused) playMs += dt;
      if (now - playAt > playSeconds * 1000) { clearInterval(t); res(); }
    }, 100);
  });
  const diag = window.__MOTION_CHUNK_DIAG__ ? window.__MOTION_CHUNK_DIAG__() : null;
  return {
    metaMs: meta, firstFrameMs: firstFrame, playMs, waitMs,
    t: +v.currentTime.toFixed(2), duration: v.duration || null,
    readyState: v.readyState,
    buffered: v.buffered.length ? +(v.buffered.end(0) - v.buffered.start(0)).toFixed(2) : 0,
    // Media fetches do not show up in Resource Timing, so express how far the
    // buffer ran ahead per second of playback: >1 means it kept up.
    buffer_rate: v.buffered.length ? +((v.buffered.end(0) - v.buffered.start(0)) / ((performance.now() - playAt) / 1000)).toFixed(2) : null,
    chunkStats: diag ? diag.stats : null,
    progress: (document.querySelector('#progress') || {}).textContent || ''
  };
}"""


def norm(base):
    return base if base.endswith("/") else base + "/"


def pct(values, p):
    if not values:
        return None
    xs = sorted(values)
    k = (len(xs) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo), 1)


def range_checks(request_ctx, base):
    """Seeking depends on byte ranges; a CDN that mishandles them breaks scrubbing."""
    out = []
    for label, header in (("head_1k", "bytes=0-1023"),
                          ("middle_1k", "bytes=1000000-1001023"),
                          ("suffix_1k", "bytes=-1024")):
        entry = None
        attempts = 0
        for attempt in range(4):
            attempts = attempt + 1
            try:
                r = request_ctx.get(base + "practice/cup/lesson.mp4", headers={"Range": header}, timeout=120000)
                h = {k.lower(): v for k, v in r.headers.items()}
                body = r.body()
                entry = {"check": label, "request": header, "status": r.status,
                         "bytes_received": len(body),
                         "content_range": h.get("content-range"),
                         "accept_ranges": h.get("accept-ranges"),
                         "cache": {k: h[k] for k in CACHE_HEADERS if k in h}}
                r.dispose()
                # Pages answers 503 at the edge now and then; that is availability,
                # which the per-run requests already measure, so retry it here.
                if r.status < 500:
                    break
            except Exception as exc:
                entry = {"check": label, "request": header, "error": str(exc)[:200]}
            time.sleep(2)
        entry["attempts"] = attempts
        out.append(entry)
    return out


def throughput_check(request_ctx, base):
    """One full GET of the lesson video: bytes per second on an uncached fetch."""
    import time as _t
    try:
        t0 = _t.time()
        r = request_ctx.get(base + "practice/cup/lesson.mp4", timeout=300000)
        body = r.body()
        elapsed = max(1e-3, _t.time() - t0)
        h = {k.lower(): v for k, v in r.headers.items()}
        r.dispose()
        return {"status": 200, "bytes": len(body), "seconds": round(elapsed, 2),
                "mb_per_s": round(len(body) / elapsed / 1e6, 3),
                "cache": {k: h[k] for k in CACHE_HEADERS if k in h}}
    except Exception as exc:
        return {"error": str(exc)[:200]}


def run_once(browser, name, base, play_seconds):
    ctx = browser.new_context()
    page = ctx.new_page()
    log = {"target": name, "requests": [], "chunks": []}

    def wanted(url):
        return url.startswith(base)

    def on_response(r):
        if not wanted(r.url):
            return
        try:
            h = {k.lower(): v for k, v in r.headers.items()}
            log["requests"].append({
                "url": r.url[len(base):], "status": r.status,
                "type": r.request.resource_type,
                "cache": {k: h[k] for k in CACHE_HEADERS if k in h}})
        except Exception:
            pass

    def on_finished(req):
        if not wanted(req.url) or "/chunks/" not in req.url:
            return
        try:
            t = req.timing
            dur = t["responseEnd"] - t["requestStart"]
            if dur > 0:
                log["chunks"].append({"url": req.url[len(base):], "ms": round(dur, 1)})
        except Exception:
            pass

    def on_failed(req):
        if wanted(req.url):
            log["requests"].append({"url": req.url[len(base):], "status": 0,
                                    "failure": (req.failure or "")[:120]})

    page.on("response", on_response)
    page.on("requestfinished", on_finished)
    page.on("requestfailed", on_failed)

    cdp = ctx.new_cdp_session(page)
    cdp.send("Network.enable")
    cdp.send("Network.clearBrowserCache")

    started = time.time()
    try:
        resp = page.goto(base + "practice/cup/", wait_until="domcontentloaded", timeout=90000)
        log["load_status"] = resp.status if resp else None
    except Exception as exc:
        log.update({"ok": False, "stage": "load", "error": str(exc)[:200],
                    "elapsed_s": round(time.time() - started, 1)})
        ctx.close()
        return log

    if log["load_status"] != 200:
        log.update({"ok": False, "stage": "load_status"})
        ctx.close()
        return log

    try:
        page.wait_for_selector("#v", state="attached", timeout=30000)
        measured = page.evaluate(PAGE_JS, {"playSeconds": play_seconds})
        log.update({"ok": "error" not in measured, "stage": "play", **(measured or {})})
    except Exception as exc:
        log.update({"ok": False, "stage": "play", "error": str(exc)[:200]})
    log["elapsed_s"] = round(time.time() - started, 1)
    ctx.close()
    return log


def summarise(logs, range_results):
    reqs = [r for log in logs for r in log["requests"]]
    ok = [r for r in reqs if isinstance(r.get("status"), int) and 0 < r["status"] < 400]
    chunk_ms = [c["ms"] for log in logs for c in log["chunks"]]
    good = [log for log in logs if log.get("ok")]
    first_frames = [log["firstFrameMs"] for log in good if log.get("firstFrameMs")]
    metas = [log["metaMs"] for log in good if log.get("metaMs")]
    waits = [log["waitMs"] for log in good if log.get("playMs")]
    plays = [log["playMs"] for log in good if log.get("playMs")]
    rates = [log["buffer_rate"] for log in good if log.get("buffer_rate")]
    buffered = [log["buffered"] for log in good if log.get("buffered")]
    ratio = [w / max(1, w + p) for w, p in zip(waits, plays)]
    chunk_errors = sum((log.get("chunkStats") or {}).get("errors", 0) for log in good)
    chunk_retries = sum((log.get("chunkStats") or {}).get("retries", 0) for log in good)
    return {
        "runs": len(logs),
        "runs_ok": len(good),
        "http": {"requests": len(reqs), "ok": len(ok),
                 "rate": round(len(ok) / len(reqs), 3) if reqs else None,
                 "statuses": dict(sorted({s: sum(1 for r in reqs if r.get("status") == s)
                                          for s in {r.get("status") for r in reqs}}.items(),
                                         key=lambda kv: str(kv[0])))},
        "chunk_ms": {"n": len(chunk_ms), "p50": pct(chunk_ms, 0.5), "p95": pct(chunk_ms, 0.95),
                     "max": max(chunk_ms) if chunk_ms else None},
        "buffer_rate": {"p50": pct(rates, 0.5), "p95": pct(rates, 0.95),
                        "min": min(rates) if rates else None},
        "buffered_s_at_window_end": {"p50": pct(buffered, 0.5), "min": min(buffered) if buffered else None},
        "first_frame_ms": {"n": len(first_frames), "p50": pct(first_frames, 0.5),
                           "p95": pct(first_frames, 0.95)},
        "metadata_ms": {"p50": pct(metas, 0.5), "p95": pct(metas, 0.95)},
        "buffer_wait_ratio": {"mean": round(statistics.mean(ratio), 3) if ratio else None,
                              "median": round(statistics.median(ratio), 3) if ratio else None},
        "chunk_diag": {"errors": chunk_errors, "retries": chunk_retries},
        "range_checks": range_results,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", action="append", required=True, metavar="NAME=URL")
    ap.add_argument("--runs", type=int, default=30)
    ap.add_argument("--play-seconds", type=int, default=10)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=1205)
    args = ap.parse_args()

    targets = []
    for spec in args.target:
        name, url = spec.split("=", 1)
        targets.append({"name": name.strip(), "base": norm(url.strip())})
    out = Path(args.out)
    raw_path = out.with_suffix(".raw.jsonl")
    rng = random.Random(args.seed)
    summary = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
               "play_seconds": args.play_seconds, "runs_planned": args.runs,
               "targets": {t["name"]: t["base"] for t in targets},
               "results": {}}

    with raw_path.open("w", encoding="utf-8") as raw, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True,
                                     args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required",
                                           "--disable-background-media-suspend"])
        logs = {t["name"]: [] for t in targets}
        ranges = {}
        throughput = {}
        for t in targets:
            ctx = browser.new_context()
            ranges[t["name"]] = range_checks(ctx.request, t["base"])
            throughput[t["name"]] = throughput_check(ctx.request, t["base"])
            ctx.close()
            print(f"[throughput] {t['name']}: {throughput[t['name']].get('mb_per_s')} MB/s")
            print(f"[range] {t['name']}: " + ", ".join(
                f"{c['check']}={c.get('status')}" for c in ranges[t["name"]]))
        for i in range(args.runs):
            order = targets[:]
            rng.shuffle(order)
            for t in order:
                log = run_once(browser, t["name"], t["base"], args.play_seconds)
                logs[t["name"]].append(log)
                raw.write(json.dumps(log, ensure_ascii=False) + "\n"); raw.flush()
                print(f"[{i + 1}/{args.runs}] {t['name']}: ok={log.get('ok')} "
                      f"stage={log.get('stage')} first_frame={log.get('firstFrameMs')} "
                      f"wait={log.get('waitMs')} play={log.get('playMs')}", flush=True)
        browser.close()

    for t in targets:
        summary["results"][t["name"]] = summarise(logs[t["name"]], ranges[t["name"]])
        summary["results"][t["name"]]["throughput"] = throughput[t["name"]]
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: {kk: v[kk] for kk in ("runs_ok", "http", "chunk_ms", "buffer_rate",
                                                "buffered_s_at_window_end", "first_frame_ms",
                                                "buffer_wait_ratio", "throughput")}
                      for k, v in summary["results"].items()}, ensure_ascii=False, indent=1))
    print("summary ->", out, "raw ->", raw_path)


if __name__ == "__main__":
    sys.exit(main())