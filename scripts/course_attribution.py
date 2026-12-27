"""Course credits are site metadata, not modeling/lesson inputs.

A creator identifies who performed the original modeling, while contributors
record scoped changes or checks. A commit author is not evidence for an AI model.
Unrecorded identities/models are deliberately left unknown; a missing course
never gets an inferred model. No source lesson/movie is changed by sync.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import sys

import course_catalog

INDEX = 'courses/attribution.json'
SCHEMA = 1
ROLES = frozenset(('modeling_revision','teaching_presentation','engineering','verification','source_registration','source_revision'))
ROOT = Path(__file__).resolve().parents[1]


def default_record():
    return {'creators': [], 'contributors': [], 'evidence': []}


def _text(v, field, *, limit=500):
    if not isinstance(v, str) or not v.strip() or v != v.strip() or len(v)>limit or any(ord(c)<32 for c in v):
        raise ValueError(f'{field}: expected nonempty single-line public text (max {limit})')
    # Public metadata should not accidentally include machine-local paths.
    if re.search(r'(^|\s)(?:/workspace/|/home/|/tmp/|[A-Za-z]:[\\/])',v):
        raise ValueError(f'{field}: use a public evidence reference, not a private path')
    return v


def _person(row, where, *, contributor):
    permitted={'name','model','source','note','commit'} | ({'role'} if contributor else set())
    required={'name','model','source'} | ({'role'} if contributor else set())
    if not isinstance(row,dict) or not required <= set(row) <= permitted:
        raise ValueError(f'{where}: invalid credit record fields')
    _text(row['name'],where+'.name',limit=100)
    if row['model'] is not None:
        _text(row['model'],where+'.model',limit=100)
    _text(row['source'],where+'.source')
    if 'note' in row: _text(row['note'],where+'.note')
    if 'commit' in row and (not isinstance(row['commit'],str) or not re.fullmatch(r'[0-9a-f]{40}',row['commit'])):
        raise ValueError(f'{where}: commit must be a full lowercase Git SHA')
    if contributor and (not isinstance(row['role'],str) or row['role'] not in ROLES):
        raise ValueError(f'{where}: invalid contribution role')
    return row


def validate(data, known_ids, origin=INDEX):
    if not isinstance(data,dict) or set(data)!={'schema','records'} or type(data['schema']) is not int or data['schema']!=SCHEMA or not isinstance(data['records'],dict):
        raise ValueError(f'{origin}: expected schema 1 and records object')
    ids=set(known_ids)
    result={}
    for cid,row in data['records'].items():
        if cid not in ids:
            raise ValueError(f'{origin}: unknown course/work {cid!r}; do not silently discard credits')
        if not isinstance(row,dict) or set(row)!={'creators','contributors','evidence'}:
            raise ValueError(f'{origin}: {cid}: expected creators/contributors/evidence lists')
        for key in ('creators','contributors','evidence'):
            if not isinstance(row[key],list): raise ValueError(f'{cid}.{key}: must be a list')
        for key in ('creators','contributors'):
            seen=set()
            for i,r in enumerate(row[key]):
                _person(r,f'{cid}.{key}[{i}]',contributor=key=='contributors')
                signature=json.dumps(r,sort_keys=True,ensure_ascii=False)
                if signature in seen: raise ValueError(f'{cid}.{key}: duplicate credit')
                seen.add(signature)
        for i,e in enumerate(row['evidence']): _text(e,f'{cid}.evidence[{i}]')
        result[cid]=row
    # Unregistered courses are shown as unknown instead of inferred from git.
    return {cid:result.get(cid,default_record()) for cid in sorted(ids)}


def load(root, known_ids, rel=INDEX):
    p=Path(root)/rel
    if not p.is_file(): return {cid:default_record() for cid in sorted(set(known_ids))}
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result: raise ValueError(f'duplicate credit field {key!r}')
            result[key]=value
        return result
    try: data=json.loads(p.read_text(encoding='utf-8'),object_pairs_hook=unique)
    except (OSError,ValueError) as e: raise ValueError(f'{rel}: cannot read credit index') from e
    return validate(data,known_ids,rel)


def ids_for_root(root):
    root=Path(root); courses=root/'courses'
    # Include on-disk archived/unregistered sources as well; preserving credits
    # for a retired course does not publish the course or change its manifest.
    ids={p.stem for p in course_catalog.source_paths(courses)}
    ids.update(p.stem for p in courses.glob('*/*.json') if p.stem==p.parent.name)
    gallery=root/'docs/media/arachne/catalog.json'
    if gallery.is_file(): ids.update(x['id'] for x in json.loads(gallery.read_text(encoding='utf-8'))['works'])
    return ids


def sync(root):
    root=Path(root);p=root/INDEX
    rows=load(root,ids_for_root(root));p.parent.mkdir(parents=True,exist_ok=True)
    result={'schema':SCHEMA,'records':rows}
    p.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return rows


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',type=Path,default=ROOT);ap.add_argument('--sync',action='store_true',help='add explicit empty rows; retain all existing credits');args=ap.parse_args(argv)
    ids=ids_for_root(args.root);rows=sync(args.root) if args.sync else load(args.root,ids)
    print(json.dumps({'entries':len(rows),'knownCreators':sum(bool(x['creators']) for x in rows.values()),'knownCreatorModels':sum(any(p['model'] is not None for p in x['creators']) for x in rows.values())},ensure_ascii=False))
    return 0

if __name__=='__main__': sys.exit(main())
