"""Materialize or verify the pinned visual-only submission (originals plus two locked vendor files).

Run without arguments to verify offline. --fetch fills missing original text from GitHub;
it deliberately does not fetch audio, video, assets or unrelated benchmark submissions.
"""
import argparse,base64,hashlib,json,pathlib,subprocess
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

ROOT=pathlib.Path(__file__).resolve().parent
REF='c083134787cb132a1cf887357833838cd430ae6f'
REPO='Wendystar0628/AI-All-Round-Bench'
BASE='archives/aesthetics/Claude/Opus5.6/秋庭观星画室/submission'
DIR=ROOT/'submission'
P=argparse.ArgumentParser(description=__doc__);P.add_argument('--fetch',action='store_true');A=P.parse_args()
LICENSE_SHA='cf7267c4adf4ff756bc759dddeeb9ed391ce2898'

def git_blob(b):
 return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest()

def curl(url):
 return subprocess.check_output(['curl','-fsSL','--connect-timeout','10','--max-time','30',url])

def original(path,digest):
 api=f'https://api.github.com/repos/{REPO}/git/blobs/{digest}'
 try:
  reply=json.loads(curl(api)); assert reply['encoding']=='base64'
  return base64.b64decode(reply['content'])
 except (subprocess.CalledProcessError,KeyError,ValueError,AssertionError):
  return curl(f'https://raw.githubusercontent.com/{REPO}/{REF}/{quote(path)}')

def read_verified(dst,path,digest):
 if dst.is_file() and git_blob(dst.read_bytes())==digest:
  return dst.read_bytes()
 if not A.fetch: raise RuntimeError(f'Original missing or hash differs: {dst}')
 b=original(path,digest)
 assert git_blob(b)==digest,path
 dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(b)
 return b

def details(b):
 return {'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)}

def save(entry):
 path,digest=entry['p'],entry['sha']
 assert (path in ('index.html','style.css') or (path.startswith('src/') and path.endswith('.js'))) and '..' not in path.split('/')
 b=read_verified(DIR/path,f'{BASE}/{path}',digest)
 return path,dict(gitBlob=digest,**details(b))

expected=json.loads((ROOT/'expected-files.json').read_text())
with ThreadPoolExecutor(4) as pool: files=dict(pool.map(save,expected))
license_details=read_verified(ROOT/'LICENSE.upstream','LICENSE',LICENSE_SHA)
deps=json.loads((ROOT/'deps/package-lock.json').read_text())['packages']['node_modules/three']
vendor={}
for name in ('three.module.js','three.core.js'):
 p=DIR/'vendor'/name
 npm_file=ROOT/'deps'/'node_modules'/'three'/'build'/name
 if npm_file.is_file():
  b=npm_file.read_bytes()
  if not p.is_file() and A.fetch: p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
  assert p.read_bytes()==b,name
 vendor[name]=details(p.read_bytes())
manifest=dict(sourceCommit=REF,sourceRoot=BASE,repo=REPO,srcTree='03ead6cad17c92b6fbb047c303c9c2ae044b8f4b',files=files,upstreamLicense=dict(gitBlob=LICENSE_SHA,**details(license_details)),compatibility=dict(reason='No vendor directory in the pinned submission; fallback package is not claimed as the original vendor bytes.',package=deps,files=vendor),scope='Only allowlisted source and browser-displayed original visual output, no audio or underlying protected music.')
print(json.dumps(manifest,ensure_ascii=False,indent=2))
