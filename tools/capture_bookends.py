"""Capture existing BAMS official hero/outro frames on their original timeline.

This helper adds no new renderer or title layout. It calls cut.hero over the
already-exported course and optionally fits complete 1440x810 frames into a
960x810 film using only source-border padding. It does not run Blender/export,
assemble a film, change course files or publish assets.
"""
import argparse
import hashlib
import importlib
import json
import pathlib
import sys

import numpy as np
from PIL import Image, ImageColor


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_hero(image, ink):
    """Keep the entire scaled original pixel rectangle; only pad the margins."""
    if image.size != (1440,810) or image.mode != 'RGB':
        raise ValueError('official hero source must be RGB 1440x810')
    core=np.asarray(image.resize((960,540),Image.Resampling.LANCZOS)).copy()
    a=np.empty((810,960,3),dtype=np.uint8)
    a[135:675]=core
    bg=np.asarray(ImageColor.getrgb(ink),dtype=float)
    u=np.arange(135,dtype=float)/135
    w=(u*u*(3-2*u))[:,None,None]
    wb=(135-np.arange(135,dtype=float))/135
    wb=(wb*wb*(3-2*wb))[:,None,None]
    a[:135]=np.rint((1-w)*bg+w*core[:1]).astype(np.uint8)
    a[675:]=np.rint((1-wb)*bg+wb*core[-1:]).astype(np.uint8)
    if not np.array_equal(a[135:675],core):raise AssertionError('hero core modified')
    return Image.fromarray(a),hashlib.sha256(core.tobytes()).hexdigest()


def source_frame(cut, n, *, outro_start):
    """Use exact source frame time, with no legacy operation-frame blend."""
    ending=n>=outro_start
    relative=(n-outro_start if ending else n)/cut.FPS
    return cut.hero(relative,ending=ending),relative,ending


def capture_bookends(course, output, expected, *, source_commit, export_proof, cut_module=None):
    """Capture both bookends, refusing timeline or source identity drift.

    expected is {'fps':30,'introEnd':60,'outroStart':1266,'totalFrames':1371}
    (end values exclusive). The wrapper should supply these from the same
    original movie timeline used for its operation segment.
    """
    course=pathlib.Path(course).resolve()
    output=pathlib.Path(output).resolve()
    export_proof=pathlib.Path(export_proof).resolve()
    proof=json.loads(export_proof.read_text())
    if proof['sourceCommit']!=source_commit:
        raise ValueError('export source commit mismatch')
    known_course=[v for k,v in proof['source'].items() if k.endswith('/'+course.name)]
    if known_course!=[sha(course)]:
        raise ValueError('course hash mismatch or ambiguous source')
    geometry=course.parent/'output'/course.stem
    def verify_geometry():
        items=proof['artifacts']
        if not {'mesh.json','topology.json','wire.json'}.issubset(items):
            raise ValueError('required export evidence missing')
        for name,digest in items.items():
            p=(geometry/name).resolve()
            if not p.is_relative_to(geometry.resolve()) or not p.is_file() or sha(p)!=(digest['sha256'] if isinstance(digest,dict) else digest):
                raise ValueError('export artifact changed '+name)
    verify_geometry()
    if cut_module is None:
        # The existing BAMS modules bind scene.src to first CLI argument.
        # A process may only import one course; callers with an already
        # imported cut can pass it explicitly, and identity is checked below.
        if pathlib.Path(sys.argv[1]).resolve()!=course:
            raise ValueError('launch with course path as first positional argument')
        cut_module=importlib.import_module('cut')
    cut=cut_module
    if pathlib.Path(cut.src).resolve()!=course:
        raise ValueError('cut loaded a different course')
    timeline=dict(fps=cut.FPS,introEnd=round(cut.intro*cut.FPS),
                  outroStart=round(cut.last*cut.FPS),totalFrames=round(cut.total*cut.FPS))
    if timeline!=expected:
        raise ValueError(f'timeline mismatch: actual={timeline}, expected={expected}')
    if not 0<timeline['introEnd']<timeline['outroStart']<timeline['totalFrames']:
        raise ValueError('invalid bookend timeline')
    output.mkdir(parents=True,exist_ok=False)
    (output/'source').mkdir(); (output/'normalized').mkdir()
    rows=[]
    indices=[*range(timeline['introEnd']),*range(timeline['outroStart'],timeline['totalFrames'])]
    for n in indices:
        image,t,ending=source_frame(cut,n,outro_start=timeline['outroStart'])
        normalized,core_sha=normalize_hero(image,cut.ink)
        key=f'{n:06d}.png'
        src=output/'source'/key;dst=output/'normalized'/key
        image.save(src);normalized.save(dst)
        rows.append(dict(sourceFrame=n,segment='outro' if ending else 'intro',segmentTime=t,
                         sourceFile='source/'+key,sourcePngSha256=sha(src),sourceRgbSha256=hashlib.sha256(image.tobytes()).hexdigest(),
                         normalizedFile='normalized/'+key,normalizedPngSha256=sha(dst),normalizedRgbSha256=hashlib.sha256(normalized.tobytes()).hexdigest(),
                         normalizedCoreRgbSha256=core_sha))
    verify_geometry()
    if sha(course)!=known_course[0]:raise ValueError('course changed during bookend capture')
    manifest=dict(schema='bams.hero.bookends.v1',sourceCommit=source_commit,
                  courseSha256=sha(course),exportProofSha256=sha(export_proof),
                  source=proof['source'],artifacts=proof['artifacts'],
                  rendererSource={name:sha(pathlib.Path(mod.__file__)) for name,mod in [('cut.py',cut),('render_plan.py',cut.render_plan),('film.py',importlib.import_module('film')),('gpu.py',cut.gpu)]},
                  renderer=cut.gpu.ctx.info['GL_RENDERER'],timeline=timeline,
                  sourceSize=[1440,810],targetSize=[960,810],coreRect=[0,135,960,540],
                  fit='uniform Lanczos contain; top/bottom actual border row to studio ink smoothstep extension',rows=rows)
    manifest_path=output/'manifest.json'
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    return dict(manifest=manifest_path,manifestSha256=sha(manifest_path),count=len(rows),indices=indices)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('course')
    parser.add_argument('--output',required=True)
    parser.add_argument('--expected',required=True,help='JSON timeline contract')
    parser.add_argument('--source-commit',required=True)
    parser.add_argument('--export-proof',required=True)
    args=parser.parse_args()
    print(capture_bookends(args.course,args.output,json.loads(args.expected),source_commit=args.source_commit,export_proof=args.export_proof))
