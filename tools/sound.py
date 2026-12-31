"""Erzeugt eigenen Beat und lustige Effekte (kein fremdes Material). Aufruf: sound.py ORDNER"""
import numpy as np, wave, sys, os
os.chdir(sys.argv[1])
R=44100;bpm=130;s16=60/bpm/4;bars=100;N=int(bars*16*s16*R)+R
rng=np.random.default_rng(4)
L=np.zeros(N);bass=np.zeros(N)
def add(b,t,x,g=1):
    i=int(t*R);x=x[:max(0,len(b)-i)];b[i:i+len(x)]+=x*g
def T(d):return np.arange(int(d*R))/R
def kick():
    t=T(.35);f=45+130*np.exp(-t*35);return np.tanh(2.2*np.sin(2*np.pi*np.cumsum(f)/R)*np.exp(-t*9))
def sub(f,d):
    t=T(d);return np.tanh(1.8*np.sin(2*np.pi*f*t))*np.minimum(1,t*200)*np.exp(-t*2.2)*np.minimum(1,(d-t)*60)
def hat(d=.04):
    t=T(d*3);n=rng.standard_normal(len(t));n=np.diff(n,prepend=0);n=np.diff(n,prepend=0);return n*np.exp(-t/d*2)*.25
def clap():
    t=T(.2);n=rng.standard_normal(len(t));n=np.diff(n,prepend=0);e=sum(np.where(t>=o,np.exp(-(t-o)*(90 if o<.02 else 22)),0) for o in(0,.01,.02));return n*e*.4
def bell(f,d=.22):
    t=T(d);sq=lambda q:np.sign(np.sin(2*np.pi*q*t));x=(sq(f)+sq(f*1.504))*.5;k=np.ones(5)/5;return np.convolve(x,k,'same')*np.exp(-t*14)
m=lambda n:440*2**((n-69)/12)
K=kick();C=clap()
mel=[[69,None,None,72,None,None,71,None,67,None,None,69,None,64,None,None],[69,None,None,72,None,None,76,None,74,None,None,71,None,67,None,64]]
root=[33,33,29,31]
for b in range(bars):
    t0=b*16*s16;full=b%8!=7
    for st in(0,6,10):
        if full or st==0:add(L,t0+st*s16,K,.9)
    for st in(4,12):add(L,t0+st*s16,C,.55)
    for st in range(0,16,2):add(L,t0+st*s16,hat(),.35 if st%4 else .5)
    if b%4==3:
        for st in(13,14,15):add(L,t0+st*s16,hat(.02),.35)
    f=m(root[(b//2)%4]);add(bass,t0,sub(f,s16*6),.6);add(bass,t0+6*s16,sub(f,s16*4),.55);add(bass,t0+10*s16,sub(f*1.0,s16*6),.55)
    if b%8>=2:
        for i,n in enumerate(mel[b%2]):
            if n:add(L,t0+i*s16,bell(m(n)),.16)
x=np.tanh((L+bass)*.8);x/=abs(x).max();x*=.9
w=wave.open('beat.wav','wb');w.setnchannels(1);w.setsampwidth(2);w.setframerate(R);w.writeframes((x*32767).astype('<i2').tobytes())

def save(n,x,g=.8):
    x=np.asarray(x,float);x=x/abs(x).max()*g;w=wave.open(n+'.wav','wb');w.setnchannels(1);w.setsampwidth(2);w.setframerate(R);w.writeframes((x*32767).astype('<i2').tobytes())
ph=lambda f:2*np.pi*np.cumsum(f)/R
def env(t,d,a=.01,r=.05):return np.minimum(1,t/a)*np.clip((d-t)/r,0,1)
t=T(1.1);save('boom',np.tanh(2*np.sin(ph(38+90*np.exp(-t*9))))*np.exp(-t*4))
t=T(.7);f=(170+260*t)*(1+.28*np.sin(2*np.pi*13*t)*np.exp(-t*3));save('boing',(np.sin(ph(f))+.5*np.sin(2*ph(f))+.25*np.sin(3*ph(f)))*np.exp(-t*4.5)*env(t,.7),.7)
t=T(.8);f=1500*np.exp(-t*1.7)*(1+.02*np.sin(2*np.pi*7*t));save('slide',(np.sin(ph(f))+.12*np.sin(2*ph(f)))*env(t,.8,.03,.08),.45)
def trom(f0,d,drop=0):
    t=T(d);f=f0*(1+.012*np.sin(2*np.pi*5.5*t)*np.minimum(1,t*3))*(1-drop*np.clip(t/d-.25,0,1));p=ph(f);wah=.5+.5*np.sin(2*np.pi*(4.5 if drop else 1/d/2)*t)
    return sum(np.sin(k*p)/k*(wah if k>2 else 1) for k in range(1,9))*env(t,d,.03,.07)
save('fail',np.concatenate([trom(233,.27),trom(220,.27),trom(208,.27),trom(196,.8,.09)]),.55)
t=T(1.0);o=int(.09*R);b=lambda f,t:sum(np.sin(2*np.pi*f*k*t)*np.exp(-t*(5+2*k))/k for k in(1,2.76,5.4));x=b(1568,t);x2=b(2093,t);y=x.copy()*.7;y[o:]+=x2[:-o];y[:900]+=rng.standard_normal(900)*.4*np.exp(-np.arange(900)/200);save('cash',y,.55)
t=T(.12);save('pop',np.sin(ph(350+1500*t/.12))*np.exp(-t*28),.7)
