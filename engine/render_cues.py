"""Deterministic existing lesson sound effects, independent of the viewport/GPU."""
import hashlib
import io
import wave
from math import pi

import numpy as np

HZ = 48000


def cue_bytes(at, events, offsets, last, total, fps):
    """Return the original renderer's PCM WAV bytes for an actual cue timeline."""
    hz = HZ
    audio = np.zeros(round(total*hz))
    rng = np.random.default_rng(17)

    def put(t, s):
        j = round(t*hz)
        audio[j:j+len(s)] += s

    def chime(t, f, amp):
        x = np.arange(hz)/hz
        put(t,amp*(1-np.exp(-x*180))*np.exp(-x*6)*(np.sin(x*2*pi*f)+.18*np.sin(x*2*pi*f*2.005)))

    for i,b in enumerate(at):
        if i in offsets:chime(b,392 if i else 523.25,.072)
        for z,cue in enumerate(events[i]):
            t=b+cue.frame/fps
            x=np.arange(3840)/hz;f=680+z*92
            noise=np.convolve(rng.normal(size=len(x)),np.ones(5)/5,'same')
            put(t,(.19*noise*np.exp(-x*190)+.085*np.sin(x*2*pi*f)*np.exp(-x*120)+.084*np.sin(x*2*pi*253)*np.exp(-x*110))*(1-np.exp(-1800*x)))
    for t in [.04,last+.08]:
        for n,f in enumerate([392,587.33,783.99]):chime(t+.115*n,f,.093)

    container=io.BytesIO()
    with wave.open(container,'wb') as w:
        w.setparams((1,2,hz,0,'NONE',''))
        w.writeframes((audio*48000).clip(-32000,32000).astype('<i2').tobytes())
    return container.getvalue()


def cue_sha256(wav):
    return hashlib.sha256(wav).hexdigest()
