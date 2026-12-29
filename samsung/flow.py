#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""시간대별 외국인·기관·개인 추정 — 시장 전체(코스피) 투자자별 실측 흐름을 쓰는 방식(2026-12-29).
전 방식(가집계 다섯 번 사이를 거래량대로 나누고, 14:30 뒤는 '마감 확정 − 14:30 가집계')의 문제 두 가지를 찾아 바꿨다.
  ① 가집계의 기관에는 증권사(금융투자)가 들어 있지 않다(한국투자 HTS [6440] 도움말). 확정의 기관에는 들어 있어서 하루치 금융투자가 통째로 14:30 뒤 몫이 됐다. 12/29 179종목: 기관 가집계는 확정의 35%(가운데값), 금융투자와의 상관 −0.05.
  ② 외국계 창구 합계는 매매 상위 5위 안 외국계만 더한 값이라, 새로 5위에 든 창구의 하루치가 그 순간 한꺼번에 더해진다(12/29 14:44 −58만주, 15:30 −73만주) → 두 시각의 차이는 그 사이의 매매가 아니다. 가집계의 외국인도 이 창구 수량을 더해 만든다.
새 방식: 거래소가 1분마다 내는 코스피 전체 투자자별 순매수(돈의 흐름 판 기록, KRX) × 삼성전자 몫(하루 값 회귀, 최근 60일까지) + 그날 확정과의 차이는 거래량대로. 외국인·기관·개인·기타법인의 합이 0 이 되게 오차만큼 나눠 맞춘다.
  누적(t) = Σ 몫 × 코스피 누적(t) + (확정 − Σ 몫 × 코스피 마지막 값) × 그때까지 거래량 비중.    모두 KRX 기준(넥스트레이드의 투자자별은 하루 합만 공개).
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
    os.makedirs(os.path.join(sd, 'mk'), exist_ok=True); s = requests.Session(); s.headers.update({'User-Agent': 'samsung-daily'}); today = now().strftime('%Y-%m-%d')
    ds = sorted({r['date'] for r in load_csv(os.path.join(sd, 'daily', 'price.csv')) if r['date'] >= FIRST} | ({today} if now().hour >= 20 and now().weekday() < 5 else set())); n = 0
    for i, d in enumerate(ds):
        j = load_mk(sd, d)
        if j and (j['last'] >= 1190 or i < len(ds) - 3): continue
        r = s.get(f'https://raw.githubusercontent.com/{REPO}/intraday-flow/flow/{d[:7]}/{d}_money.csv', timeout=60)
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


def fit(sd, keep=60):
    """삼성전자 하루 순매수(억원) = 몫 × 코스피 하루 순매수. 하루씩 빼고 맞혀 본 평균 오차(mae)·방향(dir)도 낸다."""
    I = {r['date']: r for r in load_csv(os.path.join(sd, 'daily', 'inv12.csv')) if r['date'] >= FIRST}; X, Y = [], []
    for d in sorted(I)[-keep:]:
        j = load_mk(sd, d)
        if not j or j['last'] < 945: continue
        x = dict(zip(j['cols'], j['rows'][-1])); y = {g: sum(fnum(I[d].get(k)) or 0 for k in ks) / 100 for g, ks in SAM.items()}
        if not any(y.values()): continue
        X.append({**x, 'date': d}); Y.append(y)
    n = len(X)
    if n < 8: return None
    b = {g: slope([x[g] for x in X], [y[g] for y in Y]) for g in SAM}; out = {}
    for g, sub in [(g, (g,)) for g in SAM] + [('ins', INS)]:
        tot = [sum(y[q] for q in sub) for y in Y]; e = []
        for i in range(n): e.append(tot[i] - sum(slope([x[q] for k, x in enumerate(X) if k != i], [y[q] for k, y in enumerate(Y) if k != i]) * X[i][q] for q in sub))
        out[g] = {'b': round(b[g], 4) if g in b else None, 'r': round(corr([sum(b[q] * x[q] for q in sub) for x in X], tot) or 0, 3), 'mae': round(sum(map(abs, e)) / n), 'mag': round(sum(map(abs, tot)) / n), 'dir': sum(1 for t, z in zip(tot, e) if (t - z) * t > 0)}
    return {'n': n, 'first': X[0]['date'], 'last': X[-1]['date'], 'g': out}


class Day:
    """하루치 추정. F = {'frg','ins','ind'} 확정 순매수(주, KRX) 또는 None, px = 그날 평균가, V = {분: 거래량}, fpos = 확정이 담은 끝 분(마감 직후 값이면 945)"""
    def __init__(self, mk, kf, V, px, F, fpos=None):
        self.R = {c: [(r[0], r[i]) for r in mk['rows']] for i, c in enumerate(mk['cols']) if i}; self.b = {g: v['b'] or 0 for g, v in kf['g'].items() if g != 'ins'}; self.px = px; self.F = F; self.kf = kf
        self.vt = sum(v for m, v in V.items() if O <= m < C) or 1; self.V = V; self.end = fpos or mk['last']; vv = {g: kf['g'][g]['mae'] ** 2 for g in ('frg', 'ins', 'ind')}; self.wt = {g: x / sum(vv.values()) for g, x in vv.items()}

    def K(self, c, m, tol=5):
        """그 분이 시작될 때의 코스피 누적(앞 분의 값). 기록이 5분 넘게 비었으면 None(확인 불가)"""
        p = None
        for t, v in self.R[c]:
            if t >= m: break
            if v is not None: p = (t, v)
        return None if p is None or (m - 1 - p[0] > tol) else p[1]

    def M(self, g, m):                                    # 몫 × 코스피 누적 → 주
        s = 0.0
        for q in INS if g == 'ins' else (g,):
            k = self.K(q, m, 5 if m < C else 9999)
            if k is None: return None
            s += self.b[q] * k
        return s * 1e8 / self.px

    def W(self, m): return sum(v for q, v in self.V.items() if O <= q < m) / self.vt

    def cum(self, m):
        """09:00 부터 m 분이 시작될 때까지의 누적 순매수(주) {'frg','ins','ind'} — m ≥ 931 이면 마감까지"""
        if m <= O: return {g: 0.0 for g in ('frg', 'ins', 'ind')}
        close = m >= C; t = 951 if close else m; w = 1.0 if close else self.W(m); out = {}
        for g in ('frg', 'ins', 'ind'):
            a = self.M(g, min(t, self.end + 1) if close else t)
            if a is None: return None
            if self.F: a += (self.F[g] - self.M(g, self.end + 1)) * w
            out[g] = a
        if self.F: s = sum(out.values()) - sum(self.F.values()) * w; out = {g: v - self.wt[g] * s for g, v in out.items()}      # 네 투자자의 합이 0 이 되게(기타법인 = −나머지 합, 거래량대로)
        return out

    def win(self, a, b):
        x, y = self.cum(max(a, O)), self.cum(min(b, C))
        if x is None or y is None or b <= O or a >= C: return None
        q = self.W(min(b, C)) - self.W(max(a, O)); e = {g: 1.25 * self.kf['g'][g]['mae'] * (1 - self.wt[g]) ** .5 * (q * (1 - q) if self.F else q) ** .5 * 1e8 / self.px for g in x}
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


def sec(t):
    if isinstance(t, (int, float)): return int(t)
    p = [int(x) for x in str(t).split(':')]; return p[0] * 3600 + p[1] * 60 + (p[2] if len(p) > 2 else 0)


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
    kf['at'] = now().strftime('%Y-%m-%d %H:%M'); json.dump(kf, open(os.path.join(sd, 'kflow.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    log(f"  {kf['n']}일({kf['first']}~{kf['last']}) 몫·상관·하루씩 빼고 오차(억원)·방향: " + ' · '.join(f"{g} {v['b']} {v['r']} {v['mae']}/{v['mag']} {v['dir']}/{kf['n']}" for g, v in kf['g'].items())); log(f"  프로그램으로 시험: {kf['test']}")
    for d in sorted(x[:10] for x in os.listdir(os.path.join(sd, 'd')))[-6:]:
        mk = load_mk(sd, d)
        if not mk: continue
        j, V, px, F, fpos = day_inputs(sd, d); w = Day(mk, kf, V, px, F, fpos).win(871, 931)
        log(f'    {d} 14:31~15:31(주): ' + (' · '.join(f'{n} {w[g][0]:+,.0f} ±{w[g][1]:,.0f}' for g, n in (('frg', '외국인'), ('ins', '기관'), ('ind', '개인'))) if w else '확인 불가(시장 기록이 빔)'))
    return {'n': kf['n']}
