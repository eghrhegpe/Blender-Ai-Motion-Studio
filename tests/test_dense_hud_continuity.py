"""Audit actual continuous shared composition using capture PNGs, not mock."""
from pathlib import Path
from collections import Counter,defaultdict
import hashlib,json,math,sys,os,unittest
import numpy as np
from PIL import Image

def area(rect):
    return max(0,rect[2]-rect[0])*max(0,rect[3]-rect[1])
def overlap(a,b):
    return [max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])]
def bounded(r,w,h,pad=0):
    return (max(0,math.floor(r[0]-pad)),max(0,math.floor(r[1]-pad)),min(w,math.ceil(r[2]+pad)),min(h,math.ceil(r[3]+pad)))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def panel(f):return next((p for p in f['hud']['popups'] if p['kind']=='keys'),{})
def mode(p):return p.get('layout','standard') if p.get('rect') else 'hidden'
def center(p):
    l,t,r,b=p['rect'];return [(l+r)/2,(t+b)/2]
def safe(a,b,pad=12):
    return a[2]+pad<=b[0] or b[2]+pad<=a[0] or a[3]+pad<=b[1] or b[3]+pad<=a[1]
def evaluate(root,shared):
    source=root/'raw'; frames=json.loads((shared/'manifest.json').read_text())['frames'];out=Counter();step_counts=defaultdict(Counter);transitions=[]; frame_rows=[];last=None
    assert len(frames)==frames[-1]['sourceFrame']-frames[0]['sourceFrame']+1
    for f in frames:
        n=f['sourceFrame'];s=f['sourceStep'];stem=f'frame-{n:06}'; raw=source/(stem+'.raw.png');png=shared/(stem+'.png')
        facts=json.loads((source/(stem+'.json')).read_text()); x=np.array(Image.open(raw).convert('RGB'));y=np.array(Image.open(png).convert('RGB'))
        assert sha(raw)==f['rawSha256'] and sha(png)==f['compositeSha256']
        assert hashlib.sha256(x.tobytes()).hexdigest()==f['rawPixelSha256']; assert x.shape==y.shape
        h,w,_=x.shape;p=panel(f);m=mode(p);r=p.get('rect'); diff=np.any(x!=y,axis=2)
        stat=step_counts[s];stat['frames']+=1;stat[m]+=1; row={'frame':n,'step':s,'phase':facts['actualPhase'],'mode':m,'rect':r,'keys':p.get('keys'), 'cue':facts['timing']['cueText']}
        guards=f['geometry']['protectedRects']+[z['rect'] for z in f['hud']['popups'] if z['kind']!='keys' and z['rect']]
        out[m]+=1
        if r:
            assert all(safe(r,g) for g in guards), (n,r,guards)
            a=bounded(r,w,h,2);mask=np.zeros((h,w),bool);mask[a[1]:a[3],a[0]:a[2]]=True
            protected=np.zeros((h,w),bool)
            for g in guards:
                b=bounded(g,w,h);protected[b[1]:b[3],b[0]:b[2]]=True
            bad=int(np.count_nonzero(mask&protected&diff));out['protectedChangedPixels']+=bad
            guide=f['geometry']['guideProtection'];axis=guide.get('axis'); colors={'X':[245,97,120],'Y':[150,214,97],'Z':[93,170,255]}
            gp=(np.all(x==colors[axis],axis=2) if guide['sourcePixels'] and axis in colors else np.zeros_like(mask))
            gbad=int(np.count_nonzero(mask&gp&diff)); out['guideChangedPixels']+=gbad;out['guideSourcePixels']+=guide['sourcePixels']
            assert bad==0 and gbad==0,(n,bad,gbad)
            row.update(panelChangedPixels=int(np.count_nonzero(mask&diff)),protectedChangedPixels=bad,guideChangedPixels=gbad)
        if last and last['step']==s:
            if last['mode']!=m:out['sameStepModeSwitch']+=1;stat['modeSwitch']+=1
            if last['rect']!=r:out['sameStepRectSwitch']+=1;stat['rectSwitch']+=1
            if last['rect'] and r:
                a=center(last);b=center(p);distance=math.hypot(a[0]-b[0],a[1]-b[1]);row['centerJumpPx']=distance
                if distance>=24:out['sameStepJump24']+=1;stat['jump24']+=1
                if distance: transitions.append({'frame':n,'step':s,'from':last['rect'],'to':r,'modeFrom':last['mode'],'modeTo':m,'jumpPx':distance})
        frame_rows.append(row);last=row
    return {'counts':out,'steps':step_counts,'biggestTransitions':sorted(transitions,key=lambda x:-x['jumpPx'])[:20],'frames':frame_rows}
class DenseHudContinuity(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("BAMS_CONTINUOUS_PROOF"),"actual continuous capture required")
    def test_actual_continuity(self):
        root=Path(os.environ["BAMS_CONTINUOUS_PROOF"])
        old=evaluate(root,root/"shared")
        new=evaluate(root,root/"shared-stable")
        self.assertEqual(old["counts"]["hidden"],90)
        self.assertEqual(new["counts"]["hidden"],0)
        self.assertEqual(new["counts"]["protectedChangedPixels"],0)
        self.assertEqual(new["counts"]["guideChangedPixels"],0)
        self.assertEqual(new["counts"]["sameStepModeSwitch"],3)
        self.assertEqual(new["counts"]["sameStepRectSwitch"],6)
        rows=[r for r in new["frames"] if r["step"]==39]
        self.assertEqual(len(rows),100)
        self.assertTrue(all(r["mode"]=="compact-horizontal-rail" and r["rect"]==rows[0]["rect"] for r in rows))
        before=json.loads((root/"shared"/"manifest.json").read_text())["frames"]
        after=json.loads((root/"shared-stable"/"manifest.json").read_text())["frames"]
        self.assertEqual(len(before),454)
        self.assertEqual(sum(x["compositeSha256"]==y["compositeSha256"] for x,y in zip(before,after)),333)
        for x,y in zip(before,after):
            self.assertEqual(x["geometry"],y["geometry"])
            self.assertEqual(x["rawPixelSha256"],y["rawPixelSha256"])
            self.assertEqual(panel(x)["keys"],panel(y)["keys"])
            self.assertEqual([p for p in x["hud"]["popups"] if p["kind"]!="keys"],[p for p in y["hud"]["popups"] if p["kind"]!="keys"])
            if mode(panel(y))=="compact-horizontal-rail":
                rail=panel(y);c=rail["compact"]
                self.assertGreaterEqual(c["minFontPx"],14)
                self.assertEqual((c["keycapHeightPx"],c["sourceScale"],c["guardPaddingPx"]),(38,1,12))
                self.assertEqual(rail["keys"],[key for row in rail["rows"] for key in row])
        print("454 actual source frames, 90/90 restored, 100/100 extrusion frames fixed rail, 333 unchanged")

if __name__=="__main__":
    unittest.main()
