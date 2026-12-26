# test-suite: unit order=92
"""Cache equivalence tests, independent of Blender/GPU and any renderer."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import copy
import hashlib
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine import film_segments,render_cues
from tools.chapter_episodes import verified_cue


class ChapterFrameRangesTest(unittest.TestCase):
    def test_ranges_cover_the_film_from_zero_to_total(self):
        starts=[60+100*i for i in range(15)]
        ranges=film_segments.chapter_frame_ranges([4,8,1,2],starts,1660)
        self.assertEqual(ranges,[(0,starts[4]),(starts[4],starts[12]),(starts[12],starts[13]),(starts[13],1660)])

    def test_intro_is_charged_to_the_first_chapter_and_tail_to_the_last(self):
        ranges=film_segments.chapter_frame_ranges([1,1],[60,600],1200)
        self.assertEqual((ranges[0][0],ranges[-1][1]),(0,1200))

    def test_empty_chapters_are_dropped_without_shifting_later_ranges(self):
        self.assertEqual(film_segments.chapter_frame_ranges([1,0,2,1],[0,100,200,300],400),[(0,100),(100,300),(300,400)])


class SegmentKeyTest(unittest.TestCase):
    def setUp(self):
        self.lesson={"title":"desk","color":[1,0,0],"chapters":[{"title":n,"steps":[{"cmd":"ADD"}]} for n in "abc"]}
        self.kwargs=dict(ranges=[(0,100),(100,200),(200,300)], geometry_keys=["g0","g1","g2"],
                         frame_keys=["f0","f1","f2"],final_geometry_key="final")

    def keys(self,lesson=None,engine="engine",salt="salt",**changes):
        return film_segments.segment_keys(lesson or self.lesson,engine,salt,
                                           **{**self.kwargs,**changes})

    def test_prefix_change_preserves_unaffected_first_segment(self):
        altered=copy.deepcopy(self.lesson);altered["chapters"][1]["title"]="b2"
        before=self.keys();after=self.keys(altered)
        self.assertEqual(before[0],after[0])
        self.assertNotEqual(before[1:],after[1:])

    def test_engine_or_encoder_changes_invalidate_every_segment(self):
        self.assertTrue(all(a!=b for a,b in zip(self.keys(),self.keys(engine="engine2"))))
        self.assertTrue(all(a!=b for a,b in zip(self.keys(),self.keys(salt="salt2"))))

    def test_keys_unique_per_chapter(self):
        self.assertEqual(len(set(self.keys())),3)

    def test_top_level_and_total_count_change_all(self):
        for name,value in [("title","new"),("color",[0,1,0]),("hero",[1,2,3]),("view",[3,4]),("brand","Arachne")]:
            with self.subTest(name=name):
                changed=copy.deepcopy(self.lesson);changed[name]=value
                self.assertTrue(all(a!=b for a,b in zip(self.keys(),self.keys(changed))))
        changed=copy.deepcopy(self.lesson);changed["chapters"][-1]["steps"].append({"cmd":"G X 1"})
        self.assertTrue(all(a!=b for a,b in zip(self.keys(),self.keys(changed))))

    def test_final_asset_changes_first_and_last_only(self):
        before=self.keys();after=self.keys(final_geometry_key="new-final")
        self.assertEqual([a==b for a,b in zip(before,after)],[False,True,False])

    def test_actual_geometry_and_viewport_changes_invalidate_affected_segment(self):
        before=self.keys()
        self.assertNotEqual(before[0],self.keys(geometry_keys=["new","g1","g2"])[0])
        self.assertEqual([a==b for a,b in zip(before,self.keys(frame_keys=["f0","new","f2"]))],[True,False,True])
        self.assertEqual([a==b for a,b in zip(before,self.keys(ranges=[(0,100),(100,201),(201,300)]))],[True,False,False])

    def test_empty_chapter_does_not_receive_next_segments_key(self):
        changed=copy.deepcopy(self.lesson);changed["chapters"].insert(1,{"title":"empty","steps":[]})
        a=self.keys(changed)
        self.assertEqual(len(a),3)
        self.assertEqual(a[0],self.keys()[0])
        self.assertNotEqual(a[1],self.keys()[1])
        with self.assertRaises(ValueError):self.keys(ranges=[(0,100),(101,200),(200,300)])


class SourceDependencyTest(unittest.TestCase):
    def test_actual_camera_and_pointer_sample_bind_segment(self):
        # Contract test for the planner, not a claim of rendered pixels.
        def setup():
            def sample(n):
                return SimpleNamespace(step=0,local=n,phase=.5,scene_time=n/30)
            def layout(view,rows):
                return ([1,0,0],[0,1,0],[0,0,1],view,0.,[0,0],None)
            cut=SimpleNamespace(sample=sample,viewtime=lambda i,f,q:f/30,layout=layout)
            pointer=SimpleNamespace(position=lambda n:(n,0),clicks={20:"L"},path={20:[0,0]})
            return cut,pointer
        cut,pointer=setup()
        ranges=[(0,20),(20,40)]
        before=film_segments.frame_dependencies(cut,pointer,ranges)
        pointer.position=lambda n:(n,1 if n==19 else 0)
        after=film_segments.frame_dependencies(cut,pointer,ranges)
        self.assertNotEqual(before[0],after[0]) # former interval
        self.assertNotEqual(before[1],after[1]) # eight-frame trail
        cut,pointer=setup()
        cut.layout=lambda view,rows:([1,0,0],[0,1,0],[0,0,1],view+1,0.,[0,0],None)
        self.assertNotEqual(before,film_segments.frame_dependencies(cut,pointer,ranges))


class CueCacheTest(unittest.TestCase):
    @staticmethod
    def wav(end):
        return render_cues.cue_bytes([1.0],[[SimpleNamespace(frame=10)]],[0],2.,end,30)

    def test_exact_consecutive_and_reverted_audio_cache(self):
        A,B=self.wav(5.5),self.wav(6.0)
        self.assertEqual(A,self.wav(5.5))
        self.assertNotEqual(A,B)
        with TemporaryDirectory() as temp:
            root=Path(temp)
            a_path,a_sha=film_segments.cached_cue(root,A)
            b_path,b_sha=film_segments.cached_cue(root,B)
            self.assertNotEqual(a_path,b_path)
            result,sha=film_segments.cached_cue(root,A)
            self.assertEqual((result,sha),(a_path,a_sha))
            self.assertEqual(result.read_bytes(),A)
            self.assertEqual(b_path.read_bytes(),B)
            self.assertEqual(a_sha,hashlib.sha256(A).hexdigest())
            # A fully cached video may have a missing/corrupt cue; regenerate it.
            a_path.unlink();self.assertEqual(film_segments.cached_cue(root,A)[0].read_bytes(),A)
            a_path.write_bytes(B);self.assertEqual(film_segments.cached_cue(root,A)[0].read_bytes(),A)

    def test_episode_consumer_refuses_unbound_or_corrupt_cue(self):
        A=self.wav(5.5)
        with TemporaryDirectory() as temp:
            root=Path(temp)
            path,sha=film_segments.cached_cue(root,A)
            manifest={"schema":2,"total_frames":165,"cue":{"file":path.name,"sha256":sha,
                      "sample_rate":48000,"samples":264000}}
            self.assertEqual(verified_cue(root,manifest),path)
            with self.assertRaises(SystemExit):verified_cue(root,{"schema":1})
            wrong=copy.deepcopy(manifest);wrong["cue"]["samples"]+=1
            with self.assertRaises(SystemExit):verified_cue(root,wrong)
            path.write_bytes(self.wav(6.0))
            with self.assertRaises(SystemExit):verified_cue(root,manifest)


class SegmentReceiptTest(unittest.TestCase):
    def test_hit_binds_trace_and_video_bytes(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);video=root/"segment.mp4";trace=root/"frames.sha256"
            video.write_bytes(b"synthetic cache bytes")
            trace.write_text("0 "+"a"*64+"\n")
            receipt=film_segments._segment_receipt(root,"key",1)
            film_segments._atomic_write(root/"receipt.json",film_segments._json(receipt))
            self.assertTrue(film_segments._cache_hit(root,"key",1))
            self.assertFalse(film_segments._cache_hit(root,"other",1))
            self.assertFalse(film_segments._cache_hit(root,"key",2))
            video.write_bytes(b"changed")
            self.assertFalse(film_segments._cache_hit(root,"key",1))


if __name__=="__main__":
    unittest.main()
