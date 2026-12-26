# test-suite: manual
"""Negative controls on an actual layout-prefix native detail capture."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_director_verify import (_static_header_assets, _raw_evidence,
                                    _verify_empty_static_header, _pinned_background_band)

def test(render,v8):
    manifest=json.loads((render/'frame-manifest.json').read_bytes())
    w,h=manifest['width'],manifest['height']
    assert manifest['status']=='passed' and manifest['nativePlacementRegion']['rawAlphaGuard']
    assets=_static_header_assets(manifest,render,w,h)
    glyph,mask=assets
    frame=next(f for f in manifest['frames'] if f.get('detailTransition',{}).get('headerBackgroundFile'))
    tr=frame['detailTransition']
    raw=_raw_evidence(render/tr['layoutWideFile'],tr['layoutWideSha256'],w,h)
    actual=_raw_evidence(render/frame['file'],frame['sha256'],w,h)
    error,n,gn=_verify_empty_static_header(raw,actual,w,h,assets,frame,render,v8)
    assert n>=300 and gn>=300 and error/n<=3
    band=int(np.where(mask[:,:,3]>0)[0].max())+1
    bg=np.frombuffer(_pinned_background_band(v8,w,h,band),np.uint8).reshape(band,w,4).astype(float)
    g=glyph[:band].astype(float);m=mask[:band].astype(float)
    a=m[:,:,3:4]/255;b=g[:,:,3:4]/255
    no_scrim=bg[:,:,:3]*(1-b)+g[:,:,:3]*b
    no_glyph=bg[:,:,:3]*(1-a)+m[:,:,:3]*a
    for name,replacement in [('no-scrim',no_scrim),('no-glyph',no_glyph)]:
        bad=np.frombuffer(actual,np.uint8).reshape(h,w,4).copy()
        bad[:band,:,:3]=np.rint(replacement).astype(np.uint8)
        try:_verify_empty_static_header(raw,bad.tobytes(),w,h,assets,frame,render,v8)
        except ValueError:pass
        else:raise AssertionError(name+' was accepted')
    print(f'Actual N20 header MAE={error/n:.5f}; no-scrim and no-glyph rejected')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('render',type=Path);ap.add_argument('v8',type=Path)
    args=ap.parse_args();test(args.render,args.v8)
