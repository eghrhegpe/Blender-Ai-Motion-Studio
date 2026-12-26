"""Derived viewing cadence from existing verified native batch navigation.

Does not generate geometry, render, publish, or replace release timing. The
original film and source SHA remain authoritative; this deterministic mapping
is a candidate for an optional encoded preview or client-side observation.
"""
import hashlib
import json
from arachne_native_batch_nav import native_batch_navigation, observation_rates
from arachne_timing_projection import from_camera_plan, from_fixed_manifest, load_source, require, FPS

POLICY = 'native-batch-observation-pacing-v1'
MIN_VISIBLE_FRAMES = 6  # quarter second at 24fps; no double acceleration
MAX_LOOK_RATE = 4


def source_frame_indices(row):
    """Monotone source frame selection, including both ends of each state."""
    a, b = row['sourceStartFrame'], row['sourceEndFrame']
    n = row['endFrame'] - row['startFrame']
    require(type(a) is int and type(b) is int and type(n) is int and 0 <= a < b and 1 <= n <= b-a,
            'invalid paced source interval')
    if n == 1:
        return [a]
    return [a + j * (b-a-1) // (n-1) for j in range(n)]


def derive_observation_pacing(source_bytes, descriptor_bytes, *, kind):
    """Build a non-publication pacing plan over a bound original timeline.

    kind=fixed: original fixed/merged native manifest (one capture per state).
    kind=director: validated source camera-plan timing, never a claim a movie
    exists. Every representative and visibility-close hold remains intact.
    """
    require(isinstance(source_bytes,bytes) and isinstance(descriptor_bytes,bytes),
            'pacing requires exact source/descriptor bytes')
    spec, source_sha, total = load_source(source_bytes)
    descriptor = json.loads(descriptor_bytes)
    require(kind in ('fixed','director'),'unknown source timing kind')
    protected = set()
    if kind == 'fixed':
        timing = from_fixed_manifest(source_bytes, descriptor)
    else:
        timing = from_camera_plan(source_bytes, descriptor)
        protected = {f['sourceStep'] for f in descriptor['frames']
                     if f.get('representative') is True or f.get('mode') == 'visibility-close'}
        # A requested native detail is a representative; if another renderer
        # adds an explicit detail declaration, protect those intervals too.
        details=descriptor.get('detailSteps', [])
        require(isinstance(details,list),'invalid protected detail state list')
        protected.update(details)
        require(all(type(st) is int and timing['sourceStart'] <= st <= timing['sourceEnd'] for st in protected),
                'invalid protected director state')
    navigation = native_batch_navigation(spec)
    rates = observation_rates(spec, navigation)
    require(len(rates)==total and all(type(r) is int and r in (1,MAX_LOOK_RATE) for r in rates),
            'unexpected observation rate contract')
    rows=[]; cursor=0
    for interval in timing['steps']:
        st=interval['step'];a=interval['startFrame'];b=interval['endFrame'];length=b-a
        rate=rates[st-1]
        if st in protected:
            target=length; reason='director-representative'
        elif rate==1:
            target=length; reason='ordinary-or-required-batch-context'
        else:
            target=min(length,max(MIN_VISIBLE_FRAMES,(length+rate-1)//rate))
            reason='verified-batch-observation' if target<length else 'already-short'
        row={'step':st,'sourceStartFrame':a,'sourceEndFrame':b,'startFrame':cursor,
             'endFrame':cursor+target,'observationRate':rate,'reason':reason}
        indices=source_frame_indices(row)
        require(indices[0]==a and (target==1 or indices[-1]==b-1)
                and all(x<y for x,y in zip(indices,indices[1:])),
                'paced state selection skips or reorders source frames')
        rows.append(row);cursor+=target
    require(len(rows)==timing['sourceEnd']-timing['sourceStart']+1
            and rows[-1]['sourceEndFrame']==timing['encodedFrameCount'],
            'paced source state coverage differs')
    return {'schema':POLICY,'sourceKind':kind,'sourceStepsSha256':source_sha,
            'sourceDescriptorSha256':hashlib.sha256(descriptor_bytes).hexdigest(),
            'fps':FPS,'sourceStart':timing['sourceStart'],'sourceEnd':timing['sourceEnd'],
            'sourceEncodedFrameCount':timing['encodedFrameCount'],
            'encodedFrameCount':cursor,'sourceStateCount':len(rows),
            'allSelectedSourceStatesRetained':True,
            'sourceTimelineComplete':timing['complete'],
            'publicReleaseEligible':False,
            'protectedDirectorSteps':sorted(protected),'steps':rows}


def verify_observation_pacing(source_bytes, descriptor_bytes, candidate, *, kind):
    """Never trust a hand-edited derived cadence. Recompute from source bytes."""
    expected=derive_observation_pacing(source_bytes,descriptor_bytes,kind=kind)
    require(json.dumps(candidate,sort_keys=True,allow_nan=False)==json.dumps(expected,sort_keys=True,allow_nan=False),
            'paced plan disagrees with exact source derivation')
    return expected


def source_indices_for_range(pacing, start, end):
    """Convenience for a bounded local preview, not a new source index."""
    require(type(start) is int and type(end) is int and pacing['sourceStart']<=start<=end<=pacing['sourceEnd'],
            'invalid paced excerpt range')
    rows=[r for r in pacing['steps'] if start<=r['step']<=end]
    require(len(rows)==end-start+1,'missing excerpt states')
    return [i for row in rows for i in source_frame_indices(row)]
