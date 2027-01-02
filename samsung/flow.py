#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""시간대별 외국인·기관·개인 추정 — 시장 전체(코스피) 투자자별 실측 흐름을 쓰는 방식(2026-12-29).
전 방식(가집계 다섯 번 사이를 거래량대로 나누고, 14:30 뒤는 '마감 확정 − 14:30 가집계')의 문제 두 가지를 찾아 바꿨다.
  ① 가집계의 기관에는 증권사(금융투자)가 들어 있지 않다(한국투자 HTS [6440] 도움말). 확정의 기관에는 들어 있어서 하루치 금융투자가 통째로 14:30 뒤 몫이 됐다. 12/29 179종목: 기관 가집계는 확정의 35%(가운데값), 금융투자와의 상관 −0.05.
  ② 외국계 창구 합계는 매매 상위 5위 안 외국계만 더한 값이라, 새로 5위에 든 창구의 하루치가 그 순간 한꺼번에 더해진다(12/29 14:44 −58만주, 15:30 −73만주) → 두 시각의 차이는 그 사이의 매매가 아니다. 가집계의 외국인도 이 창구 수량을 더해 만든다.
새 방식: 거래소가 1분마다 내는 코스피 전체 투자자별 순매수(돈의 흐름 판 기록, KRX) × 삼성전자 몫(하루 값 회귀, 최근 60일까지) + 그날 확정과의 차이는 거래량대로. 외국인·기관·개인의 합이 0(확정 뒤에는 −기타법인)이 되게 오차만큼 나눠 맞춘다.
  외국인은 삼성전자 프로그램 순매수(통합, 분마다 실측)도 함께 쓴다(2026-12-30): 코스피 흐름만 쓰면 삼성전자에만 몰린 매매를 놓친다 — 12/30 09:17 삼성전자 프로그램 −92만주일 때 외국인 추정이 −16만주였다. 하루씩 빼고 맞혀 본 오차 60일 1,899 → 1,705억 · 120일 2,719 → 2,218억 · 250일 3,978 → 2,939억.
  누적(t) = Σ 몫 × 코스피 누적(t) [+ 몫 × 09:00 뒤 프로그램 누적(t)] + (확정 − 같은 식의 마지막 값) × 그때까지 거래량 비중.    모두 KRX 기준(넥스트레이드의 투자자별은 하루 합만 공개).
  ±: 세 값을 합 0 으로 맞춘 뒤의 하루 평균 오차(z) × 1.25 × √(확정 전 q · 확정 뒤 q(1−q)), q = 그 구간의 거래량 비중(확정 전에는 최근 20일 분별 거래량의 평균 모양 vs 로).
자료: samsung-data 가지 mk/날짜.json.gz(억원, 분마다) · kflow.json(몫·시험 결과 — 일별 묶음 daily.json.gz 의 kf 로도 들어감)."""
import csv, gzip, io, json, os
from datetime import datetime, timedelta, timezone

import requests

KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
REPO = os.environ.get('GITHUB_REPOSITORY') or 'june1579-cmd/kospi-dashboard'
FIRST = '2026-12-03'                       # 돈의 흐름 분 기록이 시작된 날
COLS = ['m', 'frg', 'ind', 'scrt', 'ivpe', 'fund', 'oth', 'corp', 'pgk', 'pgn']
SRC = {'frg': 'kospi_외국인', 'ind': 'kospi_개인', 'scrt': 'kospi_금융투자', 'ivpe': 'kospi_투신·사모', 'fund': 'kospi_연기금', 'oth': 'kospi_보험·은행·기타금융', 'corp': 'kospi_기타법인', 'pgk': 'prog_kospi_krx', 'pgn': 'prog_kospi_nxt'}
INS = ('scrt', 'ivpe', 'fund', 'oth')
SAM = {'frg': ('n_frgn_reg', 'n_frgn_nreg'), 'ind': ('n_prsn',), 'scrt': ('n_scrt',), 'ivpe': ('n_ivtr', 'n_pe'), 'fund': ('n_fund',), 'oth': ('n_bank', 'n_insu', 'n_mrbn'), 'corp': ('n_etc_corp', 'n_etc_orgt')}      # 투자자 12구분(백만원)
GR = ('frg', 'ins', 'ind')
O, C = 540, 931                            # 정규장 09:00 ~ 15:30 봉까지


def fnum(v):
    try: return float(str(v).replace(',', '').strip())
    except (TypeError, ValueError): return None


def load_csv(p):
    if not os.path.exists(p): return []
    with open(p, encoding='utf-8', newline='') as f: return list(csv.DictReader(f))


def load_mk(sd, d):
    try: return json.load(gzip.open(os.path.join(sd, 'mk', d + '.json.gz'), 'rt', encoding='utf-8'))
    except (OSError, ValueError): return None


def fetch(sd, log=print):
    """돈의 흐름 분 기록(intraday-flow 가지) → mk/날짜.json.gz. 끝까지(19:50) 받은 날은 다시 받지 않고, 모자란 날은 최근 사흘만 다시 받는다."""
    import ghread                          # 공개 주소로 못 읽을 때의 예비 길(2027-01-02)
    os.makedirs(os.path.join(sd, 'mk'), exist_ok=True); s = requests.Session(); s.headers.update({'User-Agent': 'samsung-daily'}); today = now().strftime('%Y-%m-%d')
    ds = sorted({r['date'] for r in load_csv(os.path.join(sd, 'daily', 'price.csv')) if r['date'] >= FIRST} | ({today} if now().hour >= 20 and now().weekday() < 5 else set())); n = 0
    for i, d in enumerate(ds):
        j = load_mk(sd, d)
        if j and (j['last'] >= 1190 or i < len(ds) - 3): continue
        p = f'flow/{d[:7]}/{d}_money.csv'; r = ghread.again(s.get(f'https://raw.githubusercontent.com/{REPO}/intraday-flow/{p}', timeout=60), 'intraday-flow', p)
        if r.status_code != 200: log(f'  {d} 코스피 투자자 분 기록 없음({r.status_code})'); continue
        rows = []
        for x in csv.DictReader(io.StringIO(r.content.decode('utf-8'))):
            t = str(x.get('ts') or ''); v = [fnum(x.get(SRC[c])) for c in COLS[1:]]
            if len(t) >= 5 and v[0] is not None: rows.append([int(t[:2]) * 60 + int(t[3:5])] + v)
        if not rows: log(f'  {d} 투자자 칸이 비어 있음'); continue
        rows.sort(key=lambda q: q[0]); obj = {'date': d, 'src': '돈의 흐름 분 기록(한국투자 시장별 투자자 — 코스피, KRX)', 'unit': '억원', 'cols': COLS, 'rows': rows, 'last': rows[-1][0]}
        with gzip.GzipFile(os.path.join(sd, 'mk', d + '.json.gz'), 'wb', mtime=0) as f: f.write(json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
        n += 1
    log(f'  코스피 투자자 분 기록: 새로 {n}일 · 모두 {len(os.listdir(os.path.join(sd, "mk")))}일'); return n


def corr(x, y):
    n = len(x)
    if n < 3: return None
    mx, my = sum(x) / n, sum(y) / n; a = sum((p - mx) * (q - my) for p, q in zip(x, y)); b = sum((p - mx) ** 2 for p in x) * sum((q - my) ** 2 for q in y)
    return a / b ** .5 if b > 0 else None


def slope(x, y): b = sum(p * p for p in x); return sum(p * q for p, q in zip(x, y)) / b if b else 0.0


def solve2(a, b, y):
    """y = p·a + q·b (원점을 지나는 최소제곱)"""
    aa, bb, ab = sum(v * v for v in a), sum(v * v for v in b), sum(u * v for u, v in zip(a, b)); ay, by = sum(u * v for u, v in zip(a, y)), sum(u * v for u, v in zip(b, y)); d = aa * bb - ab * ab
    return ((ay * bb - by * ab) / d, (by * aa - ay * ab) / d) if d else (0.0, 0.0)


def drop(v, i): return v[:i] + v[i + 1:]


def stat(y, e): n = len(y); return {'mae': round(sum(map(abs, e)) / n), 'mag': round(sum(map(abs, y)) / n), 'dir': sum(1 for t, z in zip(y, e) if (t - z) * t > 0), 'n': n}


def fit(sd, keep=60):
    """삼성전자 하루 순매수(억원)를 코스피 하루 순매수로 — 몫과, 하루씩 빼고 맞혀 본 평균 오차(mae)·방향(dir).
    외국인: 코스피 외국인 + 삼성전자 프로그램(통합, 실측) 두 가지로(2026-12-30 — 하루씩 빼고 오차가 60일 10% · 120일 18% · 250일 26% 줄었음). 프로그램 기록이 없는 날은 코스피만 쓰는 몫(b1·mae1).
    개인: 코스피 개인. 둘 다 최근 60거래일(일별 자료). 기관: 금융투자·투신·사모·연기금·보험 등을 따로(코스피 세부는 분 기록이 있는 2026-12-03~). 기관의 오차는 60일 한 덩어리로 잰 값과 견줘 큰 쪽."""
    inv = {r['date']: r for r in load_csv(os.path.join(sd, 'daily', 'inv12.csv'))}; ko = {r['date']: r for r in load_csv(os.path.join(sd, 'daily', 'kospi_inv.csv'))}; mt = {r['date']: r for r in load_csv(os.path.join(sd, 'daily', 'mkt.csv'))}; px = {r['date']: r for r in load_csv(os.path.join(sd, 'daily', 'price.csv'))}
    sam = lambda d, g: sum(fnum(inv[d].get(k)) or 0 for q in (INS if g == 'ins' else (g,)) for k in SAM[q]) / 100
    X, Y = [], []
    for d in sorted(x for x in inv if x >= FIRST)[-keep:]:
        j = load_mk(sd, d)
        if not j or j['last'] < 945: continue
        x = dict(zip(j['cols'], j['rows'][-1])); y = {g: sam(d, g) for g in SAM}
        if not any(y.values()): continue
        X.append({**x, 'date': d}); Y.append(y)
    n = len(X)
    if n < 8: return None
    b = {g: slope([x[g] or 0 for x in X], [y[g] for y in Y]) for g in SAM}; out = {}
    for g, sub in [(g, (g,)) for g in INS + ('corp',)] + [('ins', INS)]:
        tot = [sum(y[q] for q in sub) for y in Y]; e = [tot[i] - sum(slope([x[q] or 0 for x in drop(X, i)], [y[q] for y in drop(Y, i)]) * (X[i][q] or 0) for q in sub) for i in range(n)]
        out[g] = {'b': round(b[g], 4) if g in b else None, 'r': round(corr([sum(b[q] * (x[q] or 0) for q in sub) for x in X], tot) or 0, 3), **stat(tot, e)}
    D = [d for d in sorted(set(inv) & set(ko)) if any(sam(d, g) for g in ('frg', 'ins', 'ind'))][-keep:]; a = {g: [fnum(ko[d][g]) or 0 for d in D] for g in GR}; y = {g: [sam(d, g) for d in D] for g in GR}
    p = {g: [slope(drop(a[g], i), drop(y[g], i)) * a[g][i] for i in range(len(D))] for g in GR}; err = lambda g, q: [u - v for u, v in zip(y[g], q)]                       # p = 그날을 빼고 맞힌 값
    for g in GR:
        s1 = stat(y[g], err(g, p[g]))
        if g == 'ins': out[g]['mae60'] = s1['mae']; out[g]['mae'] = max(out[g]['mae'], s1['mae']); continue
        out[g] = {'b': round(slope(a[g], y[g]), 4), 'r': round(corr(a[g], y[g]) or 0, 3), **s1}
    z = {'m': zero(y, p, {g: out[g]['mae'] for g in GR})}
    I = [i for i, d in enumerate(D) if d in mt and d in px and fnum(mt[d].get('pg_un')) is not None and fnum(px[d].get('v'))]
    if len(I) >= 30:
        c = {i: fnum(mt[D[i]]['pg_un']) * fnum(px[D[i]]['val']) / fnum(px[D[i]]['v']) / 1e8 for i in I}; A, C_, Y = [a['frg'][i] for i in I], [c[i] for i in I], [y['frg'][i] for i in I]; q = solve2(A, C_, Y); p2 = []
        for k in range(len(I)): u = solve2(drop(A, k), drop(C_, k), drop(Y, k)); p2.append(u[0] * A[k] + u[1] * C_[k])
        f1 = out['frg']; s2 = stat(Y, [u - v for u, v in zip(Y, p2)])
        if s2['mae'] < f1['mae']:
            out['frg'] = {'b': round(q[0], 4), 'bp': round(q[1], 4), 'r': round(corr([q[0] * u + q[1] * v for u, v in zip(A, C_)], Y) or 0, 3), **s2, 'b1': f1['b'], 'mae1': f1['mae']}
            z['p'] = zero({g: [y[g][i] for i in I] for g in GR}, {**{g: [p[g][i] for i in I] for g in GR}, 'frg': p2}, {g: out[g]['mae'] for g in GR})
    return {'n': n, 'first': X[0]['date'], 'last': X[-1]['date'], 'g': out, 'z': z}


def zero(y, p, mae):
    """맞힌 세 값을 합이 0 이 되게(오차 제곱에 비례해 나눠) 맞춘 뒤의 평균 오차(억원) — 화면의 ± 는 이 값으로 잰다. in = 하루 값이 ±(1.25배) 안에 든 비율(%)"""
    w = {g: mae[g] ** 2 / sum(v ** 2 for v in mae.values()) for g in GR}; n = len(y['frg']); s = [sum(p[g][i] for g in GR) for i in range(n)]
    e = {g: [abs(y[g][i] - p[g][i] + w[g] * s[i]) for i in range(n)] for g in GR}; m = {g: sum(v) / n for g, v in e.items()}
    return {**{g: round(v) for g, v in m.items()}, 'in': round(sum(x <= 1.25 * m[g] for g in GR for x in e[g]) / n / 3 * 100)}


def pg_ok(pg, upto):
    """프로그램 기록이 09:00 부터 upto 분까지 15분 넘는 빈 곳 없이 이어지는가"""
    t = [s // 60 for s, v in pg if v is not None]; a = [x for x in t if x <= O + 2]; q = [max(a)] + [x for x in t if O + 2 < x <= upto] if a else []
    return bool(q) and q[0] >= O - 15 and upto - q[-1] <= 15 and all(y - x <= 15 for x, y in zip(q, q[1:]))


class Day:
    """하루치 추정. F = {'frg','ins','ind'} 확정 순매수(주, KRX) 또는 None, px = 그날 평균가, V = {분: 거래량}, fpos = 확정이 담은 끝 분(마감 직후 값이면 945), pg = [(초, 프로그램 누적 주)]"""
    def __init__(self, mk, kf, V, px, F, fpos=None, pg=None):
        self.R = {c: [(r[0], r[i]) for r in mk['rows']] for i, c in enumerate(mk['cols']) if i}; self.b = {g: v['b'] or 0 for g, v in kf['g'].items() if g != 'ins'}; self.px = px; self.F = F; self.kf = kf
        self.vt = sum(v for m, v in V.items() if O <= m < C) or 1; self.V = V; self.end = fpos or mk['last']; self.mae = {g: kf['g'][g]['mae'] for g in GR}; fr = kf['g']['frg']
        self.pg = [(s, v) for s, v in pg or [] if v is not None] if fr.get('bp') and pg and pg_ok(pg, min(C - 1, mk['last'])) else None
        if fr.get('bp') and not self.pg: self.b['frg'] = fr['b1']; self.mae['frg'] = fr['mae1']                        # 프로그램 기록이 없는 날은 코스피만으로
        vv = {g: x ** 2 for g, x in self.mae.items()}; self.wt = {g: x / sum(vv.values()) for g, x in vv.items()}; self.z = kf['z']['p' if self.pg else 'm']

    def K(self, c, m, tol=5):
        """그 분이 시작될 때의 코스피 누적(앞 분의 값). 기록이 5분 넘게 비었으면 None(확인 불가)"""
        p = None
        for t, v in self.R[c]:
            if t >= m: break
            if v is not None: p = (t, v)
        return None if p is None or (m - 1 - p[0] > tol) else p[1]

    def P(self, m): return ([v for s, v in self.pg if s < m * 60] or [0.0])[-1]

    def M(self, g, m):                                    # 몫 × 코스피 누적 → 주(외국인은 + 몫 × 09:00 뒤 삼성전자 프로그램)
        s = 0.0
        for q in INS if g == 'ins' else (g,):
            k = self.K(q, m, 5 if m < C else 9999)
            if k is None: return None
            s += self.b[q] * k
        return s * 1e8 / self.px + (self.kf['g']['frg']['bp'] * (self.P(m) - self.P(O)) if g == 'frg' and self.pg else 0.0)

    def W(self, m): return sum(v for q, v in self.V.items() if O <= q < m) / self.vt

    def cum(self, m):
        """09:00 부터 m 분이 시작될 때까지의 누적 순매수(주) {'frg','ins','ind'} — m ≥ 931 이면 마감까지"""
        if m <= O: return {g: 0.0 for g in GR}
        close = m >= C; t = 951 if close else m; w = 1.0 if close else self.W(m); out = {}
        for g in GR:
            a = self.M(g, min(t, self.end + 1) if close else t)
            if a is None: return None
            if self.F: a += (self.F[g] - self.M(g, self.end + 1)) * w
            out[g] = a
        s = sum(out.values()) - (sum(self.F.values()) * w if self.F else 0.0); return {g: v - self.wt[g] * s for g, v in out.items()}      # 산 만큼 판 사람이 있으므로 합이 0(확정 뒤에는 기타법인 몫만큼, 거래량대로)

    def win(self, a, b):
        """a ~ b 분의 순매수와 대략의 오차"""
        x, y = self.cum(max(a, O)), self.cum(min(b, C))
        if x is None or y is None or b <= O or a >= C: return None
        q = self.W(min(b, C)) - self.W(max(a, O)) if self.F else shape(self.kf.get('vs'), min(b, C)) - shape(self.kf.get('vs'), max(a, O))
        e = {g: 1.25 * self.z[g] * (q * (1 - q) if self.F else q) ** .5 * 1e8 / self.px for g in x}
        return {g: (y[g] - x[g], e[g]) for g in x}


def day_inputs(sd, d):
    """처리된 하루치에서 분 거래량·평균가·확정 순매수를 꺼냄"""
    j = json.load(gzip.open(os.path.join(sd, 'd', d + '.json.gz'), 'rt', encoding='utf-8')); c = {k: i for i, k in enumerate(j['cols'])}
    V = {b[c['m']]: b[c['v']] or 0 for b in j['bars']}; r = {x['date']: x for x in load_csv(os.path.join(sd, 'daily', 'price.csv'))}.get(d)
    if r and fnum(r.get('val')) and fnum(r.get('v')): px = fnum(r['val']) / fnum(r['v'])                                              # 그날 평균가(KRX 대금 ÷ 거래량)
    else: vv = sum((b[c['v']] or 0) for b in j['bars'] if b[c['val']]); px = sum(b[c['val']] or 0 for b in j['bars']) / vv if vv else None      # 일봉이 아직 없는 오늘
    for x in (j.get('fill') or {}).get('bars') or []: V[x[0]] = max(V.get(x[0], 0), x[5])
    q = {r['date']: r for r in load_csv(os.path.join(sd, 'daily', 'invq.csv'))}.get(d); F = None; fpos = None
    if q and fnum(q.get('q_frgn')) is not None: F = {'frg': fnum(q['q_frgn']), 'ins': fnum(q['q_orgn']), 'ind': fnum(q['q_prsn'])}
    else:
        fn = (j.get('inv') or {}).get('fn')
        if fn: F = {'frg': fn['frgn'], 'ins': fn['orgn'], 'ind': fn['prsn']}; fpos = 945
    return j, V, px, F, fpos


def vol_shape(sd, k=20):
    """최근 k일 정규장 거래량의 누적 비중(5분마다, 평균) — 아직 하루가 끝나지 않았을 때 어느 구간이 하루 거래량에서 차지할 몫으로 쓴다"""
    S = []
    for fp in sorted(os.listdir(os.path.join(sd, 'd')))[-k:]:
        V = day_inputs(sd, fp[:10])[1]; t = sum(v for m, v in V.items() if O <= m < C)
        if t and sum(1 for m in V if O <= m < C) >= 380: S.append([sum(v for m, v in V.items() if O <= m < x) / t for x in range(O, C, 5)])
    return [round(sum(x) / len(S), 4) for x in zip(*S)] if S else None


def shape(vs, m):
    if not vs: return (m - O) / (C - O)
    if m >= C: return 1.0
    i, f = divmod(m - O, 5); return vs[i] + ((vs[i + 1] - vs[i]) * f / 5 if i + 1 < len(vs) else 0)


def sec(t):
    if isinstance(t, (int, float)): return int(t)
    p = [int(x) for x in str(t).split(':')]; return p[0] * 3600 + p[1] * 60 + (p[2] if len(p) > 2 else 0)


def pg_of(j): return [(sec(x[0]), fnum(x[1])) for x in (j.get('inv') or {}).get('pg') or []]


def prog_test(sd, log=print):
    """같은 방식으로 '정답을 아는' 삼성전자 프로그램 순매수(통합, 실측)를 맞혀 보기 — 한 시간 구간(30분씩 밀기). 방식의 정확도를 화면에 같이 적는다."""
    MK = {r['date']: r for r in load_csv(os.path.join(sd, 'daily', 'mkt.csv'))}; P = {r['date']: r for r in load_csv(os.path.join(sd, 'daily', 'price.csv'))}; X, Y = [], []
    for d in sorted(MK):
        j = load_mk(sd, d); r = P.get(d)
        if j and j['last'] >= 945 and r and fnum(MK[d].get('pg_un')) is not None and fnum(r.get('v')):
            z = dict(zip(j['cols'], j['rows'][-1])); X.append((z['pgk'] or 0) + (z['pgn'] or 0)); Y.append(fnum(MK[d]['pg_un']) * fnum(r['val']) / fnum(r['v']) / 1e8)
    if len(X) < 8: return None
    b = slope(X, Y); y_, p_, days = [], [], []
    for fp in sorted(os.listdir(os.path.join(sd, 'd'))):
        d = fp[:10]; mk = load_mk(sd, d)
        if d not in MK or not mk: continue
        j, V, px, F, _ = day_inputs(sd, d); pg = [(sec(x[0]), fnum(x[1])) for x in (j.get('inv') or {}).get('pg') or []]
        if len(pg) < 350 or not px: continue
        R = {c: [(r[0], r[i]) for r in mk['rows']] for i, c in enumerate(mk['cols']) if i}; vt = sum(v for m, v in V.items() if O <= m < C) or 1
        T = lambda m: ([v for s, v in pg if s < m * 60 and v is not None] or [0.0])[-1]
        K = lambda m: sum(([v for t, v in R[c] if t < m and v is not None] or [0.0])[-1] for c in ('pgk', 'pgn')) * b * 1e8 / px
        W = lambda m: sum(v for q, v in V.items() if O <= q < m) / vt; S = lambda m: 0.0 if m <= O else K(m) + (T(C) - K(C)) * W(m); days.append(d)
        for a in range(O, C - 60 + 1, 30): y_.append(T(a + 60) - (T(a) if a > O else 0.0)); p_.append(S(a + 60) - S(a))
    if len(y_) < 10: return None
    n = len(y_); return {'n': n, 'days': len(days), 'r': round(corr(y_, p_) or 0, 2), 'dir': round(sum(1 for a, c in zip(y_, p_) if a * c > 0) / n * 100), 'mae': round(sum(abs(a - c) for a, c in zip(y_, p_)) / n), 'mag': round(sum(map(abs, y_)) / n)}


def clean(sd, log=print):
    """처리된 하루치에 남아 있는 옛 방식(가집계·창구 안분) 값을 지운다 — 누가 읽어도 틀린 값을 쓰지 않게"""
    n = 0
    for fp in sorted(os.listdir(os.path.join(sd, 'd'))):
        p = os.path.join(sd, 'd', fp); j = json.load(gzip.open(p, 'rt', encoding='utf-8')); s = j.get('split')
        if not s or 'frg' not in s: continue
        for k in ('fgn', 'frg', 'org', 'scale', 'src'): s.pop(k, None)
        with gzip.GzipFile(p, 'wb', mtime=0) as f: f.write(json.dumps(j, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
        n += 1
    if n: log(f'  옛 방식의 투자자 안분 값을 지운 하루치 {n}일')


def run(sd, log=print):
    clean(sd, log); fetch(sd, log); kf = fit(sd)
    if not kf: log('  몫을 정할 날이 아직 모자람'); return None
    try: kf['test'] = prog_test(sd, log)
    except Exception as e: log('  프로그램 시험 실패', type(e).__name__, str(e)[:80]); kf['test'] = None
    try: kf['vs'] = vol_shape(sd)
    except Exception as e: log('  거래량 모양 실패', type(e).__name__, str(e)[:80]); kf['vs'] = None
    kf['at'] = now().strftime('%Y-%m-%d %H:%M'); json.dump(kf, open(os.path.join(sd, 'kflow.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    log(f"  {kf['n']}일({kf['first']}~{kf['last']}) 몫·상관·하루씩 빼고 오차(억원)·방향: " + ' · '.join(f"{g} {v['b']}{'+프로그램 ' + str(v['bp']) if v.get('bp') else ''} {v['r']} {v['mae']}/{v['mag']} {v['dir']}/{v['n']}" for g, v in kf['g'].items())); log(f"  프로그램으로 시험: {kf['test']}")
    for d in sorted(x[:10] for x in os.listdir(os.path.join(sd, 'd')))[-6:]:
        mk = load_mk(sd, d)
        if not mk: continue
        j, V, px, F, fpos = day_inputs(sd, d); w = Day(mk, kf, V, px, F, fpos, pg_of(j)).win(871, 931)
        log(f'    {d} 14:31~15:31(주): ' + (' · '.join(f'{n} {w[g][0]:+,.0f} ±{w[g][1]:,.0f}' for g, n in (('frg', '외국인'), ('ins', '기관'), ('ind', '개인'))) if w else '확인 불가(시장 기록이 빔)'))
    return {'n': kf['n']}
