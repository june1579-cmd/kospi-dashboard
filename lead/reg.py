# -*- coding: utf-8 -*-
"""태양·그림자 — 등록 패턴의 앞으로 검증 (2026-12-13 사용자 요청 "상위 태양 3개와 상위 그림자 3개로 매수·매도 패턴 제작")

2026-12-13 탐색: 태양 셋(SK스퀘어·SK하이닉스·KB금융)과 그림자 셋(삼성전자우·현대차우·현대차2우B)으로 16,758 가지 꼴을 만들어
  앞 60%(2025-12-15~2026-07-24)에서 찾고 → 가운데 20%(~2026-09-30)로 거르고 → 마지막 20%(2026-10-01~12-10)로 한 번 시험했다.
  · 미리 정한 방식으로 뽑은 꼴은 마지막 시험에서 손실이었다(둘 다 이익이던 48개 가운데 7개만 이익).
  · 그 뒤 세 구간을 다 놓고 보니 '오전에 태양 셋이 크게 빠진 뒤 사서 60분 드는 꼴'이 세 구간 모두 이익이었다. 다만 이것은 결과를 본 뒤에 고른 것이라
    그 숫자는 증거가 되지 못한다. 그래서 꼴을 여기에 못 박아 두고(아래 RULE), 2026-12-11 뒤에 더해지는 날의 성적만 '등록 뒤'로 따로 센다.
  · 그림자 셋을 사는 꼴은 1,576개 모두 비용을 빼면 손실이었다(거래세 0.20% + 호가) — 등록하지 않는다.
이 파일의 RULE 은 고치지 않는다(고치면 '등록 뒤' 성적이 뜻을 잃는다). 등급 문턱은 lead/rules.json 의 gate 를 읽기만 한다. 주문은 내지 않는다.

  python lead/reg.py --bars _ld/bars --fut _rb/bars/fut --out docs/lead/data     → lead.json 에 'reg' 를 더해 다시 적는다
"""
import argparse, csv, glob, gzip, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import core as C

REGISTERED = '2026-12-13'; SEEN_LAST = '20261210'          # 이 날까지는 꼴을 고를 때 본 자료
SUN = ['402340', '000660', '105560']; SUN_NAMES = ['SK스퀘어', 'SK하이닉스', 'KB금융']
RULE = dict(m=20, z=1.5, t_from=5, t_to=90, hold=60, window=20)   # 09:05~10:30 에 태양 셋 평균의 20분 등락이 평소 크기의 −1.5배 이하 → 다음 분 시가에 사서 60분 뒤 시가에 판다
TARGETS = [('futL', '코스피200 선물 매수', 'fut'), ('lev', 'KODEX 레버리지 매수', 'etf')]
ETF_CODE = {'lev': '122630'}; NT = 380
GRID = [h * 100 + m for h in range(9, 16) for m in range(60) if 900 <= h * 100 + m <= 1519]


def tick(p, kind):
    p = np.asarray(p, dtype=float)
    return np.where(p < 2000, 1.0, 5.0) if kind == 'etf' else np.full(p.shape, 0.05)


def trades(op, ts, h, kind, cost):
    """ts 칸에서 결정 → ts+1 칸 시가(+호가 1칸)에 사서 ts+1+h 칸 시가(−호가 1칸)에 판다 → (순수익률 %, 비용 전 %)"""
    c = cost[kind]; a = op[ts + 1]; b = op[ts + 1 + h]; s = c['slip_ticks']
    net = 100.0 * ((b - s * tick(b, kind)) / (a + s * tick(a, kind)) - 1.0) - 2.0 * c['fee_pct'] - c['sell_tax_pct']
    return net, 100.0 * (b / a - 1.0)


def load_fut(dirp):
    """reach-bars 선물 1분봉 → {날짜: 시가 배열(380)} (거래가 가장 많은 월물, 봉이 없는 분 = 직전 종가)"""
    by = {}
    for f in sorted(glob.glob(os.path.join(dirp, '*.csv.gz'))):
        with gzip.open(f, 'rt', encoding='utf-8') as fh:
            for r in csv.DictReader(fh):
                try: by.setdefault(r['date'].replace('-', ''), {}).setdefault(r['code'], []).append((int(r['time'][:4]), float(r['o']), float(r['c']), float(r['v'] or 0)))
                except Exception: pass
    out = {}
    for d, codes in by.items():
        top = max(codes, key=lambda k: sum(x[3] for x in codes[k])); m = {}
        for hm, o, c_, _v in codes[top]: m.setdefault(hm, (o, c_))
        cl = np.array([m[g][1] if g in m else np.nan for g in GRID]); o = np.array([m[g][0] if g in m else np.nan for g in GRID])
        if not np.isfinite(cl).any(): continue
        idx = np.where(np.isfinite(cl), np.arange(NT), -1); idx = np.maximum.accumulate(idx); cf = np.where(idx >= 0, cl[np.maximum(idx, 0)], np.nan)
        first = int(np.argmax(np.isfinite(cl))); cf[:first] = cl[first]
        prev = np.concatenate([[np.nan], cf[:-1]]); o = np.where(np.isfinite(o), o, prev)
        if not np.isfinite(o[0]): o[0] = o[np.argmax(np.isfinite(o))]
        ix = np.where(np.isfinite(o), np.arange(NT), NT); ix = np.minimum.accumulate(ix[::-1])[::-1]; o = np.where(np.isfinite(o), o, o[np.minimum(ix, NT - 1)])
        out[d] = o
    return out


def stats(tr, gate):
    """tr = [(날짜, 순, 비용 전)]"""
    if not tr: return dict(n=0, days=0, mean=None, gross=None, hit=None, sum=0.0, worst_day=None, p=None)
    v = np.array([x[1] for x in tr]); by = {}
    for d, a, _g in tr: by.setdefault(d, []).append(a)
    day = np.array([sum(x) for x in by.values()])
    return dict(n=int(len(v)), days=len(by), mean=round(float(v.mean()), 4), gross=round(float(np.mean([x[2] for x in tr])), 4), hit=round(100.0 * float((v > 0).mean()), 1),
                sum=round(float(v.sum()), 2), worst_day=round(float(day.min()), 2), p=round(float(C.boot_p(by, gate['boot'], gate['seed'])), 4))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--bars', required=True); ap.add_argument('--fut', required=True); ap.add_argument('--out', required=True); a = ap.parse_args()
    rules = json.load(open(os.path.join(HERE, 'rules.json'), encoding='utf-8')); cost = rules['cost']; gate = rules['gate']
    fut = load_fut(a.fut); m = RULE['m']; W = RULE['window']; days = []
    for f in sorted(glob.glob(os.path.join(a.bars, '*', '*.npz'))):
        z = np.load(f); date = str(z['date']); codes = [str(c) for c in z['codes']]; rows = [codes.index(c) for c in SUN if c in codes]
        S = None; ss = n = 0.0
        if len(rows) >= 2:
            S = np.mean([C.roll(C.logret(z['px'][i][:NT].astype(float)), m) for i in rows], axis=0); w = S[5:]; ss = float((w ** 2).sum()); n = float(len(w))
        ec = [str(c) for c in z['etf_codes']]
        days.append(dict(date=date, S=S, ss=ss, n=n, op={'futL': fut.get(date), 'lev': (z['etf_op'][ec.index(ETF_CODE['lev'])][:NT].astype(float) if ETF_CODE['lev'] in ec else None)}))
    TR = {k: [] for k, _l, _kd in TARGETS}; h = RULE['hold']
    for i in range(W, len(days)):
        d = days[i]; nn = sum(x['n'] for x in days[i - W:i])
        if d['S'] is None or nn < 100: continue
        sg = float(np.sqrt(sum(x['ss'] for x in days[i - W:i]) / nn)); zz = d['S'] / sg
        ts0 = [t for t in range(RULE['t_from'], RULE['t_to'] + 1) if zz[t] <= -RULE['z'] and t + 1 + h < NT]
        ts = np.array(C.no_overlap(ts0, h), dtype=int)
        if not len(ts): continue
        for k, _l, kind in TARGETS:
            op = d['op'][k]
            if op is None: continue
            net, raw = trades(op, ts, h, kind, cost)
            for t, a_, b_ in zip(ts, net, raw):
                if np.isfinite(a_): TR[k].append((d['date'], float(a_), float(b_), '%02d:%02d' % (9 + (t + 1) // 60, (t + 1) % 60)))
    items = []
    for k, label, _kd in TARGETS:
        before = [x[:3] for x in TR[k] if x[0] <= SEEN_LAST]; after = [x for x in TR[k] if x[0] > SEEN_LAST]; sb = stats(before, gate); sa = stats([x[:3] for x in after], gate)
        if sa['n'] == 0: grade = '검증 전'
        elif sa['n'] >= gate['min_test_trades'] and sa['days'] >= gate['min_test_days']: grade = '통과' if (sa['mean'] > 0 and sa['p'] < gate['p']) else ('미달' if sa['mean'] <= 0 else '관찰')
        else: grade = '검증 중'
        items.append(dict(id=k, label=label, before=sb, after=sa, grade=grade, need=int(gate['min_test_trades']), last=[[x[0], x[3], round(x[1], 3)] for x in after[-20:]]))
        print(label, '· 등록 전', sb, '· 등록 뒤', sa, '→', grade, flush=True)
    reg = dict(registered=REGISTERED, seen_last=SEEN_LAST, suns=SUN_NAMES, rule=RULE,
               rule_text='09:05~10:30 사이에 태양 셋(SK스퀘어·SK하이닉스·KB금융) 평균의 20분 등락이 평소 크기(앞 20거래일)의 −1.5배 이하로 빠지면, 다음 분 시가에 사서 60분 뒤 시가에 판다. 들고 있는 동안 나온 신호는 버린다.',
               how='2026-12-13 탐색에서 16,758 가지 꼴 가운데 고름. 미리 정한 방식으로 뽑은 꼴은 마지막 시험(2026-10-01~12-10)에서 손실이었고, 이 꼴은 세 구간 결과를 다 본 뒤에 고른 것이라 등록 전 숫자는 증거가 아니다. 등록 뒤 성적만 본다.',
               caution='등록 전 이익의 70%가 다섯 날에서 나왔고, 가장 나쁜 날은 선물 기준 −4.7%였다. 2025-12~2026-12 는 지수가 크게 오른 해였다.',
               grade_text='검증 전 = 등록 뒤 거래 없음 / 검증 중 = %d건·%d일이 차기 전 / 통과 = 다 찬 뒤 평균 순수익률 0 초과·p<%s / 관찰 = 0 초과지만 p 가 모자람 / 미달 = 0 이하' % (gate['min_test_trades'], gate['min_test_days'], gate['p']),
               items=items)
    p = os.path.join(a.out, 'lead.json'); j = json.load(open(p, encoding='utf-8')); j['reg'] = reg
    json.dump(j, open(p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('lead.json 에 등록 패턴', len(items), '개 적음')


if __name__ == '__main__':
    main()
