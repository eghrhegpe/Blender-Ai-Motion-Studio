"""Verify a fresh, content-addressed source lesson and describe its immutable Release."""
from argparse import ArgumentParser
import json
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import course_artifacts as ca
import releases_index as ri
from migrate_artifact_releases import REPO, meta, release_assets, match


def prepare(cid, version, folder, root=ROOT):
    folder = Path(folder)
    names = ca.source_package_names(cid, version)
    viewer = ca.source_viewer_roles(version)
    if set(p.name for p in folder.iterdir()) != names:
        raise ValueError("source package must contain exactly the reviewed files")
    entry = dict(kind=ca.SOURCE_VIEWER_KIND, course=cid, version=version,
                 source=dict(kind="github-release", repo=REPO, tag=ri.tag_name(cid, version)),
                 viewer=viewer, assets={n: meta(folder / n) for n in sorted(names)},
                 attachments=sorted(names - set(viewer.values())))
    ca.validate_manifest({"schema": 1, "artifacts": [entry]})
    course = ca.verify_source_package(root, entry, folder)
    if folder.name != entry["assets"]["checksums.json"]["sha256"]:
        raise ValueError("package directory must be the actual checksums.json digest")
    return entry, course


def smoke(folder, course):
    from playwright.sync_api import sync_playwright
    evidence = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("BAMS_SOURCE_CHROMIUM", "/usr/bin/chromium") or None,
            args=["--enable-unsafe-swiftshader"])
        try:
            for width in (390, 1280):
                page = browser.new_page(viewport={"width": width, "height": 900}, service_workers="block", offline=True)
                errors, remote = [], []
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.on("request", lambda req: remote.append(req.url) if req.url.startswith(("http:", "https:")) else None)
                page.goto((folder / "index.html").as_uri())
                if page.locator("h1").count() != 1:
                    raise ValueError("missing source lesson index title")
                for lesson in course["pages"]:
                    link = page.locator("a").filter(has_text=lesson["title"])
                    if link.count() != 1 or link.get_attribute("href") != lesson["file"]:
                        raise ValueError("source lesson index does not link the declared page")
                    link.click()
                    if page.url != (folder / lesson["file"]).as_uri():
                        raise ValueError("lesson link navigated away")
                    image = page.locator("main > img" if lesson["file"] == "lesson.html" else "figure img")
                    image.evaluate("img => img.decode()")
                    before = page.locator("small").first.inner_text()
                    next_btn = page.locator("#next")
                    if len(lesson["steps"]) > 1:
                        next_btn.click()
                        image.evaluate("img => img.decode()")
                        after = page.locator("small").first.inner_text()
                        if before == after:
                            raise ValueError("next step did not change the viewer")
                        page.locator("#prev").click()
                        image.evaluate("img => img.decode()")
                    if page.evaluate("document.documentElement.scrollWidth > innerWidth + 2"):
                        raise ValueError(f"lesson horizontal overflow at {width}px")
                    evidence.append({"width": width, "page": lesson["file"], "steps": len(lesson["steps"])})
                    page.go_back()
                if "preview" in course:
                    proof = course["preview"]
                    page.goto((folder / proof["file"]).as_uri())
                    size = page.locator("img").evaluate(
                        "async img => { await img.decode(); return [img.naturalWidth,img.naturalHeight]; }")
                    if size != [proof["width"], proof["height"]]:
                        raise ValueError("source preview browser dimensions disagree with receipt")
                    evidence.append({"width": width, "page": proof["file"], "imageSize": size})
                page.close()
                if errors or remote:
                    raise ValueError(f"source lesson offline browser errors: {errors}; remote requests: {remote}")
        finally:
            browser.close()
    return evidence


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("course", choices=sorted(ca.SOURCE_ADAPTER_FILES))
    p.add_argument("version")
    p.add_argument("folder", type=Path)
    p.add_argument("--entry", required=True, type=Path)
    p.add_argument("--check-release", type=Path, help="verify GitHub release API JSON against exact prepared asset set")
    p.add_argument("--browser", action="store_true")
    a = p.parse_args()
    if a.check_release:
        entry = json.loads(a.entry.read_text(encoding="utf-8"))
        tag = ri.tag_name(a.course, a.version)
        observed = json.loads(a.check_release.read_text(encoding="utf-8"))
        assets = release_assets(observed, tag)
        if set(assets) != set(entry["assets"]) or not all(match(assets[k], v) for k,v in entry["assets"].items()):
            raise ValueError("Release assets do not exactly match the verified package")
        print("Release digest/size inventory verified", flush=True)
        return
    entry, course = prepare(a.course, a.version, a.folder)
    if a.browser:
        print(json.dumps({"browser": smoke(a.folder.resolve(), course)}, ensure_ascii=False), flush=True)
    a.entry.write_text(json.dumps(entry, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print("Source-only package verified:", a.entry)


if __name__ == "__main__":
    main()
