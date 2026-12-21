"""Verify the built D lesson page in a real browser and capture the HUD screenshot.

Usage:
  python courses/tshirt-d/tools/verify_web.py <built index.html> <out_dir> [--chromium <path>]
"""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

EXPECTED_STEPS = {
    10: ("简易变形：绕 Z 轴弯 180°", "扳手 → 添加修改器 → 简易变形 → 角度 180"),
    11: ("应用弯曲修改器", "Ctrl+A → 应用修改器"),
    12: ("压出 0.16 米椭圆纵深", "S → Y → 0.571 → 回车"),
    16: ("轴心点切到 3D 游标", ". → 3D 游标"),
    28: ("选中前领中央与过渡 4 点", "1 → 单击顶点"),
    30: ("选中前领两侧 2 点", "1 → 单击顶点"),
    32: ("轴心点恢复中点", ". → 中点"),
    33: ("选中肩侧两块面", "3 → 单击面"),
    43: ("删除端面留袖口", "X → F"),
    45: ("镜像并焊接中线", "扳手 → 添加修改器 → 镜像"),
    48: ("3 毫米布料厚度", "扳手 → 添加修改器 → 实体化"),
}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('html', type=Path)
    cli.add_argument('out', type=Path)
    cli.add_argument('--chromium', type=Path)
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    html = args.html.resolve()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(args.chromium)) if args.chromium else pw.chromium.launch()
        page = browser.new_page(viewport={'width': 1440, 'height': 832})
        page.goto(html.as_uri())
        page.wait_for_function("initialized && gl && v.readyState >= 1")
        # Real MP4 decode: metadata, dimensions, non-zero duration, seek to middle and play.
        page.evaluate("v.pause(); v.currentTime = Math.min(30, v.duration / 2)")
        page.wait_for_function("!v.seeking && v.readyState >= 2 && v.videoWidth > 0")
        meta = page.evaluate("""() => ({
            duration: v.duration, width: v.videoWidth, height: v.videoHeight,
            readyState: v.readyState, buffered: [...Array(v.buffered.length)].map((_, k) => [v.buffered.start(k), v.buffered.end(k)])
        })""")
        assert meta['duration'] > 60 and meta['width'] > 0 and meta['height'] > 0, meta
        page.evaluate("v.play()")
        page.wait_for_function("v.currentTime > 30.2")
        page.evaluate("v.pause()")
        lines = [f"MP4 decode OK: duration={meta['duration']:.2f}s, {meta['width']}x{meta['height']}, readyState={meta['readyState']}, buffered={meta['buffered']}"]
        # Move to each representative step and compare HUD title + key line.
        for index, (title, keys) in EXPECTED_STEPS.items():
            page.evaluate("""index => {
                const b = [...document.querySelectorAll('aside button')][index];
                b.click();
                v.pause();
                v.currentTime = +b.dataset.at + 0.5;
            }""", index)
            page.wait_for_function("([t, k]) => document.querySelector('#current').textContent === t && document.querySelector('#keys').textContent === k", arg=[title, keys], timeout=5000)
            lines.append(f"step {index + 1}: HUD OK: {title} | {keys}")
        # HUD title truncation check on the fixed step (index 12, card 13) and all cards.
        page.evaluate("""() => {
            const b = [...document.querySelectorAll('aside button')][12];
            b.click(); v.pause(); v.currentTime = +b.dataset.at + 0.5;
            b.scrollIntoView({block: 'nearest', inline: 'center'});
        }""")
        page.wait_for_function("document.querySelector('#current').textContent === '压出 0.16 米椭圆纵深'")
        layout = page.evaluate("""() => {
            const aside = document.querySelector('aside').getBoundingClientRect();
            const b = [...document.querySelectorAll('aside button')][12];
            const r = b.getBoundingClientRect();
            const span = b.querySelector('span');
            return {
                title: document.querySelector('#current').textContent,
                currentOverflow: document.querySelector('#current').scrollWidth - document.querySelector('#current').clientWidth,
                selectedOverflow: span.scrollWidth - span.clientWidth,
                card: [r.left, r.right], aside: [aside.left, aside.right],
                clipped: []
            }
        }""")
        all_clipped = page.evaluate("""() => [...document.querySelectorAll('aside button span, #current')]
            .filter(el => el.scrollWidth > el.clientWidth + 1)
            .map(el => [el.textContent, el.scrollWidth, el.clientWidth])""")
        lines.append('HUD layout: ' + json.dumps(layout, ensure_ascii=False))
        lines.append('Elements with horizontal overflow: ' + json.dumps(all_clipped, ensure_ascii=False))
        # Wait for the decoded video frame at the selected step and capture the page.
        page.wait_for_function("!v.seeking")
        page.screenshot(path=str(args.out / 'web_hud_d.png'))
        browser.close()
    print('\n'.join(lines))


if __name__ == '__main__':
    main()