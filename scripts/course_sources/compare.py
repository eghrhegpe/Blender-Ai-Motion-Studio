"""Compare geometry candidates across pinned lessons without executing their JS."""
import argparse
import json
from decimal import Decimal
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.import_source import ROOT, SOURCES, fetch, scan_patterns
from . import practice


def exercise(lessons):
    by_id = {s.get('adapter'): rows for s, rows in lessons}
    example = next((r for r in by_id.get('opus-atelier', [])
                    if r['kind'] == 'spacing' and r['parameters']['count'] == 12), None)
    target = next((r for r in by_id.get('opus-park', [])
                   if r['file'] == 'gen/models.mjs' and r['start']['line'] == 56
                   and r['parameters'].get('layout', {}).get('mode') == 'fixed'), None)
    if not example or not target:
        return ''
    p = target['parameters']
    template = (SOURCES / 'ring.html').read_text(encoding='utf-8')
    checker = (SOURCES / 'check_seats.py.in').read_text(encoding='utf-8')
    template = template.replace('@checker', escape(checker))
    return (template.replace('@source', escape(example['excerpt']))
            .replace('@count', str(p['count'])).replace('@radius', str(p['layout']['radius'])))


def wheel_exercise(lessons):
    for source, rows in lessons:
        if source.get('adapter') != 'opus-park':
            continue
        for row in rows:
            params = row['parameters']
            layout = params.get('layout', {})
            if (row['file'] != 'gen/models.mjs' or row['start']['line'] != 68
                    or layout.get('mode') != 'radial'):
                continue
            inner, stop, delta = (Decimal(str(layout[k])) for k in ('start', 'stop', 'delta'))
            if not (0 < delta < stop - inner):
                continue
            # Count samples strictly below the exclusive upper bound.
            samples = int(((stop - inner) / delta).to_integral_value(rounding='ROUND_CEILING'))
            outer = inner + (samples - 1) * delta
            count = params['count']
            values = dict(count=count, angle=360 / count, inner=inner, stop=stop,
                          delta=delta, samples=samples, last=samples - 1, outer=outer,
                          center=(inner + outer) / 2, length=outer - inner)
            html = (SOURCES / 'wheel.html').read_text(encoding='utf-8')
            checker = (SOURCES / 'check_wheel.py.in').read_text(encoding='utf-8')
            html = html.replace('@checker', escape(checker))
            for key, value in values.items():
                html = html.replace('@' + key, str(value))
            return html
    return ''


def render(lessons):
    parts = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             f'<title>跨课程几何对照</title><style>{practice.STYLE}</style>',
             '<h1>跨课程几何对照</h1><p>先比较每圈的份数和角度，再观察半径是否变化。相同公式可以用于不同的几何构造。</p>']
    parts.append(exercise(lessons))
    parts.append(wheel_exercise(lessons))
    for kind, label in [('spacing', '整圈等角分布'), ('angular', '轴角旋转'), ('projection', '余弦投影')]:
        groups = [(source, [r for r in rows if r['kind'] == kind]) for source, rows in lessons]
        hits = sum(bool(rows) for _, rows in groups)
        if not hits:
            continue
        parts.append(f'<h2>{label} · {hits} 门课程</h2>')
        for source, rows in groups:
            if not rows:
                continue
            parts.append(f'<h3>{escape(source["title"])} · {len(rows)} 处</h3>')
            if kind == 'spacing':
                steps = sorted({r['parameters']['count'] for r in rows})
                parts.append('、'.join(f'{n} 等分（每步 {360/n:.4g}°）' for n in steps))
            parts.append(practice.examples(rows, source))
    return ''.join(parts) + '</html>'


def compare_sources(offline=False, *, verify=None):
    lessons = []
    for cid in ('opus-atelier', 'opus-park'):
        source = json.loads((SOURCES / f'{cid}.json').read_text(encoding='utf-8'))
        cache = ROOT / 'build' / cid / 'source' / source['revision']
        fetch(source, cache, offline)
        rows = scan_patterns(SOURCES, cache, sorted(source['files']))
        lessons.append((source, rows))
    output = ROOT / 'build' / 'source-comparison.html'
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        candidate = Path(folder) / output.name
        candidate.write_text(render(lessons), encoding='utf-8')
        if verify is not None:
            verify(candidate)
        candidate.replace(output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    print(compare_sources(args.offline))


if __name__ == '__main__':
    main()
