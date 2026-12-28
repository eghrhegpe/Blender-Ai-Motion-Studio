#!/usr/bin/env python3
"""Opt-in local experiment; source ARCD only, not a public release producer."""
import argparse,hashlib,json,os,platform,subprocess,sys,zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import arachne_runtime

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def resolve_descriptor(runtime,descriptor_file,system=None):
    """Consume the existing pinned official installer descriptor, never guess Windows paths.

    The Windows package does not ship Node. Re-resolve the descriptor with
    arachne_runtime (including native Node/CLI version probes) and require its
    official package hashes. The descriptor supplies paths, not proof of a
    replay: exact archive and prefix equality still gate the output.
    """
    system=platform.system() if system is None else system
    if descriptor_file is None:
        if system=='Windows':
            raise ValueError('Windows requires --runtime-descriptor from arachne_runtime.py --install')
        return None
    desc=json.loads(Path(descriptor_file).read_bytes())
    if not isinstance(desc,dict) or not isinstance(desc.get('node'),str):
        raise ValueError('invalid official runtime descriptor')
    actual=arachne_runtime.resolve_runtime(runtime,desc['node'] if desc.get('nodeSource')=='external' else None)
    if Path(actual['resources']).resolve()!=runtime or any(desc.get(k)!=v for k,v in actual.items()):
        raise ValueError('descriptor paths/platform/commit differ from verified runtime')
    if system=='Windows' and (desc.get('archiveSha256')!=arachne_runtime.WINDOWS_SHA256 or desc.get('manifestSha256')!=arachne_runtime.MANIFEST_SHA256):
        raise ValueError('Windows requires pinned official package and manifest hashes')
    return desc


def runtime_binding(runtime,kind,descriptor=None):
    metadata=runtime/'build-info.json';build=json.loads(metadata.read_bytes())
    if build['version']!='0.4.0' or build['sourceDirty'] is not False:
        raise ValueError('clean official native 0.4.0 required')
    console=runtime/'workspace/workbench/console'
    files=[runtime/'runtime/node/bin/node'] if descriptor is None else [Path(descriptor['node']),Path(descriptor['cli']),Path(descriptor['browser'])]
    files += [console/'hard-surface.mjs',console/'mesh-glb.mjs'] if kind=='replay' else [console/'render-browser.mjs',console/'public/viewport3d.mjs']
    binding={'sourceCommit':build['sourceCommit'],'buildInfoSha256':sha(metadata),
            'files':{f.relative_to(runtime).as_posix() if f.is_relative_to(runtime) else 'external-node':sha(f) for f in files}}
    if descriptor is not None:
        if descriptor['sourceCommit']!=build['sourceCommit']:
            raise ValueError('runtime descriptor source commit changed')
        binding.update({k:descriptor[k] for k in ('platform','nodeSource','nodeVersion','archiveSha256','manifestSha256') if k in descriptor})
    return binding



def build_bound_player(out,source_course,source_film,title):
    """Finish a source-clock preview with the existing three-cut offline player."""
    sys.path.insert(0,str(ROOT))
    from tools.build_procedural_player import build_player
    out=Path(out);source_course=Path(source_course)
    folder=out/'intro-combined';movie=folder/'lesson-intro.mp4'
    body=out/'film/lesson-geometry.mp4';cover=folder/'cover.webp'
    binding=json.loads((folder/'intro-binding.json').read_bytes())
    provenance=json.loads(cover.with_suffix('.webp.json').read_bytes())
    def meta(path):return {'sha256':sha(path),'size':path.stat().st_size}
    if (binding.get('status')!='passed' or binding.get('leadFrames')!=72
        or binding.get('videoSha256')!=sha(movie) or binding.get('geometrySha256')!=sha(body)
        or provenance.get('sourceVideoSha256')!=sha(movie) or provenance.get('frame')!=0
        or provenance.get('coverSha256')!=sha(cover)):
        raise ValueError('source preview player media binding mismatch')
    catalog=source_course.parent/'catalog-entry.json'
    info=json.loads(catalog.read_bytes()) if catalog.is_file() else {}
    report=build_player(source_course,out/'player',media_path=source_film,geometry_path=body,
        poster_path=cover,poster_binding=meta(cover),intro_path=movie,
        intro_binding={**meta(movie),'source_sha256':binding['geometrySha256']},
        intro_frames=binding['leadFrames'],display_title=title,display_subtitle=info.get('subtitle'))
    if not report['geometry_metrics_verified'] or not report['intro']['metricsVerified']:
        raise ValueError('source preview player media metrics not verified')
    report['output']='player' # relative deliverable, not an environment path
    report['indexSha256']=sha(out/'player/index.html')
    report['introBindingSha256']=sha(folder/'intro-binding.json')
    report['coverProvenanceSha256']=sha(cover.with_suffix('.webp.json'))
    (out/'player-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('archive','runtime','v8-file','out'):p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--runtime-descriptor',type=Path,help='same external runtime descriptor from arachne_runtime.py (required on Windows)');p.add_argument('--replay-runtime-descriptor',type=Path,help='descriptor for a distinct replay runtime');p.add_argument('--title',default='海风·双槽卡包');p.add_argument('--camera-profile',choices=['cardcase','fitted-oblique','fitted-low-oblique','source-camera','archive-camera-report'],default='cardcase');p.add_argument('--intro',action='store_true',help='optional separate verified 3-second opening and exact frame cover');p.add_argument('--reference-archive',type=Path,help='explicit completed ARCD to accelerate only an exact stored prefix');p.add_argument('--source-course',type=Path);p.add_argument('--source-film',type=Path);p.add_argument('--replay-runtime',type=Path,help='exact historical official resources for archive replay only');p.add_argument('--archive-camera-report',type=Path,help='original native camera report bound to this exact archive and all prefixes');p.add_argument('--recovered-native-evidence',type=Path,help='explicit validated recovery evidence directory; never rewrites historical source sidecars');a=p.parse_args()
    archive,runtime,v8,out=(x.resolve() for x in (a.archive,a.runtime,a.v8_file,a.out))
    recovery=a.recovered_native_evidence.resolve() if a.recovered_native_evidence else None
    reference=a.reference_archive.resolve() if a.reference_archive else None
    replay_runtime=a.replay_runtime.resolve() if a.replay_runtime else runtime
    camera_report=a.archive_camera_report.resolve() if a.archive_camera_report else None
    descriptor_file=a.runtime_descriptor.resolve() if a.runtime_descriptor else None
    if a.replay_runtime_descriptor and not a.replay_runtime:
        raise ValueError('replay runtime descriptor needs explicit replay runtime')
    replay_descriptor_file=a.replay_runtime_descriptor.resolve() if a.replay_runtime_descriptor else descriptor_file if replay_runtime==runtime else None
    if (a.camera_profile=='archive-camera-report') != bool(camera_report):raise ValueError('archive-camera-report profile requires exactly one explicit camera report')
    if camera_report and a.source_course:raise ValueError('original archive camera report and procedural source course are distinct')
    if bool(a.source_course)!=bool(a.source_film) or (a.source_course and reference):raise ValueError('source timing and reference pacing are distinct')
    if a.camera_profile=='source-camera' and not a.source_course:raise ValueError('source-camera needs a checked source course')
    if recovery and (a.camera_profile!='source-camera' or not a.source_course or not a.source_film):
        raise ValueError('historical recovery requires source-camera and original course/movie')
    recovery_sha=None
    if recovery:
        from recover_native_source import recover_evidence
        recovered,_,recovery_sha=recover_evidence(a.source_course.resolve(),recovery)
        if sha(archive)!=recovered['archiveSha256']:raise ValueError('recovered source archive differs')
    source_args=['--source-course',str(a.source_course.resolve()),'--source-film',str(a.source_film.resolve())] if a.source_course else []
    recovery_args=['--recovered-native-evidence',str(recovery)] if recovery else []
    source_args+=recovery_args
    if out.exists() or any(out==p or out.is_relative_to(p) or p.is_relative_to(out) for p in (archive,runtime,replay_runtime,v8,*([descriptor_file] if descriptor_file else []),*([replay_descriptor_file] if replay_descriptor_file else []),*([camera_report] if camera_report else []),*([recovery] if recovery else []),*([reference] if reference else []),*([a.source_course.resolve().parent,a.source_film.resolve()] if a.source_course else []))):
        raise ValueError('output must be fresh and separate from inputs')
    desc=resolve_descriptor(runtime,descriptor_file)
    replay_desc=desc if replay_descriptor_file==descriptor_file and replay_runtime==runtime else resolve_descriptor(replay_runtime,replay_descriptor_file)
    descriptor_before=sha(descriptor_file) if descriptor_file else None
    replay_descriptor_before=sha(replay_descriptor_file) if replay_descriptor_file else None
    before=sha(archive);replay_binding=runtime_binding(replay_runtime,'replay',replay_desc);render_binding=runtime_binding(runtime,'render',desc)
    camera_before=sha(camera_report) if camera_report else None
    reference_before=hashlib.sha256(reference.read_bytes()).hexdigest() if reference else None
    node=Path(desc['node']) if desc else runtime/'runtime/node/bin/node';replay_node=Path(replay_desc['node']) if replay_desc else replay_runtime/'runtime/node/bin/node';out.mkdir(parents=True)
    descriptor_args=['--runtime-descriptor',str(descriptor_file)] if descriptor_file else []
    host_node=node if desc and platform.system()=='Windows' else 'node'
    child_env={**os.environ,'BAMS_ARCHIVE_PYTHON':sys.executable,'BAMS_ARCHIVE_NODE':str(host_node)}
    def call(cmd,**kwargs):return subprocess.run(cmd,env=child_env,**kwargs)
    with zipfile.ZipFile(archive) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError('invalid ARCD')
        (out/'final.glb').write_bytes(z.read('registration/model.glb'))
    with (out/'replay.json').open('xb') as f:call([replay_node,HERE/'replay.mjs',replay_runtime,out/'final.glb',out/'states'],stdout=f,check=True)
    camera_args=([a.source_course.resolve()] if a.camera_profile=='source-camera' else [camera_report,archive] if camera_report else [])
    call([node,HERE/'capture.mjs',runtime,out,a.camera_profile,*camera_args,*recovery_args,*descriptor_args],check=True)
    call([sys.executable,HERE/'archive_prefix_plan.py',archive,out,a.title,out/'plan.json',*(['--reference-archive',reference] if reference else []),*source_args],check=True)
    call([host_node,ROOT/'scripts/arachne_transaction_visual.mjs','--plan',out/'plan.json','--v8-file',v8,'--archive',archive,'--replay-report',out/'replay.json','--native-report',out/'native/capture.json','--out',out/'film',*(['--reference-archive',reference] if reference else []),*source_args],check=True)
    if a.intro:
        capture,lead,combined=out/'hero-native',out/'hero-intro',out/'intro-combined'
        call([node,ROOT/'scripts/arachne_native_intro_capture.mjs','--runtime',runtime,'--glb',out/'final.glb','--archive',archive,'--native-report',out/'native/capture.json','--archive-prefix-plan',out/'plan.json','--replay-report',out/'replay.json','--out',capture,*descriptor_args],check=True)
        call([sys.executable,ROOT/'scripts/arachne_native_intro_compose.py','--capture',capture,'--v8',v8,'--archive-plan',out/'plan.json','--out',lead],check=True)
        proof=json.loads((out/'film/presentation-report.json').read_bytes())
        call([sys.executable,ROOT/'scripts/attach_procedural_intro.py','--intro',lead/'intro.mp4','--geometry',out/'film/lesson-geometry.mp4','--out',combined,'--fps','24','--lead-frames','72','--geometry-frames',str(proof['frames']),'--geometry-sha256',proof['videoSha256']],check=True)
        merged=json.loads((combined/'intro-binding.json').read_bytes());movie=combined/'lesson-intro.mp4';cover=combined/'cover.webp'
        # Local preview provenance only, no registry/tag or independent source.
        args=[sys.executable,ROOT/'tools/make_course_cover.py','--film',movie,'--course',a.source_course.stem if a.source_course else 'archive-preview','--release','local-preview','--source-video-sha256',merged['videoSha256'],'--frame','0','--out',cover]
        call(args,check=True);call(args+['--check'],check=True)
        if a.source_course:build_bound_player(out,a.source_course.resolve(),a.source_film.resolve(),a.title)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=before:raise ValueError('source archive changed')
    if recovery and recover_evidence(a.source_course.resolve(),recovery)[2]!=recovery_sha:raise ValueError('historical recovery manifest changed during production')
    if reference and sha(reference)!=reference_before:raise ValueError('reference archive changed')
    if camera_report and sha(camera_report)!=camera_before:raise ValueError('camera report changed')
    if (descriptor_file and sha(descriptor_file)!=descriptor_before) or (replay_descriptor_file and sha(replay_descriptor_file)!=replay_descriptor_before):
        raise ValueError('runtime descriptor changed during production')
    if runtime_binding(replay_runtime,'replay',replay_desc)!=replay_binding or runtime_binding(runtime,'render',desc)!=render_binding:
        raise ValueError('runtime changed during production')
    capture_receipt=json.loads((out/'native/capture.json').read_bytes())
    if capture_receipt['runtime']['sourceCommit']!=render_binding['sourceCommit']:raise ValueError('render runtime receipt mismatch')
    binding={'schema':'bams-archive-preview-runtime-binding-v1','status':'passed','sourceArchiveSha256':before,
             'sourceGLBSha256':sha(out/'final.glb'),'replayRuntime':replay_binding,'renderRuntime':render_binding,
             'replayReportSha256':sha(out/'replay.json'),'nativeReportSha256':sha(out/'native/capture.json'),
             'planSha256':sha(out/'plan.json'),'presentationReportSha256':sha(out/'film/presentation-report.json'),
             'sourceCameraReportSha256':camera_before}
    if recovery_sha:binding['historicalRecoveryManifestSha256']=recovery_sha
    if a.intro:binding['introBindingSha256']=sha(out/'intro-combined/intro-binding.json')
    if a.intro and a.source_course:binding['playerReportSha256']=sha(out/'player-report.json')
    (out/'runtime-binding.json').write_text(json.dumps(binding,indent=2)+'\n',encoding='utf-8')
    print('source ARCD unchanged',before)
if __name__=='__main__':main()
