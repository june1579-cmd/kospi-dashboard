# 연구 S-1227L 보조 — 10:00 전에 아는 다른 판의 방향(처음 설정)을 날마다 뽑아 파일로 적는다. 읽기만 한다(장부·상태·웹판 자료를 쓰지 않음).
#   값: 1 = 오름 쪽 · -1 = 내림 쪽 · 0 = 그날 신호 없음. 판이 생기기 전의 날은 나중에 자료로 되살린 값이다.
import argparse, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from paper import agents as A, a10x
from paper.core import Data
ap = argparse.ArgumentParser()
for k in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'lead', 'out'): ap.add_argument('--' + k, required=k in ('bars', 'out'), default=None)
a = ap.parse_args(); X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv, a.lead); AG = {q['id']: q for q in A.AGENTS}
MORE = [('kospi_vrp', 'VIX − 실현 변동성 신호'), ('lab', '연구소 통과 신호(콜벽)'), ('fpanic', '외국인 투매 신호'), ('reentry', '재진입 조합 상태'), ('labx', '연구소 다른 통과 조합')]
names = dict(a10x.BOARDS + MORE); calls = {k: {} for k in names}; err = {}
for d in X.dates:
    for k in names:
        q = AG.get(k)
        if q is None or 'dir' not in q: continue
        try: v = q['dir'](X, d, dict(q['default']))[0]
        except Exception as e: err[k] = repr(e)[:120]; v = 0
        if v in (1, -1): calls[k][d] = int(v)
json.dump(dict(names=names, calls=calls, default={k: AG[k]['default'] for k in names if k in AG}, days=[X.dates[0], X.dates[-1], len(X.dates)]), open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)
for k, n in names.items():
    c = calls[k]; print(k, n, '· 방향이 있는 날', len(c), '· 오름', sum(v > 0 for v in c.values()), '· 11-27 이후', sum(1 for d in c if d >= '2026-11-27'), '· 오류', err.get(k, '없음'))
