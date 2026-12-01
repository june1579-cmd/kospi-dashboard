# -*- coding: utf-8 -*-
"""코스피200 야간선물 일별(근월물) — 한국투자증권 Open API (2026-12-01 사용자 지시로 KRX 화면 수집에서 교체)

받는 것: 끝난 야간장(그날 18:00 ~ 다음 날 06:00)마다 근월물 시가·고가·저가·종가·대비·거래량.
  1차  선물옵션기간별시세(일봉) FHKIF03020100, 시장 CM(지수선물 야간) — 날짜 = 세션 시작일(거래일)
  2차  일봉에 아직 없는 마지막 세션만 1분봉 FHKIF03020200(시장 CM)으로 직접 계산
  대비 = 야간 종가 − 같은 종목 그날 주간 종가(일봉 시장 F). KRX 화면의 '대비'와 같은 정의(11/30 저녁장 813.90 − 808.20 = +5.70).
  표기일(일자) = 세션 시작일 다음 거래일(KRX 와 같은 '야간거래 종료일 T+1' 기준, 금요일 저녁장 → 월요일). daily_update.py 가 세션일로 다시 계산한다.
  월물: 세션일 다음 날 기준 근월물(만기일 저녁장부터 다음 분기물). 만기 14일 전부터는 다음 월물도 받아 거래량이 많은 쪽.
  미결제약정: 일봉에 날짜별 값이 없어 빈칸(통합 원자료는 빈칸이면 기존 값을 그대로 둔다).
키: GitHub Secrets KIS_REAL_APP_KEY·KIS_REAL_APP_SECRET 에서만 읽는다(로그·파일에 남기지 않음).

시험:  python kis/night.py --check   (최근 15일 값을 받아 out/night_fut.csv 와 대조만, 아무것도 저장하지 않음)
"""
import argparse, json, os, sys
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path: sys.path.insert(0, ROOT)
from reach.kis import KIS, front_code, second_thursday, num      # noqa: E402

KST = timezone(timedelta(hours=9))
SRC = '한국투자증권 Open API 선물옵션 기간별시세(시장 CM 야간, 근월물)'
SRC_M = '한국투자증권 Open API 선물 1분봉(시장 CM 야간, 근월물 — 일봉 반영 전이라 분봉으로 계산)'
P_DAY = '/uapi/domestic-futureoption/v1/quotations/inquire-daily-fuopchartprice'
P_MIN = '/uapi/domestic-futureoption/v1/quotations/inquire-time-fuopchartprice'
MIN_VOL = 1000          # KRX 수집 때와 같은 기준(거래가 거의 없는 원월물 줄은 버린다)


def holidays():
    try: return set(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays', []))
    except Exception: return set()


def next_trading(d, H):
    d = d + timedelta(days=1)
    while d.weekday() >= 5 or d.isoformat() in H: d += timedelta(days=1)
    return d


def ended(d, now):
    """세션일 d 의 야간장(d 18:00 ~ 다음 날 06:00)이 끝났는지(06:05 이후)"""
    return now.replace(tzinfo=None) >= datetime(d.year, d.month, d.day) + timedelta(days=1, hours=6, minutes=5)


def contracts(d):
    """세션일 d 저녁장의 근월물 [(코드, 'YYYY-MM물')]. 만기 14일 전부터는 다음 월물도"""
    c, ym = front_code(d + timedelta(days=1)); out = [(c, f'{ym[:4]}-{ym[4:]}물')]
    exp = second_thursday(int(ym[:4]), int(ym[4:]))
    if (exp - d).days <= 14:
        c2, ym2 = front_code(exp + timedelta(days=1)); out.append((c2, f'{ym2[:4]}-{ym2[4:]}물'))
    return out


def daily(k, code, mkt, d1, d2):
    r = k.get(P_DAY, 'FHKIF03020100', {'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': d1.strftime('%Y%m%d'),
                                         'FID_INPUT_DATE_2': d2.strftime('%Y%m%d'), 'FID_PERIOD_DIV_CODE': 'D'})
    rows = {}
    for x in r.get('output2') or []:
        ds = str(x.get('stck_bsop_date') or '')
        if len(ds) == 8 and num(x.get('futs_prpr')): rows[date(int(ds[:4]), int(ds[4:6]), int(ds[6:]))] = x
    return rows, f"{r.get('rt_cd')} {r.get('msg_cd', '')} {str(r.get('msg1', ''))[:40]}".strip()


def minute_session(k, code, d):
    """1분봉으로 세션일 d 저녁장 시가·고가·저가·종가·거래량(마지막 봉이 29:55 이후일 때만)"""
    seen, hh = {}, '300000'
    for _ in range(10):
        r = k.get(P_MIN, 'FHKIF03020200', {'FID_COND_MRKT_DIV_CODE': 'CM', 'FID_INPUT_ISCD': code, 'FID_HOUR_CLS_CODE': '60', 'FID_PW_DATA_INCU_YN': 'Y',
                                          'FID_FAKE_TICK_INCU_YN': 'N', 'FID_INPUT_DATE_1': d.strftime('%Y%m%d'), 'FID_INPUT_HOUR_1': hh})
        rows = [x for x in (r.get('output2') or []) if x.get('stck_bsop_date') == d.strftime('%Y%m%d') and x.get('stck_cntg_hour')]
        new = [x for x in rows if x['stck_cntg_hour'] not in seen]
        for x in new: seen[x['stck_cntg_hour']] = x
        if not new: break
        t0 = min(x['stck_cntg_hour'] for x in new)
        if t0 <= '180000': break
        h, m = int(t0[:2]), int(t0[2:4]) - 1
        if m < 0: h, m = h - 1, 59
        hh = f'{h:02d}{m:02d}00'
    if not seen: return None
    t = sorted(seen); last = seen[t[-1]]
    if t[-1] < '295500': return None                                   # 세션이 아직 안 끝났거나 끝 봉이 없음
    g = lambda x, f: num(x.get(f))
    return {'futs_oprc': g(seen[t[0]], 'futs_oprc'), 'futs_hgpr': max(g(seen[s], 'futs_hgpr') or 0 for s in t),
            'futs_lwpr': min(g(seen[s], 'futs_lwpr') or 1e9 for s in t), 'futs_prpr': g(last, 'futs_prpr'),
            'acml_vol': sum(g(seen[s], 'cntg_vol') or 0 for s in t), '_n': len(t)}


def collect(start, today=None, now=None, k=None):
    """start(date)부터 끝난 야간장 목록. 반환 (rows: list[dict], note: str). 아무것도 못 받으면 ValueError"""
    now = now or datetime.now(KST); today = today or now.date(); H = holidays()
    k = k or KIS(gap=0.3)
    if not k.ok(): raise ValueError('한국투자 키 없음(KIS_REAL_APP_KEY·KIS_REAL_APP_SECRET)')
    sess = [start + timedelta(days=i) for i in range((today - start).days + 1)]
    sess = [d for d in sess if d.weekday() < 5 and d.isoformat() not in H and ended(d, now)]
    if not sess: raise ValueError('끝난 야간장이 없음')
    codes = {}
    for d in sess:
        for c, w in contracts(d): codes[c] = w
    d1, d2 = sess[0] - timedelta(days=1), today
    N, D, msgs = {}, {}, []
    for c in codes:
        N[c], m1 = daily(k, c, 'CM', d1, d2); D[c], m2 = daily(k, c, 'F', d1, d2)
        msgs.append(f'{c} 야간 {len(N[c])}일·주간 {len(D[c])}일({m1})')
    rows, by_min = [], []
    for d in sess:
        cands = []
        for c, w in contracts(d):
            x = N.get(c, {}).get(d); src = SRC
            if x is None and d == sess[-1]:                             # 마지막 세션이 일봉에 아직 없으면 분봉으로
                x = minute_session(k, c, d); src = SRC_M
                if x: by_min.append(f'{d:%m/%d} {c} 분봉 {x["_n"]}개')
            dc = num((D.get(c, {}).get(d) or {}).get('futs_prpr'))
            if x is None or not dc: continue
            v = num(x.get('acml_vol')) or 0
            if v < MIN_VOL: continue
            cands.append((v, c, w, x, dc, src))
        if not cands: continue
        v, c, w, x, dc, src = max(cands)
        close = num(x.get('futs_prpr'))
        rows.append({'세션일': d.isoformat(), '일자': next_trading(d, H).isoformat(), '월물': w, '시가': num(x.get('futs_oprc')), '고가': num(x.get('futs_hgpr')),
                     '저가': num(x.get('futs_lwpr')), '종가': close, '대비': round(close - dc, 2), '거래량': v, '미결제약정': None, '주간종가': dc, '종목': c, '원본': src})
    note = f"한국투자 API 야간 {len(rows)}일 ({'; '.join(msgs)}{'; ' + ', '.join(by_min) if by_min else ''}, 호출 {k.calls}번)"
    if not rows: raise ValueError('야간 일봉을 하나도 못 받음 — ' + note)
    return rows, note


def check(days=15):
    """최근 days 일을 받아 저장소의 out/night_fut.csv(KRX 공식 값)와 대조해 출력만"""
    import csv
    now = datetime.now(KST); k = KIS(gap=0.3)
    c, _ = front_code(now.date())                                       # 날짜 기준 확인용: 근월물 원자료 마지막 몇 줄(야간·주간)
    for mkt in ('CM', 'F'):
        raw, msg = daily(k, c, mkt, now.date() - timedelta(days=8), now.date())
        print(f'[원자료 {c} {mkt}] {msg} :', ', '.join(f"{d:%m/%d} {num(x.get('futs_prpr'))} 거래량 {x.get('acml_vol')}" for d, x in sorted(raw.items())[-6:]))
    rows, note = collect(now.date() - timedelta(days=days), now=now, k=k)
    print(note)
    old = {}
    p = os.path.join(ROOT, 'out', 'night_fut.csv')
    if os.path.exists(p):
        for r in csv.DictReader(open(p, encoding='utf-8-sig')): old[r['night_date']] = r
    bad = 0
    print(f"{'세션일':<11}{'표기일':<11}{'월물':<10}{'종가':>9}{'대비':>8}{'고가':>9}{'저가':>9}{'거래량':>9} | KRX 종가·주간종가·거래량 → 판정")
    for r in rows:
        o = old.get(r['일자']); ok = ''
        if o:
            dn = abs(float(o['night_close']) - r['종가']) <= 0.011; dd = abs(float(o['day_close']) - r['주간종가']) <= 0.011
            ok = f"{o['night_close']}·{o['day_close']}·{o.get('volume', '')} → {'일치' if dn and dd else '다름'}"
            if not (dn and dd): bad += 1
        else: ok = '(저장소에 없음)'
        print(f"{r['세션일']:<11}{r['일자']:<11}{r['월물']:<10}{r['종가']:>9.2f}{r['대비']:>8.2f}{(r['고가'] or 0):>9.2f}{(r['저가'] or 0):>9.2f}{r['거래량']:>9.0f} | {ok}  [{r['종목']}]")
    print('결과:', '모두 일치' if not bad else f'{bad}일 다름')
    return bad


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--check', action='store_true'); ap.add_argument('--days', type=int, default=15)
    a = ap.parse_args()
    if a.check: sys.exit(1 if check(a.days) else 0)
    rows, note = collect(datetime.now(KST).date() - timedelta(days=a.days)); print(note)
    for r in rows: print(r)
