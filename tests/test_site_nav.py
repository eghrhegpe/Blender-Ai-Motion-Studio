"""站点顶栏契约：一行三段（品牌 / 主链接 / 文档菜单），课程目录指代明确，
原生场景与其它题材并列在课程目录里，而不是单独占一个顶栏入口。

这组断言直接读仓库自身的 site.json 与真实构建产物，而不是 fixture：
顶栏顺序和命名是学习者的入口约定，改动必须在真实清单上成立。
"""
import json
import re
import unittest
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import site_build  # noqa: E402
from site_build_support import assert_rule  # noqa: E402


def _primary_links(html):
    block = re.search(r'<div class="nav-primary">(.*?)</div>', html, re.S)
    if not block:
        return []
    return [(m.group(1), m.group(2)) for m in re.finditer(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', block.group(1))]


class SiteNavContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = site_build.build(ROOT, use_releases=False)
        cls.index = cls.files["index.html"].decode("utf-8")
        cls.css = cls.files["site.css"].decode("utf-8")
        cls.manifest = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))

    def test_primary_order_keeps_learning_entries_only(self):
        labels = [label for _, label in _primary_links(self.index)]
        self.assertEqual(labels, ["首页", "全部课程", "知识中心", "作品实践"])

    def test_native_scenes_live_in_the_catalog_not_the_nav(self):
        # 场景也是教程：它在"全部课程"里作为一个题材，和器皿/家具/服饰并列。
        labels = [label for _, label in _primary_links(self.index)]
        self.assertFalse([label for label in labels if "rachne" in label or "场景" in label], labels)
        courses = self.files["courses/index.html"].decode("utf-8")
        self.assertIn('id="cat-scenes"', courses)
        self.assertIn('href="../arachne/n19/index.html"', courses)
        # 场景卡必须有封面图：只有文字的条目看起来像"没图的作品"。封面用合成的
        # 1200×675 cover.webp（和 Blender 课程同一套版式），4:3 的视口 poster 只作兜底。
        self.assertEqual(courses.count('class="card-cover scene-cover"'), 3)
        for wid in ("n19", "n20", "n21"):
            self.assertIn(f'docs/media/arachne/{wid}/cover.webp" alt=""', courses)
        # 每张卡有三个入口指向同一个锚点，去重后才是卡片顺序。
        links = re.findall(r'href="\.\./arachne/(n[0-9]{2,3})/index\.html"', courses)
        self.assertEqual(list(dict.fromkeys(links)), ["n19", "n20", "n21"])
        gallery = self.files["arachne/index.html"].decode("utf-8")
        self.assertIn('href="../courses/index.html"', gallery)
        self.assertEqual(re.findall(r'<article class="arachne-card" id="(n[0-9]+)"', gallery), ["n19", "n20", "n21"])
        # Each card打开自己的详情页，旧画廊地址只做索引，不再承载第二份内容。
        for wid in ("n19", "n20", "n21"):
            detail = self.files[f"arachne/{wid}/index.html"].decode("utf-8")
            self.assertIn(f'href="../../courses/index.html#cat-scenes"', detail)

    def test_course_catalog_label_names_its_referent(self):
        # 旧名"课程库"与"知识中心"并排时分不清指向课程目录还是概念文档。
        labels = [label for _, label in _primary_links(self.index)]
        self.assertNotIn("课程库", labels)
        courses = self.files["courses/index.html"].decode("utf-8")
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", courses, re.S)
        self.assertIsNotNone(h1)
        self.assertEqual(re.sub(r"<[^>]+>", "", h1.group(1)).strip(), "全部课程")

    def test_procedural_cards_show_a_cover(self):
        # 程序化成片是现成的素材，封面从成片里取帧做，不该再落回只有文字的占位壳。
        courses = self.files["courses/index.html"].decode("utf-8")
        for cid in ("n26-native-boots", "n28-native-sailor", "n29-native-pleated-skirt",
                    "n30-native-neckerchief", "n31-native-pleated-shorts"):
            card = re.search(rf'<article class="course-card"[^>]*>(?:(?!</article>).)*{re.escape(cid)}/index\.html(?:(?!</article>).)*</article>',
                             courses, re.S)
            self.assertIsNotNone(card, cid)
            self.assertNotIn("card-cover fallback", card.group(0), cid)
            self.assertIn(f"docs/media/covers/{cid}.webp", card.group(0), cid)

    def test_cards_with_their_own_material_show_a_cover(self):
        # 没有成片的 Blender 课也有素材：自己的渲染图、自己的预览片片头帧、自己的发布包封面。
        # 素材在仓库里，目录卡就不该落回只有文字的占位壳。
        courses = self.files["courses/index.html"].decode("utf-8")
        expected = {
            "umbrella": "docs/media/covers/umbrella.webp",
            "breakfast-tray": "docs/media/covers/breakfast-tray.webp",
            "sink": "docs/media/covers/sink.webp",
            "tap": "docs/media/covers/tap.webp",
            "study-scene": "docs/media/covers/study-scene.webp",
            "mug": "docs/media/covers/mug.webp",
            "chair": "docs/media/covers/chair.webp",
        }
        for cid, cover in expected.items():
            card = re.search(rf'<article class="course-card"[^>]*>(?:(?!</article>).)*{re.escape(cid)}/index\.html(?:(?!</article>).)*</article>',
                             courses, re.S)
            self.assertIsNotNone(card, cid)
            self.assertNotIn("card-cover fallback", card.group(0), cid)
            self.assertIn(cover, card.group(0), cid)

    def test_procedural_cards_say_which_engine_built_the_geometry(self):
        # "代码建模"统一之后，Arachne 课和 Blender 课在卡上长得一样；引擎必须单独占一个标签，
        # 否则只能从每门都相同的副标题句子里猜。标签只写引擎名（Arachne / Blender），
        # 加"脚本"两个字会让这张卡的三个标签在 272px 卡宽上多折一行。
        courses = self.files["courses/index.html"].decode("utf-8")
        expected = {
            "n26-native-boots": "Arachne",
            "n28-native-sailor": "Arachne",
            "n29-native-pleated-skirt": "Arachne",
            "n30-native-neckerchief": "Arachne",
            "n31-native-pleated-shorts": "Arachne",
            "quarry-procedural": "Blender",
        }
        for cid, chip in expected.items():
            card = re.search(rf'<article class="course-card"[^>]*>(?:(?!</article>).)*{re.escape(cid)}/index\.html(?:(?!</article>).)*</article>',
                             courses, re.S)
            self.assertIsNotNone(card, cid)
            chips = re.findall(r"<li>([^<]+)</li>", card.group(0))
            self.assertEqual(chips[0], chip, f"{cid} 的首个标签应为 {chip}，实际 {chips}")

    def test_every_course_cover_uses_one_aspect_ratio(self):
        # 换一张"带标题的成片首帧"当封面，不该让这张卡比同排的高出一截。
        # 之前 16/9 的标题帧规则盖住了课程页宽屏的 16/8，同排封面一个 152px 一个 135px。
        self.assertNotIn("16/8", self.css)
        self.assertNotRegex(self.css, r"title-frame-cover\{[^}]*aspect-ratio")
        assert_rule(self, self.css, ".card-cover", "aspect-ratio:16/9")

    def test_every_card_shows_its_name_in_the_body(self):
        # 标题帧封面上烧着课名，但缩略图里那行字只有 10px 左右；正文再藏掉标题，卡片就读不到课名，
        # 同一排还会出现"有的卡第一行是标题、有的是创建"。课名一律由正文给出。
        courses = self.files["courses/index.html"].decode("utf-8")
        cards = re.findall(r'<article class="course-card"[^>]*>.*?</article>', courses, re.S)
        self.assertGreater(len(cards), 20)
        for card in cards:
            self.assertNotIn("sr-only", card)
            self.assertRegex(card, r'<h3><a href="[^"]+">')

    def test_course_cards_keep_three_chips(self):
        # 版本数与跟练状态不是教学内容，放在灰色那行；标签固定三个（难度/步数/章数，或
        # 引擎/构建次数/交付物），窄卡宽下才不会因为"线上几个版本"多换一行。
        courses = self.files["courses/index.html"].decode("utf-8")
        cards = re.findall(r'<article class="course-card"[^>]*>.*?</article>', courses, re.S)
        self.assertGreater(len(cards), 20)
        for card in cards:
            chips = re.findall(r"<li>([^<]+)</li>", card)
            self.assertEqual(len(chips), 3, chips)
            for moved in ("个版本", "有跟练页"):
                self.assertFalse(any(moved in chip for chip in chips), (chips, moved))
            self.assertIn("card-meta", card)

    def test_docs_menus_live_inside_the_nav_row(self):
        header = re.search(r"<header class=\"top\">(.*?)</header>", self.index, re.S).group(1)
        nav = re.search(r"<nav[^>]*>(.*?)</nav>", header, re.S).group(1)
        self.assertIn('<div class="nav-docs">', nav)
        self.assertLess(nav.index('class="nav-primary"'), nav.index('class="nav-docs"'))

    def test_no_pinned_overlay_or_clipped_link_strip(self):
        # 旧规则在 ≤980px 把 .nav-docs 绝对定位到主链接那一行上方，并让 .nav-primary
        # 横向滚动，于是不同窗口宽度下顶栏在"一行/两行/被裁掉最后一项"之间跳。
        self.assertNotRegex(self.css, r"\.nav-docs\{[^}]*position:absolute")
        self.assertNotRegex(self.css, r"\.nav-primary\{[^}]*overflow-x:auto")
        self.assertNotIn(".nav-primary::-webkit-scrollbar", self.css)

    def test_single_nav_breakpoint(self):
        # 顶栏只允许一个窄屏断点；多个断点叠在一起是这次错位的直接原因。
        blocks = re.findall(r"@media\s*\(([^)]*)\)\s*\{", self.css)
        nav_breakpoints = set()
        for match in re.finditer(r"@media\s*\(([^)]*)\)", self.css):
            start = match.end()
            chunk = self.css[start:start + 900]
            if "header.top nav" in chunk or ".nav-primary" in chunk or ".nav-docs" in chunk:
                nav_breakpoints.add(match.group(1))
        self.assertLessEqual(len(nav_breakpoints), 1, nav_breakpoints)
        self.assertIn("max-width:720px", nav_breakpoints)
        self.assertGreater(len(blocks), 0)


if __name__ == "__main__":
    unittest.main()