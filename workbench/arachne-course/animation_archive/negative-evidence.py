"""Two actual tampered recovered-evidence controls; no output cues may survive a rejected proof."""
import pathlib,sys,subprocess,json,shutil,tempfile
if len(sys.argv)!=5:raise SystemExit('Usage: negative-evidence.py ARCD REFERENCE_MP4 BAMS_ROOT RECOVERED_OUTPUT_DIRECTORY')
source,reference,bams,out=map(lambda q:pathlib.Path(q).resolve(),sys.argv[1:])
script=pathlib.Path(__file__).parent/'prove-and-project.py'
required=['archive-registration.glb','archive-animation-complete.json','archive-animation-sampled.json','archive-animation-inspect.json','recovery-receipt.json','archive-mesh-history.json','archive-official-matrix-samples.json','recovered-motion.arcd','Sea-Breeze-eyewear-archive-native-motion.mp4']
required += [q.name for q in out.glob('inspect-track-*.json')]
results=[]
for name,target,mut in [
 ('alter_saved_key','archive-animation-complete.json',lambda d:d['tracks'][0]['keys'][10]['values'].__setitem__(5,-13)),
 ('move_hinge_pivot','archive-official-matrix-samples.json',lambda d:d['objects'][0]['samples'][10].__setitem__(12,d['objects'][0]['samples'][10][12]+.01)),
]:
 with tempfile.TemporaryDirectory(prefix='native-motion-negative-') as td:
  t=pathlib.Path(td)
  for fn in required:shutil.copyfile(out/fn,t/fn)
  f=t/target;data=json.loads(f.read_text());mut(data);f.write_text(json.dumps(data))
  r=subprocess.run([sys.executable,str(script),str(source),str(reference),str(bams),str(t)],capture_output=True,text=True)
  assert r.returncode!=0 and not any((t/q).exists() for q in ['timing-projection.json','chapters.vtt','captions.vtt','archive-recovery-proof.json']),name
  results.append(dict(name=name,rejected=True,returncode=r.returncode,no_cues_emitted=True,stderrTail=r.stderr.splitlines()[-3:]))
(out/'negative-evidence-proof.json').write_text(json.dumps(results,indent=2))
print('two tampered native evidence cases rejected with no cue output')
