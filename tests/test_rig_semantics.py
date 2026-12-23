# test-suite: unit order=40
"""Rig resolution must survive a different object naming in the same rig family."""
import unittest
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workbench" / "r-experiments"))

from rig_semantics import RigSemanticsError, materials_by_role, resolve  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()