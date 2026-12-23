"""M5 held-out torso cross-section curve: real contours, no closure guesses."""
import argparse
import json
from pathlib import Path
import numpy as np
from body_anthropometry import measure_section
from run_anthropometry_probe import adapter

def profile(v,f,j):
    a,b=j["pelvis"],j["chest"];rows=[]
    for u in (.10,.25,.40,.55,.70,.85,.95):
        p=(1-u)*a+u*b
        row=measure_section(v,f,p[2],p[:2])
        rec={k:val for k,val in row.items() if k!="contour_xy_m"}
        if row["status"]=="ok":
            q=np.array(row["contour_xy_m"])
            rec["area_m2"]=float(abs(np.sum(q[:,0]*np.roll(q[:,1],-1)-q[:,1]*np.roll(q[:,0],-1)))/2)
            rec["width_depth_ratio"]=row["width_m"]/row["depth_m"]
        rows.append(dict(relative_pelvis_chest=u,**rec))
    return rows

def main():
    p=argparse.ArgumentParser();p.add_argument("--vroid",type=Path,required=True);p.add_argument("--m4",type=Path,required=True);p.add_argument("--m5",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    r=np.load(a.vroid);rows={"VRoid":profile(r["v"],r["f"],adapter(r["names"],r["j"],r["tails"],"vroid"))}
    for name,path in (("M4_C",a.m4),("M5_E",a.m5)):
        q=np.load(path);rows[name]=profile(q["fitted_rest_vertices"],q["faces"],adapter(q["bone_labels"],q["fitted_rest_bone_poses"][:,:3,3],q["rest_bone_tails"],"anny"))
    result={"schema":"body-profile/v1","scope":"relative pelvis-to-chest proxy, not named anatomical planes; unavailable if no valid contour","rows":rows}
    a.out.write_text(json.dumps(result,indent=2)+"\n")
    for key,rs in rows.items():
        print(key,[(x["relative_pelvis_chest"],x["status"],round(x.get("width_m",0)*100,2),round(x.get("depth_m",0)*100,2)) for x in rs])
if __name__=="__main__":main()
