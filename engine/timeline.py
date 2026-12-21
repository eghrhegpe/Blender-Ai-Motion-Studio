"""V12: all cue times are integer video frames within a step."""
from dataclasses import dataclass
from math import asin, sin
from scene import S

FPS = 30
intro = 2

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
        return [Cue(14, 0, keys[0], .1), Cue(46, 1, keys[1], .56), Cue(92, 2, keys[2], 1.88)]
    if keys[-1] == 'Enter':
        events = [Cue(12, 0, keys[0], .12)]
        for j in range(1, len(keys) - 2):
            events.append(Cue(48 + 15 * (j - 1), j, keys[j], .27))
        if op == 'BEVEL':
            events[1] = Cue(57, 1, keys[1], phase(.56), 14)
        value = keys[-2]
        start = events[-1].frame + (50 if op in ('RAD','BEVEL','CRAD') else 33)
        for j in range(len(value)):
            prefix = value[:j+1]
            progress = float(prefix) / float(value) if prefix != '-' else 0
            q = phase(progress) if progress else events[-1].phase
            events.append(Cue(start + 19*j, len(keys)-2, prefix, q, 10 if q!=events[-1].phase else 0))
        events.append(Cue(events[-1].frame+36, len(keys)-1, 'Enter', 1.88))
        return events
    schedule = {
        'ADD': [(12,.05),(48,.4),(87,.86)],
        'CYL': [(12,.05),(48,.4),(87,.86)],
        'TOR': [(12,.05),(48,.4),(87,.86)],
        'CIRC': [(12,.05),(48,.4),(87,.86)],
        'PLANE': [(12,.05),(48,.4),(87,.86)],
        'MIRROR': [(12,.05),(48,.4),(87,.86)],
        'SOLIDIFY': [(12,.05),(48,.4),(87,.86)],
        'ROUND': [(12,.05),(48,.4),(87,.86)],
        'MODUP': [(14,.1),(57,.56)],
        'BOUNDARY': [(16,.56)], 'TAB': [(16,.16)], 'EXIT': [(16,.17)],
        'PRE': [(12,.1),(46,.56)],
        'CUT': [(36,.13),(85,1.13),(124,1.59)],
        'LOOP': [(46,.56)], 'CLEAR': [(16,.26)],
'SUB': [(16,.15)], 'SMOOTH': [(12,.1),(57,.56)],
        'VMODE': [(14,.1)], 'ALL': [(14,.1)],
        'TOP': [(14,.1),(46,.56)], 'FRONT': [(14,.1)],
        'SPLIT': [(12,.08),(50,.4),(98,.9)],
        'SOLID': [(12,.1),(48,.4),(90,.9)],
        'MAT': [(12,.1),(48,.5),(90,.9)],
        'PICK': [(12,.1),(57,.56)],
        'WIRE': [(14,.15)]
    }.get(op, [(12,.1),(57,.56)])
    assert len(keys)==len(schedule)
    return [Cue(f,j,keys[j],q) for j,(f,q) in enumerate(schedule)]

events = [plan(s) for s in S]
counts = [row[-1].frame+40 for row in events]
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
