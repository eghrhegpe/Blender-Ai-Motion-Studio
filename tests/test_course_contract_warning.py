# test-suite: unit
"""末章没写 expect 时，`studio.py check` 必须给出警告。

几何正确性只由章末 `expect` 校验；课程迭代时最常见的失误是改了尺寸、加了步骤，
前面的章还在旧契约上，末章却从来没有任何契约。构建会照常成功，片子也照常出，
但"改完还对不对"没有东西能回答——这条警告就是提示作者补上末态契约。
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import course_check  # noqa: E402


def write_course(directory, chapters):
    path = Path(directory) / 'sample' / 'sample.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'title': '样例', 'chapters': chapters}, ensure_ascii=False), encoding='utf-8')
    return path


class FinalContractWarningTest(unittest.TestCase):
    def test_last_chapter_without_expect_warns(self):
        with tempfile.TemporaryDirectory() as directory:
            source = write_course(directory, [
                {'title': '起形', 'expect': {'主体': {'size': [2, 2, 1]}},
                 'steps': [{'cmd': 'ADD', 'title': '添加方块', 'object': '主体'},
                           {'cmd': 'S Z 0.5', 'title': '压薄'}]},
                {'title': '收边', 'steps': [{'cmd': 'S 2', 'title': '再放大一倍'}]},
            ])
            report = course_check.check_course(source)
        self.assertTrue(report['ok'], report['message'])
        messages = [w['message'] for w in report['warnings']]
        self.assertTrue(any('末章' in m and 'expect' in m for m in messages), messages)

    def test_last_chapter_with_expect_is_quiet(self):
        with tempfile.TemporaryDirectory() as directory:
            source = write_course(directory, [
                {'title': '起形', 'expect': {'主体': {'size': [2, 2, 1]}},
                 'steps': [{'cmd': 'ADD', 'title': '添加方块', 'object': '主体'},
                           {'cmd': 'S Z 0.5', 'title': '压薄'}]},
                {'title': '收边', 'expect': {'主体': {'size': [4, 2, 2]}},
                 'steps': [{'cmd': 'S 2', 'title': '再放大一倍'}]},
            ])
            report = course_check.check_course(source)
        self.assertTrue(report['ok'], report['message'])
        self.assertEqual([w['message'] for w in report['warnings']], [])


if __name__ == '__main__':
    unittest.main()