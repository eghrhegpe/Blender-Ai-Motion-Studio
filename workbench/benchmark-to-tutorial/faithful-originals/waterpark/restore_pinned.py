"""Materialize only the 14 pinned visual software blobs; no sound/media downloads or guessed deps."""
import base64, concurrent.futures,hashlib,json,pathlib,subprocess
root=pathlib.Path(__file__).resolve().parent
man=json.loads((root/'source-manifest.json').read_text());repo=man['repo'];out=root/'original';out.mkdir(exist_ok=True)
def get(e):
 p=(out/e['path']).resolve()
 assert p.is_relative_to(out.resolve()) and p.suffix in {'.html','.css','.js','.txt'}
 if p.exists():b=p.read_bytes()
 else:
  q=json.loads(subprocess.check_output(['curl','-fsSL','--retry','2','--max-time','30','https://api.github.com/repos/'+repo+'/git/blobs/'+e['gitBlobSha']]))
  assert q['sha']==e['gitBlobSha'] and q['encoding']=='base64'
  b=base64.b64decode(q['content'])
 assert len(b)==e['bytes'] and hashlib.sha256(b).hexdigest()==e['sha256'] and hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==e['gitBlobSha']
 if not p.exists():p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
 return e['path']
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
 print('VERIFIED',list(ex.map(get,man['files'])))
