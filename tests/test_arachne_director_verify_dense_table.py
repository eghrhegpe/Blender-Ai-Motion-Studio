import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from arachne_director_verify import (
    DENSE_HUD_CONTEXT, DENSE_HUD_RAIL, _dense_step, _verify_dense_native_hud,
)
from arachne_anchor_probe import verify_chapter_pixels, verify_dimension_popup


WIDTH, HEIGHT = 1280, 720
POPUP_REGION = [24, 80, 1256, 666]
RAIL_RECT = [1052, 180, 1174, 347]
DETAIL_RECT = [864, 272, 1056, 515]
TITLE = ['新增', '程序化操作']
VALUES = ['Y-up m', 'X1.04', 'Y0.075', 'Z0.5', '圆角0.015']


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dimension_receipt(rect, compact=True):
    receipt = {
        'kind': 'dimensions', 'rect': rect,
        'value': '尺寸 1.04 × 0.075 × 0.5 m · 圆角 0.015 m',
        'sourceValue': '尺寸 1.04 × 0.075 × 0.5 m · 圆角 0.015 m',
    }
    if compact:
        receipt.update({
            'mode': 'fixed-rail',
            'layout': 'compact-native-dimension-rail',
            'compact': {
                'titleLines': TITLE, 'valueLines': VALUES, 'maxCodepoints': 7,
                'axisBasis': 'native Y-up', 'minFontPx': 15, 'sourceScale': 1,
                'guardPaddingPx': 12,
            },
        })
    else:
        receipt.update({'mode': 'native-detail', 'layout': 'native-detail-dimensions-v1'})
    return receipt


def save_png(path, image):
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return digest(path)


def card_pixels(image, rect, compact=True, remove_glyphs=False, rows=len(TITLE) + len(VALUES)):
    draw = ImageDraw.Draw(image)
    left, top, right, bottom = rect
    if remove_glyphs:
        draw.rectangle(rect, fill=(20, 30, 40, 255))
        return
    if not compact:
        draw.rectangle((left + 9, top + 27, right - 5, bottom - 4), fill=(70, 110, 100, 255))
        return
    for row in range(rows):
        for col in range(5):
            x, y = left + 9 + col * 3, top + 5 + row * 21
            draw.point((x, y), fill=(140, 150, 160, 255))


def make_fixture(root, *, detail=False, hold=False, opening=None):
    root = Path(root)
    # Keep one camera gap between two pixel-selected states. The planner
    # tests cover the registered 39-step span and its exact range boundaries.
    chapter = {'policy': 'n19-trial-table-v1', 'start': 561, 'end': 563,
               'ranges': [[561, 561], [563, 563]]}
    steps = list(range(chapter['start'], chapter['end'] + 1))
    plan = {
        'chapterView': chapter,
        'frames': [{'sourceStep': st, 'representative': True} for st in steps],
    }
    data = {'steps': [
        {'params': {'size': [1.04, 0.075, 0.5], 'bevel': 0.015}}
        for _ in range(chapter['end'])
    ]}
    raw = Image.new('RGBA', (WIDTH, HEIGHT), (80, 100, 120, 255))
    if opening:
        raw.paste((0, 0, 0, 0), opening)
    raw_path = root / 'hud-fit-origin.png'
    raw_hash = save_png(raw_path, raw)
    fit = Image.new('RGBA', (WIDTH, HEIGHT), (0, 0, 0, 0))
    fit.paste(raw.resize((1024, 576), Image.Resampling.LANCZOS), (12, 72))
    manifest = {
        'width': WIDTH, 'height': HEIGHT, 'publicReleaseEligible': False,
        'nativeHudFit': {
            'policy': 'dense-native-hud-fit-v1', 'sourceFrame': 0,
            'sourceFile': 'hud-fit-origin.png', 'sourceSha256': raw_hash,
            'alphaCoverage': 1.0, 'threshold': .95,
            'contextTransform': DENSE_HUD_CONTEXT, 'railRegion': DENSE_HUD_RAIL,
        },
        'frames': [],
    }
    source_geometry = None
    for index, st in enumerate(steps):
        rect = DETAIL_RECT if detail else RAIL_RECT
        comp = fit.copy()
        card_pixels(comp, rect, compact=not detail)
        layout = fit
        if detail:
            # The detail card owns its region. Clear its guard padding from the
            # shared layout so the native-detail placement is legal on its own.
            draw = ImageDraw.Draw(layout)
            draw.rectangle((rect[0] - 12, rect[1] - 12, rect[2] + 12, rect[3] + 12),
                           fill=(0, 0, 0, 0))
        frame = {
            'step': st, 'file': f'frames/{index+1:06d}.png',
            'nativeCaptureSha256': raw_hash,
            'screenAnchor': [.5, .5],
            'hud': {'popups': [dimension_receipt(rect.copy(), compact=not detail)],
                    'nativePopupRegion': {'region': POPUP_REGION}},
        }
        if detail:
            (root / 'hud-fit-raw').mkdir(parents=True, exist_ok=True)
            (root / 'hud-fit-layout').mkdir(parents=True, exist_ok=True)
            layout_path = root / 'layout-wide' / f'{index+1:06d}.png'
            layout_hash = save_png(layout_path, layout)
            frame['detailTransition'] = {'layoutWideFile': f'layout-wide/{index+1:06d}.png',
                                         'layoutWideSha256': layout_hash}
        else:
            save_png(root / 'hud-fit-raw' / f'{index+1:06d}.png', raw)
            layout_hash = save_png(root / 'hud-fit-layout' / f'{index+1:06d}.png', fit)
            frame['hudFit'] = {
                'key': index, 'displayAnchor': [524, 360], 'rawFile': f'hud-fit-raw/{index+1:06d}.png',
                'layoutFile': f'hud-fit-layout/{index+1:06d}.png',
                'contextTransform': DENSE_HUD_CONTEXT.copy(), 'railRegion': DENSE_HUD_RAIL.copy(),
                'rawSha256': raw_hash, 'layoutSha256': layout_hash,
            }
        save_png(root / frame['file'], comp)
        manifest['frames'].append(frame)
    hold_rows = ({'rows': [
        {'nativeCapturePlanFrame': i, 'disposition': 'hold'}
        for i in range(len(steps))
    ]} if hold else None)
    return plan, manifest, data, source_geometry, hold_rows


def make_teaching_fixture(root, *, policy='n19-dense-teaching-v1',
                          fullframe_steps=(584,), frames=None):
    """Build a compact teaching rail using substitute chapter steps."""
    root = Path(root)
    (root / 'hud-fit-raw').mkdir(parents=True, exist_ok=True)
    (root / 'hud-fit-layout').mkdir(parents=True, exist_ok=True)
    (root / 'frames').mkdir(parents=True, exist_ok=True)
    (root / 'teaching-fit').mkdir(parents=True, exist_ok=True)
    chapter = {'policy': policy, 'start': 584, 'end': 586,
               'ranges': [[585, 585]]}
    if fullframe_steps:
        chapter['fullframeTeachingSteps'] = list(fullframe_steps)
    if frames is None:
        frames = [(584, 'wide', False), (584, 'close', False),
                  (584, 'teaching', True), (585, 'teaching', True),
                  (586, 'teaching', True)]
    plan = {
        'chapterView': chapter,
        'frames': [{'sourceStep': st, 'representative': True}
                   for st, _, _ in frames],
    }
    data = {'steps': [
        {'params': {'size': [1.04, 0.075, 0.5], 'bevel': 0.015}}
        for _ in range(chapter['end'])
    ]}
    raw = Image.new('RGBA', (WIDTH, HEIGHT), (80, 100, 120, 255))
    origin = root / 'hud-fit-origin.png'
    raw_hash = save_png(origin, raw)
    manifest = {
        'width': WIDTH, 'height': HEIGHT, 'publicReleaseEligible': False,
        'nativeHudFit': {
            'policy': 'dense-native-hud-fit-v1', 'sourceFrame': 0,
            'sourceFile': 'hud-fit-origin.png', 'sourceSha256': raw_hash,
            'alphaCoverage': 1.0, 'threshold': .95,
            'contextTransform': DENSE_HUD_CONTEXT, 'railRegion': DENSE_HUD_RAIL,
        },
        'detailCaptures': [{'step': st, 'file': 'hud-fit-origin.png'}
                           for st in sorted({st for st, _, _ in frames})],
        'frames': [],
    }
    for index, (st, phase, visible) in enumerate(frames):
        if visible:
            layout, comp = popup_image_fixture(
                RAIL_RECT, compact=True, rows=len(TITLE) + len(VALUES))
            layout_path = root / 'teaching-fit' / f'{index+1:06d}.png'
            save_png(layout_path, layout)
            popups = [dimension_receipt(RAIL_RECT.copy())]
        else:
            comp = Image.new('RGBA', (WIDTH, HEIGHT), (0, 0, 0, 0))
            popups = []
            if phase == 'teaching':
                layout_path = root / 'teaching-fit' / f'{index+1:06d}.png'
                save_png(layout_path, comp)
        frame_path = f'frames/{index+1:06d}.png'
        save_png(root / frame_path, comp)
        frame = {
            'step': st, 'file': frame_path,
            'nativeCaptureSha256': raw_hash,
            'screenAnchor': [.5, .5],
            'hud': {'popups': popups,
                    'nativePopupRegion': {'region': POPUP_REGION}},
            'detailFullFrame': {'phase': phase},
        }
        if phase == 'wide':
            frame['detailWideFile'] = 'hud-fit-origin.png'
        elif phase == 'teaching':
            frame['detailFullFrame']['teachingFit'] = {
                'layoutWideFile': f'teaching-fit/{index+1:06d}.png',
            }
        manifest['frames'].append(frame)
    return plan, manifest, data, None, None


def popup_image_fixture(rect, *, compact=False, rows=6):
    """Return a transparent layout and a composite with visible card glyphs."""
    layout = Image.new('RGBA', (WIDTH, HEIGHT), (0, 0, 0, 0))
    composite = layout.copy()
    card_pixels(composite, rect, compact=compact, rows=rows)
    return layout, composite


def lamp_candidate_popup():
    """Match the candidate card emitted for the N20 lamp base."""
    step = {
        'params': {'size': [0.275, 0.04, 0.275]},
        'gui': {
            'status': 'candidate-not-executed',
            'dimensionsXYZ_Zup_m': [0.275, 0.275, 0.04],
        },
    }
    rect = [1134, 520, 1256, 666]
    receipt = {
        'kind': 'dimensions',
        'mode': 'floating-card',
        'rect': rect,
        'value': '候选尺寸 · Z-up XYZ 0.275 / 0.275 / 0.04 m',
        'sourceValue': '尺寸 0.275 × 0.04 × 0.275 m',
        'placementScope': '尺寸/位置等效推导 · GUI 未实测',
        'coordinateFrame': 'Z-up XYZ',
        'values': [0.275, 0.275, 0.04],
        'layout': 'compact-native-dimension-rail',
        'compact': {
            'titleLines': ['候选尺寸', 'Z-up'],
            'valueLines': ['Z-up m', 'X0.275', 'Y0.275', 'Z0.04'],
            'axisBasis': 'candidate Z-up',
            'minFontPx': 15,
            'sourceScale': 1,
            'guardPaddingPx': 12,
        },
    }
    frame = {
        'guiCandidate': True,
        'hud': {
            'popups': [receipt],
            'nativePopupRegion': {'region': POPUP_REGION},
        },
    }
    return frame, step, receipt, rect


def lamp_native_compact_popup():
    """Match the native Y-up short card used by the locked lamp shots."""
    step = {'params': {'size': [0.246, 0.012, 0.246]}}
    rect = [1052, 180, 1248, 326]
    receipt = {
        'kind': 'dimensions',
        'mode': 'floating-card',
        'rect': rect,
        'value': '尺寸 0.246 × 0.012 × 0.246 m',
        'sourceValue': '尺寸 0.246 × 0.012 × 0.246 m',
        'layout': 'compact-native-dimension-rail',
        'compact': {
            'titleLines': ['尺寸', '工程参数'],
            'valueLines': ['Y-up m', 'X0.246', 'Y0.012', 'Z0.246'],
            'axisBasis': 'native Y-up',
            'minFontPx': 15,
            'sourceScale': 1,
            'guardPaddingPx': 12,
            'maxCodepoints': 11,
        },
    }
    frame = {
        'hud': {
            'popups': [receipt],
            'nativePopupRegion': {'region': POPUP_REGION},
        },
        'hudFit': {
            'contextTransform': DENSE_HUD_CONTEXT.copy(),
            'railRegion': DENSE_HUD_RAIL.copy(),
        },
    }
    return frame, step, receipt, rect


def lamp_native_short_popup():
    """An ordinary non-compact native dimensions card."""
    step = {'params': {'size': [1.04, 0.075, 0.5], 'bevel': 0.015}}
    rect = [1052, 180, 1174, 240]
    receipt = dimension_receipt(rect, compact=False)
    frame = {
        'hud': {
            'popups': [receipt],
            'nativePopupRegion': {'region': POPUP_REGION},
        },
    }
    return frame, step, receipt, rect


class DenseTableVerification(unittest.TestCase):
    def verify(self, fixture, render):
        plan, manifest, data, geometry, hold = fixture
        return _verify_dense_native_hud(plan, manifest, render, data, geometry, hold)

    def test_ordinary_complete_chapter_with_midchapter_original_camera(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, _ = self.verify(make_fixture(tmp), Path(tmp))
        self.assertEqual(result['ordinaryVisibleDimensions'], 3)
        self.assertEqual(result['dimensionVisibleFrames'], 3)
        self.assertTrue(_dense_step(
            {'chapterView': {'policy': 'n19-trial-table-v1', 'start': 545, 'end': 583}},
            {'nativeHudFit': {'policy': 'dense-native-hud-fit-v1'}}, 562))

    def test_window_measures_only_registered_rail_from_original_alpha(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = make_fixture(tmp, opening=(200, 80, 580, 666))
            plan, manifest = fixture[:2]
            profile = manifest['nativeHudFit']
            with self.assertRaisesRegex(ValueError, 'native opacity'):
                self.verify(fixture, Path(tmp))
            profile['coverageRegion'] = DENSE_HUD_RAIL
            with self.assertRaisesRegex(ValueError, 'profile mismatch'):
                self.verify(fixture, Path(tmp))
            plan['chapterView']['policy'] = 'n19-window-rail-v1'
            result, _ = self.verify(fixture, Path(tmp))
            self.assertEqual(result['dimensionVisibleFrames'], 3)
            profile['coverageRegion'] = [24, 80, 1256, 666]
            with self.assertRaisesRegex(ValueError, 'profile mismatch'):
                self.verify(fixture, Path(tmp))

    def test_window_rejects_transparent_rail_even_with_dense_center(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = make_fixture(tmp, opening=(1052, 180, 1256, 240))
            fixture[0]['chapterView']['policy'] = 'n19-window-rail-v1'
            fixture[1]['nativeHudFit'].update(coverageRegion=DENSE_HUD_RAIL, alphaCoverage=426/486)
            with self.assertRaisesRegex(ValueError, 'native opacity'):
                self.verify(fixture, Path(tmp))

    def test_hold_path_counts_held_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = make_fixture(tmp, hold=True)
            result, _ = self.verify(fixture, Path(tmp))
        self.assertEqual(result['heldPixelProof']['heldCompositesCompared'], 3)
        self.assertEqual(result['heldPixelProof']['visibleDimensionFrames'], 3)

    def test_missing_locator_in_original_camera_gap_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = make_fixture(tmp)
            frame = fixture[1]['frames'][1]
            frame['screenAnchor'] = frame['hudFit']['displayAnchor'] = None
            with self.assertRaisesRegex(ValueError, 'locator missing'):
                self.verify(fixture, Path(tmp))

    def test_detail_dimensions_in_original_camera_gap_keep_source_axes(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = make_fixture(tmp, detail=True)
            fixture[1]['frames'][1]['hud']['popups'][0]['value'] = 'wrong axes'
            with self.assertRaisesRegex(ValueError, 'display differs'):
                self.verify(fixture, Path(tmp))

    def test_detail_uses_its_own_card_region_without_double_counting(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, manifest, data, geometry, hold = make_fixture(tmp, detail=True)
            result, _ = self.verify((plan, manifest, data, geometry, hold), Path(tmp))
        self.assertEqual(result['detailVisibleDimensions'], 3)
        self.assertEqual(result['ordinaryVisibleDimensions'], 0)
        self.assertEqual(result['dimensionVisibleFrames'], 3)
        self.assertEqual(result['ordinaryRepresentativeFrames'], 0)

    def test_registered_full_frame_still_requires_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = make_fixture(tmp, detail=True)
            _, manifest, *_ = fixture
            frame = manifest['frames'][0]
            raw = frame.pop('detailTransition')['layoutWideFile']
            frame['detailFullFrame'] = {'phase': 'close'}
            manifest['detailCaptures'] = [{'step': frame['step'], 'file': raw}]
            result, _ = self.verify(fixture, Path(tmp))
            self.assertEqual(result['detailVisibleDimensions'], 3)
            frame['hud']['popups'].clear()
            with self.assertRaisesRegex(ValueError, 'dimension popup missing'):
                self.verify(fixture, Path(tmp))

    def test_dense_teaching_fullframe_allows_only_listed_wide_and_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = make_teaching_fixture(tmp)
            result, _ = self.verify(fixture, Path(tmp))
        self.assertEqual(result['representativeStates'], 3)
        self.assertEqual(result['dimensionVisibleStates'], 3)
        self.assertEqual(result['detailVisibleDimensions'], 3)

    def test_dense_teaching_fullframe_teaching_phase_requires_dimensions(self):
        frames = [(584, 'wide', False), (584, 'close', False),
                  (584, 'teaching', False), (585, 'teaching', True),
                  (586, 'teaching', True)]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = make_teaching_fixture(tmp, frames=frames)
            with self.assertRaisesRegex(ValueError, 'popup missing'):
                self.verify(fixture, Path(tmp))

    def test_dense_teaching_fullframe_unlisted_step_requires_dimensions(self):
        for phase in ('wide', 'close'):
            frames = [(584, 'wide', False), (584, 'close', False),
                      (584, 'teaching', True), (585, phase, False),
                      (586, 'teaching', True)]
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as tmp:
                fixture = make_teaching_fixture(tmp, frames=frames)
                with self.assertRaisesRegex(ValueError, 'popup missing'):
                    self.verify(fixture, Path(tmp))

    def test_dense_teaching_fullframe_requires_a_visible_frame_per_step(self):
        frames = [(584, 'wide', False), (584, 'close', False),
                  (585, 'wide', False), (586, 'teaching', True)]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = make_teaching_fixture(tmp, frames=frames)
            with self.assertRaisesRegex(ValueError, 'popup missing|teaching state lacks'):
                self.verify(fixture, Path(tmp))

    def test_dense_teaching_fullframe_exemption_does_not_apply_to_other_policy(self):
        frames = [(584, 'wide', False), (584, 'close', False),
                  (584, 'teaching', True), (585, 'teaching', True),
                  (586, 'teaching', True)]
        for policy in ('n19-trial-table-v1', 'n19-checkout-v2'):
            with self.subTest(policy=policy), tempfile.TemporaryDirectory() as tmp:
                fixture = make_teaching_fixture(
                    tmp, policy=policy, fullframe_steps=(584,), frames=frames)
                if policy == 'n19-checkout-v2':
                    fixture[1]['nativeHudFit']['coverageRegion'] = DENSE_HUD_RAIL
                with self.assertRaisesRegex(ValueError, 'popup missing'):
                    self.verify(fixture, Path(tmp))

    def test_remove_profile_is_rejected_for_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, manifest, data, geometry, hold = make_fixture(tmp)
            manifest.pop('nativeHudFit')
            for frame in manifest['frames']:
                frame.pop('hudFit')
            with self.assertRaisesRegex(ValueError, 'profile missing'):
                self.verify((plan, manifest, data, geometry, hold), Path(tmp))

    def test_missing_midchapter_state_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, manifest, data, geometry, hold = make_fixture(tmp)
            plan['frames'].pop(1)
            manifest['frames'].pop(1)
            with self.assertRaisesRegex(ValueError, 'complete chapter'):
                self.verify((plan, manifest, data, geometry, hold), Path(tmp))

    def test_missing_dimension_card_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, manifest, data, geometry, hold = make_fixture(tmp)
            manifest['frames'][1]['hud']['popups'] = []
            with self.assertRaisesRegex(ValueError, 'popup missing'):
                self.verify((plan, manifest, data, geometry, hold), Path(tmp))

    def test_missing_glyph_pixels_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, manifest, data, geometry, hold = make_fixture(tmp)
            image = Image.open(Path(tmp) / manifest['frames'][1]['file']).convert('RGBA')
            card_pixels(image, RAIL_RECT, remove_glyphs=True)
            save_png(Path(tmp) / manifest['frames'][1]['file'], image)
            with self.assertRaisesRegex(ValueError, 'glyph'):
                self.verify((plan, manifest, data, geometry, hold), Path(tmp))

    def test_card_guard_padding_overlapping_native_alpha_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, manifest, data, geometry, hold = make_fixture(tmp, detail=True)
            rect = manifest['frames'][1]['hud']['popups'][0]['rect']
            layout = Path(tmp) / manifest['frames'][1]['detailTransition']['layoutWideFile']
            image = Image.open(layout).convert('RGBA')
            image.putpixel((rect[0] - 12, rect[1]), (80, 100, 120, 255))
            hash_value = save_png(layout, image)
            manifest['frames'][1]['detailTransition']['layoutWideSha256'] = hash_value
            with self.assertRaisesRegex(ValueError, 'overlaps real native alpha'):
                self.verify((plan, manifest, data, geometry, hold), Path(tmp))

    def test_detail_missing_card_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, manifest, data, geometry, hold = make_fixture(tmp, detail=True)
            manifest['frames'][1]['hud']['popups'] = []
            with self.assertRaisesRegex(ValueError, 'popup missing'):
                self.verify((plan, manifest, data, geometry, hold), Path(tmp))

    def test_non_table_without_profile_keeps_original_behavior(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, manifest, data, geometry, hold = make_fixture(tmp)
            plan['chapterView'] = {'policy': 'n19-side-bookcase-v1', 'start': 421, 'end': 544}
            manifest.pop('nativeHudFit')
            for frame in manifest['frames']:
                frame.pop('hudFit')
            result, paths = self.verify((plan, manifest, data, geometry, hold), Path(tmp))
        self.assertEqual((result, paths), (None, []))

    def test_lamp_native_compact_card_is_accepted(self):
        frame, step, _, rect = lamp_native_compact_popup()
        layout, composite = popup_image_fixture(rect, compact=True, rows=6)
        self.assertTrue(verify_dimension_popup(
            frame, step, layout, composite, chapter_view=False, lamp=True))

    def test_lamp_native_compact_card_rejects_changed_axis(self):
        frame, step, receipt, rect = lamp_native_compact_popup()
        receipt['compact']['axisBasis'] = 'candidate Z-up'
        layout, composite = popup_image_fixture(rect, compact=True, rows=6)
        with self.assertRaisesRegex(ValueError, 'native dimensions mislabeled'):
            verify_dimension_popup(frame, step, layout, composite,
                                   chapter_view=False, lamp=True)

    def test_lamp_native_short_card_validates_values(self):
        frame, step, receipt, rect = lamp_native_short_popup()
        layout, composite = popup_image_fixture(rect)
        self.assertTrue(verify_dimension_popup(
            frame, step, layout, composite, chapter_view=False, lamp=True))
        receipt['sourceValue'] = '尺寸 1.04 × 0.075 × 0.6 m · 圆角 0.015 m'
        receipt['value'] = receipt['sourceValue']
        with self.assertRaisesRegex(ValueError, 'dense card dimensions differ from source'):
            verify_dimension_popup(frame, step, layout, composite,
                                   chapter_view=False, lamp=True)

    def test_lamp_candidate_z_up_card_is_accepted(self):
        frame, step, _, rect = lamp_candidate_popup()
        layout, composite = popup_image_fixture(rect, compact=True, rows=6)
        self.assertTrue(verify_dimension_popup(
            frame, step, layout, composite, chapter_view=False, lamp=True))

    def test_lamp_cut_requires_native_values_and_receipt_in_probe(self):
        for factory in (lamp_candidate_popup, lamp_native_compact_popup):
            frame, step, receipt, rect = factory()
            layout, composite = popup_image_fixture(rect, compact=True)
            raw = layout.copy()
            raw.putpixel((10, 10), (100, 100, 100, 255))
            receipt['coordinateFrame'] = 'Z-up XYZ'
            with self.subTest(card=factory.__name__), self.assertRaisesRegex(ValueError, 'native dimensions'):
                verify_chapter_pixels(frame, step, raw, composite, (10, 10), layout=layout, lamp=True)

    def test_candidate_and_gui_cannot_agree_on_the_wrong_native_axis_order(self):
        frame, step, receipt, rect = lamp_candidate_popup()
        layout, composite = popup_image_fixture(rect, compact=True)
        receipt['values'] = step['gui']['dimensionsXYZ_Zup_m'] = step['params']['size']
        receipt['value'] = '候选尺寸 · Z-up XYZ 0.275 / 0.04 / 0.275 m'
        receipt['compact']['valueLines'] = ['Z-up m', 'X0.275', 'Y0.04', 'Z0.275']
        with self.assertRaisesRegex(ValueError, 'lamp candidate axes changed'):
            verify_dimension_popup(frame, step, layout, composite, lamp=True)

    def test_lamp_candidate_z_up_rejects_forged_receipt_fields(self):
        mutations = {
            'values': lambda frame, step, receipt: receipt.update(
                values=[0.275, 0.275, 0.05]),
            'value': lambda frame, step, receipt: receipt.update(
                value='候选尺寸 · Z-up XYZ 0.275 / 0.275 / 0.05 m'),
            'placementScope': lambda frame, step, receipt: receipt.update(
                placementScope='实测尺寸'),
            'coordinateFrame': lambda frame, step, receipt: receipt.update(
                coordinateFrame='Y-up XYZ'),
            'guiCandidate': lambda frame, step, receipt: frame.update(
                guiCandidate=False),
            'guiStatus': lambda frame, step, receipt: step['gui'].update(
                status='verified'),
            'guiAxes': lambda frame, step, receipt: step['gui'].update(
                dimensionsXYZ_Zup_m=[0.275, 0.04, 0.275]),
            'sourceValue': lambda frame, step, receipt: receipt.update(
                sourceValue='尺寸 0.275 × 0.05 × 0.275 m'),
            'compactAxis': lambda frame, step, receipt: receipt['compact'].update(
                axisBasis='native Y-up'),
            'compactTitle': lambda frame, step, receipt: receipt['compact'].update(
                titleLines=['尺寸', 'Y-up']),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                frame, step, receipt, rect = lamp_candidate_popup()
                mutate(frame, step, receipt)
                layout, composite = popup_image_fixture(
                    rect, compact=True, rows=6)
                with self.assertRaisesRegex(ValueError, 'candidate|dimensions'):
                    verify_dimension_popup(frame, step, layout, composite,
                                           chapter_view=False, lamp=True)

    def test_lamp_candidate_z_up_rejects_missing_glyphs(self):
        frame, step, _, rect = lamp_candidate_popup()
        layout = Image.new('RGBA', (WIDTH, HEIGHT), (0, 0, 0, 0))
        composite = layout.copy()
        with self.assertRaisesRegex(ValueError, 'glyph'):
            verify_dimension_popup(frame, step, layout, composite,
                                   chapter_view=False, lamp=True)

    def test_lamp_native_short_card_rejects_missing_parameter_glyphs(self):
        frame, step, _, rect = lamp_native_short_popup()
        layout = Image.new('RGBA', (WIDTH, HEIGHT), (0, 0, 0, 0))
        composite = layout.copy()
        with self.assertRaisesRegex(ValueError, 'glyph'):
            verify_dimension_popup(frame, step, layout, composite,
                                   chapter_view=False, lamp=True)


if __name__ == '__main__':
    unittest.main()
