# SPDX-License-Identifier: Apache-2.0
"""Voice edit, subtitles, chapter markers and score for The Stand-In."""
import json
import re
import sys
from pathlib import Path

import numpy as np
from scipy import signal, ndimage
from scipy.io import wavfile

# Clock of the original recording. Make space for the swap and the last letter.
cuts = [(0, .46), (9.085, .6), (12.657, .8), (21.065, .94), (29.753, 1.29),
        (33.981, 1.79), (41.379, 2.09), (44.775, 2.22), (49.703, 2.42),
        (52.391, 2.88), (53.691, 3.25)]
# Subtitle times after the edits. Keep the last two cues off the screen until
# the relevant letter and then the controller verdict appear.
cues = [
    (.48, 3.00, 'Imagine you need a replacement\nfor this chip.'),
    (3.06, 4.66, "The manufacturer's gone."),
    (4.74, 6.95, 'No manual, no source code.'),
    (7.01, 9.36, 'Just one working sample.'),
    (9.83, 13.10, 'We designed Proteus\nfor exactly this problem.'),
    (13.46, 17.09, 'In our simulation, the original chip\nhides a message.'),
    (17.15, 19.19, 'Send three commands in the right order'),
    (19.23, 20.54, 'and you can read it.'),
    (20.66, 21.78, 'Once.'),
    (22.02, 25.78, 'Our software uses Proteus\nto try different commands.'),
    (25.85, 27.48, 'It learns from the replies,'),
    (27.54, 30.49, 'then programs that same chip\nto take over.'),
    (31.08, 32.86, 'Now we remove the original'),
    (32.90, 35.21, 'and switch off the learning software.'),
    (35.72, 39.78, 'The controller checks this wire\nsix million times a second.'),
    (39.88, 43.02, 'Proteus has to put each bit there\non time.'),
    (43.49, 44.54, 'Jane Street.'),
    (44.66, 46.69, "Ask again, and it's gone."),
    (47.04, 50.15, 'Three thousand six hundred\nand six transactions.'),
    (50.24, 51.94, 'Every bit matched.'),
    (52.23, 54.94, 'So we changed one bit in memory.'),
    (55.57, 56.60, 'Kane Street.'),
    (57.07, 58.83, 'That, it noticed.'),
]
chapters = [(0,'One working sample'), (9.5,'Proteus'), (13.29,'A message you can read once'),
            (21.89,'Learning from the pins'), (27.48,'Reprogramming Proteus'),
            (30.69,'Changing the chip'), (35.53,'The controller clock'),
            (43.24,'The first and second reads'), (46.88,'Testing the replacement'),
            (52.05,'One bit in memory'), (55.38,'The fifth transaction')]


def words(s):
    s=s.lower().replace('3,606','three thousand six hundred and six').replace('3606','three thousand six hundred and six')
    return re.sub('[^a-z ]','',' '.join(s.replace('6 million','six million').split())).split()


def stamp(t):
    return f'00:00:{int(t):02},{round(1000*t)%1000:03}'


def captions(work):
    script=Path(__file__).with_name('narration.txt').read_text()
    assert ' '.join(script.split())==' '.join(s.replace('\n',' ') for _,_,s in cues)
    assert words(json.loads((work/'spoken.json').read_text())['text'])==words(script)
    plain=[]
    for i,(a,b,text) in enumerate(cues):
        assert 0<=a<b<60 and (i==0 or a>cues[i-1][1])
        assert len(text.splitlines())<=2 and max(map(len,text.splitlines()))<=42
        plain.append(f'{i+1}\n{stamp(a)} --> {stamp(b)}\n{text}\n\n')
    (work/'captions.srt').write_text(''.join(plain).replace("'",'’'))
    (work/'cues.json').write_text(json.dumps(cues).replace("'",'’'))
    meta=(';FFMETADATA1\ntitle=Proteus · The Stand-In\n'
          'comment=Digital simulation of the blind SPI swap. Synthetic voice by Sael, ElevenLabs v4.\n')
    for (a,title),(b,_) in zip(chapters,chapters[1:]+[(60,'')]):
        meta+=f'[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(1000*a)}\nEND={round(1000*b)}\ntitle={title}\n'
    (work/'chapters.txt').write_text(meta)
    print(len(words(script)),'words matched.',len(cues),'cues,',len(chapters),'chapters.')


def mix(work):
    sr=48000
    length=sr*60
    rate,raw=wavfile.read(work/'voice.wav')
    assert (rate,len(raw),raw.ndim)==(44100,2444904,1)
    x=signal.resample_poly(raw.astype('f')/32768,160,147)
    x=signal.sosfilt(signal.butter(2,70,fs=sr,btype='highpass',output='sos'),x)
    vo=np.zeros(length,dtype='f')
    for (start,delay),(end,_) in zip(cuts,cuts[1:]+[(len(x)/sr,0)]):
        a=round(sr*(start+delay))
        clip=x[round(sr*start):round(sr*end)].copy()
        assert max(np.max(abs(clip[:400])),np.max(abs(clip[-400:])))<.01
        clip[:400]*=np.linspace(0,1,400)
        clip[-400:]*=np.linspace(1,0,400)
        vo[a:a+len(clip)]=clip
    bed=np.zeros((length,2),dtype='f')
    foley=np.zeros_like(bed)
    rng=np.random.default_rng(163)
    def time(d):return np.arange(round(d*sr))/sr
    def put(track,at,x,gain,pan=0):
        a=round(sr*at)
        n=min(length-a,len(x))
        for k,d in enumerate([-1,1]):
            track[a:a+n,k]+=x[:n]*gain*np.sqrt(.5*(1+d*pan))
    def bell(at,note,level=.25,pan=0,dur=2.7,track=bed):
        t=time(dur)
        p=2*np.pi*t*(440*2**((note-69)/12))
        v=np.sin(p+.34*np.sin(2.003*p)*np.exp(-t*12))
        v+=.29*np.sin(p*1.0019)+.26*np.sin(2*p)*np.exp(-t*6)+.045*np.sin(3.007*p)
        v*=np.exp(-5*t/dur)*(1-np.exp(-t*230))*np.minimum(1,(dur-t)*20)
        put(track,at,v,level,pan)
    def whoosh(at,dur,vol,reverse=False):
        t=time(dur)
        x=signal.sosfilt(signal.butter(3,[220,2220],fs=sr,btype='bandpass',output='sos'),rng.standard_normal(len(t)))
        x*=np.sin(np.pi*t/dur)**3*(t/dur)**1.5
        put(foley,at,x[::-1] if reverse else x,vol)
    def latch(at,pan=0,vol=1):
        for dt,f,q in [(0,3000,.42),(.026,1550,.52),(.072,2500,.17)]:
            t=time(.158)
            v=signal.sosfilt(signal.butter(2,[440,f],fs=sr,btype='bandpass',output='sos'),rng.standard_normal(len(t)))
            x=(v+.42*np.sin(t*2*np.pi*f/14))*np.exp(-t*101)*np.minimum(1,t/.001)
            put(foley,at+dt,x,vol*q,pan)
    # Two four-bar phrases. The image change moves the last note a semitone.
    harmony=[(38,45,53,60,64),(34,41,50,57,62),(36,43,52,60,62),(33,40,50,55,60),
             (38,45,53,60,64),(34,41,53,57,62),(41,48,53,57,64),(36,43,52,60,62),
             (38,45,53,60,64),(34,41,50,57,62),(36,43,52,60,62),(33,40,50,55,60),
             (38,45,52,53,60),(34,41,52,57,62),(38,45,53,60,64)]
    for j,chord in enumerate(harmony):
        start=j*4+.08
        for i,note in enumerate(chord):
            t=time(5.95)
            p=t*2*np.pi*440*2**((note-69)/12)
            x=np.sin(p+.12*np.sin(t*2.23+i))+.58*np.sin(p*1.002)+.25*np.sin(p*2)
            put(bed,start+i*.035,x*np.sin(np.pi*t/5.95)**1.4,[.18,.12,.065,.08,.061][i],(-1)**i*i/8)
        for i,degree in enumerate([2,4,3,1,4]):
            if j in (12,13):continue
            bell(start+[0,.75,1,2.5,3.37][i],chord[degree]+(12 if i<2 else 0),.122 if i==0 else .079,.35*np.cos(i))
        if j in (3,4,5,6,7,9,10,11):
            for k in range(4):
                t=time(.48)
                x=np.sin(2*np.pi*(t*55+2.8*(1-np.exp(-t*37))))*np.exp(-t*12)
                put(bed,start+k,x,.12 if k==0 else .06)
    for a,d,g in [(0,.96,.24),(8.82,1.1,.29),(12.75,.92,.18),(21.29,.9,.18),(27.1,.9,.21),
                  (30.8,1.35,.25),(32.18,1.04,.26),(35.09,.75,.17),(42.69,1,.22),(46.25,.94,.19),
                  (51.51,.76,.14),(54.82,.9,.12),(58.35,.95,.2)]:
        whoosh(a,d,g)
    for a,pan,level in [(16.90,.28,.55),(19.22,-.31,.75),(20.68,-.31,.72),(31.38,.33,.75),(32.99,.25,1.4),
                        (34.3,-.42,.86),(45.42,-.15,.73),(54.01,.21,1.2)]:
        latch(a,pan,level)
    for a,b,k in [(22.71,25.52,13),(27.96,29.85,11),(47.19,49.04,11)]:
        for i,u in enumerate(np.linspace(a,b,k)):
            bell(u,76+i%3*2,.061,-.5+i/k,.13,foley)
    for i,bit in enumerate([0,1,0,0,1,0,1,0]):
        bell(39.99+i*.34,76 if bit else 69,.13,-.45+i*.13,.2,foley)
    for a,n,v in [(.49,62,.17),(9.62,57,.21),(9.83,64,.16),(10.05,69,.14),
                  (17.54,62,.16),(18.16,65,.16),(18.77,69,.16),(19.48,74,.16),(20.78,50,.14),
                  (26.01,69,.14),(30.06,74,.18),(33.14,62,.18),(33.24,69,.11),(43.49,69,.18),
                  (43.71,76,.15),(45.45,57,.11),(50.32,69,.15),(50.5,76,.14),(54.02,69,.14),
                  (55.57,70,.15),(57.41,50,.13),(58.96,62,.21),(59.12,69,.18),(59.30,74,.15)]:
        bell(a,n,v,0,1.32,foley)
    for track in [foley,bed]:
        dry=track.copy()
        for direction,dt in [(1,.18),(-1,.315),(1,.425),(-1,.68)]:
            k=round(dt*sr)
            track[k:]+=dry[:-k,::direction]*.25*np.exp(-dt*2.2)
    def rms(x):return np.sqrt(np.mean(x*x))
    vo*=.118/rms(vo)
    env=np.sqrt(np.mean(vo.reshape(-1,480)**2,axis=1))
    duck=np.repeat(ndimage.gaussian_filter1d(ndimage.maximum_filter1d(np.clip(env/.065,0,1),28),11),480)
    weight=np.interp(time(60),[0,.45,6,9,10,19,21,24,30,33,38,43,50,52,54.2,55.3,57.5,59,60],
                     [.24,.9,.64,1.1,1,.91,.5,.95,1.22,.8,.65,.9,1.08,.41,.17,0,.08,1.72,0])
    bed*=((.023/rms(bed))*weight*(1-.54*duck))[:,None]
    foley*=.13/np.max(abs(foley))
    total=bed+foley+vo[:,None]
    peak=ndimage.maximum_filter1d(np.max(abs(total),axis=1),2201)
    total*=ndimage.uniform_filter1d(np.minimum(1,.765/(peak+1e-6)),851)[:,None]
    total[-12000:]*=np.linspace(1,0,12000)[:,None]
    wavfile.write(work/'mix.wav',sr,(np.clip(total,-.995,.995)*32767).astype(np.int16))
    print('Peak %.2f dBFS, RMS %.2f dBFS'%(20*np.log10(abs(total).max()),20*np.log10(rms(total))))


if __name__=='__main__':
    work=Path(sys.argv[1])
    captions(work)
    mix(work)
