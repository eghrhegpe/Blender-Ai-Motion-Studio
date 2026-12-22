# test-suite: unit
"""Pure-Python contract checks for the shared desk/nightstand furniture route."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from courses._furniture_route import (FurnitureSpec, build_route, desk_spec,
                                      drawer_names, nightstand_spec)


def commands(lesson):
    return [s["cmd"] for c in lesson["chapters"] for s in c["steps"]]


class FurnitureRouteTests(unittest.TestCase):
    def test_desk_dimensions_and_ray_are_derived(self):
        spec = desk_spec()
        self.assertAlmostEqual(spec.drawer_w, 0.36)
        self.assertAlmostEqual(spec.drawer_d, 0.60)
        self.assertAlmostEqual(spec.drawer_h, 0.21)
        self.assertAlmostEqual(spec.leg_y, 0.30)
        self.assertAlmostEqual(spec.leg_x, -0.70)
        self.assertAlmostEqual(spec.board["w"], 0.99)
        self.assertAlmostEqual(spec.board["y"], spec.leg_y)
        ray = build_route(spec)["chapters"][1]["expect"]["右侧柜体"]["rays"][0]
        self.assertEqual(ray["from"][1], -0.50)
        self.assertAlmostEqual(ray["hits"][0], 0.81)
        self.assertAlmostEqual(ray["hits"][1], 0.84)

        deeper = FurnitureSpec(cabinet_d=0.62)
        deeper.validate()
        ray2 = build_route(deeper)["chapters"][1]["expect"]["右侧柜体"]["rays"][0]
        self.assertAlmostEqual(ray2["from"][1], -(0.62 / 2 + 0.16))
        self.assertAlmostEqual(ray2["hits"][0], 0.16 + 0.62 - 0.03)
        self.assertAlmostEqual(ray2["hits"][1], 0.16 + 0.62)

    def test_drawer_cavity_rays_follow_spec(self):
        spec = desk_spec()
        drawer = build_route(spec)["chapters"][4]["expect"]["下层抽屉"]
        bottom, sides = drawer["rays"]
        self.assertEqual(bottom["name"], "抽屉底厚 2 厘米")
        self.assertAlmostEqual(bottom["hits"][0], spec.drawer_h + 0.2 - spec.drawer_wall)
        self.assertAlmostEqual(bottom["hits"][1], spec.drawer_h + 0.2)
        self.assertAlmostEqual(sides["hits"][0], 0.2)
        self.assertAlmostEqual(sides["hits"][1], 0.2 + spec.drawer_wall)
        self.assertAlmostEqual(sides["hits"][2], 0.2 + spec.drawer_w - spec.drawer_wall)
        self.assertAlmostEqual(sides["hits"][3], 0.2 + spec.drawer_w)
        # The contract must move with the derived dimensions, not stay at 36 cm.
        wider = build_route(FurnitureSpec(cabinet_w=0.50))["chapters"][4]["expect"]["下层抽屉"]
        self.assertAlmostEqual(wider["rays"][1]["hits"][3], 0.2 + 0.42)
        night = build_route(nightstand_spec())["chapters"][2]["expect"]["下层抽屉"]
        self.assertAlmostEqual(night["rays"][0]["hits"][1], nightstand_spec().drawer_h + 0.2)

    def test_leg_y_and_backboard_follow_top_depth_margin(self):
        spec = FurnitureSpec(top_d=0.82)
        self.assertAlmostEqual(spec.leg_y, 0.33)
        self.assertAlmostEqual(spec.board["y"], 0.33)
        lesson = build_route(spec)
        leg_cmds = [s["cmd"] for s in lesson["chapters"][2]["steps"]]
        self.assertIn("G Y -0.33", leg_cmds)
        self.assertIn("D Y 0.66", leg_cmds)

    def test_nightstand_uses_same_generator_and_two_drawer_names(self):
        spec = nightstand_spec()
        self.assertAlmostEqual(spec.drawer_w, 0.36)
        self.assertAlmostEqual(spec.drawer_d, 0.34)
        self.assertAlmostEqual(spec.drawer_h, 0.21)
        self.assertEqual(spec.drawer_names, ("下层抽屉", "上层抽屉"))
        lesson = build_route(spec)
        self.assertEqual(len(lesson["chapters"]), 4)
        self.assertEqual(sum(len(c["steps"]) for c in lesson["chapters"]), 40)
        self.assertEqual(commands(lesson).count("BEVEL 0.01 3"), 1)
        self.assertEqual(commands(lesson).count("E Z -0.19"), 1)

    def test_drawer_height_and_names_are_independent_of_desk_contract(self):
        three = nightstand_spec(cabinet_h=0.72, drawer_count=3)
        three.validate()
        self.assertAlmostEqual(three.drawer_h, 0.21)
        self.assertEqual(three.drawer_names, ("下层抽屉", "中层抽屉", "上层抽屉"))
        self.assertAlmostEqual(three.drawer_step, 0.22)
        lesson = build_route(three)
        self.assertEqual(lesson["chapters"][-1]["title"], "安装3层联动抽屉")
        self.assertIn("D Z 0.22", commands(lesson))
        self.assertEqual(commands(lesson).count("D Z 0.22"), 2)

        two = FurnitureSpec(drawer_count=2)
        two.validate()
        self.assertAlmostEqual(two.drawer_h, (0.72 - 0.06 - 0.01 - 0.01) / 2)
        self.assertEqual(two.drawer_names, ("下层抽屉", "上层抽屉"))

    def test_teaching_text_uses_parameters_not_literal_numbers(self):
        wide = build_route(FurnitureSpec(cabinet_w=0.50))
        titles = [s["title"] for c in wide["chapters"] for s in c["steps"]]
        self.assertIn("柜宽 50 厘米", titles)
        self.assertNotIn("柜宽 44 厘米", titles)
        self.assertTrue(any("抽屉宽 42 厘米" in t for t in titles))
        self.assertTrue(wide["chapters"][-1]["result"].startswith("3 只抽屉"))
        # The ray contract follows the shell, not the old literal [0.81, 0.84].
        base_ray = build_route(desk_spec())["chapters"][1]["expect"]["右侧柜体"]["rays"][0]
        deep_ray = build_route(FurnitureSpec(cabinet_d=0.62))["chapters"][1]["expect"]["右侧柜体"]["rays"][0]
        self.assertNotEqual(base_ray["hits"], deep_ray["hits"])

    def test_validation_rejects_impossible_geometry(self):
        cases = [
            (FurnitureSpec(cabinet_w=1.70), "exceeds top width"),
            (FurnitureSpec(cabinet_d=0.90), "exceeds top depth"),
            (FurnitureSpec(drawer_handle_inset=0.20), "handle_inset"),
            (FurnitureSpec(cabinet_w=0.26, drawer_wall=0.10), "drawer_wall"),
            (FurnitureSpec(top_pull=1.00), "top_pull"),
            (FurnitureSpec(drawer_count=6), "handle_inset"),
            (FurnitureSpec(drawer_count=10), "too thin"),
            (nightstand_spec(cabinet_h=0.10), "too thin"),
            (FurnitureSpec(top_w=-1.0), "positive"),
        ]
        for spec, message in cases:
            with self.subTest(spec=spec):
                with self.assertRaises(ValueError) as ctx:
                    spec.validate()
                self.assertIn(message, str(ctx.exception))

    def test_bad_drawer_count_is_rejected(self):
        with self.assertRaises(ValueError):
            drawer_names(0)

    def test_legacy_desk_spec_and_direct_route_exports_remain_compatible(self):
        spec = desk_spec()
        self.assertAlmostEqual(spec.desktop_w, spec.top_w)
        self.assertAlmostEqual(spec.desktop_d, spec.top_d)
        self.assertAlmostEqual(spec.desktop_t, spec.top_t)
        self.assertAlmostEqual(spec.drawer_height, spec.drawer_h)
        self.assertAlmostEqual(spec.drawer_origin_y, spec.drawer_y0)
        self.assertAlmostEqual(spec.drawer_z, spec.drawer_z0)
        drawers = spec.drawers()
        self.assertEqual([d[0] for d in drawers],
                         ["下层抽屉", "中层抽屉", "上层抽屉"])
        self.assertAlmostEqual(drawers[1][3] - drawers[0][3], spec.drawer_step)

        path = ROOT / "courses/desk/variants/direct_route.py"
        module_spec = importlib.util.spec_from_file_location("desk_direct_route_compat", path)
        module = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(module)
        self.assertIs(module.DeskSpec, FurnitureSpec)
        self.assertEqual(module._s("TAB", "进入编辑模式"),
                         {"cmd": "TAB", "title": "进入编辑模式"})
        self.assertTrue(callable(module.direct_route))
        self.assertTrue(module.SOURCE.exists())


if __name__ == "__main__":
    unittest.main()