# SPDX-License-Identifier: Apache-2.0
"""Original score and interface feedback. Relative cue times follow the narration."""
from pathlib import Path
import numpy as np
from scipy import signal,ndimage
from scipy.io import wavfile
import sys
from timing import EDITS
work=Path(sys.argv[1])
sr=48000
dur=60
offset=0
N=sr*dur
rng=np.random.default_rng(7128)
bed=np.zeros((N,2),dtype='f')
ui=np.zeros_like(bed)
def freq(m):
    return 440.0*2**((m-69)/12)
def put(dst,at,x,gain=1,pan=0):
    start=round((at+offset)*sr)
    end=min(start+len(x),len(dst))
    if end<=0 or start>=end:return
    for j,sgn in enumerate([-1,1]):
        dst[max(start,0):end,j]+=x[max(-start,0):end-start]*gain*np.sqrt((1+pan*sgn)/2)
def ts(d):
    return np.arange(int(sr*d))/sr
def env(t,a,d):
    return np.minimum(1,t/a)**2*np.minimum(1,(t[-1]-t)/d)**2
def key(at,m,d=.9,g=.1,pan=0,dst=bed):
    t=ts(d);p=2*np.pi*freq(m)*t
    fam=0.30*np.exp(-9*t)
    x=(np.sin(p+fam*np.sin(2*p))+.19*np.sin(p*2.001)*np.exp(-6*t)+.072*np.sin(3.006*p)*np.exp(-19*t))*(1-np.exp(-t/.0045))*np.exp(-5*t/d)*np.minimum(1,(t[-1]-t)/.055)
    put(dst,at,x,g,pan)
def pad(at,m,d,g,pan):
    t=ts(d);f=freq(m)
    phi=2*np.pi*f*t+.095*np.sin(t*3.22+m)
    x=(np.sin(phi)+.46*np.sin(phi*1.003)+.34*np.sin(2*phi)+.06*np.sin(phi*3))*(.85+.15*np.sin(t*1.51+m))
    y=np.sin(np.pi*t/d)**1.15
    put(bed,at,x*y,g,pan)
def swoop(at,d,g,rev=False):
    t=ts(d)
    x=signal.sosfilt(signal.butter(3,[230,2200],fs=sr,output='sos',btype='bandpass'),rng.standard_normal(len(t)))
    x*=np.sin(t/d*np.pi)**3*(t/d)**1.3
    if rev:x=x[::-1]
    put(ui,at,x,g)
def click(at,m=79,pan=.0,v=1):
    t=ts(.043)
    n=signal.sosfilt(signal.butter(2,4400,fs=sr,output='sos'),rng.standard_normal(len(t)))
    tone=np.sin(2*np.pi*freq(m-19)*t)*np.exp(-155*t)
    put(ui,at,(n*np.exp(-192*t)+.62*tone)*env(t,.0007,.002),.41*v,pan)
    key(at+.002,m,.18,.24*v,pan,ui)
def tone(at,m,g=.3,pan=0,d=.78):
    key(at,m,d,g,pan,ui)
def pulse(at,m,v):
    t=ts(.42);phase=2*np.pi*(freq(m)*.5*t+2*(1-np.exp(-40*t)))
    x=(np.sin(phase)+.24*np.sin(2*phase))*np.exp(-t*11)*env(t,.005,.05)
    put(bed,at,x,v,0)
def socket(at,pan,deep=1):
    t=ts(.17)
    for dt,v,f in [(0,1,3700),(.028,.66,4400),(.093,.43,2700)]:
        shell=signal.sosfilt(signal.butter(2,[800,f],fs=sr,btype='bandpass',output='sos'),rng.standard_normal(len(t)))
        shell*=.68*np.exp(-t*155)
        shell+=.45*np.sin(t*2*np.pi*160*deep)*np.exp(-t*65)
        shell+=.15*np.sin(t*2*np.pi*348*deep)*np.exp(-t*96)
        put(ui,at+dt,shell*env(t,.0006,.017),.67*v,pan)

# The two chips share a three-note figure. Hold the harmony back for the
# missed comparison, then resolve it as the two replies agree again.
chords=[(38,45,54,61,64),(35,42,54,57,62),(31,43,50,54,59),(33,40,52,59,62),
        (38,45,52,57,64),(35,42,49,54,57),(31,38,50,54,57),(33,45,52,56,62),
        (38,45,54,57,64),(35,47,54,57,61),(31,43,50,54,59),(38,45,52,54,62)]
for j,ch in enumerate(chords):
    start=j*5+.08
    for i,m in enumerate(ch):
        pad(start-1.45+i*.06,m,7.5,[.24,.12,.085,.075,.074][i],[0,.2,-.55,.52,-.36][i])
    if j!=10:
        for i,k in enumerate([1,2,4,3,2]):
            key(start+[0,.91,1.82,3.12,4.09][i],ch[k]+12*(i<2),2.8,.124 if i==0 else .071,.4*np.sin(i*2.2))
    if j in (2,3,4,6,7,8,9):
        for k in range(4): pulse(start+1.25*k,ch[0]+12,.15 if k==0 else .082)
for t,d,g in [(.02,1.9,.22),(5.54,.96,.16),(11.98,.83,.10),(16.79,1.17,.14),
              (21.85,1.15,.18),(29.12,1.02,.12),(31.38,.94,.22),(38.34,1.03,.17),
              (41.92,.8,.15),(46.14,.73,.21),(49.01,.94,.12),(54.15,.86,.14),(57.73,.92,.18)]:
    swoop(t,d,g)
for t,m,pan,g in [(.28,62,-.34,.26),(.71,69,.33,.21),(1.08,76,0,.14),
                 (4.39,85,-.25,.17),(4.48,85,.25,.17),(11.05,55,-.12,.16),
                 (30.00,66,0,.23),(30.22,73,.3,.17),(30.43,81,-.23,.19),
                 (42.74,69,-.27,.21),(43.04,76,.29,.17),(45.18,85,-.32,.16),
                 (45.3,85,.32,.16),(52.73,46,.1,.23),(55.23,62,.13,.18),
                 (56.46,69,-.25,.21),(56.72,76,.28,.17),(58.03,62,0,.26),
                 (58.31,69,.24,.17),(58.56,78,-.27,.17)]:
    tone(t,m,g,pan,1.95)
for a,b,n in [(8.64,10.16,11),(12.71,15.85,13),(18.74,21.5,11),(32.5,34.28,14),(35.01,38.14,11)]:
    for i,t in enumerate(np.linspace(a,b,n)):click(t,[69,76,78,81][i%4],-.4+.8*i/n,.15)
for t,m,pan in [(22.94,76,0),(23.75,78,-.18),(24.62,81,.2),(27.02,64,.12),
                (39.83,69,-.3),(40.84,61,.24),(41.44,50,-.04),(48.00,58,.33),
                (49.44,69,.29),(55.11,76,.3)]:
    click(t,m,pan,.7)
socket(34.38,.33);socket(48.01,.33,1.26);socket(55.04,.31,1.34)
def room(x):
    y=x.copy()
    for r,dt in [(1,.166),(-1,.271),(1,.456),(-1,.694),(1,.816)]:
        a=round(dt*sr);y[a:]+=x[:-a,::r]*(.29*np.exp(-dt*2.14))
    return y
bed=room(bed);ui=room(ui)
fs,x=wavfile.read(work/'voice.wav')
assert fs==44100 and len(x)/fs==51.76
x=signal.resample_poly(x.astype('f')/32768,160,147)
x=signal.sosfilt(signal.butter(2,68,fs=sr,output='sos',btype='highpass'),x)
vo=np.zeros(N,dtype='f')
for j,(a,delay) in enumerate(EDITS):
    stop=EDITS[j+1][0] if j+1<len(EDITS) else len(x)/sr
    portion=x[round(a*sr):round(stop*sr)].copy()
    assert np.max(abs(portion[:466]))<.02 and np.max(abs(portion[-466:]))<.02
    portion[:466]*=np.linspace(0,1,466);portion[-466:]*=np.linspace(1,0,466)
    pos=round((a+delay)*sr)
    vo[pos:pos+len(portion)]=portion
rms=lambda z:np.mean(z*z)**.5
vo*=.123/rms(vo)
pts=np.sqrt(np.mean(vo.reshape(-1,480)**2,axis=1))
duck=np.repeat(ndimage.gaussian_filter1d(ndimage.maximum_filter1d(np.clip(pts/.065,0,1),29),10),480)
st=ts(dur)
levels=np.interp(st,[0,.5,3,5.9,7.1,16,17,22,25,29.8,31.8,34.6,38.4,40,42.5,46.8,49.8,50.7,51.9,52.5,54.4,55.15,57.8,59.1,59.95],
    [.38,1,.88,1.3,.87,.78,.98,.85,.9,1.25,.9,.8,1.04,.71,1,.86,.86,.3,.18,0,.1,.9,1.34,.75,0])
bed*=((.023/rms(bed))*levels*(1-.54*duck))[:,None]
ui*=.105/np.max(np.abs(ui))
mix=bed+ui+vo[:,None]
a=ndimage.maximum_filter1d(np.abs(mix).max(axis=1),1921)
lim=ndimage.uniform_filter1d(np.minimum(1,.78/(a+1e-7)),721)
mix*=lim[:,None]
mix[-12000:]*=np.linspace(1,0,12000)[:,None]
wavfile.write(work/'mix.wav',sr,(np.clip(mix,-.998,.998)*32767).astype(np.int16))
print('Mix RMS',20*np.log10(rms(mix)), 'peak',20*np.log10(abs(mix).max()))
