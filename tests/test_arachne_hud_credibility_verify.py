#!/usr/bin/env python3
"""Independent compact-HUD acceptance: no historical GUI evidence in native archive lane.

Requires original SHA-bound source inputs and the actual render manifest; this
checks structured presentation evidence, not OCR or visual appearance.
"""
import argparse,hashlib,json,math,re,unittest,copy
from pathlib import Path


def need(condition,msg):
    if not condition:raise ValueError(msg)


def expected_level(step,source,proof):
    # Independently reason only about a simple primitive's unrotated
    # addition/placement route. Do not extend this to UV/material equivalence.
    if step is None:return 'procedural'
    p=step.get('params',{});g=step.get('gui',{});t=step.get('teaching',{})
    sp=t.get('geometry',{}).get('sourcePart',{});cli=t.get('singlePartCLI',{})
    names={'cube':'立方体','cylinder':'圆柱体','sphere':'UV 球体','cone':'圆锥体'}
    kind=p.get('shape');size=p.get('size');pos=p.get('position')
    vec=lambda v:isinstance(v,list) and len(v)==3 and all(type(x) in (int,float) and math.isfinite(x) for x in v)
    equal=lambda a,b:vec(a) and vec(b) and max(abs(x-y) for x,y in zip(a,b))<1e-8
    historical=proof.get('teaching',{})
    if (source.get('perPartReplayVerified') is not True or historical.get('perPartReplayVerified') is not True
        or not re.fullmatch('[0-9a-f]{64}',historical.get('microReplayReportSha256') or '')
        or t.get('perPartReplayVerified') is not True):return 'procedural'
    if (kind not in names or not vec(size) or min(size)<=0 or not vec(pos)
        or not p.get('material') or p.get('bevel') or p.get('radius')
        or g.get('status')!='candidate-not-executed' or 'keys' in g
        or cli.get('kind')!='part add' or cli.get('part')!=step.get('name')
        or not re.fullmatch('[0-9a-f]{64}',cli.get('sha256') or '')
        or sp.get('shape')!=kind or sp.get('bevel') or sp.get('radius')
        or not equal(sp.get('size'),size) or not equal(p.get('rotation'),[0,0,0])
        or not equal(g.get('rotationXYZ_Zup_deg'),[0,0,0])
        or not equal(g.get('positionXYZ_Zup_m'),[pos[0],-pos[2],pos[1]])
        or not equal(g.get('dimensionsXYZ_Zup_m'),[size[0],size[2],size[1]])
        or g.get('menu')!=['物体模式','Shift+A','网格',names[kind]]):return 'procedural'
    return 'equivalent-derived'


def verify_hud(source,proof,manifest):
    need(manifest.get('hudPresentation')=='compact-hud-v1','missing compact presentation contract')
    steps=source['steps'];result={}
    need(proof.get('individualHistoricalFramesAvailable') is False,'native archive historical GUI scope changed; new proof adapter required')
    for frame in manifest['frames']:
        n=frame['step'];need(type(n)is int and 1<=n<=len(steps)+int(bool(source.get('glassAnnex'))),'invalid source step')
        step=steps[n-1] if n<=len(steps) else None
        hud=frame.get('hud');need(isinstance(hud,dict) and hud.get('schema')=='compact-hud-v1','missing HUD evidence')
        need(frame.get('hasHistoricalKeys') is False,'unsupported historical key claim')
        # A replay receipt from the CLI is deliberately irrelevant; the
        # current archive source adapter verifies no actual GUI events.
        need(hud.get('level')=='procedural','native archive cannot claim GUI tested or whole-operation equivalence')
        need(hud.get('verificationSha256') is None,'native archive cannot self-certify GUI/operation verification from an unbound digest')
        original=hud.get('original');visible=hud.get('visible')
        need(isinstance(original,dict) and set(('title','status','keys','cue','detail','value','annotation'))<=set(original),'lost original presentation evidence')
        need(isinstance(visible,dict) and visible.get('keys')==[],'historical keys not established by original receipt')
        need(all(isinstance(visible.get(k),str) for k in ('title','cue','detail')),'invalid compact surface')
        alltext=' '.join(visible[k] for k in ('title','cue','detail'))
        need(not any(s in alltext for s in ('GUI 未核验','候选路径（未核验）','CLI 配方已验证','已实测','已按键')),'legacy disclaimer or false operation claim leaked into compact surface')
        level=expected_level(step,source,proof)
        scoped=hud.get('scopedRoute')
        if level=='equivalent-derived':
            need(isinstance(scoped,dict) and scoped.get('scope')=='primitive shape and placement only'
                 and scoped.get('route')==' › '.join(step['gui']['menu'][1:])
                 and isinstance(scoped.get('basis'),str) and 'no GUI, UV or material equivalence proof' in scoped['basis'],
                 'scoped route disagrees with bound source mapping')
        else:need(scoped is None,'scoped route disagrees with bound source mapping')
        need(hud['label']=='程序化操作','operation label mismatch')
        need(hud.get('sourceStep')==n,'HUD source step mismatch')
        need(isinstance(hud.get('basis'),str) and bool(hud['basis']),'missing operation credibility provenance')
        result[hud['level']]=result.get(hud['level'],0)+1
    need(bool(result),'missing manifest frames')
    return result


def fixture():
    source={'steps':[{'name':'explicit primitive',
        'gui':{'status':'candidate-not-executed','menu':['物体模式','Shift+A','网格','立方体'],'rotationXYZ_Zup_deg':[0,0,0],'positionXYZ_Zup_m':[1,-3,2],'dimensionsXYZ_Zup_m':[1,3,2]},
        'params':{'shape':'cube','size':[1,2,3],'position':[1,2,3],'rotation':[0,0,0],'material':{'name':'m'}},
        'teaching':{'geometry':{'sourcePart':{'shape':'cube','size':[1,2,3]}},'singlePartCLI':{'kind':'part add','part':'explicit primitive','sha256':'c'*64},'perPartReplayVerified':True}}],
        'perPartReplayVerified':True}
    proof={'individualHistoricalFramesAvailable':False,'teaching':{'perPartReplayVerified':True,'microReplayReportSha256':'a'*64}}
    hud={'schema':'compact-hud-v1','level':'procedural','label':'程序化操作','verificationSha256':None,'sourceStep':1,'basis':'archived primitive mapping','scopedRoute':{'scope':'primitive shape and placement only','route':'Shift+A › 网格 › 立方体','basis':'archived primitive; no GUI, UV or material equivalence proof'},
         'original':{'title':'新增','status':'逐件 CLI 配方已验证 · GUI 未核验','keys':[],'cue':'','detail':'尺寸 1m','value':'候选路径（未核验）','annotation':''},
         'visible':{'title':'新增','keys':[],'cue':'','detail':'尺寸 1m'}}
    manifest={'hudPresentation':'compact-hud-v1','frames':[{'step':1,'hasHistoricalKeys':False,'hud':hud}]}
    return source,proof,manifest


class CompactHudCredibility(unittest.TestCase):
    def test_cli_success_never_means_gui_tested(self):
        source,proof,manifest=fixture();self.assertEqual(verify_hud(source,proof,manifest),{'procedural':1})
        for changes in [{'level':'gui-tested','label':'已实测','verificationSha256':'b'*64}, {'level':'equivalent-derived','label':'等效推导'}, {'label':'已实测'}, {'verificationSha256':'a'*64}]:
            q=copy.deepcopy(manifest);q['frames'][0]['hud'].update(changes)
            with self.assertRaises(ValueError):verify_hud(source,proof,q)
    def test_nonempty_keys_fail_even_with_cli_success(self):
        source,proof,manifest=fixture();manifest['frames'][0]['hud']['visible']['keys']=['Shift+A']
        with self.assertRaisesRegex(ValueError,'historical keys'):verify_hud(source,proof,manifest)
    def test_restricted_equivalence(self):
        source,proof,manifest=fixture();manifest['frames'][0]['hud'].update(level='procedural',label='程序化操作')
        self.assertEqual(verify_hud(source,proof,manifest),{'procedural':1})
        for changes in [{'bevel':0.002},{'radius':0.01}]:
            q=copy.deepcopy(source);q['steps'][0]['params'].update(changes)
            with self.assertRaisesRegex(ValueError,'bound source mapping'):verify_hud(q,proof,manifest)
        bad=copy.deepcopy(source);bad['steps'][0]['gui']['dimensionsXYZ_Zup_m']=[1,2,3]
        with self.assertRaisesRegex(ValueError,'bound source mapping'):verify_hud(bad,proof,manifest)
        bad=copy.deepcopy(source);bad['steps'][0]['params']['rotation']=[0,90,0]
        with self.assertRaisesRegex(ValueError,'bound source mapping'):verify_hud(bad,proof,manifest)
        bad=copy.deepcopy(proof);bad['teaching']['microReplayReportSha256']=None
        with self.assertRaisesRegex(ValueError,'bound source mapping'):verify_hud(source,bad,manifest)
        source['steps'][0]['gui']['keys']=['G']
        with self.assertRaisesRegex(ValueError,'bound source mapping'):verify_hud(source,proof,manifest)
    def test_legacy_words_and_missing_provenance(self):
        source,proof,manifest=fixture()
        for changes in [{'cue':'GUI 未核验'},{'title':'已实测'}, {'detail':'候选路径（未核验）'}]:
            q=copy.deepcopy(manifest);q['frames'][0]['hud']['visible'].update(changes)
            with self.assertRaises(ValueError):verify_hud(source,proof,q)
        q=copy.deepcopy(manifest);q['frames'][0]['hud'].pop('original')
        with self.assertRaisesRegex(ValueError,'lost original'):verify_hud(source,proof,q)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path);p.add_argument('--manifest',type=Path);a=p.parse_args()
    import sys
    result=unittest.main(argv=[sys.argv[0]],exit=False)
    if not result.result.wasSuccessful():sys.exit(1)
    if a.inputs or a.manifest:
        if not a.inputs or not a.manifest:p.error('both inputs and manifest required')
        raw=(a.inputs/'steps.json').read_bytes();source=json.loads(raw);proof=json.loads((a.inputs/'proof.json').read_bytes());manifest=json.loads(a.manifest.read_bytes())
        need(hashlib.sha256(raw).hexdigest()==proof['stepsSha256']==manifest['source']['stepsSha256'],'HUD original source digest differs')
        print(json.dumps(verify_hud(source,proof,manifest),ensure_ascii=False))
