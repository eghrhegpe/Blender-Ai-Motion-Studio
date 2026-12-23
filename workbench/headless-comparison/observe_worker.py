import ast, json, time, pathlib, hashlib, traceback, sys
upstream, faults, D, native = map(pathlib.Path,sys.argv[sys.argv.index('--')+1:]); W=upstream/'python/worker.py'; D.mkdir(parents=True,exist_ok=False)
# Test harness only: import the pinned unchanged worker's definitions,
# removing only its unconditional main() call (the local socket transport is blocked).
source=W.read_text(); tree=ast.parse(source,filename=str(W)); last=tree.body.pop(); assert ast.unparse(last)=='main()'
ns={'__file__':str(W),'__name__':'worker_observation_test'};exec(compile(tree,str(W),'exec'),ns)
ops=ns['OPS']; bpy=ns['bpy']; records=[]
def call(op,args,label):
 request=json.dumps({'op':op,'args':args}); t=time.monotonic(); progress=[]
 try:
  bpy.context.view_layer.update(); result=ops[op](args,lambda a,b,c:progress.append((a,b,c))); d={'ok':True,'result':result}
 except Exception as e:
  d={'ok':False,'error':type(e).__name__+': '+str(e)}; traceback.print_exc()
 raw=json.dumps(d,default=ns['to_json'],ensure_ascii=False); (D/(label+'.json')).write_text(raw)
 r=dict(label=label,op=op,seconds=time.monotonic()-t,request_utf8_bytes=len(request.encode()),response_utf8_bytes=len(raw.encode()),ok=d['ok'],error=d.get('error'));records.append(r);print('RECORD',r,flush=True);return d
for tag in ('baseline','thickness','floating','underside_collision','missing_rear'):
 call('file',{'action':'open','path':str(faults/(tag+'.blend'))},tag+'_open')
 call('scene_info',{'evaluated':True},tag+'_info')
 call('mesh_check',{'evaluated':True},tag+'_check')
 call('mesh_check',{'evaluated':False},tag+'_cage_check')
 # Only render baseline and one defect, preserve equal dimensions and settings.
 if tag in ('baseline','missing_rear'):
  call('render_views',dict(views=['persp','front','right','top'],resolution=[320,320],out_dir=str(D/(tag+'_views')),engine='workbench'),tag+'_render')
 if tag=='baseline':
  copy=D/'baseline-copy.blend'; call('file',{'action':'save_copy','path':str(copy)},'baseline_save_copy');call('file',{'action':'open','path':str(copy)},'baseline_reopen');call('scene_info',{'evaluated':True},'baseline_reopen_info');call('mesh_check',{'evaluated':True},'baseline_reopen_check')
  # Byte-identical evaluated vertex/face signature, robust across save/reopen.
  def signature():
   graph=bpy.context.evaluated_depsgraph_get(); out={}
   for ob in bpy.context.scene.objects:
    if ob.type!='MESH':continue
    ev=ob.evaluated_get(graph); me=ev.to_mesh()
    try: out[ob.name]=hashlib.sha256(json.dumps([[tuple(ob.matrix_world @ v.co) for v in me.vertices],[tuple(f.vertices) for f in me.polygons]]).encode()).hexdigest()
    finally:ev.to_mesh_clear()
   return out
  a=signature();call('file',{'action':'open','path':str(faults/'baseline.blend')},'baseline_original_restore'); b=signature();print('SAVED_REOPEN_SIGNATURE_MATCH',a==b,flush=True); (D/'signature.json').write_text(json.dumps({'match':a==b,'reopened':a,'original':b}))
call('file',{'action':'open','path':str(native)},'native_job_open');call('scene_info',{'evaluated':True},'native_job_info');call('mesh_check',{'evaluated':True},'native_job_check')
(D/'timings.json').write_text(json.dumps(records,indent=2))
