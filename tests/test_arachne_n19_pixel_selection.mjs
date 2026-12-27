import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

// Execute the shipped selector logic with small raycast/image doubles. This is
// a logic contract, not a browser rendering test.
const source = fs.readFileSync(new URL('../scripts/arachne_native_render.mjs', import.meta.url), 'utf8');
const start = source.indexOf('async function directedAnchor(');
const end = source.indexOf('function projectedRect(', start);
assert(start >= 0 && end > start, 'directedAnchor source is missing');
const selector = source.slice(start, end);
const legacyAnchor = [11.5, 22.5], gridAnchor = [33.5, 44.5];

function load({ cut, semanticPolicy = 'verified-chapter-semantic-v2', representative = true,
                legacy = legacyAnchor, grid = gridAnchor, alpha = 255, probeShots = false } = {}) {
  const calls = { grid: [], alpha: [] };
  const context = {
    director: { chapterView: cut, semanticPolicy },
    names: Array.from({ length: 584 }, (_, i) => 'part' + (i + 1)),
    probeShots,
    width: 1280, height: 720,
    THREE: {},
    verifiedAnchor: () => legacy,
    projectedRect: () => [100, 200, 400, 500],
    nativeBounds: () => ({}),
    verifiedProjectedGridAnchor: (...args) => { calls.grid.push(args.slice(5)); return grid; },
    window: { anchorPixelAlpha: async (...args) => { calls.alpha.push(args); return alpha; } },
  };
  vm.createContext(context);
  vm.runInContext(selector + '\nglobalThis.anchor = directedAnchor;', context);
  const object = { byName: new Map([['part' + 1, [{ name: 'mesh' }]]]) };
  return { run: async (step, checkLegacyAlpha = false) => JSON.parse(JSON.stringify(
    await context.anchor(object, { sourceStep: step, representative }, 'native-png', checkLegacyAlpha))), calls };
}

const trial = { policy: 'n19-trial-table-v1', start: 545, end: 583,
                ranges: [[545, 561], [583, 583]] };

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
