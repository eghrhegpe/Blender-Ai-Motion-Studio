# test-suite: helper
import os
import sys
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from site_markdown import Markdown


class MarkdownLinkTest(unittest.TestCase):
    def test_image_with_parentheses_and_title(self):
        html = Markdown(lambda target, is_image: target).render('![demo](img/a(2).png "preview")')
        self.assertIn('src="img/a(2).png"', html)

    def test_link_destination_keeps_balanced_parentheses(self):
        url = "https://example.com/wiki/Guide_(with_parentheses)"
        html = Markdown(lambda target, is_image: target).render(f"[教程]({url})")

        self.assertEqual(html, f'<p><a href="{url}">教程</a></p>')


class MarkdownHeadingTest(unittest.TestCase):
    def test_trailing_hash_is_text_without_preceding_space(self):
        for source in ("# C#", "# C#   ", "# C# ###  "):
            with self.subTest(source=source):
                html = Markdown(lambda target, is_image: target).render(source)
                self.assertEqual(html, '<h1 id="c">C#</h1>')


if __name__ == "__main__":
    unittest.main()
