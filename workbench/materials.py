"""Shared procedural materials for workbench scenes (Blender side, no texture files).

These used to live inside individual workbench scripts: the same oak / linen shader
graph got re-typed in every new scene, which is why the bedroom pass had to rebuild
wood grain from scratch after the `Wave`-texture attempt failed.  Keep one copy here
and let scenes import it.

Everything is Object-space, so grain and weave follow each part instead of the world.
"""
import bpy


def _sock(node, name, value):
    """Set a Principled input only if this Blender version still has it."""
    if name in node.inputs:
        node.inputs[name].default_value = value


def wood(name, axis, dark=(0.40, 0.27, 0.15), light=(0.53, 0.38, 0.23)):
    """Oak: broad tonal variation plus fine streaks as bump, both stretched along ``axis``.

    ``axis`` is the part's long axis in its own Object space ("X"/"Y"/"Z"), so a headboard
    scaled along X and a slat along Y both show grain running lengthwise.
    """
    grain = {"X": (0.06, 55.0, 55.0), "Y": (55.0, 0.06, 55.0), "Z": (55.0, 55.0, 0.06)}[axis]
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    _sock(b, "Roughness", 0.46); _sock(b, "Specular IOR Level", 0.38)
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = grain
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    tone = nt.nodes.new("ShaderNodeTexNoise")
    tone.inputs["Scale"].default_value = 0.55; tone.inputs["Detail"].default_value = 2.0
    nt.links.new(mp.outputs["Vector"], tone.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.34; ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].position = 0.68; ramp.color_ramp.elements[1].color = (*light, 1)
    nt.links.new(tone.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])

    streak = nt.nodes.new("ShaderNodeTexNoise")     # thin grain lines: bump only, never colour
    streak.inputs["Scale"].default_value = 7.0; streak.inputs["Detail"].default_value = 5.0
    nt.links.new(mp.outputs["Vector"], streak.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.22
    nt.links.new(streak.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def fabric(name, rgb, rough=0.94, sheen=0.55, bump_scale=260.0, bump_strength=0.14,
           quilt=0.0, slub=0.0):
    """Linen/cotton: micro-normal + sheen, optional 2-4 cm ``slub`` and ``quilt`` grid."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    _sock(b, "Base Color", (*rgb, 1)); _sock(b, "Roughness", rough)
    _sock(b, "Sheen Weight", sheen); _sock(b, "Sheen Roughness", 0.35)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = bump_scale
    nz.inputs["Detail"].default_value = 8.0
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = bump_strength
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    if slub:                                   # coarse yarn so linen reads at close range
        sl = nt.nodes.new("ShaderNodeTexNoise"); sl.inputs["Scale"].default_value = 26.0
        sl.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], sl.inputs["Vector"])
        sb = nt.nodes.new("ShaderNodeBump"); sb.inputs["Strength"].default_value = slub
        nt.links.new(sl.outputs["Fac"], sb.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], sb.inputs["Normal"])
        nt.links.new(sb.outputs["Normal"], b.inputs["Normal"])
    if quilt:                                  # baffle-box quilting: soft grid, bump only
        ck = nt.nodes.new("ShaderNodeTexChecker")
        ck.inputs["Scale"].default_value = quilt
        nt.links.new(tc.outputs["Object"], ck.inputs["Vector"])
        qb = nt.nodes.new("ShaderNodeBump"); qb.inputs["Strength"].default_value = 0.5
        if "Distance" in qb.inputs: qb.inputs["Distance"].default_value = 0.02
        nt.links.new(ck.outputs["Fac"], qb.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], qb.inputs["Normal"])
        nt.links.new(qb.outputs["Normal"], b.inputs["Normal"])
    return m