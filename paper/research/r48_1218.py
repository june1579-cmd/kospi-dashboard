import json,math,statistics as st,sys
P=json.load(open(sys.argv[1]))
A={a['id']:a for a in P['agents']}
cal=[d for d,_ in A['base_long']['eq']]
LIVE='2026-12-07'
def daily(a):
    e=a['eq']; out={}; prev=0.0
    for d,c in e:
        out[d]=round(c-prev,6); prev=c
    return out
# trades per day: eq has one point per traded day; number of trades per day unknown -> use recent? approximate n trades = days traded (multi-trade agents: stocks/theme etc.)
def windows(a):
    dly=daily(a); cut=a['cut']
    days=[d for d in cal if d>=cut and d<LIVE]
    W=[]
    for i in range(0,len(days)-9,10):
        ds=days[i:i+10]; v=[dly[d] for d in ds if d in dly]
        W.append((ds[0],len(v),sum(v)))
    return W
NOSKILL=['base_long','base_short','base_rand','opt_long','opt_short']
res={'noskill':{},'pairs':{}}
tot=[0,0]
for k in NOSKILL:
    W=windows(A[k]); ok=sum(1 for _,n,s in W if n>=5 and s>0)
    res['noskill'][k]=dict(windows=len(W),pass_=ok,rate=round(ok/len(W)*100,1) if W else None)
    tot[0]+=ok; tot[1]+=len(W)
res['noskill_all']=dict(pass_=tot[0],windows=tot[1],rate=round(tot[0]/tot[1]*100,1))
# persistence across real agents (non-baselines)
pp=[0,0]; fp=[0,0]; per={}
for k,a in A.items():
    if a['grade'] in('견줄 대상',) or not a.get('eq'): continue
    W=windows(a)
    for (d1,n1,s1),(d2,n2,s2) in zip(W,W[1:]):
        if n2==0: continue
        if n1>=5 and s1>0: pp[0]+=s2>0; pp[1]+=1
        else: fp[0]+=s2>0; fp[1]+=1
    per[k]=len(W)
r1=pp[0]/pp[1]*100 if pp[1] else None; r0=fp[0]/fp[1]*100 if fp[1] else None
res['persist']=dict(after_pass=f"{pp[0]}/{pp[1]}",after_pass_rate=round(r1,1),after_fail=f"{fp[0]}/{fp[1]}",after_fail_rate=round(r0,1),diff_pp=round(r1-r0,1),pairs=pp[1]+fp[1])
# also stricter: next-window 'pass' (n>=5 & s>0)
# analytic
Phi=lambda x:0.5*(1+math.erf(x/math.sqrt(2)))
an=[]
for k,a in A.items():
    c=a.get('champ') or {}; t=c.get('test') or {}
    if not t or not t.get('n') or a['grade']=='견줄 대상': continue
    dly=daily(a); v=[dly[d] for d in cal if d>=a['cut'] and d<LIVE and d in dly]
    if len(v)<20: continue
    mu=st.mean(v); sd=st.pstdev(v); n_per10=len(v)/len([d for d in cal if d>=a['cut'] and d<LIVE])*10
    if n_per10<1: continue
    p0=0.5; p1=Phi(math.sqrt(n_per10)*mu/sd) if sd>0 else None
    an.append((k,len(v),round(mu,3),round(sd,2),round(n_per10,1),round(p1*100,1)))
res['analytic']=sorted(an,key=lambda x:-x[5])
# what mean per day needed for 80% pass with sd typical
sds=[x[3] for x in an]; sdm=st.median(sds)
res['need_mu_for_80pct']=dict(median_sd=sdm,mu=round(0.8416*sdm/math.sqrt(10),3))
# live cross-section (report only)
xs=[]
for k,a in A.items():
    for kind in('champ','chal'):
        c=a.get(kind) or {}; f=c.get('fwd'); t=c.get('test') or {}
        if f and f['n']>=5 and t.get('mean') is not None and a['grade']!='견줄 대상': xs.append((t['mean'],f['sum'],k+':'+kind))
def rank(v):
    s=sorted(range(len(v)),key=lambda i:v[i]); r=[0]*len(v)
    for j,i in enumerate(s): r[i]=j
    return r
ra=rank([x[0] for x in xs]); rb=rank([x[1] for x in xs]); n=len(xs)
rho=1-6*sum((p-q)**2 for p,q in zip(ra,rb))/(n*(n*n-1))
res['live_xs']=dict(n=n,spearman=round(rho,3))
okm=[x for x in xs]; 
print(json.dumps(res,ensure_ascii=False,indent=1))
