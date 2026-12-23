# test-suite: unit
"""Online split player: geometry chunks must follow the playhead, not just step buttons.

Regression contract for two field reports:
- mug step 29 ("沿新法线挤出 X 分量") showed the step-1 cylinder slab under the
  step-29 camera when the video was played straight through;
- tshirt-d step 8 ("沿弧长环切 5 刀") froze on the all-selected plane while the
  video showed the loop-cut preview.

Both came from R7-A progressive loading only being wired into go()/seekMove():
continuous playback, native timeline seeks and frame stepping advance the step
from the fully-embedded metadata table without ever requesting the geometry
chunk that belongs to it. Failures also cached the rejected promise forever.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"


class ChunkPlaybackSyncContractTests(unittest.TestCase):
    def setUp(self):
        self.playback = (ENGINE / "playback.js").read_text(encoding="utf-8")
        self.shell = (ENGINE / "viewer_shell.py").read_text(encoding="utf-8")

    def test_present_requests_chunk_for_the_current_step(self):
        self.assertIn("if(index>=0&&__chunkHook)__chunkHook.onStep(index)", self.playback)
        # A step whose chunk has not arrived yet must not borrow the stale pose
        # from the previous chunk under the new step's camera.
        self.assertIn("if(__chunkHook)pose=__chunkHook.pose(index,pose)", self.playback)
        self.assertIn("__chunkHook={pose:(j,pose)=>__chunkLoaded(j)?pose:null,onStep:__chunkOnStep}", self.playback)

    def test_loaded_chunk_repaints_the_current_frame(self):
        self.assertIn("function __chunkRefresh()", self.playback)
        self.assertIn("previousPose=undefined;displayed=-1", self.playback)
        self.assertIn("present(frameAt(v.currentTime))", self.playback)
        self.assertIn("__chunkRefresh()", self.playback)

    def test_failed_chunk_can_retry_and_reports_step_range(self):
        # Pending map must drop rejected promises; otherwise a transient 503
        # poisons the chunk until a full page reload.
        self.assertIn("__chunkState.pending.delete(i);__chunkState.retry.set(i,Date.now())", self.playback)
        self.assertIn("if(Date.now()-(__chunkState.retry.get(ci)||0)<1500)return", self.playback)
        self.assertIn("setTimeout(()=>{if(lastAtMost(ir.steps,displayed,s=>s.start)===j)__chunkOnStep(j)},1600)", self.playback)
        self.assertIn("function __chunkRange(i)", self.playback)
        self.assertNotIn("fail('第 '+(i+1)+' 步分块", self.playback)
        self.assertIn("fail(__chunkRange(i)+'几何加载失败，请检查网络后重试。')", self.playback)

    def test_small_or_offline_payloads_keep_working_without_chunks(self):
        self.assertIn("const ci=__chunkState?__chunkForStep(j):-1", self.playback)
        self.assertIn("return ci<0||!__chunkState||__chunkState.loaded.has(ci)", self.playback)
        # Offline monolithic pages have no chunk manifest, so the hook stays inert.
        self.assertIn("if(j<0||!__chunkState)return", self.playback)

    def test_split_player_bundle_carries_the_hook(self):
        self.assertIn("_read(\"playback.js\")", self.shell)
        self.assertIn("player_runtime_js", self.shell)


if __name__ == "__main__":
    unittest.main()