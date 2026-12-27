import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_director_semantics import derive
from arachne_director_plan import make,verify_teaching_plan

def fixture(lengths=(1,1,1), reverse=False):
    steps=[];sizes=[.1,.2]
    row_order=list(enumerate(lengths))
    if reverse:row_order.reverse()
    for row,l in row_order:
        for z,length in ((l/2,l),(l+.01+(3-l)/2,3-l)):
            i=len(steps)
            steps.append({'chapter':1,'name':str(i),'params':{'name':str(i),'shape':'cube','size':[.2,.1,length],'position':[row*.21,0,z],'rotation':[0,0,0],'material':{'name':str(row)}},
                          'teaching':{'geometry':{'vertexCount':24,'triangles':12,'attributes':['POSITION','NORMAL']}},'provenance':{'batch':i//4+1}})
    return {'scene':'fixture','steps':steps,'renderCamera':{'projection':'perspective','eye':[2,4,-7],'target':[0,0,1],'up':[0,1,0],'fov':37,'orthoHeight':1}}

class DirectorPlanTests(unittest.TestCase):
    def test_period_one_and_reversed_chronology(self):
        for d in (fixture(),fixture((1,2,1,2),True)):
            g=derive(d)['groups'][0];r=g['layout']['repSteps'];self.assertGreaterEqual(len(r),2);self.assertEqual(r,sorted(r))
            p=make(d,g);self.assertEqual({x['sourceStep'] for x in p['frames']},set(range(1,len(d['steps'])+1)))
            self.assertIn('focus',{x['mode'] for x in p['frames']});self.assertIn('layout',{x['mode'] for x in p['frames']})
            self.assertEqual(derive(d)['guiClaim'],False)
        self.assertFalse(derive(fixture())['groups'][0]['layout']['staggerFirstJointVerified'])
    def test_names_not_required_and_gap_rotation_perturbation(self):
        d=fixture((1,2,1,2));g=derive(d);x=copy.deepcopy(d)
        for s in x['steps']:s['name']='unknown';s['params']['name']='fake'
        self.assertEqual(derive(x),g)
        x=copy.deepcopy(d);x['steps'][3]['params']['position'][2]+=.3
        self.assertFalse(any(q['start']==1 and q['end']==len(d['steps']) for q in derive(x)['groups']))
        x=copy.deepcopy(d);x['steps'][3]['params']['rotation']=[0,20,0]
        self.assertFalse(any(q['start']==1 and q['end']==len(d['steps']) for q in derive(x)['groups']))
    def test_reject_unearned_teaching_claims(self):
        d=fixture((1,2,1,2)); p=make(d,derive(d)['groups'][0])
        verify_teaching_plan(d,p)
        for mutate in (
            lambda q:q['sourceGroup']['layout'].update(gapM=.5),
            lambda q:q['frames'][0].update(why='batch completion'),
            lambda q:q['frames'][0].update(representative=False),
            lambda q:q['frames'][0].update(sourceStep=2),
            lambda q:q.update(chapterView={'policy':'n19-side-bookcase-v1','start':421,'end':544}),
            lambda q:q.update(fps=7),
        ):
            x=copy.deepcopy(p);mutate(x)
            with self.assertRaises(ValueError):verify_teaching_plan(d,x)

def span_fixture():
    """Small real binary GLB (cylinder/rotated cylinder/sphere/cone) plus prior context."""
    import hashlib,json,math,struct
    records=[('cube',[2,.1,2],[0,-.1,0],0),('cylinder',[.2,.04,.2],[.2,.02,.1],0),
             ('cylinder',[.04,.2,.04],[.2,.14,.1],45),('sphere',[.03,.03,.03],[.1,.25,.1],0),
             ('cone',[.3,.12,.3],[0,.25,.1],0),('sphere',[.03,.03,.03],[0,.2,.1],0)]
    raw=bytearray();nodes=[];meshes=[];accessors=[];views=[];steps=[]
    for i,(shape,size,pos,angle) in enumerate(records):
        a,b,c=(s/2 for s in size);name=f'part{i}'
        ring=[[a*math.cos(j*math.tau/8),-b,c*math.sin(j*math.tau/8)] for j in range(8)]
        if shape=='cube':points=[[x,y,z] for x in (-a,a) for y in (-b,b) for z in (-c,c)]
        elif shape=='sphere':points=[[a,0,0],[-a,0,0],[0,b,0],[0,-b,0],[0,0,c],[0,0,-c]]
        elif shape=='cone':points=ring+[[0,b,0]]
        else:points=ring+[[x,b,z] for x,y,z in ring]
        packed=b''.join(struct.pack('<3f',*p) for p in points);ofs=len(raw);raw.extend(packed)
        rows=list(struct.iter_unpack('<3f',packed))
        views.append({'buffer':0,'byteOffset':ofs,'byteLength':len(packed)})
        accessors.append({'bufferView':i,'componentType':5126,'count':len(points),'type':'VEC3',
                          'min':[min(p[k] for p in rows) for k in range(3)],'max':[max(p[k] for p in rows) for k in range(3)]})
        meshes.append({'primitives':[{'attributes':{'POSITION':i}}]})
        node={'name':name,'mesh':i,'translation':pos,'rotation':[0,0,math.sin(math.radians(angle)/2),math.cos(math.radians(angle)/2)],
              'scale':[1,1,1],'extras':{'arachnePart':{'id':hashlib.sha256(name.encode()).hexdigest(),'shape':shape,'size':size}}}
        nodes.append(node)
        steps.append({'node':i,'chapter':1 if i==0 else 2,'name':name,'params':{'name':name,'shape':shape,'size':size,'position':pos,'rotation':[0,0,angle],'material':{'name':'m'}},'provenance':{'batch':1 if i==0 else 2}})
    doc={'asset':{'version':'2.0'},'scene':0,'scenes':[{'nodes':list(range(len(nodes)))}],'nodes':nodes,'meshes':meshes,'accessors':accessors,'bufferViews':views,'buffers':[{'byteLength':len(raw)}]}
    j=json.dumps(doc,separators=(',',':')).encode();j+=b' '*((-len(j))%4)
    b=bytes(raw)+b'\x00'*((-len(raw))%4)
    glb=struct.pack('<4sII',b'glTF',2,12+8+len(j)+8+len(b))+struct.pack('<II',len(j),0x4E4F534A)+j+struct.pack('<II',len(b),0x004E4942)+b
    proof={'glbSha256':hashlib.sha256(glb).hexdigest(),'allOriginalNodeMappingsVerified':True}
    spec={'steps':steps,'chapters':[{'index':0,'endPartCount':0,'partCount':0},{'index':1,'endPartCount':1,'partCount':1},{'index':2,'endPartCount':6,'partCount':5}],
          'renderCamera':{'projection':'perspective','eye':[2,4,-7],'target':[0,0,1],'up':[0,1,0],'fov':37,'orthoHeight':1}}
    return spec,glb,proof

class VerifiedSpanTests(unittest.TestCase):
    def test_mixed_actual_glb_chapter_span(self):
        from arachne_director_plan import make_span
        s,g,p=span_fixture();plan=make_span(s,g,p,2,6)
        self.assertEqual(plan['sourceStart'],2);self.assertEqual(plan['sourceStepCount'],5);self.assertEqual(plan['prebuiltContextCount'],1)
        self.assertEqual(plan['sourceGroup']['repSteps'],[2,3,5])
        self.assertEqual({f['sourceStep'] for f in plan['frames']},set(range(2,7)))
        self.assertEqual(len({tuple(f['camera']['eye']) for f in plan['frames']}),len(plan['frames']))
        self.assertEqual(plan['frames'][0]['yawDegrees'],0)
        self.assertAlmostEqual(plan['frames'][-1]['yawDegrees'],12)
        self.assertTrue(verify_teaching_plan(s,plan,g,p))
    def test_span_rejects_tampered_range_geometry_novelty_or_camera(self):
        from arachne_director_plan import make_span
        s,g,p=span_fixture();plan=make_span(s,g,p,2,6)
        for mutate in (lambda q:q.update(sourceStart=1),lambda q:q.update(sourceStepCount=4),
                       lambda q:q.update(chapterView={'policy':'n19-side-bookcase-v1','start':421,'end':544}),
                       lambda q:q.update(prebuiltContextCount=0),lambda q:q['sourceGroup'].update(repSteps=[2,4,5]),
                       lambda q:q['frames'][0]['camera']['eye'].__setitem__(0,42),lambda q:q['frames'][0].update(sourceStep=1)):
            q=copy.deepcopy(plan);mutate(q)
            with self.assertRaises(ValueError):verify_teaching_plan(s,q,g,p)
        with self.assertRaises(ValueError):make_span(s,g,p,3,6)
        with self.assertRaises(ValueError):make_span(s,g[:-1]+bytes([g[-1]^1]),p,2,6)
        with self.assertRaises(ValueError):verify_teaching_plan(s,plan)

if __name__=='__main__':unittest.main()

