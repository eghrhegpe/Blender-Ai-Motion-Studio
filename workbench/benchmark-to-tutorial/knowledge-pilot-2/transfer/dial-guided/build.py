#!/usr/bin/env python3
"""Build Meridian 48 from native Arachne parametric editable parts."""
from pathlib import Path
import datetime,json,math,os,shlex,subprocess,sys,time,hashlib
from glb_helpers import extract,glb,accessor
A=os.environ.get('ARACHNE_CLI','/tmp/opus-shared/runtime/opt/arachne/resources/workspace/workbench/console/arachne')
root=Path(sys.argv[1] if len(sys.argv)>1 else 'result').resolve()
root.mkdir(parents=True,exist_ok=False)
env={**os.environ,'ARACHNE_DATA_DIR':str(root/'cli-data')}
t0=time.perf_counter()
def save_json(path,value):
    (root/path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def run(label,*args):
    t=time.perf_counter()
    cmd=[A,*map(str,args)]
    p=subprocess.run(cmd,cwd=root,env=env,capture_output=True)
    (root/f'{label}.stdout').write_bytes(p.stdout)
    (root/f'{label}.stderr').write_bytes(p.stderr)
    with (root/'commands.jsonl').open('a') as f:
        f.write(json.dumps(dict(label=label,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),command=shlex.join(cmd),elapsed_s=time.perf_counter()-t,exit_code=p.returncode))+'\n')
    p.check_returncode()
    return p.stdout
parts=[dict(name='MERIDIAN | Machined brass annulus',shape='ring',size=[.180,.008,.180],radius=.070,
            position=[0,0,0],material=dict(name='Satin champagne brass',color='#BB9150',metallic=.78,roughness=.34))]
transforms=[]
for i in range(48):
    deg=i*360/48
    theta=math.tau*i/48
    major=i%4==0
    length=.012 if major else .006
    r=.088-length/2
    pos=[r*math.cos(theta),.004+.0015/2,r*math.sin(theta)]
    name=f'{i:02d} | {"Hour" if major else "Division"} | {deg:05.1f} deg'
    rot=[0,-deg,0]
    # Main axis is the cube's local +X. Rotation about Y by -theta maps it toward +Z.
    parts.append(dict(name=name,shape='cube',size=[length,.0015,.0016],
                      position=pos,rotation=rot,
                      material=(dict(name='Deep petrol hour indices',color='#12363C',metallic=.32,roughness=.29) if major
                                else dict(name='Graphite division indices',color='#20252A',metallic=.24,roughness=.39))))
    transforms.append(dict(i=i,deg=deg,major=major,length_m=length,center_radius_m=r,outer_centerline_radius_m=.088,
                           position=pos,rotation_deg=rot,exact_support_radial_range_m=[.088-length,math.hypot(.088,.0008)]))
save_json('input-parts.json',parts)
save_json('tick-transforms.json',transforms)
run('00-version','--version')
run('01-create','project','create','--file','meridian.source.json','--name','MERIDIAN 48 | Precision dial','--json')
run('02-add','part','add','--file','meridian.source.json','--from','input-parts.json','--json')
run('03-list','part','list','--file','meridian.source.json','--json')
run('04-save','project','save','--file','meridian.source.json','--output','final.arcd','--json')
extract(root/'final.arcd',root/'final.glb')
save_json('build-result.json',dict(elapsed_s=time.perf_counter()-t0,sha256={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in ('final.arcd','final.glb','meridian.source.json','input-parts.json','tick-transforms.json')}))
