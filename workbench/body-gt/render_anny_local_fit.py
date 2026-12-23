"""Reproducible silhouette witness from upstream evaluated vertex arrays."""
import argparse
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--results",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    r=json.loads((a.results/"local-fit.json").read_text())
    x=np.load(a.results/"silhouettes.npz")
    names=x["names"].tolist()
    fig,axes=plt.subplots(1,3,figsize=(12,6),facecolor="#101924")
    panels=[("Baseline","baseline",r["baseline_m"],None),
            ("Independent mixed fit","fitted",r["mixed_fit"]["fit_m"],r["mixed_fit"]["target_m"]),
            ("20% smaller request","extreme",r["fits"][-1]["fit_m"],r["fits"][-1]["target_m"])]
    for ax,(title,key,metrics,target) in zip(axes,panels):
        ax.set_facecolor("#101924")
        v=x[key].copy();g=v[:,2].min();v[:,2]-=g
        j=dict(zip(names,x[key+"_joints"]-[0,0,g]))
        ax.add_collection(PolyCollection(v[x["faces"]][:,:,[0,2]],facecolors="#496376",edgecolors="none",antialiased=False))
        for side in ("L","R"):
            pts=np.array([j[n+"."+side] for n in ("upperarm01","lowerarm01","wrist")])
            ax.plot(pts[:,0],pts[:,2],"-o",lw=2,ms=4,color="#6cd5e7")
        pts=np.array([j["upperarm01.L"],j["upperarm01.R"]])
        ax.plot(pts[:,0],pts[:,2],"-o",color="#ffb6ce",ms=4)
        ax.set_xlim(-.83,.83);ax.set_ylim(-.015,1.79);ax.set_aspect("equal");ax.axis("off")
        ax.set_title(title,color="white",fontsize=14,pad=5)
        vals=np.array(metrics)*100
        desc=f"Waist path  {vals[0]:.2f} cm\nShoulder joints  {vals[1]:.2f} cm\nUpper / forearm  {vals[2]:.2f} / {vals[3]:.2f} cm\nHeight  {vals[4]:.2f} cm"
        if target is not None:
            err=np.max(np.abs(np.array(metrics)-target))*1000
            desc+=f"\nMax target residual  {err:.2f} mm"
        ax.text(.50,-.04,desc,transform=ax.transAxes,ha="center",va="top",fontsize=10,color="#c4d6e4")
    fig.suptitle("NATIVE LOCAL CONTROLS   |   Anny 0.6.2",color="#f3f7fa",fontsize=19)
    fig.text(.5,.018,"Opaque actual silhouettes at identical scale   •   cyan: limb joints   •   pink: shoulder centres   |   no anatomical or production claim",ha="center",color="#a8bdca",fontsize=9)
    fig.subplots_adjust(left=.02,right=.98,top=.83,bottom=.24,wspace=.04)
    fig.savefig(a.out,dpi=140,facecolor=fig.get_facecolor())
    plt.close(fig)

if __name__=="__main__":
    main()
