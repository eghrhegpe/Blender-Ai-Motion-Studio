# test-suite: unit
"""Shared BAMS hero layout and honest source intro text."""
import sys
import unittest
from pathlib import Path
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import arachne_native_intro_compose as mod


class NativeIntroTests(unittest.TestCase):
    def test_concept_uses_first_verified_actual_operation(self):
        data, events, words = mod.intro_text(ROOT/"courses/n26-native-boots/n26-native-boots.json")
        self.assertEqual(events[0]["nativeType"], "loft")
        self.assertEqual(words["subtitle"], "从鞋垫截面开始")
        self.assertEqual(words["title"], "可可系带短靴")
        self.assertIn("51 次真实事务", words["footer"])
        self.assertIn("50 个可编辑部件", words["footer"])
        self.assertNotIn("按键", str(words))

    def test_blender_default_subtitle_uses_compiled_creation_primitive(self):
        primitives={"ADD":"立方体","PLANE":"平面","CIRC":"圆环","CYL":"圆柱体"}
        for op,word in primitives.items():
            self.assertEqual(mod.render_plan.opening_subtitle({"op":op},primitives),f"从{word}开始建模")
        self.assertEqual(mod.render_plan.opening_subtitle({"op":"UNKNOWN"},primitives),"从首个建模操作开始")
        self.assertEqual(mod.render_plan.opening_subtitle({"op":"ADD"},primitives,"特例标题"),"特例标题")

    def test_archive_opening_from_recipe_not_fake_course(self):
        plan={"schema":"bams-native-archive-prefix-v1","status":"passed","title":"眼镜","recipeOperations":2,"storedMatrixFrames":1,
              "rows":[{"nativeType":"retopology","committedMeshOperation":True},{"nativeType":"matrixFrame","committedMeshOperation":False},{"nativeType":"assignMaterial","committedMeshOperation":True}]}
        words,n=mod.archive_intro_text(plan)
        self.assertEqual(n,2)
        self.assertEqual(words["subtitle"],"从四边面网格开始")
        self.assertEqual(words["footer"],"2 次原生操作 · 1 个存档变换帧")
        self.assertNotIn("按键",str(words))
        with self.assertRaises(ValueError):mod.archive_intro_text({**plan,"recipeOperations":3})

    def test_archive_primitive_opening_uses_typed_shape_not_display_text(self):
        plan={"schema":"bams-native-archive-prefix-v1","status":"passed","title":"圆角托盘","recipeOperations":5,"storedMatrixFrames":0,
              "rows":[{"nativeType":"addPrimitive","nativePrimitiveShape":"plane","committedMeshOperation":True,"op":{"cue":"cube"}},
                       *[{"nativeType":kind,"committedMeshOperation":True} for kind in ("vertexPatch","vertexBevel","extrude","inset")]]}
        words,n=mod.archive_intro_text(plan,1)
        self.assertEqual(n,5)
        self.assertEqual(words["subtitle"],"从平面开始")
        self.assertEqual(words["hint"],"顶点调整 · 顶点倒角 · 挤出 · 内插")
        self.assertEqual(words["footer"],"5 次原生操作 · 1 个网格对象")
        first=plan["rows"][0]
        first["nativePrimitiveShape"]="unrecognized"
        self.assertEqual(mod.archive_intro_text(plan)[0]["subtitle"],"从首个原生操作开始")
        del first["nativePrimitiveShape"]
        self.assertEqual(mod.archive_intro_text(plan)[0]["subtitle"],"从首个原生操作开始")
        first.update(nativeType="loft",nativePrimitiveShape="plane")
        with self.assertRaises(ValueError):
            mod.archive_intro_text(plan)
        del first["nativePrimitiveShape"]
        self.assertEqual(mod.archive_intro_text(plan)[0]["subtitle"],"从截面放样开始")

    def test_actual_split_material_keeps_one_object_and_topology_hint(self):
        plan={'schema':'bams-native-archive-prefix-v1','status':'passed','title':'双槽调节扣','recipeOperations':6,'storedMatrixFrames':0,'finalMeshObjectCount':1,'finalPrimitiveCount':2,
              'rows':[{'nativeType':kind,'committedMeshOperation':True} for kind in ('addPrimitive','vertexBevel','deleteElements','bridgeEdges','extrude','assignMaterial')]}
        plan['rows'][0]['nativePrimitiveShape']='plane'
        words,_=mod.archive_intro_text(plan,2)
        self.assertEqual(words['hint'],'圆角 · 删面 · 桥接 · 挤出')
        self.assertEqual(words['footer'],'6 次原生操作 · 1 个网格对象')
        with self.assertRaises(ValueError):mod.archive_intro_text(plan,1)
        with self.assertRaises(ValueError):mod.archive_intro_text({**plan,'finalMeshObjectCount':3},2)
        plan['rows'].append({'nativeType':'loft','committedMeshOperation':True})
        plan.update(recipeOperations=7,finalMeshObjectCount=2,finalPrimitiveCount=3)
        words,_=mod.archive_intro_text(plan,3)
        self.assertEqual(words['hint'],'圆角 · 删面 · 桥接 · 挤出 · 放样')
        self.assertEqual(words['footer'],'7 次原生操作 · 2 个网格对象')

    def test_registered_scene_title_does_not_claim_transaction_history(self):
        proof={"schema":"arachne-full-derived-v1","scene":"n20","parts":2,"chapters":1,
               "allOriginalNodeMappingsVerified":True,"individualHistoricalFramesAvailable":False}
        spec={"scene":"n20","title":"钟表工坊","steps":[{"params":{"shape":"cube"}},{"params":{"shape":"ring"}}],
              "chapters":[{"index":0,"partCount":0},{"index":1,"partCount":2}]}
        words,n=mod.registered_intro_text(proof,spec,2)
        self.assertEqual(n,2)
        self.assertEqual(words["subtitle"],"从立方体开始")
        self.assertEqual(words["footer"],"2 个场景部件 · 1 章")
        self.assertNotIn("事务",str(words))
        with self.assertRaises(ValueError):mod.registered_intro_text({**proof,"individualHistoricalFramesAvailable":True},spec,2)
        with self.assertRaises(ValueError):mod.registered_intro_text(proof,spec,1)

    def test_common_hero_text_extent_respects_most_constrained_frame(self):
        words={"title":"海风 · 椭圆太阳镜","number":"","meta":"ARACHNE / 原生建模","subtitle":"从四边面网格开始","hint":"实际构造与材质","footer":"26 次原生操作"}
        bg=Image.new("RGBA",(960,540),(25,43,48,255))
        a,b=Image.new("RGBA",(640,540),0),Image.new("RGBA",(640,540),0)
        ImageDraw.Draw(a).rectangle((90,100,550,450),fill=(155,100,60,255))
        ImageDraw.Draw(b).rectangle((160,100,550,450),fill=(155,100,60,255))
        first,_=mod.layout_image(bg,a,24,words,26,90)
        second,_=mod.layout_image(bg,b,24,words,26,90)
        self.assertEqual(first.crop((0,0,400,540)).tobytes(),second.crop((0,0,400,540)).tobytes())

    def test_title_layout_over_verified_stage_extent(self):
        _, events, words = mod.intro_text(ROOT/"courses/n26-native-boots/n26-native-boots.json")
        bg=Image.new("RGBA",(960,540),(25,43,48,255))
        rgba=Image.new("RGBA",(640,540),0)
        ImageDraw.Draw(rgba).rectangle((130,85,500,460),fill=(155,100,60,255))
        first,bbox=mod.layout_image(bg,rgba,0,words,len(events))
        later,again=mod.layout_image(bg,rgba,24,words,len(events))
        self.assertEqual(first.size,(960,540))
        self.assertEqual(bbox,again)
        self.assertNotEqual(first.tobytes(),later.tobytes())
        self.assertEqual(bbox,[450,85,821,461])

    def test_clipped_geometry_is_rejected(self):
        _, events, words = mod.intro_text(ROOT/"courses/n26-native-boots/n26-native-boots.json")
        bg=Image.new("RGBA",(960,540),(25,43,48,255))
        rgba=Image.new("RGBA",(640,540),(155,100,60,255))
        with self.assertRaises(ValueError):
            mod.layout_image(bg,rgba,0,words,len(events))


if __name__=="__main__":
    unittest.main()
