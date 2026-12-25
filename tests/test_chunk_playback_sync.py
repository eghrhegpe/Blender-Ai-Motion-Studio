# test-suite: unit
"""Online split player: R8 deterministic frame-commit contract.

A frame is committed only when its geometry chunk is loaded and valid. A
missing chunk pauses the video and shows an explicit wait/error overlay instead
of presenting a mismatched 3D frame. Real browser fault injection lives in
tools/r8_player_gate.py; these unit tests pin the static contract cheaply.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"


class ChunkPlaybackSyncContractTests(unittest.TestCase):
    def setUp(self):
        self.playback = (ENGINE / "playback.js").read_text(encoding="utf-8")
        self.shell = (ENGINE / "viewer_shell.py").read_text(encoding="utf-8")

    def test_present_blocks_until_matching_chunk_is_ready(self):
        self.assertIn("if(__chunkHook&&!__chunkHook.ready(f)){__chunkHook.wait(f);return}", self.playback)
        self.assertIn("if(__chunkHook)__chunkHook.committed(f,index)", self.playback)
        self.assertIn("ready:f=>__chunkReadyForFrame(f)", self.playback)
        # The old stale-pose fallback is gone: no frame is shown without geometry.
        self.assertNotIn("pose=__chunkHook.pose", self.playback)

    def test_missing_chunk_pauses_and_labels_wait_explicitly(self):
        self.assertIn("id='chunkWait'", self.playback)
        self.assertIn("等待几何", self.playback)
        self.assertIn("几何加载失败", self.playback)
        self.assertIn("v.pause()", self.playback)
        self.assertIn("resumeOnReady", self.playback)

    def test_pending_completion_always_refreshes(self):
        # A chunk already being fetched (prefetch) must attach the current
        # wait's refresh handler instead of being ignored.
        self.assertIn("st.pending.get(ci).then(()=>__onChunkReady(ci),err=>__onChunkFailed(ci,err))", self.playback)
        self.assertIn("function __chunkRefresh()", self.playback)

    def test_load_has_timeout_and_releases_pending(self):
        self.assertIn("setTimeout(()=>finishFail(__chunkRange(i)+'几何加载超时，请检查网络后重试。','timeout'),st.timeout)", self.playback)
        self.assertIn("st.pending.delete(i);st.retry.set(i,Date.now())", self.playback)
        self.assertIn("__decodeChunk(i,payload)", self.playback)
        self.assertIn("catch(e){", self.playback)

    def test_repeated_failures_resume_video_with_explicit_unsynced_label(self):
        # Three failed attempts on the chunk the playhead needs mean a CDN-side
        # problem, not a blip. Playback continues on the last verified frame and
        # the label says the 3D view is not synced instead of freezing the page.
        self.assertIn("const __CHUNK_DEGRADE_AFTER=3", self.playback)
        self.assertIn("if(w.fails>=__CHUNK_DEGRADE_AFTER){__chunkDegrade(w);__scheduleChunkRetry(w);return}", self.playback)
        self.assertIn("3D 未同步：", self.playback)
        self.assertIn("视频继续播放，几何到达后自动对齐", self.playback)
        # Degrading must resume only the pause this player made itself; a pause
        # the user chose stays a pause.
        self.assertIn("if(st.resumeOnReady&&v.paused&&typeof playVideo==='function'){", self.playback)
        # While degraded a new wait must not pause the video again.
        self.assertIn("if(st.degraded){", self.playback)
        self.assertIn("if(!ww._timer&&!st.pending.has(ci))__chunkRequestCurrent()", self.playback)
        # A late delivery clears the state and snaps the 3D view to the frame.
        self.assertIn("st.degraded=false", self.playback)

    def test_prefetch_does_not_storm_a_failing_chunk(self):
        # Prefetch runs on every committed step; a failing neighbour must wait
        # out the retry delay instead of being re-requested once per frame.
        self.assertIn("if(st.failures.has(n)&&Date.now()-(st.retry.get(n)||0)<st.retryDelay)continue", self.playback)

    def test_retry_backoff_starts_fast_then_spreads(self):
        # Two 503s used to cost ~4.6s of paused video because the first retries
        # waited 1.5s and 3s; the first attempts now retry within a second.
        self.assertIn("const delays=[Math.min(600,__chunkState.retryDelay),1200,2500,5000]", self.playback)
        self.assertIn("function __scheduleChunkRetry(w)", self.playback)

    def test_navigation_does_not_await_stale_chunk_requests(self):
        # go()/seekMove() are no longer async-wrapped; rapid clicks just move
        # the playhead and present() commits only the latest desired frame.
        self.assertNotIn("__ensureStep(j)}catch(e){return}__go(j)", self.playback)
        self.assertNotIn("__chunkHook.onStep", self.playback)

    def test_real_unload_and_versioned_manifest(self):
        self.assertIn("function __chunkUnload(i)", self.playback)
        self.assertIn("delete geometry[0][name]", self.playback)
        self.assertIn("delete window.MOTION_LESSON_CHUNKS[i]", self.playback)
        self.assertIn("__viewerDropGeometryCache", self.playback)
        self.assertIn("dropGeometryCache", (ENGINE / "viewer.js").read_text(encoding="utf-8"))

    def test_split_player_checks_schema_and_chunk_manifest(self):
        self.assertIn("_read(\"playback.js\")", self.shell)
        self.assertIn("d.schema!==1&&d.schema!==2", self.shell)
        self.assertIn("function chunkManifestProblem(d)", self.shell)
        self.assertIn("const problem=lessonProblem(data)||chunkManifestProblem(data)", self.shell)

    def test_failed_payload_is_dropped_so_manual_retry_refetches(self):
        self.assertIn("try{delete window.MOTION_LESSON_CHUNKS[i]}catch(e){}", self.playback)
        self.assertIn("__chunkRetryClick", self.playback)
        self.assertIn("st.retry.delete(w.ci)", self.playback)
        self.assertIn("el.dataset.kind=kind", self.playback)


if __name__ == "__main__":
    unittest.main()
