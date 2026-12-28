# test-suite: unit
"""CLI parameter controls and orchestration check against retained real artifacts."""
import json,os,subprocess,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'workbench'/'arachne-course'))
import run_cardcase_archive_preview as w

class Wrapper(unittest.TestCase):
    def layout(self,root,system):
        # Use the same tiny official-layout fixture as the shared installer
        # tests. Only _probe is mocked: the real resolver checks these paths.
        from tests.test_arachne_runtime import ArachneRuntimeTest
        helper=ArachneRuntimeTest()
        resources,node=helper.make_layout(root,system)
        for name in ('hard-surface.mjs','mesh-glb.mjs'):
            (resources/'workspace/workbench/console'/name).write_bytes(b'fixture')
        d=w.arachne_runtime._resolve_layout(resources,system,node if system=='Windows' else None)
        if system=='Windows':d.update(archiveSha256=w.arachne_runtime.WINDOWS_SHA256,manifestSha256=w.arachne_runtime.MANIFEST_SHA256)
        file=Path(root)/'runtime.json';file.write_text(json.dumps(d),encoding='utf-8')
        return resources.resolve(),node.resolve(),d,file

    def test_descriptor_layout_and_wrong_pin_controls(self):
        for system in ('Windows','Linux'):
            with self.subTest(system=system),tempfile.TemporaryDirectory() as td:
                resources,node,d,file=self.layout(td,system)
                with patch.object(w.platform,'system',return_value=system),patch.object(w.arachne_runtime,'_probe') as probe:
                    self.assertEqual(w.resolve_descriptor(resources,file),d)
                    probe.assert_called_once()
                    bound=w.runtime_binding(resources,'replay',d)
                    self.assertIn('external-node' if system=='Windows' else 'runtime/node/bin/node',bound['files'])
                    self.assertIn('workspace/workbench/console/'+('arachne.exe' if system=='Windows' else 'arachne'),bound['files'])
                    badkeys=['resources','console','browser','cli','nodeVersion','sourceCommit','platform']+(['archiveSha256','manifestSha256'] if system=='Windows' else [])
                    for key in badkeys:
                        with self.subTest(key=key):
                            file.write_text(json.dumps({**d,key:'wrong'}),encoding='utf-8')
                            with self.assertRaisesRegex(ValueError,'descriptor|Windows'):
                                w.resolve_descriptor(resources,file)
                    if system=='Windows':
                        with self.assertRaisesRegex(ValueError,'requires --runtime-descriptor'):
                            w.resolve_descriptor(resources,None)
                    else:self.assertIsNone(w.resolve_descriptor(resources,None))

    def test_windows_wrapper_uses_resolved_external_node_and_descriptor(self):
        # This is orchestration, not a Windows GPU/native replay claim.
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);resources,node,d,descriptor=self.layout(t,'Windows')
            archive=t/'source.arcd'
            with zipfile.ZipFile(archive,'w') as box:box.writestr('registration/model.glb',b'test glb')
            course=t/'course';course.mkdir();source_course=course/'source.json';source_course.write_text('{}');source_film=t/'old.mp4';source_film.write_bytes(b'old film')
            v8=t/'v8.mjs';v8.write_bytes(b'v8');out=t/'out'
            argv=['preview','--archive',str(archive),'--runtime',str(resources),'--runtime-descriptor',str(descriptor),'--v8-file',str(v8),'--out',str(out),'--camera-profile','source-camera','--source-course',str(source_course),'--source-film',str(source_film),'--intro']
            calls=[]
            def record(cmd,**kwargs):
                cmd=list(map(str,cmd));calls.append((cmd,kwargs));entry=Path(cmd[1]).name
                if entry=='replay.mjs':kwargs['stdout'].write(b'{}')
                files={'capture.mjs':{'native/capture.json':{'runtime':{'sourceCommit':d['sourceCommit']}}},'archive_prefix_plan.py':{'plan.json':{}},'arachne_transaction_visual.mjs':{'film/presentation-report.json':{'frames':1,'videoSha256':'a'*64}},'attach_procedural_intro.py':{'intro-combined/intro-binding.json':{'videoSha256':'b'*64}}}
                for rel,payload in files.get(entry,{}).items():
                    path=out/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(payload))
            with patch.object(w.platform,'system',return_value='Windows'),patch.object(w.arachne_runtime,'_probe'),patch.object(w.subprocess,'run',side_effect=record),patch.object(sys,'argv',argv),patch.object(w,'build_bound_player',side_effect=lambda *_:(out/'player-report.json').write_text('{}')):
                w.main()
            command=lambda i:calls[i][0]
            self.assertEqual(command(0)[:3],[str(node),str(ROOT/'workbench/arachne-course/replay.mjs'),str(resources)])
            self.assertEqual(command(1)[0],str(node));self.assertEqual(command(1)[4:],['source-camera',str(source_course),'--runtime-descriptor',str(descriptor)])
            self.assertEqual(command(3)[0],str(node));self.assertEqual(command(4)[-2:],['--runtime-descriptor',str(descriptor)])
            self.assertEqual(calls[4][1]['env']['BAMS_ARCHIVE_PYTHON'],sys.executable)
            self.assertEqual(calls[5][1]['env']['BAMS_ARCHIVE_NODE'],str(node))
            binding=json.loads((out/'runtime-binding.json').read_text())
            self.assertEqual(binding['renderRuntime']['archiveSha256'],d['archiveSha256'])
            self.assertEqual(binding['replayRuntime']['sourceCommit'],d['sourceCommit'])
            self.assertEqual(binding['renderRuntime']['files']['external-node'],w.sha(node))
            self.assertEqual(binding['sourceArchiveSha256'],w.sha(archive))

    def test_bad_parameter_combinations_before_output(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);base=['--archive',str(t/'a.arcd'),'--runtime',str(t/'runtime'),
                            '--v8-file',str(t/'v8.mjs'),'--out',str(t/'out')]
            for extra in (['--camera-profile','archive-camera-report'],['--archive-camera-report',str(t/'report.json')],
                          ['--camera-profile','archive-camera-report','--archive-camera-report',str(t/'report.json'),
                           '--source-course',str(t/'c.json'),'--source-film',str(t/'film.mp4')],
                          ['--replay-runtime',str(t/'out/replay')],['--recovered-native-evidence',str(t/'rec')]):
                done=subprocess.run([sys.executable,str(w.__file__),*base,*extra],capture_output=True,text=True)
                self.assertNotEqual(done.returncode,0);self.assertFalse((t/'out').exists())

    def test_source_player_rejects_unbound_media_before_creation(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);folder=root/'intro-combined';folder.mkdir();(root/'film').mkdir()
            movie=folder/'lesson-intro.mp4';movie.write_bytes(b'intro')
            body=root/'film/lesson-geometry.mp4';body.write_bytes(b'body')
            cover=folder/'cover.webp';cover.write_bytes(b'cover')
            binding={'status':'passed','leadFrames':72,'videoSha256':w.sha(movie),'geometrySha256':w.sha(body)}
            proof={'sourceVideoSha256':w.sha(movie),'frame':0,'coverSha256':w.sha(cover)}
            for change in ('lead','intro','geometry','cover','frame'):
                b=dict(binding);p=dict(proof)
                if change=='lead':b['leadFrames']=73
                if change=='intro':b['videoSha256']='a'*64
                if change=='geometry':b['geometrySha256']='b'*64
                if change=='cover':p['coverSha256']='c'*64
                if change=='frame':p['frame']=1
                (folder/'intro-binding.json').write_text(json.dumps(b))
                (folder/'cover.webp.json').write_text(json.dumps(p))
                with self.subTest(change=change),self.assertRaisesRegex(ValueError,'media binding mismatch'):
                    w.build_bound_player(root,root/'course.json',root/'lesson.mp4','test')
                self.assertFalse((root/'player').exists())

    @unittest.skipUnless(os.environ.get('BAMS_N24_WRAPPER_FIXTURE'),'retained actual N24 render required')
    def test_actual_stage_arguments_and_runtime_binding(self):
        import shutil
        fixture=Path(os.environ['BAMS_N24_WRAPPER_FIXTURE'])
        archive=Path(os.environ['BAMS_N24_ARCHIVE'])
        old=Path(os.environ['BAMS_N24_OLD_RUNTIME']);current=Path(os.environ['BAMS_N24_CURRENT_RUNTIME'])
        v8=Path(os.environ['BAMS_N24_V8'])
        calls=[]
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'out';argv=['preview','--archive',str(archive),'--runtime',str(current),'--replay-runtime',str(old),
                '--v8-file',str(v8),'--out',str(out),'--camera-profile','archive-camera-report',
                '--archive-camera-report',str(fixture/'original-native-report.json'),'--intro']
            def record(cmd,**kwargs):
                cmd=list(map(str,cmd));calls.append(cmd);entry=Path(cmd[1]).name
                if entry=='replay.mjs':kwargs['stdout'].write((fixture/'replay.json').read_bytes())
                for name,files in {'capture.mjs':['native/capture.json'],'archive_prefix_plan.py':['plan.json'],
                    'arachne_transaction_visual.mjs':['film/presentation-report.json'],
                    'attach_procedural_intro.py':['intro-combined/intro-binding.json']}.items():
                    if name==entry:
                        for file in files:
                            p=out/file;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(fixture/file,p)
            with patch.object(sys,'argv',argv),patch.object(w.subprocess,'run',side_effect=record):w.main()
            self.assertEqual(calls[0][0],str(old/'runtime/node/bin/node'));self.assertEqual(calls[0][2],str(old))
            self.assertEqual(calls[1][2],str(current));self.assertEqual(calls[1][4:],[ 'archive-camera-report',str(fixture/'original-native-report.json'),str(archive)])
            self.assertEqual(len(calls),9)
            b=json.loads((out/'runtime-binding.json').read_bytes())
            self.assertNotEqual(b['replayRuntime']['sourceCommit'],b['renderRuntime']['sourceCommit'])
            self.assertEqual(b['sourceArchiveSha256'],w.sha(archive));self.assertEqual(b['nativeReportSha256'],w.sha(fixture/'native/capture.json'))
            self.assertEqual(b['introBindingSha256'],w.sha(fixture/'intro-combined/intro-binding.json'))

if __name__=='__main__':unittest.main()
