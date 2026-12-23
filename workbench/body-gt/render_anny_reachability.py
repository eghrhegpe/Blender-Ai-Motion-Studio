"""Actual A/B silhouettes and dimension residuals relative to frozen VRoid."""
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
    r=json.loads((a.results/"reachability.json").read_text())
    matched=(a.results/"height-fit.json").exists()
    h=json.loads((a.results/"height-fit.json").read_text()) if matched else None
    x=np.load(a.results/("height-silhouettes.npz" if matched else "silhouettes.npz"))
    panels=("A_height","B_height","C_torso_height") if matched else ("baseline","A_global","B_global_local")
    titles=("A: global only","B: global + 4 local","C: plus torso width/depth") if matched else ("Native baseline","A: global only","B: global + 4 local")
    fig=plt.figure(figsize=(13,7),facecolor="#101924")
    gs=fig.add_gridspec(2,3,height_ratios=[2.3,1.0],left=.07,right=.97,top=.85,bottom=.12,hspace=.32)
    for k,key in enumerate(panels):
        ax=fig.add_subplot(gs[0,k]);v=x[key].copy();v[:,2]-=v[:,2].min()
        ax.add_collection(PolyCollection(v[x["faces"]][:,:,[0,2]],facecolors="#587787",edgecolors="none",antialiased=False))
        ax.set_xlim(-.9,.9);ax.set_ylim(-.02,1.9);ax.set_aspect("equal");ax.axis("off")
        ax.set_title(titles[k],color="#edf6fb",fontsize=13)
    ax=fig.add_subplot(gs[1,:]);ax.set_facecolor("#182532")
    n=np.arange(len(r["metric_names"]));labels=["Height","Waist proxy","Shoulder span","Upperarm","Forearm","Thigh*","Shin*","Hand*"]
    keys=panels if matched else panels[1:]
    lookup=h["routes"] if matched else r["fits"]
    colors=["#f5b65d","#64d4e6","#92d89b"]
    for i,key in enumerate(keys):
        q=lookup[key];row=q["starts"][q["selected"]]
        width=.25 if matched else .33
        ax.bar(n+(i-(len(keys)-1)/2)*width,row["residual_mm"],width,color=colors[i],label=key.replace("_"," "))
    tolerance=np.asarray(r["tolerance_m"])*1000
    ax.fill_between(np.arange(-.5,len(n)+.5)-.0, np.r_[tolerance,tolerance[-1]], -np.r_[tolerance,tolerance[-1]],color="#8ca899",alpha=.16,step="post",label="Declared tolerances")
    ax.axhline(0,color="#a8c0cd",lw=.8);ax.set_xticks(n,labels,fontsize=9,color="#c6dce6")
    ax.tick_params(axis="y",colors="#c6dce6");ax.set_ylabel("Residual (mm)",color="#c6dce6")
    ax.legend(loc="upper center",bbox_to_anchor=(.5,1.19),ncol=4,fontsize=8,frameon=False,labelcolor="#c6dce6")
    for s in ax.spines.values():s.set_visible(False)
    fig.suptitle("M4  |  Native Anny fit to frozen VRoid V03 measurements",color="#f5f9fb",fontsize=18,y=.95)
    fig.text(.5,.035,"Actual rest silhouettes, same metre scale. * Held out. VRoid reference uses the same 14-plane waist proxy.",ha="center",color="#c6dce6",fontsize=9)
    fig.savefig(a.out,dpi=130,facecolor=fig.get_facecolor());plt.close(fig)

if __name__=="__main__":main()
