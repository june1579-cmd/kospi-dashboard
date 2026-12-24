# R-21 (2026-12-24): trend 실전 10건이 흐름 신호의 힘인가 장의 쏠림인가 — 실전 장부만 읽음(계산 없음, 자료 읽기)
import csv, json, sys
rows=[r for r in csv.DictReader(open('paper/ledger/live.csv')) if r['agent']=='trend' and r['date']>='2026-12-11']
out=[]; S={'trend':0,'long':0,'short':0}
for r in rows:
    d=int(r['dir']); g=float(r['gross']); c=float(r['cost']); fr=g/d  # 선물 09:00→15:15 비용 전(%)
    lo=fr-c; sh=-fr-c; net=float(r['net'])
    S['trend']+=net; S['long']+=lo; S['short']+=sh
    out.append(dict(date=r['date'],dir=d,fut_ret=round(fr,4),trend=net,long=round(lo,4),short=round(sh,4),note=r['note']))
nd={1:sum(1 for o in out if o['dir']==1),-1:sum(1 for o in out if o['dir']==-1)}
sw=sum(1 for a,b in zip(out,out[1:]) if a['dir']!=b['dir'])
best=max(S['long'],S['short'])
verdict='(a)' if (nd[1]>=3 and nd[-1]>=3 and S['trend']>best) else '(b)'
res=dict(n=len(out),days_long=nd[1],days_short=nd[-1],switches=sw,sum={k:round(v,2) for k,v in S.items()},best_uncond=round(best,2),verdict=verdict,rows=out)
# 12년(long.json)
try:
    L=json.load(open('docs/paper/data/long.json'))
    ag=(L.get('agents') or {})
    t=ag.get('trend') if isinstance(ag,dict) else next((a for a in ag if a.get('id')=='trend'),None)
    res['long_trend']=t
except Exception as e: res['long_err']=str(e)
json.dump(res,open('paper/research/r21_1224.json','w'),ensure_ascii=False,indent=1)
print(json.dumps({k:v for k,v in res.items() if k not in('rows','long_trend')},ensure_ascii=False))
for o in out: print(o)
