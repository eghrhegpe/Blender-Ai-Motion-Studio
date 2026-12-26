"""Optional input receipt for shared presentation. The legacy schema is unchanged.

Read the actual frozen studio dependency declaration without importing its CLI.
No local file path or output digest becomes part of the input fingerprint.
"""
import ast
import json
import argparse
import hashlib
from pathlib import Path
import re

HEX64 = re.compile(r'^[0-9a-f]{64}$')
HEX40 = re.compile(r'^[0-9a-f]{40}$')
KEYS = {'renderer','dependencies','v8_git_blob','v8_sha256'}

def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def safe_name(name):
    return isinstance(name,str) and re.fullmatch(r'(?:scripts|tools)/[A-Za-z0-9_]+\.(?:py|mjs|js|css)',name) is not None

def validate(mode):
    if mode is None:
        return
    if not isinstance(mode,dict) or set(mode)!=KEYS or mode['renderer']!='shared':
        raise ValueError('invalid shared presentation identity')
    deps=mode['dependencies']
    if not isinstance(deps,dict) or not deps or any(not safe_name(k) or not isinstance(v,str) or not HEX64.fullmatch(v) for k,v in deps.items()):
        raise ValueError('invalid shared presentation dependencies')
    if not isinstance(mode['v8_git_blob'],str) or not HEX40.fullmatch(mode['v8_git_blob']) or not isinstance(mode['v8_sha256'],str) or not HEX64.fullmatch(mode['v8_sha256']):
        raise ValueError('invalid shared V8 source identity')

def declaration(root):
    tree=ast.parse((Path(root)/'studio.py').read_text(encoding='utf8'))
    values={}
    for node in tree.body:
        if isinstance(node,ast.Assign):
            for key in node.targets:
                if isinstance(key,ast.Name) and key.id in ('SHARED_FILES','SHARED_PIN'):
                    if key.id in values:
                        raise ValueError('ambiguous shared dependency declaration')
                    values[key.id]=ast.literal_eval(node.value)
    names,pin=values.get('SHARED_FILES'),values.get('SHARED_PIN')
    if not isinstance(names,tuple) or not names or len(set(names))!=len(names) or not all(safe_name(n) for n in names) or not isinstance(pin,str) or not HEX40.fullmatch(pin):
        raise ValueError('missing or invalid shared presentation declaration')
    return names,pin

def compute(root,renderer='legacy',visuals=None):
    if renderer=='legacy':
        if visuals is not None:raise ValueError('V8 source only applies to shared presentation')
        return None
    if renderer!='shared' or visuals is None:raise ValueError('shared presentation requires exact pinned V8 source')
    root=Path(root).resolve();names,pin=declaration(root);deps={}
    for name in names:
        path=(root/name).resolve()
        if not path.is_relative_to(root) or not path.is_file():raise ValueError('missing shared presentation dependency '+name)
        deps[name]=digest(path)
    raw=Path(visuals).read_bytes();actual=hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
    if actual!=pin:raise ValueError('shared V8 source does not match exact pinned blob')
    value={'renderer':'shared','dependencies':deps,'v8_git_blob':pin,'v8_sha256':hashlib.sha256(raw).hexdigest()}
    validate(value);return value

def matching(receipt,identity):
    a,b=receipt.get('presentation'),identity.get('presentation')
    validate(a);validate(b)
    if a!=b:raise ValueError('receipt presentation does not match build identity')

# External V8 content is identified by the Git blob and independently by the
# observed SHA-256. New pins require a new verified digest, never a guessed one.
VERIFIED_V8_SHA256={
    "590ad52aaef95db5e66cc5150ce9d190803174a6":
        "c743901fddba0dcd85f8734dfe2b9b2fca0da8e8a861d4d1741e763de7b2fb13"
}

def selection(root,course):
    if not isinstance(course,str) or re.fullmatch(r"[a-z0-9][a-z0-9_-]*",course) is None:
        raise ValueError("invalid course for presentation selection")
    path=Path(root)/"courses"/course/"catalog-entry.json"
    if not path.is_file():return "legacy"
    data=json.loads(path.read_text(encoding="utf8"))
    mode=data.get("presentation","legacy")
    if mode not in ("legacy","shared"):raise ValueError("unknown course presentation")
    return mode

def selected_inputs(root,course):
    if selection(root,course)=="legacy":return None
    root=Path(root).resolve();names,pin=declaration(root)
    if pin not in VERIFIED_V8_SHA256:raise ValueError("shared V8 pin has no verified source SHA-256")
    deps={}
    for name in names:
        path=(root/name).resolve()
        if not path.is_relative_to(root) or not path.is_file():raise ValueError("missing shared presentation dependency "+name)
        deps[name]=digest(path)
    result={"renderer":"shared","dependencies":deps,"v8_git_blob":pin,"v8_sha256":VERIFIED_V8_SHA256[pin]}
    validate(result);return result

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("course");parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    ns=parser.parse_args();print(selection(ns.root,ns.course))
