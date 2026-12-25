#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""顶栏几何探针：把"排列异常"变成可比的数字。

对给定仓库根目录构建静态站，在多个窗口宽度下测量顶栏三段（品牌 / 主链接 / 文档菜单）：
  * 是否出现整页横向滚动；
  * 每个主链接是否完整落在视口内（最后一项 Arachne 作品最容易被裁掉）；
  * 主链接与文档菜单是否有矩形相交（旧规则用绝对定位把菜单压在主链接那一行上）；
  * 主链接占几行。
每档宽度同时截一张顶栏图片，输出 JSON 供前后对照。

    python3 tools/site_header_probe.py --label after
    python3 tools/site_header_probe.py --root /path/to/old --label before --out docs/media/evidence/site-header

有任一档不通过时以非零退出，可直接当作门禁使用。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "engine"))

import site_build  # noqa: E402
from toolchain import launch_browser  # noqa: E402

WIDTHS = (1440, 1280, 1100, 1024, 980, 900, 820, 768, 640, 480, 390)
MEASURE = """() => {
  const header = document.querySelector('header.top');
  if (!header) return {missing: 'header.top'};
  const prim = document.querySelector('.nav-primary');
  const docs = document.querySelector('.nav-docs');
  if (!prim) return {missing: '.nav-primary'};
  const links = [...prim.querySelectorAll('a')];
  const rect = el => { const r = el.getBoundingClientRect();
    return {l: Math.round(r.left), r: Math.round(r.right), t: Math.round(r.top), b: Math.round(r.bottom)}; };
  const brand = rect(document.querySelector('.brand'));
  const primBox = rect(prim);
  const docsBox = docs ? rect(docs) : null;
  const linkBoxes = links.map(a => ({label: a.textContent.trim(), ...rect(a)}));
  const rows = [...new Set(linkBoxes.map(b => b.t))].length;
  // 品牌被夹在主链接的两行之间，是"内部先断行"留下的错位特征。
  const firstLinkTop = Math.min(...linkBoxes.map(b => b.t));
  const sandwiched = linkBoxes.length > 0 && brand.b > firstLinkTop + 0.5 && brand.t < firstLinkTop;
  const clientW = document.documentElement.clientWidth;
  const hits = [];
  for (const b of linkBoxes) {
    if (b.r > clientW + 0.5 || b.l < -0.5) hits.push('clip:' + b.label);
    if (docsBox && b.r > docsBox.l + 0.5 && b.b > docsBox.t + 0.5 && b.t < docsBox.b - 0.5) {
      hits.push('overlap:' + b.label);
    }
    if (b.r > brand.r + 0.5 && b.b > brand.t + 0.5 && b.t < brand.b - 0.5 && b.l < brand.r) {
      hits.push('brand:' + b.label);
    }
  }
  if (sandwiched) hits.push('brand-between-link-rows');
  return {
    rows, clientW,
    scrollW: document.documentElement.scrollWidth,
    overflowX: document.documentElement.scrollWidth > clientW,
    headerH: Math.round(header.getBoundingClientRect().height),
    brand, primBox, docsBox, links: linkBoxes, hits,
  };
}"""


def build_site(root, label):
    out_dir = ROOT / "build" / "site-header" / label / "site"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    files = site_build.build(root, use_releases=False)
    for name, data in files.items():
        target = out_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return out_dir


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(ROOT), help="仓库根目录（默认本仓库）")
    ap.add_argument("--label", default="after", help="写入文件名/目录用的标签，例如 before / after")
    ap.add_argument("--out", default="docs/media/evidence/site-header", help="证据目录（相对仓库根）")
    ap.add_argument("--page", default="index.html", help="被测页面（相对站点根）")
    ap.add_argument("--widths", default=",".join(str(w) for w in WIDTHS))
    ap.add_argument("--browser", default=None, help="Chromium 可执行文件或 channel（默认按 toolchain 查找）")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    site_dir = build_site(root, args.label)
    out_dir = root / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    widths = [int(w) for w in args.widths.split(",") if w.strip()]

    from playwright.sync_api import sync_playwright
    report = {"label": args.label, "root": str(root), "page": args.page, "widths": [], "failed": []}
    with sync_playwright() as pw:
        browser = launch_browser(pw, args.browser)
        for width in widths:
            page = browser.new_page(viewport={"width": width, "height": 900})
            page.goto((site_dir / args.page).resolve().as_uri(), wait_until="load")
            data = page.evaluate(MEASURE)
            shot = out_dir / f"{args.label}-{width}.webp"
            raw = out_dir / f".{args.label}-{width}.png"
            page.screenshot(path=str(raw), clip={"x": 0, "y": 0, "width": width, "height": 120})
            page.close()
            # 仓库只跟踪 WebP 证据图（.gitignore 忽略 *.png）；没有 Pillow 时退回 PNG 并提示。
            try:
                from PIL import Image
                with Image.open(raw) as img:
                    img.save(shot, "WEBP", quality=88, method=6)
                raw.unlink()
            except ImportError:
                shot = raw.with_suffix(".png")
                raw.rename(shot)
            problems = list(data.get("hits") or [])
            if data.get("overflowX"):
                problems.append(f"overflowX:{data['scrollW']}>{data['clientW']}")
            if data.get("missing"):
                problems.append(data["missing"])
            entry = {"width": width, **data, "problems": problems, "screenshot": os.path.relpath(shot, root)}
            report["widths"].append(entry)
            if problems:
                report["failed"].append({"width": width, "problems": problems})
            flag = "FAIL" if problems else "PASS"
            rows = data.get("rows")
            print(f"{width:5d} {flag} rows={rows} headerH={data.get('headerH')} "
                  f"scrollW={data.get('scrollW')} {'; '.join(problems)}")
        browser.close()

    json_path = out_dir / f"{args.label}.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"evidence: {os.path.relpath(json_path, root)} · screenshots: {os.path.relpath(out_dir, root)}/{args.label}-*.webp")
    if report["failed"]:
        print(f"FAILED at {len(report['failed'])}/{len(widths)} widths")
        return 1
    print(f"all {len(widths)} widths pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())