# test-suite: unit order=97
"""Synthetic negative controls for the shared formal viewer timing gate."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/"scripts"), str(ROOT/"engine"), str(ROOT/"tests")]
from test_viewer_split import legacy_html, lesson_payload
from formal_viewer_timing import verify_formal_viewer, verify_video_binding


def fixture():
    data = lesson_payload()
    data["geometry"][2].update(length=70, steps=[dict(start=10,length=20),dict(start=30,length=30)])
    data["steps"][0].update(at=1.0,d=2.0)
    data["steps"][1].update(at=3.0,d=3.0)
    data["stops"]=[1.2,3.2]
    data["total"]=7.0
    source=json.dumps({"chapters":[{"steps":[{}]},{"steps":[{}]}]}).encode()
    movie=b"synthetic silent fixture identity"
    proof={"schema":"bams.formal.shared.v1","fps":10,"frames":70,"duration":7.0,
           "timeline":{"fps":10,"introEnd":10,"outroStart":60,"totalFrames":70},
           "export":{"source":{"fixture.json":hashlib.sha256(source).hexdigest()}},
           "probe":{"streams":[{"codec_type":"video","nb_read_frames":"70","r_frame_rate":"10/1"}]},
           "silentSha256":hashlib.sha256(movie).hexdigest(),
           "records":[dict(sourceFrame=i,sha256="a"*64,kind="intro" if i<10 else "outro" if i>=60 else "operation",
                           **({"step":1 if i<30 else 2} if 10<=i<60 else {})) for i in range(70)]}
    return source,proof,data,movie


class FormalViewerTimingTests(unittest.TestCase):
    def test_bookend_and_variable_step_spans(self):
        source,proof,d,_ = fixture()
        self.assertEqual(verify_formal_viewer(source,proof,legacy_html(d)),
                         dict(fps=10,encodedFrames=70,introFrames=10,outroFrames=10,sourceSteps=2,
                              verifiedControlSpans=2,verifiedCueStops=2))

    def test_consumer_mismatch_refused_even_when_it_is_self_consistent(self):
        source,proof,data,_=fixture()
        for case in ("shifted", "retimed", "duration", "intro-cue", "outro-cue", "duplicate-cue", "fractional-cue"):
            with self.subTest(case=case):
                d=deepcopy(data)
                if case=="shifted":
                    # Both HTML controls and its geometry timeline agree with each other.
                    d["geometry"][2]["steps"][0]["start"]=11; d["steps"][0]["at"]=1.1
                if case=="retimed":
                    d["geometry"][2]["steps"][0]["length"]=19;d["steps"][0]["d"]=1.9
                if case=="duration":
                    d["total"]=7.1;d["geometry"][2]["length"]=71
                if case=="intro-cue":d["stops"][0]=0.2
                if case=="outro-cue":d["stops"][1]=6.2
                if case=="duplicate-cue":d["stops"]=[1.2,1.2]
                if case=="fractional-cue":d["stops"][0]=1.23456
                with self.assertRaises(ValueError):verify_formal_viewer(source,proof,legacy_html(d))

    def test_source_and_video_hash_binding(self):
        source,proof,d,movie=fixture()
        with self.assertRaises(ValueError):verify_formal_viewer(source+b"\n",proof,legacy_html(d))
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"movie.mp4";p.write_bytes(movie)
            verify_video_binding(p,proof,silent=True)
            with self.assertRaises(ValueError):verify_video_binding(p,proof,silent=False)
            p.write_bytes(movie+b"changed")
            with self.assertRaises(ValueError):verify_video_binding(p,proof,silent=True)


if __name__=="__main__":unittest.main()
