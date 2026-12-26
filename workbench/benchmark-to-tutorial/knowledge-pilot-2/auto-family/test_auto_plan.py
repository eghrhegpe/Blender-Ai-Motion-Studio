"""Metadata controls plus real traced original/ablation consistency."""
import json
from pathlib import Path
from auto_plan import pick

def source()->dict:
    t={'prefix':{'ok':True,'failures':[]},'loops':[{'line':i} for i in range(5)],'iterations':[],'checkpoints':[]}
    def st(v,tr,o=()):
        return dict(batches=[dict(id='mesh',visible=True,vertices=v,indices=tr*3)],objects=list(o))
    def it(loop,a,b,ops, parent=None):
        i=len(t['iterations'])
        offset=len(t['checkpoints'])
        t['checkpoints'] += [a,b]
        t['iterations'].append(dict(id=i,loop=loop,sourceStack=[loop] if loop!=1 else [0],values=[i],before=offset,after=offset+1,operations=ops,parent=parent))
        return i
    for k in range(3):
        p=it(0,st(k*800,k*500),st((k+1)*800,(k+1)*500),['Batch.rock','Batch.tube']*2)
        for j in range(2):it(1,st(k*800+j*400,k*500+j*250),st(k*800+(j+1)*400,k*500+(j+1)*250),['Batch.rock','Batch.tube'],p)
    for k in range(90):it(2,st(0,0),st(0,0),[])
    for k in range(60):it(3,st(k*4,k*2),st((k+1)*4,(k+1)*2),['Batch.plate'])
    gpu=dict(id='inst',zone='scene',visible=True,castOnly=False,kind='instanced')
    for k in range(2):it(4,st(0,0),st(0,0,(gpu,)),[])
    return t

def remove_text(x):
    if isinstance(x,dict):return {k:remove_text(v) for k,v in x.items() if k not in ('source','comment','start','end','excerpt')}
    if isinstance(x,list):return [remove_text(i) for i in x]
    return x

def check_controls():
    t=source();p,r=pick(t,1)
    a={x['loop']:x for x in r}
    assert [x['loop'] for x in p]==[1]
    assert [a[i]['reason'] for i in range(5)]==['redundant_nested_wrapper','selected','no_visible_geometry','below_budget','unsupported_visible_instance_or_geometry']
    assert sum(len(x['indices']) for x in r)==len(t['iterations'])
    t['prefix']={'ok':False,'failures':[{'test':True}]}
    assert pick(t)[0]==[]
    return {x['loop']:x['reason'] for x in r}

def check_real():
    rows={}
    for key,name in [('globe','globe2'),('studio','studio2'),('maple','maple')]:
        a=json.loads(Path(name+'.json').read_text());b=json.loads(Path('ablation-output/'+key+'.json').read_text())
        assert remove_text(a)==remove_text(b),f'ablation changed actual observed state: {key}'
        p,r=pick(a);q,s=pick(b)
        assert (p,r)==(q,s)
        assert sum(len(x['indices']) for x in r)==len(a['iterations'])
        rows[key]={'selected':[dict(line=a['loops'][x['loop']]['line'],loop=x['loop'],score=x['score'],positive=x['positive'],triangles=x['triangles']) for x in p], 'counts':dict(__import__('collections').Counter(x['reason'] for x in r)), 'iterations':len(a['iterations']), 'finalTriangles':a['final']['renderTriangles'], 'sameWithoutComments':True}
        baseline=Path(name.removesuffix('2')+('-base' if key=='maple' else '')+'.json')
        original=json.loads(baseline.read_text())
        for field in ('final','flushed','warnings','animationCallbacks'):
            assert a[field]==original[field],(key,field)
        if key!='maple':
            for field in ('events','checkpoints','iterations'):
                assert a[field]==original[field],(key,field)
        rows[key]['matchesIndependentUninstrumentedFinal' if key=='maple' else 'matchesPreviousEventAndCheckpointTrace']=True
    return rows

if __name__=='__main__':
    report=dict(controls=check_controls(),originals=check_real())
    Path('auto-plan-proof.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(report,indent=2,ensure_ascii=False))
