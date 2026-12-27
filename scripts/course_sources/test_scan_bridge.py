"""Exercise the importer with the real Node scanner after npm ci."""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from scripts.import_source import ROOT, SOURCES, scan_patterns
from scripts.course_sources.compare import render, wheel_exercise


class ScanBridgeTest(unittest.TestCase):
    def test_noop_launcher_cannot_publish_a_page(self):
        from scripts.course_sources import compare
        from scripts.course_sources.verify import run_blender_checks

        with tempfile.TemporaryDirectory() as folder, patch.object(compare, 'ROOT', Path(folder)), \
                patch.object(compare, 'fetch'), patch.object(compare, 'scan_patterns', return_value=[]):
            windows = os.name == 'nt'
            launcher = Path(folder) / ('noop.cmd' if windows else 'noop')
            launcher.write_text('@exit /b 0\n' if windows else '#!/bin/sh\nexit 0\n', encoding='ascii')
            launcher.chmod(0o700)
            with self.assertRaisesRegex(ValueError, 'without confirming'):
                compare.compare_sources(True, verify=lambda page: run_blender_checks(page, str(launcher)))
            self.assertEqual(list((Path(folder) / 'build').iterdir()), [])

    def test_failed_verification_preserves_previous_page(self):
        from scripts.course_sources import compare
        with tempfile.TemporaryDirectory() as folder, patch.object(compare, 'ROOT', Path(folder)), \
                patch.object(compare, 'fetch'), patch.object(compare, 'scan_patterns', return_value=[]):
            output = Path(folder) / 'build' / 'source-comparison.html'
            output.parent.mkdir()
            output.write_bytes(b'previous')

            def reject(candidate):
                self.assertIn('<html', candidate.read_text(encoding='utf-8'))
                raise ValueError('failed check')

            with self.assertRaisesRegex(ValueError, 'failed check'):
                compare.compare_sources(True, verify=reject)
            self.assertEqual(output.read_bytes(), b'previous')
            self.assertEqual(list(output.parent.iterdir()), [output])

    def test_studio_source_arguments(self):
        def studio(*args):
            return subprocess.run([sys.executable, ROOT / 'studio.py', *args],
                                  capture_output=True, timeout=15)

        help_result = studio('--help')
        self.assertEqual(help_result.returncode, 0)
        self.assertIn(b'compare-sources', help_result.stdout)
        for args in [('compare-sources', 'opus-park', '--offline'),
                     ('compare-sources', '--blender', 'unused'),
                     ('import-source', 'opus-park', '--check-blender'),
                     ('compare-sources', '--offline', '--encode', 'fast'),
                     ('import-source', '--offline'), ('build',)]:
            with self.subTest(args=args):
                result = studio(*args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertNotIn(b'Traceback', result.stderr)

    def test_wheel_excludes_stop(self):
        from html import unescape
        layout = dict(mode='radial', start=1.2, stop=2, delta=0.06)
        row = dict(file='gen/models.mjs', start=dict(line=68),
                   parameters=dict(count=8, layout=layout))
        lessons = [(dict(adapter='opus-park'), [row])]
        for delta, outer in [(0.06, '1.98'), (0.1, '1.9')]:
            layout['delta'] = delta
            page = wheel_exercise(lessons)
            checker = unescape(page.split('<pre id="wheel-code">')[1].split('</pre>')[0])
            self.assertIn('OUTER = ' + outer + '\n', checker)
            compile(checker, 'check_wheel.py', 'exec')
        layout['mode'] = 'fixed'
        self.assertEqual(wheel_exercise(lessons), '')

    def test_transfer_uses_scanned_radius(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder)
            (src / 'gen').mkdir()
            (src / 'gen/models.mjs').write_text(
                'for(let i=0;i<12;i++){const a=i/12*TAU;}' + '\n'*55 +
                'for(let i=0;i<4;i++){const a=i/4*TAU,x=Math.cos(a)*0.7,z=Math.sin(a)*0.7;}',
                encoding='utf-8')
            example, target = scan_patterns(SOURCES, src, ['gen/models.mjs'])
            meta = dict(repository='a/b', revision='a'*40, path='src', title='test')
            lessons = [(dict(meta, adapter='opus-atelier'), [example]),
                       (dict(meta, adapter='opus-park'), [target])]
            from html import unescape
            page = render(lessons)
            self.assertIn('const count = 4, radius = 0.7;', page)
            checker = unescape(page.split('<pre id="seat-check">')[1].split('</pre>')[0])
            self.assertIn('RADIUS = 0.7', checker)
            compile(checker, 'check_seats.py', 'exec')
            self.assertNotIn('id="ring"', render(lessons[:1]))

    def test_chinese_filename_and_title(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder)
            name = "圆环.js"
            (src / name).write_text("for(let i=0;i<6;i++){const a=i/6*TAU;}", encoding="utf-8")
            row, = scan_patterns(SOURCES, src, [name])
            self.assertEqual(row["file"], name)
            self.assertEqual(row["title"], "整圈等角采样")
            source = dict(repository="a/b", revision="a"*40, path="src", title="甲<1>")
            page = render([(source, [row, row]), (dict(source, title="乙"), [row])])
            self.assertIn("整圈等角分布 · 2 门课程", page)
            self.assertIn("甲&lt;1&gt; · 2 处", page)
            self.assertIn("6 等分（每步 60°）", page)
            self.assertEqual(page.count("#L1"), 3)
            self.assertNotIn("轴角旋转", page)
