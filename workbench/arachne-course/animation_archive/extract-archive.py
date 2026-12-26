"""Extract only whitelisted registered model and editable manifest from original/reopened native ARCD."""
import zipfile,pathlib,json,hashlib,sys
source=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2])
with zipfile.ZipFile(source) as z:
 assert z.testzip() is None
 b=z.read('registration/model.glb');m=z.read('editable/manifest.json')
(out/'archive-registration.glb').write_bytes(b);(out/'archive-editable-manifest.json').write_bytes(m)
with zipfile.ZipFile(out/'recovered-motion.arcd') as z:
 assert z.testzip() is None
 rb=z.read('registration/model.glb');rm=json.loads(z.read('editable/manifest.json'))
am=json.loads(m);native=json.loads((out/'archive-animation-complete.json').read_text())
assert rb==b and rm['paint']['animation']==am['paint']['animation']==native
print('archive-only registered GLB',hashlib.sha256(b).hexdigest(),'native track exact after reopen',len(native['tracks']),sum(len(t['keys']) for t in native['tracks']))
