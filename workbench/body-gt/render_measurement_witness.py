"""Actual projected silhouettes and joint/section witnesses, not render mockups."""
import argparse
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection

def main():
    p=argparse.ArgumentParser();p.add_argument("--vroid",type=Path,required=True);p.add_argument("--mpfb",type=Path,required=True)
    p.add_argument("--results",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    data=json.loads((a.results/"body-anthropometry.json").read_text())
    model=data["models"];fit=data["anny_measurement_fit"]
    records=[("VRoid V03",a.vroid,model["vroid"]),("MPFB default",a.mpfb,model["mpfb"]),
             ("Anny baseline",a.results/"anny.npz",model["anny"]),
             ("Anny tape fit",a.results/"anny-fit.npz",fit["fitted"]),
             ("Anny vs VRoid",a.results/"anny-cross.npz",fit["cross_family_vroid_target"]["fitted"])]
    fig,axs=plt.subplots(2,5,figsize=(14,7.5),gridspec_kw={"height_ratios":[3.7,1.1]})
    fig.patch.set_facecolor("#101924")
    for ax,col,(title,path,rec) in zip(axs[0],axs[1],records):
        x=np.load(path);v=x["v"].copy();f=x["f"];g=v[:,2].min();v[:,2]-=g
        j={n:np.array(p)-[0,0,g] for n,p in rec["landmarks_m"].items()}
        ax.set_facecolor("#101924");col.set_facecolor("#101924")
        # Triangles are flattened to a single opaque colour, showing only
        # actual mesh silhouettes and no material/skin details.
        ax.add_collection(PolyCollection(v[f][:,:,[0,2]],facecolors="#496376",edgecolors="none",antialiased=False))
        for c in ("L","R"):
            for seq,color in ((["shoulder","elbow","wrist","middle_tip"],"#6cd5e7"),(["hip","knee","ankle"],"#f7c968")):
                pts=np.array([j[c+"_"+n] for n in seq]);ax.plot(pts[:,0],pts[:,2],"-o",lw=1.7,ms=3,color=color)
        ax.plot([j["L_shoulder"][0],j["R_shoulder"][0]],[j["L_shoulder"][2],j["R_shoulder"][2]],color="#6cd5e7",lw=1.4)
        m=rec["measurements_m"];w=rec["waist_proxy"]
        if w["length_m"] is not None:
            q=np.asarray(w["contour_xy_m"]);z=w["plane_z_m"]-g
            ax.plot([q[:,0].min(),q[:,0].max()],[z,z],color="#ff8db4",lw=2.2)
            q=np.vstack((q,q[0]));col.fill(q[:,0],q[:,1],color="#71334f",alpha=.45);col.plot(q[:,0],q[:,1],color="#ff8db4",lw=1.5)
            col.set_title(f'Waist proxy {w["length_m"]*100:.1f} cm',color="#ffb6ce",fontsize=10)
        ax.set_title(title,color="white",fontsize=12,pad=9)
        ax.text(0,-.07,f'H {m["skin_height_m"]*100:.1f} cm | Arm {m["L_arm_m"]*100:.1f}\nShoulder joints {m["shoulder_joint_span_m"]*100:.1f} cm',
                transform=ax.transAxes,ha="left",va="top",color="#c4d6e4",fontsize=8)
        ax.set_xlim(-.76,.76);ax.set_ylim(-.03,1.99);ax.set_aspect("equal");ax.axis("off")
        col.set_xlim(-.19,.19);col.set_ylim(-.22,.22);col.set_aspect("equal");col.axis("off")
    fig.suptitle("MEASURE FIRST  |  real rest geometry + anatomical joint proxies",color="#f3f7fa",fontsize=18,y=.98)
    fig.text(.5,.02,"Cyan: arm joints / shoulder span   Gold: hip-knee-ankle   Pink: actual closed section   |   Same scale, metres",ha="center",color="#c4d6e4",fontsize=11)
    fig.subplots_adjust(left=.015,right=.985,top=.91,bottom=.075,hspace=.25,wspace=.08)
    fig.savefig(a.out,dpi=132,facecolor=fig.get_facecolor());plt.close(fig)
if __name__=="__main__":main()
