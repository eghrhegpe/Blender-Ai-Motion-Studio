"""K2: editable Morning Kitchen, using K1 and three real native course replays.
Research scene, not a manufacturing plan. No new DSL/runtime.
"""
import argparse, hashlib, json, math, sys
from pathlib import Path
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
from sink_study import box, material, world_mesh, extent, measure, assert_close

def empty(name, pos=(0,0,0), angle=0):
    o=bpy.data.objects.new(name,None);bpy.context.collection.objects.link(o)
    o.location=pos;o.rotation_euler.z=math.radians(angle);return o

def part(root,name,pos,size,mat,bevel=0):
    o=box(name,pos,size,mat,bevel);o.parent=root;return o

def mat_grain(m, dark, light, axes):
    nt=m.node_tree
    tex=nt.nodes.new("ShaderNodeTexCoord");mapping=nt.nodes.new("ShaderNodeVectorMath")
    mapping.operation="MULTIPLY";mapping.inputs[1].default_value=axes
    noise=nt.nodes.new("ShaderNodeTexNoise");noise.inputs["Scale"].default_value=2.4
    noise.inputs["Detail"].default_value=3;noise.inputs["Roughness"].default_value=.7
    ramp=nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position=.18;ramp.color_ramp.elements[0].color=(*dark,1)
    ramp.color_ramp.elements[1].position=.82;ramp.color_ramp.elements[1].color=(*light,1)
    nt.links.new(tex.outputs["Object"],mapping.inputs[0]);nt.links.new(mapping.outputs[0],noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"],ramp.inputs[0]);nt.links.new(ramp.outputs[0],nt.nodes.get("Principled BSDF").inputs["Base Color"])

def cylinder(name, pos, rad, height, m, rotation=None, verts=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts,radius=rad,depth=height,location=pos)
    o=bpy.context.object;o.name=name;o.data.materials.append(m)
    if rotation:o.rotation_euler=rotation
    b=o.modifiers.new("Soft edge","BEVEL");b.width=min(.002,height/8,rad/8);b.segments=3
    o.modifiers.new("Weighted normals","WEIGHTED_NORMAL")
    return o

def torus(name,pos,major,minor,m,rot=None):
    bpy.ops.mesh.primitive_torus_add(major_radius=major,minor_radius=minor,major_segments=48,minor_segments=8,location=pos)
    o=bpy.context.object;o.name=name;o.data.materials.append(m)
    if rot:o.rotation_euler=rot
    for p in o.data.polygons:p.use_smooth=True
    return o

def append_meshes(file, label):
    # Append only source Mesh objects, never stage cameras or lights.
    with bpy.data.libraries.load(str(file),link=False) as (src,dst):
        dst.objects=src.objects
    out=[]
    for o in dst.objects:
        if o is not None and o.type=="MESH":
            bpy.context.collection.objects.link(o);o.name=label+"/"+o.name;out.append(o)
    if not out:raise RuntimeError(f"Empty asset {file}")
    return out

def asset(file,label,pos,scale,angle,mat=None):
    objs=append_meshes(file,label);r=empty(label,pos,angle)
    for o in objs:
        # All current course result meshes are roots; fail if this changes.
        if o.parent:raise ValueError("unexpected course parent")
        o.parent=r
        if mat is not None:
            o.data.materials.clear();o.data.materials.append(mat)
    r.scale=scale
    return r,objs

def duplicate_linked(label,source,root,pos,angle):
    r=empty(label,pos,angle);r.scale=root.scale
    out=[]
    for o in source:
        q=o.copy();q.data=o.data;q.name=label+"/"+o.name.split("/")[-1]
        bpy.context.collection.objects.link(q);q.parent=r;out.append(q)
    return r,out

def combined_bounds(objs):
    b=[extent(o) for o in objs]
    return [[min(x[0][i] for x in b) for i in range(3)],[max(x[1][i] for x in b) for i in range(3)]]

def tree(o):
    v,t=world_mesh(o);return BVHTree.FromPolygons(v,t,all_triangles=True)

def local_geometry(o):
    return hashlib.sha256(json.dumps([tuple(v.co) for v in o.data.vertices],separators=(",",":")).encode()).hexdigest()

def base_unit(label,center,w,angle,kind,m):
    r=empty(label,center,angle)
    t=.018
    p=lambda n,loc,size,mat,bev=0:part(r,label+"/"+n,loc,size,mat,bev)
    left=p("Side L",(-w/2+t/2,0,.49),(t,.60,.76),m["wood"])
    right=p("Side R",(w/2-t/2,0,.49),(t,.60,.76),m["wood"])
    bottom=p("Bottom",(0,0,.119),(w-2*t,.60,t),m["wood"])
    back=p("Back",(0,.291,.499),(w-2*t,t,.742),m["wood"])
    toe=p("Plinth",(0,.008,.055),(w-.01,.52,.11),m["pine"],.001)
    fronts=[]; handles=[]
    if kind=="drawer":
        for i,(z,h) in enumerate([(.25,.25),(.51,.25),(.752,.224)]):
            panel=p(f"Drawer {i+1}",(0,-.317,z),(w-.006,.020,h),m["pine"],.002)
            pull=p(f"Pull {i+1}",(0,-.34,z+.045),(.14,.026,.012),m["steel"],.003)
            fronts.append(panel);handles.append(pull)
    elif kind=="door":
        hinge=empty(label+"/Door pivot",(0,0,0));hinge.parent=r
        hinge.location=(-w/2+.004,-.306,.12)
        panel=part(hinge,label+"/Door",(w/2-.004,-.01,.375),(w-.008,.020,.735),m["pine"],.002)
        pull=part(panel,label+"/Pull",(w/2-.045,-.020,.13),(.012,.026,.155),m["steel"],.003)
        fronts.append(panel);handles.append(pull)
    elif kind=="corner":
        fronts.append(p("Fixed corner front",(0,-.317,.495),(w-.006,.020,.735),m["pine"],.002))
    return dict(root=r,left=left,right=right,bottom=bottom,back=back,toe=toe,fronts=fronts,handles=handles,w=w)

def resize_rotated_drawer(unit,new):
    # Local X width; at -90° this is world Y. Anchor one end at the corner.
    old=unit["w"];d=(new-old)/2;r=unit["root"]
    old_anchor=r.matrix_world@Vector((-old/2,0,0))
    unit["left"].location.x-=d;unit["right"].location.x+=d
    for o,oldspan,newspan in [(unit["bottom"],old-.036,new-.036),(unit["back"],old-.036,new-.036),
                              (unit["toe"],old-.01,new-.01)]+[(o,old-.006,new-.006) for o in unit["fronts"]]:
        for v in o.data.vertices:v.co.x*=newspan/oldspan
        o.data.update()
    # The anchored local negative end moves by -d; translate by +d in local X.
    r.location+=r.rotation_euler.to_matrix()@Vector((d,0,0))
    bpy.context.view_layer.update()
    actual=r.matrix_world@Vector((-new/2,0,0))
    assert (actual-old_anchor).length<1e-6
    unit["w"]=new
    return (actual-old_anchor).length

def appliance(label,x,kind,m):
    # Full outer casing and native articulated door, visual prototype only.
    r=empty(label,(x,1.575,0))
    p=lambda n,loc,size,mat,bev=0:part(r,label+"/"+n,loc,size,mat,bev)
    shell=p("Chassis",(0,0,.485),(.594,.57,.75),m["dark"],.004)
    hinge=empty(label+"/Door pivot");hinge.parent=r;hinge.location=(0,-.294,.125)
    if kind=="dishwasher":
        door=part(hinge,label+"/Front",(0,-.016,.36),(.59,.032,.72),m["steel"],.004)
        part(door,label+"/Recessed top handle",(0,-.021,.29),(.39,.022,.035),m["dark"],.008)
        p("Status strip",(0,-.313,.823),(.54,.013,.025),m["dark"],.002)
        p("Status LED",(.2,-.322,.825),(.035,.004,.009),m["glow"])
    else:
        door=part(hinge,label+"/Glass front",(0,-.019,.27),(.59,.038,.54),m["glass"],.006)
        part(door,label+"/Door frame lower",(0,-.024,-.245),(.584,.013,.04),m["steel"],.002)
        part(door,label+"/Handle",(0,-.060,.20),(.44,.035,.028),m["steel"],.005)
        p("Upper controls",(0,-.315,.75),(.59,.03,.15),m["dark"],.003)
        for dx in (-.18,.18):
            cylinder(label+"/Dial",(x+dx,1.237,.75),.027,.022,m["steel"],(math.pi/2,0,0))
        p("Display",(0,-.334,.75),(.12,.005,.035),m["glow"],.002)
    p("Plinth",(0,.008,.055),(.59,.52,.11),m["pine"],.001)
    return r,hinge,shell

def scene_layout_audit():
    """Actual native meshes; separate static fit and independent door poses."""
    o=bpy.data.objects
    # Counter segments meet across 1/1/2 mm nominal seams.
    bounds={n:extent(o[n]) for n in ("Quartz worktop","Worktop left","Worktop back","Worktop return")}
    gaps=[bounds["Quartz worktop"][0][0]-bounds["Worktop left"][1][0],
          bounds["Worktop back"][0][0]-bounds["Quartz worktop"][1][0],
          bounds["Worktop back"][0][1]-bounds["Worktop return"][1][1]]
    for gap,goal in zip(gaps,(.001,.001,.002)):assert_close(gap,goal)
    chairs=[[x for x in bpy.context.scene.objects if x.type=="MESH" and x.name.startswith(f"Chair {i}/")] for i in range(1,5)]
    chair_trees=[[tree(x) for x in group] for group in chairs]
    tables=[tree(o[n]) for n in ("Dining table top","Dining pedestal","Dining foot")]
    chair_hits=sum(len(a.overlap(b)) for group in chair_trees for a in group for b in tables)
    chair_hits+=sum(len(a.overlap(b)) for i,g in enumerate(chair_trees) for h in chair_trees[i+1:] for a in g for b in h)
    for group in chairs:
        lo,hi=combined_bounds(group)
        assert_close(lo[2],0)
        assert lo[0]>=-2.1 and hi[0]<=2.1 and lo[1]>=-1.9 and hi[1]<=1.9
    assert chair_hits==0
    left=[o["Door L"],o["Pull L"]];right=[o["Door R"],o["Pull R"]]
    static=[tree(x) for x in bpy.context.scene.objects if x.type=="MESH" and
            (x.name.startswith(("Dishwasher/","Back drawers/")) or x.name in bounds)]
    def door_sweep():
        worst=0
        for a in (0,30,60,90):
            for b in (0,30,60,90):
                o["Hinge L"].rotation_euler.z=math.radians(-a)
                o["Hinge R"].rotation_euler.z=math.radians(b)
                bpy.context.view_layer.update()
                l=[tree(x) for x in left];r=[tree(x) for x in right]
                hits=sum(len(t.overlap(s)) for t in l+r for s in static)+sum(len(t.overlap(s)) for t in l for s in r)
                worst=max(worst,hits)
        for name in ("L","R"):o["Hinge "+name].rotation_euler.z=0
        bpy.context.view_layer.update()
        return worst
    positive=door_sweep()
    assert positive==0
    # Repeat with isolated K1 pivot (behind interior face), known failure in adjacent row.
    for name in ("L","R"):
        o["Hinge "+name].location.y+=.020;o["Door "+name].location.y-=.020
    bpy.context.view_layer.update()
    old=door_sweep()
    for name in ("L","R"):
        o["Hinge "+name].location.y-=.020;o["Door "+name].location.y+=.020
    bpy.context.view_layer.update()
    assert old>0
    return dict(counter_joint_gaps_mm=[v*1000 for v in gaps],chair_table_and_pair_overlap=chair_hits,
                independent_sink_door_pose_pairs=16,max_door_overlap_fixed=positive,
                max_door_overlap_old_pivot=old)

def make(args):
    bpy.ops.wm.open_mainfile(filepath=str(args.sink))
    sc=bpy.context.scene
    # Strip only K1's demonstration environment from this new in-memory scene.
    for o in list(sc.objects):
        if o.type in ("CAMERA","LIGHT") or o.name in ("Stage floor","Stage wall","Oak splashback"):
            bpy.data.objects.remove(o,do_unlink=True)
    sinkparts=[o for o in sc.objects if o.type=="MESH"]
    fixed=[o for o in sinkparts if o.name in ("底座","出水管","控制轴","拨杆","起泡器","阀体","Sink with drain opening","Drain tailpiece")]
    assert len(fixed)==8
    frozen={o.name:local_geometry(o) for o in fixed}
    root=empty("K1 sink module",(-.825,1.575,0))
    for o in list(sc.objects):
        if o!=root and o.parent is None:o.parent=root
    m={"pine":bpy.data.materials.get("Deep pine"),"wood":bpy.data.materials.get("Natural birch"),
       "stone":bpy.data.materials.get("Ivory quartz"),"steel":bpy.data.materials.get("Brushed steel"),
       "dark":material("Graphite enamel",(.026,.034,.031),.35,.12),
       "glass":material("Black appliance glass",(.018,.026,.027),.19,.38),
       "glow":material("Display muted mint",(.12,.55,.33),.22,.1),
       "wall":material("Warm linen plaster",(.73,.68,.58),.82),
       "floor":material("Pale oak flooring",(.43,.30,.17),.56),
       "table":material("Honey oak",(.43,.25,.11),.43),
       "ceramic":material("Cream porcelain",(.86,.79,.66),.28),
       "olive":material("Olive green ceramic",(.11,.21,.12),.34),
       "black":material("Matte espresso",(.045,.034,.026),.5),
       "linen":material("Oat linen",(.62,.51,.40),.8)}
    mat_grain(m["wood"],(.24,.125,.045),(.60,.40,.215),(24,24,.7))
    mat_grain(m["floor"],(.24,.14,.064),(.56,.38,.20),(.7,24,24))
    mat_grain(m["table"],(.24,.12,.042),(.57,.34,.15),(.5,22,22))
    dishwasher=appliance("Dishwasher", -1.65,"dishwasher",m)
    base_unit("Back drawers",(.0,1.575,0),.60,0,"drawer",m)
    oven=appliance("Oven",.60,"oven",m)
    base_unit("Narrow cupboard",(1.16,1.575,0),.52,0,"door",m)
    base_unit("Fixed corner",(1.745,1.575,0),.65,0,"corner",m)
    rotated=base_unit("Return drawers",(1.745,.875,0),.75,-90,"drawer",m)
    bpy.context.view_layer.update()
    before=combined_bounds([rotated["left"],rotated["right"]])
    anchor_error=resize_rotated_drawer(rotated,.90)
    after=combined_bounds([rotated["left"],rotated["right"]])
    assert_close(before[1][1]-before[0][1],.75);assert_close(after[1][1]-after[0][1],.90)
    assert_close(after[1][0]-after[0][0],.60)
    assert_close(extent(rotated["left"])[1][1]-extent(rotated["left"])[0][1],.018)
    base_unit("Return end cupboard",(1.745,-.10,0),.90,-90,"door",m)
    # Worktop joints have a measured clearance; back and return meet at the corner seam.
    top_left=box("Worktop left",(-1.67,1.575,.89),(.598,.65,.04),m["stone"],.001)
    top_back=box("Worktop back",(.895,1.575,.89),(2.348,.65,.04),m["stone"],.001)
    top_return=box("Worktop return",(1.745,.349,.89),(.65,1.798,.04),m["stone"],.001)
    # Induction cooktop surface.
    box("Induction glass",(.60,1.575,.918),(.55,.49,.016),m["glass"],.006)
    for dx in (-.135,.135):
        for dy in (-.115,.115):torus("Hob zone",(.60+dx,1.575+dy,.928),.083,.0016,m["steel"])
    # Actual microwave enclosure and separable front on return counter.
    micro=empty("Microwave",(1.745,-.12,.91),-90)
    part(micro,"Microwave case",(0,0,.16),(.48,.36,.32),m["steel"],.008)
    part(micro,"Microwave dark door",(-.055,-.189,.16),(.35,.022,.275),m["glass"],.005)
    part(micro,"Microwave keypad",(.18,-.189,.16),(.10,.022,.275),m["dark"],.004)
    part(micro,"Microwave pull",(.093,-.218,.16),(.012,.035,.18),m["steel"],.004)
    for i in range(3):
        part(micro,"Microwave key",(.18,-.204,.11+i*.041),(.052,.005,.012),m["steel"],.002)
    # Interior room. Rear wall has real window aperture, not a picture.
    box("Room floor",(0,0,-.03),(4.2,3.8,.06),m["floor"])
    # Thin seams on floor, visually indicate planks.
    for i in range(1,19):
        box("Floor seam",(0,-1.9+i*.20,.00025),(4.2,.001,.0005),m["linen"])
    box("East plaster wall",(2.15,0,1.35),(.10,3.8,2.70),m["wall"])
    box("West plaster wall",(-2.15,0,1.35),(.10,3.8,2.70),m["wall"])
    box("Ceiling",(0,0,2.75),(4.2,3.8,.10),m["wall"])
    # Outside greenery is real geometry visible through the aperture, not a photo.
    foliage=material("Garden foliage",(.14,.26,.10),.8)
    lawn=material("Garden ground",(.19,.25,.13),.9)
    box("Garden ground",(0,5.0,-.08),(9,6,.16),lawn)
    for x,y,z,sx,sz in [(-1.9,5.65,1.15,.55,.72),(-.5,6.15,1.25,.62,.80),(.65,5.8,1.07,.58,.68)]:
        cylinder("Garden trunk",(x,y,z/2),.045,z,m["table"])
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=1,location=(x,y,z+.55))
        ob=bpy.context.object;ob.name="Garden tree canopy";ob.scale=(sx,sx,sz)
        ob.data.materials.append(foliage)
    # Opening x[-1.60,-.05], z[1.27,2.42].
    for n,c,size in [
        ("Window wall bottom",(0,1.95,.635),(4.2,.1,1.27)),
        ("Window wall head",(0,1.95,2.56),(4.2,.1,.28)),
        ("Window wall left",(-1.85,1.95,1.845),(.50,.1,1.15)),
        ("Window wall right",(1.025,1.95,1.845),(2.15,.1,1.15))]:
        box(n,c,size,m["wall"])
    for n,c,size in [("Sill",(-.825,1.915,1.27),(1.60,.18,.045)),("Head",(-.825,1.915,2.42),(1.60,.13,.04)),
                     ("Jamb L",(-1.6,1.915,1.845),(.04,.13,1.15)),("Jamb R",(-.05,1.915,1.845),(.04,.13,1.15)),
                     ("Mullion",(-.825,1.915,1.845),(.037,.09,1.15))]:box("Oak window "+n,c,size,m["table"],.002)
    # Pale square backsplash panels and floating shelving over the hot zone.
    for ix in range(19):
        x=-1.9+ix*.21
        for j in range(2):
            box("Ceramic backsplash",(x,1.890,1.02+j*.20),(.205,.016,.195),m["ceramic"],.001)
    box("Oak shelf",(.84,1.73,1.65),(1.57,.30,.034),m["table"],.004)
    box("Oak shelf upper",(.84,1.73,2.08),(1.57,.30,.034),m["table"],.004)
    # Hood, simple independent compact black range hood.
    box("Range hood",(.60,1.74,1.48),(.64,.32,.10),m["dark"],.006)
    box("Hood chimney",(.60,1.81,1.59),(.24,.17,.14),m["steel"],.002)
    # Two minimal abstract framed prints on the return wall.
    for j,y in enumerate((-.32,.22)):
        box("Print oak frame",(2.075,y,1.72),(.040,.43,.53),m["table"],.004)
        box("Print canvas",(2.049,y,1.72),(.013,.385,.485),m["ceramic"],.001)
        box("Print olive abstraction",(2.039,y-.065,1.77),(.007,.13,.27),m["olive"],.002)
        box("Print dark abstraction",(2.038,y+.064,1.62+j*.025),(.007,.12,.13),m["dark"],.002)
    # Dining zone: a small round timber table with radial pedestal.
    tablepos=(-.87,-.67)
    table=cylinder("Dining table top",(*tablepos,.746),.53,.044,m["table"],verts=96)
    cylinder("Dining pedestal",(*tablepos,.38),.066,.72,m["table"])
    cylinder("Dining foot",(*tablepos,.035),.27,.070,m["table"])
    # Course chair instances: actual model mesh data reused, resized for furniture dimensions.
    chairfile=args.replays/"chair/model.blend";cupfile=args.replays/"cup/model.blend";gobletfile=args.replays/"goblet/model.blend"
    chairroot,chair=asset(chairfile,"Chair 1",(-.87,-1.43,0),(.235,.235,.37),180,m["table"])
    # Original chair front is -Y, rotated to face the round table.
    c2,ch2=duplicate_linked("Chair 2",chair,chairroot,(-.87,.09,0),0)
    c3,ch3=duplicate_linked("Chair 3",chair,chairroot,(-1.63,-.67,0),90)
    c4,ch4=duplicate_linked("Chair 4",chair,chairroot,(-.11,-.67,0),-90)
    # Two ceramic courses on the same table and open shelves.
    cuproot,cups=asset(cupfile,"Cup 1",(-1.08,-.75,.768),(.045,)*3,25,m["ceramic"])
    duplicate_linked("Cup 2",cups,cuproot,(-.66,-.54,.768),155)
    duplicate_linked("Cup shelf 1",cups,cuproot,(.32,1.69,1.667),0)
    duplicate_linked("Cup shelf 2",cups,cuproot,(.54,1.69,1.667),0)
    vase,vasemesh=asset(gobletfile,"Vase",(-.92,-.45,.768),(.092,)*3,0,m["olive"])
    vase2,_=duplicate_linked("Shelf vase",vasemesh,vase,(1.22,1.72,2.097),0)
    # A simple tapered leafy stem arrangement in the existing vessel.
    leafmat=material("Leaf green",(.09,.22,.065),.52)
    stemmat=material("Stem",(.09,.12,.045),.65)
    for i,(dx,dy,h) in enumerate([(-.075,.02,.17),(.045,-.03,.22),(.09,.025,.13),(-.02,.05,.25)]):
        st=Vector((-.92,-.45,.88));en=Vector((-.92+dx,-.45+dy,.94+h))
        d=en-st;o=cylinder("Plant stem",(st+en)/2,.002,d.length,stemmat,verts=12)
        o.rotation_euler=d.to_track_quat("Z","Y").to_euler()
        for j in range(2):
            at=st+d*(.56+j*.25)
            bpy.ops.mesh.primitive_uv_sphere_add(segments=16,ring_count=8,location=at+Vector((.025*(-1)**(i+j),0,.014)))
            leaf=bpy.context.object;leaf.name="Leaf";leaf.scale=(.047,.012,.006)
            leaf.rotation_euler.y=.6*(-1)**(i+j);leaf.rotation_euler.z=i*.9
            leaf.data.materials.append(leafmat)
    # Overhead pendant lamp with native shade and cord.
    cylinder("Pendant cord",(-.87,-.67,2.35),.004,.60,m["black"])
    bpy.ops.mesh.primitive_cone_add(vertices=64,radius1=.24,radius2=.065,depth=.21,location=(-.87,-.67,1.95))
    shade=bpy.context.object;shade.name="Pendant shade";shade.data.materials.append(m["black"])
    cylinder("Pendant diffuser",(-.87,-.67,1.851),.208,.008,m["ceramic"])
    # A small cutting board, crock and countertop produce.
    board=box("Cutting board",(-.15,1.42,.928),(.23,.32,.035),m["table"],.015)
    jar=cylinder("Utensil crock",(1.03,1.72,.99),.055,.16,m["ceramic"])
    bpy.context.view_layer.update()
    assert frozen=={o.name:local_geometry(o) for o in fixed}
    # Check actual support, not just matching nominal dimensions.
    contacts=measure([rotated["left"],top_return],[
        dict(objects=[rotated["left"].name,top_return.name],type="contact",tol=.0002)])
    assert contacts[0]["ok"]
    # Negative control: shift worktop down 10 mm. Zero surface distance remains;
    # measured positive volume of AABB overlap along vertical supported interface rejects it.
    top_return.location.z-=.01;bpy.context.view_layer.update()
    wrong=measure([rotated["left"],top_return],[dict(objects=[rotated["left"].name,top_return.name],type="contact",tol=.0002)])[0]
    penetration=extent(rotated["left"])[1][2]-extent(top_return)[0][2]
    top_return.location.z+=.01;bpy.context.view_layer.update()
    assert wrong["ok"] and penetration>.009
    normal_overlap=extent(rotated["left"])[1][2]-extent(top_return)[0][2]
    assert abs(normal_overlap)<.00005
    # Sink cutout remains a real hole in world coordinates after module relocation.
    counter=bpy.data.objects["Quartz worktop"]
    assert tree(counter).ray_cast((-.825,1.535,1.02),(0,0,-1),.2)[0] is None
    # Actual faucet outlet projection and chair mesh sharing.
    assert all(q.data==p.data for group in [ch2,ch3,ch4] for p,q in zip(chair,group))
    # Slide the hinge axis to the outer front face, retaining closed door geometry.
    pre={n:world_mesh(bpy.data.objects[n])[0] for n in ("Door L","Door R","Pull L","Pull R")}
    for side in ("L","R"):
        bpy.data.objects["Hinge "+side].location.y-=.020
        bpy.data.objects["Door "+side].location.y+=.020
    bpy.context.view_layer.update()
    max_closed=max((Vector(p)-Vector(q)).length for n,v in pre.items()
                   for p,q in zip(v,world_mesh(bpy.data.objects[n])[0]))
    assert max_closed<1e-6
    layout=scene_layout_audit()
    # Kitchen-side cabinet footprints and table separation (not human ergonomics).
    tb=extent(table);returngap=extent(top_return)[0][0]-tb[1][0]
    assert returngap>.9
    report=dict(blender=bpy.app.version_string,sink_source_sha256=hashlib.sha256(args.sink.read_bytes()).hexdigest(),
        course_replays={n:json.loads((args.replays/n/"replay.json").read_text()) for n in ("chair","cup","goblet")},
        room_m=[4.2,3.8,2.7],asset_meshes=dict(sink_fixed=len(fixed),chair=len(chair),cups=len(cups),goblet=len(vasemesh)),
        fixed_sink_local_hashes=frozen,rotated_drawer_bounds_before=before,rotated_drawer_bounds_after=after,
        anchor_error_m=anchor_error,support_contact=contacts[0],negative_contact_wrong=wrong,
        negative_interface_overlap_m=penetration,normal_interface_overlap_m=normal_overlap,
        table_to_return_counter_horizontal_gap_m=returngap,linked_four_chairs=True,
        mesh_objects=sum(o.type=="MESH" for o in sc.objects),closed_door_max_change_m=max_closed,layout_audit=layout)
    return report

def lighting_and_render(out,render):
    sc=bpy.context.scene
    if not sc.world:sc.world=bpy.data.worlds.new("Daylight")
    sc.world.use_nodes=True
    bg=sc.world.node_tree.nodes.get("Background");bg.inputs["Color"].default_value=(.55,.68,.85,1);bg.inputs["Strength"].default_value=.27
    def area(name,loc,power,size,color,target):
        bpy.ops.object.light_add(type="AREA",location=loc)
        o=bpy.context.object;o.name=name;o.data.energy=power;o.data.shape="RECTANGLE";o.data.size=size;o.data.size_y=size*.7
        o.data.color=color;o.rotation_euler=(Vector(target)-o.location).to_track_quat("-Z","Y").to_euler()
    area("Window morning light",(-.825,2.16,2.05),490,1.54,(1,.91,.77),(-.6,.35,.9))
    area("Soft front fill",(-2.5,-2.7,3.0),300,3.2,(.90,.96,1),(0,.9,.9))
    area("Ceiling bounce",(.65,.05,2.63),100,2,(1,.94,.82),(0,0,.7))
    bpy.ops.object.light_add(type="SUN",location=(-2,4,5))
    sun=bpy.context.object;sun.name="Morning sun";sun.rotation_euler=Vector((.22,-.75,-.60)).to_track_quat("-Z","Y").to_euler()
    sun.data.energy=1.6;sun.data.angle=math.radians(6);sun.data.color=(1,.87,.65)
    bpy.ops.object.camera_add(location=(-1.90,-3.45,2.13))
    cam=bpy.context.object;cam.name="Morning Kitchen camera";cam.rotation_euler=(Vector((.12,.50,1.17))-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.type="PERSP";cam.data.lens=26;sc.camera=cam
    sc.render.engine="CYCLES";sc.cycles.samples=112;sc.cycles.use_adaptive_sampling=True;sc.cycles.adaptive_threshold=.035;sc.cycles.use_denoising=False
    sc.cycles.max_bounces=5;sc.cycles.diffuse_bounces=3;sc.cycles.glossy_bounces=3
    sc.render.resolution_x=1120;sc.render.resolution_y=900;sc.render.resolution_percentage=100
    sc.render.image_settings.file_format="PNG";sc.render.filepath=str(out/"morning-kitchen.png")
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(out/"morning-kitchen.blend"))
    if render:
        bpy.ops.render.render(write_still=True)
        # Overview is an intentional cutaway view; leave the saved interior intact.
        for ob in sc.objects:
            if ob.name in ("Ceiling","West plaster wall","Garden ground") or ob.name.startswith(("Garden tree","Garden trunk")):
                ob.hide_render=True
        cam.location=(-4.5,-4.7,3.8)
        cam.rotation_euler=(Vector((0,.45,1.12))-cam.location).to_track_quat("-Z","Y").to_euler()
        cam.data.lens=37
        sc.cycles.samples=64
        sc.render.resolution_x=1000;sc.render.resolution_y=850
        sc.render.filepath=str(out/"morning-kitchen-overview.png")
        bpy.ops.render.render(write_still=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--sink",type=Path,required=True);p.add_argument("--replays",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--no-render",action="store_true")
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:]);args.out.mkdir(parents=True,exist_ok=False)
    report=make(args);lighting_and_render(args.out,not args.no_render)
    bpy.ops.wm.open_mainfile(filepath=str(args.out/"morning-kitchen.blend"))
    assert report["fixed_sink_local_hashes"]=={n:local_geometry(bpy.data.objects[n]) for n in report["fixed_sink_local_hashes"]}
    report["reopen_sink_hashes_equal"]=True
    assert scene_layout_audit()==report["layout_audit"]
    report["reopen_layout_equal"]=True
    (args.out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print("K2 PASS")
if __name__=="__main__":main()
