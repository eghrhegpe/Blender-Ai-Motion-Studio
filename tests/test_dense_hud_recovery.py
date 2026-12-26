"""Actual before/after shared-compositor audit (no image generation or renderer mock).

Set BAMS_DENSE_BASELINE and BAMS_DENSE_AFTER to the two *shared* output dirs.
Optionally set BAMS_SHELF_BASELINE and BAMS_SHELF_AFTER for byte-identical shelf
regression; BAMS_DENSE_REPORT writes the per-frame evidence summary.
"""
import json
import math
import os
from pathlib import Path
import re
import unittest

import numpy as np
from PIL import Image


def manifest(folder):
    return json.loads((folder/"manifest.json").read_text(encoding="utf-8"))["frames"]


def apart(a,b,pad=12):
    return a[2]+pad<=b[0] or b[2]+pad<=a[0] or a[3]+pad<=b[1] or b[3]+pad<=a[1]


def key_panel(frame):
    panels=[p for p in frame["hud"]["popups"] if p["kind"]=="keys"]
    assert len(panels)<=1
    return panels[0] if panels else None


def pixel_delta(old,new,rect,protected):
    a=np.array(Image.open(old).convert("RGB"))
    b=np.array(Image.open(new).convert("RGB"))
    assert a.shape==b.shape==(810,960,3)
    diff=np.any(a!=b,axis=2)
    iy,ix=np.where(diff)
    assert len(ix)>0, "restored rail must actually render"
    bounds=[int(ix.min()),int(iy.min()),int(ix.max())+1,int(iy.max())+1]
    # Existing V8 strokes/AA can extend at most two pixels beyond the card box.
    assert bounds[0]>=math.floor(rect[0])-2 and bounds[1]>=math.floor(rect[1])-2
    assert bounds[2]<=math.ceil(rect[2])+2 and bounds[3]<=math.ceil(rect[3])+2
    for g in protected:
        l,t,r,b=map(int,[math.floor(g[0]),math.floor(g[1]),math.ceil(g[2]),math.ceil(g[3])])
        assert not diff[t:b,l:r].any(), ("actual changed pixel in protected geometry",g)
    return {"changedPixels":int(diff.sum()),"changedPixelBounds":bounds,"protectedChangedPixels":0}


def audit(before_dir,after_dir):
    before_dir,after_dir=map(Path,(before_dir,after_dir))
    old,new=manifest(before_dir),manifest(after_dir)
    assert [x["sourceFrame"] for x in old]==[x["sourceFrame"] for x in new]
    recovered=[];unchanged=[];remaining=[]
    for x,y in zip(old,new):
        n=x["sourceFrame"];stem=f"frame-{n:06d}";a,b=key_panel(x),key_panel(y)
        assert x["rawPixelSha256"]==y["rawPixelSha256"]
        assert x["geometry"]==y["geometry"]
        for field in ("sourceFrame","sourceStep","snapshotIndex","width","height","logicalCanvas"):
            assert x[field]==y[field]
        for field in ("header","headerLayout","headerBackdrop","level","label","operation","compiledSequence"):
            assert x["hud"][field]==y["hud"][field]
        assert [p for p in x["hud"]["popups"] if p["kind"]!="keys"]==[p for p in y["hud"]["popups"] if p["kind"]!="keys"]
        op=before_dir/(stem+".png");np=after_dir/(stem+".png")
        was_suppressed=a is not None and a["mode"]=="suppressed-no-safe-space"
        if not was_suppressed or b["mode"]!="floating-card":
            assert op.read_bytes()==np.read_bytes(), ("normal path or unplaced frame changed",n)
            assert x["compositeSha256"]==y["compositeSha256"]
            if was_suppressed:remaining.append(n)
            else:unchanged.append(n)
            continue
        assert b["layout"]=="compact-side-rail"
        assert a["keys"]==b["keys"]==[key for row in b["rows"] for key in row]
        for field in ("scope","basis","menu","compiledSequence","focusIndex","cueText","operation","displayLabel"):
            assert a[field]==b[field]
        c=b["compact"];rect=b["rect"]
        assert "".join(c["titleLines"])==a["operation"]["title"]
        assert "".join(c["secondaryLines"])==c["originalSecondary"]
        assert c["sourceScale"]==1 and c["keycapHeightPx"]==38 and c["minFontPx"]>=14 and c["guardPaddingPx"]==12
        assert rect[0]>=22 and rect[1]>=118 and rect[2]<=938 and rect[3]<=756
        guards=x["geometry"]["protectedRects"]+[p["rect"] for p in x["hud"]["popups"] if p["kind"]!="keys" and p["rect"] is not None]
        assert all(apart(rect,g) for g in guards), ("compact panel overlaps guarded geometry",n)
        old_svg=(before_dir/(stem+".svg")).read_text(encoding="utf-8")
        new_svg=(after_dir/(stem+".svg")).read_text(encoding="utf-8")
        assert old_svg.endswith("</svg>") and new_svg.startswith(old_svg[:-6]) and new_svg.endswith("</svg>")
        rail=new_svg[len(old_svg)-6:-6]
        assert rail and not re.search(r'transform="[^"]*(?:scale|matrix|rotate)\(',rail)
        sizes=[float(z) for z in re.findall(r'font-size="([0-9.]+)"',rail)]
        assert sizes and min(sizes)>=14 and min(sizes)==c["minFontPx"]
        assert len(re.findall(r'<rect [^<>]*height="38"',rail))==len(b["keys"])
        pixels=pixel_delta(op,np,rect,guards)
        recovered.append({"frame":n,"step":x["sourceStep"],"rect":rect,"rows":b["rows"],"fontSizesPx":sizes,
                          "outerMarginPx":c["outerMarginPx"],**pixels})
    return {"frames":len(old),"recovered":recovered,"unchanged":unchanged,"stillSuppressed":remaining}


class DenseHudRecoveryTest(unittest.TestCase):
    def test_padding_boundary(self):
        self.assertTrue(apart([0,0,122,50],[134,0,500,300]))
        self.assertFalse(apart([0,0,122,50],[133.99,0,500,300]))
        self.assertFalse(apart([0,0,122,50],[0,20,500,300]))

    @unittest.skipUnless(os.environ.get("BAMS_DENSE_BASELINE") and os.environ.get("BAMS_DENSE_AFTER"),"actual dense capture required")
    def test_actual_scene(self):
        report=audit(os.environ["BAMS_DENSE_BASELINE"],os.environ["BAMS_DENSE_AFTER"])
        self.assertEqual(report["frames"],183)
        self.assertEqual(len(report["recovered"]),84)
        self.assertEqual(len(report["unchanged"]),99)
        self.assertFalse(report["stillSuppressed"])
        print("Actual scene: 84/84 restored; 99 byte-identical; all protected pixels unchanged")
        if os.environ.get("BAMS_DENSE_REPORT"):
            Path(os.environ["BAMS_DENSE_REPORT"]).write_text(json.dumps(report,ensure_ascii=False,indent=2))

    @unittest.skipUnless(os.environ.get("BAMS_SHELF_BASELINE") and os.environ.get("BAMS_SHELF_AFTER"),"actual shelf capture required")
    def test_actual_shelf(self):
        a,b=map(Path,(os.environ["BAMS_SHELF_BASELINE"],os.environ["BAMS_SHELF_AFTER"]))
        x,y=manifest(a),manifest(b)
        self.assertEqual(len(x),8)
        self.assertEqual(len(y),8)
        for p,q in zip(x,y):
            self.assertEqual(p["sourceFrame"],q["sourceFrame"])
            self.assertEqual(p["compositeSha256"],q["compositeSha256"])
            name=f'frame-{p["sourceFrame"]:06d}.png'
            self.assertEqual((a/name).read_bytes(),(b/name).read_bytes())


if __name__=="__main__":
    unittest.main()
