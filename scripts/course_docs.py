"""Discover course and independent media evidence docs; never write an index."""
import argparse
import re
from pathlib import Path

ROW = re.compile(r'^\|\s*\[([^\]]+)\]\(([A-Za-z0-9_./-]+)\)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$')
STATUSES = {'当前事实源', '当前手册', '历史快照', '历史基线', '研究资料', '实验记录', '原始证据'}
HEADER = ('| 文档 | 状态 | 职责 |', '| --- | --- | --- |')


def discover(root):
    courses = Path(root) / 'courses'
    indexes, records, seen = [], [], set()
    for index in sorted(courses.glob('*/DOCS.md')):
        if courses.is_symlink() or index.is_symlink() or index.parent.is_symlink():
            raise ValueError(f'{index}: symlink index')
        if not index.is_file():
            raise ValueError(f'{index}: expected a regular file')
        lines = [line.strip() for line in index.read_text(encoding='utf8').splitlines() if line.strip()]
        if len(lines) < 4 or not lines[0].startswith('# ') or tuple(lines[1:3]) != HEADER:
            raise ValueError(f'{index}: expected heading and non-empty three-column index')
        for line in lines[3:]:
            match = ROW.fullmatch(line)
            if not match:
                raise ValueError(f'{index}: invalid row: {line}')
            title, target, status, purpose = match.groups()
            if status not in STATUSES or not title.strip() or not purpose.strip():
                raise ValueError(f'{index}: invalid status/title/purpose: {line}')
            parts = target.split('/')
            if any(part in ('', '.', '..') for part in parts):
                raise ValueError(f'{index}: unsafe path: {target}')
            path = index.parent
            for part in parts:
                path = path / part
                if path.is_symlink():
                    raise ValueError(f'{index}: symlink target: {target}')
            if path.name == 'DOCS.md' or path.suffix.lower() not in {'.md', '.txt'} or not path.is_file() or path.samefile(index):
                raise ValueError(f'{index}: missing or invalid document: {target}')
            path = path.resolve()
            if path in seen:
                raise ValueError(f'{index}: duplicate document: {target}')
            seen.add(path)
            records.append((path, status, title, purpose))
        indexes.append(index.resolve())
    return tuple(indexes), tuple(records)


def discover_media_reports(root):
    """Only explicit report-*.md files with a valid lifecycle, never raw assets."""
    folder = Path(root) / 'docs' / 'media' / 'evidence'
    records = []
    for path in sorted(folder.glob('report-*.md')):
        if (path.is_symlink() or any(p.is_symlink() for p in (folder, folder.parent, folder.parent.parent))
                or not path.is_file() or not re.fullmatch(r'report-[a-z0-9][a-z0-9-]*\.md', path.name)):
            raise ValueError(f'{path}: invalid media report path')
        lines = [line.strip() for line in path.read_text(encoding='utf8').splitlines() if line.strip()]
        if (len(lines) < 3 or not lines[0].startswith('# ') or not lines[0][2:].strip()
                or not (lines[1] == '> 实验记录' or lines[1].startswith('> 实验记录 · '))):
            raise ValueError(f'{path}: expected title, explicit experiment status and content')
        records.append((path.resolve(), '实验记录', lines[0][2:].strip(), lines[1][2:]))
    return tuple(records)


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--media', action='store_true', help='list independent evidence reports')
    args = parser.parse_args()
    records = discover_media_reports(root) if args.media else discover(root)[1]
    print('\n'.join(f'{path.relative_to(root).as_posix()}\t{status}\t{title}：{purpose}'
                    for path, status, title, purpose in records))
