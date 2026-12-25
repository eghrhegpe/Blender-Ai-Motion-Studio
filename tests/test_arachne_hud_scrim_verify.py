import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_director_verify import _verify_header_backdrop,_scrim_rgb,_scrim_alpha,_check_composited_context

class HudProof(unittest.TestCase):
    def test_pixel_forward_and_missing_scrim_negative(self):
        w,h=1280,720
        raw=bytes([244,225,194,255])*(w*h)
        composed=b''.join(bytes([*_scrim_rgb([244,225,194],y,h),255])*w for y in range(h))
        e,n,c=_verify_header_backdrop(raw,composed,w,h)
        self.assertEqual(e,0)
        self.assertGreater(n,300)
        self.assertGreater(c,100)
        e,n,c=_verify_header_backdrop(raw,raw,w,h)
        self.assertGreater(e/n,100)
        self.assertEqual(_check_composited_context(raw,composed,w,h,True),0)
        self.assertEqual(_check_composited_context(raw,raw,w,h,False),0)
        self.assertEqual(_scrim_alpha(205,h),0)
        self.assertEqual(composed[205*w*4:],raw[205*w*4:])

if __name__=='__main__':unittest.main()
