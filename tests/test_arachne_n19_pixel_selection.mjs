import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { buildDetailTransitionMap, contextPoint, contextRect, denseHudContext,
  fitContextGrid, retreatClippedDetailCamera, usesDenseChapterHud } from '../scripts/arachne_native_detail.mjs';

// Execute the shipped selector logic with small raycast/image doubles. This is
// a logic contract, not a browser rendering test.
const source = fs.readFileSync(new URL('../scripts/arachne_native_render.mjs', import.meta.url), 'utf8');
const start = source.indexOf('async function directedAnchor(');
const end = source.indexOf('function projectedRect(', start);
assert(start >= 0 && end > start, 'directedAnchor source is missing');
const selector = source.slice(start, end);
const legacyAnchor = [11.5, 22.5], gridAnchor = [33.5, 44.5];

function load({ cut, semanticPolicy = 'verified-chapter-semantic-v2', representative = true,
                legacy = legacyAnchor, grid = gridAnchor, alpha = 255, probeShots = false, anchorPolicy, exactResult = {anchor:[53.5,64.5],alpha:255} } = {}) {
  const calls = { grid: [], alpha: [], exact: [] };
  const context = {
    director: { chapterView: cut, semanticPolicy, anchorPolicy },
    names: Array.from({ length: 1060 }, (_, i) => 'part' + (i + 1)),
    probeShots,
    width: 1280, height: 720,
    THREE: {},
    verifiedAnchor: () => legacy,
    projectedRect: () => [100, 200, 400, 500],
    nativeBounds: () => ({}),
    verifiedProjectedGridAnchor: (...args) => { calls.grid.push(args.slice(5)); return grid; },
    verifiedExactPixelAnchor: async (...args) => { calls.exact.push(args.slice(5)); return exactResult; },
    window: { anchorPixelAlpha: async (...args) => { calls.alpha.push(args); return alpha; }, anchorOpaquePixels: async ()=>[alpha] },
  };
  vm.createContext(context);
  vm.runInContext(selector + '\nglobalThis.anchor = directedAnchor;', context);
  const object = { byName: new Map([['part' + 1, [{ name: 'mesh' }]]]) };
  return { run: async (step, checkLegacyAlpha = false) => JSON.parse(JSON.stringify(
    await context.anchor(object, { sourceStep: step, representative }, 'native-png', checkLegacyAlpha))), calls };
}

test('new semantic exact locator is used only outside registered range; historical path remains',async()=>{
 const opts={semanticPolicy:'verified-chapter-semantic-v3',anchorPolicy:'exact-pixel-v1'};
 const current=load(opts);const result=await current.run(1);
 assert.deepEqual(result.anchor,[53.5,64.5]);assert.equal(result.anchorMethod,'exact-pixel-first-hit-v1');
 assert.equal(current.calls.exact.length,1);assert.equal(current.calls.grid.length,0);
 const missing=load({...opts,exactResult:null});const absent=await missing.run(1);
 assert.equal(absent.anchor,null);assert.equal(absent.anchorMethod,null);
 const historical=load({semanticPolicy:'verified-chapter-semantic-v3'});
 assert.equal((await historical.run(1)).anchorMethod,'legacy-first-hit');assert.equal(historical.calls.exact.length,0);
});

test('new registered chapter reuses strict search without legacy seed and keeps fail-closed view',async()=>{
 const opts={cut:{policy:'n19-original-pixels-v1',start:1,end:9},semanticPolicy:'verified-chapter-semantic-v3',anchorPolicy:'exact-pixel-v1'};
 const current=load(opts);const hit=await current.run(1);
 assert.deepEqual(hit.anchor,[53.5,64.5]);assert.equal(hit.anchorMethod,'chapter-view-pixel-first-hit-v1');
 assert.equal(current.calls.exact.length,1);assert.equal(current.calls.exact[0][1],null);assert.equal(current.calls.grid.length,0);
 const blocked=load({...opts,exactResult:null});await assert.rejects(blocked.run(1),/Missing native chapter-view/);
 const old=load({...opts,anchorPolicy:undefined,alpha:249});await assert.rejects(old.run(1),/Missing native chapter-view/);
});
const trial = { policy: 'n19-trial-table-v1', start: 545, end: 583,
                ranges: [[545, 561], [583, 583]] };

test('trial-table dense HUD covers the complete chapter including 562–582', () => {
  for (let step = 545; step <= 583; step++) assert.equal(usesDenseChapterHud(trial, step), true);
  for (const step of [544, 584, 0, NaN]) assert.equal(usesDenseChapterHud(trial, step), false);
  for (const policy of ['n19-side-bookcase-v1', 'n20-clock-dial-weights-v1',
    'n20-clock-weights-v1', 'unknown-policy', undefined]) {
    assert.equal(usesDenseChapterHud({ ...trial, policy }, 562), false);
  }
  assert.equal(usesDenseChapterHud(null, 562), false);
});

for (const cut of [
  { policy: 'n20-clock-case-v1', start: 939, end: 971,
    enclosedParts: [{ step: 964, container: 962, contact: 'interior', label: '左黄铜冠托 · 圆顶内藏' },
                    { step: 966, container: 962, contact: 'interior', label: '右黄铜冠托 · 圆顶内藏' }] },
  { policy: 'n19-checkout-v1', start: 654, end: 742, fullframeTeachingSteps: [654],
    enclosedParts: [{ step: 659, container: 658, contact: 'interior', label: '黄铜前缘 · 台面内藏' },
                    { step: 660, container: 658, contact: 'interior', label: '黄铜侧缘 · 台面内藏' }] },
  { policy: 'n19-rug-plant-stool-v1', start: 743, end: 829, cameraStart: 744,
    enclosedParts: [{ step: 746, container: 743, contact: 'flush', label: '地毯内纹 · 底布齐平' }] },
]) test(cut.policy + ' leaves hidden parts unmarked and pixel-checks visible representatives', async () => {
  for (let n = cut.start; n <= cut.end; n++) {
    assert.equal(usesDenseChapterHud(cut, n), cut.policy !== 'n20-clock-case-v1');
    const f = load({ cut, probeShots: true });
    if (cut.enclosedParts.some(part => part.step === n)) {
      assert.deepEqual(await f.run(n), { anchor: null, legacyAnchor: null, anchorMethod: null });
      assert.deepEqual(f.calls.grid, []);
    } else {
      assert.equal((await f.run(n)).anchorMethod, 'chapter-view-pixel-first-hit-v1');
    }
  }
  for (const n of [cut.start - 1, cut.end + 1]) assert.equal(usesDenseChapterHud(cut, n), false);
});

test('lamp-underside dense HUD covers its complete chapter and leaves fixed pixels unchanged', async () => {
  const lamp = { policy: 'n20-lamp-underside-v1', start: 397, end: 417, ranges: [[416, 417]] };
  for (let step = 397; step <= 417; step++) assert.equal(usesDenseChapterHud(lamp, step), true);
  for (const step of [396, 418, 0, NaN]) assert.equal(usesDenseChapterHud(lamp, step), false);
  assert.equal(usesDenseChapterHud({ ...lamp, policy: 'n20-lamp-underside-v2' }, 400), false);
  assert.equal(usesDenseChapterHud({ ...lamp, ranges: [[397, 417]] }, 400), true);
  assert.equal(usesDenseChapterHud({ ...lamp, ranges: [[397, 417]] }, 416), true);
  for (const step of [416, 417]) {
    const f = load({ cut: lamp });
    assert.deepEqual(await f.run(step), {
      anchor: gridAnchor, legacyAnchor: null, anchorMethod: 'chapter-view-pixel-first-hit-v1',
    });
    assert.deepEqual(f.calls.grid, [[720, true]]);
  }
  for (const step of [396, 397, 398, 400, 415, 418]) {
    const f = load({ cut: lamp });
    assert.equal((await f.run(step)).anchorMethod, 'legacy-first-hit');
    assert.deepEqual(f.calls.grid, []);
  }
  assert.deepEqual(lamp.ranges, [[416, 417]]);
});

const denseTeaching = [
  { policy: 'n19-dense-teaching-v1', start: 179, end: 181, ranges: [[180, 181]] },
  { policy: 'n19-dense-teaching-v1', start: 253, end: 254, ranges: [[254, 254]] },
  { policy: 'n19-dense-teaching-v1', start: 584, end: 586, ranges: [[585, 585]],
    fullframeTeachingSteps: [584] },
];

test('dense-teaching dense HUD covers all three complete chapters', () => {
  for (const cut of denseTeaching) {
    for (let step = cut.start; step <= cut.end; step++) assert.equal(usesDenseChapterHud(cut, step), true);
    for (const step of [cut.start - 1, cut.end + 1, 0, NaN]) assert.equal(usesDenseChapterHud(cut, step), false);
    assert.equal(usesDenseChapterHud({ ...cut, policy: 'n19-dense-teaching-v2' }, cut.start), false);
  }
  assert.equal(usesDenseChapterHud(null, 180), false);
});

test('dense-teaching uses pixel centers only inside its ranges', async () => {
  for (const cut of denseTeaching) {
    const [[from, to]] = cut.ranges;
    for (let step = from; step <= to; step++) {
      const f = load({ cut });
      const selected = await f.run(step);
      assert.deepEqual(selected, {
        anchor: gridAnchor, legacyAnchor: null, anchorMethod: 'chapter-view-pixel-first-hit-v1',
      });
      assert.deepEqual(f.calls.grid, [[720, true]]);
      assert.deepEqual(f.calls.alpha, [['native-png', gridAnchor]]);
    }
    for (const step of [cut.start, cut.end, cut.start - 1, cut.end + 1]) {
      if (step >= from && step <= to) continue;
      const f = load({ cut });
      assert.deepEqual(await f.run(step, true), {
        anchor: legacyAnchor, legacyAnchor, anchorMethod: 'legacy-first-hit',
      });
      assert.deepEqual(f.calls.grid, []);
      assert.deepEqual(f.calls.alpha, [['native-png', legacyAnchor]]);
    }
  }
  const repeated = load({ cut: denseTeaching[0], representative: false });
  assert.deepEqual(await repeated.run(180), { anchor: null, legacyAnchor: null, anchorMethod: null });
  assert.deepEqual(repeated.calls.grid, []);
  const probe = load({ cut: denseTeaching[2], probeShots: true });
  assert.deepEqual(await probe.run(585), {
    anchor: gridAnchor, legacyAnchor, anchorMethod: 'chapter-view-pixel-first-hit-v1',
  });
  assert.deepEqual(probe.calls.grid, [[720, true]]);
  assert.deepEqual(probe.calls.alpha, [['native-png', gridAnchor]]);
  assert.deepEqual(denseTeaching[2].fullframeTeachingSteps, [584]);
});

test('full-chapter gate retains detail transitions and transforms for 562–582', () => {
  const frames = [];
  for (let step = 545; step <= 583; step++) {
    for (let i = 0; i < 16; i++) frames.push({ sourceStep: step, representative: true });
  }
  const selected = [545, 562, 572, 582, 583].filter(step => usesDenseChapterHud(trial, step));
  const transitions = buildDetailTransitionMap(frames, selected, true, denseHudContext);
  const grid = [[64, 64, 256, 192]];
  for (const step of [545, 562, 572, 582, 583]) {
    const index = frames.findIndex(frame => frame.sourceStep === step);
    const tr = transitions.get(index);
    assert(tr, `detail transition missing at step ${step}`);
    assert.deepEqual(tr.contextTransform, denseHudContext);
    assert.deepEqual(fitContextGrid(grid, tr.contextTransform), [[63.2, 123.2, 216.8, 225.6]]);
    assert.deepEqual(contextPoint([640, 360], tr.contextTransform), [524, 360]);
    assert.deepEqual(contextRect([100, 200, 300, 400], tr.contextTransform),
      [92, 232, 252, 392]);
  }
});

test('clock dial and weights select exact pixels only within the registered cut', async () => {
  const wide = { policy: 'n20-clock-dial-weights-v2', start: 972, cameraStart: 1011, end: 1051 };
  for (const step of [972, 1005, 1010, 1011, 1051]) {
    const f = load({ cut: wide });
    assert.equal((await f.run(step)).anchorMethod, 'chapter-view-pixel-first-hit-v1');
    assert.deepEqual(f.calls.grid, [[720, true]]);
  }
  assert.equal((await load({ cut: wide }).run(971)).anchorMethod, 'legacy-first-hit');
  const clock = { policy: 'n20-clock-dial-weights-v1', start: 1011, end: 1051 };
  for (const step of [1011, 1018, 1019, 1051]) {
    const f = load({ cut: clock });
    assert.equal((await f.run(step)).anchorMethod, 'chapter-view-pixel-first-hit-v1');
    assert.deepEqual(f.calls.grid, [[720, true]]);
  }
  const outside = load({ cut: clock });
  assert.equal((await outside.run(1052)).anchorMethod, 'legacy-first-hit');
  assert.deepEqual(outside.calls.grid, []);
  const before = load({ cut: clock });
  assert.equal((await before.run(1010)).anchorMethod, 'legacy-first-hit');
  assert.deepEqual(before.calls.grid, []);
});

test('probeShots retains verified legacy anchors in and outside the pixel range', async () => {
  for (const step of [545, 583]) {
    const f = load({ cut: trial, probeShots: true });
    assert.deepEqual(await f.run(step), {
      anchor: gridAnchor, legacyAnchor, anchorMethod: 'chapter-view-pixel-first-hit-v1',
    });
    assert.deepEqual(f.calls.grid, [[720, true]]);
    assert.deepEqual(f.calls.alpha, [['native-png', gridAnchor]]);
  }
  const legacy = load({ cut: trial, probeShots: true });
  assert.deepEqual(await legacy.run(562), {
    anchor: legacyAnchor, legacyAnchor, anchorMethod: 'legacy-first-hit',
  });
  assert.deepEqual(legacy.calls.grid, []);
  assert.deepEqual(legacy.calls.alpha, []);
});

test('trial-table selects only 545–561 and 583 with exact pixel-center policy', async () => {
  for (const step of [...Array(17).fill(0).map((_, i) => 545 + i), 583]) {
    const f = load({ cut: trial });
    assert.deepEqual(await f.run(step), {
      anchor: gridAnchor, legacyAnchor: null, anchorMethod: 'chapter-view-pixel-first-hit-v1',
    });
    assert.deepEqual(f.calls.grid, [[720, true]]);
    assert.deepEqual(f.calls.alpha, [['native-png', gridAnchor]]);
  }
});

test('562–582 and outside the cut keep the original legacy selection', async () => {
  for (const step of [1, 544, 562, 563, 581, 582, 584]) {
    const f = load({ cut: trial });
    assert.deepEqual(await f.run(step, true), {
      anchor: legacyAnchor, legacyAnchor, anchorMethod: 'legacy-first-hit',
    });
    assert.deepEqual(f.calls.grid, []);
    assert.deepEqual(f.calls.alpha, [['native-png', legacyAnchor]]);
  }
});

test('pixel selection requires alpha 250 and fails closed when missing', async () => {
  assert.deepEqual(await load({ cut: trial, alpha: 250 }).run(545), {
    anchor: gridAnchor, legacyAnchor: null, anchorMethod: 'chapter-view-pixel-first-hit-v1',
  });
  const missing = load({ cut: trial, alpha: 249 });
  await assert.rejects(missing.run(545), /Missing native chapter-view pixel hit at step 545/);
  assert.equal(missing.calls.grid.length, 1);
});

test('ordinary projected-grid fallback preserves its alpha-1 gate', async () => {
  const f = load({ cut: trial, alpha: 1, grid: [66.5, 77.5], legacy: null });
  assert.deepEqual(await f.run(562), {
    anchor: [66.5, 77.5], legacyAnchor: null, anchorMethod: 'projected-grid-native-first-hit-v1',
  });
    assert.deepEqual(f.calls.grid, [[720, false]]);
  const transparent = load({ cut: trial, alpha: 0, grid: [66.5, 77.5], legacy: null });
  assert.deepEqual(await transparent.run(562), {
    anchor: null, legacyAnchor: null, anchorMethod: null,
  });
});

test('pixel evidence covers unmodified orbits as well as the later side shot', async () => {
  for (const cut of [
    {policy:'n19-original-pixels-v1',start:8,end:105},
    {policy:'n19-original-pixels-v1',start:182,end:252},
    {policy:'n19-side-bookcase-v2',start:255,cameraStart:421,end:544},
  ]) {
    for (const step of [cut.start,cut.end,...(cut.cameraStart?[420,421]:[])]) {
      const f=load({cut});
      assert.equal((await f.run(step)).anchorMethod,'chapter-view-pixel-first-hit-v1');
      assert.deepEqual(f.calls.grid,[[720,true]]);
      await assert.rejects(load({cut,alpha:249}).run(step),/Missing native chapter-view pixel hit/);
    }
    assert.equal((await load({cut}).run(cut.start-1)).anchorMethod,'legacy-first-hit');
  }
});

test('side-bookcase range and non-representative frames keep existing behavior', async () => {
  const side = { policy: 'n19-side-bookcase-v1', start: 421, end: 544 };
  for (const step of [421, 544]) {
    const f = load({ cut: side });
    assert.equal((await f.run(step)).anchorMethod, 'chapter-view-pixel-first-hit-v1');
    assert.deepEqual(f.calls.grid, [[720, true]]);
  }
  const before = load({ cut: side });
  assert.equal((await before.run(420)).anchorMethod, 'legacy-first-hit');
  assert.deepEqual(before.calls.grid, []);
  const repeated = load({ cut: trial, representative: false });
  assert.deepEqual(await repeated.run(545), {
    anchor: null, legacyAnchor: null, anchorMethod: null,
  });
  assert.deepEqual(repeated.calls.grid, []);
});

// N20 step 401, measured world bounds and near plane from the native viewport.
const lampCamera = { eye: [0.6845926860641859, 1.554431982109661, 0.9143141959234085],
  fov: 37, orthoHeight: 1, projection: 'perspective', target: [0.61, 1.385, 1.175], up: [0, 1, 0] };
const lampBounds = [[0.5694507244405889, 1.3135025387930381, 1.1485578668514134],
  [0.6505492755594111, 1.4564974612069619, 1.2014421331485867]];
const lampNear = 0.3390742519278475;
const sub3 = (a, b) => a.map((v, i) => v - b[i]);
const dot3 = (a, b) => a.reduce((sum, v, i) => sum + v * b[i], 0);
const length3 = v => Math.hypot(...v);
const cornerDepths = (camera, bounds) => {
  const direction = sub3(camera.target, camera.eye);
  const forward = direction.map(v => v / length3(direction));
  return [bounds[0][0], bounds[1][0]]
    .flatMap(x => [bounds[0][1], bounds[1][1]].map(y => [x, y]))
    .flatMap(([x, y]) => [bounds[0][2], bounds[1][2]].map(z => dot3(sub3([x, y, z], camera.eye), forward)));
};

test('lamp detail retreat fixes the real near clip along the camera view ray', () => {
  const depths = cornerDepths(lampCamera, lampBounds);
  const minDepth = Math.min(...depths);
  const retreat = lampNear - minDepth + Math.max(.001, lampNear * .10);
  const oldDistance = length3(sub3(lampCamera.eye, lampCamera.target));
  assert(minDepth < lampNear);
  assert(depths.filter(depth => depth < lampNear).length >= 2);
  const wideCamera = { ...lampCamera, eye: lampCamera.target.map((v, i) => v + (lampCamera.eye[i] - v) * 10) };
  const fixed = retreatClippedDetailCamera(lampCamera, lampBounds, lampNear, wideCamera);
  assert(fixed);
  assert.notEqual(fixed, lampCamera);
  assert.deepEqual(fixed.target, lampCamera.target);
  assert.deepEqual(fixed.up, lampCamera.up);
  assert.equal(fixed.fov, lampCamera.fov);
  assert.equal(fixed.projection, lampCamera.projection);
  assert(Math.abs(length3(sub3(fixed.eye, fixed.target)) - oldDistance - retreat) < 1e-12);
  assert(Math.abs(Math.min(...cornerDepths(fixed, lampBounds)) - lampNear - Math.max(.001, lampNear * .10)) < 1e-12);
  assert(cornerDepths(fixed, lampBounds).every(depth => depth > lampNear));
  const moved = sub3(fixed.eye, lampCamera.eye);
  assert(Math.abs(dot3(moved, sub3(lampCamera.target, lampCamera.eye)) + length3(moved) * oldDistance) <
    1e-12 * length3(moved) * oldDistance);
  assert(length3(sub3(fixed.eye, fixed.target)) < .8 * length3(sub3(wideCamera.eye, wideCamera.target)));
  assert.deepEqual(lampCamera.eye, [0.6845926860641859, 1.554431982109661, 0.9143141959234085]);
});

test('retreat rejects clear views and invalid inputs independently of distance', () => {
  const wide = { ...lampCamera, eye: [1, 3, 4] };
  const snapshot = structuredClone([lampCamera, lampBounds, wide]);
  const retry = (c = lampCamera, bounds = lampBounds, near = lampNear, w = wide) =>
    retreatClippedDetailCamera(c, bounds, near, w);
  assert(retry());
  assert.equal(retry(lampCamera, lampBounds, 0.1), null);
  for (const invalid of [{ projection: 'orthographic' }, { fov: NaN }, { fov: 180 },
                         { up: [0, Infinity, 0] }, { up: [0, 0, 0] }, { eye: lampCamera.target }]) {
    assert.equal(retry({ ...lampCamera, ...invalid }), null);
  }
  assert.equal(retry(lampCamera, lampBounds, lampNear, { ...wide, projection: 'orthographic' }), null);
  assert.equal(retry(lampCamera, [...lampBounds].reverse()), null);
  for (const near of [NaN, 0, Infinity]) assert.equal(retry(lampCamera, lampBounds, near), null);
  assert.deepEqual([lampCamera, lampBounds, wide], snapshot);
});

test('retreated distance must be strictly less than 80% of the wide camera distance', () => {
  const camera = { ...lampCamera, eye: [0, 0, 1], target: [0, 0, 0] };
  // Closest corner is at depth 0.1. With near 1 and a 0.1 margin, the
  // camera needs to retreat by exactly 1, bringing its distance to 2.
  const bounds = [[-0.1, -0.1, -0.9], [0.1, 0.1, 0.9]];
  const retry = z => retreatClippedDetailCamera(camera, bounds, 1, { ...camera, eye: [0, 0, z] });
  assert.equal(retry(2.49), null);
  assert.equal(retry(2.5), null);
  assert.deepEqual(retry(2.51).eye, [0, 0, 2]);
});
