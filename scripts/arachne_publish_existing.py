#!/usr/bin/env python3
"""Validate an already-completed full Arachne V8 workflow artifact for publication.
No renderer, writes to the repository, or GitHub mutations occur in this helper.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

from arachne_v8_bundle import check_sums, video_probe, source as derived_source, retained_chapter_index, thumbnail_args, verify_glass_frame
from arachne_timing_projection import FPS, FIXED_MERGED, DIRECTED_MERGED, from_manifest, MAX_EVIDENCE_BYTES
from arachne_publish_media import directed_material_annex, verify_material_annex_pixels, ANNEX_KIND, DIRECTOR_DIGEST_FIELDS

WORKFLOW_PATH = '.github/workflows/arachne-full-release.yml'
V8_BLOB = '590ad52aaef95db5e66cc5150ce9d190803174a6'
REPO = 'eghrhegpe/Blender-Ai-Motion-Studio'
MAX_ZIP = 2_000_000_000
PRODUCTION_PROOF = 'production-proof.json'
PRODUCTION_SCHEMA = 'arachne-directed-production-v1'
DIRECTED_INTRO_FILES = {'body-manifest.json','chapter-index.json','intro-report.json',
                        'intro-capture-report.json','cover-frame0.png',PRODUCTION_PROOF}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def save(p, d):
    Path(p).write_text(json.dumps(d, ensure_ascii=False, indent=2)+'\n',encoding='utf-8')


def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def digest(value, size=64):
    return isinstance(value,str) and bool(re.fullmatch(f'[0-9a-f]{{{size}}}',value))


def scene_id(value):
    require(isinstance(value,str) and re.fullmatch('[a-z0-9][a-z0-9-]{0,31}',value) and value!='all','unsafe catalog scene ID')
    return value


def resolve_run(repo, run_id, scene, layout, workflow, run, artifact_pages):
    scene=scene_id(scene)
    require(repo==REPO and isinstance(run_id,int) and run_id>0,'unexpected repository/run ID')
    require(layout in ('landscape','portrait'),'unsupported orientation')
    require(run['id']==run_id and run['status']=='completed' and run['conclusion']=='success','run is not completed successfully')
    require(run['event']=='workflow_dispatch' and run['head_branch']=='master','source must be a manual master run')
    require(workflow['path']==WORKFLOW_PATH and run['workflow_id']==workflow['id'] and run['path']==WORKFLOW_PATH,'run belongs to another workflow')
    require(run['repository']['full_name'].lower()==repo.lower() and run['head_repository']['full_name'].lower()==repo.lower(),'source run from another repository/fork')
    commit=run['head_sha'];require(digest(commit,40),'invalid source commit')
    exp=f'arachne-v8-{scene}-full-{layout}'
    matches=[a for page in artifact_pages for a in page['artifacts'] if a['name']==exp]
    require(len(matches)==1,'exact full artifact missing/duplicated (smoke artifacts are not eligible)')
    asset=matches[0];require(not asset['expired'] and asset['size_in_bytes']>0 and asset['size_in_bytes']<=MAX_ZIP,'artifact expired or unsupported size')
    require(asset['workflow_run']['id']==run_id and asset['workflow_run']['head_sha']==commit and asset['workflow_run']['repository_id']==run['repository']['id'] and asset['workflow_run']['head_repository_id']==run['head_repository']['id'],'artifact is not bound to selected run/commit/repo')
    d=asset['digest'];require(isinstance(d,str) and d.startswith('sha256:') and digest(d[7:]),'GitHub artifact SHA256 unavailable')
    require(isinstance(asset['id'],int) and asset['id']>0,'invalid artifact ID')
    return {'scene':scene,'format':layout,'runId':run_id,'sourceCommit':commit,'workflowId':workflow['id'],'repository':repo,'artifactId':asset['id'],'artifactName':exp,'artifactDigest':d,'artifactBytes':asset['size_in_bytes'],'tag':f'arachne-full-v8-{scene}-{layout}-{commit}'}


def safe_extract(archive,out,receipt):
    require(archive.stat().st_size==receipt['artifactBytes'] and 'sha256:'+sha(archive)==receipt['artifactDigest'],'download ZIP digest/length differs from GitHub artifact metadata')
    out.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(archive) as z:
        entries=z.infolist()
        require(0<len(entries)<=1000 and sum(i.file_size for i in entries)<=MAX_ZIP,'unsupported archive size/member count')
        names=set()
        for i in entries:
            name=i.filename
            require(not i.is_dir() and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,150}',name) and name not in names and not (i.external_attr>>16 & 0o170000)==0o120000,'invalid/duplicate ZIP member')
            names.add(name)
        for i in entries:
            with z.open(i) as src,(out/i.filename).open('xb') as dst:
                shutil.copyfileobj(src,dst)
    check_sums(out)


def verify_bundle(bundle,derived,receipt):
    check_sums(bundle)
    require(all((bundle/name).is_file() and 0<(bundle/name).stat().st_size<=MAX_EVIDENCE_BYTES
                for name in ('frame-manifest.json','steps.json')),
            'published navigation evidence exceeds shared staging limit')
    data,proof=load(derived/'steps.json'),load(derived/'proof.json')
    require(proof['scene']==receipt['scene'] and proof['allOriginalNodeMappingsVerified'] is True,'unverified derived source')
    require((bundle/'steps.json').read_bytes()==(derived/'steps.json').read_bytes() and (bundle/'source-proof.json').read_bytes()==(derived/'proof.json').read_bytes(),'artifact source proof/recipe differs from source commit')
    source={'stepsSha256':sha(derived/'steps.json'),'glbSha256':sha(derived/'model.glb'),'archiveSha256':proof['catalogInputs']['scene.arcd']['sha256'],'v8GitBlob':V8_BLOB}
    # The source commit's verified recipe depends on its tutorial as well as source and archive.
    tutorial=proof['catalogInputs'].get('tutorial.zip')
    require(isinstance(tutorial,dict) and digest(tutorial.get('sha256')),'missing or invalid tutorial archive digest')
    require(source['stepsSha256']==proof['stepsSha256'] and source['glbSha256']==proof['glbSha256'],'source bytes/proof mismatch')
    manifest=load(bundle/'frame-manifest.json');steps=data['steps'];annex=data.get('glassAnnex');total=len(steps)+int(bool(annex))
    require(len(steps)==proof['parts'] and total>0,'empty or truncated source recipe')
    require(manifest['schema'] in (FIXED_MERGED,DIRECTED_MERGED) and manifest['mode']=='full' and manifest['complete'] is True and manifest['scene']==receipt['scene'] and manifest['layout']==receipt['format'],'not the requested complete native V8 lesson')
    require(manifest['source']==source and manifest['totalSteps']==manifest['renderedSteps']==total,'manifest source or total step mismatch')
    w,h=(1280,720) if receipt['format']=='landscape' else (720,1280)
    timing=from_manifest((derived/'steps.json').read_bytes(),manifest)
    require(timing['complete'] and timing['sourceStart']==1 and timing['sourceEnd']==total,'incomplete source timing')
    encoded=timing['encodedFrameCount'];directed=manifest['schema']==DIRECTED_MERGED
    require((manifest['width'],manifest['height'],manifest['fps'])==(w,h,FPS),'manifest format mismatch')
    require(manifest['mergedDecodedSampleParity'] is True and
            (manifest.get('decodedFramesCompared')==encoded if directed else manifest.get('sampledFramesPerState')==2),
            'missing verified decoded source ordering')
    # A proof-only bundle is never a publication, even when its media preflight
    # passes. A formal native title prefix additionally needs a run-bound
    # production receipt and the independently regenerated source chapter clock.
    production = None
    intro_frames = timing['introFrameCount']
    annex_frame = directed_material_annex(data, manifest, timing) if directed else None
    if directed:
        require(manifest.get('publicReleaseEligible') is True, 'directed proof-only artifact cannot be published without explicit production proof')
        if intro_frames:
            production = verify_directed_production(bundle, derived, receipt, manifest)
        else:
            # Preserve the original body-only publication contract. An unrelated
            # or claimed title receipt cannot be accepted as a body-only release.
            require(not (bundle/PRODUCTION_PROOF).exists(), 'body-only bundle cannot claim native intro production')
            require(annex_frame is None, 'fixed material annex requires formal native intro production proof')
    frames=manifest['frames']
    if not directed:require(len({f['sha256'] for f in frames})==total,'duplicate image digests')
    first={}
    for f in frames:
        i=f['step'];first.setdefault(i,f)
        require(digest(f['sha256']) and digest(f['nativeCaptureSha256']) and
                (re.fullmatch(r'frames/[0-9]{6}\.png',f['file']) is not None if directed else f['file']==f'frames/{i:06d}.png'),
                'unverified frame evidence')
        step=steps[i-1] if i<=len(steps) else None
        params=step['params'] if step is not None else {}
        gui=step.get('gui',{}) if step is not None else {}
        menu=gui.get('menu')
        if menu is None and step is not None:menu=step.get('teaching',{}).get('gui',{}).get('menu')
        candidate=step is not None and isinstance(menu,list) and not params.get('bevel') and not params.get('radius') and gui.get('status')!='unsupported'
        require(f['totalParts']==len(steps) and f['visible']==min(i,len(steps)) and f['node']==(step['node'] if step is not None else None) and f['name']==(step['name'] if step is not None else '玻璃透射材质导入') and f['glassApplied'] is (i>len(steps)) and f.get('hasHistoricalKeys') is False and f['guiCandidate'] is bool(candidate),'native state/GUI candidate claim mismatch')
        if annex:verify_glass_frame(data,f)
        else:require(f['glassObjects']==0 and f.get('glassMaterial') is None,'unexpected glass state')
    next_step=1; shard_encoded=0
    for shard in manifest['shards']:
        r=shard['range'];require(r['start']==next_step and r['start']<=r['end']<=total and digest(shard['manifestSHA256']) and digest(shard['videoSHA256']),'shard range/provenance mismatch')
        if directed:
            count=shard.get('decodedFramesCompared')
            require(type(count) is int and count>0 and
                    (shard.get('kind')==ANNEX_KIND or all(digest(shard.get(k)) for k in DIRECTOR_DIGEST_FIELDS)),
                    'missing directed shard verification lineage')
            slice_count=timing['steps'][r['end']-1]['endFrame']-timing['steps'][r['start']-1]['startFrame']
            require(count==slice_count,'directed shard encoded range mismatch')
            shard_encoded+=count
        next_step=r['end']+1
    require(next_step==total+1 and (not directed or shard_encoded==encoded-intro_frames),'incomplete shard coverage')
    samples=manifest['samples'];seen=set()
    for item in samples:
        n=item['step'];name=f'sample-{n:06d}.png'
        require(1<=n<=total and n not in seen and item['file']==name and item['sha256']==first[n]['sha256']==sha(bundle/name) and (not directed or (item.get('startFrame'),item.get('endFrame'))==(first[n]['startFrame'],first[n]['endFrame'])),'sample image mismatch')
        seen.add(n)
    require(1 in seen and total in seen,'missing opening/final sample evidence')
    expected=f'{receipt["scene"]}-full-{receipt["format"]}.mp4';video=manifest['video'];path=bundle/expected
    require(video['file']==expected and video['bytes']==path.stat().st_size and video['sha256']==sha(path),'full video mismatch')
    allowed={'steps.json','source-proof.json','frame-manifest.json','SHA256SUMS',expected}|{f'sample-{i:06d}.png' for i in seen}
    if production is not None:
        allowed |= DIRECTED_INTRO_FILES
    require({p.name for p in bundle.iterdir()}==allowed,'unexpected publication assets')
    video_probe(path,encoded,w,h);duration=encoded/FPS
    row={**receipt,'complete':True,'video':video,'totalSteps':total,'renderedSteps':total,'fps':FPS,'width':w,'height':h,'durationSeconds':duration,'timingSchema':manifest['schema'],'encodedFrameCount':encoded,'sourceZipSha256':proof['catalogInputs']['source.zip']['sha256'],'sourceArchiveSha256':source['archiveSha256'],'sourceTutorialZipSha256':tutorial['sha256'],'manifestSHA256':sha(bundle/'frame-manifest.json'),'checksumManifestSHA256':sha(bundle/'SHA256SUMS')}
    if production is not None:
        cover=bundle/'cover-frame0.png'
        row.update(introFrameCount=intro_frames,bodyFrameCount=encoded-intro_frames,
                   productionProofSHA256=sha(bundle/PRODUCTION_PROOF),
                   cover=dict(file=cover.name,sha256=production['coverSha256'],bytes=cover.stat().st_size,
                              frame=0,width=w,height=h))
    return row



def decoded_intro_body(video,w,h,lead,count):
    """One independent streaming decode: prefix, body and joined digest."""
    argv,tw,th=thumbnail_args(video,w,h,True)
    joined=hashlib.sha256(); segments=[];size=tw*th*3
    with subprocess.Popen(argv,stdout=subprocess.PIPE) as proc:
        for n in (lead,count):
            remaining=n*size; local=hashlib.sha256()
            while remaining:
                data=proc.stdout.read(min(remaining,size*64))
                require(data,'truncated decoded intro/body sequence')
                remaining-=len(data);local.update(data);joined.update(data)
            segments.append(local.hexdigest())
        require(not proc.stdout.read(1) and proc.wait()==0,'unexpected decoded intro/body extent')
    return (*segments,joined.hexdigest())


def preflight_directed_intro(bundle,derived,*,production=False):
    """Independent read-only media/retained-proof check; NEVER publication.

    The default and CLI accept only proof-only artifacts. The production gate
    may independently repeat the same checks on the final joined manifest
    after the official producer sets its eligibility flag; the retained body
    remains proof-only. This function's report never grants publish authority.
    """
    check_sums(bundle)
    required=('steps.json','source-proof.json','frame-manifest.json','body-manifest.json',
              'chapter-index.json','intro-report.json','intro-capture-report.json')
    require(all((bundle/n).is_file() and 0<(bundle/n).stat().st_size<=MAX_EVIDENCE_BYTES
                for n in required),'missing/oversized retained full-proof evidence')
    data,proof,total,digests=derived_source(derived)
    require(proof.get('schema')=='arachne-full-derived-v1' and data.get('scene')==proof.get('scene') and
            proof.get('allOriginalNodeMappingsVerified') is True and
            proof.get('allNonDerivedNumericPBRVerified') is True and
            proof.get('individualHistoricalFramesAvailable') is False and
            isinstance(data.get('renderCamera'),dict),'unverified registered derived source')
    sb=(derived/'steps.json').read_bytes();pb=(derived/'proof.json').read_bytes()
    require((bundle/'steps.json').read_bytes()==sb and (bundle/'source-proof.json').read_bytes()==pb,
            'derived source bytes differ from retained proof')
    m=load(bundle/'frame-manifest.json');body=load(bundle/'body-manifest.json')
    mt,bt=from_manifest(sb,m),from_manifest(sb,body)
    lead=mt['introFrameCount'];count=bt['encodedFrameCount']
    if production:
        # Recomputed from the exact official source commit, not merely copied
        # out of the downloaded archive. retained_chapter_index compares bytes.
        local=derived/'chapter-plans'/'chapter-index.json'
        require(local.is_file() and not local.is_symlink(), 'missing independently regenerated source chapter index')
    for x,t,eligible in ((m,mt,production),(body,bt,False)):
        require(x.get('schema')==DIRECTED_MERGED and x.get('mode')=='full' and t['complete'] and
                x.get('publicReleaseEligible') is eligible and x.get('scene')==proof['scene'] and
                x.get('source')==digests and x.get('layout')=='landscape' and
                (x.get('width'),x.get('height'),x.get('fps'))==(1280,720,FPS) and
                t['sourceStart']==1 and t['sourceEnd']==total and
                x.get('encodingPolicy')=='proof-cfr-no-b-v1' and
                x.get('mergedDecodedSampleParity') is True and
                x.get('decodedFramesCompared')==t['encodedFrameCount'],
                'requires complete production landscape director bundle with retained proof-only body' if production
                else 'requires complete proof-only landscape director bundle')
    require(lead==72 and bt['introFrameCount']==0 and mt['encodedFrameCount']==lead+count and
            m.get('outroFrameCount',0)==body.get('outroFrameCount',0)==0,
            'intro/body exact extent mismatch')
    require(retained_chapter_index(derived,bundle,body,bt,digests)==bundle/'chapter-index.json',
            'complete verified chapter index required')
    require(m.get('presentationClock')==body.get('presentationClock') and m.get('shards')==body.get('shards'),
            'body chapter clock/shard lineage changed')
    def shifted(rows):
        return [dict(x,startFrame=x['startFrame']+lead,endFrame=x['endFrame']+lead) for x in rows]
    require(m['frames']==shifted(body['frames']) and m['samples']==shifted(body['samples']),
            'body capture/sample timing or identity changed')
    first={};seen=set()
    for f in body['frames']:first.setdefault(f['step'],f)
    for sample in body['samples']:
        n=sample['step'];name=f'sample-{n:06d}.png';f=first[n]
        require(n not in seen and sample['file']==name and sample['sha256']==sha(bundle/name)==f['sha256'] and
                (sample['startFrame'],sample['endFrame'])==(f['startFrame'],f['endFrame']),'body sample evidence mismatch')
        seen.add(n)
    require(1 in seen and total in seen,'missing opening/final body sample')
    ip=m.get('introProof') or {};hero=load(bundle/'intro-report.json');capture=load(bundle/'intro-capture-report.json')
    require(ip.get('bodyManifestSha256')==sha(bundle/'body-manifest.json') and
            ip.get('bodyVideoSha256')==body['video']['sha256'] and
            ip.get('introReportSha256')==sha(bundle/'intro-report.json') and
            ip.get('captureReportSha256')==sha(bundle/'intro-capture-report.json')==hero.get('captureReportSha256'),
            'intro/retained receipt hash mismatch')
    source_fields=dict(sourceKind='registered-scene',registeredScene=proof['scene'],
                       sourceDerivedProofSha256=hashlib.sha256(pb).hexdigest(),
                       sourceStepsSha256=digests['stepsSha256'],sourceGLBSha256=digests['glbSha256'],
                       sourceArchiveSha256=digests['archiveSha256'])
    require(hero.get('schema')=='bams-arachne-hero-intro-v1' and
            capture.get('schema')=='bams-arachne-native-intro-capture-v1' and
            all(x.get('status')=='passed' and x.get('frames')==lead and x.get('fps')==FPS and x.get('seconds')==3
                and all(x.get(k)==v for k,v in source_fields.items()) for x in (hero,capture)) and
            capture.get('sourceCamera')==data['renderCamera'] and hero.get('v8GitBlob')==V8_BLOB and
            capture.get('registeredParts')==proof['parts'] and capture.get('registeredChapters')==proof['chapters'] and
            all(digest(capture.get(k)) and capture[k]==proof['nativeRenderMetadata'][p]
                for k,p in (('sourceEditableManifestSha256','editableManifestSha256'),
                            ('sourceRegistrationSha256','registrationSha256'))),
            'registered intro receipt source mismatch')
    # Reuse the native runtime's sole pin policy; this checks the retained
    # receipt's tuple, not the original host executable or capture bytes.
    pin_code="""import fs from 'node:fs'; const {registeredIntroRuntimeAllowed}=await import(process.argv[1]);
const r=JSON.parse(fs.readFileSync(0,'utf8')), build=r.nativeRuntime;
const windows=['windows-x64','win32-x64'].includes(build?.platform), pkg=r.nativePackage;
if(Object.hasOwn(r,'nativePackage')!==windows)process.exit(1);
if(!windows&&build?.platform!==undefined&&build.platform!=='linux-x64')process.exit(1);
if(windows&&(!pkg||Array.isArray(pkg)||typeof pkg!=='object'||
  Object.keys(pkg).sort().join(',')!=='archiveSha256,manifestSha256'))process.exit(1);
const descriptor=windows?{platform:'windows-x64',version:build.version,sourceCommit:build.sourceCommit,
  archiveSha256:pkg.archiveSha256,manifestSha256:pkg.manifestSha256}:null;
if(!registeredIntroRuntimeAllowed(build,r.nativeCliSha256,descriptor,windows?'win32':'linux'))process.exit(1);"""
    pin_module=Path(__file__).resolve().with_name('arachne_native_intro_runtime.mjs').as_uri()
    require(subprocess.run(['node','--input-type=module','-e',pin_code,pin_module],
                input=json.dumps(capture),text=True).returncode==0,'unapproved registered intro runtime receipt')
    geometry=capture.get('geometry') or {};inventory=geometry.get('before') or {}
    require(geometry.get('geometryUnchanged') is True and geometry.get('before')==geometry.get('after') and
            geometry==hero.get('geometryInvariant') and hero.get('distinctNativeCaptures')==lead and
            digest(inventory.get('sha256')) and type(inventory.get('meshes')) is int and
            inventory['meshes']>=proof['parts'] and
            inventory.get('triangles')==sum(s['teaching']['geometry']['triangles'] for s in data['steps']),
            'intro geometry receipt mismatch')
    rows=capture.get('rows');claimed=hero.get('proof')
    require(isinstance(rows,list) and isinstance(claimed,list) and len(rows)==len(claimed)==len(m['introFrames'])==lead,
            'missing native intro capture lineage')
    expected_frames=[];native=set()
    for i,(r,h) in enumerate(zip(rows,claimed)):
        hd=r.get('sha256');angle=r.get('angleDegrees')
        require(r.get('index')==h.get('index')==i and digest(hd) and hd==h.get('nativeCaptureSha256') and
                hd not in native and digest(h.get('compositeSha256')) and
                type(angle) in (int,float) and abs(angle-(-7.5+15*i/(lead-1)))<1e-6 and
                h.get('actualYawDegrees')==angle,'intro ordered capture receipt mismatch')
        native.add(hd)
        expected_frames.append(dict(file=f'intro-frames/{i+1:06d}.png',startFrame=i,endFrame=i+1,
                    nativeCaptureSha256=hd,sha256=h['compositeSha256']))
    require(m['introFrames']==expected_frames,'intro capture rows differ from retained receipt')
    require(hero.get('decodedParity',{}).get('samples')==lead and
            hero.get('decodedParity',{}).get('threshold')==8 and
            type(hero.get('decodedParity',{}).get('maxRGB8MAE')) in (int,float) and
            0<=hero['decodedParity']['maxRGB8MAE']<=8 and
            type(ip.get('maxRGB8MAE')) in (int,float) and 0<=ip['maxRGB8MAE']<=8,
            'intro decoded parity receipt mismatch')
    expected=f"{scene_id(proof['scene'])}-full-landscape.mp4";video=bundle/expected
    require(m['video']['file']==body['video']['file']==expected and
            m['video']['bytes']==video.stat().st_size and m['video']['sha256']==sha(video),'joined video SHA/size mismatch')
    probe=video_probe(video,lead+count,1280,720)
    require(probe['streams'][0].get('has_b_frames')==0,'joined proof must use no-B-frame encoding')
    prefix_hash,body_hash,joined_hash=decoded_intro_body(video,1280,720,lead,count)
    require(prefix_hash==ip.get('introDecodedSha256') and body_hash==ip.get('bodyDecodedSha256')==body.get('decodedThumbnailSHA256') and
            joined_hash==ip.get('joinedDecodedSha256')==m.get('decodedThumbnailSHA256'),'joined decoded sequence differs from retained proof')
    annex_frame = directed_material_annex(data, m, mt)
    annex_report = verify_material_annex_pixels(bundle, m, annex_frame) if annex_frame is not None else None
    cover=bundle/'cover-frame0.png'
    require(ip.get('coverFrame')==0 and ip.get('coverSha256')==sha(cover),'cover receipt mismatch')
    from PIL import Image
    with Image.open(cover) as im:
        require(im.format=='PNG' and im.size==(1280,720),'cover format/size mismatch')
        rgb=im.convert('RGB').tobytes()
    decoded=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(video),'-frames:v','1',
               '-f','rawvideo','-pix_fmt','rgb24','-'])
    require(decoded==rgb,'cover differs from actual decoded frame zero')
    report = dict(status='passed',scope='retained proof and joined media preflight only',publicReleaseEligible=False,
                scene=proof['scene'],source=digests,introFrames=lead,bodyFrames=count,encodedFrames=lead+count,
                decodedThumbnailSHA256=joined_hash,coverSha256=sha(cover),
                stillRequired=['native raw captures/composites and independent shard verification lineage',
                               'trusted production workflow, immutable artifact identity and existing publication gate'])
    if annex_report is not None:
        report['materialAnnexAllFrames'] = annex_report
    return report

def verify_directed_production(bundle,derived,receipt,manifest):
    """Require a successful official full-run receipt AND independent media preflight.

    GitHub's source run/artifact identity is resolved before extraction. The
    retained proof report is then bound to that run and source commit, exact
    final manifest and regenerated source geometry. A local preview cannot
    gain authority by editing a flag or adding a self-attested report.
    """
    file=bundle/PRODUCTION_PROOF
    require(file.is_file() and not file.is_symlink() and 0<file.stat().st_size<=MAX_EVIDENCE_BYTES,
            'directed intro publication requires independently verified native intro production receipt')
    proof=load(file)
    require(isinstance(proof,dict) and type(proof.get('runId')) is int and
            type(receipt.get('runId')) is int and receipt['runId']>0 and
            type(receipt.get('workflowId')) is int and receipt['workflowId']>0 and
            receipt.get('repository')==REPO and digest(receipt.get('sourceCommit'),40) and
            receipt.get('artifactName')==f"arachne-v8-{receipt['scene']}-full-{receipt['format']}" and
            receipt.get('tag')==f"arachne-full-v8-{receipt['scene']}-{receipt['format']}-{receipt['sourceCommit']}",
            'invalid official directed production run identity')
    expected=dict(schema=PRODUCTION_SCHEMA,status='passed',scene=receipt['scene'],layout=receipt['format'],
                  sourceCommit=receipt['sourceCommit'],runId=receipt['runId'],source=manifest['source'],
                  manifestSHA256=sha(bundle/'frame-manifest.json'))
    require(set(proof)==set(expected)|{'preflight'} and all(proof.get(k)==v for k,v in expected.items()),
            'directed production receipt differs from official run/manifest/source')
    checked=preflight_directed_intro(bundle,derived,production=True)
    require(json.dumps(proof['preflight'],sort_keys=True)==json.dumps(checked,sort_keys=True),
            'directed production preflight differs from independent verification')
    return checked


def require_absent_release(release_pages,tag):
    require(not any(r['tag_name']==tag for page in release_pages for r in page),'tag already has a draft or published release; no overwrite')


def publication_tag_plan(reply, exit_code, receipt, repo, master_commit):
    """Authorize only an absent same-workflow tag or an exact existing lightweight ref.

    The GitHub Actions token cannot create a historical ref whose workflow tree
    differs from current master. An owner-created ref is normal GitHub tag
    management; this helper never creates, moves or overwrites one.
    """
    source = receipt['sourceCommit']
    tag = receipt['tag']
    require(digest(source,40) and digest(master_commit,40),'invalid source or master commit')
    require(tag==f"arachne-full-v8-{scene_id(receipt['scene'])}-{receipt['format']}-{source}" and
            receipt['format'] in ('portrait','landscape'),'invalid publication tag identity')
    for commit in (source,master_commit):
        result=subprocess.run(['git','-C',str(repo),'rev-parse','--verify',commit+'^{commit}'],
                              capture_output=True,text=True)
        require(result.returncode==0 and result.stdout.strip()==commit,'source/master commit not available for workflow comparison')
    matches = list(re.finditer(r'^HTTP/[^ \r\n]+ ([0-9]{3})(?:[ \t][^\r\n]*)?\r?$',reply,re.M))
    require(len(matches)==1,'cannot confirm tag HTTP status; refusing publication')
    status = int(matches[0].group(1))
    if status==200 and exit_code==0:
        parts = re.split(r'\r?\n\r?\n',reply[matches[0].end():],maxsplit=1)
        require(len(parts)==2,'cannot read existing tag response')
        ref = json.loads(parts[1])
        require(isinstance(ref,dict) and ref.get('ref')=='refs/tags/'+tag and
                isinstance(ref.get('object'),dict) and
                ref['object'].get('type')=='commit' and ref['object'].get('sha')==source,
                'existing tag is not the exact lightweight source ref; no overwrite')
        return 'existing'
    require(status==404 and exit_code!=0,'cannot confirm absence of tag; refusing publication')
    diff=subprocess.run(['git','-C',str(repo),'diff','--quiet','--no-ext-diff',
                         source,master_commit,'--','.github/workflows/'],capture_output=True)
    require(diff.returncode in (0,1),'cannot compare historical and current workflow trees')
    require(diff.returncode==0,
            'historical workflow tree differs from current master: repository owner must create the exact lightweight source tag before publication; no Actions token escalation')
    return 'create'


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    q=sub.add_parser('resolve');q.add_argument('--repo',required=True);q.add_argument('--run-id',type=int,required=True);q.add_argument('--scene',required=True);q.add_argument('--format',required=True);q.add_argument('--workflow',type=Path,required=True);q.add_argument('--run',type=Path,required=True);q.add_argument('--artifacts',type=Path,required=True);q.add_argument('--out',type=Path,required=True)
    q=sub.add_parser('extract');q.add_argument('--archive',type=Path,required=True);q.add_argument('--receipt',type=Path,required=True);q.add_argument('--out',type=Path,required=True)
    q=sub.add_parser('verify');q.add_argument('--bundle',type=Path,required=True);q.add_argument('--derived',type=Path,required=True);q.add_argument('--receipt',type=Path,required=True);q.add_argument('--out',type=Path,required=True)
    q=sub.add_parser('preflight-directed-intro');q.add_argument('--bundle',type=Path,required=True);q.add_argument('--derived',type=Path,required=True)
    q=sub.add_parser('absent-release');q.add_argument('--releases',type=Path,required=True);q.add_argument('--receipt',type=Path,required=True)
    q=sub.add_parser('tag-plan');q.add_argument('--response',type=Path,required=True);q.add_argument('--exit-code',type=int,required=True);q.add_argument('--receipt',type=Path,required=True);q.add_argument('--repo',type=Path,required=True);q.add_argument('--master-commit',required=True)
    a=p.parse_args()
    if a.cmd=='resolve':save(a.out,resolve_run(a.repo,a.run_id,a.scene,a.format,load(a.workflow),load(a.run),load(a.artifacts)))
    elif a.cmd=='extract':safe_extract(a.archive,a.out,load(a.receipt))
    elif a.cmd=='verify':save(a.out,verify_bundle(a.bundle,a.derived,load(a.receipt)))
    elif a.cmd=='preflight-directed-intro':print(json.dumps(preflight_directed_intro(a.bundle,a.derived),ensure_ascii=False,indent=2))
    elif a.cmd=='tag-plan':print(publication_tag_plan(a.response.read_text(encoding='utf-8'),a.exit_code,load(a.receipt),a.repo,a.master_commit))
    else:require_absent_release(load(a.releases),load(a.receipt)['tag'])


if __name__=='__main__':main()
