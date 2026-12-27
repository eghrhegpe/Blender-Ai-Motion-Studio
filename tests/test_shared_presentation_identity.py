"""Contract controls, not evidence of a rendered film."""
import hashlib,json,sys,tempfile,unittest,re,os,shutil,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import presentation_identity as p
import build_identity as b
import releases_index as ri
import course_effective_inputs as ef

def put(path, data):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);return path
def sha(b):return hashlib.sha256(b).hexdigest()
class SharedIdentityTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.r=Path(self.tmp.name)
        self.visual=put(self.r/'visual.mjs',b'pinned visual')
        pin=hashlib.sha1(b'blob 13\0pinned visual').hexdigest()
        put(self.r/'studio.py',f'SHARED_FILES=("tools/formal.py","scripts/hud.mjs","scripts/route.js","scripts/player.css")\nSHARED_PIN="{pin}"\n'.encode())
        put(self.r/'tools/formal.py',b'formal');put(self.r/'scripts/hud.mjs',b'hud');put(self.r/'scripts/player.css',b'.hud{}');put(self.r/'scripts/route.js',b'route')
        put(self.r/'courses/x/x.json',b'{"title":"x"}');put(self.r/'engine/a.py',b'a')
        self.font=put(self.r/'font.ttf',b'font')
    def identity(self,mode='legacy'):
        return b.compute_identity(self.r,'x',source_commit='a'*40,blender='4',ffmpeg='7',font_regular=self.font,font_bold=self.font,presentation=mode,v8_visuals=self.visual if mode=='shared' else None)
    def test_shared_dependency_affects_only_shared_identity(self):
        legacy=self.identity();shared=self.identity('shared')
        self.assertNotIn('presentation',legacy);self.assertNotEqual(legacy['build_id'],shared['build_id'])
        put(self.r/'scripts/hud.mjs',b'hud v2')
        self.assertEqual(self.identity(),legacy)
        self.assertNotEqual(self.identity('shared')['build_id'],shared['build_id'])
        self.assertNotEqual(ef.fingerprint(shared,['a.py']),ef.fingerprint(self.identity('shared'),['a.py']))
        self.assertEqual(ef.fingerprint(legacy,['a.py']),ef.fingerprint(self.identity(),['a.py']))
        put(self.visual,b'unpinned')
        with self.assertRaisesRegex(ValueError,'pinned blob'):self.identity('shared')
    def test_shared_css_changes_only_shared_build_identity(self):
        legacy=self.identity();shared=self.identity('shared')
        put(self.r/'scripts/player.css',b'.hud{gap:2px}')
        self.assertEqual(self.identity(),legacy)
        updated=self.identity('shared')
        self.assertNotEqual(updated['build_id'],shared['build_id'])
        self.assertEqual(updated['presentation']['dependencies']['scripts/player.css'],sha(b'.hud{gap:2px}'))
        self.assertEqual(updated['pipeline_sha256'],shared['pipeline_sha256'])
        self.assertNotEqual(ef.fingerprint(shared,['a.py']),ef.fingerprint(updated,['a.py']))
        self.assertFalse(p.safe_name('../player.css'))
        self.assertFalse(p.safe_name('scripts/../player.css'))
        self.assertIn('scripts/blender_shared_player.css',p.declaration(ROOT)[0])
    def test_shared_js_dependency_is_bound_and_required(self):
        legacy=self.identity();shared=self.identity('shared')
        name='scripts/route.js'
        self.assertEqual(shared['presentation']['dependencies'][name],sha(b'route'))
        self.assertIn('scripts/arachne_native_route.js',p.declaration(ROOT)[0])
        self.assertTrue(p.safe_name(name))
        for invalid in ('scripts/../route.js','tools/sub/route.js','/scripts/route.js','scripts/route.js.exe'):
            self.assertFalse(p.safe_name(invalid),invalid)
        put(self.r/name,b'route v2')
        updated=self.identity('shared')
        self.assertEqual(updated['presentation']['dependencies'][name],sha(b'route v2'))
        self.assertNotEqual(updated['build_id'],shared['build_id'])
        self.assertNotEqual(ef.fingerprint(shared,['a.py']),ef.fingerprint(updated,['a.py']))
        self.assertEqual(self.identity(),legacy)
        (self.r/name).unlink()
        with self.assertRaisesRegex(ValueError,'missing shared presentation dependency scripts/route.js'):
            self.identity('shared')
        self.assertEqual(self.identity(),legacy)

    def test_selected_mode_default_and_only_shared_inputs(self):
        self.assertEqual(p.selection(self.r,'x'),'legacy')
        self.assertIsNone(p.selected_inputs(self.r,'x'))
        put(self.r/'courses/x/catalog-entry.json',b'{"presentation":"shared"}')
        pin=p.declaration(self.r)[1]
        p.VERIFIED_V8_SHA256[pin]=sha(self.visual.read_bytes())
        self.addCleanup(p.VERIFIED_V8_SHA256.pop,pin)
        expected=p.selected_inputs(self.r,'x')
        self.assertEqual(expected,self.identity('shared')['presentation'])
        with self.assertRaisesRegex(ValueError,'selected course presentation'):self.identity()
        put(self.r/'courses/y/catalog-entry.json',b'{}')
        self.assertIsNone(p.selected_inputs(self.r,'y'))
        put(self.r/'scripts/hud.mjs',b'new only shared input')
        self.assertNotEqual(expected,p.selected_inputs(self.r,'x'))
        self.assertIsNone(p.selected_inputs(self.r,'y'))
    def test_stamp_rejects_cross_mode_and_dependency(self):
        legacy=self.identity();shared=self.identity('shared')
        output=self.r/'rec.json'
        rec={k:shared[k] for k in ('course_sha256','engine','pipeline_sha256','presentation')};rec['schema']=1
        put(output,json.dumps(rec).encode())
        with self.assertRaisesRegex(ValueError,'presentation'):b.stamp_receipt(self.r,'x',legacy,receipt=output)
        b.stamp_receipt(self.r,'x',shared,receipt=output)
        put(self.r/'scripts/hud.mjs',b'changed')
        with self.assertRaisesRegex(ValueError,'presentation'):b.stamp_receipt(self.r,'x',self.identity('shared'),receipt=output)
    def test_manual_proof_has_no_publication_path(self):
        text=(ROOT/".github/workflows/course-release.yml").read_text(encoding="utf-8")
        blocks=re.split(r"(?m)^      - name: ",text)
        proof=[b for b in blocks if b.startswith("PROOF")]
        self.assertEqual(len(proof),1)
        self.assertTrue(all("env.VERIFY_ONLY == 'true'" in b for b in proof))
        preflight=next(b for b in blocks if b.startswith("VERIFIED — preflight canonical"))
        self.assertIn("if: steps.existing.outputs.idempotent != 'true'",preflight)
        self.assertNotIn("VERIFY_ONLY",preflight)
        self.assertLess(text.index("- name: VERIFIED — preflight"),text.index("- name: Save resumable"))
        self.assertLess(text.index("- name: VERIFIED — preflight"),text.index("- name: PINNED"))
        self.assertLess(text.index("- name: VERIFIED — preflight"),text.index("- name: PUBLISHED"))
        for command in ("git tag -a", "gh release create", "git push origin HEAD:master", "actions/workflows/pages.yml/dispatches"):
            hits=[b for b in blocks if command in b]
            # First doc comment may mention the command; actual execution has a run block.
            hits=[b for b in hits if "run: |" in b]
            self.assertEqual(len(hits),1,command)
            self.assertIn("env.VERIFY_ONLY != 'true'",hits[0],command)
        self.assertIn("presentation override requires proof-only",text)

    def test_one_registry_row_binds_exact_source_and_mode(self):
        mode=self.identity('shared')['presentation']
        f=self.r/'x-V1'
        vals={'index.html':b'<video poster="cover-source.png"></video>','lesson.mp4':b'video','silent.mp4':b'silent','cover.jpg':b'jpeg','cover-source.png':b'exact','x-V1-offline.zip':b'archive'}
        proof={'sourceCommit':'a'*40,'inputSourceCommit':'a'*40,'export':{'sourceCommit':'a'*40},'schema':'bams.formal.shared.v1','verifiedGui':False,'v8Sha256':mode['v8_sha256'],'lessonSha256':sha(vals['lesson.mp4']),'silentSha256':sha(vals['silent.mp4']),'cover':{'frame':0,'sourcePngSha256':sha(vals['cover-source.png']),'jpegSha256':sha(vals['cover.jpg'])}}
        vals['shared-render-proof.json']=json.dumps(proof).encode()
        rec={'build_identity':{'source_commit':'a'*40},'schema':1,'course_sha256':'a'*64,'engine':{'a.py':'a'*64},'pipeline_sha256':'b'*64,'presentation':mode,'shared_proof_sha256':sha(vals['shared-render-proof.json']),'silent_sha256':sha(vals['silent.mp4']),'artifacts':{k:sha(v) for k,v in vals.items()}}
        vals['build-inputs.json']=json.dumps(rec).encode()
        for name,data in vals.items():put(f/name,data)
        row=ri.entry_from_folder(f,'x','V1','a/b')
        self.assertEqual(row['inputs']['presentation'],mode)
        self.assertEqual(row['viewer']['poster'],'cover-source.png')
        self.assertIn('cover-source.png',row['assets'])
        self.assertEqual(len(ri.upsert(ri.empty_index(),row)['releases']),1)
        # Rehash malicious/stale proof bytes so only source binding catches the
        # mismatch; test the same entry point used by the workflow preflight.
        for field in ("sourceCommit","inputSourceCommit","export"):
            original=json.loads((f/'shared-render-proof.json').read_bytes())
            changed={**original,field:({'sourceCommit':'b'*40} if field=="export" else 'b'*40)}
            data=json.dumps(changed).encode()
            put(f/'shared-render-proof.json',data)
            rec['artifacts']['shared-render-proof.json']=rec['shared_proof_sha256']=sha(data)
            put(f/'build-inputs.json',json.dumps(rec).encode())
            with self.assertRaisesRegex(ValueError,'source commit disagrees'):
                ri.entry_from_folder(f,'x','V1','a/b')
            put(f/'shared-render-proof.json',vals['shared-render-proof.json'])
            rec['artifacts']['shared-render-proof.json']=rec['shared_proof_sha256']=sha(vals['shared-render-proof.json'])
            put(f/'build-inputs.json',json.dumps(rec).encode())
        put(f/'index.html',b'<video poster="cover.jpg"></video>')
        rec['artifacts']['index.html']=sha((f/'index.html').read_bytes())
        put(f/'build-inputs.json',json.dumps(rec).encode())
        with self.assertRaisesRegex(ValueError,'exact registered'):ri.entry_from_folder(f,'x','V1','a/b')
        put(f/'cover-source.png',b'changed')
        with self.assertRaisesRegex(ValueError,'proof disagrees'):ri.entry_from_folder(f,'x','V1','a/b')
if __name__=='__main__':unittest.main()
