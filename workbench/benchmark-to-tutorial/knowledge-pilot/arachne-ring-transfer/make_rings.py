"""Small independent Arachne transfer of R / axial width / radial thickness.
Not a reconstruction of the Opus artwork; numeric inputs intentionally differ.
"""
import json,subprocess,sys,pathlib
cli=sys.argv[1]
out=pathlib.Path(sys.argv[2]).resolve();out.mkdir(exist_ok=True,parents=True)
work=out/'draft.json'
def run(*args): 
    p=subprocess.run([cli,*map(str,args),'--json'],check=True,capture_output=True,text=True)
    return json.loads(p.stdout)
rows=[('Outer brass',.125,.016,.008,[90,0,0],'#C29A51'),('Copper mid',.101,.012,.006,[35,0,55],'#B36F50'),('Jade inner',.074,.009,.005,[0,0,0],'#4C9F94')]
receipts=[run('project','create','--file',work,'--name','Nested ring parameter study')]
for i,(name,R,w,t,rot,col) in enumerate(rows):
    one=out/f'part{i+1}.json'
    one.write_text(json.dumps([dict(name=name,shape='ring',size=[2*R+t,w,2*R+t],radius=R-t/2,position=[0,0,0],rotation=[0,0,0],material=dict(name=name,color=col,metallic=.6,roughness=.4))]))
    receipts.append(run('part','add','--file',work,'--from',one))
    receipts.append(run('part','transform','--file',work,'--name',name,'--rotation',','.join(map(str,rot))))
    receipts.append(run('project','save','--file',work,'--output',out/f'after-{i+1}.arcd'))
receipts.append(run('part','list','--archive',out/'after-3.arcd'))
(out/'receipts.json').write_text(json.dumps(receipts,ensure_ascii=False,indent=2))
(out/'design.json').write_text(json.dumps([dict(name=n,R=R,w=w,t=t,rotation=r) for n,R,w,t,r,c in rows],indent=2))
