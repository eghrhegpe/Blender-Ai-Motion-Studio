"""V12: all cue times are integer video frames within a step."""
from dataclasses import dataclass
from math import asin, sin
import os
from scene import S, ease

FPS = 30
# Explicit shared formal builds use a complete 3-second hero; legacy films
# keep their original 2-second timeline. Every consumer imports this value.
shared_presentation = os.environ.get("MOTION_STUDIO_SHARED_PRESENTATION") == "1"
intro = 3 if shared_presentation else 2

def hero_motion(t, start, stop, ending=False):
    """Source orbit plus eased progress, shared intro has a sampled 15° arc."""
    if shared_presentation and not ending:
        stop = start + (-15 if stop < start else 15)
    span = 3.3 if ending else (intro - 1/FPS if shared_presentation else 2.65)
    u = ease(t/span)
    return u, start + (stop-start)*(1-u if ending else u)

# V23 flow: typed prefixes that do not move geometry advance at typing speed; only
# key beats that actually move the viewport keep a full travel + pause gap.
LEAD = 6            # step start -> first key cue
KEY_GAP = 8         # keyboard chord keys without motion, e.g. G -> X
UI_KEY_GAP = 12     # pointer/panel chords, e.g. F9 -> field click
VALUE_GAP = 10      # last key -> first typed digit
SPECIAL_GAP = 30    # value start after second cue for RAD / BEVEL / CRAD (pointer click/travel)
DIGIT_STEP = 16     # frame gap after a digit that moves the mesh (10 travel + 6 pause lead)
DIGIT_IDLE_STEP = 9 # typed digit that leaves geometry unchanged ("0", "0.", sign)
ENTER_GAP = 10      # last digit -> Enter, raised to travel + 6 when the digit moved
TAIL = 40           # pointer exit / UI panel / detail inset / wireframe stats
SETTLE_TAIL = 30    # viewport click ripple (20f) or morph settle (q -> 1.62 needs 20f)
KEY_TAIL = 16       # keyboard-only mode/selection steps with no pointer exit or morph
SHORT_TAIL = 10     # Enter-ending keyboard transforms: nothing moves after Enter
SHORT_OPS = ('G', 'S', 'R', 'D', 'I', 'E', 'PS', 'SOFT', 'ECREASE', 'VCREASE',
             'TS', 'CREASE', 'PG')
POINTER_EXIT_OPS = ('ADD', 'CYL', 'TOR', 'CIRC', 'PLANE', 'FACE', 'APPLY', 'BEVEL',
                    'RAD', 'CRAD', 'CHECKER', 'WIRE')
CLICK_OPS = ('VERT', 'EDGE', 'CUT', 'LOOP', 'PICK', 'RING', 'FLOOP', 'FADD')
KEY_TAIL_OPS = ('TAB', 'EXIT', 'PRE', 'CLEAR', 'DESEL', 'VMODE', 'ALL', 'TOP', 'FRONT')

@dataclass(frozen=True)
class Cue:
    frame: int
    row: int
    text: str
    phase: float
    travel: int = 0

def phase(fraction):
    # Inverse of the smoothstep used by both mesh and edit overlays.
    u = .5 + sin(asin(2 * min(1, fraction) - 1) / 3)
    return .47 + 1.15 * u

def plan(step):
    op = step['op']
    keys = step['keys'].split(' → ')
    if op == 'SPIN':
        phases = (.08, .18, .30, .42, .54, .66, .78, .90, 1.0)
        return [Cue(LEAD + i * KEY_GAP, i, key,
                    1.88 if key == 'Enter' else .12 + 1.45 * progress)
                for i, (key, progress) in enumerate(zip(keys, phases))]
    if op == 'CHECKER':
        if step['args']:
            return [Cue(8,0,keys[0],.1), Cue(40,1,keys[1],.56), Cue(86,2,keys[2],.95),
                    Cue(115,3,keys[3],1.1), Cue(160,4,keys[4],1.88)]
        return [Cue(LEAD + 2, 0, keys[0], .1), Cue(LEAD + 34, 1, keys[1], .56), Cue(LEAD + 80, 2, keys[2], 1.88)]
    if keys[-1] == 'Enter':
        events = [Cue(LEAD, 0, keys[0], .12)]
        gap = UI_KEY_GAP if op in ('RAD', 'CRAD') else KEY_GAP
        for j in range(1, len(keys) - 2):
            events.append(Cue(events[-1].frame + gap, j, keys[j], .27))
        if op == 'BEVEL':
            events[1] = Cue(LEAD + UI_KEY_GAP + 9, 1, keys[1], phase(.56), 14)
        value = keys[-2]
        start = events[-1].frame + (SPECIAL_GAP if op in ('RAD','BEVEL','CRAD') else VALUE_GAP)
        for j in range(len(value)):
            prefix = value[:j+1]
            progress = float(prefix) / float(value) if prefix != '-' else 0
            q = phase(progress) if progress else events[-1].phase
            if j:
                prev = events[-1]
                frame = prev.frame + max(DIGIT_STEP if prev.travel else DIGIT_IDLE_STEP, prev.travel + 6)
            else:
                frame = start
            events.append(Cue(frame, len(keys)-2, prefix, q, 10 if q!=events[-1].phase else 0))
        prev = events[-1]
        events.append(Cue(prev.frame + max(ENTER_GAP, prev.travel + 6), len(keys)-1, 'Enter', 1.88))
        return events
    schedule = {
'ADD': [(6,.05),(42,.4),(81,.86)],
        'CYL': [(6,.05),(42,.4),(81,.86)],
        'TOR': [(6,.05),(42,.4),(81,.86)],
        'CIRC': [(6,.05),(42,.4),(81,.86)],
        'PLANE': [(6,.05),(42,.4),(81,.86)],
        'MIRROR': [(6,.05),(42,.4),(81,.86)],
        'ARRAY': [(6,.05),(42,.25),(81,.45),(114,.65),(145,.85),(180,1.15)],
        'SOLIDIFY': [(6,.05),(42,.4),(81,.86)],
        'ROUND': [(6,.05),(42,.4),(81,.86)],
        'MODUP': [(8,.1),(51,.56)],
        'BOUNDARY': [(10,.56)], 'TAB': [(10,.16)], 'EXIT': [(10,.17)],
        'PRE': [(6,.1),(40,.56)],
        'CUT': [(30,.13),(79,1.13),(118,1.59)],
        'LOOP': [(40,.56)], 'CLEAR': [(10,.26)],
        'SUB': [(10,.15)], 'SMOOTH': [(6,.1),(51,.56)],
        'VMODE': [(8,.1)], 'ALL': [(8,.1)],
        'TOP': [(8,.1),(40,.56)], 'FRONT': [(8,.1)],
        'SPLIT': [(6,.08),(44,.4),(92,.9)],
        'SEP': [(6,.08),(44,.4),(92,.9)],
        'SOLID': [(6,.1),(42,.4),(84,.9)],
        'BEVMOD': [(6,.1),(42,.4),(84,.9)],
        'MAT': [(6,.1),(42,.5),(84,.9)], 'MATNEW': [(6,.1),(42,.5),(84,.9)], 'MATCOLOR': [(6,.1),(42,.5),(84,.9)],
        'MATPROP': [(6,.1),(42,.3),(76,.55),(110,.8),(144,.95)],
        'PICK': [(6,.1),(51,.56)],
        'WIRE': [(8,.15)],
        'RING': [(40,.56)], 'FLOOP': [(40,.56)], 'FADD': [(40,.56)],
        'DUPE': [(6,.1),(51,.56)],
        'SUBLEVEL': [(6,.1),(51,.56)],
        'LINKMAT': [(6,.1),(51,.56)],
        'PIVOT': [(8,.1),(44,.56)],
        'BEND': [(6,.1),(38,.4),(70,.68),(96,.9)],
        'MODAPPLY': [(10,.3),(50,.7)],
        'SUBDIVIDE': [(6,.1),(42,.5),(78,.72),(117,1.35)], 'FILL': [(10,.56)], 'DELETE_FACE': [(6,.1),(40,.56)], 'BRIDGE': [(6,.1),(40,.56)]
    }.get(op, [(6,.1),(51,.56)])
    assert len(keys)==len(schedule)
    return [Cue(f,j,keys[j],q) for j,(f,q) in enumerate(schedule)]

def tail_for(i, row):
    op = S[i]['op']
    if op in POINTER_EXIT_OPS:
        return TAIL
    if row[-1].text == 'Enter':
        return SHORT_TAIL if op in SHORT_OPS else TAIL
    if op in KEY_TAIL_OPS:
        return KEY_TAIL
    return SETTLE_TAIL

events = [plan(s) for s in S]
counts = [row[-1].frame + tail_for(i, row) for i, row in enumerate(events)]
lengths = [x/FPS for x in counts]
starts12 = [intro*FPS+sum(counts[:i]) for i in range(len(S))]
at = [x/FPS for x in starts12]
last = (starts12[-1]+counts[-1])/FPS
total = last+3.5
stops = [round((starts12[i]+f-6)/FPS,4) for i,row in enumerate(events)
         for f in [c.frame for c in row[1:]]+[counts[i]]]

def state(i,f):
    row = events[i]
    k = sum(c.frame<=f for c in row)-1
    if k<0:
        return None,0.
    c = row[k]
    if c.travel and f<c.frame+c.travel:
        return c,row[k-1].phase+(c.phase-row[k-1].phase)*(f-c.frame)/c.travel
    if k==len(row)-1:
        return c,c.phase+(1.99-c.phase)*min(1,(f-c.frame)/26)
    return c,c.phase
