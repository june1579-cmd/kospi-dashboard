# 모의투자 연구소 — '10시 이후 선물' 창에 코스피200 선물의 그날 기록을 저녁 계산(21:11) 전에 먼저 보이는 자료(2026-12-28 사용자 "장마감은 15:30 인데 늦게 하는 이유는?").
#   paper/top10.py(워크플로 paper-top, 평일 16:50)가 부른다. 그날 하루치(방향 · 들어간 값 · 나오는 법마다의 결과 · 1분 그래프 · 조건 자료)를 정식 함수(after10.build · a10p.one_day)에 정식과 같은 자료를 넣어 그대로 얻는다 — 정의를 새로 만들지 않는다.
#   만드는 것: docs/paper/data/early.json 하나. 창은 정식 자료(after10.json)에 그 날이 아직 없을 때만 이것을 끼워 보이고(화면 코드 a10eIn), 정식 계산이 그 날을 적으면 쓰지 않는다.
#   보기 전용: 장부·에이전트·판정·12-28 부터의 날마다 기록(paper/state)·카카오톡을 건드리지 않음. 한국투자·KRX 호출 없음, 주문 없음.
#   2026-12-29 부터 10:09 결정의 같은 기록도 'b' 에 함께 넣는다(사용자 요청 "교차 검증할것이기에 같은 비중" — paper/after10.build9).
#   삼성전자·삼성전자 주식선물은 한국투자 1분봉이 저녁 계산 때 들어와 여기에는 없다(창에는 '저녁 9시 20분쯤'이라고 적힌다).
import json, os
from paper import a10lib as L, a10p as P, after10 as O, agents as A

VER = 1
NEED = {'': '15:45', '_x': '15:45', '_prog': '15:45', '_money': '15:45'}      # 그날 기록(선물 투자자별 · 주식선물 · 프로그램 · 돈의 흐름)이 적어도 이 시각까지 올라와 있어야 그날을 셈한다


def upto(X, d, sfx):
    """그날 기록 파일의 마지막 시각(HH:MM). 없으면 None"""
    p = os.path.join(X.flow_dir, 'flow', d[:7], d + sfx + '.csv')
    if not os.path.exists(p): return None
    with open(p, 'rb') as f: f.seek(0, 2); n = f.tell(); f.seek(max(0, n - 8192)); q = f.read().decode('utf-8', 'ignore').strip().split('\n')
    return q[-1][:5] if len(q) > 1 and q[-1][2:3] == ':' else None


def ready(X, d):
    """그날 것을 지금 셈해도 되나: 선물 1분봉이 들어왔고 네 기록이 모두 장 끝까지 올라와 있음 → (참·거짓, 까닭)"""
    if d not in X.B['fut'] or d not in X.B['etf']: return False, '선물 1분봉이 아직 없음'
    t = {k: upto(X, d, k) for k in NEED}; bad = [f'{k or "선물"} {t[k]}' for k, v in NEED.items() if t[k] is None or t[k] < v]
    return not bad, ('아직 다 올라오지 않은 기록: ' + ' · '.join(bad)) if bad else '네 기록 모두 장 끝까지 있음 ' + ' · '.join(f'{k or "선물"} {v}' for k, v in t.items())


def one(X, dates, live_from, now):
    """dates 의 마지막 날 하루치(정식 창 자료와 같은 꼴) 와, 앞 날들의 정식 꼴 거래 줄"""
    d = dates[-1]; doc, days = O.build(X, dates, now, {}, {a['id']: live_from for a in A.A10_AGENTS}, [], []); t = doc['targets'][0]; s = days['days'].get(d) or {}; p = P.one_day(X, d)
    rec = t['days'][-1] if t['days'] and t['days'][-1]['d'] == d else None
    b = doc.get('b'); r9 = b['targets'][0]['days'] if b else []; e9 = None if not b else dict(sig=b['sig'].get(d), sub=b['sub'].get(d), vol10=b['vol10'].get(d), rec=r9[-1] if r9 and r9[-1]['d'] == d else None)
    try: p9 = P.one_day(X, d, L.TM9) if e9 else None       # 10:09 결정의 조건 자료(연구 S-1229D) — 못 만들어도 나머지는 그대로
    except Exception as x: p9 = None; print('::warning::10:09 조건 자료를 만들지 못함 —', repr(x)[:200], flush=True)
    if p9: e9['p'] = dict(p9, t={'fut': p9['t']['fut']})
    return dict(ver=VER, built=now.strftime('%Y-%m-%d %H:%M KST'), d=d, sig=doc['sig'].get(d), sub=doc['sub'].get(d), vol10=doc['vol10'].get(d), until=doc['flow_until'].get(d), rec=rec, day={k: s[k] for k in ('f', 'fut') if k in s},
                p=None if p is None else dict(p, t={'fut': p['t']['fut']}), b=e9), t['days'], r9


def write(X, dates, now, out, say=print):
    """정식 자료에 아직 없는 날이면 early.json 을 쓴다. 쓰기 전에 지난 날들이 정식 기록과 모두 같은지 본다(다르면 쓰지 않음)"""
    off = json.load(open(os.path.join(out, 'after10.json'), encoding='utf-8')); d = dates[-1]
    if off['last'] >= d: say('코스피200 선물 먼저 보이기: 정식 기록에 이미 있음', off['last']); return None
    e, rows, r9 = one(X, dates, off['live_from'], now); bad, n = [], 0
    for a, z, w in ((off['targets'][0]['days'], rows, ''), (((off.get('b') or {}).get('targets') or [{}])[0].get('days') or [], r9, '10:09 ')):      # 10:00 과 10:09 를 똑같이 견준다
        was = {q['d']: q for q in a}; now_ = {q['d']: q for q in json.loads(json.dumps(z))}; bad += [w + k for k in was if k in now_ and was[k] != now_[k]]; n += sum(k in now_ for k in was)
    if bad: raise RuntimeError(f'지난 날 {n}일 가운데 정식 기록과 다른 날 {bad} — 쓰지 않음')
    e['chk'] = n; json.dump(e, open(os.path.join(out, 'early.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    c, c9 = ((q or {}).get('x', {}).get('close') for q in (e['rec'], (e['b'] or {}).get('rec'))); say('코스피200 선물 먼저 보이기:', d, '10:00', e['sig'], '· 종가까지', c and c[2], '· 10:09', (e['b'] or {}).get('sig'), '· 종가까지', c9 and c9[2], '· 지난 기록', n, '줄은 정식과 모두 같음'); return e
