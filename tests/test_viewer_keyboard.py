"""Browser smoke for keyboard ownership in a generated local course.
Pass index.html and optionally a Chromium executable (otherwise pick the platform browser:
Edge on Windows, system Chrome/Chromium on Linux/macOS, or MOTION_STUDIO_BROWSER).
"""
import argparse
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from toolchain import BROWSER_ENV, launch_browser


def test_keyboard(page, html):
    page.goto(html.resolve().as_uri())
    page.wait_for_function("initialized && gl && v.readyState >= 1")
    page.evaluate("v.pause(); v.currentTime = (ir.steps[0].start + 5.25) / fps")
    page.wait_for_function("!v.seeking && displayed === ir.steps[0].start + 5")
    frame = page.evaluate("displayed")

    wire = page.locator("#wire")
    current = wire.get_attribute("aria-pressed")
    wire.focus()
    page.keyboard.press("Space")
    assert wire.get_attribute("aria-pressed") != current, "Space should activate the focused button"
    assert page.evaluate("(f) => v.paused && displayed === f", frame)

    page.evaluate("""window.addEventListener('keydown', event => {
      window.shortcutCancelled = event.defaultPrevented
    })""")
    page.locator("#scrub").focus()
    page.keyboard.press("ArrowRight")
    assert page.evaluate("shortcutCancelled === false"), "Range should own ArrowRight"
    page.wait_for_function("!v.seeking")

    page.evaluate("""if (!document.querySelector('#exam')) {
      const dialog = document.createElement('dialog'); dialog.id = 'exam';
      document.body.append(dialog);
    }
    document.querySelector('#exam').showModal()""")
    page.keyboard.press("ArrowRight")
    assert page.evaluate("shortcutCancelled === false"), "Modal should not frame-step the course behind it"
    page.evaluate("document.querySelector('#exam').close(); document.activeElement.blur()")
    frame = page.evaluate("displayed")
    page.keyboard.press("ArrowRight")
    page.wait_for_function("(f) => !v.seeking && displayed === f + 1", arg=frame)
    assert page.evaluate("shortcutCancelled === true")


def test_resident_pose(page):
    """Actual viewer/WebGL: repeated loads do not replace the live buffer."""
    page.emulate_media(reduced_motion="reduce")
    probe_frame = page.evaluate("""() => ir.track.find(p => p[2] > 0 &&
      p[0] >= ir.steps[p[2] - 1].start &&
      p[0] < ir.steps[p[2] - 1].start + ir.steps[p[2] - 1].length)?.[0]""")
    assert probe_frame is not None, "fixture needs a visible pose"
    page.evaluate("f => { v.pause(); v.currentTime = (f + .25) / fps }", probe_frame)
    page.wait_for_function("f => !v.seeking && displayed === f", arg=probe_frame)
    page.evaluate("""() => {
      window.uploads = 0
      const upload = gl.bufferData.bind(gl)
      gl.bufferData = (...args) => { ++window.uploads; return upload(...args) }
    }""")
    page.evaluate("document.querySelector('#isolate').click()")
    assert page.evaluate("uploads === 1 && Boolean(previousPose?.[2])")
    before = page.locator("#model").screenshot()
    assert page.evaluate("() => { uploads = 0; show(i, previousPose); return uploads }") == 0
    assert page.locator("#model").screenshot() == before
    # Invalidation is checked separately from the no-op, so a disabled upload
    # or no WebGL context cannot satisfy the regression.
    assert page.evaluate("""() => {
      uploads = 0
      document.querySelector('#isolate').click()
      return uploads
    }""") == 1
    assert page.evaluate("() => { uploads = 0; show(i, previousPose); return uploads }") == 0

    # Seed a two-edge drill on this real generated pose, then use the normal
    # answer handler; both visual bins and the coach's miss counter are live.
    assert page.evaluate("""() => {
      uploads = 0
      exercise = {edges: [0, 1], round: 0, picked: new Set(), misses: 0}
      displayRound()
      return uploads
    }""") == 1
    assert page.evaluate("""() => {
      uploads = 0
      answerEdge(-1)
      return [uploads, exercise.misses]
    }""") == [0, 1]
    assert "本轮误选 1" in page.locator("#score").inner_text()
    before_new_targets = page.locator("#model").screenshot()
    assert page.evaluate("""() => {
      uploads = 0
      exercise.edges[0] = 2
      displayRound()
      return uploads
    }""") == 1
    assert page.locator("#model").screenshot() != before_new_targets
    assert page.evaluate("() => { uploads = 0; answerEdge(0); return uploads }") == 1
    assert page.evaluate("() => { uploads = 0; answerEdge(0); return uploads }") == 0
    assert page.evaluate("() => { uploads = 0; cancelPractice(); return uploads }") == 1


def test_stable_view_redraw(page):
    """Actual viewer redraws GL without repainting the stationary coach."""
    result = page.evaluate("""() => {
      const ring = document.querySelector('#snap')
      const hidden = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'hidden')
      let paints = 0, draws = 0, lookups = 0
      const draw = gl.drawArrays.bind(gl), lookup = gl.getUniformLocation.bind(gl)
      gl.drawArrays = (...args) => { ++draws; return draw(...args) }
      gl.getUniformLocation = (...args) => { ++lookups; return lookup(...args) }
      Object.defineProperty(ring, 'hidden', {
        get() { return hidden.get.call(this) },
        set(value) { ++paints; hidden.set.call(this, value) },
        configurable: true,
      })
      try {
        const wire = document.querySelector('#wire')
        wire.click()
        wire.click()
        const resident = [paints, draws > 0, lookups]
        document.querySelector('#model').onwheel({deltaY: 30, preventDefault() {}})
        const zoom = paints
        document.querySelector('#home').click()
        const reset = paints
        document.querySelector('#model').onpointerleave()
        return [resident, zoom, reset, paints]
      } finally {
        delete ring.hidden
        gl.drawArrays = draw
        gl.getUniformLocation = lookup
      }
    }""")
    assert result == [[0, True, 0], 1, 2, 3], result


def test_static_scene_reuse(page):
    """Compile the snapshot's non-active layer once and reuse it across poses."""
    setup = page.evaluate("""() => {
      for (const id of ['focusMode', 'isolate', 'wire']) {
        const el = document.querySelector('#' + id)
        if (el.getAttribute('aria-pressed') === 'true') el.click()
      }
      exercise = null
      const tr = ir.track.find(r => r[2] > 0 && geometry[1][r[2] - 1]?.length)
      if (!tr) return null
      displayed = tr[0]
      window.__staticProbe = tr
      const s = viewport.stats
      return {n: tr[1], staticObjects: geometry[1][tr[2] - 1].length - 1,
        baseline: {builds: s.builds, cacheHits: s.cacheHits, uploads: s.uploads,
          sceneBuilds: s.sceneBuilds, sceneHits: s.sceneHits}}
    }""")
    assert setup is not None, "fixture needs a visible pose"
    deltas = page.evaluate("""() => {
      const tr = window.__staticProbe, n = tr[1], a = [...tr], b = [...tr]
      const step = (pose) => {
        const s = viewport.stats
        return {builds: s.builds, cacheHits: s.cacheHits, uploads: s.uploads,
          sceneBuilds: s.sceneBuilds, sceneHits: s.sceneHits}
      }
      const mark = step()
      show(n, a)
      const first = step()
      show(n, a)
      const hit = step()
      show(n, b)
      const second = step()
      return {
        first: [first.builds - mark.builds, first.cacheHits - mark.cacheHits,
          first.uploads - mark.uploads, first.sceneBuilds - mark.sceneBuilds],
        hit: [hit.builds - first.builds, hit.cacheHits - first.cacheHits, hit.uploads - first.uploads],
        second: [second.builds - hit.builds, second.uploads - hit.uploads,
          second.sceneBuilds - hit.sceneBuilds, second.sceneHits - hit.sceneHits],
      }
    }""")
    assert deltas["first"][:3] == [1, 0, 1], deltas
    assert deltas["hit"] == [0, 1, 0], deltas
    assert deltas["second"][:2] == [1, 1], deltas
    if setup["staticObjects"] > 0:
        assert deltas["second"][2] == 0, deltas
        assert deltas["second"][3] == 1, deltas
    first_shot = page.locator("#model").screenshot()
    page.evaluate("() => show(window.__staticProbe[1], [...window.__staticProbe])")
    assert page.locator("#model").screenshot() == first_shot


def test_upload_and_memory_contract(page):
    """Stats account bytes honestly and stay flat for view-only redraws."""
    result = page.evaluate("""() => {
      for (const id of ['focusMode', 'isolate', 'wire']) {
        const el = document.querySelector('#' + id)
        if (el.getAttribute('aria-pressed') === 'true') el.click()
      }
      exercise = null
      const tr = ir.track.find(r => r[2] > 0 && geometry[1][r[2] - 1]?.length)
      if (!tr) return null
      const n = tr[1], a = [...tr]
      const s = viewport.stats
      const fields = ['uploads', 'uploadBytes', 'uploadBytesMax', 'pieceBytes',
        'sceneBytes', 'scratchCapacityBytes', 'evictions', 'peakCacheBytes']
      const snap = () => Object.fromEntries(fields.map(k => [k, s[k]]))
      const original = gl.bufferData.bind(gl)
      let calls = 0, bytes = 0, max = 0
      gl.bufferData = (...args) => {
        if (args[0] === gl.ARRAY_BUFFER && args[1] && typeof args[1].byteLength === 'number') {
          const size = args[1].byteLength
          calls++; bytes += size; max = Math.max(max, size)
        }
        return original(...args)
      }
      try {
        displayed = tr[0]
        const before = snap()
        show(n, a)
        const uploaded = snap()
        document.querySelector('#model').onwheel({deltaY: 30, preventDefault() {}})
        document.querySelector('#home').click()
        const wire = document.querySelector('#wire')
        wire.click(); wire.click()
        const viewed = snap()
        return {
          fieldsPresent: fields.every(k => typeof before[k] === 'number'),
          upload: [calls, bytes, max],
          delta: [uploaded.uploads - before.uploads,
            uploaded.uploadBytes - before.uploadBytes,
            uploaded.uploadBytesMax, before.uploadBytesMax],
          viewDelta: fields.reduce((o, k) => (o[k] = viewed[k] - uploaded[k], o), {}),
        }
      } finally {
        gl.bufferData = original
      }
    }""")
    assert result is not None, "fixture needs a visible pose"
    assert result["fieldsPresent"], result
    calls, byte_sum, max_size = result["upload"]
    assert calls >= 1 and result["delta"][0] == calls, result
    assert result["delta"][1] == byte_sum, result
    assert result["delta"][2] == max(max_size, result["delta"][3]), result
    assert all(value == 0 for value in result["viewDelta"].values()), result


def test_scene_cache_lru_and_memory(page):
    """Five distinct snapshots evict the oldest; reloading it is pixel-stable."""
    setup = page.evaluate("""() => {
      for (const id of ['focusMode', 'isolate', 'wire']) {
        const el = document.querySelector('#' + id)
        if (el.getAttribute('aria-pressed') === 'true') el.click()
      }
      exercise = null
      const verts = [[0,0,0],[1,0,0],[0,1,0]], edge = [[0,1],[1,2],[2,0]], tri = [[0,1,2,0]]
      const piece = dx => [verts.map(([x,y,z]) => [x + dx,y,z]), edge, tri]
      viewport.replacePiece('__lru_active__', piece(0))
      const originalLen = geometry[1].length
      const poses = []
      for (let i = 0; i < 5; i++) {
        const key = '__lru_static_' + i + '__'
        viewport.replacePiece(key, piece(i * 3))
        const snap = originalLen + 1 + i, n = originalLen + i
        geometry[1].push([[key, 'static'], ['__lru_active__', 'active']])
        poses.push({n, snap, frame: 0})
      }
      viewport.replacePiece('__lru_reset__', piece(0))
      const s = viewport.stats
      const fields = ['sceneBuilds', 'sceneHits', 'evictions', 'sceneBytes',
        'pieceBytes', 'scratchCapacityBytes', 'peakCacheBytes', 'uploads', 'uploadBytes',
        'staticUploads', 'staticUploadBytes', 'dynamicUploads', 'dynamicUploadBytes',
        'staticGpuBytes', 'peakStaticGpuBytes']
      window.__lruProbe = {originalLen, poses, fields,
        baseline: Object.fromEntries(fields.map(k => [k, s[k]]))}
      return {originalLen, poses, fields,
        baseline: window.__lruProbe.baseline}
    }""")
    assert setup["poses"], "fixture needs frames"
    shots, steps = [], []
    try:
        for index, pose in enumerate(setup["poses"] + [setup["poses"][0]]):
            step = page.evaluate("""(pose) => {
              const probe = window.__lruProbe, s = viewport.stats
              const before = Object.fromEntries(probe.fields.map(k => [k, s[k]]))
              show(pose.n, [pose.frame, pose.n, pose.snap, null, null])
              const after = Object.fromEntries(probe.fields.map(k => [k, s[k]]))
              const d = Object.fromEntries(probe.fields.map(k => [k, after[k] - before[k]]))
              return {delta: d, sceneBytes: after.sceneBytes, peak: after.peakCacheBytes,
                staticGpuBytes: after.staticGpuBytes, peakStaticGpuBytes: after.peakStaticGpuBytes,
                resident: after.pieceBytes + after.sceneBytes + after.scratchCapacityBytes}
            }""", pose)
            steps.append(step)
            if index == 0 or index == 5:
                shots.append(page.locator("#model").screenshot())
        base_bytes = setup["baseline"]["sceneBytes"]
        assert base_bytes == 0, setup["baseline"]
        # First four snapshots build once, never evict, and grow sceneBytes.
        for i in range(4):
            assert steps[i]["delta"]["sceneBuilds"] == 1, (i, steps[i])
            assert steps[i]["delta"]["sceneHits"] == 0, (i, steps[i])
            assert steps[i]["delta"]["evictions"] == 0, (i, steps[i])
            assert steps[i]["sceneBytes"] > 0, (i, steps[i])
        # Fifth snapshot evicts exactly one layer; bytes stay bounded and accounted.
        assert steps[4]["delta"]["sceneBuilds"] == 1, steps[4]
        assert steps[4]["delta"]["evictions"] == 1, steps[4]
        assert steps[4]["sceneBytes"] > 0, steps[4]
        # Cold snapshots upload their static VBO once plus one dynamic buffer.
        for i in range(5):
            assert steps[i]["delta"]["staticUploads"] == 1, (i, steps[i])
            assert steps[i]["delta"]["dynamicUploads"] == 1, (i, steps[i])
            assert steps[i]["delta"]["uploads"] == 2, (i, steps[i])
            assert steps[i]["delta"]["staticUploadBytes"] > 0, (i, steps[i])
            assert steps[i]["delta"]["staticUploadBytes"] == steps[i]["delta"]["uploadBytes"] - steps[i]["delta"]["dynamicUploadBytes"], (i, steps[i])
        # Returning to the evicted first snapshot rebuilds and reuploads it (no stale GPU buffer).
        assert steps[5]["delta"]["sceneBuilds"] == 1, steps[5]
        assert steps[5]["delta"]["sceneHits"] == 0, steps[5]
        assert steps[5]["delta"]["evictions"] == 1, steps[5]
        assert steps[5]["delta"]["staticUploads"] == 1, steps[5]
        assert steps[5]["delta"]["dynamicUploads"] == 1, steps[5]
        assert steps[5]["delta"]["uploads"] == 2, steps[5]
        assert steps[-1]["staticGpuBytes"] <= steps[3]["staticGpuBytes"], steps[-1]
        assert steps[-1]["peakStaticGpuBytes"] >= steps[-1]["staticGpuBytes"], steps[-1]
        for step in steps:
            assert step["peak"] >= step["resident"], step
        assert steps[-1]["peak"] > 0, steps[-1]
        assert shots[0] == shots[1], "evicted snapshot must redraw identically after cold reload"
    finally:
        page.evaluate("""() => {
          const probe = window.__lruProbe
          if (probe) geometry[1].splice(probe.originalLen)
          viewport.replacePiece('__lru_cleanup__', [[], [], []])
          delete window.__lruProbe
        }""")


def test_static_vbo_reuse_across_poses(page):
    """A snapshot's static VBO uploads once; pose changes only upload dynamic data."""
    setup = page.evaluate("""() => {
      for (const id of ['focusMode', 'isolate', 'wire']) {
        const el = document.querySelector('#' + id)
        if (el.getAttribute('aria-pressed') === 'true') el.click()
      }
      exercise = null
      const verts = [[0,0,0],[1,0,0],[0,1,0]], edge = [[0,1],[1,2],[2,0]], tri = [[0,1,2,0]]
      const shifted = dx => verts.map(([x,y,z]) => [x + dx,y,z])
      viewport.replacePiece('__vbo_static__', [shifted(-3), edge, tri])
      viewport.replacePiece('__vbo_active__', [verts, edge, tri])
      window.__vboLen = geometry[1].length
      geometry[1].push([['__vbo_static__','static'], ['__vbo_active__','active']])
      const snap = window.__vboLen + 1, n = window.__vboLen
      window.__vboPose = [0, n, snap, null, null]
      const s = viewport.stats
      const fields = ['sceneBuilds', 'sceneHits', 'uploads', 'uploadBytes',
        'staticUploads', 'staticUploadBytes', 'dynamicUploads', 'dynamicUploadBytes',
        'staticGpuBytes', 'peakStaticGpuBytes']
      window.__vboFields = fields
      window.__vboBase = Object.fromEntries(fields.map(k => [k, s[k]]))
      return {snap, n}
    }""")
    shots = []
    deltas = []
    try:
        for dx in (0, 0.25, 0.5):
            step = page.evaluate("""(dx) => {
              const pose = window.__vboPose, fields = window.__vboFields, s = viewport.stats
              const before = Object.fromEntries(fields.map(k => [k, s[k]]))
              pose[3] = [[dx,0,0],[1+dx,0,0],[dx,1,0]]
              pose[4] = [[], [], []]
              show(pose[1], [pose[0], pose[1], pose[2], pose[3], pose[4]])
              const after = Object.fromEntries(fields.map(k => [k, s[k]]))
              return {delta: Object.fromEntries(fields.map(k => [k, after[k] - before[k]])),
                staticGpu: after.staticGpuBytes, peakStatic: after.peakStaticGpuBytes}
            }""", dx)
            deltas.append(step)
            shots.append(page.locator("#model").screenshot())
        first = deltas[0]["delta"]
        assert first["staticUploads"] == 1 and first["dynamicUploads"] == 1, deltas[0]
        assert first["uploads"] == 2, deltas[0]
        assert first["staticUploadBytes"] > 0 and first["dynamicUploadBytes"] > 0, deltas[0]
        assert deltas[0]["staticGpu"] == first["staticUploadBytes"], deltas[0]
        assert deltas[0]["peakStatic"] >= deltas[0]["staticGpu"], deltas[0]
        for step in deltas[1:]:
            d = step["delta"]
            assert d["sceneBuilds"] == 0 and d["sceneHits"] == 1, d
            assert d["staticUploads"] == 0 and d["staticUploadBytes"] == 0, d
            assert d["dynamicUploads"] == 1 and d["uploads"] == 1, d
            assert d["staticGpuBytes"] == 0, d
            assert step["staticGpu"] == deltas[0]["staticGpu"], step
        assert shots[0] != shots[1] and shots[1] != shots[2], "pose uploads must still redraw"
    finally:
        page.evaluate("""() => {
          if (window.__vboLen !== undefined) geometry[1].splice(window.__vboLen)
          viewport.replacePiece('__vbo_cleanup__', [[], [], []])
          delete window.__vboLen; delete window.__vboPose; delete window.__vboFields; delete window.__vboBase
        }""")


def test_dense_blind_pick(page):
    result = page.evaluate("""() => {
      // Drive the real assist picker with projected geometry and a front face.
      // 64+ edges triggers the blind optimization, including the hidden fallback.
      const points = [], edges = []
      const edge = (x, z) => {
        edges.push([points.length, points.length + 1])
        points.push([x, -1, z], [x, 1, z])
      }
      for (let i = 0; i < 64; i++) edge(100 + i, 1)
      edge(2, 1); edge(1, -1); edge(-2, 1)
      const first = points.length
      points.push([-20, -20, 0], [20, -20, 0], [0, 20, 0])
      const triangles = [[first, first + 1, first + 2]]
      const stub = createAssist(document.createElement('canvas'), document.createElement('span'))
      exercise = {edges: [64, 65, 66], round: 2, picked: new Set()}
      stub.update([], [points, triangles, edges], null, p => p)
      const fallbackTie = stub.pick(0, 0)
      points[130][2] = points[131][2] = 1
      const nearestVisible = stub.pick(0, 0)
      for (let i = 128; i < 134; i++) points[i][2] = -1
      const allHidden = stub.pick(0, 0)
      exercise = null
      // The visible nearest fast path must perform no unnecessary depth query.
      let queries = 0
      const nearest = pickBlindEdge([[9, [2,0,0], 2], [10,[1,0,0], 1]], () => {
        queries++
        return true
      })
      return [fallbackTie, nearestVisible, allHidden, nearest[0], queries]
    }""")
    assert result == [2, 1, -1, 10, 1], result


def test_dense_blind_projection_reuse(page):
    result = page.evaluate("""() => {
      const verts = [[0,-2,0],[0,2,0],[8,-2,0],[8,2,0],[100,-2,0],[100,2,0]]
      const edges = [[0,1],[2,3],...Array.from({length:64},()=>[4,5])]
      const assist = createAssist(document.createElement('canvas'), document.createElement('span'))
      exercise = {edges: [0,1], round: 2, picked: new Set()}
      let calls = 0
      const project = offset => ([x,y,z]) => {++calls; return [x+offset,y,z]}
      assist.update([], [verts,[],edges], null, project(0))
      const first = assist.pick(0,0)
      const firstCalls = calls
      calls = 0
      assist.update([], [verts,[],edges], null, project(-8))
      const second = assist.pick(0,0)
      const secondCalls = calls
      calls = 0
      const disconnected = verts.concat(Array.from({length: 80},()=>[200,200,0]))
      assist.update([], [disconnected,[],edges], null, project(0))
      const withIsolated = assist.pick(0,0)
      exercise = null
      return [first, firstCalls, second, secondCalls, withIsolated, calls]
    }""")
    assert result == [0, 6, 1, 6, 0, 218], result



def test_shared_piece_components(page):
    """Cross-piece hits must require both position and topology identity."""
    result = page.evaluate("""() => {
      const key = '__cache_probe__', alias = key + 'alias'
      const pos = [[0,0,0],[1,0,0],[0,1,0],[1,1,0]]
      const edge = [[0,1]]
      const tri = [[0,1,2,0]]
      const mesh = [pos,edge,tri], shifted = pos.map(([x,y,z]) => [x+5,y,z])
      const stats = () => {
        const {pieceBoundsBuilds:b,pieceTriBuilds:t,pieceEdgeBuilds:e,pieceFlatBytes:n} = viewport.stats
        return [b,t,e,n]
      }
      const start = stats(), original = gl.bufferData.bind(gl)
      let data
      gl.bufferData = (_, arr) => { data = [...arr]; original(gl.ARRAY_BUFFER,arr,gl.STATIC_DRAW) }
      const load = (name, mesh) => {
        viewport.replacePiece(name,mesh)
        geometry[1].push([[name,'缓存验证']])
        try { viewport.load(0,null); return [stats().map((n,i)=>n-start[i]),data] }
        finally { geometry[1].pop() }
      }
      try {
        return [
          load(key,mesh),
          load(alias,[pos,edge,tri]),
          load(alias,[pos,[[1,3]],tri]),
          load(alias,[pos,edge,[[1,3,2,0]]]),
          load(alias,[shifted,edge,tri]),
          load(key,mesh)
        ]
      } finally { gl.bufferData = original }
    }""")
    assert [row[0] for row in result] == [
        [1,1,1,60], [1,1,1,60], [1,1,2,84],
        [1,2,2,120], [2,3,3,180], [2,3,3,180],
    ], result
    first, shared, changed_edge, changed_tri, shifted, original = (row[1] for row in result)
    assert first == shared == original == [0,0,0,1,0,0,0,1,0,0,0,0,1,0,0]
    assert changed_edge == first[:9] + [1,0,0,1,1,0]
    assert changed_tri == [1,0,0,1,1,0,0,1,0] + first[9:]
    assert shifted == [x+5 if i%3 == 0 else x for i,x in enumerate(first)]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("html", type=Path)
    cli.add_argument("--chromium", type=Path,
                     help=f"browser executable; defaults to {BROWSER_ENV} or the platform browser")
    args = cli.parse_args()
    with sync_playwright() as pw:
        if args.chromium:
            browser = pw.chromium.launch(executable_path=str(args.chromium))
        else:
            browser = launch_browser(pw)
        page = browser.new_page()
        test_keyboard(page, args.html)
        test_resident_pose(page)
        test_stable_view_redraw(page)
        test_static_scene_reuse(page)
        test_upload_and_memory_contract(page)
        test_scene_cache_lru_and_memory(page)
        test_static_vbo_reuse_across_poses(page)
        test_dense_blind_pick(page)
        test_dense_blind_projection_reuse(page)
        test_shared_piece_components(page)
        browser.close()
    print("Keyboard ownership and resident WebGL pose OK")
