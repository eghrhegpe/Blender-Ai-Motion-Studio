#!/usr/bin/env python3
"""Opt-in proof and retiming of a repeated native ARCD prefix.

Only the derived teaching clock changes; every original archive state remains.
No publication changes, authoring timestamps or new rendering technique.
"""
import copy,hashlib,json,struct,zipfile
from pathlib import Path
from archive_prefix_plan import glb_document,v,TEACHING_HOLD

# These are newly derived teaching holds, not any historic authoring timing.
REVIEW_HOLD=8
BOUNDARY_HOLD=18


def archive_model(archive):
    with zipfile.ZipFile(archive) as z:
        v.require(len(set(z.namelist()))==len(z.namelist()) and z.testzip() is None,'invalid archive')
        return z.read('registration/model.glb')


def recipe_and_base(raw):
    # Current official v2 stores the base JSON in an embedded BIN view and its
    # original binary data at the start of BIN.  Do not compare view indices,
    # which move when the final output gains geometry. Legacy/unknown formats
    # remain valid for default playback, but are not eligible for pacing reuse.
    doc,chunk=glb_document(raw)
    recipe=doc['asset']['extras']['arachneHardSurface']
    v.require(recipe.get('version')==2 and len(chunk)>=8,'reference pacing requires embedded v2 recipe')
    size,kind=struct.unpack_from('<II',chunk)
    v.require(kind==0x004e4942 and size==len(chunk)-8,'invalid GLB BIN chunk')
    binary=chunk[8:]
    index=recipe['base'];views=doc['bufferViews']
    v.require(type(index) is int and 0<=index<len(views),'invalid recipe base view')
    view=views[index];start=view.get('byteOffset',0);length=view['byteLength'];n=recipe['binLength']
    v.require(view.get('buffer')==0 and all(type(x) is int for x in (start,length,n)) and
              0<=n<=start and length>0 and start+length<=len(binary),'invalid embedded recipe base bounds')
    return recipe,(binary[start:start+length],binary[:n])


def exact_json(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)


def stored_frames(recipe):
    frames=recipe.get('frames',[]);steps=recipe['steps']
    v.require(isinstance(steps,list) and isinstance(frames,list) and len(steps)>0,
              'empty or invalid recipe')
    by_anchor={}
    for f in frames:
        at=f['at']
        v.require(type(at) is int and 0<=at<len(steps) and at not in by_anchor and
                  isinstance(f['changes'],list) and bool(f['changes']),'invalid stored frame anchors')
        by_anchor[at]=f
    return by_anchor


def prove_reference_prefix(archive,reference,replay_path):
    archive,reference,replay_path=map(lambda p:Path(p).resolve(),(archive,reference,replay_path))
    raw,ref=archive_model(archive),archive_model(reference)
    recipe,base=recipe_and_base(raw);ref_recipe,ref_base=recipe_and_base(ref)
    v.require(base==ref_base,'reference embedded base differs')
    steps=recipe['steps'];ref_steps=ref_recipe['steps'];k=len(ref_steps)
    v.require(0<k<len(steps) and exact_json(ref_steps)==exact_json(steps[:k]),
              'reference is not a strict embedded recipe prefix')
    by_anchor=stored_frames(recipe);ref_anchors=stored_frames(ref_recipe)
    v.require(exact_json(ref_recipe.get('frames',[]))==
              exact_json([f for f in recipe.get('frames',[]) if f['at']<k]),
              'reference stored matrix frames differ')
    digest=hashlib.sha256(raw).hexdigest();ref_digest=hashlib.sha256(ref).hexdigest()
    replay=v.load(replay_path);rows=replay['rows'];count=k+len(ref_anchors)
    v.require(replay['finalByteExact'] is True and replay['sourceGLBSha256']==digest and
              replay['recipeOperations']==len(steps) and replay['storedMatrixFrames']==len(by_anchor) and
              len(rows)==len(steps)+len(by_anchor),'reference replay identity differs')
    v.require([i+1 for i,r in enumerate(rows) if r['sha256']==ref_digest]==[count],
              'reference final GLB does not identify one exact prefix checkpoint')
    cursor=0
    for i,op in enumerate(steps):
        if i in by_anchor:
            r=rows[cursor];cursor+=1
            v.require(r['index']==cursor and r['recipeAnchor']==i and r['committedMeshOperation'] is False and
                      r['operation']['type']=='matrixFrame' and
                      exact_json(r['operation']['changes'])==exact_json(by_anchor[i]['changes']),
                      'stored matrix frame replay differs')
        r=rows[cursor];cursor+=1
        v.require(r['index']==cursor and r['recipeStep']==i+1 and r['committedMeshOperation'] is True and
                  exact_json(r['operation'])==exact_json(op),'recipe replay row differs')
    v.require(all(rows[i]['before']==rows[i-1]['sha256'] for i in range(1,len(rows))),
              'broken reference replay chain')
    state_root=replay_path.parent/'states'
    # Bind the actual native state bytes, not a declared digest or visually
    # equivalent final silhouette. Also check the final state of the new archive.
    v.require(v.safe_file(state_root,rows[count-1]['file']).read_bytes()==ref and
              v.safe_file(state_root,rows[-1]['file']).read_bytes()==raw,
              'reference/target actual checkpoint bytes differ')
    metadata,bin_data=base
    return {'schema':'bams-archive-reference-pacing-v1','referenceArchiveSha256':v.sha(reference),
            'referenceGLBSha256':ref_digest,'sourceArchiveSha256':v.sha(archive),
            'sourceGLBSha256':digest,'replayReportSha256':v.sha(replay_path),
            'baseMetadataSha256':hashlib.sha256(metadata).hexdigest(),
            'baseBinSha256':hashlib.sha256(bin_data).hexdigest(),'prefixRecipeSteps':k,
            'prefixStoredMatrixFrames':len(ref_anchors),'prefixStates':count,
            'boundaryCheckpointSha256':rows[count-1]['sha256'],
            'reviewHold':REVIEW_HOLD,'boundaryHold':BOUNDARY_HOLD}


def with_reference_timing(plan,proof):
    v.require('referencePacing' not in plan,'reference pacing already applied')
    rows=plan['rows'];count=proof['prefixStates'];cursor=0;original=0
    expected_phases=[r['phase'] for i,r in enumerate(rows) if i==0 or r['phase']!=rows[i-1]['phase']]
    v.require(expected_phases==[c['phase'] for c in plan['chapters']] and len(set(expected_phases))==len(expected_phases),
              'reference pacing lost or duplicated a chapter')
    v.require(0<count<len(rows) and rows[count-1]['checkpointSha256']==proof['boundaryCheckpointSha256'],
              'reference pacing boundary differs from plan')
    for i,r in enumerate(rows):
        hold=TEACHING_HOLD[r['nativeType']]
        v.require(r['sourceFrame']==original and r['hold']==hold,
                  'reference pacing requires untouched default teaching clock')
        r['uncompressedSourceFrame']=original;r['uncompressedHold']=hold
        original+=hold
        r['sourceFrame']=cursor
        r['hold']=min(hold,BOUNDARY_HOLD if i+1==count else REVIEW_HOLD) if i<count else hold
        cursor+=r['hold']
    v.require(plan['sourceFrames']==original and 0<count<len(rows),'invalid uncompressed teaching duration')
    for chapter in plan['chapters']:
        r=next(r for r in rows if r['phase']==chapter['phase'])
        v.require(chapter['sourceFrame']==r['uncompressedSourceFrame'],'invalid uncompressed chapter time')
        chapter['uncompressedSourceFrame']=chapter['sourceFrame'];chapter['sourceFrame']=r['sourceFrame']
    plan['sourceFrames']=cursor
    plan['referencePacing']={**proof,'uncompressedSourceFrames':original,'displayFrames':cursor}
    return plan


def verify_reference_timing(archive,reference,replay_path,plan):
    proof=prove_reference_prefix(archive,reference,replay_path)
    v.require(plan['schema']=='bams-native-archive-prefix-v1' and plan['status']=='passed' and
              all(plan[k]==proof[k] for k in ('sourceArchiveSha256','sourceGLBSha256','replayReportSha256')),
              'reference pacing source plan differs')
    replay=v.load(replay_path)
    v.require(len(plan['rows'])==len(replay['rows']) and all(
              r['state']==s['index'] and r['checkpointSha256']==s['sha256'] and
              r['nativeType']==s['operation']['type'] for r,s in zip(plan['rows'],replay['rows'])),
              'reference pacing changed retained states')
    original=copy.deepcopy(plan);original.pop('referencePacing',None);cursor=0
    for r in original['rows']:
        r.pop('uncompressedSourceFrame',None);r.pop('uncompressedHold',None)
        r['sourceFrame']=cursor;r['hold']=TEACHING_HOLD[r['nativeType']];cursor+=r['hold']
    original['sourceFrames']=cursor
    for chapter in original['chapters']:
        chapter.pop('uncompressedSourceFrame',None)
        chapter['sourceFrame']=next(r['sourceFrame'] for r in original['rows'] if r['phase']==chapter['phase'])
    v.require(exact_json(with_reference_timing(original,proof))==exact_json(plan),
              'reference pacing clock, chapter or proof differs')
    return plan['referencePacing']

