# test-suite: unit
"""CLI parameter controls and orchestration check against retained real artifacts."""
import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'workbench'/'arachne-course'))
import run_cardcase_archive_preview as w

class Wrapper(unittest.TestCase):
    def test_bad_parameter_combinations_before_output(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);base=['--archive',str(t/'a.arcd'),'--runtime',str(t/'runtime'),
                            '--v8-file',str(t/'v8.mjs'),'--out',str(t/'out')]
            for extra in (['--camera-profile','archive-camera-report'],['--archive-camera-report',str(t/'report.json')],
                          ['--camera-profile','archive-camera-report','--archive-camera-report',str(t/'report.json'),
                           '--source-course',str(t/'c.json'),'--source-film',str(t/'film.mp4')],
                          ['--replay-runtime',str(t/'out/replay')]):
                done=subprocess.run([sys.executable,str(w.__file__),*base,*extra],capture_output=True,text=True)
                self.assertNotEqual(done.returncode,0);self.assertFalse((t/'out').exists())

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
