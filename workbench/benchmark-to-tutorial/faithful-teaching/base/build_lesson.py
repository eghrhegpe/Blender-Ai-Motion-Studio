"""Produce reversible, limited copies of original starglobe author source.
Original sources retained unmodified in submission/. No mesh output is removed from a final state.
"""
from pathlib import Path
import re,json,hashlib,shutil
root=Path(__file__).parent
orig=root/'submission/src/scene/starglobe.js'; src=orig.read_text()
lines=src.splitlines()
start=next(i for i,l in enumerate(lines) if "b.save().T(X, y0, Z);" in l)
first=next(i for i,l in enumerate(lines) if "b.lathe([[0, 0.0]" in l)
second=next(i for i,l in enumerate(lines) if "b.lathe([[0.47, 0.19]" in l)
third=next(i for i,l in enumerate(lines) if "b.torus(r, 0.013" in l)
lotus=next(i for i,l in enumerate(lines) if "b.surf(6, 8" in l)
def parse(i):
 return json.loads(re.search(r'b\.lathe\((\[\[.*?\]\]), (\d+)\)',lines[i]).group(1)),int(re.search(r'b\.lathe\((\[\[.*?\]\]), (\d+)\)',lines[i]).group(2))
p8,n8=parse(first);p32,n32=parse(second)
assert n8==8 and n32==32
out=root/'lesson';out.mkdir(exist_ok=True)
# Node proof variants run real source prefix, returning its real batch after balance of outer save.
for name,index in [('plate',first),('column',second),('bands',third),('lotus',lotus)]:
 variant=lines[:index+1]+['  b.restore(); return b;','}']+lines[next(i for i,l in enumerate(lines) if l.startswith('// 刻着刻度')):]
 # prefix imports only, suffix retains helper functions (never executed)
 f=orig.with_name('teach-'+name+'.js');f.write_text('\n'.join(variant)+'\n')
 # full original render path uses early exit same variant, later main phases still native
 if (out/name).exists():shutil.rmtree(out/name)
 shutil.copytree(root/'submission',out/name,ignore=shutil.ignore_patterns('teach-*.js'))
 (out/name/'src/scene/starglobe.js').write_bytes(f.read_bytes())
# a parameter response exercise: change only segment count for first true lathe
text=lines[first].replace(']], 8);',']], 32);')
assert text != lines[first]
f=orig.with_name('teach-plate32.js')
f.write_text('\n'.join(lines[:first]+[text,'  b.restore(); return b;','}']+lines[next(i for i,l in enumerate(lines) if l.startswith('// 刻着刻度')):])+'\n')
if (out/'plate32').exists():shutil.rmtree(out/'plate32')
shutil.copytree(root/'submission',out/'plate32',ignore=shutil.ignore_patterns('teach-*.js'));(out/'plate32/src/scene/starglobe.js').write_bytes(f.read_bytes())
manifest={'source':'c083134787cb132a1cf887357833838cd430ae6f','path':'src/scene/starglobe.js','gitBlob':hashlib.sha1(b'blob '+str(len(orig.read_bytes())).encode()+b'\0'+orig.read_bytes()).hexdigest(),'profiles':[{'line':first+1,'profile':p8,'segments':n8},{'line':second+1,'profile':p32,'segments':n32}],'steps':{n:{'throughLine':i+1,'source':lines[i],'variantSha':hashlib.sha256((out/n/'src/scene/starglobe.js').read_bytes()).hexdigest()} for n,i in [('plate',first),('column',second),('bands',third),('lotus',lotus),('plate32',first)]}}
(root/'teaching-manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
