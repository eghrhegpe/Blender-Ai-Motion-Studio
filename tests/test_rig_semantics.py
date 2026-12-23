# test-suite: unit order=40
"""Rig resolution must survive a different object naming in the same rig family."""
import json
import unittest
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workbench" / "r-experiments"))

from rig_semantics import (RigSemanticsError, materials_by_role, mute_deformers,  # noqa: E402
                           neutralise_pose, resolve)


def mesh(name, verts, keys=0, mods=("ARMATURE",), parent="Armature", mats=()):
    return {"name": name, "type": "MESH", "parent": parent, "verts": verts, "keys": keys,
            "mods": list(mods), "mats": list(mats)}


ARM = {"name": "Armature", "type": "ARMATURE", "parent": None, "verts": 0, "keys": 0, "mods": [], "mats": []}

# Real object tables, copied from the two templates this repo actually has.
TEMPLATE_ROUND4 = [
    ARM,
    mesh("Body", 5000, 0),
    mesh("Face", 2054, 57, mats=["F00_000_00_FaceMouth_00_FACE"]),
    mesh("Hair001", 9000, 2, mats=["F00_000_Hair_00_HAIR_01"]),
    mesh("Tops", 1400, 0), mesh("Skirt", 700, 2),
]
TEMPLATE_UNIFIED = [
    ARM,
    mesh("Body", 4648, 0, mats=["R3 Skin (over-knee sock)"]),
    mesh("Face", 2054, 57, mats=["F00_000_00_FaceMouth_00_FACE"]),
    mesh("Hair", 10028, 2, mats=["F00_000_Hair_00_HAIR_01"]),
    mesh("Hair_Strand_L", 42, 0, mats=["R3 Hair Strand Brown.001"]),
    mesh("Bow_Asym", 1854, 0), mesh("Boot_L", 1480, 0), mesh("Boot_R", 1480, 0),
    mesh("Part_Shoes", 542, 0), mesh("Skirt", 742, 2), mesh("Tops", 1425, 0),
    {"name": "Hairs", "type": "EMPTY", "parent": None, "verts": 0, "keys": 0, "mods": [], "mats": []},
]


class ResolveTest(unittest.TestCase):
    def test_round4_template_keeps_historical_names(self):
        rig = resolve(TEMPLATE_ROUND4)
        self.assertEqual((rig["face"], rig["hair"], rig["body"], rig["armature"]),
                         ("Face", "Hair001", "Body", "Armature"))
        self.assertEqual(rig["confidence"]["hair"], "hinted")

    def test_unified_template_resolves_the_renamed_hair(self):
        rig = resolve(TEMPLATE_UNIFIED)
        self.assertEqual((rig["face"], rig["hair"], rig["body"], rig["armature"]),
                         ("Face", "Hair", "Body", "Armature"))
        self.assertEqual(rig["confidence"]["hair"], "explicit")
        # the 42-vertex strand and the bow/boots must not steal the hair slot
        self.assertIn("Hair_Strand_L", rig["notes"][0] + " ".join(rig["notes"]))

    def test_body_is_the_biggest_skinned_mesh_not_the_hair(self):
        rig = resolve(TEMPLATE_UNIFIED)
        self.assertEqual(rig["body"], "Body")
        self.assertNotIn(rig["hair"], (rig["body"], rig["face"]))

    def test_missing_face_raises_instead_of_guessing(self):
        broken = [ARM, mesh("Body", 5000, 0), mesh("Hair", 9000, 2), mesh("Skirt", 700, 2)]
        with self.assertRaises(RigSemanticsError):
            resolve(broken)

    def test_missing_hair_raises_only_when_hair_is_required(self):
        no_hair = [ARM, mesh("Body", 5000, 0), mesh("Face", 2054, 57)]
        with self.assertRaises(RigSemanticsError):
            resolve(no_hair)
        rig = resolve(no_hair, need_hair=False)
        self.assertIsNone(rig["hair"])
        self.assertEqual(rig["face"], "Face")

    def test_materials_by_role_survives_a_missing_material(self):
        roles = materials_by_role(TEMPLATE_UNIFIED, resolve(TEMPLATE_UNIFIED))
        self.assertEqual(roles["hair"], ["F00_000_Hair_00_HAIR_01"])
        self.assertIn("R3 Skin (over-knee sock)", roles["body"])
        # the round4 HairBack / Tie materials are simply absent here and must not raise
        self.assertNotIn("F00_000_HairBack_00_HAIR", roles["all"])

    def test_r9_no_longer_hardcodes_object_names(self):
        text = (ROOT / "workbench/r-experiments/probe_character_r9.py").read_text(encoding="utf-8")
        for literal in ('objects["Hair001"]', 'objects["Face"]', 'objects["Body"]', 'objects["Armature"]'):
            self.assertNotIn(literal, text, literal)
        self.assertIn("rig_semantics", text)

    def test_face_entry_points_resolve_instead_of_indexing_by_name(self):
        for rel in ("probe_face_shaping.py", "probe_face_sliders.py", "probe_face_characters.py"):
            text = (ROOT / "workbench" / "r-experiments" / rel).read_text(encoding="utf-8")
            for literal in ('objects["Face"]', 'objects["Armature"]'):
                self.assertNotIn(literal, text, f"{rel}: {literal}")
            self.assertIn("resolve_bpy", text, rel)
            self.assertIn("neutralise_pose", text, rel)


class _Bone:
    def __init__(self):
        self.identity_calls = 0

    def matrix_basis(self):
        pass

    class _Basis:
        pass


class _FakeBasis:
    def __init__(self):
        self.identity_calls = 0

    def identity(self):
        self.identity_calls += 1


class _FakeBone:
    def __init__(self):
        self.matrix_basis = _FakeBasis()


class _FakePose:
    def __init__(self, n=3):
        self.bones = [_FakeBone() for _ in range(n)]


class _FakeArm:
    def __init__(self, n=3, action=True):
        self.pose = _FakePose(n)
        self.cleared = 0
        self.animation_data = object() if action else None

    def animation_data_clear(self):
        self.cleared += 1
        self.animation_data = None


class _FakeMod:
    def __init__(self, name, type_, show=True):
        self.name, self.type, self.show_viewport = name, type_, show


class _FakeObj:
    def __init__(self, mods):
        self.modifiers = mods


class CrossTemplateEquivalenceTest(unittest.TestCase):
    """The same study, run on a renamed template, must reproduce the shipped numbers."""

    @staticmethod
    def _numbers(obj, prefix=""):
        out = {}
        if isinstance(obj, dict):
            for k, v in obj.items():
                out.update(CrossTemplateEquivalenceTest._numbers(v, f"{prefix}{k}."))
        elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
            out[prefix] = float(obj)
        return out

    def test_face_characters_reproduce_on_the_unified_template(self):
        base = json.loads((ROOT / "docs/media/evidence/face-characters/face-characters.json").read_text(encoding="utf-8"))
        uni = json.loads((ROOT / "docs/media/evidence/face-characters/face-characters-unified-template.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(base["characters"]), sorted(uni["characters"]))
        for name in base["characters"]:
            a = self._numbers(base["characters"][name])
            b = self._numbers(uni["characters"][name])
            shared = {k: (a[k], b[k]) for k in a if k in b}
            self.assertGreater(len(shared), 20, name)
            drift = {k: v for k, v in shared.items() if abs(v[0] - v[1]) > 1e-6}
            self.assertEqual(drift, {}, name)

    def test_face_slider_invariants_hold_on_the_unified_template(self):
        base = json.loads((ROOT / "docs/media/evidence/face-sliders/face-sliders.json").read_text(encoding="utf-8"))["invariants"]
        uni = json.loads((ROOT / "docs/media/evidence/face-sliders/face-sliders-unified-template.json").read_text(encoding="utf-8"))["invariants"]
        for key in ("orig_shape_key_count_including_basis", "new_shape_key_count_including_basis",
                    "added_keys", "orig_keys_preserved", "materials_unchanged", "topology_unchanged",
                    "exclusive_skin_vertices", "eye_component_vertices", "brow_vertices", "mouth_vertices"):
            self.assertEqual(base[key], uni[key], key)
        # the invariant that used to read ~98 mm on this template before the pose reset
        self.assertLess(uni["neutral_evaluated_max_diff_mm"], 0.01)


class PoseAndModifierTest(unittest.TestCase):
    def test_neutralise_pose_clears_action_and_basis(self):
        arms = [_FakeArm(), _FakeArm(action=False)]
        self.assertEqual(neutralise_pose(arms), 2)
        self.assertEqual(arms[0].cleared, 1)
        self.assertTrue(all(b.matrix_basis.identity_calls == 1 for b in arms[1].pose.bones))

    def test_mute_deformers_keeps_the_armature_and_reports_the_rest(self):
        obj = _FakeObj([_FakeMod("Armature", "ARMATURE"), _FakeMod("MToon Outline", "NODES")])
        self.assertEqual(mute_deformers(obj), ["MToon Outline"])
        self.assertTrue(obj.modifiers[0].show_viewport)
        self.assertFalse(obj.modifiers[1].show_viewport)

    def test_mute_deformers_is_idempotent(self):
        obj = _FakeObj([_FakeMod("MToon Outline", "NODES", show=False)])
        self.assertEqual(mute_deformers(obj), [])


if __name__ == "__main__":
    unittest.main()