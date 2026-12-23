"""Independent bounded waist and garment-design controls."""
import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"courses/skirt/variants"))
from waist_edit_geometry import waist_shape,skirt_length
from fold_transport import ring_detail_errors,local_detail_error

class WaistEdit(unittest.TestCase):
    def test_body_scope_and_midpoint(self):
        x=np.array([[.15,0,0],[.15,0,.15],[.15,0,-.15],[.1,.1,.05]])
        y=waist_shape(x,[0,0],0,1)
        self.assertAlmostEqual(y[0,0],.162)
        np.testing.assert_array_equal(x[1:3],y[1:3])
        np.testing.assert_allclose(waist_shape(x,[0,0],0,.5),(x+y)/2)
        np.testing.assert_array_equal(y[:,2],x[:,2])
    def test_skirt_is_independent(self):
        x=np.array([[.15,0,0],[.2,0,-.2],[.25,0,-.4]])
        y=skirt_length(x,[0],[2],1)
        np.testing.assert_array_equal(x[0],y[0])
        np.testing.assert_array_equal(x[:,:2],y[:,:2])
        self.assertAlmostEqual(y[2,2],-.415)
        self.assertAlmostEqual(y[1,2],-.2075)
    def test_invalid(self):
        with self.assertRaises(ValueError):waist_shape([[0,0,0]],[0,0],0,2)
        with self.assertRaises(ValueError):skirt_length([[0,0,0]],[0],[0],1)
    def test_ring_metric_keeps_old_hem_metric(self):
        phase=np.arange(8)*np.pi/4
        rows=[np.c_[np.cos(phase),np.sin(phase),np.repeat(z,8)] for z in (0,-.5,-1)]
        x=np.concatenate(rows); y=x.copy();y[10,:2]*=1.1
        grid=np.arange(24).reshape(3,8)
        errors=ring_detail_errors(x,y,grid)
        self.assertEqual(len(errors),3)
        self.assertGreater(errors[1],0)
        self.assertEqual(float(errors[-1]),local_detail_error(x,y,grid))
