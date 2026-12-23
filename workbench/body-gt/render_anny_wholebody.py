"""Two-view measured skin silhouettes, no invented surface or portrait."""
import argparse
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection

def main():
    p=argparse.ArgumentParser();p.add_argument("--results",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    r=json.loads((a.results/"wholebody.json").read_text());x=np.load(a.results/"wholebody-meshes.npz")
    keys=["reference_v","baseline"]+[k for k in ("D_limbs","E_head_waist") if k in x]
    titles=["VRoid V03 (T rest)","M4 C (A rest)","M5 D: limbs","M5 E: head + waist"][:len(keys)]
    fig,axs=plt.subplots(2,len(keys),figsize=(3.1*len(keys),8),facecolor="#101924")
    for i,key in enumerate(keys):
        v=x[key].copy();v[:,2]-=v[:,2].min()
        if key=="reference_v":v[:,:2]*=-1  # rotate reference 180° around Z to common facing
        # Align ground and sagittal centre from the mesh bounding box, not
        # individual scale; T pose and A pose remain distinct and labelled.
        v[:,0]-=(v[:,0].min()+v[:,0].max())/2
        # Midpoint of waist depth not available in this lightweight witness;
        # center only for side-view illustration, never for numerical scores.
        v[:,1]-=(v[:,1].min()+v[:,1].max())/2
        f=x["reference_f"] if key=="reference_v" else x["faces"]
        for row,axis in enumerate((0,1)):
            ax=axs[row,i];ax.add_collection(PolyCollection(v[f][:,:,[axis,2]],facecolors=("#7896aa" if i==0 else "#547585"),edgecolors="none",antialiased=False))
            ax.set_xlim((-.74,.74) if axis==0 else (-.74,.74));ax.set_ylim(-.02,1.65);ax.set_aspect("equal");ax.axis("off")
            if row==0:ax.set_title(titles[i],color="#eaf7fa",fontsize=11)
        if key in r["routes"]:
            q=r["routes"][key];error=np.array(q["residual_mm"])
            axs[1,i].text(.5,-.01,f"8 key max |err| {max(abs(error[:8])):.2f} mm\nHead proxies max {max(abs(error[8:11])):.1f} mm\nWaist width/depth {error[11]:+.1f} / {error[12]:+.1f} mm",
                          transform=axs[1,i].transAxes,ha="center",va="top",fontsize=8,color="#c6dce6")
    fig.suptitle("M5 | Whole-body native parameter experiment",color="#edf6fa",fontsize=17,y=.98)
    fig.text(.5,.018,"Actual rest meshes • identical metre scale • front and side • pose differs; no contour IoU or production-quality claim",color="#b8cbd7",fontsize=9,ha="center")
    fig.subplots_adjust(top=.92,bottom=.12,left=.02,right=.98,hspace=.03,wspace=.04)
    fig.savefig(a.out,dpi=136,facecolor=fig.get_facecolor());plt.close(fig)
if __name__=="__main__":main()
