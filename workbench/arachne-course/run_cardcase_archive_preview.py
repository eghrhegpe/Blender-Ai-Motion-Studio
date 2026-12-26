#!/usr/bin/env python3
"""Opt-in local experiment; source ARCD only, not a public release producer."""
import argparse,hashlib,json,os,subprocess,zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('archive','runtime','v8-file','out'):p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--title',default='海风·双槽卡包');p.add_argument('--camera-profile',choices=['cardcase','fitted-oblique'],default='cardcase');a=p.parse_args()
    archive,runtime,v8,out=(x.resolve() for x in (a.archive,a.runtime,a.v8_file,a.out))
    if out.exists() or any(out==p or out.is_relative_to(p) or p.is_relative_to(out) for p in (archive,runtime,v8)):
        raise ValueError('output must be fresh and separate from inputs')
    before=hashlib.sha256(archive.read_bytes()).hexdigest();build=json.loads((runtime/'build-info.json').read_bytes());
    if build['version']!='0.4.0' or build['sourceDirty'] is not False:raise ValueError('clean official native 0.4.0 required')
    node=runtime/'runtime/node/bin/node';out.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError('invalid ARCD')
        (out/'final.glb').write_bytes(z.read('registration/model.glb'))
    with (out/'replay.json').open('xb') as f:subprocess.run([node,HERE/'replay.mjs',runtime,out/'final.glb',out/'states'],stdout=f,check=True)
    subprocess.run([node,HERE/'capture.mjs',runtime,out,a.camera_profile],check=True)
    subprocess.run(['python',HERE/'archive_prefix_plan.py',archive,out,a.title,out/'plan.json'],check=True)
    subprocess.run(['node',ROOT/'scripts/arachne_transaction_visual.mjs','--plan',out/'plan.json','--v8-file',v8,'--archive',archive,'--replay-report',out/'replay.json','--native-report',out/'native/capture.json','--out',out/'film'],check=True)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=before:raise ValueError('source archive changed')
    print('source ARCD unchanged',before)
if __name__=='__main__':main()
