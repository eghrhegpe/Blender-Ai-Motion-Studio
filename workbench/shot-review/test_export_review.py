"""Pure unit checks for the B review; no production imports or renderer calls."""
import unittest

from export_review import origin, target_diagnostics, encoded_indices


def frame(anchor, rects=()):
    return {'outputFrame':1362,'step':422,'name':'part',
            'screenAnchor':anchor,'hud':{'popups':[{'kind':'dimensions','mode':'floating-card','rect':r} for r in rects]}}


class ReviewRules(unittest.TestCase):
    def test_each_capture_spans_two_video_frames(self):
        self.assertEqual(encoded_indices(), list(range(2660,2736))+list(range(3660,3692)))

    def test_normalized_origin_and_missing_anchor(self):
        self.assertEqual(origin(frame([.5,.5])), {'cx':640.,'cy':360.})
        self.assertIsNone(origin(frame(None)))
        d = target_diagnostics(frame(None, [[0,0,1280,720]]))
        self.assertEqual(d['popup_rect_distance_to_anchor_px'], [])

    def test_hud_boundary_and_crop_overlap_are_separate(self):
        # Centre is 32 px away from the card edge, crop reaches 24 px away.
        a = [.5,.5]
        result = target_diagnostics(frame(a,[[672,300,800,420]]))
        self.assertEqual(result['popup_rect_distance_to_anchor_px'], [32.])
        self.assertEqual(result['popup_overlap_in_crop'], [])
        # The anchor centre itself is outside the manifest card.
        self.assertEqual(result['origin']['x0'],616.)
        result = target_diagnostics(frame(a,[[652,300,800,420]]))
        self.assertEqual(result['popup_overlap_in_crop'], [{'kind':'dimensions','intersection_area_px2':576.}])

    def test_far_card_does_not_overlap(self):
        result = target_diagnostics(frame([.5,.5],[[1134,80,1256,289]]))
        self.assertEqual(result['popup_overlap_in_crop'], [])
        self.assertGreater(result['popup_rect_distance_to_anchor_px'][0], 71)


if __name__ == '__main__':
    unittest.main()
