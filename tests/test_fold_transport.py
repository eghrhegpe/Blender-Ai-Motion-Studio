"""Falsification controls for local-frame skirt detail transport."""
import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"courses/skirt/variants"))
from fold_transport import cage_grid, restore

class FoldTransport(unittest.TestCase):
    def setUp(self):
        n=32
        edges=[(j*n+i,j*n+(i+1)%n) for j in range(9) for i in range(n)]
        edges += [(j*n+i,(j+1)*n+i) for j in range(8) for i in range(n)]
        self.grid=cage_grid(edges,range(n))
        self.edges=edges
        theta=np.arange(n)*2*np.pi/n
        radii=.14+np.arange(9)[:,None]*.008 + .006*(-1.)**np.arange(n)
        self.rest=np.stack([radii*np.cos(theta),radii*np.sin(theta),
                            np.broadcast_to(-np.arange(9)[:,None]*.04,(9,n))],axis=-1).reshape(-1,3)
    def test_rigid_and_zero(self):
        rotation=np.array([[1,0,0],[0,0,-1],[0,1,0]])
        moved=self.rest@rotation.T + [2,3,4]
        np.testing.assert_allclose(restore(self.rest,moved,self.grid),moved,atol=1e-13)
        moved[80:]+=0.02
        np.testing.assert_array_equal(restore(self.rest,moved,self.grid,0),moved)
    def test_fold_recovery(self):
        flattened=self.rest.copy()
        theta=np.arange(32)*2*np.pi/32
        r=.14+np.arange(9)[:,None]*.008
        flattened[:,0]=(r*np.cos(theta)).ravel()
        flattened[:,1]=(r*np.sin(theta)).ravel()
        recovered=restore(self.rest,flattened,self.grid)
        np.testing.assert_array_equal(recovered[:32],flattened[:32])
        self.assertLess(np.linalg.norm(recovered[-32:]-self.rest[-32:]),.12*np.linalg.norm(flattened[-32:]-self.rest[-32:]))
    def test_malformed_topology(self):
        with self.assertRaises(ValueError):
            cage_grid(self.edges+[(0,100)],range(32))
        with self.assertRaises(ValueError):
            restore(self.rest,self.rest,self.grid,1.1)

    def test_sector_partition_and_frame_invariant_metric(self):
        from fold_transport import sector_masks, local_detail_error
        masks=sector_masks(self.grid)
        np.testing.assert_allclose(masks.sum(axis=0),1.,atol=1e-15)
        self.assertTrue((masks>=0).all())
        moved=self.rest@np.array([[1,0,0],[0,0,-1],[0,1,0]]).T+[1,2,3]
        self.assertLess(local_detail_error(self.rest,moved,self.grid),1e-9)
