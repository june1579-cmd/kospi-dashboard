# 연구 R-57(2026-12-31): 10:00 에 여는 날 연구소 에이전트가 무엇을 언제 거래하나 — 시험 가지에서만 돈다(아무것도 저장하지 않음)
#   ① 지난 늦은 개장 이틀의 지금 설정·도전자·모든 꼴의 거래  ② 그 이틀을 빼고 다시 매긴 등급  ③ 12월 날을 '10:00 개장처럼' 바꿔 돌려 본 것  ④ 연 지 15분·75분 외국인 부호
import json
import numpy as np
LATE = ('2026-01-02', '2026-11-19'); S0 = 9 * 3600 + 45 * 60; S1 = 10 * 3600


def slim(t): return [t['date'], t['inst'], t['side'], t['t_in'], t['t_out'], round(t['net'], 3), t['name'], (t.get('note') or '')[:140]]


def rebase(r, s0):
    if r is None: return None
    ts, q = r; i = int(np.searchsorted(ts, s0, 'right')) - 1; b = q[i] if i >= 0 else 0.0
    return ts, np.where(ts < s0, 0.0, q - b)


def run(X, dates, R, A, prior, ctr, frm_of_all, grades):
    out = dict(late={}, late_all={}, regrade={}, sim={}, sign=[], bad=[])
    # ①
    for a in A.AGENTS:
        out['late'][a['id']] = [slim(t) for t in ctr.get(a['id'], []) if t['date'] in LATE]
        seen = set(); cnt = 0; ex = []
        for p in A.variants(a):
            for t in R.trades_of(X, a, p, LATE):
                k = (t['date'], t['inst'], t['side'], t['t_in'], t['t_out'])
                if k in seen: continue
                seen.add(k); cnt += 1; lim = 94500 if t['inst'] in ('FUT', 'OPT') or t['inst'].startswith('SFUT') else 180000 if t['inst'] == 'NFUT' else 100000
                if t['t_in'] < lim: out['bad'].append([a['id'], '지난 이틀'] + slim(t))
                if len(ex) < 6: ex.append(slim(t))
        out['late_all'][a['id']] = dict(n=cnt, ex=ex)
    # ②
    ds = [d for d in dates if d not in LATE]
    for a in A.AGENTS:
        if a.get('base'): continue
        aid = a['id']; fn = (lambda a__: lambda p: [t for t in R.trades_of(X, a__, p, ds)])(a)
        inf, _, np_, _ = R.evolve(X, aid, A.variants(a), fn, prior[aid], ds, frm_of=frm_of_all(aid))
        g0 = grades.get(aid) or {}
        out['regrade'][aid] = dict(g0=g0.get('grade'), g1=inf['grade'], n0=g0['champ']['all'].get('n'), n1=inf['champ']['all'].get('n'), s0=g0['champ']['all'].get('sum'), s1=inf['champ']['all'].get('sum'),
                                   m0=g0['champ']['test'].get('mean'), m1=inf['champ']['test'].get('mean'), chal_same=((g0.get('chal') or {}).get('params') == (inf.get('chal') or {}).get('params')), promo=bool(np_))
    # ④
    days = [d for d in dates if d >= '2026-12-02' and X.flow(d) is not None]
    for d in [d for d in dates if d >= '2026-11-26']:
        fl = X.flow(d)
        if fl is None: continue
        at = lambda s: A.A10.sig_at(fl[0], fl[1], s)
        out['sign'].append([d, at(9 * 3600), at(10 * 3600), at(9 * 3600 + 24 * 60), at(36540)])
    # ③ — 원래 거래를 먼저, 그다음 자료를 바꿔 다시
    ag = [a for a in A.AGENTS]
    orig = {a['id']: {d: R.trades_of(X, a, prior[a['id']], [d]) for d in days} for a in ag}
    f0, fx0 = X.flow, X.flowx; th0 = X.theme
    for d in days:
        for k, cut in (('etf', 100000), ('etfx', 100000), ('stk', 100000), ('fut', 94500), ('sfut', 94500)):
            g = X.B.get(k, {}).get(d)
            if g is not None: X.B[k][d] = g[g['t'] >= cut]
        X.B.get('nxp', {}).pop(d, None)
        m = X.O._month(d[:7])
        if d in m: m[d] = m[d][m[d]['t'] >= 94500]
    X._day.clear(); X.O._day.clear(); X.O._pick.clear(); X.__dict__.pop('_mine', None)
    X.flow = lambda d: rebase(f0(d), S0) if d in days else f0(d)
    X.flowx = lambda d, suf, col: rebase(fx0(d, suf, col), S1 if suf == '_prog' else S0) if d in days else fx0(d, suf, col)
    def th(d):
        g = th0(d); return g[g['t'] >= '10:00'] if (g is not None and d in days) else g
    X.theme = th
    for a in ag:
        aid = a['id']; c = dict(same=0, shift=0, rest=0, flip=0, new=0, none=0, other=0); ex = []
        for d in days:
            n = R.trades_of(X, a, prior[aid], [d]); o = orig[aid][d]
            for t in n:
                lim = 94500 if t['inst'] in ('FUT', 'OPT') or t['inst'].startswith('SFUT') else 180000 if t['inst'] == 'NFUT' else 160000 if t['inst'].startswith('STKN') else 100000
                if t['t_in'] < lim: out['bad'].append([aid, '흉내'] + slim(t))
            ko = sorted((t['inst'], t['side'], t['t_in']) for t in o); kn = sorted((t['inst'], t['side'], t['t_in']) for t in n)
            so = {t['dir'] for t in o}; sn = {t['dir'] for t in n}
            r = 'none' if not o and not n else 'same' if ko == kn else 'rest' if o and not n else 'new' if n and not o else 'flip' if so.isdisjoint(sn) else 'shift' if [k[:2] for k in ko] == [k[:2] for k in kn] else 'other'
            c[r] += 1
            if r in ('flip', 'new', 'shift', 'other') and len(ex) < 4: ex.append([r, [slim(t) for t in o][:2], [slim(t) for t in n][:2]])
        out['sim'][aid] = dict(c, ex=ex)
    out['days'] = days; out['notes'] = X.notes[-30:]
    json.dump(out, open('/tmp/after10_dry.json', 'w'), ensure_ascii=False)
    print('R-57 끝: 이틀 거래', sum(len(v) for v in out['late'].values()), '· 흉내 낸 날', len(days), '· 열리기 전 거래', len(out['bad']), flush=True)
    for aid, c in out['sim'].items(): print('R-57', aid, {k: v for k, v in c.items() if k != 'ex' and v}, flush=True)
