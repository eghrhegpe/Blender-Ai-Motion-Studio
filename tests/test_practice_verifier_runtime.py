# test-suite: unit
"""Execute the real practice verifier without a browser or Blender fixture."""

from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
FIXTURE = r"""
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const nodes = new Map();
function node() {
  return {
    textContent: '', children: [],
    replaceChildren(...items) { this.children = items; },
    appendChild(item) { this.children.push(item); },
  };
}
const document = {
  documentElement: {dataset: {studyMode: 'practice'}},
  createElement: node, querySelectorAll:()=>[],
  getElementById(id) {
    if (!nodes.has(id)) nodes.set(id, node());
    return nodes.get(id);
  },
};
const box = [[-.5,-.5,-.5],[.5,.5,.5]];
const size = {type:'size', label:'整体尺寸', support:'browser', expected:[1,1,1], tol:.125};
const topology = {type:'topology', label:'拓扑', support:'build'};
const chapter = (index, checks) => ({
  chapter:index,title:'重复标题',firstStep:2*index,lastStep:2*index+1,
  targets:[{object:'Cube',checks}],
});
const track = [[0,0,1],[1,0,1],[2,1,1],[3,1,2],[4,2,2],[5,2,3],[6,3,3],[7,3,4]];
const EXPECT_CONTRACT = {schema:1,chapters:[chapter(0,[size]),chapter(1,[topology])]};
const sandbox = {
  assert,document,EXPECT_CONTRACT,box,
  v:{paused:true,currentTime:3},clampFrame:f=>Math.max(0,Math.min(7,f)),frameAt:t=>Math.floor(t),
  displayed:3,previousPose:{},viewport:null,i:1,
  geometry:[{cube:[box,[],[]]}, Array.from({length:4},()=>[['cube','Cube']])],
  CHAPTERS:['重复标题','重复标题'],
  STEP_META:Array.from({length:4},()=>({chapter:'重复标题'})),
  ir:{length:8,steps:Array.from({length:4},(_,i)=>({start:i*2,length:2})),track},
  list:[],
  lastAtMost:(rows,key,get)=>rows.findLastIndex(row=>get(row)<=key),
};
const context = vm.createContext(sandbox);
vm.runInContext(readFileSync('engine/practice.js','utf8'), context);
vm.runInContext(`
const state = () => wb$('wbContractState').textContent;
const note = () => wb$('wbContractNote').textContent;
const verify = (step,finished,lab=null) => {
  practice={step,finished,lab:lab?{t:1.25}:null};
  wbLabPose=lab;
  wbVerifyCurrent();
};
const cases = {
  duplicate() {assert.equal(wbContractFor(3).chapter,1);},
  early() {
    verify(0,true);
    assert.doesNotMatch(state(),/\\d+ 项(?:浏览器)?通过|未达标/);
    verify(1,false);
    assert.doesNotMatch(state(),/\\d+ 项(?:浏览器)?通过|未达标/);
  },
  terminal() {
    verify(1,true);
    assert.match(state(),/1 项浏览器通过/);
    // Provide numeric producer metadata here so the delegated-only case
    // can fail independently of duplicate-title resolution.
    STEP_META[3].chapter=1;
    verify(3,true);
    assert.doesNotMatch(note(),/通过前端/);
    assert.match(state()+' '+note(),/Blender/);
  },
  lab() {
    verify(0,true,{frame:2,override:[[-.5,-.5,-.5],[.75,.5,.5]],key:'cube'});
    assert.match(state()+' '+note(),/试算|实验|试验|参数/);
    assert.doesNotMatch(state()+' '+note(),/当前 3D 造型通过前端|浏览器通过|未达标/);
    assert.match(note(),/未经过 Blender 校验/);
  },
  loading() {
    practice={step:1,finished:true,loading:true};
    wbVerifyCurrent();
    assert.match(state(),/正在加载/);
    assert.doesNotMatch(state(),/通过|未达标/);
    assert.equal(wbGuardPlayback(2),true);
  },
  guard() {
    practice={step:1,finished:true,loading:false,lab:{}};
    wbLabPose={};
    assert.equal(wbGuardPlayback(2),false);
    practice.loading=true;
    assert.equal(wbGuardPlayback(2),true);
    practice.loading=false;
    const el=document.getElementById('wbLab');el.hidden=false;
    document.getElementById('wbLabRange').value='1.4';
    document.getElementById('wbLabValue').textContent='参数 ×1.40';
    wbSetupLab();
    assert.equal(el.hidden,true);
    assert.equal(practice.lab,null);
    assert.equal(wbLabPose,null);
    assert.equal(document.getElementById('wbLabRange').value,'1');
    assert.equal(document.getElementById('wbLabValue').textContent,'标准值 100%');
  },
  sync() {
    list.push({},{},{});
    const calls=[];
    activatePracticeStep=(step,opts)=>{calls.push([step,opts]);practice.step=step};
    practice={step:1,loading:false};
    wbRoot.dataset.studyMode='practice';
    wbPracticeOnStep(2);
    wbPracticeOnStep(2);
    wbPracticeOnStep(1);
    assert.deepEqual(calls,[[2,{fromPlayer:true}],[1,{fromPlayer:true}]]);
    practice.loading=true;
    wbPracticeOnStep(0);
    assert.equal(calls.length,2);
    practice={step:1,loading:false};
    wbRoot.dataset.studyMode='watch';
    wbPracticeOnStep(2);
    assert.equal(calls.length,2);
    wbRoot.dataset.studyMode='practice';
  },
  missingPose() {
    ir.track[3][3]=box; // A per-frame override is not an authoritative end snapshot.
    verify(1,true);
    assert.match(state(),/快照未确认/);
    assert.doesNotMatch(state(),/通过/);
    ir.track[3][3]=null;
    EXPECT_CONTRACT.chapters=[];verify(1,true);
    assert.match(state(),/暂无验收项/);
  },
  threshold() {
    const c=EXPECT_CONTRACT.chapters[0];
    const result=x=>wbCheckContract(c,{frame:1,key:'cube',override:[[-.5,-.5,-.5],[x,.5,.5]]})[0].state;
    assert.equal(result(.62499),'ok');
    assert.equal(result(.625),'build');
    assert.equal(result(.6250005),'bad');
    assert.equal(result(.62501),'bad');
  },
  dense() {
    const many=Array.from({length:702},(_,i)=>[0,i/1000,0]);
    many[701]=[.1,.701,0];
    const c={targets:[{object:'Cube',checks:[{type:'symmetric',label:'对称性',support:'browser',axes:['X'],tol:.005}]}]};
    const r=wbCheckContract(c,{frame:1,key:'cube',override:many})[0];
    assert.equal(r.state,'build');
    assert.equal(wbMirrorError(many,0,0),null);
    assert.equal(wbCheckContract(c,{frame:1,key:'cube',override:[[0,0,0],[.02,0,0]]})[0].state,'bad');
    assert.equal(wbCheckContract(c,{frame:1,key:'cube',override:[[-.02,0,0],[.02,0,0]]})[0].state,'ok');
  },
  relationsOnly() {
    EXPECT_CONTRACT.chapters=[{
      chapter:0,title:'装配',firstStep:0,lastStep:1,targets:[],
      relations:[{type:'contact',label:'接触关系 · A ↔ B',support:'build',objects:['A','B'],tol:.001}],
    }];
    verify(1,true);
    assert.match(state(),/1 项需 Blender 端校验/);
    assert.match(note(),/Blender/);
    assert.equal(wbCheckContract(EXPECT_CONTRACT.chapters[0],{frame:2,key:'cube'})[0].state,'build');
  },
};
cases[${JSON.stringify(process.argv[2])}]();
`, context);
"""


@unittest.skipUnless(NODE, "Node.js is required to execute the practice verifier")
class PracticeVerifierRuntimeTests(unittest.TestCase):
    def test_actual_runtime_against_terminal_and_trial_contracts(self):
        for case in ("duplicate", "early", "terminal", "lab", "loading", "guard", "sync", "missingPose", "threshold", "dense", "relationsOnly"):
            with self.subTest(case=case):
                result = subprocess.run(
                    [NODE, "-", case], input=FIXTURE, text=True, capture_output=True,
                    cwd=ROOT, timeout=15,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
