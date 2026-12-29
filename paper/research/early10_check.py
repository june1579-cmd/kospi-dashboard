# 확인 도구 — paper/early10.py 가 만드는 하루치가 정식 창 자료(after10.json · after10_days.json · a10p.json)와 같은지, 지난 날마다 '그날이 마지막 날'인 것처럼 잘라 넣어 견준다(2026-12-28).
#   python paper/research/early10_check.py --bars _bars/bars --pdata _pdata --flow _flow --theme _theme --deriv _deriv/deriv/data --lead _lead/bars
import argparse, json, os, sys
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from paper import early10 as E
from paper.core import Data

ap = argparse.ArgumentParser()
for q in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'lead'): ap.add_argument('--' + q, required=True)
a = ap.parse_args(); X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv, a.lead); now = datetime.now(timezone(timedelta(hours=9)))
J = lambda n: json.load(open(os.path.join(ROOT, 'docs', 'paper', 'data', n), encoding='utf-8')); O, S, P = J('after10.json'), J('after10_days.json')['days'], J('a10p.json'); P9 = (P.get('b') or {}).get('days') or {}; P = P['days']; W = {q['d']: q for q in O['targets'][0]['days']}
n = bad = 0; norm = lambda v: json.loads(json.dumps(v))
for d in sorted(O['sig']):
    e = norm(E.one(X, [x for x in X.dates if x <= d], O['live_from'], now)[0]); want = dict(rec=W.get(d), sig=O['sig'][d], sub=O['sub'].get(d), vol10=O['vol10'].get(d), until=O['flow_until'].get(d), day={k: v for k, v in S.get(d, {}).items() if k in ('f', 'fut')}, p=None if d not in P else dict(P[d], t={'fut': P[d]['t']['fut']}))
    if P9: want['b.p'] = None if d not in P9 else dict(P9[d], t={'fut': P9[d]['t']['fut']}); e['b.p'] = (e.get('b') or {}).get('p')      # 10:09 결정의 조건 자료(연구 S-1229D)
    dif = [k for k in want if e[k] != want[k]]; n += len(want); bad += len(dif); print(d, '10시', e['sig'], '· 종가까지', (((e['rec'] or {}).get('x') or {}).get('close') or [None] * 3)[2], '· 다른 칸', dif or 0, '· 자료', E.ready(X, d)[1], flush=True)
print('견준 칸', n, '· 다른 칸', bad); sys.exit(1 if bad else 0)
