"""Regression for the source viewport's built-in detail title and panel.

film.py intentionally initializes a real course at import; this isolates its
exact placement function for a fast arithmetic negative control. Actual
course captures are checked independently by the shared compositor.
"""
import ast
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine'))
import theme

def load_placement():
    path=ROOT/'engine'/'film.py'
    tree=ast.parse(path.read_text(encoding='utf8'))
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='panel_for')
    ns={'np':np}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),'exec'),ns)
    return ns['panel_for']

def overlap(a,b):
    return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))

def xy_to_world(a):
    x,y,r,b=a
    return np.array([[x,-y,0],[r,-b,0]],dtype=float)

class DetailPanelLayout(unittest.TestCase):
    def setUp(self):
        self.place=load_placement()
        self.d=ImageDraw.Draw(Image.new('RGB',(960,810)))
        self.font=theme.font(theme.load('studio'),19)
        self.axis=(871,74.59,937.41,155.05)

    def run_layout(self,model,label='边缘细节',font=None,info=None,protected=None):
        font=font or self.font
        b=self.d.textbbox((0,0),label,font=font,anchor='lm')
        x,y,w,h=self.place(info,[xy_to_world(model)],np.array([1,0,0]),np.array([0,1,0]),[0,0],1,b,
                          protected=[self.axis] if protected is None else protected)
        panel=(x-1,y-1,x+w+1,y+h+1)
        title=self.d.textbbox((x,y-29),label,font=font,anchor='lm')
        for rect in (panel,title):
            self.assertTrue(0<=rect[0]<rect[2]<=960 and 54<=rect[1]<rect[3]<=766,rect)
        self.assertEqual(overlap(panel,title),0)
        for guard in ([self.axis] if protected is None else protected):
            self.assertEqual(overlap(panel,guard)+overlap(title,guard),0)
        return panel,title,w

    def test_actual_old_top_candidate_was_outside_viewport(self):
        old=self.d.textbbox((636,-5),'边缘细节',font=self.font,anchor='lm')
        self.assertLess(old[1],0)
        self.run_layout((0,300,960,800))

    def test_captured_study_chair_922_requires_narrow_fallback(self):
        model=(46.61458,202.13704,778.51968,625.86296)
        panel,title,w=self.run_layout(model)
        self.assertEqual(overlap(panel,model)+overlap(title,model),0)
        self.assertEqual(w,150)

    def test_bystander_and_edit_cage_are_both_considered(self):
        model=(700,200,950,600)
        cage=(10,200,170,600)
        panel,title,_=self.run_layout(model,info=('EDGE',xy_to_world(cage)))
        for box in (model,cage):
            self.assertEqual(overlap(panel,box)+overlap(title,box),0)

    def test_central_gap_used_only_when_both_sides_are_blocked(self):
        left=(0,54,280,766)
        right=(680,54,960,766)
        panel,title,w=self.run_layout(right,info=('EDGE',xy_to_world(left)))
        self.assertEqual(w,300)
        for box in (left,right):
            self.assertEqual(overlap(panel,box)+overlap(title,box),0)
        self.assertGreaterEqual(panel[0],280)
        self.assertLessEqual(panel[2],680)

    def test_long_legacy_title_retains_bounds(self):
        font=theme.font(theme.load('studio'),29)
        self.run_layout((20,120,950,790),'边缘细节     倒角 123.4 mm',font=font)

    def test_full_viewport_fallback_is_in_bounds_even_when_no_free_space(self):
        self.run_layout((0,0,960,810))

    def test_title_participates_in_avoidance(self):
        # A narrow object exactly above the normal right-middle panel.
        model=(650,210,740,232)
        panel,title,_=self.run_layout(model)
        self.assertEqual(overlap(panel,model)+overlap(title,model),0)

if __name__=='__main__':unittest.main()
