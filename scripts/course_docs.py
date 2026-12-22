"""List explicitly indexed course documentation, without a tracked generated list."""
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
            if path.name == 'DOCS.md' or path.suffix.lower() not in {'.md', '.txt'} or not path.is_file():
                raise ValueError(f'{index}: missing or invalid document: {target}')
            path = path.resolve()
            if path in seen:
                raise ValueError(f'{index}: duplicate document: {target}')
            seen.add(path)
            records.append((path, status, title, purpose))
        indexes.append(index.resolve())
    return tuple(indexes), tuple(records)


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    _, records = discover(root)
    print('\n'.join(f'{path.relative_to(root).as_posix()}\t{status}\t{title}：{purpose}'
                    for path, status, title, purpose in records))
