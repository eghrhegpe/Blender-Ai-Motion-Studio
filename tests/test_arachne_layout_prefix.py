# test-suite: manual
"""Opt-in real N20 first-chapter proof and negative controls (no fabricated GLB)."""
from pathlib import Path
import argparse,copy,hashlib,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arachne_director_plan import make_layout_prefix,verify_teaching_plan,EXACT_PIXEL_POLICY
from arachne_timing_projection import from_camera_plan

def test(root):
    sb=(root/"steps.json").read_bytes();spec=json.loads(sb)
    glb=(root/"model.glb").read_bytes();proof=json.loads((root/"proof.json").read_bytes())
    source_sha=hashlib.sha256(sb).hexdigest()
    assert spec["scene"]=="n20" and proof["stepsSha256"]==source_sha
    plan=make_layout_prefix(spec,glb,proof)
    plan["stepsSha256"]=source_sha
    assert plan["sourceStepCount"]==71 and len(plan["frames"])==310
    assert plan["sourceGroup"]["layout"]["repSteps"]==[6,10,14]
    assert plan["sourceGroup"]["layout"]["staggerFirstJointVerified"] is True
    assert verify_teaching_plan(spec,plan,glb,proof)==plan["frames"]
    current=make_layout_prefix(spec,glb,proof,anchor_policy=EXACT_PIXEL_POLICY)
    assert current.pop('anchorPolicy')==EXACT_PIXEL_POLICY
    assert current=={k:v for k,v in plan.items() if k!='stepsSha256'}
    current['anchorPolicy']=EXACT_PIXEL_POLICY
    assert verify_teaching_plan(spec,current,glb,proof)==plan['frames']
    try:verify_teaching_plan(spec,{**current,'anchorPolicy':'unknown'},glb,proof)
    except ValueError:pass
    else:raise AssertionError('unknown layout anchor policy accepted')
    timing=from_camera_plan(sb,plan)
    assert timing["encodedFrameCount"]==620 and timing["complete"] is False
    assert [r["step"] for r in timing["steps"]]==list(range(1,72))
    for mutate in (
        lambda p:p.update(sourceStepCount=70),
        lambda p:p.update(prebuiltContextCount=1),
        lambda p:p.update(glbSha256="0"*64),
        lambda p:p["sourceGroup"]["layout"].update(gapM=.1),
        lambda p:p["frames"][0]["camera"]["eye"].__setitem__(0,42),
        lambda p:p["frames"][20].update(why="fabricated"),
        lambda p:p["frames"].pop(),
    ):
        bad=copy.deepcopy(plan);mutate(bad)
        try:verify_teaching_plan(spec,bad,glb,proof)
        except ValueError:pass
        else:raise AssertionError("tampered real layout plan accepted")
    try:verify_teaching_plan(spec,plan,glb[:-1]+bytes([glb[-1]^1]),proof)
    except ValueError:pass
    else:raise AssertionError("tampered GLB accepted")
    broken=copy.deepcopy(spec);broken["chapters"][1]["endPartCount"]=70
    try:make_layout_prefix(broken,glb,proof)
    except ValueError:pass
    else:raise AssertionError("incomplete original chapter accepted")
    print("N20 71 states / 310 native captures / 620 frames; nine negative controls rejected")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input",type=Path);test(p.parse_args().input)
