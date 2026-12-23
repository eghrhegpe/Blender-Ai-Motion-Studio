"""Localized texture-only sock tint for an audited VRoid skin material.

No UVs or mesh changes. Rasterize texel centers from bind-pose skin triangles,
protect texels also covered by other faces, restrict to existing dark opaque
leg texels, and create a separate packed tinted image. Preserve alpha & all
non-target pixels. This intentionally does not reconstruct skin or change length.
"""
import bpy
import numpy as np


def face_mask(uv, polygons, width, height):
    mask = np.zeros((height, width), dtype=bool)
    for p in polygons:
        ps = np.array([tuple(uv[i].uv) for i in p.loop_indices])
        for i in range(1,len(ps)-1):
            a,b,c = ps[[0,i,i+1]]
            lo = np.maximum(np.floor(np.min([a,b,c],0)*[width,height]).astype(int),0)
            hi = np.minimum(np.ceil(np.max([a,b,c],0)*[width,height]).astype(int),[width,height])
            if np.any(hi<=lo):
                continue
            u=(np.arange(lo[0],hi[0])+.5)/width
            v=(np.arange(lo[1],hi[1])+.5)/height
            x,y=np.meshgrid(u,v)
            d=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
            if abs(d)<1e-18:
                continue
            w0=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/d
            w1=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/d
            mask[lo[1]:hi[1],lo[0]:hi[0]] |= (w0>=-1e-9)&(w1>=-1e-9)&(w0+w1<=1+1e-9)
    return mask


def image_pixels(im):
    w,h=im.size
    pixels=np.empty(w*h*4,np.float32)
    im.pixels.foreach_get(pixels)
    return pixels.reshape(h,w,4)


def install_tint(body):
    # Scope strictly to a matching skin material with a single image node.
    skin=[(i,m) for i,m in enumerate(body.data.materials) if m and m.name.endswith("_SKIN")]
    assert len(skin)==1
    idx, original=skin[0]
    mat=original.copy(); mat.name="V01 Skin (sock tint)"
    body.data.materials[idx]=mat
    nodes=mat.node_tree.nodes; links=mat.node_tree.links
    textures=[n for n in nodes if n.type=="TEX_IMAGE" and n.image]
    assert len(textures)==1
    tex=textures[0]; im=tex.image
    pixels=image_pixels(im); h,w,_=pixels.shape
    polys=[p for p in body.data.polygons if p.material_index==idx]
    target=[]; protected=[]
    for p in polys:
        z=[(body.matrix_world @ body.data.vertices[i].co).z for i in p.vertices]
        # All vertices below the measured skin/sock transition region.
        (target if max(z)<.55 else protected).append(p)
    uv=body.data.uv_layers.active.data
    legs=face_mask(uv,target,w,h)
    other=face_mask(uv,protected,w,h)
    dark=(pixels[:,:,:3].max(2)<.25)&(pixels[:,:,3]>.95)
    permitted=legs & ~other & dark
    assert permitted.any()
    edited=pixels.copy()
    edited[permitted,:3]=np.clip(edited[permitted,:3]*np.array([.58,1.12,1.50],dtype=np.float32),0,1)
    diff=(edited!=pixels).any(2)
    assert not np.any(diff&~permitted) and np.array_equal(edited[:,:,3],pixels[:,:,3])
    tinted=bpy.data.images.new("V01 Sock Tint",width=w,height=h,alpha=True,float_buffer=False)
    tinted.colorspace_settings.name=im.colorspace_settings.name
    tinted.alpha_mode=im.alpha_mode
    tinted.pixels.foreach_set(edited.ravel()); tinted.update(); tinted.pack()
    packed=image_pixels(tinted)
    # Byte-backed source and destination: unchanged region is exactly equal.
    np.testing.assert_allclose(packed[~permitted],pixels[~permitted],atol=1e-7,rtol=0)
    assert np.array_equal(packed[:,:,3],pixels[:,:,3])
    outputs=list(tex.outputs["Color"].links)
    assert outputs
    color=nodes.new("ShaderNodeTexImage"); color.name="V01 Sock Tint Image"; color.image=tinted
    color.interpolation=tex.interpolation; color.extension=tex.extension; color.projection=tex.projection
    for link in tex.inputs["Vector"].links:
        links.new(link.from_socket,color.inputs["Vector"])
    mix=nodes.new("ShaderNodeMixRGB"); mix.name="V01 Sock Tint Mix"; mix.label="Sock tint (0 = original)"
    links.new(tex.outputs["Color"],mix.inputs[1]); links.new(color.outputs["Color"],mix.inputs[2])
    for l in outputs:
        to=l.to_socket; links.remove(l); links.new(mix.outputs["Color"],to)
    body["SockTint"]=0.0
    body.id_properties_ui("SockTint").update(min=0.0,max=1.0,description="0 original sock texture, 1 blue-green tint")
    drv=mix.inputs[0].driver_add("default_value").driver
    drv.type="AVERAGE"
    var=drv.variables.new(); var.type="SINGLE_PROP"; var.name="tint"
    var.targets[0].id=body; var.targets[0].data_path='["SockTint"]'
    body.update_tag(); bpy.context.view_layer.update()
    assert mix.inputs[0].default_value==0
    return {"original_material":original.name,"edited_material":mat.name,"original_image":im.name,
            "edited_image":tinted.name,"image_size":[w,h],"target_faces":len(target),
            "protected_faces":len(protected),"masked_texels":int(permitted.sum()),
            "changed_texels":int(diff.sum()),"shared_uv_texels_protected":int((legs&other).sum()),
            "outside_mask_unchanged":True,"alpha_unchanged":True}, permitted, pixels


def verify_tint(body, report, permitted, pixels):
    mat=bpy.data.materials[report["edited_material"]]; nodes=mat.node_tree.nodes
    original=bpy.data.images[report["original_image"]]
    tinted=bpy.data.images[report["edited_image"]]
    np.testing.assert_array_equal(image_pixels(original),pixels)
    restored=image_pixels(tinted)
    np.testing.assert_allclose(restored[~permitted],pixels[~permitted],atol=1e-7,rtol=0)
    assert np.count_nonzero(np.any(restored!=pixels,axis=2))==report["changed_texels"]
    assert np.array_equal(image_pixels(tinted)[:,:,3],pixels[:,:,3])
    for value in (0.0,1.0,0.0):
        body["SockTint"]=value; body.update_tag(); bpy.context.view_layer.update()
        assert abs(nodes["V01 Sock Tint Mix"].inputs[0].default_value-value)<1e-6
