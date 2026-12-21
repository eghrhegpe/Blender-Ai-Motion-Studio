"""V12: all cue times are integer video frames within a step."""
from dataclasses import dataclass
from math import asin, sin
from scene import S

FPS = 30
intro = 2
# V22 pacing: cut silent waiting frames without removing any key cue or pause point.
LEAD = 6            # step start -> first key cue (was 12)
KEY_GAP = 12        # consecutive keys in a chord, e.g. G -> X (was 36)
VALUE_GAP = 18      # ready -> typing value, and last digit -> Enter (was 33 / 36)
DIGIT_STEP = 16     # frames per typed digit (was 19; pause lead is 6, travel is 10)
SPECIAL_GAP = 30    # value start after second cue for RAD / BEVEL / CRAD (was 50)
TAIL = 40           # frames after the last cue for steps with pointer exits or overlay fades
SHORT_TAIL = 16     # Enter-ending moves / transforms (G S R D I E PS): nothing moves after Enter
SHORT_OPS = ('G', 'S', 'R', 'D', 'I', 'E', 'PS', 'TS', 'CREASE', 'PG')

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
    if op == 'CHECKER':
        return [Cue(LEAD + 2, 0, keys[0], .1), Cue(LEAD + 34, 1, keys[1], .56), Cue(LEAD + 80, 2, keys[2], 1.88)]
    if keys[-1] == 'Enter':
        events = [Cue(LEAD, 0, keys[0], .12)]
        for j in range(1, len(keys) - 2):
            events.append(Cue(LEAD + KEY_GAP + 15 * (j - 1), j, keys[j], .27))
        if op == 'BEVEL':
            events[1] = Cue(LEAD + KEY_GAP + 9, 1, keys[1], phase(.56), 14)
        value = keys[-2]
        start = events[-1].frame + (SPECIAL_GAP if op in ('RAD','BEVEL','CRAD') else VALUE_GAP)
        for j in range(len(value)):
            prefix = value[:j+1]
            progress = float(prefix) / float(value) if prefix != '-' else 0
            q = phase(progress) if progress else events[-1].phase
            events.append(Cue(start + DIGIT_STEP*j, len(keys)-2, prefix, q, 10 if q!=events[-1].phase else 0))
        events.append(Cue(events[-1].frame + VALUE_GAP, len(keys)-1, 'Enter', 1.88))
        return events
    schedule = {
'ADD': [(6,.05),(42,.4),(81,.86)],
        'CYL': [(6,.05),(42,.4),(81,.86)],
        'TOR': [(6,.05),(42,.4),(81,.86)],
        'CIRC': [(6,.05),(42,.4),(81,.86)],
        'PLANE': [(6,.05),(42,.4),(81,.86)],
        'MIRROR': [(6,.05),(42,.4),(81,.86)],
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
        'MAT': [(6,.1),(42,.5),(84,.9)],
        'PICK': [(6,.1),(51,.56)],
        'WIRE': [(8,.15)],
        'RING': [(40,.56)], 'FLOOP': [(40,.56)], 'FADD': [(40,.56)],
        'DUPE': [(6,.1),(51,.56)],
        'SUBLEVEL': [(6,.1),(51,.56)],
        'LINKMAT': [(6,.1),(51,.56)]
    }.get(op, [(6,.1),(51,.56)])
    assert len(keys)==len(schedule)
    return [Cue(f,j,keys[j],q) for j,(f,q) in enumerate(schedule)]

events = [plan(s) for s in S]
counts = [row[-1].frame + (SHORT_TAIL if S[i]['op'] in SHORT_OPS and row[-1].text=='Enter' else TAIL)
          for i,row in enumerate(events)]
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
