"""Small, reproducible Browser QA pilot for three learner-facing pages.

The pilot deliberately reuses Playwright instead of introducing a web-testing
platform.  For the home page, the Goblet course page and the Goblet practice
viewer at 390 px and 1070 px, it writes:

  * viewport and full-page screenshots;
  * Playwright ARIA snapshots;
  * accessible-role inventories;
  * an axe-core scan;
  * a short Tab-order sample;
  * page-specific, accessible-name-driven interaction checks.

The default target is the deployed GitHub Pages site.  ``--base-url`` also
accepts a local site directory (for example ``_site``), so the same probe can
run against a local build without starting a custom server.

axe-core is fetched from a pinned jsDelivr URL, verified by SHA-256 and cached
under the report directory.  It is a diagnostic aid, not evidence of WCAG
conformance.

Usage:
  python tools/browser_qa_pilot.py --out build/browser-qa
  python tools/browser_qa_pilot.py --base-url _site --out build/browser-qa-local
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import launch_browser  # noqa: E402


DEFAULT_BASE_URL = "https://eghrhegpe.github.io/Blender-Ai-Motion-Studio"
PAGES = (
    ("home", "index.html"),
    ("course", "courses/goblet/index.html"),
    ("practice", "practice/goblet/index.html"),
)
VIEWPORTS = ((390, 844), (1070, 900))
AXE_VERSION = "4.14.1"
AXE_URL = f"https://cdn.jsdelivr.net/npm/axe-core@{AXE_VERSION}/axe.min.js"
AXE_SHA256 = "29348999450cdf2849a8e70b7912fc2da85a849da39c0d0d5394f51d4a9ed95c"

SCOPE_NOTES = (
    "This is a diagnostic sample, not a WCAG 2.2 conformance test.",
    "Playwright and axe-core exercise Chromium only; screen-reader testing remains separate.",
    "The screenshots support human visual review; they do not prove that nothing was missed.",
)


def normalize_base_url(value: str) -> str:
    """Return a URL ending in '/' for either an HTTP(S) base or a local directory."""
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"}:
        return value.rstrip("/") + "/"
    if parsed.scheme == "file":
        if not Path(parsed.path).is_dir():
            raise ValueError(f"Local site directory does not exist: {parsed.path}")
        return value.rstrip("/") + "/"
    directory = Path(value).expanduser().resolve()
    if not directory.is_dir():
        raise ValueError(f"Local site directory does not exist: {directory}")
    return directory.as_uri().rstrip("/") + "/"


def axe_bytes(report_dir: Path, explicit: str | None) -> tuple[bytes, dict]:
    """Load a pinned, hash-verified axe-core build or an explicitly supplied copy."""
    if explicit:
        path = Path(explicit).expanduser().resolve()
        data = path.read_bytes()
        return data, {
            "version": AXE_VERSION if hashlib.sha256(data).hexdigest() == AXE_SHA256 else "custom",
            "sha256": hashlib.sha256(data).hexdigest(),
            "source": str(path),
            "verified": hashlib.sha256(data).hexdigest() == AXE_SHA256,
        }

    cache = report_dir / "cache" / f"axe-core-{AXE_VERSION}.min.js"
    data = cache.read_bytes() if cache.is_file() else b""
    if hashlib.sha256(data).hexdigest() != AXE_SHA256:
        request = Request(AXE_URL, headers={"User-Agent": "motion-studio-browser-qa/1.0"})
        with urlopen(request, timeout=60) as response:
            data = response.read()
        digest = hashlib.sha256(data).hexdigest()
        if digest != AXE_SHA256:
            raise RuntimeError(
                f"axe-core checksum mismatch: expected {AXE_SHA256}, got {digest} from {AXE_URL}"
            )
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(data)
        source = AXE_URL
    else:
        source = f"cache:{cache.name}"
    return data, {
        "version": AXE_VERSION,
        "sha256": AXE_SHA256,
        "source": source,
        "verified": True,
    }


def open_page(page: Page, url: str, attempts: int = 3) -> tuple[int | None, int]:
    """Open a page with small retries for transient CDN/Pages failures."""
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            response = page.goto(url, wait_until="load", timeout=120_000)
            status = response.status if response else None
            if status is None or status < 500:
                return status, attempt
            last_error = f"HTTP {status}"
        except PlaywrightError as error:
            last_error = str(error).splitlines()[0]
        if attempt < attempts:
            time.sleep(2 * attempt)
    raise RuntimeError(f"Could not open {url}: {last_error}")


def prepare_page(page: Page, url: str) -> int | None:
    """Load a page, wait for the viewer when present, decode lazy images and return home."""
    status, _ = open_page(page, url)
    if page.locator("canvas#model").count():
        try:
            page.wait_for_function(
                "() => typeof initialized !== 'undefined' && Boolean(initialized)",
                timeout=30_000,
            )
        except PlaywrightError:
            pass
        page.wait_for_timeout(800)
    page.evaluate(
        """async () => {
          const step = Math.max(240, innerHeight * 0.8);
          for (let y = 0; y <= document.documentElement.scrollHeight; y += step) {
            scrollTo(0, y);
            await new Promise(resolve => setTimeout(resolve, 25));
          }
          scrollTo(0, 0);
          await Promise.race([
            Promise.all([...document.images].map(image =>
              (image.complete && image.naturalWidth) ? 1 :
              new Promise(resolve => {
                image.addEventListener('load', resolve, {once: true});
                image.addEventListener('error', resolve, {once: true});
              })
            )),
            new Promise(resolve => setTimeout(resolve, 5000)),
          ]);
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        }"""
    )
    return status


LAYOUT_PROBE = """
() => {
  const visible = el => {
    const style = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    return style.display !== 'none' && style.visibility !== 'hidden' &&
      Number(style.opacity) !== 0 && rect.width > 0 && rect.height > 0;
  };
  const inHorizontalScroller = el => {
    for (let node = el.parentElement; node; node = node.parentElement) {
      const overflow = getComputedStyle(node).overflowX;
      if ((overflow === 'auto' || overflow === 'scroll') && node.scrollWidth > node.clientWidth) return true;
    }
    return false;
  };
  const describe = el => {
    const rect = el.getBoundingClientRect();
    return {
      tag: el.tagName.toLowerCase(),
      id: el.id || null,
      role: el.getAttribute('role'),
      ariaLabel: el.getAttribute('aria-label'),
      text: (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 90),
      rect: {x: rect.x, y: rect.y, width: rect.width, height: rect.height, right: rect.right},
    };
  };
  const interactive = [...document.querySelectorAll(
    'button,a[href],input,select,textarea,summary,[role=button],[role=link],[tabindex]'
  )].filter(visible);
  const clipped = interactive.filter(el => {
    const rect = el.getBoundingClientRect();
    return !inHorizontalScroller(el) && (rect.left < -1 || rect.right > innerWidth + 1);
  });
  return {
    title: document.title,
    lang: document.documentElement.lang,
    viewport: {width: innerWidth, height: innerHeight},
    document: {
      width: document.documentElement.scrollWidth,
      height: document.documentElement.scrollHeight,
      horizontalOverflow: Math.max(0, document.documentElement.scrollWidth - innerWidth),
    },
    images: {
      total: document.images.length,
      broken: [...document.images]
        .filter(image => !image.complete || image.naturalWidth === 0)
        .map(image => image.getAttribute('src')),
    },
    interactive: {
      visible: interactive.length,
      horizontallyClipped: clipped.map(describe).slice(0, 30),
    },
    canvases: [...document.querySelectorAll('canvas')].map(canvas => ({
      ...describe(canvas),
      tabIndex: canvas.tabIndex,
      ariaLive: canvas.getAttribute('aria-live'),
      ariaDescribedBy: canvas.getAttribute('aria-describedby'),
    })),
  };
}
"""


def accessible_inventory(context, page: Page) -> dict:
    """Count named/unnamed nodes and duplicate names in Chromium's accessibility tree."""
    session = context.new_cdp_session(page)
    try:
        nodes = session.send("Accessibility.getFullAXTree").get("nodes", [])
    finally:
        session.detach()
    roles = ("button", "link", "combobox", "slider", "checkbox", "radio", "textbox", "image")
    inventory = {}
    for role in roles:
        names = []
        total = 0
        for node in nodes:
            if node.get("ignored") or node.get("role", {}).get("value") != role:
                continue
            total += 1
            name = re.sub(r"\s+", " ", node.get("name", {}).get("value", "")).strip()
            if name:
                names.append(name)
        counts = {}
        for name in names:
            counts[name] = counts.get(name, 0) + 1
        duplicates = sorted(
            ((name, count) for name, count in counts.items() if count > 1),
            key=lambda item: (-item[1], item[0]),
        )
        inventory[role] = {
            "total": total,
            "named": len(names),
            "unnamed": total - len(names),
            "duplicateNames": [
                {"name": name, "count": count} for name, count in duplicates[:12]
            ],
        }
    return inventory


AXE_RUN = """
async () => {
  const report = await axe.run(document, {resultTypes: ['violations', 'incomplete']});
  const slim = result => ({
    id: result.id,
    impact: result.impact || null,
    help: result.help,
    helpUrl: result.helpUrl,
    description: result.description,
    tags: result.tags,
    nodeCount: result.nodes.length,
    nodes: result.nodes.slice(0, 20).map(node => ({
      target: node.target,
      html: node.html,
      impact: node.impact || null,
      failureSummary: node.failureSummary || null,
    })),
  });
  return {
    violations: report.violations.map(slim),
    incomplete: report.incomplete.map(slim),
  };
}
"""


def run_axe(page: Page, source: bytes) -> dict:
    page.add_script_tag(content=source.decode("utf-8"))
    return page.evaluate(AXE_RUN)


FOCUS_PROBE = """
() => {
  const el = document.activeElement;
  if (!el || el === document.body || el === document.documentElement) return null;
  const style = getComputedStyle(el);
  const rect = el.getBoundingClientRect();
  return {
    tag: el.tagName.toLowerCase(),
    id: el.id || null,
    rect: {x: rect.x, y: rect.y, width: rect.width, height: rect.height},
    outlineStyle: style.outlineStyle,
    outlineWidth: style.outlineWidth,
    outlineColor: style.outlineColor,
    boxShadow: style.boxShadow,
    backgroundColor: style.backgroundColor,
  };
}
"""


def keyboard_walk(page: Page, limit: int = 12) -> list[dict]:
    """Sample the first Tab stops and retain both their AX name and focus styling."""
    page.evaluate(
        "() => { scrollTo(0, 0); if (document.activeElement instanceof HTMLElement) document.activeElement.blur(); }"
    )
    stops = []
    for index in range(1, limit + 1):
        page.keyboard.press("Tab")
        info = page.evaluate(FOCUS_PROBE)
        if not info:
            stops.append({"index": index, "focus": None})
            continue
        try:
            snapshot = page.locator(":focus").aria_snapshot(timeout=3_000).strip()
            first_line = next((line.strip() for line in snapshot.splitlines() if line.strip()), "")
        except PlaywrightError:
            first_line = ""
        info.update({"index": index, "accessible": first_line})
        stops.append(info)
        if index > 1 and stops[-1]["accessible"] == stops[0]["accessible"]:
            break
    return stops


def snapshot(page: Page) -> str:
    return page.locator("body").aria_snapshot(timeout=30_000)


def wait_snapshot(page: Page, predicate, timeout_ms: int = 20_000) -> str:
    deadline = time.monotonic() + timeout_ms / 1000
    last = ""
    while time.monotonic() < deadline:
        last = snapshot(page)
        if predicate(last):
            return last
        page.wait_for_timeout(250)
    raise RuntimeError(f"ARIA snapshot did not reach the expected state within {timeout_ms} ms")


def frame_from_snapshot(value: str) -> str | None:
    match = re.search(r"\bF\s+(\d{5})\b", value)
    return match.group(1) if match else None


def progress_from_snapshot(value: str) -> tuple[str, str] | None:
    match = re.search(r"\b(\d{2})\s*/\s*(\d+)\b", value)
    return (match.group(1), match.group(2)) if match else None


def practice_state(page: Page) -> dict:
    """Inspect text that represents the 3D state to assistive technology."""
    return page.evaluate(
        """() => {
          const read = id => {
            const el = document.getElementById(id);
            if (!el) return null;
            return {
              text: (el.textContent || '').trim(),
              role: el.getAttribute('role'),
              ariaLive: el.getAttribute('aria-live'),
            };
          };
          const canvas = document.querySelector('canvas');
          return {
            progress: read('progress'),
            stepStatus: read('stepStatus'),
            current: read('current'),
            stepNarration: read('stepNarration'),
            currentCue: read('currentCue'),
            narrationStatus: read('narrationStatus'),
            object: read('object'),
            help: read('help'),
            viewState: read('viewState'),
            viewStatus: read('viewStatus'),
            canvas: canvas ? {
              ariaLabel: canvas.getAttribute('aria-label'),
              role: canvas.getAttribute('role'),
              tabIndex: canvas.tabIndex,
            } : null,
          };
        }"""
    )


def interaction_results(page: Page, page_name: str, initial_tree: str) -> list[dict]:
    """Exercise the pilot pages through accessible roles/names and keyboard keys."""
    results: list[dict] = []

    def record(name: str, target: str, action: str, execute) -> None:
        try:
            evidence = execute() or {}
            results.append({"name": name, "target": target, "action": action, "ok": True, **evidence})
        except Exception as error:  # noqa: BLE001 - a failed scenario is useful evidence
            results.append(
                {
                    "name": name,
                    "target": target,
                    "action": action,
                    "ok": False,
                    "error": str(error).splitlines()[0],
                }
            )

    if page_name == "home":
        def open_practice() -> dict:
            link = page.get_by_role("link", name="进入跟练中心", exact=True)
            candidates = link.count()
            link.first.focus()
            page.keyboard.press("Enter")
            page.wait_for_url(re.compile(r"/practice/index\.html(?:#.*)?$"), timeout=10_000)
            heading = page.get_by_role("heading", level=1).first.inner_text().strip()
            if heading != "跟练中心":
                raise AssertionError(f"unexpected destination heading: {heading!r}")
            return {"semanticCandidates": candidates, "destinationHeading": heading}

        record("home-to-practice", "link:进入跟练中心", "Enter", open_practice)
        return results

    if page_name == "course":
        def open_first_step() -> dict:
            link = page.get_by_role("link", name="链接到第 1 章第 1 步", exact=True)
            candidates = link.count()
            link.focus()
            page.keyboard.press("Enter")
            page.wait_for_function("() => location.hash === '#step-1-1'", timeout=5_000)
            return {"semanticCandidates": candidates, "hash": "#step-1-1"}

        record("course-step-anchor", "link:链接到第 1 章第 1 步", "Enter", open_first_step)
        return results

    if page_name != "practice":
        return results

    def next_step() -> dict:
        progress = progress_from_snapshot(initial_tree)
        if not progress:
            raise AssertionError("initial ARIA snapshot has no step progress")
        expected = f"01 / {progress[1]}"
        control = page.get_by_role("button", name="下一步", exact=True)
        control.focus()
        page.keyboard.press("Enter")
        after = wait_snapshot(page, lambda value: expected in value)
        page.evaluate("document.querySelector('video')?.pause()")
        focus = page.evaluate("document.activeElement?.id || document.activeElement?.tagName")
        live = page.locator("#stepStatus").inner_text().strip()
        return {
            "stateVisibleInTree": expected in after,
            "liveStepStatus": live,
            "liveStepStatusInTree": bool(live and live in after),
            "focusAfter": focus,
            "snapshotChanged": after != initial_tree,
        }

    record("practice-next-step", "button:下一步", "Enter", next_step)

    if page.locator("#announceStep").count():
        def announce_step() -> dict:
            control = page.get_by_role("button", name="播报当前步骤", exact=True)
            description = page.locator("#stepNarration").inner_text().strip()
            control.focus()
            page.keyboard.press("Enter")
            page.wait_for_function(
                "expected => document.querySelector('#narrationStatus')?.textContent.includes(expected)",
                arg=description,
                timeout=5_000,
            )
            spoken = page.locator("#narrationStatus").inner_text().strip()
            tree = snapshot(page)
            return {
                "descriptionVisibleInTree": bool(description and description in tree),
                "spokenIncludesDescription": description in spoken,
                "spokenIncludesCurrentCue": "当前操作：" in spoken,
                "spoken": spoken,
                "focusAfter": page.evaluate("document.activeElement?.id || document.activeElement?.tagName"),
            }

        record("practice-step-narration", "button:播报当前步骤", "Enter", announce_step)

    def frame_step() -> dict:
        before = snapshot(page)
        control = page.get_by_role("button", name="+1 帧", exact=True)
        control.focus()
        page.keyboard.press("Space")
        after = wait_snapshot(
            page, lambda value: frame_from_snapshot(value) not in {None, frame_from_snapshot(before)}
        )
        return {
            "frameBefore": frame_from_snapshot(before),
            "frameAfter": frame_from_snapshot(after),
            "focusAfter": page.evaluate("document.activeElement?.id || document.activeElement?.tagName"),
        }

    record("practice-frame-step", "button:+1 帧", "Space", frame_step)

    def wire_toggle() -> dict:
        control = page.get_by_role("button", name="线框", exact=True)
        before = control.get_attribute("aria-pressed")
        control.focus()
        page.keyboard.press("Space")
        after_tree = wait_snapshot(page, lambda value: 'button "线框" [pressed]' in value)
        after = control.get_attribute("aria-pressed")
        if after == before:
            raise AssertionError("aria-pressed did not change")
        return {
            "pressedBefore": before,
            "pressedAfter": after,
            "pressedStateInTree": 'button "线框" [pressed]' in after_tree,
            "focusAfter": page.evaluate("document.activeElement?.id || document.activeElement?.tagName"),
        }

    record("practice-wireframe", "button:线框", "Space", wire_toggle)

    def set_speed() -> dict:
        control = page.get_by_role("combobox", name="速度", exact=True)
        control.select_option(label="1.25 ×")
        after = wait_snapshot(page, lambda value: 'option "1.25 ×" [selected]' in value)
        return {
            "selectedVisibleInTree": 'option "1.25 ×" [selected]' in after,
            "playbackRate": page.evaluate("document.querySelector('video')?.playbackRate"),
        }

    record("practice-speed", "combobox:速度", "select option 1.25 ×", set_speed)

    def open_settings() -> dict:
        control = page.get_by_role("button", name="播放设置", exact=True)
        control.focus()
        page.keyboard.press("Enter")
        opened = wait_snapshot(page, lambda value: 'dialog "播放器设置"' in value, timeout_ms=5_000)
        active = page.evaluate(
            "() => ({tag: document.activeElement?.tagName || null, id: document.activeElement?.id || null})"
        )
        return {
            "dialogVisibleInTree": 'dialog "播放器设置"' in opened,
            "focusAfter": active,
            "focusRetained": active["tag"] != "BODY",
            "focusMovedIntoDialog": active["id"] == "settingsClose",
        }

    record("practice-settings-open", "button:播放设置", "Enter", open_settings)

    def close_settings() -> dict:
        page.keyboard.press("Escape")
        closed = wait_snapshot(page, lambda value: 'dialog "播放器设置"' not in value, timeout_ms=5_000)
        active = page.evaluate("document.activeElement?.id || document.activeElement?.tagName")
        return {
            "dialogClosedInTree": 'dialog "播放器设置"' not in closed,
            "focusAfter": active,
            "focusRestoredToToggle": active == "settingsToggle",
        }

    record("practice-settings-close", "document", "Escape", close_settings)

    def slider_step() -> dict:
        control = page.get_by_role("slider", name="共享时间轴", exact=True)
        before = snapshot(page)
        control.focus()
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(400)
        after = snapshot(page)
        pattern = re.compile(r'slider "共享时间轴": "([^"]+)"')
        before_value = pattern.search(before)
        after_value = pattern.search(after)
        if not before_value or not after_value or before_value.group(1) == after_value.group(1):
            raise AssertionError("slider value did not change")
        return {"valueBefore": before_value.group(1), "valueAfter": after_value.group(1)}

    record("practice-timeline", "slider:共享时间轴", "ArrowRight", slider_step)

    def keyboard_view() -> dict:
        control = page.get_by_role("application", name="三维模型视口", exact=True)
        candidates = control.count()
        control.focus()
        frame = frame_from_snapshot(snapshot(page))
        page.keyboard.press("ArrowRight")
        rotated = page.locator("#viewState").inner_text().strip()
        page.keyboard.press("Shift+ArrowDown")
        panned = page.locator("#viewState").inner_text().strip()
        page.keyboard.press("=")
        zoomed = page.locator("#viewState").inner_text().strip()
        page.keyboard.press("0")
        reset = page.locator("#viewState").inner_text().strip()
        focus = page.evaluate("document.activeElement?.id || document.activeElement?.tagName")
        unchanged = frame_from_snapshot(snapshot(page)) == frame
        if (candidates != 1 or focus != "model" or not unchanged
                or not rotated.startswith("手动视角") or "已平移" not in panned
                or "缩放 112%" not in zoomed or not reset.startswith("自动聚焦")):
            raise AssertionError("keyboard viewport controls did not update the expected state")
        return {
            "semanticCandidates": candidates,
            "focusAfter": focus,
            "frameUnchanged": unchanged,
            "rotated": rotated,
            "panned": panned,
            "zoomed": zoomed,
            "reset": reset,
        }

    record("practice-viewport-keyboard", "application:三维模型视口", "Arrow / Shift+Arrow / + / 0", keyboard_view)
    return results


def write_markdown(report: dict, path: Path) -> None:
    lines = [
        "# Browser QA pilot",
        "",
        f"- Target: {report['baseUrl']}",
        f"- Browser: {report['browser']}",
        f"- axe-core: {report['axe']['version']} ({report['axe']['sha256']})",
        "- Scope: diagnostic evidence only; this is not WCAG certification.",
        "",
        "## Sample matrix",
        "",
        "| Page | Width | Overflow | Broken images | Unnamed controls | axe violations |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for case in report["cases"]:
        if "error" in case:
            lines.append(f"| {case['page']} | {case['width']} | error | error | error | error |")
            continue
        inventory = case["accessibilityRoles"]
        unnamed = sum(item["unnamed"] for item in inventory.values())
        lines.append(
            f"| {case['page']} | {case['width']} | {case['layout']['document']['horizontalOverflow']} | "
            f"{len(case['layout']['images']['broken'])} | {unnamed} | {len(case['axe']['violations'])} |"
        )
    lines.extend(["", "## Scan details", ""])
    for case in report["cases"]:
        if "error" in case:
            lines.append(f"- {case['page']}@{case['width']}: {case['error']}")
            continue
        rules = ", ".join(
            f"{item['id']} [{item['impact']}] x{item['nodeCount']}"
            for item in case["axe"]["violations"]
        ) or "none"
        duplicates = []
        for role, values in case["accessibilityRoles"].items():
            for duplicate in values["duplicateNames"]:
                duplicates.append(f"{role} {duplicate['name']!r} x{duplicate['count']}")
        line = f"- {case['page']}@{case['width']}: axe={rules}"
        if duplicates:
            line += "; repeated names=" + ", ".join(duplicates[:6])
        lines.append(line)
    practice = next((case for case in report["cases"] if case["page"] == "practice" and "error" not in case), None)
    if practice:
        lines.extend(["", "## Practice probe", ""])
        lines.append(
            f"- Canvas exposed in ARIA snapshot: {practice['canvas']['inAriaSnapshot']}"
        )
        lines.append(
            f"- Canvas keyboard focusable: {any(item['tabIndex'] >= 0 for item in practice['layout']['canvases'])}"
        )
        for item in practice["interactions"]:
            status = "PASS" if item["ok"] else "FAIL"
            evidence = {
                key: value
                for key, value in item.items()
                if key not in {"name", "target", "action", "ok", "error"}
            }
            detail = f" {json.dumps(evidence, ensure_ascii=False)}" if evidence else ""
            if not item["ok"]:
                detail += f" error={item['error']}"
            lines.append(f"- {status}: {item['name']} via {item['target']} ({item['action']}){detail}")
    lines.extend(["", "## Limits", ""])
    lines.extend(f"- {note}" for note in report["limits"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_pages(value: str) -> list[str]:
    requested = [item.strip() for item in value.split(",") if item.strip()]
    known = {name for name, _ in PAGES}
    unknown = sorted(set(requested) - known)
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown page names: {', '.join(unknown)}")
    return requested


def parse_widths(value: str) -> list[int]:
    widths = [int(item.strip()) for item in value.split(",") if item.strip()]
    if not widths or any(width < 320 for width in widths):
        raise argparse.ArgumentTypeError("widths must be a comma-separated list of integers >= 320")
    return widths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="HTTP(S) site root or local site directory")
    parser.add_argument("--pages", type=parse_pages, default=[name for name, _ in PAGES])
    parser.add_argument("--widths", type=parse_widths, default=[width for width, _ in VIEWPORTS])
    parser.add_argument("--out", type=Path, default=ROOT / "build/browser-qa")
    parser.add_argument("--axe-script", help="use a local axe-core script instead of the pinned download")
    parser.add_argument("--browser", help="browser executable or Playwright channel; defaults to system browser")
    args = parser.parse_args()

    report_dir = args.out.resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    base_url = normalize_base_url(args.base_url)
    axe_source, axe_info = axe_bytes(report_dir, args.axe_script)
    page_routes = dict(PAGES)
    viewports = {
        width: height
        for width, height in VIEWPORTS
    }
    for width in args.widths:
        viewports.setdefault(width, 900)

    report = {
        "schema": 1,
        "kind": "browser-qa-pilot",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "baseUrl": base_url,
        "browser": None,
        "axe": axe_info,
        "pages": args.pages,
        "widths": args.widths,
        "limits": list(SCOPE_NOTES),
        "cases": [],
    }

    with sync_playwright() as playwright:
        browser = launch_browser(playwright, args.browser)
        report["browser"] = f"{browser.browser_type.name} {browser.version}"
        for page_name in args.pages:
            url = base_url + page_routes[page_name]
            for width in args.widths:
                height = viewports[width]
                case = {"page": page_name, "width": width, "height": height, "url": url}
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    device_scale_factor=1,
                    is_mobile=width <= 640,
                    has_touch=width <= 640,
                    reduced_motion="reduce",
                )
                context.set_default_timeout(30_000)
                page = context.new_page()
                try:
                    case["httpStatus"] = prepare_page(page, url)
                    layout = page.evaluate(LAYOUT_PROBE)
                    tree = snapshot(page)
                    role_inventory = accessible_inventory(context, page)
                    for canvas in layout["canvases"]:
                        label = canvas.get("ariaLabel") or ""
                        canvas["inAriaSnapshot"] = bool(label and label in tree)
                        canvas["keyboardFocusable"] = canvas["tabIndex"] >= 0

                    stem = f"{page_name}-{width}"
                    viewport_path = report_dir / f"{stem}-viewport.png"
                    full_path = report_dir / f"{stem}-full.png"
                    aria_path = report_dir / f"{stem}.aria.yml"
                    page.screenshot(path=str(viewport_path), full_page=False)
                    page.screenshot(path=str(full_path), full_page=True)
                    aria_path.write_text(tree + "\n", encoding="utf-8")

                    case["layout"] = layout
                    case["accessibilityRoles"] = role_inventory
                    case["canvas"] = {
                        "count": len(layout["canvases"]),
                        "inAriaSnapshot": any(item["inAriaSnapshot"] for item in layout["canvases"]),
                        "keyboardFocusable": any(item["keyboardFocusable"] for item in layout["canvases"]),
                    }
                    case["screenshots"] = {
                        "viewport": viewport_path.name,
                        "fullPage": full_path.name,
                    }
                    case["ariaSnapshot"] = aria_path.name
                    case["axe"] = run_axe(page, axe_source)
                    case["keyboardWalk"] = keyboard_walk(page)
                    case["interactions"] = interaction_results(page, page_name, tree)
                    if page_name == "practice":
                        case["practiceState"] = practice_state(page)
                    print(
                        f"{page_name:8s} {width:4d}px  "
                        f"axe={len(case['axe']['violations'])}  "
                        f"overflow={layout['document']['horizontalOverflow']}  "
                        f"interactions={sum(item['ok'] for item in case['interactions'])}/"
                        f"{len(case['interactions'])}"
                    )
                except Exception as error:  # noqa: BLE001 - keep collecting other samples
                    case["error"] = str(error).splitlines()[0]
                    print(f"{page_name:8s} {width:4d}px  ERROR: {case['error']}")
                finally:
                    context.close()
                report["cases"].append(case)
        browser.close()

    report_path = report_dir / "report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    markdown_path = report_dir / "report.md"
    write_markdown(report, markdown_path)
    errors = [case for case in report["cases"] if "error" in case]
    print(f"Evidence: {report_path}")
    print(f"Summary:  {markdown_path}")
    if errors:
        print("FAILED:", ", ".join(f"{case['page']}@{case['width']}" for case in errors))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
