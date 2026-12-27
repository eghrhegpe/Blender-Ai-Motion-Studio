import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

// Exercise the same browser-side loop that consumes the live viewport. The
// geometric retreat itself is tested separately with real perspective cameras.
const source = readFileSync(new URL('../scripts/arachne_native_render.mjs', import.meta.url), 'utf8');
const start = source.indexOf('const candidates=await window.deriveDetailCandidates(');
const end = source.indexOf('const restoreStart=', start);
assert(start >= 0 && end > start, 'missing native detail readback loop');
const loop = new vm.Script('(async()=>{' + source.slice(start, end) + 'return captured;})()');

function render(candidates, retry, { alternates = [], fullframe = [] } = {}) {
  const wide = { id: 'wide' }, worldBounds = [[0, 0, 0], [1, 1, 1]];
  const wideCameras = [wide], heldFrames = [{ camera: wide }], fullframeWide = [wide, { id: 'exit' }];
  const moves = [], captures = [], nearPlanes = [];
  let current = wide;
  const result = loop.runInNewContext({
    shot: { camera: wide }, wideCameras, heldFrames, worldBounds, width: 1280, height: 720,
    n: 1, name: 'lamp', names: ['lamp'], box: {}, clip: {}, triangles: 2, triangleCount: () => 2,
    performance, record: () => {}, packCamera: c => c, checkCamera: assert.strictEqual,
    observed: () => ({ camera: current, byName: new Map([['lamp', []]]) }),
    projectedRect: (_, camera) => camera.clipped ? null : [1, 2, 3, 4],
    verifiedAnchor: () => current.occluded ? null : [2, 3],
    THREE: {}, grid: () => [],
    verifiedProjectedGridAnchor: () => current.occluded ? null : [2.5, 3.5],
    view: {
      animationFrame: ([{ values }]) => { current = values; moves.push(current.id); },
      readCamera: () => current,
      capture: () => { captures.push(current.id); return 'image'; },
    },
    window: {
      deriveDetailCandidates: (...args) => args.at(-1) ? alternates : candidates,
      fullframeDetailWideCameras: frames => {
        assert.equal(frames, heldFrames);
        return fullframeWide;
      },
      deriveFullframeDetailCandidates: (...args) => {
        assert.equal(args.at(-1), fullframeWide);
        return fullframe;
      },
      anchorPixelAlpha: () => current.alpha ?? 255,
      checkDetailProjection: (rect, bounds, width, height, comparison, mode) => {
        assert.equal(comparison, mode === 'full-frame' ? fullframeWide : wideCameras);
        return !current.small;
      },
      retreatDetailCandidate: (camera, bounds, near, original) => {
        assert.equal(camera, current);
        assert.equal(bounds, worldBounds);
        assert.equal(original, wide);
        nearPlanes.push(near);
        return retry(camera);
      },
    },
  });
  return { result, moves, captures, nearPlanes };
}

const clipped = { id: 'close', clipped: true, near: 0.33 };
test('rechecks a moving near plane and restores the wide camera after capture', async () => {
  const r = render([clipped], c => c === clipped
    ? { ...c, id: 'retry', near: 0.37 } : { id: 'clear' });
  assert.equal((await r.result).camera.id, 'clear');
  assert.deepEqual(r.nearPlanes, [0.33, 0.37]);
  assert.deepEqual(r.moves, ['close', 'retry', 'clear', 'wide']);
  assert.deepEqual(r.captures, ['clear']);
});

test('tries all original views before a retreat', async () => {
  const r = render([clipped, { id: 'second' }], () => ({ id: 'retry' }));
  await r.result;
  assert.deepEqual(r.moves, ['close', 'second', 'wide']);
});

test('a successful projection still requires a first hit and magnification', async () => {
  const r = render([clipped, { id: 'hidden', occluded: true }], () => ({ id: 'retry', small: true }));
  await assert.rejects(r.result, /"projection":1,"firstHit":1,"magnification":1/);
  assert.deepEqual(r.captures, []);
  assert.equal(r.moves.at(-1), 'wide');
});

test('bounds retries per view and across the whole search, even on failure', async () => {
  for (const [count, attempts] of [[1, 3], [47, 48], [48, 48]]) {
    const views = Array.from({ length: count }, (_, id) => ({ ...clipped, id }));
    const r = render(views, c => ({ ...c, id: c.id + '-retry' }));
    await assert.rejects(r.result, /No native detail camera/);
    assert.equal(r.moves.length, attempts + 1);
    assert.equal(r.moves.at(-1), 'wide');
    assert.deepEqual(r.captures, []);
  }
});

test('restores wide and uses a verified full frame after exhausted inset retries', async () => {
  const alternates = Array.from({ length: 48 }, (_, id) => ({ id, occluded: true }));
  const fullframe = [{ ...clipped, id: 'too-close' }, { id: 'translucent', alpha: 249 }, { id: 'valid' }];
  const r = render([clipped], c => ({ ...c, id: c.id + '-retry' }), { alternates, fullframe });
  const capture = await r.result;
  assert.equal(capture.mode, 'full-frame');
  assert.equal(capture.normalAttempts, 48);
  assert.equal(capture.fullframeAttempts, 3);
  assert.equal(capture.fallbackReason, 'native-inset-first-hit-unavailable');
  assert.deepEqual(r.nearPlanes, [0.33, 0.33]);
  assert.deepEqual(r.captures, ['translucent', 'valid']);
  assert.equal(r.moves.at(-1), 'wide');
});

test('the full-frame fallback has its own hard cap even with excess candidates', async () => {
  const fullframe = Array.from({ length: 49 }, (_, id) => ({ id, occluded: id < 48 }));
  const r = render([], () => assert.fail('unexpected retreat'), { fullframe });
  await assert.rejects(r.result, /No native detail camera/);
  assert.equal(r.moves.length, 49);
  assert.equal(r.moves.at(-1), 'wide');
  assert.deepEqual(r.captures, []);
});

test('a post-capture alpha miss cannot turn a retreat into a successful inset', async () => {
  const r = render([clipped], () => ({ id: 'clear', alpha: 0 }), { alternates: [clipped, { id: 'side' }] });
  assert.equal((await r.result).camera.id, 'side');
  assert.deepEqual(r.captures, ['clear', 'side']);
  assert.deepEqual(r.moves, ['close', 'clear', 'side', 'wide']);
});
