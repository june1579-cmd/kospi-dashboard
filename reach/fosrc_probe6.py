# -*- coding: utf-8 -*-
"""시험 6(2026-12-07, 사용자 결정 "옵션 행사가별 — 방법 둘 다·범위 전부·거래량 임시값 표기·16:25와 19:17 둘 다·가능한 자주 갱신"):
한국투자 조회 API 로 옵션 행사가별을 '빠르게 전부' 받을 길을 찾는다. KRX 로그인 없음, 저장 없음, 호출 적게.
  1. 옵션 전광판(FHPIF05030100) — 응답 머리 tr_cont 로 다음 쪽을 이어 받으면 모든 행사가가 오는지(지난번엔 먼 행사가 100개만 옴)
  2. 같은 전광판의 위클리(월·목) 시장 구분 값
  3. 여러 종목 시세(FHKST11300006, 30종목씩)에 옵션('O')이 되는지, 미결제 칸이 있는지
  4. 장중 미결제가 움직이는지(종목별 현재가 FHMIF10000000 의 미결제 ↔ 전날 확정 미결제)
실행: reach-probe 워크플로, script = fosrc_probe6.py
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import BASE, KIS, num, weekly_codes  # noqa: E402

QF = '/uapi/domestic-futureoption/v1/quotations/'
Q = '/uapi/domestic-stock/v1/quotations/'
k = KIS(gap=0.4)


def say(tag, **kw):
    print('@@ ' + json.dumps(dict(tag=tag, **kw), ensure_ascii=False, default=str)[:6000], flush=True)


def raw(path, tr, params, cont=''):
    time.sleep(0.4)
    r = k.s.get(BASE + path, timeout=20, params=params, headers={
        'content-type': 'application/json; charset=utf-8', 'authorization': f'Bearer {k.token()}', 'appkey': k.key, 'appsecret': k.secret,
        'tr_id': tr, 'custtype': 'P', 'tr_cont': cont})
    k.calls += 1
    try: js = r.json()
    except Exception: js = {'rt_cd': 'E', 'msg1': r.text[:100]}
    return js, r.headers.get('tr_cont', ''), r.status_code


def board(mkt_cls, ym, pages=8):
    rows_c, rows_p, conts = [], [], []
    cont = ''
    for _ in range(pages):
        js, tc, st = raw(QF + 'display-board-callput', 'FHPIF05030100', {'FID_COND_MRKT_DIV_CODE': 'O', 'FID_COND_SCR_DIV_CODE': '20503', 'FID_MRKT_CLS_CODE': 'CO',
                                                                          'FID_MTRT_CNT': ym, 'FID_MRKT_CLS_CODE1': 'PO', 'FID_COND_MRKT_CLS_CODE': mkt_cls}, cont)
        c, p = js.get('output1') or [], js.get('output2') or []
        rows_c += c; rows_p += p; conts.append((st, tc, js.get('rt_cd'), str(js.get('msg1', ''))[:40], len(c), len(p)))
        if tc not in ('F', 'M'): break
        cont = 'N'
    ks = sorted({num(x.get('acpr')) for x in rows_c if num(x.get('acpr')) is not None})
    return rows_c, rows_p, conts, ks


# 1. 월물 전광판 이어 받기
for ym in ('202612', '202701'):
    c, p, conts, ks = board('', ym)
    say(f'1 전광판 {ym}', 쪽=conts, 콜=len(c), 풋=len(p), 행사가수=len(ks), 범위=[ks[0], ks[-1]] if ks else None, 칸=list(c[0].keys())[:40] if c else None,
        보기=[{a: x.get(a) for a in ('acpr', 'optn_prpr', 'acml_vol', 'hts_otst_stpl_qty', 'otst_stpl_qty_icdc', 'optn_shrn_iscd')} for x in c[:2]])

# 2. 위클리 전광판 — 시장 구분 값 후보
wk = weekly_codes()
exps = sorted({(kind, e) for kind, code, cp, K, e in wk if kind in ('owt', 'owm')})
say('2 마스터 위클리 만기', 만기=exps[:10], 개수={kd: sum(1 for x in wk if x[0] == kd) for kd in ('om', 'owt', 'owm')})
for kind, e in exps[:3]:
    for cls in (('WKM', 'WKI', 'WK') if kind == 'owm' else ('WKI', 'WKM', 'WK')):
        for ym in (e, e.replace('W', ''), '20' + e[:4]):
            c, p, conts, ks = board(cls, ym, pages=3)
            say(f'2 위클리 전광판 {kind} {e}', 구분=cls, 만기값=ym, 쪽=conts, 콜=len(c), 풋=len(p), 행사가수=len(ks), 범위=[ks[0], ks[-1]] if ks else None)
            if len(c) > 0: break
        else: continue
        break

# 3. 여러 종목 시세에 옵션
om = [x for x in wk if x[0] == 'om' and x[4] == '202612']
om = sorted(om, key=lambda x: abs(x[3] - 815))[:30]
for mkt in ('O', 'JO', 'F'):
    p = {}
    for j, x in enumerate(om, 1): p[f'FID_COND_MRKT_DIV_CODE_{j}'] = mkt; p[f'FID_INPUT_ISCD_{j}'] = x[1]
    js, tc, st = raw(Q + 'intstock-multprice', 'FHKST11300006', p)
    out = js.get('output') or []
    say(f'3 여러 종목 시세 {mkt}', http=st, rt=js.get('rt_cd'), msg=str(js.get('msg1', ''))[:60], 줄=len(out), 칸=list(out[0].keys()) if out else None, 보기=out[:2])

# 4. 장중 미결제가 움직이는지 — 가까운 6종목, 30초 간격 3번
picks = om[:6]
seen = {}
for rnd in range(3):
    for kind, code, cp, K, e in picks:
        js, tc, st = raw(QF + 'inquire-price', 'FHMIF10000000', {'FID_COND_MRKT_DIV_CODE': 'O', 'FID_INPUT_ISCD': code})
        o = js.get('output1') or {}
        seen.setdefault(code, []).append((time.strftime('%H:%M:%S'), o.get('hts_otst_stpl_qty'), o.get('otst_stpl_qty_icdc'), o.get('acml_vol'), o.get('optn_prpr')))
    if rnd < 2: time.sleep(30)
say('4 장중 미결제(시각, 미결제, 전일대비 증감, 누적거래량, 현재가)', 값=seen)
say('호출', 번=k.calls, 오류=k.errors)
