# -*- coding: utf-8 -*-
"""Resolve which mesh is the face / hair / body / armature, by structure not by literal name.

Why: `probe_character_r9.py` used to do `bpy.data.objects["Hair001"]`, so it only ran on the
one template whose hair object happened to be called that. The same rig family also ships a
variant where the object is `Hair` (and `Hair_Strand_L`, `Bow_Asym`, `Boot_L`… alongside),
which broke the script with a KeyError before any character was produced.

This module is pure Python on purpose: it takes plain dicts, so it can be unit-tested without
Blender. Collect the descriptors in Blender with `describe_objects()`, then call `resolve()`.

Descriptor keys: name, type, parent, verts, keys, mods (list of modifier types), mats (list).

    >>> rig = resolve(describe_objects(bpy.data.objects))
    >>> rig["face"], rig["hair"], rig["body"], rig["armature"]
    ('Face', 'Hair', 'Body', 'Armature')

`resolve()` raises `RigSemanticsError` rather than guessing when a required slot is missing:
a wrong-but-silent pick is worse than a loud stop, because every later measurement would be
attached to the wrong mesh.
"""
from __future__ import annotations

import re

FACE_HINTS = re.compile(r"(face|頭|头|顔|颜)", re.IGNORECASE)
HAIR_HINTS = re.compile(r"(hair|髮|发)", re.IGNORECASE)
STRAND_HINTS = re.compile(r"(strand|wisp|bangs|ahoge)", re.IGNORECASE)
BODY_HINTS = re.compile(r"(body|skin|素体)", re.IGNORECASE)

FACE_MIN_KEYS = 10       # a VRM face carries the 47–57 expression keys; hair/skirt carry 0–2
HAIR_MAX_KEYS = 8        # keeps a shape-keyed face from being mistaken for hair


class RigSemanticsError(ValueError):
    """The asset does not contain a slot we are willing to edit."""


def describe_objects(objects) -> list[dict]:
    """Turn Blender objects into plain dicts (the only place that touches bpy)."""
    rows = []
    for ob in objects:
        row = {
            "name": ob.name,
            "type": ob.type,
            "parent": ob.parent.name if ob.parent else None,
            "verts": 0,
            "keys": 0,
            "mods": [m.type for m in getattr(ob, "modifiers", [])],
            "mats": [],
        }
        if ob.type == "MESH":
            row["verts"] = len(ob.data.vertices)
            row["keys"] = len(ob.data.shape_keys.key_blocks) if ob.data.shape_keys else 0
            row["mats"] = [s.material.name for s in ob.material_slots if s.material]
        rows.append(row)
    return rows


def _pick_armature(descriptors, meshes):
    arms = [d for d in descriptors if d["type"] == "ARMATURE"]
    if not arms:
        return None, "no ARMATURE object in the asset"

    def score(arm):
        children = sum(1 for m in meshes if m.get("parent") == arm["name"])
        return (children, arm["name"] == "Armature", -len(arm["name"]))

    best = max(arms, key=score)
    note = None
    if len(arms) > 1:
        note = f"{len(arms)} armatures, chose {best['name']!r} (most parented meshes)"
    return best["name"], note


def _pick_face(meshes):
    keyed = [m for m in meshes if m["keys"] >= FACE_MIN_KEYS]
    if not keyed:
        best = max(meshes, key=lambda m: m["keys"]) if meshes else None
        raise RigSemanticsError(
            "no mesh with >=%d shape keys (found max %d on %r) — this is not a VRM face rig"
            % (FACE_MIN_KEYS, best["keys"] if best else 0, best["name"] if best else None))
    named = [m for m in keyed if FACE_HINTS.search(m["name"])]
    pool = named or keyed
    best = max(pool, key=lambda m: (m["keys"], -m["verts"]))
    confidence = "explicit" if FACE_HINTS.search(best["name"]) else "structural"
    note = None if named else "no name matches face — picked the mesh with most shape keys"
    return best["name"], confidence, note


def _pick_hair(meshes, taken):
    pool = [m for m in meshes if m["name"] not in taken and HAIR_HINTS.search(m["name"])]
    if not pool:
        raise RigSemanticsError("no mesh name matches hair — cannot restyle hair")
    big = [m for m in pool if not STRAND_HINTS.search(m["name"])] or pool
    best = max(big, key=lambda m: (m["verts"], m["keys"]))
    confidence = "explicit" if best["name"].lower() == "hair" else "hinted"
    note = None
    dropped = [m["name"] for m in pool if m["name"] != best["name"]]
    if dropped:
        note = "hair candidates %s — chose %r (%d verts)" % (dropped, best["name"], best["verts"])
    return best["name"], confidence, note


def _pick_body(meshes, taken):
    pool = [m for m in meshes if m["name"] not in taken and "ARMATURE" in m["mods"]]
    if not pool:
        pool = [m for m in meshes if m["name"] not in taken]
    if not pool:
        raise RigSemanticsError("no candidate mesh left for the body")
    named = [m for m in pool if BODY_HINTS.search(m["name"]) and m["keys"] <= 2]
    best = max(named or pool, key=lambda m: (m["verts"], -m["keys"]))
    confidence = "explicit" if best["name"].lower() == "body" else "structural"
    return best["name"], confidence, None


def resolve(descriptors, need_hair: bool = True) -> dict:
    """Return {'face','hair','body','armature','confidence':{...},'notes':[...],'objects':[...]}."""
    meshes = [d for d in descriptors if d["type"] == "MESH"]
    if not meshes:
        raise RigSemanticsError("asset contains no mesh objects")

    armature, arm_note = _pick_armature(descriptors, meshes)
    face, face_conf, face_note = _pick_face(meshes)
    taken = {face}
    confidence = {"face": face_conf}
    notes = [n for n in (face_note, arm_note) if n]

    hair = None
    if need_hair:
        hair, hair_conf, hair_note = _pick_hair(meshes, taken)
        taken.add(hair)
        confidence["hair"] = hair_conf
        if hair_note:
            notes.append(hair_note)
    body, body_conf, body_note = _pick_body(meshes, taken)
    confidence["body"] = body_conf
    if body_note:
        notes.append(body_note)
    if armature is None:
        raise RigSemanticsError("asset contains no armature")
    confidence["armature"] = "structural"
    taken.add(body)
    return {
        "face": face,
        "hair": hair,
        "body": body,
        "armature": armature,
        "confidence": confidence,
        "notes": notes,
        "object_count": len(descriptors),
        "mesh_count": len(meshes),
        "unused": sorted(m["name"] for m in meshes if m["name"] not in taken),
    }


def materials_by_role(descriptors, rig: dict) -> dict:
    """Which material sits on which slot — lets a variant template run with missing materials."""
    out = {"face": [], "hair": [], "body": [], "all": sorted({n for d in descriptors for n in d.get("mats") or []})}
    for d in descriptors:
        if d["name"] == rig.get("face"):
            out["face"] = d.get("mats") or []
        elif d["name"] == rig.get("hair"):
            out["hair"] = d.get("mats") or []
        elif d["name"] == rig.get("body"):
            out["body"] = d.get("mats") or []
    return out