"""Three-source-bone skirt LBS baseline, exclusively local research."""
import math

THIGHS = ("upperleg01.L", "upperleg01.R")
PIN_DEPTH = .035
MAX_WEIGHT = .70


def pelvis_ancestor(names, parents):
    def ancestors(name):
        i=names.index(name); seen=set(); result=[]
        while i>=0:
            if i in seen:
                raise ValueError("cyclic parent graph")
            seen.add(i); p=int(parents[i])
            if p==i:
                break
            if p>=len(names):
                raise ValueError("invalid parent")
            if p>=0:
                result.append(p)
            i=p
        return result
    a,b=map(ancestors,THIGHS)
    both=set(b)
    i=next((i for i in a if i in both),None)
    if i is None or names[i] in THIGHS:
        raise ValueError("no shared pelvis ancestor")
    return names[i]


def _smooth(t):
    t=max(0.,min(1.,t))
    return t*t*(3.-2.*t)


def weights(x,z,*,center_x,waist_z,hem_z,side_fade,max_weight=MAX_WEIGHT):
    if not all(math.isfinite(v) for v in (x,z,center_x,waist_z,hem_z,side_fade,max_weight)) or waist_z-hem_z<=PIN_DEPTH or side_fade<=0 or not 0<=max_weight<=1:
        raise ValueError("invalid fitted weight domain")
    dx=x-center_x
    w=max_weight*_smooth((waist_z-z-PIN_DEPTH)/(waist_z-hem_z-PIN_DEPTH))*_smooth(abs(dx)/side_fade)
    return (1.-w,w if dx<0 else 0.,w if dx>0 else 0.)


def install(rig,names,parents,*,max_weight=MAX_WEIGHT):
    import bpy
    from fit_verify import MAIN, WAIST, capture
    source=capture()
    main,band=(bpy.context.scene.objects[name] for name in (MAIN,WAIST))
    for obj in (main,band):
        if obj.vertex_groups or obj.data.shape_keys or any(m.type=="ARMATURE" for m in obj.modifiers):
            raise ValueError("fresh unbound fitted cages required")
    pelvis=pelvis_ancestor(names,parents)
    bone_names=(pelvis,*THIGHS)
    if any(n not in rig.data.bones for n in bone_names):
        raise ValueError("missing native source bone")
    xl,xr=[float((rig.matrix_world@rig.data.bones[n].head_local).x) for n in THIGHS]
    points=source[MAIN]["vertices"]; top=source[MAIN]["top"]; bottom=source[MAIN]["bottom"]
    center_x=sum(points[i][0] for i in top)/len(top)
    waist_z=min(points[i][2] for i in top)
    hem_z=min(points[i][2] for i in bottom)
    if not xl<center_x<xr:
        raise ValueError("anatomical side mismatch")
    side_fade=(xr-xl)/2.; counts={}
    for obj in (main,band):
        groups=[obj.vertex_groups.new(name=n) for n in bone_names]
        rows=[]
        for v in obj.data.vertices:
            p=obj.matrix_world@v.co
            row=weights(p.x,p.z,center_x=center_x,waist_z=waist_z,hem_z=hem_z,side_fade=side_fade,max_weight=max_weight) if obj==main else (1.,0.,0.)
            if obj==main and v.index in top:
                row=(1.,0.,0.)
            for g,w in zip(groups,row,strict=True):
                if w>0.:
                    g.add([v.index],w,"REPLACE")
            rows.append(row)
        mod=obj.modifiers.new("SourceSkirtLBS","ARMATURE"); mod.object=rig
        mod.use_vertex_groups=True; mod.use_bone_envelopes=False; mod.use_deform_preserve_volume=False
        obj.modifiers.move(len(obj.modifiers)-1,0)
        counts[obj.name]={"left":sum(r[1]>0 for r in rows),"right":sum(r[2]>0 for r in rows),"pinned":sum(r==(1.,0.,0.) for r in rows)}
    bpy.context.view_layer.update()
    return {"bones":bone_names,"max_weight":max_weight,"waist_z_m":waist_z,"hem_z_m":hem_z,"side_fade_m":side_fade,"center_x_m":center_x,"counts":counts}
